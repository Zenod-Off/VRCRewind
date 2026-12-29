# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

webview_datas = (
    collect_data_files('webview', subdir='js')
    + collect_data_files('webview', subdir='lib')
)
webview_binaries = (
    collect_dynamic_libs('webview')
    + collect_dynamic_libs('clr_loader')
)
webview_hiddenimports = [
    'webview',
    'webview.platforms.winforms',
    'webview.platforms.edgechromium',
    'webview.platforms.mshtml',
    'webview.platforms.win32',
    'clr',
    'pythonnet',
    'clr_loader',
]

a = Analysis(
    ['serveur_ui.py'],
    pathex=[],
    binaries=webview_binaries,
    datas=webview_datas + [('templates', 'templates')],
    hiddenimports=webview_hiddenimports,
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
    name='VRCRewind_UI',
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
    icon='vrcrewind.ico',
)
