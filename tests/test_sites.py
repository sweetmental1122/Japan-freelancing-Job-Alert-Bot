"""CrowdWorks / ココナラの解析。実際のページ構成を縮めたHTMLで確かめる。

  python -m unittest discover tests
"""

import html
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lancers_bot import coconala, crowdworks
from lancers_bot.scraper import JST

# ------------------------------------------------------------------ CrowdWorks

CW_DATA = {
    "isMobile": False,
    "searchResult": {
        "job_offers": [
            {
                "job_offer": {
                    "id": 13456537,
                    "title": "業務管理システムの開発",
                    "expired_on": "2026-09-30",
                    "last_released_at": "2026-09-16T13:05:00+09:00",
                },
                "payment": {"fixed_price_payment": {"min_budget": 500000.0, "max_budget": 1000000.0}},
                "client": {
                    "user_id": 1347773,
                    "username": "クラウドワークス テック",
                    "user_picture_url": "/attachments/50458089.png?height=27&width=27",
                },
            },
            {
                "job_offer": {"id": 13436557, "title": "アンケート", "expired_on": "2026-09-10",
                              "last_released_at": "2026-09-09T04:28:58+09:00"},
                "payment": {"hourly_payment": {"min_hourly_wage": 2000, "max_hourly_wage": 3000}},
                "client": {"user_id": 7192664, "username": "hana002", "user_picture_url": ""},
            },
        ],
        # PR枠は古い案件の上位固定なので通知対象にしない
        "pr_diamond": [{"job_offer": {"id": 13386811, "title": "PR枠の案件"}}],
    },
}
CW_HTML = f'<html><body><div id="vue-container" data="{html.escape(json.dumps(CW_DATA))}"></div></body></html>'


class CrowdWorksTest(unittest.TestCase):
    def setUp(self):
        self.jobs = crowdworks.CrowdWorksScraper().parse(CW_HTML)

    def test_only_regular_offers(self):
        self.assertEqual([j.job_id for j in self.jobs], ["13456537", "13436557"])

    def test_fields(self):
        job = self.jobs[0]
        self.assertEqual(job.url, "https://crowdworks.jp/public/jobs/13456537")
        self.assertEqual(job.budget, "50万円～100万円")
        self.assertEqual(job.client_name, "クラウドワークス テック")
        self.assertEqual(job.client_url, "https://crowdworks.jp/public/employers/1347773")
        self.assertEqual(
            job.client_avatar, "https://crowdworks.jp/attachments/50458089.png?height=100&width=100"
        )
        self.assertEqual(job.deadline, "2026-09-30")
        self.assertEqual(job.posted, "2026-09-16")

    def test_missing_avatar(self):
        self.assertEqual(self.jobs[1].client_avatar, "")

    def test_payments(self):
        f = crowdworks.format_payment
        self.assertEqual(f({"fixed_price_payment": {"min_budget": 1000000.0, "max_budget": 0.0}}), "100万円～")
        self.assertEqual(f({"fixed_price_payment": {"min_budget": None, "max_budget": 5.0}}), "～5円")
        self.assertEqual(f({"hourly_payment": {"min_hourly_wage": 2000, "max_hourly_wage": 3000}}),
                         "時給 2,000円～3,000円")
        self.assertEqual(f({"fixed_price_writing_payment": {"article_price": 1500.0}}), "1記事 1,500円")
        self.assertEqual(f({"task_payment": {"task_price": 27.0}}), "1件 27円")
        self.assertEqual(f({"competition_payment": {"competition_price": 77000}}), "コンペ 7.7万円")
        self.assertEqual(f({}), "要相談")

    def test_page_without_data(self):
        self.assertEqual(crowdworks.CrowdWorksScraper().parse("<html></html>"), [])

    def test_build_url_sorts_by_new(self):
        url = crowdworks.CrowdWorksScraper().build_url(
            "https://crowdworks.jp/public/jobs/group/development", 2
        )
        self.assertEqual(url, "https://crowdworks.jp/public/jobs/group/development?order=new&page=2")


# -------------------------------------------------------------------- ココナラ


