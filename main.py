#!/usr/bin/env python3
"""エントリポイント: LancersBot.exe / python main.py [オプション]"""

import multiprocessing
import sys

from lancers_bot.console import setup as setup_console

if __name__ == "__main__":
    # ログを出す前に、コンソールへの接続と UTF-8 化を済ませておく
    setup_console()
    # PyInstaller の onefile で子プロセスが再帰起動しないようにする
    multiprocessing.freeze_support()

    from lancers_bot.cli import run

    sys.exit(run())
