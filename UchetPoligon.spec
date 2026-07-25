# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


project_root = Path(SPECPATH)
version_scope = {}
exec(
    (project_root / "core" / "version.py").read_text(encoding="utf-8"),
    version_scope,
)
version = version_scope["__version__"]
bundle_name = f"UchetPoligon-{version}"

analysis = Analysis(
    ["run_qt.py"],
    pathex=[str(project_root)],
    binaries=[],
    datas=[
        (str(project_root / "app" / "sql"), "app/sql"),
        (str(project_root / "assets"), "assets"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="UchetPoligon",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    version=str(project_root / "packaging" / "windows_version_info.txt"),
)

bundle = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=bundle_name,
)
