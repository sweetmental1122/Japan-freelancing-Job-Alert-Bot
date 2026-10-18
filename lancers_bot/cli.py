"""巡回ループとコマンドラインインターフェース。"""

from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import random
import signal
import sys
import threading
import time
from datetime import datetime

from . import single_instance, startup, winui
from .config import DATA_DIR, LOG_DIR, ConfigError, Settings, Target, is_frozen, load_settings
from .discord_notifier import DiscordNotifier
from .models import Job
from .scraper import ProxyUnavailable, RateLimited
from .sites import get_site, make_scraper
from .state import SeenStore

logger = logging.getLogger("lancers_bot")

#: 全ワーカー共通の停止フラグ。
stop_event = threading.Event()

#: 429/403 を受けたときに巡回間隔を伸ばす倍率と、その上限。
BACKOFF_FACTOR = 3.0
BACKOFF_MAX_SECONDS = 120.0
#: プロキシに断られたときの巡回間隔の上限。プロキシの制限は数十秒で解けるので短めにする。
PROXY_BACKOFF_MAX_SECONDS = 30.0
#: 変化がないときに INFO ログを出す間隔（秒）。高頻度巡回でログが溢れないように。
HEARTBEAT_SECONDS = 300
#: 稼働状況ファイル（data/status.json）を書き直す最短間隔（秒）。
STATUS_WRITE_SECONDS = 30
#: このファイルが作られたら安全に終了する（画面を持たない常駐を止めるため）。
STOP_FILENAME = "STOP"


def report_error(message: str) -> None:
    """コンソールがあれば標準エラーへ、無ければメッセージボックスで知らせる。

    バックグラウンド常駐（console=False）だと画面に何も出ないため、
    起動できなかった理由だけは必ず見えるようにする。
    """
    if winui.has_console():
        print(f"\n[エラー]\n{message}\n", file=sys.stderr)
        if is_frozen():
            try:
                input("終了するには Enter キーを押してください...")
            except (EOFError, KeyboardInterrupt, OSError):
                pass
        return
    winui.error_box(message)


def _install_signal_handlers() -> None:
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, _handle_signal)
        except (ValueError, OSError):  # Windows で未対応のシグナル
            pass


def _handle_signal(signum, _frame) -> None:
    logger.info("シグナル %s を受信しました。巡回を終了します。", signum)
    stop_event.set()


def stop_file_path():
    return DATA_DIR / STOP_FILENAME


def clear_stop_file() -> None:
    """起動時に消し残しの停止ファイルを片付ける。"""
    try:
        stop_file_path().unlink(missing_ok=True)
    except OSError:
        pass


def stop_requested() -> bool:
    """停止ファイルが作られていたら True。

    画面を持たないバックグラウンド常駐は Ctrl+C を受け取れないため、
    「停止.bat」がこのファイルを作ることで安全に終了させる。
    """
    try:
        if stop_file_path().exists():
            stop_file_path().unlink(missing_ok=True)
            return True
    except OSError:
        pass
    return False


