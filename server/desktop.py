"""独立窗口生命周期。只连接当前进程启动的回环服务。"""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import socket
import subprocess
import threading
import time

import uvicorn


def _error(message: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, message, "报销助手", 0x10)


def run(app, root: str, host: str, port: int) -> None:
    folder = Path(root) / "desktop"
    shell = folder / "Assistant.exe"
    if not shell.is_file():
        shell = folder / "electron.exe"
    if not shell.is_file():
        _error("窗口组件缺失，请重新下载完整的报销助手。")
        return

    server = uvicorn.Server(uvicorn.Config(
        app, host=host, port=port, log_config=None, access_log=False,
    ))
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind((host, port))
        except OSError:
            _error(f"本机端口 {port} 已被占用，请先关闭已打开的报销助手或旧版服务，再重试。")
            return

        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                if not worker.is_alive() or time.monotonic() > deadline:
                    _error("本机服务启动失败，请退出后重新打开报销助手。")
                    return
                time.sleep(0.05)
            env = os.environ.copy()
            for key in ("ELECTRON_RUN_AS_NODE", "NODE_OPTIONS", "ELECTRON_NO_ASAR",
                        "NODE_PATH", "ELECTRON_ENABLE_LOGGING"):
                env.pop(key, None)
            args = [str(shell), str(port)]
            # 仅允许显式隔离目录及测试端口的本机自动化验收开启调试。
            debug = env.get("FAPIAO_TEST_CDP_PORT", "")
            if (debug.isdecimal()
                    and 1024 < int(debug) < 65536 and port not in (8765, 8766)
                    and all(env.get(k) for k in ("FAPIAO_LIB_ROOT", "FAPIAO_UPLOAD_ROOT",
                                                 "FAPIAO_PREVIEW_ROOT", "FAPIAO_DEFAULT_OUT_ROOT"))):
                if shell.name == "electron.exe":
                    args.extend(["--remote-debugging-address=127.0.0.1",
                                 "--remote-debugging-port=" + debug])
                else:
                    args.append(debug)
            code = subprocess.call(args, cwd=folder, env=env)
            if code not in (0, 2):  # 2 表示窗口已经显示了具体的启动错误。
                _error("独立窗口意外关闭，请重新打开报销助手。")
        except OSError:
            _error("无法打开独立窗口，请检查临时目录的运行权限和安全软件的拦截记录。")
        finally:
            server.should_exit = True
            worker.join()
