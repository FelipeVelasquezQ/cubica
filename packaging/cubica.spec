# PyInstaller build of the CUBICA desktop application (single-file, windowed).
# Run through packaging\build.bat, which also copies the editable data next to the exe.
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

PACKAGING = Path(SPECPATH)
ROOT = PACKAGING.parent

hiddenimports = collect_submodules("cubica") + collect_submodules("ezdxf") + ["openpyxl"]

a = Analysis(
    [str(PACKAGING / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "ruff"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Cubica",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(PACKAGING / "assets" / "cubica.ico")],
)
