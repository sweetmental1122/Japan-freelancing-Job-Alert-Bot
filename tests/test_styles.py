"""どのデザインでも、画像にある項目が必ず全部見えることを保証する。

  python -m unittest discover tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lancers_bot import styles
from lancers_bot.config import Target
from lancers_bot.models import Job

TARGET = Target(
    key="system",
    label="システム開発・運用",
    accent_color=0x3BA55D,
    search_url="https://www.lancers.jp/work/search/system",
    webhook_url="https://discord.com/api/webhooks/1/x",
    author_name="New Projects",
    bot_name="Lancers bot",
    style="royal",
)

FULL = Job(
    job_id="5603435",
    title="業務管理システムの設計・開発のご依頼",
    url="https://www.lancers.jp/work/detail/5603435",
    budget="100万円～300万円",
    client_name="hiroya",
    client_username="miyawaki27",
    client_url="https://www.lancers.jp/client/miyawaki27",
    deadline="2026-09-23",
    posted="2026-09-21",
)

#: 「限定公開の仕事」のようにクライアントも期限も取れないカード
SPARSE = Job(
    job_id="5597019",
    title="限定公開の仕事",
    url="https://www.lancers.jp/work/detail/5597019",
    budget="10万円～20万円",
    posted="2026-09-21",
)


def _blob(style: str, job: Job) -> str:
    content, parts = styles.build(style, job, TARGET)
    text = content + parts["description"]
    for field in parts.get("fields", []):
        text += field["name"] + field["value"]
    return text


class TestAllStylesShowEverything(unittest.TestCase):
    def test_labels_present(self):
        for style in styles.STYLES:
            for job in (FULL, SPARSE):
                with self.subTest(style=style, job=job.job_id):
                    blob = _blob(style, job)
                    for label in ("Posted", "Deadline", "Client", "Link", "Copy URL"):
                        self.assertIn(label, blob)

    def test_values_present(self):
        for style in styles.STYLES:
            with self.subTest(style=style):
                blob = _blob(style, FULL)
                self.assertIn(FULL.budget, blob)
                self.assertIn(FULL.url, blob)
                self.assertIn(FULL.posted, blob)
                self.assertIn(FULL.deadline, blob)
                self.assertIn(FULL.client_url, blob)
                self.assertIn("miyawaki27", blob)

    def test_missing_values_become_dash(self):
        """値が無くても行を省略せず、— を出して必ず見えるようにする。"""
        for style in styles.STYLES:
            with self.subTest(style=style):
                self.assertIn("—", _blob(style, SPARSE))

    def test_unknown_style_falls_back(self):
        self.assertEqual(
            _blob("存在しない", FULL), _blob(styles.DEFAULT_STYLE, FULL)
        )


if __name__ == "__main__":
    unittest.main()
