# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ["editor.py"],
    pathex=[],
    binaries=[],
    datas=[("folioshift.ico", ".")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PIL", "numpy", "pymupdf4llm", "pymupdf.layout", "onnxruntime"],
    noarchive=False,
    optimize=0,
)
# No layout inference or C headers are required by the desktop editor.
a.datas = [
    entry
    for entry in a.datas
    if not entry[0]
    .replace(chr(92), "/")
    .startswith(("pymupdf/layout/", "pymupdf/mupdf-devel/"))
]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FolioShift PDF",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon="folioshift.ico",
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="FolioShift PDF",
)