def _card(request_id: int, title: str, name: str, budget: str) -> str:
    return f"""
<div class="c-searchItemWrapper">
  <a href="/requests/{request_id}" class="c-searchItem_detailLink"></a>
  <div class="c-itemInfo_title"><a href="https://coconala.com/requests/{request_id}">
    {title}
  </a></div>
  <div class="c-itemInfoUser">
    <div class="c-itemInfoUser_icon"><img src="" class="d-userIcon"></div>
    <div class="c-itemInfoUser_name"><span>{name}</span></div>
    <div class="c-itemInfoUser_created"><span>投稿日時：</span>
      <span title="2026年10月18日 日曜日 09:18">33分前</span></div>
  </div>
  <div class="d-requestBudget"><span><span class="d-requestBudget_emphasis">{budget}</span>円</span></div>
  <div class="c-itemTileLine_remainingDays">あと<span>1</span>日</div>
  <div class="c-itemTileLine_remainingDate isPC">（10月19日まで）</div>
</div>"""


# Nuxt は重複する値を関数の引数に括り出す（oG = 2件で同じアイコン、c = 空文字）
COCO_HTML = (
    "<html><body>"
    + _card(5331475, "画像データのAI変換", "design factory YY", "5千")
    + _card(5331468, "アイコン制作", "eMusgr", "1万")
    + _card(5331463, "コーデ提案", "0natsu0", "3千")
    + "</body><script>window.__NUXT__=(function(a,b,c,oG){return {state:{requests:{search:"
    '{total:3,requestsList:['
    '{requestId:5331475,title:"画像データのAI変換",userId:4728424,userName:"design factory YY",'
    'resizableProfileIcon:oG},'
    '{requestId:5331468,title:"アイコン制作",userId:4516115,meta:{x:"a,b}"},'
    'resizableProfileIcon:"\\u002Fabc\\u002Foriginal\\u002F1\\u002Ficon.jpeg"},'
    '{requestId:5331463,title:"コーデ提案",userId:5903899,resizableProfileIcon:c}'
    ']}}}}}(false,true,"","\\u002Fhash\\u002Foriginal\\u002F2\\u002Fme.png"));</script></html>'
)


class CoconalaTest(unittest.TestCase):
    def setUp(self):
        self.jobs = coconala.CoconalaScraper().parse(COCO_HTML)

    def test_cards(self):
        self.assertEqual([j.job_id for j in self.jobs], ["5331475", "5331468", "5331463"])

    def test_fields(self):
        job = self.jobs[0]
        self.assertEqual(job.title, "画像データのAI変換")
        self.assertEqual(job.url, "https://coconala.com/requests/5331475")
        self.assertEqual(job.budget, "5千円")
        self.assertEqual(job.client_name, "design factory YY")
        self.assertEqual(job.client_url, "https://coconala.com/users/4728424")
        self.assertEqual(job.posted, "2026-10-18")
        self.assertEqual(job.deadline, "2026-10-19")

    def test_avatar_from_hoisted_variable(self):
        self.assertEqual(
            self.jobs[0].client_avatar,
            "https://dplhqivlpbfks.cloudfront.net/resize/coconala_profile/100x100/hash/original/2/me.png",
        )

    def test_avatar_from_literal(self):
        self.assertTrue(self.jobs[1].client_avatar.endswith("/100x100/abc/original/1/icon.jpeg"))

    def test_no_avatar(self):
        self.assertEqual(self.jobs[2].client_avatar, "")

    def test_without_nuxt_state_still_parses_cards(self):
        jobs = coconala.CoconalaScraper().parse(COCO_HTML.split("<script>")[0])
        self.assertEqual(len(jobs), 3)
        self.assertEqual(jobs[0].client_avatar, "")

    def test_deadline_wraps_year(self):
        markup = _card(1, "t", "n", "1万").replace("10月19日まで", "1月5日まで")
        card = coconala.BeautifulSoup(markup, "lxml").select_one("div.c-searchItemWrapper")
        now = datetime(2026, 12, 30, tzinfo=JST)
        self.assertEqual(coconala.CoconalaScraper._deadline(card, now), "2027-01-05")


if __name__ == "__main__":
    unittest.main()
