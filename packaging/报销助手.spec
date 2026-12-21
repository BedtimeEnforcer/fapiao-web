import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

root = Path(SPECPATH).parent
desktop = Path(os.environ["FAPIAO_DESKTOP_DIR"])
if not any((desktop / name).is_file() for name in ("Assistant.exe", "electron.exe")):
    raise RuntimeError("请使用 packaging/build_windows.ps1 构建独立窗口组件")
a = Analysis(
    [str(root / 'server' / 'main.py')],
    pathex=[str(root), str(root / 'server')],
    binaries=[],
    # 明确允许的资源，绝不收集 data、测试样本、报告和浏览器设置。
    datas=[
        (str(desktop), 'desktop'),
        (str(root / 'web'), 'web'),
        (str(root / 'assets'), 'assets'),
        (str(root / 'server/core/airports_cn.json'), 'core'),
        (str(root / 'server/core/airports_cn_LICENSE.txt'), 'core'),
    ],
    hiddenimports=collect_submodules('uvicorn'),
    excludes=['pytest', 'torch', 'pandas', 'scipy', 'numpy', 'matplotlib',
              'tensorflow', 'cv2', 'sklearn', 'IPython', 'jupyter'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='报销助手',
    icon=str(root / 'web/assets/app.ico'),
    version=str(root / 'packaging/version.txt'),
    debug=False, strip=False, upx=False, console=False,
)
