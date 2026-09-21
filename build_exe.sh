#!/usr/bin/env bash
# Linux 上の Wine を使って Windows 用の LancersBot.exe をビルドする。
#
# 前提: wine と、wine 内にインストールした Windows 版 Python 3.12
#       （C:\Python312）。未導入なら README「exeのビルド」を参照。
set -euo pipefail
cd "$(dirname "$0")"

export WINEDEBUG="${WINEDEBUG:--all}"
export WINEPREFIX="${WINEPREFIX:-$HOME/.wine}"
WINPY='C:\Python312\python.exe'

echo "==> 依存関係を確認しています"
wine "$WINPY" -m pip install --no-warn-script-location -q \
  requests beautifulsoup4 lxml pyinstaller

echo "==> exe をビルドしています（数分かかります）"
wine "$WINPY" -m PyInstaller --clean --noconfirm LancersBot.spec

echo
echo "==> 完成: $(pwd)/dist/LancersBot.exe"
ls -lh dist/LancersBot.exe
