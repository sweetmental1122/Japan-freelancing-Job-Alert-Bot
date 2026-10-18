"""仕事検索ページのスクレイピング（共通部分と Lancers）。

CrowdWorks は crowdworks.py、ココナラは coconala.py にある。
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup

from .formatting import format_budget
from .models import Job

logger = logging.getLogger(__name__)

BASE_URL = "https://www.lancers.jp"
JST = timezone(timedelta(hours=9))

JOB_ID_RE = re.compile(r"/work/detail/(\d+)")
CLIENT_RE = re.compile(r"/client/([^/?#]+)")
REMAINING_RE = re.compile(r"あと\s*(\d+)\s*(日|時間|分)")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
)

#: PR枠（プロモーション枠）を示しうるクラス名・ラベル。
#: Lancers 側の表記が変わっても拾えるよう広めに持つ。
PR_CLASS_HINTS = ("--pr", "-pr", "promotion", "promoted", "advertisement", "is-ad")
PR_LABELS = {"PR", "ＰＲ", "広告", "スポンサー", "プロモーション"}


def absolute_url(url: str, base: str = BASE_URL) -> str:
    """サイトが返す相対URLを絶対URLにする。

    画像は ``//static.lancers.jp/...`` のようにスキームを省いた形で出ることがあり、
    そのまま Discord に渡すと Embed 全体が 400 で弾かれる。
    """
    url = (url or "").strip()
    if not url:
        return ""
    if url.startswith(("http://", "https://")):
        return url
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return base + url
    return ""


def with_params(url: str, drop: tuple[str, ...] = (), add: list[tuple[str, str]] | None = None) -> str:
    """URLのクエリから drop のキーを取り除き、add を付け足す。"""
    parsed = urlparse(url)
    params = parse_qsl(parsed.query, keep_blank_values=True)
    params = [(k, v) for k, v in params if k not in drop] + list(add or [])
    return urlunparse(parsed._replace(query=urlencode(params)))


def remaining_to_date(text: str, now: datetime) -> str:
    """「あと6日」「あと3時間」から期限の日付（YYYY-MM-DD）を求める。"""
    match = REMAINING_RE.search(text or "")
    if match is None:
        return ""
    value, unit = int(match.group(1)), match.group(2)
    delta = {"日": timedelta(days=value), "時間": timedelta(hours=value)}.get(
        unit, timedelta(minutes=value)
    )
    return (now + delta).strftime("%Y-%m-%d")


class ProxyUnavailable(Exception):
    """プロキシがつないでくれなかった（CONNECT が 403 など）。"""


class RateLimited(Exception):
    """サイト側から 429 / 403 / 503 を返された。"""

    def __init__(self, status: int) -> None:
        super().__init__(f"status={status}")
        self.status = status


class BaseScraper:
    """検索結果ページから案件を取り出す処理の共通部分。

    サイトごとに違うのは ``build_url`` と ``parse`` だけ。
    数秒おきの高頻度巡回を前提に、以下でコストを抑えている。

    * ``requests.Session`` による接続の再利用（TLSハンドシェイクを毎回やらない）
    * gzip 圧縮の受け入れ（Lancers なら1ページ約300KB → 約34KB）
    * 本文ハッシュが前回と同じならHTML解析をスキップ
    """

    #: ログに出すサイト名
    site_name = ""

    def __init__(self, timeout: int = 15, max_retries: int = 2, proxy: str = "") -> None:
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
                "Accept-Encoding": "gzip, deflate",
            }
        )
        if proxy:
            # 巡回元のIPが弾かれるサイト向けに、サイト単位でプロキシを通せるようにする
            self.session.proxies.update({"http": proxy, "https": proxy})
        self._last_hash: dict[str, str] = {}
        self._last_jobs: dict[str, list[Job]] = {}

    # ---------------------------------------------------------- サイトごとの部分

    def build_url(self, search_url: str, page: int) -> str:
        raise NotImplementedError

    def parse(self, html: str) -> list[Job]:
        raise NotImplementedError

    # ------------------------------------------------------------------ 取得

    def fetch_jobs(self, search_url: str, pages: int = 1) -> list[Job]:
        """検索URLから案件一覧を取得する。掲載位置ではなくカード全件を返す。"""
        jobs: list[Job] = []
        seen_ids: set[str] = set()
        for page in range(1, pages + 1):
            page_jobs = self._fetch_page(self.build_url(search_url, page))
            if not page_jobs:
                break
            for job in page_jobs:
                if job.job_id not in seen_ids:
                    seen_ids.add(job.job_id)
                    jobs.append(job)
            if page < pages:
                time.sleep(1.0)
        return jobs

    def _fetch_page(self, url: str) -> list[Job]:
        html = self._get(url)
        if html is None:
            return []
        digest = hashlib.sha1(html.encode("utf-8", "ignore")).hexdigest()
        if self._last_hash.get(url) == digest:
            # 内容が1バイトも変わっていない＝新着なし。解析を丸ごと省く。
            return self._last_jobs.get(url, [])
        jobs = self.parse(html)
        self._last_hash[url] = digest
        self._last_jobs[url] = jobs
        return jobs

    def _get(self, url: str) -> str | None:
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(url, timeout=self.timeout)
            except requests.exceptions.ProxyError as exc:
                # 住宅系プロキシは新しい接続の数に上限があり、超えると一定時間
                # 403 で断られる。断られた試行も数えられるので、すぐに何度も
                # 試し直すと逆に長引く。1度だけ試し直し、あとは呼び出し側で間隔を空ける
                if attempt < self.max_retries:
                    time.sleep(1.0)
                    continue
                raise ProxyUnavailable(str(exc)) from exc
            except requests.RequestException as exc:
                logger.warning("取得エラー (%s/%s): %s", attempt, self.max_retries, exc)
                if attempt < self.max_retries:
                    time.sleep(1.0 * attempt)
                continue

            if response.status_code == 200:
                return response.text
            if response.status_code in (403, 429, 503):
                # アクセス過多として扱い、呼び出し側で間隔を広げてもらう
                raise RateLimited(response.status_code)
            logger.warning("取得失敗 status=%s url=%s", response.status_code, url)
            if attempt < self.max_retries:
                time.sleep(1.0 * attempt)
        return None


class LancersScraper(BaseScraper):
    """Lancers の仕事検索ページ。"""

    site_name = "Lancers"

    def build_url(self, search_url: str, page: int) -> str:
        """検索URLに「新着順」とページ番号を付与する。

        既定の並び順は「おすすめ順」で、掲載が古い案件が上位に混ざる。
        新着順に固定しておくと取りこぼしが減る（PR枠対策は state 側でも行う）。
        """
        add = [("sort", "started")]
        if page > 1:
            add.append(("page", str(page)))
        return with_params(search_url, ("sort", "page"), add)

    # ------------------------------------------------------------------ 解析

    def parse(self, html: str) -> list[Job]:
        soup = BeautifulSoup(html, "lxml")
        # 「.p-search-job-media」は検索結果本体のカード。
        # ページ上部の「新着の仕事」カルーセル（.p-search-job__latest-*）は
        # 別セレクタなので、ここでは自然に除外される。
        jobs: list[Job] = []
        for card in soup.select("div.p-search-job-media"):
            try:
                job = self._parse_card(card)
            except Exception:  # 1枚の崩れで全体を落とさない
                logger.exception("カードの解析に失敗しました")
                continue
            if job is not None:
                jobs.append(job)
        return jobs

    def _parse_card(self, card) -> Job | None:
        title_link = card.select_one("a.p-search-job-media__title")
        if title_link is None or not title_link.get("href"):
            return None
        match = JOB_ID_RE.search(title_link["href"])
        if match is None:
            return None
        job_id = match.group(1)

        # タイトル要素は NEW / 初回 などのバッジ <ul> を含むので、それを除いて取り出す
        title = "".join(
            node.get_text(" ", strip=True) if hasattr(node, "get_text") else str(node).strip()
            for node in title_link.contents
            if getattr(node, "name", None) != "ul"
        ).strip()
        title = re.sub(r"\s+", " ", title) or "（タイトル取得失敗）"

        price_el = card.select_one(".p-search-job-media__price")
        budget, _ = format_budget(price_el.get_text(" ", strip=True) if price_el else "")

        client_link = card.select_one(".p-search-job-media__avatar-note a")
        avatar_img = card.select_one(".p-search-job-media__avatar img")
        client_href = client_link.get("href", "") if client_link else ""
        client_match = CLIENT_RE.search(client_href)

        now = datetime.now(JST)
        remaining_el = card.select_one(".p-search-job-media__time-remaining")
        return Job(
            job_id=job_id,
            title=title,
            url=f"{BASE_URL}/work/detail/{job_id}",
            budget=budget,
            client_name=client_link.get_text(strip=True) if client_link else "",
            client_username=client_match.group(1) if client_match else "",
            client_url=absolute_url(client_href),
            client_avatar=absolute_url(avatar_img.get("src", "")) if avatar_img else "",
            # Lancers は検索結果に期限の日付そのものを出さないため、残り時間から逆算する
            deadline=remaining_to_date(
                remaining_el.get_text(strip=True) if remaining_el else "", now
            ),
            posted=now.strftime("%Y-%m-%d"),
            is_pr=self._detect_pr(card),
        )

    @staticmethod
    def _detect_pr(card) -> bool:
        """PR枠（クライアントが上位固定するために出稿した枠）かどうか。"""
        classes = " ".join(card.get("class") or []).lower()
        if any(hint in classes for hint in PR_CLASS_HINTS):
            return True
        for el in card.select(
            ".p-search-job-media__tag, .c-badge__text, .p-search-job-media__tag-list"
        ):
            if el.get_text(strip=True) in PR_LABELS:
                return True
        return False
