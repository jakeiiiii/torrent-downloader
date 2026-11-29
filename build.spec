# -*- mode: python ; coding: utf-8 -*-
# Windows: pyinstaller --noconfirm build.spec -> dist/TorrentDownloader/TorrentDownloader.exe
# macOS (Apple Silicon): same command -> dist/TorrentDownloader.app
import os
import sys

sys.path.insert(0, os.path.abspath("."))
from app.constants import APP_VERSION, BUNDLE_ID, TORRENT_UTI

IS_MAC = sys.platform == "darwin"

lt_binaries = []
if sys.platform == "win32":
    # Locate libtorrent's package folder wherever pip put it (system Python or
    # a venv), without importing it: the import itself needs the OpenSSL DLLs.
    import importlib.util
    lt_dir = list(importlib.util.find_spec("libtorrent").submodule_search_locations)[0]
    # Collect libtorrent .pyd and its OpenSSL DLL dependencies
    for f in os.listdir(lt_dir):
        if f.endswith(".pyd") or f.endswith(".dll"):
            lt_binaries.append((os.path.join(lt_dir, f), "libtorrent"))
# macOS: the wheel's extension module and its bundled dylibs are found by
# PyInstaller's own dependency scan from hiddenimports.

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=lt_binaries,
    datas=[("resources/icons/app.ico", "resources/icons")],  # tray + window icon
    hiddenimports=["libtorrent"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

# Folder build (dist/TorrentDownloader/), not one-file: a one-file exe unpacks
# ~40 MB to a temp folder on every launch (~1.3 s), and some launcher
# tools delete each .torrent ~1 s after launching us. A folder build starts fast
# enough to read the file well before that.
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TorrentDownloader",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=not IS_MAC,   # UPX breaks macOS code signatures
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # windowed mode, no console
    disable_windowed_traceback=False,
    argv_emulation=False,   # macOS: files/magnets arrive as open events (main.py)
    target_arch="arm64" if IS_MAC else None,   # Apple Silicon only
    codesign_identity=None,  # macOS: ad-hoc signed
    entitlements_file=None,
    icon="resources/icons/app.ico",  # exe icon in Explorer; made by tools/make_icon.py
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=not IS_MAC,
    upx_exclude=[],
    name="TorrentDownloader",
)

if IS_MAC:
    app = BUNDLE(
        coll,
        name="TorrentDownloader.app",
        icon="resources/icons/app.ico",   # converted to .icns (needs Pillow)
        bundle_identifier=BUNDLE_ID,
        version=APP_VERSION,
        info_plist={
            "CFBundleName": "Torrent Downloader",
            "CFBundleDisplayName": "Torrent Downloader",
            "CFBundleShortVersionString": APP_VERSION,
            "LSMinimumSystemVersion": "14.0",
            # Menu bar app like the Windows tray app: no Dock icon.
            "LSUIElement": True,
            "NSHighResolutionCapable": True,
            "CFBundleURLTypes": [{
                "CFBundleURLName": "Magnet link",
                "CFBundleURLSchemes": ["magnet"],
            }],
            "UTImportedTypeDeclarations": [{
                "UTTypeIdentifier": TORRENT_UTI,
                "UTTypeDescription": "BitTorrent file",
                "UTTypeConformsTo": ["public.data"],
                "UTTypeTagSpecification": {
                    "public.filename-extension": ["torrent"],
                    "public.mime-type": ["application/x-bittorrent"],
                },
            }],
            "CFBundleDocumentTypes": [{
                "CFBundleTypeName": "BitTorrent file",
                "CFBundleTypeRole": "Viewer",
                "LSHandlerRank": "Owner",
                "LSItemContentTypes": [TORRENT_UTI],
            }],
        },
    )
