"""Embed で使う絵文字。

Discord の Embed では author / footer のアイコンだけが画像URLで、本文中の絵文字は
Unicode 文字をそのまま置く。Discord は Unicode 絵文字を Twemoji で描画するので、
アイコン画像にも同じ Twemoji を使うと見た目が完全に揃う。
"""

from __future__ import annotations

#: Twemoji（Discord が採用している絵文字セット）の CDN。
TWEMOJI_CDN = "https://cdn.jsdelivr.net/gh/jdecked/twemoji@15.1.0/assets/72x72"

# 通知で使う絵文字（参考画像と同じもの）
STAR = "⭐"        # 見出し「New Projects」の左
CALENDAR = "📅"    # Posted
MONEY_BAG = "💰"   # Budget
FACE = "😀"        # Client
PAPERCLIP = "📎"   # Link
ALARM_CLOCK = "⏰"  # Deadline
CLIPBOARD = "📋"   # Copy URL
GEM = "💎"        # 案件タイトルの先頭
GREEN_CIRCLE = "🟢"   # 起動のお知らせ（すべて正常）
YELLOW_CIRCLE = "🟡"  # 起動のお知らせ（一部確認中）


def twemoji_url(emoji: str) -> str:
    """絵文字1文字を Twemoji の PNG URL に変換する（'⭐' -> '.../2b50.png'）。

    異体字セレクタ(FE0F)は Twemoji のファイル名では省かれるため取り除く。
    """
    codepoints = "-".join(f"{ord(ch):x}" for ch in emoji if ch != "️")
    return f"{TWEMOJI_CDN}/{codepoints}.png"
