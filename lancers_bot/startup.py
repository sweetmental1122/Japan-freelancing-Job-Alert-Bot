"""起動のお知らせ。

画面を出さずに常駐するため、ダブルクリックしただけでは本当に動き出したのか分からない。
そこで起動直後、各チャンネルへ「起動しました」を1通ずつ送る。

ただ起動しただけでなく「実際にサイトから案件を取れているか」まで伝えたいので、
各カテゴリの最初の巡回が終わるのを待ってから、その結果を載せて送る。
最初の巡回でつまずいたカテゴリ（プロキシに断られた等）は、
あとで初めて取得できたときに「監視を始めました」を追加で1通送る。
"""

from __future__ import annotations

import logging
import socket
import time

from . import __version__
from . import emoji as em

logger = logging.getLogger(__name__)

#: 最初の巡回を待つ最長時間（秒）。これを過ぎたら確認中のまま送る。
FIRST_POLL_TIMEOUT = 45.0

COLOR_OK = 0x3BA55D       # 緑
COLOR_WARNING = 0xF0B232  # 黄


def status_line(watcher) -> str:
    """カテゴリ1つぶんの状態を1〜2行で表す。"""
    t = watcher.target
    interval = f"{t.poll_interval:g} 秒ごとに確認" + ("・プロキシ経由" if t.proxy else "")
    state = watcher.state
    if state == "ok":
        head = f"✅ 監視中（掲載 {watcher.watching} 件）"
        if watcher.seeded_on_start:
            head += "\n-# 初回起動のため、今出ている案件は記録のみ。次の新着から通知します"
    elif state == "proxy_down":
        head = "⚠️ プロキシにつながりません。つながり次第、自動で監視を始めます"
    elif state == "blocked":
        head = "⚠️ サイトにアクセスを拒否されました（403）。間隔を空けて再試行します"
    elif state == "rate_limited":
        head = "⚠️ サイトが混雑しています。間隔を空けて再試行します"
    elif state == "empty":
        head = "⚠️ 案件を取得できませんでした（通信エラーかページ構成の変更）"
    elif state == "error":
        head = "⚠️ 想定外のエラーが発生しました（logs のログを確認してください）"
    else:
        head = "⏳ 確認中"
    return f"{head}\n-# {interval}"


def _category(watcher) -> str:
    """'CrowdWorks / システム開発' -> 'システム開発'（チャンネル名でサイトは分かるため）。"""
    return watcher.target.label.split(" / ", 1)[-1]


def build_startup(watchers) -> tuple[str, str, int, list[dict], str]:
    """(タイトル, 本文, 色, フィールド, フッター) を返す。watchers は同じチャンネルのもの。"""
    all_ok = all(w.state == "ok" for w in watchers)
    site = watchers[0].site_name
    title = f"{em.GREEN_CIRCLE}　{site} の監視を開始しました" if all_ok else (
        f"{em.YELLOW_CIRCLE}　{site} の監視を開始しました（一部確認中）"
    )
    description = (
        "Bot が起動し、新着案件の確認を始めました。\n"
        "新しい案件が掲載されると、このチャンネルに通知します。"
    )
    fields = [
        {"name": _category(w), "value": status_line(w), "inline": False} for w in watchers
    ]
    footer = f"LancersBot v{__version__}・{socket.gethostname()}"
    return title, description, COLOR_OK if all_ok else COLOR_WARNING, fields, footer


def build_recovered(watcher) -> tuple[str, str, int]:
    """起動時につまずいたカテゴリが、初めて取得できたときのお知らせ。"""
    title = f"{em.GREEN_CIRCLE}　{_category(watcher)} の監視を開始しました"
    description = f"{status_line(watcher)}"
    return title, description, COLOR_OK


def group_by_channel(watchers) -> list[list]:
    """同じ Webhook（=同じチャンネル）のカテゴリをまとめる。設定ファイルの順を保つ。"""
    groups: dict[str, list] = {}
    for watcher in watchers:
        groups.setdefault(watcher.target.webhook_url, []).append(watcher)
    return list(groups.values())


def announce(watchers, stop_event) -> None:
    """最初の巡回を待って、チャンネルごとに起動のお知らせを送る（別スレッドで動かす）。"""
    deadline = time.monotonic() + FIRST_POLL_TIMEOUT
    for watcher in watchers:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or stop_event.is_set():
            break
        watcher.first_poll_done.wait(remaining)
    if stop_event.is_set():
        return

    for group in group_by_channel(watchers):
        title, description, color, fields, footer = build_startup(group)
        notifier = group[0].notifier
        payload = notifier.build_message(title, description, color, fields, footer)
        if notifier.post(payload):
            logger.info("[%s] 起動のお知らせを送りました", group[0].site_name)
        else:
            logger.error("[%s] 起動のお知らせを送れませんでした", group[0].site_name)
        # まだ取得できていないカテゴリは、取得できた時点で追加のお知らせを送る
        for watcher in group:
            if watcher.state != "ok":
                watcher.announce_when_ok = True
        time.sleep(0.5)


def announce_recovered(watcher) -> None:
    title, description, color = build_recovered(watcher)
    payload = watcher.notifier.build_message(title, description, color)
    if watcher.notifier.post(payload):
        logger.info("[%s] 監視開始のお知らせを送りました", watcher.target.key)
