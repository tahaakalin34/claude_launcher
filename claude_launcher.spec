# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

# CustomTkinter'ın tema/font varlıklarını pakete dahil et
ctk_datas, ctk_binaries, ctk_hidden = collect_all("customtkinter")

datas = [("litellm_config.yaml", ".")] + ctk_datas
binaries = ctk_binaries
hiddenimports = ctk_hidden

a = Analysis(
    ["claude_launcher.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    name="claude_launcher",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=["claudecode-color .ico"],
)
