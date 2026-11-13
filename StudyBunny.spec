# -*- mode: python ; coding: utf-8 -*-
# PyInstaller build for Study Bunny (folder build: starts fast, nothing unpacked per launch).
#   Windows:  pyinstaller StudyBunny.spec   ->  dist/StudyBunny/StudyBunny.exe
#   macOS:    pyinstaller StudyBunny.spec   ->  dist/StudyBunny.app
import sys

a = Analysis(
    ['BunnyPet.py'],
    pathex=[],
    binaries=[],
    datas=[('sprites', 'sprites')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'numpy', 'scipy', 'PIL', 'cv2',
              'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtNetwork',
              'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtMultimedia', 'PySide6.QtPdf',
              'PySide6.Qt3DCore', 'PySide6.QtCharts', 'PySide6.QtDataVisualization',
              'PySide6.QtBluetooth', 'PySide6.QtSensors', 'PySide6.QtSql', 'PySide6.QtTest',
              'PySide6.QtDesigner', 'PySide6.QtOpenGL', 'PySide6.QtSvg'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='StudyBunny',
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
    icon='icon.ico' if sys.platform == 'win32' else 'icon.png',
    version='version.txt' if sys.platform == 'win32' else None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, upx_exclude=[], name='StudyBunny')

if sys.platform == 'darwin':
    app = BUNDLE(
        coll,
        name='StudyBunny.app',
        icon='icon.png',
        bundle_identifier='io.github.yunyu97.studybunny',
        info_plist={'CFBundleShortVersionString': '1.0.0', 'CFBundleDisplayName': 'Study Bunny',
                    'LSUIElement': True, 'NSHighResolutionCapable': True},
    )
