#!/usr/bin/env bash
# Lancers 新着案件 -> Discord 通知Bot の起動スクリプト
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  echo "仮想環境を作成します..."
  python3 -m venv .venv
  ./.venv/bin/pip install -q --upgrade pip
  ./.venv/bin/pip install -q -r requirements.txt
fi

if [ ! -f .env ]; then
  echo "エラー: .env がありません。'cp .env.example .env' を実行して Webhook URL を設定してください。" >&2
  exit 1
fi

exec ./.venv/bin/python main.py "$@"
