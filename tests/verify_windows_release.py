"""只验收显式给出的 Windows 成品，不接触默认实例、用户资料和实际票据。"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from PyInstaller.archive.readers import CArchiveReader
import pefile


def sandbox(root: Path, port: int) -> dict[str, str]:
    if port in (8765, 8766) or port < 1024:
        raise ValueError("必须使用独立测试端口")
    env = dict(os.environ, FAPIAO_PORT=str(port), FAPIAO_NO_BROWSER="1")
    for key, name in {
        "FAPIAO_LIB_ROOT": "lib", "FAPIAO_UPLOAD_ROOT": "uploads",
        "FAPIAO_DEFAULT_OUT_ROOT": "out", "FAPIAO_PREVIEW_ROOT": "reports",
        "APPDATA": "roaming", "LOCALAPPDATA": "local", "TEMP": "temp", "TMP": "temp",
    }.items():
        (root / name).mkdir(exist_ok=True)
        env[key] = str(root / name)
    return env


def free_port() -> int:
    with socket.socket() as check:
        check.bind(("127.0.0.1", 0))
        port = check.getsockname()[1]
    assert port not in (8765, 8766)
    return port


@contextmanager
def release_workspace() -> Iterator[Path]:
    temp = tempfile.TemporaryDirectory(prefix="baoxiao-test-")
    try:
        yield Path(temp.name)
    finally:
        # taskkill 返回时，Windows 仍可能短暂占用 PyInstaller 解压的扩展模块。
        deadline = time.monotonic() + 8
        while True:
            try:
                temp.cleanup()
                break
            except OSError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 145) or time.monotonic() >= deadline:
                    raise
                time.sleep(.25)


def verify(exe: Path) -> None:
    assert exe.is_file() and exe.name.startswith("BaoXiaoAssistant-v")
    version = exe.name.split("-")[1][1:]
    with pefile.PE(str(exe), fast_load=True) as pe:
        assert pe.FILE_HEADER.Machine == 0x8664 and pe.OPTIONAL_HEADER.Subsystem == 2
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        info = pe.VS_FIXEDFILEINFO[0]
        assert (info.FileVersionMS >> 16, info.FileVersionMS & 65535, info.FileVersionLS >> 16) == tuple(map(int, version.split(".")))
    archive = CArchiveReader(str(exe))
    files = {name.replace("\\", "/").lower(): name for name in archive.toc}
    assert "web/index.html" in files and "assets/trainmap/vendor/echarts.min.js" in files
    engine = "desktop/electron.exe" in files
    assert engine == ("-Win10-" in exe.name) and engine != ("desktop/assistant.exe" in files)
    assert ("desktop/resources/app/main.js" if engine else "desktop/webview2loader.dll") in files
    for item in files:
        assert not item.endswith((".db", ".sqlite", ".log", ".pdf", ".ofd", ".xlsx", ".key", ".pem"))
        assert not set(item.split("/")) & {"data", "vault", "tests", "samples", "uploads", "reports", "user data", "dev_shots", ".git"}
    with release_workspace() as root:
        port = free_port()
        base = "http://127.0.0.1:" + str(port)
        env = sandbox(root, port)
        with subprocess.Popen([str(exe)], env=env, cwd=root) as proc:
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                for _ in range(360):
                    assert proc.poll() is None, "独立服务提前退出"
                    try:
                        with opener.open(base + "/api/health", timeout=2) as res:
                            data = json.load(res)
                        break
                    except OSError:
                        time.sleep(.25)
                else:
                    raise TimeoutError("服务没有就绪")
                assert data["ok"] and data["edition"] == "desktop" and data["version"] == version
                assert b"wbFileInput" in opener.open(base + "/", timeout=4).read()
            finally:
                if proc.poll() is None:
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], check=True, stdout=subprocess.DEVNULL)
                    proc.wait(timeout=10)
    with exe.open("rb") as f:
        print(exe.name, exe.stat().st_size, hashlib.file_digest(f, "sha256").hexdigest())


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("请指定待检验的 Windows 成品路径")
    for path in sys.argv[1:]:
        verify(Path(path).resolve())
