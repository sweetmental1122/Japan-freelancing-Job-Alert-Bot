"""プロキシが一時的につながらないときの巡回間隔の動き。

  python -m unittest discover tests
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lancers_bot import cli, startup
from lancers_bot.config import Settings, Target
from lancers_bot.models import Job
from lancers_bot.scraper import ProxyUnavailable
from lancers_bot.state import SeenStore

TARGET = Target(
    key="crowdworks_system",
    label="CrowdWorks / システム開発",
    accent_color=0x2E8BE6,
    search_url="https://crowdworks.jp/public/jobs/group/development",
    webhook_url="https://discord.com/api/webhooks/1/x",
    author_name="New Projects",
    bot_name="CrowdWorks bot",
    style="neon",
    site="crowdworks",
    poll_interval=4.0,
    proxy="http://user:pass@127.0.0.1:1",
)
SETTINGS = Settings(
    targets=(TARGET,), poll_interval=4.0, pages_per_poll=1, max_notifications_per_poll=10,
    log_level="INFO",
)


class FlakyScraper:
    """指定した回数だけプロキシエラーを出し、その後は案件を返す。"""

    def __init__(self, failures: int) -> None:
        self.failures = failures

    def fetch_jobs(self, search_url, pages=1):
        if self.failures:
            self.failures -= 1
            raise ProxyUnavailable("Tunnel connection failed: 403 Forbidden")
        return [Job(job_id="1", title="t", url="https://crowdworks.jp/public/jobs/1", budget="1万円")]


class ProxyBackoffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.watcher = cli.TargetWatcher(TARGET, SETTINGS, dry_run=True)
        self.watcher.store = SeenStore(Path(self.tmp.name) / "seen.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_backs_off_then_recovers_immediately(self):
        self.watcher.scraper = FlakyScraper(failures=4)
        intervals = []
        for _ in range(4):
            self.watcher.poll()
            intervals.append(self.watcher.interval)
        # 8 -> 16 -> 30（上限）-> 30
        self.assertEqual(intervals, [8.0, 16.0, 30.0, 30.0])

        self.watcher.poll()  # つながった
        self.assertEqual(self.watcher.interval, 4.0)
        self.assertEqual(self.watcher.polls, 1)


class StartupMessageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _watcher(self, failures: int):
        watcher = cli.TargetWatcher(TARGET, SETTINGS, dry_run=True)
        watcher.store = SeenStore(Path(self.tmp.name) / f"seen{failures}.json")
        watcher.scraper = FlakyScraper(failures=failures)
        return watcher

    def test_all_ok(self):
        watcher = self._watcher(failures=0)
        watcher.poll()
        self.assertEqual(watcher.state, "ok")
        self.assertTrue(watcher.seeded_on_start)
        title, _, color, fields, footer = startup.build_startup([watcher])
        self.assertIn("CrowdWorks の監視を開始しました", title)
        self.assertNotIn("一部", title)
        self.assertEqual(color, startup.COLOR_OK)
        self.assertEqual(fields[0]["name"], "システム開発")
        self.assertIn("✅ 監視中（掲載 1 件）", fields[0]["value"])
        self.assertIn("プロキシ経由", fields[0]["value"])
        self.assertIn("LancersBot v", footer)

    def test_proxy_down_then_recovered(self):
        watcher = self._watcher(failures=1)
        watcher.poll()
        self.assertEqual(watcher.state, "proxy_down")
        title, _, color, fields, _ = startup.build_startup([watcher])
        self.assertIn("一部確認中", title)
        self.assertEqual(color, startup.COLOR_WARNING)
        self.assertIn("プロキシにつながりません", fields[0]["value"])

        sent = []
        watcher.notifier.post = lambda payload: sent.append(payload) or True
        watcher.announce_when_ok = True
        watcher.poll()
        self.assertEqual(watcher.state, "ok")
        self.assertEqual(len(sent), 1)
        self.assertIn("システム開発 の監視を開始しました", sent[0]["embeds"][0]["title"])
        watcher.poll()  # 2回目以降は送らない
        self.assertEqual(len(sent), 1)

    def test_groups_by_channel(self):
        a, b = self._watcher(0), self._watcher(0)
        other = cli.TargetWatcher(
            Target(**{**TARGET.__dict__, "key": "x", "webhook_url": "https://discord.com/api/webhooks/2/y"}),
            SETTINGS,
            dry_run=True,
        )
        groups = startup.group_by_channel([a, other, b])
        self.assertEqual([len(g) for g in groups], [2, 1])


if __name__ == "__main__":
    unittest.main()
