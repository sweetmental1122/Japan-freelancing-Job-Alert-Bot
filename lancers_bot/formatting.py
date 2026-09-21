"""予算テキストの正規化。"""

from __future__ import annotations

import re

_NUMBER_RE = re.compile(r"[\d,]+")
_NEGOTIABLE_HINTS = ("要相談", "見積", "応相談")


def yen_to_japanese(value: int) -> str:
    """12300000 -> '1230万円' / 1000000 -> '100万円' / 5000 -> '5,000円'。"""
    if value >= 10_000:
        man = value / 10_000
        if man.is_integer():
            return f"{int(man)}万円"
        # 25,000円 -> 2.5万円 のように端数も潰さず出す
        return f"{man:g}万円"
    return f"{value:,}円"


def format_budget(raw: str) -> tuple[str, str]:
    """検索カードの予算テキストを (表示用予算, 支払い方式) に変換する。

    Lancers 側の表記ゆれをまとめて吸収する::

        '500,000 円 ~ 1,000,000 円 / 固定' -> ('50万円～100万円', '固定')
        '1,000,000 円 ~ 3,000,000 円 / 固定' -> ('100万円～300万円', '固定')
        '~ 5,000 円 / 固定'                 -> ('～5,000円', '固定')
        '300,000 円 ~ / 固定'               -> ('30万円～', '固定')
        ''                                  -> ('要相談', '')
    """
    text = re.sub(r"\s+", " ", (raw or "")).strip()
    if not text:
        return "要相談", ""

    budget_type = ""
    if "/" in text:
        amount_part, _, budget_type = text.rpartition("/")
        budget_type = budget_type.strip()
    else:
        amount_part = text

    if any(hint in amount_part for hint in _NEGOTIABLE_HINTS):
        return "要相談", budget_type

    numbers = [int(m.group(0).replace(",", "")) for m in _NUMBER_RE.finditer(amount_part)]
    if not numbers:
        return "要相談", budget_type

    has_range = "~" in amount_part or "～" in amount_part or "〜" in amount_part

    if len(numbers) >= 2:
        return f"{yen_to_japanese(numbers[0])}～{yen_to_japanese(numbers[-1])}", budget_type
    if not has_range:
        return yen_to_japanese(numbers[0]), budget_type

    # 数値が1つだけ + 範囲記号 -> 記号の位置で上限/下限を判定する
    tilde_index = min(
        (amount_part.index(c) for c in "~～〜" if c in amount_part),
        default=len(amount_part),
    )
    number_index = _NUMBER_RE.search(amount_part).start()
    if tilde_index < number_index:
        return f"～{yen_to_japanese(numbers[0])}", budget_type
    return f"{yen_to_japanese(numbers[0])}～", budget_type
