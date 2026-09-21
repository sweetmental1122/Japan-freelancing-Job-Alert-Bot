"""コンソール周りの初期化。

この exe は `console=False`（GUIサブシステム）でビルドしている。
そのままだとダブルクリック時に黒い画面が出ない代わりに、
コマンドプロンプトから実行しても何も表示されない。

そこで「呼び出し元のコンソールがあれば、そこへ出力をつなぐ」処理を入れる。

* ダブルクリック  -> コンソール無し。画面には何も出ず、logs\\ にだけ記録する。
* cmd から実行    -> その cmd の画面にログが出る。
"""

from __future__ import annotations

import os
import sys

ATTACH_PARENT_PROCESS = -1


def attach_parent_console() -> bool:
    """呼び出し元のコンソールに接続する。接続できたら True。"""
    if os.name != "nt":
        return sys.stdout is not None

    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        if kernel32.GetConsoleWindow():
            return True  # 既にコンソールを持っている
        if not kernel32.AttachConsole(ATTACH_PARENT_PROCESS):
            return False  # ダブルクリック起動など、親にコンソールが無い
    except Exception:
        return False

    # GUIサブシステムでは標準入出力が閉じているので開き直す
    for name, mode in (("stdout", "w"), ("stderr", "w")):
        try:
            stream = open("CONOUT$", mode, encoding="utf-8", errors="replace", buffering=1)
            setattr(sys, name, stream)
        except OSError:
            pass
    try:
        sys.stdin = open("CONIN$", "r", encoding="utf-8", errors="replace")
    except OSError:
        pass
    return True


def enable_utf8() -> None:
    """標準出力・標準エラーを UTF-8 にする（Windows以外では何もしない）。

    Windows の標準コードページは cp932 / cp1252 で、絵文字や一部の日本語が
    `UnicodeEncodeError` になるため。
    """
    if os.name != "nt":
        return

    try:  # コンソール側のコードページも UTF-8(65001) にする
        import ctypes

        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    except Exception:
        pass

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def setup() -> None:
    attach_parent_console()
    enable_utf8()
