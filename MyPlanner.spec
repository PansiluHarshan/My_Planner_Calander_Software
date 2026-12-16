# -*- mode: python ; coding: utf-8 -*-
import os

# Bundle the Google sign-in setup files into the .exe when they exist.
_datas = [('index.html', '.'), ('icon.png', '.'), ('icon.ico', '.')]
for _f in ('firebase_config.json', 'credentials.json'):
    if os.path.exists(_f):
        _datas.append((_f, '.'))


a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=_datas,
    hiddenimports=['pystray._win32'],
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
    name='MyPlanner',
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
    icon=['icon.ico'],
)
