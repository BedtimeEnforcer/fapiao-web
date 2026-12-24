"""原件定位和恢复。库内副本始终只读，路径变动不改变归档名。"""
import hashlib
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from . import vault


def lookup(*, item_id=None, digest=None):
    if not os.path.isfile(vault.DB):
        return None
    with closing(vault._connect()) as db:
        return db.execute(
            "SELECT id, orig_path, stored_path, md5, size FROM invoices WHERE "
            + ("id=?" if item_id is not None else "md5=?"),
            (item_id if item_id is not None else digest,)).fetchone()


def _save(record, path: Path) -> None:
    with vault._LOCK, closing(vault._connect()) as db:
        updated = db.execute(
            "UPDATE invoices SET orig_path=?, file_name=? WHERE id=? AND md5=? AND orig_path=?",
            (str(path), path.name, record["id"], record["md5"], record["orig_path"]))
        if not updated.rowcount:
            raise ValueError("原件记录已变动，请刷新后重试")
        db.commit()


def _external(path: Path, uploads: str) -> bool:
    resolved = path.resolve()
    return (path.is_absolute() and not path.is_symlink()
            and not resolved.is_relative_to(Path(vault.VAULT_DIR).resolve())
            and not resolved.is_relative_to(Path(uploads).resolve()))


def _backup(record) -> bytes:
    path = record["stored_path"]
    if not vault.is_vault_copy(path) or not vault.registered_copy_matches(path, record["md5"]):
        raise ValueError("库内副本登记异常")
    data = Path(path).read_bytes()
    if hashlib.md5(data).hexdigest() != record["md5"]:
        raise ValueError("库内副本内容已变化")
    return data


def _matches(path: Path, record, fingerprint: bytes, uploads: str) -> bool:
    try:
        if (path.suffix.lower() != Path(record["stored_path"]).suffix.lower()
                or not path.is_file() or path.stat().st_size != record["size"]
                or not _external(path, uploads) or path.samefile(record["stored_path"])):
            return False
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").digest() == fingerprint
    except OSError:
        return False


def inspect(record, uploads: str, *, folder="", row=None) -> dict:
    """只检查记录路径、原目录或用户指定的一层目录。检查本身不写库。"""
    if record is None:
        return {"state": "untracked"}
    path = Path(record["orig_path"])
    external = _external(path, uploads)
    result = dict(id=record["id"], path=str(path) if external else "",
                  name=path.name, candidates=[])
    try:
        fingerprint = hashlib.sha256(_backup(record)).digest()
    except (OSError, ValueError):
        return dict(result, state="backup" if external and path.is_file() else "lost")

    def matches(candidate):
        return _matches(candidate, record, fingerprint, uploads)

    if folder:
        directory = Path(folder)
        if not _external(directory, uploads) or not directory.is_dir():
            raise ValueError("请选择库外可访问的文件夹")
        return dict(result, state="search", candidates=[
            str(p) for p in directory.iterdir() if matches(p)])

    selected = Path(row["path"]) if row and row.get("source_kind") == "file" else None
    if selected and selected != path and matches(selected):
        if external and matches(path):
            # 用户直接选中了另一个同内容文件，仅改选中的那一份。
            return dict(result, state="ready", path=str(selected))
        return dict(result, state="choose", candidates=[str(selected)])
    if not external:
        return dict(result, state="unlinked")
    if path.exists():
        return dict(result, state="ready" if matches(path) else "changed")
    result["restore_here"] = path.parent.is_dir()
    if result["restore_here"]:
        options = [str(p) for p in path.parent.iterdir() if matches(p)]
        if len(options) == 1:
            return dict(result, state="found", path=options[0], previous=str(path))
        if options:
            return dict(result, state="choose", candidates=options)
    return dict(result, state="missing")


def check_row(row: dict, uploads: str) -> dict:
    record = lookup(digest=row.get("_digest"))
    try:
        result = inspect(record, uploads, row=row)
    except OSError:
        return {"state": "unavailable"}
    if row.get("source_kind") == "vault" and (
            not record or Path(row["path"]) != Path(record["stored_path"])):
        return {"state": "backup"}
    return result


def update(item_id: int, action: str, uploads: str, path="", folder="") -> dict:
    record = lookup(item_id=item_id)
    if not record:
        raise ValueError("发票记录已不存在")
    data = _backup(record)
    fingerprint = hashlib.sha256(data).digest()
    if action == "bind":
        target = Path(path)
        if not _matches(target, record, fingerprint, uploads):
            raise ValueError("文件已变化或不属于这张发票，请重新查找")
    elif action == "restore":
        source = Path(record["orig_path"])
        if path and source != Path(path):
            raise ValueError("原件登记位置已变动，请重新检查")
        if not _external(source, uploads) and not folder:
            raise ValueError("请指定恢复目录")
        target = Path(folder) / source.name if folder else source
        if (not _external(target, uploads) or not target.parent.is_dir()
                or target.suffix.lower() not in {".pdf", ".ofd"}
                or target.suffix.lower() != Path(record["stored_path"]).suffix.lower()):
            raise ValueError("请选择可用的库外目录恢复 PDF 或 OFD")
        try:
            with target.open("xb") as stream:
                stream.write(data)
        except FileExistsError:
            raise ValueError("已有同名文件，未覆盖。请选择其他文件夹") from None
    else:
        raise ValueError("未知原件操作")
    try:
        _save(record, target)
    except (sqlite3.Error, ValueError) as exc:
        raise ValueError(f"文件在 {target}，登记失败，请重新定位") from exc
    return {"path": str(target)}


def renamed(old: str, new: str, digest: str) -> None:
    record = lookup(digest=digest)
    if record and Path(record["orig_path"]) == Path(old):
        _save(record, Path(new))
