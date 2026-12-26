# -*- mode: python ; coding: utf-8 -*-

import sys
from PyInstaller.utils.win32 import versioninfo as vi

sys.path.insert(0, SPECPATH)
from app_version import VERSION


def windows_version(filename):
    numbers = tuple(map(int, VERSION.split("."))) + (0,)
    strings = {
        "FileDescription": "FolioShift PDF",
        "FileVersion": VERSION,
        "OriginalFilename": filename,
        "ProductName": "FolioShift PDF",
        "ProductVersion": VERSION,
    }
    return vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            vi.StringFileInfo(
                [
                    vi.StringTable(
                        "040904B0", [vi.StringStruct(k, v) for k, v in strings.items()]
                    )
                ]
            ),
            vi.VarFileInfo([vi.VarStruct("Translation", [1033, 1200])]),
        ],
    )


a = Analysis(
    ["editor.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("folioshift.ico", "."),
        ("GUIDE-MM.md", "."),
        ("LICENSE", "."),
        ("NOTICE.md", "."),
        ("notices/*.txt", "notices"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["numpy", "pymupdf4llm", "pymupdf.layout", "onnxruntime"],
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

# The portable app and the installed folder share exactly the same modules.
portable_name = "FolioShift-PDF-Portable-x64"
portable = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=portable_name,
    debug=False,
    console=False,
    upx=False,
    icon="folioshift.ico",
    version=windows_version(portable_name + ".exe"),
)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FolioShift PDF",
    version=windows_version("FolioShift PDF.exe"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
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
    upx=False,
    upx_exclude=[],
    name="FolioShift PDF",
)
