"""コンソールを持たない実行ファイル向けの、最低限のユーザー通知。

`console=False` でビルドすると標準出力が無くなるため、起動に失敗しても
何も表示されないまま終わってしまう。重要なメッセージだけ
Windows のメッセージボックスで見せる。
"""

from __future__ import annotations

import os
import sys

# MessageBoxW の uType
MB_OK = 0x0
MB_ICONERROR = 0x10
MB_ICONWARNING = 0x30
MB_ICONINFORMATION = 0x40
MB_SETFOREGROUND = 0x10000
MB_TOPMOST = 0x40000


def has_console() -> bool:
    """コンソールウィンドウを持っているか（バックグラウンド起動なら False）。"""
    if os.name != "nt":
        return sys.stdout is not None and sys.stdout.isatty()
    try:
        import ctypes

        return bool(ctypes.windll.kernel32.GetConsoleWindow())
    except Exception:
        return sys.stdout is not None


def message_box(text: str, title: str = "Lancers Bot", icon: int = MB_ICONINFORMATION) -> None:
    """メッセージボックスを出す。Windows以外・失敗時は標準エラーへ出す。"""
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None, text, title, MB_OK | icon | MB_SETFOREGROUND | MB_TOPMOST
            )
            return
        except Exception:
            pass
    stream = sys.stderr or sys.stdout
    if stream is not None:
        print(f"[{title}] {text}", file=stream)


def error_box(text: str, title: str = "Lancers Bot - エラー") -> None:
    message_box(text, title, MB_ICONERROR)


def warning_box(text: str, title: str = "Lancers Bot") -> None:
    message_box(text, title, MB_ICONWARNING)
