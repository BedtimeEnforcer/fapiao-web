"""仅在隔离服务中使用临时生成的 PDF。"""
import json
import os
import sqlite3
import tempfile
import urllib.error
import urllib.request
from contextlib import closing
from urllib.parse import urlencode
from pathlib import Path

from _sandbox import ensure_server, stop_sandbox
from test_output_safety import sample


def verify(root: Path):
    os.environ.update(APPDATA=str(root / "roaming"), LOCALAPPDATA=str(root / "local"))
    base, lib = ensure_server()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def api(route, status=200, **body):
        req = urllib.request.Request(base + "/api/" + route,
                                     data=json.dumps(body, default=str).encode() if body else None,
                                     headers={"Content-Type": "application/json"})
        try:
            response = opener.open(req, timeout=20)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            assert response.status == status, (route, response.status, response.read()[:300])
            return json.load(response)

    src = sample(root / "local" / "invoice.pdf", 51)
    data = src.read_bytes()
    api("pool/scan", paths=[src])
    item = api("vault/list")["rows"][0]
    key = item["id"]
    backup = Path(item["stored_path"])
    assert backup.is_relative_to(lib)
    batch = api("pool/scan", paths=[backup])

    def check(batch=batch):
        return api("pool/originals", scan_id=batch["scan_id"], selected_ids=[0])["rows"][0]

    def run(path, batch=batch):
        return api("pool/run", scan_id=batch["scan_id"], selected_ids=[0],
                   actions=dict(rename=True, merge=True, check=False, dedup=False),
                   rename=dict(mode="inplace", originals={"0": str(path)}), out_dir=root / "out")

    def dedup():
        return api("pool/run", scan_id=batch["scan_id"], selected_ids=[0],
                   actions=dict(rename=False, merge=False, check=False, dedup=True),
                   out_dir=root / "out")["rows"][0]

    assert check()["state"] == "ready"
    assert dedup()["filename"] == src.name
    copied = api("pool/run", scan_id=batch["scan_id"], selected_ids=[0],
                 actions=dict(rename=True, merge=False, check=False, dedup=False),
                 rename=dict(mode="copy"), out_dir=root / "copies")["rows"][0]
    assert Path(copied["new_path"]).read_bytes() == data == src.read_bytes()
    assert copied["filename"] == api("vault/list")["rows"][0]["file_name"] == src.name
    src.write_bytes(b"replacement")
    assert check()["state"] == "changed" and not run(src)["ok"]
    api("vault/original", 400, id=key, action="restore")
    assert src.read_bytes() == b"replacement"
    src.write_bytes(data)
    moved = src.rename(src.with_name("moved.pdf"))
    assert check()["state"] == "found"
    other = moved.with_name("copy.pdf")
    other.write_bytes(data)
    assert check()["state"] == "choose" and not run(moved)["ok"]
    api("vault/original", id=key, action="bind", path=moved)
    assert not run(other)["ok"]
    conflict = moved.with_name(Path(copied["new_path"]).name)
    conflict.write_bytes(b"do not overwrite")
    skipped = run(moved)["rows"][0]
    assert skipped["run_status"] == "rename_skipped" and conflict.read_bytes() == b"do not overwrite"
    assert api("vault/list")["rows"][0]["file_name"] == moved.name
    assert skipped["filename"] != conflict.name and moved.read_bytes() == data
    conflict.unlink()
    result = run(moved)
    assert result["ok"], result
    renamed = Path(result["rows"][0]["new_path"])
    assert renamed != moved and renamed.read_bytes() == backup.read_bytes() == data
    assert Path(check()["path"]) == renamed and other.read_bytes() == data
    assert Path(result["stages"]["merge"]["merged_path"]).is_file()

    def assert_names(row, original, preview):
        item = api("vault/list")["rows"][0]
        assert (row["filename"], item["file_name"]) == (original.name, original.name)
        assert Path(row["path"]) == preview and Path(item["stored_path"]) == backup
        assert item["id"] == key and backup.read_bytes() == data
        assert api("pool/scan", paths=[backup])["rows"][0]["filename"] == original.name

    assert_names(result["rows"][0], renamed, backup)
    assert dedup()["filename"] == renamed.name
    again = run(renamed)["rows"][0]
    assert again["run_status"] == "rename_same"
    assert_names(again, renamed, backup)
    assert check()["filename"] == renamed.name
    # 模拟旧版本已更新原件路径、仍存有旧文件名的库。只写本测试创建的临时库。
    db = (Path(lib) / "vault.db").resolve()
    if not db.is_file() or db.parent.parent != Path(__file__).resolve().parents[1] / "data" / "_sandbox":
        raise RuntimeError("只允许在测试沙盒中模拟旧库")
    with closing(sqlite3.connect(db)) as con:
        assert con.execute("SELECT file_name FROM invoices WHERE id=?", (key,)).fetchone() == (renamed.name,)
        con.execute("UPDATE invoices SET file_name=? WHERE id=?", (src.name, key))
        con.commit()
    assert_names(again, renamed, backup)
    with opener.open(base + "/api/pool/file?" + urlencode({"path": backup})) as preview:
        assert preview.read() == data
    other.unlink()
    # 已在外部改成规范名。用户确认找回原件后，后续操作应能直接定位它。
    renamed.rename(moved)
    api("vault/original", id=key, action="bind", path=moved)
    moved.rename(renamed)
    assert check()["state"] == "found"
    assert run(renamed)["rows"][0]["run_status"] == "rename_same"
    assert check()["state"] == "ready"
    assert api("vault/list")["rows"][0]["file_name"] == renamed.name
    away = renamed.rename(root / "elsewhere.pdf")
    assert check()["state"] == "missing"
    assert api("vault/originals", ids=[key], folder=root)["rows"][0]["candidates"] == [str(away)]
    api("vault/original", 400, id=key, action="bind", path=backup)
    api("vault/original", id=key, action="bind", path=away)
    assert api("vault/list")["rows"][0]["file_name"] == away.name
    away.unlink()
    api("vault/original", id=key, action="restore")
    assert away.read_bytes() == data
    away.unlink()
    api("vault/original", id=key, action="restore", folder=src.parent)
    restored = src.parent / away.name
    assert restored.read_bytes() == data
    direct = api("pool/scan", paths=[restored])
    result = run(restored, direct)
    assert result["ok"]
    final = Path(check()["path"])
    assert final.parent == src.parent and final.exists() and not restored.exists()
    assert_names(result["rows"][0], final, final)
    with opener.open(base + "/api/pool/file?" + urlencode({"path": final})) as preview:
        assert preview.read() == data
    backup.unlink()
    assert check()["state"] == "backup"
    final.unlink()
    assert check()["state"] == "lost"
    upload = sample(Path(lib) / "uploads" / "12345678_upload.pdf", 55)
    uploaded = api("pool/scan", paths=[upload])
    assert check(uploaded)["state"] == "unlinked" and not run(upload, uploaded)["ok"]
    assert uploaded["rows"][0]["filename"] == "upload.pdf"
    linked = root / "linked.pdf"
    linked.write_bytes(upload.read_bytes())
    api("vault/original", id=check(uploaded)["id"], action="bind", path=linked)
    row = run(linked, uploaded)["rows"][0]
    assert row["run_status"] == "renamed" and Path(row["path"]) == upload
    assert Path(row["new_path"]).read_bytes() == upload.read_bytes()
    assert row["filename"] == Path(row["new_path"]).name == check(uploaded)["filename"]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        try:
            verify(Path(folder))
            print("原件定位、改名、冲突、恢复与副本保护通过")
        finally:
            stop_sandbox()
