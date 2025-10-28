# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

# Define all your automation files and modules
automation_files = [
    ('Auto_folder', 'Auto_folder'),
]

# Add data files if needed (config files, images, etc.)
added_files = [
    # ('path/to/config.json', '.'),
    # ('path/to/icon.ico', '.'),
]

a = Analysis(
    ['desktop_app/main.py'],
    pathex=[],
    binaries=[],
    datas=added_files + automation_files,
    hiddenimports=[
        'websockets',
        'selenium',
        'selenium.webdriver',
        'selenium.webdriver.chrome',
        'selenium.webdriver.chrome.service',
        'selenium.webdriver.common',
        'selenium.webdriver.support',
        'webdriver_manager',
        'webdriver_manager.chrome',
        'desktop_app.auth_manager',
        'desktop_app.websocket_client',
        'desktop_app.ui_manager',
        'desktop_app.config',
        'Auto_folder.first_icegate',
        'Auto_folder.second_icegate',
        'Auto_folder.Third_ebrc',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='AutomationDesktopApp',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # Set to True if you want console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,  # Add 'icon.ico' path for Windows icon
)

# For macOS app bundle
app = BUNDLE(
    exe,
    name='AutomationDesktopApp.app',
    icon=None,  # Add 'icon.icns' for macOS icon
    bundle_identifier='com.yourcompany.automationapp',
)
