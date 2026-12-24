"""仅为自动化测试启动隔离的本机服务，数据库、上传、报告和输出均使用临时目录。"""
from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

_proc = None
_lib_root = None
_preview_root = None


def _health(base: str, timeout: float = 1.5):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(base + "/api/health", timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:                                    # noqa: BLE001
        return None


def stop_sandbox() -> None:
    """收掉沙盒服务（幂等，可重复调），并删掉沙盒库目录。"""
    global _proc, _lib_root, _preview_root
    if _proc is not None and _proc.poll() is None:
        _proc.terminate()
        try:
            _proc.wait(timeout=10)
        except Exception:                                # noqa: BLE001
            _proc.kill()
    _proc = None
    if _lib_root and os.path.isdir(_lib_root):
        shutil.rmtree(_lib_root, ignore_errors=True)
    _lib_root = None
    if _preview_root and os.path.isdir(_preview_root):
        shutil.rmtree(_preview_root, ignore_errors=True)
    _preview_root = None


def ensure_server() -> tuple:
    """返回 `(base_url, lib_root)`。lib_root 是沙盒的库根（真实服务请勿使用）。"""
    global _proc, _lib_root, _preview_root

    if os.environ.get("FAPIAO_BASE", "").strip():
        raise RuntimeError("测试不接受外部 FAPIAO_BASE；请移除后让测试自行启动隔离服务")

    if _proc is not None and _proc.poll() is None:       # 同一次进程内重复调用
        return "http://127.0.0.1:%d" % _port(), _lib_root

    port = int(os.environ.get("FAPIAO_SANDBOX_PORT", "").strip() or 8799)
    if port == 8765:
        raise RuntimeError("测试端口不能使用真实服务的 8765")
    base = "http://127.0.0.1:%d" % port
    if _health(base):
        print("[FATAL] %s 已经有服务在跑 —— 沙盒端口被占了，先停掉它。" % base)
        sys.exit(2)

    # 沙盒库放在被忽略的 data/_sandbox，便于核对不会触碰真实库。
    sandbox_root = os.path.join(ROOT, "data", "_sandbox")
    os.makedirs(sandbox_root, exist_ok=True)
    _lib_root = tempfile.mkdtemp(prefix="lib_", dir=sandbox_root)
    _preview_root = tempfile.mkdtemp(prefix="fapiao_sandbox_preview_")
    env = dict(os.environ)
    env["FAPIAO_LIB_ROOT"] = _lib_root
    env["FAPIAO_PREVIEW_ROOT"] = _preview_root
    env["FAPIAO_UPLOAD_ROOT"] = os.path.join(_lib_root, "uploads")
    env["FAPIAO_DEFAULT_OUT_ROOT"] = os.path.join(_lib_root, "outputs")
    env["FAPIAO_PORT"] = str(port)
    env["FAPIAO_NO_BROWSER"] = "1"
    env.pop("FAPIAO_BASE", None)

    _proc = subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "server", "main.py")],
        cwd=ROOT, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    atexit.register(stop_sandbox)
    for _ in range(120):
        if _health(base):
            print("[sandbox] 沙盒服务已就绪 %s（库根 %s）" % (base, _lib_root))
            return base, _lib_root
        if _proc.poll() is not None:
            break
        time.sleep(0.25)
    stop_sandbox()
    raise RuntimeError("沙盒服务起不来（%s）—— 端口被占或 server/main.py 起不来" % base)


def _port() -> int:
    return int(os.environ.get("FAPIAO_SANDBOX_PORT", "").strip() or 8799)


if __name__ == "__main__":
    b, lib = ensure_server()
    print("base =", b)
    print("lib  =", lib)
    input("回车收工…")
    stop_sandbox()
