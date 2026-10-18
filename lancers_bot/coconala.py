"""ココナラの「仕事を探す」（/requests）をスクレイピングする。

案件カードは HTML に描画済みなので、タイトル・予算・期限などはカードから読む。
ただしクライアント画像はカードでは遅延読み込み（``src=""``）なので、
ページ末尾の Nuxt の状態 ``window.__NUXT__=(function(a,b,...){return {...}}(値,...))``
から ``requestId`` ごとの ``resizableProfileIcon`` を取り出す。

Nuxt は同じ値が2回以上出ると関数の引数へ括り出す（``userIconPath:oG`` のように
変数名になる）ため、引数の並びを読んで変数を実際の値に戻している。
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime

from bs4 import BeautifulSoup

from .models import Job
from .scraper import JST, BaseScraper, remaining_to_date, with_params

logger = logging.getLogger(__name__)

BASE_URL = "https://coconala.com"
#: プロフィール画像の配信元（ココナラのフロントエンドの userIconURLV2 と同じ組み立て方）
IMAGE_HOST = "https://dplhqivlpbfks.cloudfront.net"
AVATAR_SIZE = 100

REQUEST_ID_RE = re.compile(r"/requests/(\d+)(?:[/?#]|$)")
#: 「2026年10月18日 日曜日 09:18」
POSTED_RE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")
#: 「（10月19日まで）」
UNTIL_RE = re.compile(r"(\d{1,2})月(\d{1,2})日まで")
_IDENT = r"[A-Za-z_$][\w$]*"
_VALUE = rf'"(?:[^"\\]|\\.)*"|{_IDENT}|-?\d+(?:\.\d+)?'


def avatar_url(path: str) -> str:
    """resizableProfileIcon（'/<hash>/original/<id>/<file>.png'）を画像URLにする。"""
    if not path or not path.startswith("/"):
        return ""
    return f"{IMAGE_HOST}/resize/coconala_profile/{AVATAR_SIZE}x{AVATAR_SIZE}{path}"


# --------------------------------------------------------------- Nuxt の状態


def _skip_string(text: str, i: int) -> int:
    """text[i] が引用符のとき、その文字列リテラルの直後の位置を返す。"""
    quote = text[i]
    i += 1
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == quote:
            return i + 1
        i += 1
    return i


def _matching(text: str, i: int) -> int:
    """text[i] の開き括弧に対応する閉じ括弧の位置を返す（文字列の中は無視）。"""
    pairs = {"(": ")", "[": "]", "{": "}"}
    stack = [pairs[text[i]]]
    i += 1
    while i < len(text) and stack:
        ch = text[i]
        if ch in "\"'`":
            i = _skip_string(text, i)
            continue
        if ch in pairs:
            stack.append(pairs[ch])
        elif ch == stack[-1]:
            stack.pop()
            if not stack:
                return i
        i += 1
    return -1


def _split_top_level(text: str) -> list[str]:
    """カンマ区切りを、括弧や文字列の中のカンマを無視して分割する。"""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(text):
        ch = text[i]
        if ch in "\"'`":
            i = _skip_string(text, i)
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
        i += 1
    parts.append(text[start:])
    return [p.strip() for p in parts]


def _literal(token: str):
    """JS のリテラル1つを Python の値にする。分からないものは None。"""
    token = token.strip()
    if token.startswith('"'):
        try:
            return json.loads(token)
        except json.JSONDecodeError:
            return None
    if token in ("true", "!0"):
        return True
    if token in ("false", "!1"):
        return False
    if re.fullmatch(r"-?\d+(?:\.\d+)?(?:e[+-]?\d+)?", token):
        return float(token) if any(c in token for c in ".e") else int(token)
    return None


def nuxt_state(html: str) -> tuple[str, dict]:
    """(関数本体, {変数名: 値}) を返す。見つからなければ ("", {})。"""
    start = html.find("window.__NUXT__=(function(")
    if start < 0:
        return "", {}
    params_open = html.index("(", start + len("window.__NUXT__=(function"))
    params_close = _matching(html, params_open)
    body_open = html.index("{", params_close)
    body_close = _matching(html, body_open)
    if params_close < 0 or body_close < 0 or html[body_close + 1] != "(":
        return "", {}
    args_close = _matching(html, body_close + 1)
    if args_close < 0:
        return "", {}

    names = _split_top_level(html[params_open + 1 : params_close])
    values = _split_top_level(html[body_close + 2 : args_close])
    variables = {name: _literal(value) for name, value in zip(names, values)}
    return html[body_open : body_close + 1], variables


def request_meta(html: str) -> dict[str, dict]:
    """requestId -> {"icon": ..., "user_id": ...} を Nuxt の状態から取り出す。"""
    try:
        body, variables = nuxt_state(html)
    except (ValueError, IndexError):
        return {}
    if not body:
        return {}

    def resolve(token: str):
        literal = _literal(token)
        if literal is not None:
            return literal
        return variables.get(token)

    meta: dict[str, dict] = {}
    # 案件ごとのオブジェクトは「requestId:」で始まるので、そこで区切って読む
    starts = [m for m in re.finditer(rf"\{{requestId:({_VALUE})", body)]
    for index, match in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(body)
        chunk = body[match.start() : end]
        request_id = resolve(match.group(1))
        if request_id is None:
            continue
        fields = {}
        for key in ("resizableProfileIcon", "userId"):
            found = re.search(rf"[{{,]{key}:({_VALUE})", chunk)
            fields[key] = resolve(found.group(1)) if found else None
        meta.setdefault(
            str(request_id),
            {"icon": fields["resizableProfileIcon"] or "", "user_id": fields["userId"]},
        )
    return meta


# --------------------------------------------------------------- スクレイパー


class CoconalaScraper(BaseScraper):
    """ココナラの仕事検索ページ（/requests/categories/<id>）。既定で新着順。"""

    site_name = "ココナラ"

    def build_url(self, search_url: str, page: int) -> str:
        add = [("page", str(page))] if page > 1 else []
        return with_params(search_url, ("page",), add)

    def parse(self, html: str) -> list[Job]:
        soup = BeautifulSoup(html, "lxml")
        meta = request_meta(html)
        if not meta:
            logger.debug("ココナラ: Nuxt の状態を読めませんでした（クライアント画像なしで続行）")
        now = datetime.now(JST)
        jobs: list[Job] = []
        for card in soup.select("div.c-searchItemWrapper"):
            try:
                job = self._parse_card(card, meta, now)
            except Exception:  # 1枚の崩れで全体を落とさない
                logger.exception("ココナラ: カードの解析に失敗しました")
                continue
            if job is not None:
                jobs.append(job)
        return jobs

    @staticmethod
    def _parse_card(card, meta: dict[str, dict], now: datetime) -> Job | None:
        title_link = card.select_one(".c-itemInfo_title a[href]")
        if title_link is None:
            return None
        match = REQUEST_ID_RE.search(title_link["href"])
        if match is None:
            return None
        job_id = match.group(1)
        info = meta.get(job_id, {})

        budget_el = card.select_one(".d-requestBudget")
        budget = re.sub(r"\s+", "", budget_el.get_text("", strip=True)) if budget_el else ""
        budget = budget.replace("〜", "～") or "要相談"

        name_el = card.select_one(".c-itemInfoUser_name")
        user_id = info.get("user_id")

        posted = ""
        created_el = card.select_one(".c-itemInfoUser_created span[title]")
        if created_el is not None:
            found = POSTED_RE.search(created_el["title"])
            if found:
                posted = "{:04d}-{:02d}-{:02d}".format(*map(int, found.groups()))

        return Job(
            job_id=job_id,
            title=re.sub(r"\s+", " ", title_link.get_text(" ", strip=True)) or "（タイトル取得失敗）",
            url=f"{BASE_URL}/requests/{job_id}",
            budget=budget,
            client_name=name_el.get_text(strip=True) if name_el else "",
            client_url=f"{BASE_URL}/users/{user_id}" if user_id else "",
            client_avatar=avatar_url(info.get("icon", "")),
            deadline=CoconalaScraper._deadline(card, now),
            posted=posted or now.strftime("%Y-%m-%d"),
        )

    @staticmethod
    def _deadline(card, now: datetime) -> str:
        """「（10月19日まで）」を優先し、無ければ「あと1日」から逆算する。"""
        date_el = card.select_one(".c-itemTileLine_remainingDate")
        if date_el is not None:
            found = UNTIL_RE.search(date_el.get_text(strip=True))
            if found:
                month, day = map(int, found.groups())
                # 年をまたぐ募集（12月に見た「1月5日まで」）は翌年扱い
                year = now.year + (1 if month < now.month else 0)
                return f"{year:04d}-{month:02d}-{day:02d}"
        days_el = card.select_one(".c-itemTileLine_remainingDays")
        return remaining_to_date(days_el.get_text("", strip=True) if days_el else "", now)
