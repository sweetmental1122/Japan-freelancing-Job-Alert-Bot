"""予算表記の変換テスト:  python -m unittest discover tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lancers_bot.formatting import format_budget, yen_to_japanese


class TestYenToJapanese(unittest.TestCase):
    def test_man_units(self):
        self.assertEqual(yen_to_japanese(1_000_000), "100万円")
        self.assertEqual(yen_to_japanese(3_000_000), "300万円")
        self.assertEqual(yen_to_japanese(10_000), "1万円")

    def test_below_man(self):
        self.assertEqual(yen_to_japanese(5_000), "5,000円")
        self.assertEqual(yen_to_japanese(999), "999円")

    def test_fraction_is_kept(self):
        self.assertEqual(yen_to_japanese(25_000), "2.5万円")


class TestFormatBudget(unittest.TestCase):
    def test_range(self):
        self.assertEqual(
            format_budget("1,000,000 円 ~ 3,000,000 円 / 固定"), ("100万円～300万円", "固定")
        )

    def test_upper_bound_only(self):
        self.assertEqual(format_budget("~ 5,000 円 / 固定"), ("～5,000円", "固定"))

    def test_lower_bound_only(self):
        self.assertEqual(format_budget("300,000 円 ~ / 固定"), ("30万円～", "固定"))

    def test_single_value(self):
        self.assertEqual(format_budget("50,000 円 / 固定"), ("5万円", "固定"))

    def test_negotiable(self):
        self.assertEqual(format_budget(""), ("要相談", ""))
        self.assertEqual(format_budget("要相談 / 固定"), ("要相談", "固定"))


if __name__ == "__main__":
    unittest.main()


class TestAbsoluteUrl(unittest.TestCase):
    """Discord は スキームの無いURLを受け付けないため、必ず絶対URLにする。"""

    def test_protocol_relative(self):
        from lancers_bot.scraper import absolute_url

        self.assertEqual(
            absolute_url("//static.lancers.jp/img/a.jpg"), "https://static.lancers.jp/img/a.jpg"
        )

    def test_root_relative(self):
        from lancers_bot.scraper import absolute_url

        self.assertEqual(absolute_url("/client/foo"), "https://www.lancers.jp/client/foo")

    def test_absolute_is_kept(self):
        from lancers_bot.scraper import absolute_url

        self.assertEqual(absolute_url("https://example.com/a.png"), "https://example.com/a.png")

    def test_empty_and_garbage(self):
        from lancers_bot.scraper import absolute_url

        self.assertEqual(absolute_url(""), "")
        self.assertEqual(absolute_url(None), "")
        self.assertEqual(absolute_url("javascript:alert(1)"), "")
