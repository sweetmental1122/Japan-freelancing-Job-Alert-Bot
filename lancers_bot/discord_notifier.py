"""Discord Webhook への通知。

Embed の構成は参考画像（CrowdWorks 通知）に合わせている::

    ⭐ New Projects
    <案件タイトル（リンク）>                         [クライアント画像]
    📅 Posted   : 2026-09-18
    💰 Budget   : 100万円～300万円
    😀 Client   : hiroya | miyawaki27
    📎 Link     : https://www.lancers.jp/client/miyawaki27
    ⏰ Deadline : 2026-09-23
    📋 Copy URL
    ```
    https://www.lancers.jp/work/detail/5603435
    ```
    Client・hiroya | miyawaki27
"""

from __future__ import annotations

import logging
import time

import requests

from . import emoji as em
from . import styles
from .config import Target
from .models import Job

logger = logging.getLogger(__name__)

LANCERS_ICON = "https://static.lancers.jp/img/icon/lancers_logo200_200.png?v=3.0"

#: Discord API の上限値
LIMIT_TITLE = 256
LIMIT_DESCRIPTION = 4096
LIMIT_FIELD_VALUE = 1024
LIMIT_FOOTER = 2048

#: ラベルの文字幅を揃えるための全角スペース詰め（等幅でなくても縦が揃って見える）
_LABEL_WIDTH = 8


def _truncate(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _row(icon: str, label: str, value: str) -> str:
    """「📅 **Posted** : 2026-09-18」の1行を作る。"""
    padding = " " * max(0, _LABEL_WIDTH - len(label))
    return f"{icon} **{label}**{padding} : {value}"


class DiscordNotifier:
    """1チャンネル（=1 Webhook）ぶんの送信を担当する。"""

    def __init__(self, target: Target, timeout: int = 10, dry_run: bool = False) -> None:
        self.target = target
        self.timeout = timeout
        self.dry_run = dry_run
        self.session = requests.Session()

    # -------------------------------------------------------------- Embed組み立て

    def build_payload(self, job: Job, style: str | None = None) -> dict:
        t = self.target
        content, parts = styles.build(style or t.style, job, t)

        embed: dict = {
            "author": {
                "name": t.author_name,
                "icon_url": em.twemoji_url(em.STAR),
                "url": t.search_url,
            },
            "title": _truncate(f"{em.GEM}\u3000{job.title}", LIMIT_TITLE),
            "url": job.url,
            "color": t.accent_color,
            "description": _truncate(parts["description"], LIMIT_DESCRIPTION),
            # 「限定公開の仕事」などクライアント名が出ないカードもあるため、
            # その場合はフッターをカテゴリ名に切り替える
            "footer": {
                "text": _truncate(
                    f"Client・{job.client_label}" if job.client_name else t.label, LIMIT_FOOTER
                )
            },
        }
        # スキームの無いURLを渡すと Embed ごと 400 で弾かれるため念のため確認する
        if parts.get("fields"):
            embed["fields"] = [
                {**f, "value": _truncate(f["value"], LIMIT_FIELD_VALUE)} for f in parts["fields"]
            ]
        # スキームの無いURLを渡すと Embed ごと 400 で弾かれるため念のため確認する
        if job.client_avatar.startswith(("http://", "https://")):
            embed["thumbnail"] = {"url": job.client_avatar}

        return {
            "content": content,
            "username": t.bot_name,
            "avatar_url": LANCERS_ICON,
            "embeds": [embed],
            # Bot の投稿が @everyone などを実際に飛ばさないようにする
            "allowed_mentions": {"parse": []},
        }

    # ------------------------------------------------------------------ 送信

    def send(self, job: Job, style: str | None = None) -> bool:
        payload = self.build_payload(job, style)
        if self.dry_run:
            logger.info("[dry-run] %s / %s / %s", self.target.key, job.budget, job.title)
            return True

        for attempt in range(1, 4):
            try:
                response = self.session.post(
                    self.target.webhook_url, json=payload, timeout=self.timeout
                )
            except requests.RequestException as exc:
                logger.warning("Discord送信エラー (%s/3): %s", attempt, exc)
                time.sleep(2 * attempt)
                continue

            if response.status_code in (200, 204):
                return True
            if response.status_code == 429:
                retry_after = 1.0
                try:
                    retry_after = float(response.json().get("retry_after", 1.0))
                except (ValueError, AttributeError):
                    pass
                logger.info("Discordのレート制限中。%.1f秒待機します", retry_after)
                time.sleep(retry_after + 0.5)
                continue
            logger.error(
                "Discord送信失敗 status=%s body=%s", response.status_code, response.text[:300]
            )
            if 400 <= response.status_code < 500:
                return False  # ペイロード不正やWebhook削除はリトライしても無駄
            time.sleep(2 * attempt)
        return False
