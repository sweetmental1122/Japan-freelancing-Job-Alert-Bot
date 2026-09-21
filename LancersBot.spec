# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller の設定。Windows用の単体exeを作る。

ビルド:  python -m PyInstaller --clean --noconfirm LancersBot.spec
"""

block_cipher = None

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=[],
    # 初回起動時に exe の隣へ書き出す雛形
    datas=[("config.json", "."), (".env.example", ".")],
    hiddenimports=["lxml._elementpath", "lxml.etree"],
    hookspath=[],
    runtime_hooks=[],
    # 使わない重いモジュールを除いてサイズを抑える
    excludes=["tkinter", "unittest", "pydoc", "doctest", "PIL", "numpy", "pytest"],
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
    name="LancersBot",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,         # 黒いコンソール画面を出さずバックグラウンドで動かす
    disable_windowed_traceback=False,
    icon="assets/lancers_bot.ico",
)
