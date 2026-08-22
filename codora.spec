# codora.spec — PyInstaller build spec for the Codora standalone executable
#
# This bundles run.py + src/ (lexer, parser, interpreter) + a Python
# runtime into a single executable. End users won't need Python installed.
#
# Build locally with:
#   pip install pyinstaller
#   pyinstaller codora.spec
#
# Output appears in dist/codora (or dist/codora.exe on Windows).

block_cipher = None

a = Analysis(
    ['run.py'],
    pathex=['src'],
    binaries=[],
    datas=[],
    hiddenimports=['lexer', 'codora_parser', 'interpreter'],
    hookspath=[],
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
    name='codora',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
