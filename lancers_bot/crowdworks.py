"""CrowdWorks の仕事検索ページをスクレイピングする。

検索結果は HTML のカードではなく、``<div id="vue-container" data="...">`` に
JSON で丸ごと埋め込まれている（Vue がそれを描画する）。::

    {"searchResult": {
        "job_offers": [{
            "job_offer": {"id": 13456537, "title": "...", "expired_on": "2026-09-30",
                          "last_released_at": "2026-09-16T13:05:00+09:00", ...},
            "payment":   {"fixed_price_payment": {"min_budget": 1000000.0, "max_budget": 0.0}},
            "client":    {"user_id": 1347773, "username": "...",
                          "user_picture_url": "/attachments/50458089.png?height=27&width=27"}
        }, ...],
        "pr_diamond": [...], "pr_platinum": [...], "pr_gold": [...]   # PR枠（古い案件の上位固定）
    }}

PR枠は ``job_offers`` とは別の配列なので、``job_offers`` だけを見れば自然に除外できる。
"""

from __future__ import annotations

import json
import logging
import re

from bs4 import BeautifulSoup

from .formatting import yen_to_japanese
from .models import Job
from .scraper import BaseScraper, absolute_url, with_params

logger = logging.getLogger(__name__)

BASE_URL = "https://crowdworks.jp"
#: クライアント画像は 27x27 で返ってくるので、Embed のサムネイル向けに大きくする
AVATAR_SIZE = 100
_SIZE_RE = re.compile(r"\b(height|width)=\d+")


def _yen(value) -> int:
    try:
        return int(float(value or 0))
    except (TypeError, ValueError):
        return 0


def _range(low: int, high: int, unit: str = "") -> str:
    """(10000, 50000) -> '1万円～5万円'。0 は「指定なし」とみなす。"""
    if low and high and low != high:
        text = f"{yen_to_japanese(low)}～{yen_to_japanese(high)}"
    elif low and high:
        text = yen_to_japanese(low)
    elif low:
        text = f"{yen_to_japanese(low)}～"
    elif high:
        text = f"～{yen_to_japanese(high)}"
    else:
        return ""
    return f"{text}{unit}"


def format_payment(payment: dict) -> str:
    """CrowdWorks の payment オブジェクトを「50万円～100万円」形式にする。"""
    payment = payment or {}
    if "fixed_price_payment" in payment:
        p = payment["fixed_price_payment"] or {}
        return _range(_yen(p.get("min_budget")), _yen(p.get("max_budget"))) or "要相談"
    if "hourly_payment" in payment:
        p = payment["hourly_payment"] or {}
        text = _range(_yen(p.get("min_hourly_wage")), _yen(p.get("max_hourly_wage")))
        return f"時給 {text}" if text else "時給 要相談"
    if "fixed_price_writing_payment" in payment:
        p = payment["fixed_price_writing_payment"] or {}
        price = _yen(p.get("article_price"))
        return f"1記事 {yen_to_japanese(price)}" if price else "要相談"
    if "task_payment" in payment:
        p = payment["task_payment"] or {}
        price = _yen(p.get("task_price"))
        return f"1件 {yen_to_japanese(price)}" if price else "要相談"
    if "competition_payment" in payment:
        p = payment["competition_payment"] or {}
        price = _yen(p.get("competition_price"))
        return f"コンペ {yen_to_japanese(price)}" if price else "コンペ"
    return "要相談"


def avatar_url(path: str) -> str:
    """'/attachments/1.png?height=27&width=27' -> 'https://crowdworks.jp/attachments/1.png?height=100&width=100'"""
    url = absolute_url(path, BASE_URL)
    if not url:
        return ""
    return _SIZE_RE.sub(lambda m: f"{m.group(1)}={AVATAR_SIZE}", url)


class CrowdWorksScraper(BaseScraper):
    """CrowdWorks の仕事検索ページ（/public/jobs/group/... や /public/jobs/search）。"""

    site_name = "CrowdWorks"

    def build_url(self, search_url: str, page: int) -> str:
        """「新着順」とページ番号を付与する。既定は「おすすめ順」で古い案件が混ざるため。"""
        add = [("order", "new")]
        if page > 1:
            add.append(("page", str(page)))
        return with_params(search_url, ("order", "page"), add)

    def parse(self, html: str) -> list[Job]:
        soup = BeautifulSoup(html, "lxml")
        container = soup.select_one("#vue-container[data]")
        if container is None:
            logger.warning("CrowdWorks: 検索結果のデータが見つかりません（ページ構成が変わった可能性）")
            return []
        try:
            data = json.loads(container["data"])
        except (json.JSONDecodeError, TypeError):
            logger.exception("CrowdWorks: 検索結果のJSONを読めませんでした")
            return []

        offers = (data.get("searchResult") or {}).get("job_offers") or []
        jobs: list[Job] = []
        for item in offers:
            try:
                job = self._parse_offer(item)
            except Exception:  # 1件の崩れで全体を落とさない
                logger.exception("CrowdWorks: 案件の解析に失敗しました")
                continue
            if job is not None:
                jobs.append(job)
        return jobs

    @staticmethod
    def _parse_offer(item: dict) -> Job | None:
        offer = item.get("job_offer") or {}
        job_id = str(offer.get("id") or "")
        if not job_id.isdigit():
            return None
        client = item.get("client") or {}
        user_id = client.get("user_id")
        return Job(
            job_id=job_id,
            title=re.sub(r"\s+", " ", offer.get("title") or "").strip() or "（タイトル取得失敗）",
            url=f"{BASE_URL}/public/jobs/{job_id}",
            budget=format_payment(item.get("payment") or {}),
            client_name=(client.get("username") or "").strip(),
            client_url=f"{BASE_URL}/public/employers/{user_id}" if user_id else "",
            client_avatar=avatar_url(client.get("user_picture_url") or ""),
            deadline=(offer.get("expired_on") or "")[:10],
            posted=(offer.get("last_released_at") or "")[:10],
        )