def setup_logging(level: str) -> None:
    LOG_DIR.mkdir(exist_ok=True)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    handlers: list[logging.Handler] = []

    file_handler = logging.handlers.RotatingFileHandler(
        LOG_DIR / "lancers_bot.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    handlers.append(file_handler)

    # console=False でビルドした exe では sys.stdout が None になる
    if sys.stdout is not None:
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(formatter)
        handlers.append(stream)

    root = logging.getLogger()
    root.setLevel(getattr(logging, level, logging.INFO))
    root.handlers = handlers
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def _sort_key(job: Job) -> int:
    """案件IDは採番順なので、古い順に並べて通知すると時系列が自然になる。"""
    try:
        return int(job.job_id)
    except ValueError:
        return 0


class TargetWatcher:
    """検索URL1本ぶんの監視。ターゲットごとに独立したセッションと状態を持つ。"""

    def __init__(self, target: Target, settings: Settings, dry_run: bool = False) -> None:
        self.target = target
        self.settings = settings
        self.site_name = get_site(target.site).name
        self.scraper = make_scraper(target)
        self.notifier = DiscordNotifier(target, dry_run=dry_run)
        self.store = SeenStore(target.state_path)
        self.interval = target.poll_interval
        self._blocked_warned = False
        self._proxy_down_since = 0.0
        #: 直近の巡回結果（ok / proxy_down / blocked / rate_limited / empty / error）。
        #: 起動のお知らせに載せる。
        self.state = "pending"
        #: 最初の巡回が終わったら立つ（起動のお知らせはこれを待つ）。
        self.first_poll_done = threading.Event()
        #: 今回の起動で、掲載中の案件を「既知」として記録しただけか。
        self.seeded_on_start = False
        #: 起動時に取得できなかったので、取得できた時点でお知らせを送る。
        self.announce_when_ok = False
        self.polls = 0
        self.notified = 0
        self.watching = 0
        # 最初の巡回で1度だけ「動き出した」ことをログに残したいので 0 から始める
        self._last_heartbeat = 0.0
        self._last_status_write = 0.0

    # ------------------------------------------------------------------ 巡回

    def poll(self, seed_only: bool = False) -> int:
        """1回巡回して、通知した件数を返す。"""
        try:
            jobs = self.scraper.fetch_jobs(
                self.target.search_url, pages=self.settings.pages_per_poll
            )
        except ProxyUnavailable as exc:
            self.state = "proxy_down"
            self.interval = min(max(self.interval * 2, 8.0), PROXY_BACKOFF_MAX_SECONDS)
            if not self._proxy_down_since:
                self._proxy_down_since = time.monotonic()
                logger.warning(
                    "[%s] プロキシにつながりません。つながるまで最大 %.0f 秒おきに試します: %s",
                    self.target.key,
                    PROXY_BACKOFF_MAX_SECONDS,
                    exc,
                )
            else:
                logger.debug("[%s] プロキシにまだつながりません", self.target.key)
            return 0
        except RateLimited as exc:
            self.state = "blocked" if exc.status == 403 else "rate_limited"
            self.interval = min(self.interval * BACKOFF_FACTOR, BACKOFF_MAX_SECONDS)
            logger.warning(
                "[%s] %s が %s を返しました。巡回間隔を %.1f 秒へ広げます",
                self.target.key,
                self.site_name,
                exc.status,
                self.interval,
            )
            if exc.status == 403 and self.interval >= BACKOFF_MAX_SECONDS and not self._blocked_warned:
                # 間隔を最大まで広げても 403 のまま＝このPCのIPアドレス自体が拒否されている
                self._blocked_warned = True
                logger.error(
                    "[%s] %s へのアクセスが拒否され続けています。このPCのIPアドレスが"
                    "ブロックされている可能性があります（VPS・データセンターのIPは弾かれやすい）。"
                    " 自宅回線のPCで動かすか、.env の PROXY_%s にプロキシを設定してください。",
                    self.target.key,
                    self.site_name,
                    self.target.site.upper(),
                )
            return 0

        self.polls += 1
        self._blocked_warned = False
        if self._proxy_down_since:
            logger.info(
                "[%s] プロキシにつながりました（%.0f 秒間つながりませんでした）",
                self.target.key,
                time.monotonic() - self._proxy_down_since,
            )
            self._proxy_down_since = 0.0
            # 落ちていた間の遅れを取り戻すため、すぐ本来の間隔に戻す
            self.interval = self.target.poll_interval
        # 正常に取れたら間隔を少しずつ本来の値へ戻す
        if self.interval > self.target.poll_interval:
            self.interval = max(self.target.poll_interval, self.interval / 1.5)

        if not jobs:
            self.state = "empty"
            logger.warning("[%s] 案件を1件も取得できませんでした", self.target.key)
            return 0

        self.watching = len(jobs)
        self.state = "ok"

        # 初回起動時（または --seed 指定時）は、いま載っている案件を
        # まとめて「既知」にするだけで通知しない。
        # これで PR枠として上位固定されている既存案件を新着と誤認しなくなる。
        if self.store.is_first_run or seed_only:
            self.seeded_on_start = True
            self.store.mark_all(job.job_id for job in jobs)
            self.store.finish_initialization()
            self.store.save()
            logger.info(
                "[%s] 現在の %d 件を既知として登録しました（通知なし）",
                self.target.key,
                len(jobs),
            )
            self._announce_if_recovered()
            return 0

        self._announce_if_recovered()

        # 掲載位置は当てにしない。PR枠は古い案件でも最上部に固定されるため、
        # 「未知のIDかどうか」だけで新着を判定する。
        new_jobs = sorted((job for job in jobs if job.job_id not in self.store), key=_sort_key)
        if not new_jobs:
            self._heartbeat(len(jobs))
            return 0

        limit = self.settings.max_notifications_per_poll
        if len(new_jobs) > limit:
            logger.warning(
                "[%s] 新着 %d 件のうち、新しい %d 件のみ通知します",
                self.target.key,
                len(new_jobs),
                limit,
            )
            self.store.mark_all(job.job_id for job in new_jobs[:-limit])
            new_jobs = new_jobs[-limit:]

        sent = 0
        for index, job in enumerate(new_jobs):
            if job.is_pr:
                logger.info("[%s] PR枠として掲載されている案件です: %s", self.target.key, job.url)
            if self.notifier.send(job):
                self.store.mark(job.job_id)
                sent += 1
                self.notified += 1
                logger.info("[%s] 通知: %s / %s", self.target.key, job.budget, job.title)
            else:
                logger.error("[%s] 通知に失敗しました: %s", self.target.key, job.url)
            if index < len(new_jobs) - 1:
                time.sleep(0.8)  # Webhook のレート制限に余裕を持たせる

        self.store.save()
        return sent

    def _announce_if_recovered(self) -> None:
        """起動時に取得できなかったカテゴリが、初めて取得できたことを知らせる。"""
        if self.announce_when_ok:
            self.announce_when_ok = False
            startup.announce_recovered(self)

    def _heartbeat(self, watching: int) -> None:
        now = time.monotonic()
        if now - self._last_heartbeat < HEARTBEAT_SECONDS:
            logger.debug("[%s] 新着なし（監視中 %d 件）", self.target.key, watching)
            return
        self._last_heartbeat = now
        logger.info(
            "[%s] 稼働中：監視 %d 件 / 巡回 %d 回 / 通知 %d 件 / 間隔 %.1f 秒",
            self.target.key,
            watching,
            self.polls,
            self.notified,
            self.interval,
        )

    def write_status(self) -> None:
        """稼働状況を data/status_<key>.json に書き出す。

        画面を出さずに常駐するため、動いているかどうかを
        ファイルの更新時刻と中身で確認できるようにしておく。
        """
        now = time.monotonic()
        if now - self._last_status_write < STATUS_WRITE_SECONDS:
            return
        self._last_status_write = now
        payload = {
            "target": self.target.key,
            "site": self.site_name,
            "label": self.target.label,
            "last_check": datetime.now().astimezone().isoformat(timespec="seconds"),
            "watching": self.watching,
            "polls": self.polls,
            "notified": self.notified,
            "interval_seconds": round(self.interval, 1),
        }
        try:
            path = DATA_DIR / f"status_{self.target.key}.json"
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            logger.debug("稼働状況ファイルを書けませんでした", exc_info=True)

    # ------------------------------------------------------------ ループ本体

    def run_forever(self, start_delay: float = 0.0) -> None:
        if start_delay:
            stop_event.wait(start_delay)
        while not stop_event.is_set():
            started = time.monotonic()
            try:
                self.poll()
            except Exception:
                self.state = "error"
                logger.exception("[%s] 巡回中に想定外のエラーが発生しました", self.target.key)
                self.interval = min(self.interval * BACKOFF_FACTOR, BACKOFF_MAX_SECONDS)
            self.first_poll_done.set()
            self.write_status()
            # 取得にかかった時間を差し引き、実効間隔を一定に保つ
            elapsed = time.monotonic() - started
            wait = max(0.5, self.interval - elapsed) + random.uniform(0, 0.4)
            stop_event.wait(wait)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lancers-bot",
        description="Lancers / CrowdWorks / ココナラの新着案件を監視して Discord に通知します。",
    )
    parser.add_argument("--once", action="store_true", help="1回だけ巡回して終了する")
    parser.add_argument(
        "--dry-run", action="store_true", help="Discordへ送信せず、内容をログに出すだけ"
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="現在掲載中の案件を通知せず既知として登録し直す（初期化）",
    )
    parser.add_argument(
        "--reset", action="store_true", help="保存済みの通知履歴を削除して終了する"
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="実際の最新案件1件を各チャンネルへ送り、通知の見た目を確認する",
    )
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
    except ConfigError as exc:
        report_error(str(exc))
        return 1
    setup_logging(settings.log_level)

    if args.reset:
        for target in settings.targets:
            target.state_path.unlink(missing_ok=True)
            logger.info("[%s] 通知履歴を削除しました", target.key)
        return 0

    for skipped in settings.skipped:
        logger.warning("Webhook が未設定のため監視しません: %s", skipped)

    if args.preview:
        for target in settings.targets:
            try:
                jobs = make_scraper(target).fetch_jobs(target.search_url, pages=1)
            except RateLimited as exc:
                logger.error("[%s] サイトが %s を返しました", target.key, exc.status)
                continue
            except ProxyUnavailable as exc:
                logger.error("[%s] プロキシにつながりませんでした: %s", target.key, exc)
                continue
            if not jobs:
                logger.error("[%s] プレビュー用の案件を取得できませんでした", target.key)
                continue
            DiscordNotifier(target, dry_run=args.dry_run).send(jobs[0])
            logger.info("[%s] プレビューを送信しました", target.key)
        return 0

    watchers = [TargetWatcher(t, settings, dry_run=args.dry_run) for t in settings.targets]

    if args.once or args.seed:
        for watcher in watchers:
            watcher.poll(seed_only=args.seed)
        return 0

    if not single_instance.acquire(DATA_DIR):
        report_error(
            "LancersBot は既に起動しています。\n\n"
            "二重に通知されるのを防ぐため、今回の起動は中止しました。\n"
            "動いているか確認したいときは、タスクマネージャーの\n"
            "「詳細」タブで LancersBot.exe を探してください。"
        )
        return 1

    _install_signal_handlers()

    logger.info("監視を開始します（対象 %d 件）", len(watchers))
    for watcher in watchers:
        logger.info(
            "  - [%s] %s（巡回間隔 %.1f 秒%s）",
            watcher.target.key,
            watcher.target.label,
            watcher.target.poll_interval,
            "・プロキシ経由" if watcher.target.proxy else "",
        )

    # 各ターゲットを別スレッドで回し、同じサイトの中で開始時刻をずらして
    # 同じ瞬間に同じサイトへ同時アクセスしないようにする
    threads = []
    per_site: dict[str, list[TargetWatcher]] = {}
    for watcher in watchers:
        per_site.setdefault(watcher.target.site, []).append(watcher)
    for group in per_site.values():
        stagger = group[0].target.poll_interval / len(group)
        for index, watcher in enumerate(group):
            thread = threading.Thread(
                target=watcher.run_forever,
                args=(index * stagger,),
                name=f"watch-{watcher.target.key}",
                daemon=True,
            )
            thread.start()
            threads.append(thread)

    if settings.notify_startup:
        threading.Thread(
            target=startup.announce, args=(watchers, stop_event), name="announce", daemon=True
        ).start()

    clear_stop_file()
    try:
        while not stop_event.is_set():
            stop_event.wait(0.5)
            if stop_requested():
                logger.info("停止の指示を受け取りました。巡回を終了します。")
                stop_event.set()
    except KeyboardInterrupt:
        stop_event.set()

    for thread in threads:
        thread.join(timeout=10)
    for watcher in watchers:
        watcher.store.save()

    logger.info("監視を終了しました")
    return 0


def run() -> int:
    """例外を握って必ずメッセージを見せるラッパー（exe のエントリポイント）。"""
    try:
        return main()
    except KeyboardInterrupt:
        stop_event.set()
        return 0
    except Exception as exc:
        logging.getLogger("lancers_bot").exception("致命的なエラーで終了します")
        report_error(
            f"予期しないエラーで停止しました。\n\n{type(exc).__name__}: {exc}\n\n"
            f"詳しい内容は次のファイルを確認してください。\n{LOG_DIR / 'lancers_bot.log'}"
        )
        return 1
