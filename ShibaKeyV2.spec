# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for ShibaKey V2 standalone single-file Windows EXE."""

from pathlib import Path

ROOT = Path(SPECPATH)
ASSETS_DIR = ROOT / "assets"
SKINS_DIR = ROOT / "skins"

datas = []

# 1. Built-in classic Shiba sprites + application icon
for f in sorted(ASSETS_DIR.iterdir()):
    if f.is_file() and f.suffix.lower() in {".png", ".ico"}:
        datas.append((str(f), "assets"))

# 2. Shipped kemonomimi skin packs (excluding dev-only _sources/ backups)
for pack_dir in sorted(p for p in SKINS_DIR.iterdir() if p.is_dir() and not p.name.startswith("_")):
    if (pack_dir / "skin.json").is_file():
        for f in sorted(pack_dir.iterdir()):
            if f.is_file() and f.suffix.lower() in {".png", ".json"}:
                datas.append((str(f), f"skins/{pack_dir.name}"))

excludes = [
    "build_assets",
    "build_kemonomimi_skins",
    "build_christmas_shiba_skin",
    "numpy",
    "scipy",
    "skimage",
    "PIL",
    "matplotlib",
    "pandas",
    "pytest",
    "unittest",
    "tkinter",
    "PyQt6",
    "PyQt5",
    "IPython",
    "jupyter",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DRender",
    "PySide6.QtBluetooth",
    "PySide6.QtCharts",
    "PySide6.QtConcurrent",
    "PySide6.QtDataVisualization",
    "PySide6.QtDBus",
    "PySide6.QtDesigner",
    "PySide6.QtGraphs",
    "PySide6.QtHelp",
    "PySide6.QtHttpServer",
    "PySide6.QtLocation",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtNetwork",
    "PySide6.QtNetworkAuth",
    "PySide6.QtNfc",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtPositioning",
    "PySide6.QtPrintSupport",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuick3D",
    "PySide6.QtQuickControls2",
    "PySide6.QtQuickWidgets",
    "PySide6.QtRemoteObjects",
    "PySide6.QtScxml",
    "PySide6.QtSensors",
    "PySide6.QtSerialBus",
    "PySide6.QtSerialPort",
    "PySide6.QtSpatialAudio",
    "PySide6.QtSql",
    "PySide6.QtStateMachine",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
    "PySide6.QtTest",
    "PySide6.QtTextToSpeech",
    "PySide6.QtUiTools",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebSockets",
    "PySide6.QtXml",
]

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=1,
)

# Strip unused Qt plugins & heavy DLLs not needed by QWidget/QPainter desktop rendering
_DROP_BINARY_FRAGMENTS = (
    "qt6opengl",
    "qt6network",
    "qt6qml",
    "qt6quick",
    "qt6sql",
    "qt6svg",
    "qt6pdf",
    "qt6multimedia",
    "qt6webengine",
    "qt6virtualkeyboard",
    "opengl32sw.dll",
    "d3dcompiler_",
    "qjpeg.dll",
    "qgif.dll",
    "qtiff.dll",
    "qwebp.dll",
    "qsvg.dll",
    "qsvgicon.dll",
    "qpdf.dll",
)
a.binaries = [
    entry
    for entry in a.binaries
    if not any(frag in entry[0].lower() for frag in _DROP_BINARY_FRAGMENTS)
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ShibaKeyV2",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ASSETS_DIR / "shiba_app.ico"),
)
