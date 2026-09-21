"""通知Embedのデザイン。

参考画像の項目（Posted / Budget / Client / Link / Deadline / Copy URL）は
どのデザインでも必ず全部見えるようにしたうえで、見せ方だけを変える。

Discord の Embed 本文で使える装飾:
  `#`〜`###` 見出し / `-#` 小文字 / **太字** / コードブロック（ansi で色付け可）
"""

from __future__ import annotations

from . import emoji as em

#: 区切り線。Embedの横幅いっぱいに見えるだけの長さにしてある。
RULE = "▬" * 26
THIN_RULE = "─" * 30
#: 全角スペース。ラベルの位置をそろえるのに使う。
WIDE = "　"

#: ANSI コードブロック用の色（Discord がサポートする範囲）
ANSI_RESET = "\u001b[0m"
ANSI_GOLD = "\u001b[1;33m"
ANSI_CYAN = "\u001b[1;36m"
ANSI_WHITE = "\u001b[1;37m"
ANSI_GRAY = "\u001b[2;37m"

#: NEON の枠の内側の幅（半角文字ぶん）。日本語は幅が2倍で桁が狂うため、
#: 枠の内側には半角英字だけを置く。
BANNER_WIDTH = 34


def _boxed(text: str, width: int = BANNER_WIDTH) -> str:
    """半角文字の見出しを枠の中央に置く。左右の余白は計算して合わせる。"""
    left = max(0, (width - len(text))) // 2
    right = max(0, width - len(text) - left)
    return (
        f"{ANSI_CYAN}\u2551{ANSI_RESET}{' ' * left}{ANSI_WHITE}{text}{ANSI_RESET}"
        f"{' ' * right}{ANSI_CYAN}\u2551{ANSI_RESET}"
    )


def _label(icon: str, text: str, width: int = 9) -> str:
    """「📅 **Posted**　」の形にそろえる。"""
    padding = " " * max(0, width - len(text))
    return f"{icon}{WIDE}**{text}**{padding}"


def _rows(job) -> list[str]:
    """画像と同じ5項目。値が取れないものは — で必ず1行出す。"""
    return [
        f"{_label(em.CALENDAR, 'Posted')} {job.posted or '—'}",
        f"{_label(em.ALARM_CLOCK, 'Deadline')} {job.deadline or '—'}",
        f"{_label(em.FACE, 'Client')} {job.client_label}",
        f"{_label(em.PAPERCLIP, 'Link')} {job.client_url or '—'}",
    ]


def _copy_url(job) -> str:
    return f"{em.CLIPBOARD}{WIDE}**Copy URL**\n```\n{job.url}\n```"


# --------------------------------------------------------------------- royal


def royal(job, target) -> tuple[str, dict]:
    """大見出しと罫線で組む、式典のような構え。"""
    content = f"# {em.STAR}{WIDE}N E W{WIDE}P R O J E C T\n-# {target.label}"

    description = "\n".join(
        [
            f"### {em.MONEY_BAG}{WIDE}{job.budget}",
            f"**{RULE}**",
            *_rows(job),
            f"**{RULE}**",
            "",
            _copy_url(job),
        ]
    )
    return content, {"description": description}


# ---------------------------------------------------------------------- grid


def grid(job, target) -> tuple[str, dict]:
    """Discord 本来のフィールド機能で格子に並べる、いちばん読みやすい形。"""
    description = "\n".join(
        [
            f"## {em.MONEY_BAG}{WIDE}{job.budget}",
            f"-# BUDGET{WIDE}/{WIDE}{target.label}",
            f"**{RULE}**",
        ]
    )
    fields = [
        {"name": f"{em.CALENDAR}{WIDE}Posted", "value": f"`{job.posted or '—'}`", "inline": True},
        {
            "name": f"{em.ALARM_CLOCK}{WIDE}Deadline",
            "value": f"`{job.deadline or '—'}`",
            "inline": True,
        },
        {"name": f"{em.FACE}{WIDE}Client", "value": job.client_label, "inline": True},
        {
            "name": f"{em.PAPERCLIP}{WIDE}Link",
            "value": job.client_url or "—",
            "inline": False,
        },
        {
            "name": f"{em.CLIPBOARD}{WIDE}Copy URL",
            "value": f"```\n{job.url}\n```",
            "inline": False,
        },
    ]
    return "", {"description": description, "fields": fields}


# ---------------------------------------------------------------------- neon


def neon(job, target) -> tuple[str, dict]:
    """ANSI カラーのコードブロックで、電光掲示板のように見せる。

    枠の中は半角英字だけにして桁を正確に合わせ、日本語（案件名・予算）は
    枠の外か、右端の罫線を置かない行に出す。こうすると等幅フォントの
    全角幅の違いでレイアウトが崩れない。
    """
    banner = "\n".join(
        [
            "```ansi",
            f"{ANSI_CYAN}╔{'═' * BANNER_WIDTH}╗{ANSI_RESET}",
            _boxed("N E W   P R O J E C T"),
            f"{ANSI_CYAN}╚{'═' * BANNER_WIDTH}╝{ANSI_RESET}",
            "```",
        ]
    )
    # 予算は日本語を含むので右端の罫線を置かず、色と余白だけで見せる
    budget = "\n".join(
        [
            "```ansi",
            f"{ANSI_GRAY}  B U D G E T{ANSI_RESET}",
            f"{ANSI_GOLD}  ▸  {job.budget}{ANSI_RESET}",
            "```",
        ]
    )
    description = "\n".join(
        [
            banner,
            f"-# {target.label}",
            budget,
            *_rows(job),
            f"-# {THIN_RULE}",
            _copy_url(job),
        ]
    )
    return "", {"description": description}


#: config.json の "style" で選ぶ。
STYLES = {"royal": royal, "grid": grid, "neon": neon}
DEFAULT_STYLE = "royal"


def build(style: str, job, target) -> tuple[str, dict]:
    return STYLES.get(style, STYLES[DEFAULT_STYLE])(job, target)
