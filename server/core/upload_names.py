"""拖入文件与其库内副本共用的显示名称，不修改磁盘路径。"""
import os
import re


def default_upload_dir() -> str:
    appdata = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(appdata, "发票助手", "uploads")


UPLOAD_DIR = os.environ.get("FAPIAO_UPLOAD_ROOT", "").strip() or default_upload_dir()
_PREFIX = re.compile(r"^(?:[0-9a-f]{8}|[0-9a-f]{32})_")


def display_name(source: str, *, filename: str = "", directory: str = UPLOAD_DIR) -> str:
    """只有原始来源为程序上传目录且前缀一致时，才移除内部编号。"""
    base = os.path.basename(source or "")
    name = filename or base
    if not base:
        return name
    if os.path.normcase(os.path.dirname(os.path.abspath(source))) == os.path.normcase(os.path.abspath(directory)):
        prefix = _PREFIX.match(base)
        if prefix and name.startswith(prefix[0]):
            return name[prefix.end():] or name
    return name
