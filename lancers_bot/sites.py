"""対応サイトの一覧。config.json の "site" で選ぶ。"""

from __future__ import annotations

from dataclasses import dataclass

from .coconala import CoconalaScraper
from .crowdworks import CrowdWorksScraper
from .scraper import BaseScraper, LancersScraper


@dataclass(frozen=True)
class Site:
    name: str
    scraper: type[BaseScraper]
    #: Webhook 投稿者のアイコン（各サイトのロゴ）
    icon_url: str


SITES: dict[str, Site] = {
    "lancers": Site(
        name="Lancers",
        scraper=LancersScraper,
        icon_url="https://static.lancers.jp/img/icon/lancers_logo200_200.png?v=3.0",
    ),
    "crowdworks": Site(
        name="CrowdWorks",
        scraper=CrowdWorksScraper,
        icon_url="https://crowdworks.jp/apple-touch-icon.png",
    ),
    "coconala": Site(
        name="ココナラ",
        scraper=CoconalaScraper,
        icon_url="https://coconala.com/apple-touch-icon.png",
    ),
}


def get_site(key: str) -> Site:
    return SITES[key]


def make_scraper(target) -> BaseScraper:
    """ターゲットに合ったスクレイパーを作る（ターゲットごとに別セッション）。"""
    return get_site(target.site).scraper(proxy=target.proxy)
