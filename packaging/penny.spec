# PyInstaller spec per Penny & Friends.
# Uso: pyinstaller --noconfirm --clean packaging/penny.spec

from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent
PKG = ROOT / "penny" / "penny"
ICONS = ROOT / "packaging" / "icons"
LICENSES = ROOT / "packaging" / "licenses"
RUNTIME_LICENSES = Path(
    os.environ.get("PENNY_RUNTIME_LICENSES", str(LICENSES))
).resolve()


def _version() -> str:
    configured = os.environ.get("PENNY_VERSION")
    if configured:
        return configured
    init = ROOT / "penny" / "penny" / "__init__.py"
    tree = ast.parse(init.read_text(encoding="utf-8"), filename=str(init))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "__version__"
            for target in node.targets
        ):
            return str(ast.literal_eval(node.value))
    return "0.0.0"


VERSION = _version()

block_cipher = None

datas = [
    (str(PKG / "stubs.js"), "penny"),
    (str(PKG / "rig3d_model.json"), "penny"),
    (str(PKG / "characters" / "assets"), "penny/characters/assets"),
]
for license_file in RUNTIME_LICENSES.rglob("*"):
    if not license_file.is_file():
        continue
    relative = license_file.relative_to(RUNTIME_LICENSES)
    destination = Path("licenses") / relative.parent
    datas.append((str(license_file), str(destination)))

excluded = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuick3D",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtPdf",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtSerialPort",
    "PySide6.QtWebSockets",
    "PySide6.QtWebChannel",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "tkinter",
    "matplotlib",
    "numpy",
]

analysis = Analysis(
    [str(ROOT / "packaging" / "penny_launcher.py")],
    pathex=[str(ROOT / "penny")],
    binaries=[],
    datas=datas,
    hiddenimports=collect_submodules("penny") + ["PySide6.QtMultimedia"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excluded,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(analysis.pure, analysis.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Penny",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICONS / "penny.ico") if sys.platform == "win32" else None,
)

collection = COLLECT(
    exe,
    analysis.binaries,
    analysis.zipfiles,
    analysis.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Penny",
)

if sys.platform == "darwin":
    app = BUNDLE(
        collection,
        name="Penny.app",
        icon=str(ICONS / "penny.icns"),
        bundle_identifier="com.pennyandfriends.Penny",
        version=VERSION,
        info_plist={
            "CFBundleName": "Penny & Friends",
            "CFBundleDisplayName": "Penny & Friends",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
            "NSHumanReadableCopyright": "Penny & Friends contributors — MIT",
            "NSAppleEventsUsageDescription": (
                "Penny & Friends non controlla altre applicazioni: "
                "usa soltanto il desktop e le finestre dei personaggi."
            ),
        },
    )