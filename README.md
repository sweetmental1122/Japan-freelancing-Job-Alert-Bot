# Lancers / CrowdWorks / ココナラ 新着案件 → Discord 通知Bot

3サイトの仕事検索ページを数秒おきに巡回し、**新しく掲載された案件だけ**を
クライアントのプロフィール画像つきで Discord の Webhook 経由で通知します。
**サイトごとに別チャンネル**へ送ります（各サイト2カテゴリ）。

| 対象 (`key`) | サイト | 検索カテゴリ | Webhook の環境変数 |
| --- | --- | --- | --- |
| `lancers_system` | Lancers | システム開発・運用 | `DISCORD_WEBHOOK_LANCERS` |
| `lancers_web` | Lancers | Web制作・Webデザイン | `DISCORD_WEBHOOK_LANCERS` |
| `crowdworks_system` | CrowdWorks | システム開発（`/public/jobs/group/development`） | `DISCORD_WEBHOOK_CROWDWORKS` |
| `crowdworks_web` | CrowdWorks | ホームページ制作・Webデザイン（`/group/web_products`） | `DISCORD_WEBHOOK_CROWDWORKS` |
| `coconala_system` | ココナラ | IT相談・システム開発（`/requests/categories/11`） | `DISCORD_WEBHOOK_COCONALA` |
| `coconala_web` | ココナラ | Webサイト制作・Webデザイン（`/requests/categories/22`） | `DISCORD_WEBHOOK_COCONALA` |

### サイトごとの取得方法

| サイト | 案件の取り出し方 | クライアント画像 |
| --- | --- | --- |
| Lancers (`scraper.py`) | 検索結果カード `div.p-search-job-media`（`sort=started` で新着順） | カード内の `<img>` |
| CrowdWorks (`crowdworks.py`) | `#vue-container` の `data` 属性に埋め込まれた JSON の `searchResult.job_offers`（`order=new`）。PR枠は別配列なので除外される | `client.user_picture_url`（27px → 100px に拡大指定） |
| ココナラ (`coconala.py`) | 検索結果カード `div.c-searchItemWrapper`（既定で新着順、`recruiting=true` で募集中のみ） | カードは遅延読み込みのため、`window.__NUXT__` の `resizableProfileIcon` を変数解決して取得 |

### 巡回間隔・プロキシ（`.env`）

| 変数 | 内容 |
| --- | --- |
| `POLL_INTERVAL_SECONDS` | 全サイト共通の巡回間隔（既定 4、下限 3） |
| `POLL_INTERVAL_LANCERS` など | サイト単位の上書き（`_LANCERS` / `_CROWDWORKS` / `_COCONALA`） |
| `PROXY_CROWDWORKS` など | そのサイトだけプロキシを通す（`http://user:pass@host:port`） |
| `NOTIFY_STARTUP` | 起動時、各チャンネルの最初の巡回結果（✅ / ⚠️ と理由）を載せた「監視を開始しました」を送る（既定 1）。⚠️ のカテゴリは初めて取得できた時点で追加の1通を送る（`startup.py`） |

> **CrowdWorks は VPS・データセンターのIPを 403 で拒否します**（`robots.txt` まで 403）。
> その場合は自宅回線のPCで動かすか、`PROXY_CROWDWORKS` に住宅系プロキシを設定してください。
> 403 が続くとログに理由と対処を1度だけ ERROR で出し、他サイトの監視は続けます。

---

## 1. セットアップ

```bash
cd "/home/nero/scrapping projects/lancers_bot"

python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt

cp .env.example .env
$EDITOR .env          # Webhook URL を3本設定
```

## 2. 実行

```bash
./run.sh                   # 常駐して監視（Ctrl+C で終了）
./run.sh --once            # 1回だけ巡回して終了
./run.sh --once --dry-run  # Discordへ送らず、拾った案件をログ表示
./run.sh --preview         # 最新案件1件を各チャンネルへ送って見た目を確認
./run.sh --seed            # 今出ている案件を「通知済み」として登録し直す
./run.sh --reset           # 通知履歴を全消去
```

**初回起動時は通知しません。** その時点で掲載中の約25件を「既知」として記録し、
以降に現れた案件だけを通知します。

常駐させる場合は `lancers-bot.service.example` を参照してください。

---

## 2.5 Windows用 exe（バックグラウンド常駐）

`dist/` 一式をコピーすれば Windows で動きます。Python のインストールは不要です。
**黒いコンソール画面は出ません。** 起動すると画面には何も表示されないまま裏で動き続けます。

```
dist/
├── LancersBot.exe                 本体（約14MB・GUIサブシステム）
├── ① 起動.bat
├── ② 停止.bat                     停止ファイル経由で安全に終了
├── ③ 動作確認（テスト送信）.bat
├── ④ 稼働状況とログを見る.bat
└── はじめにお読みください.txt      日本語の手順書（cp932）
```

exe を置いたフォルダに `.env` / `config.json` / `data/` / `logs/` が自動生成されます。
初回起動で `.env` が作られるので、Webhook URL を書き換えて再起動してください。

### 画面が無い前提で入れている仕組み

| 仕組み | 内容 |
| --- | --- |
| メッセージボックス | 設定エラーや致命的エラーだけ `MessageBoxW` で知らせる（他は無音） |
| 親コンソールへの接続 | `AttachConsole` により、cmd から実行したときだけログが画面に出る |
| 二重起動の防止 | 名前付きミューテックスで2重通知を防ぐ（Linuxでは `flock`） |
| 停止ファイル | `data\STOP` を作ると安全に終了する。強制終了で記録を失わずに済む |
| 稼働状況ファイル | `data\status_*.json` を30秒ごとに更新。動いているか確認できる |
| ログのハートビート | 起動直後と5分ごとに `稼働中：監視 26件 / 巡回 73回 …` を記録 |

### コマンドライン

cmd から実行すると出力が見えます。

```
LancersBot.exe              バックグラウンドで常駐
LancersBot.exe --preview    見た目の確認（Discordへ1件送る）
LancersBot.exe --once       1回だけ巡回
LancersBot.exe --dry-run    Discordへ送らず画面表示のみ
LancersBot.exe --reset      通知履歴を消す
```

### exe のビルド

Linux 上の Wine で Windows 用 exe を作ります。

```bash
# 1. wine 内に Windows 版 Python 3.12 を入れる（初回のみ）
curl -LO https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe
WINEDEBUG=-all wine python-3.12.10-amd64.exe /quiet InstallAllUsers=1 \
  PrependPath=1 Include_test=0 Include_doc=0 TargetDir='C:\Python312'

# 2. ビルド
./build_exe.sh        # -> dist/LancersBot.exe
```

`build_exe.sh` は依存関係の導入と `LancersBot.spec` によるビルドをまとめて行います。
Windows 機で直接ビルドする場合は `python -m PyInstaller --clean --noconfirm LancersBot.spec` です。

> exe には署名が無いため、初回起動時に Windows SmartScreen の警告が出ます。
> 「詳細情報」→「実行」で起動できます。

---

## 3. 通知の形式

デザインは3種類あり、`config.json` の `style` で選べます（既定は `neon`）。
どのデザインでも **Posted / Budget / Client / Link / Deadline / Copy URL** の6項目は必ず表示され、
値が取れない場合も行を省略せず `—` を出します。

### neon（既定）

```
Lancers bot  APP
┌─┬────────────────────────────────────────┐
│ │ ⭐ New Projects                      [クライアント]│
│ │ 💎　業務管理システムの設計・開発のご依頼  [アイコン]│
│ │ ╔══════════════════════════════════╗   │
│ │ ║      N E W   P R O J E C T       ║   │ ← 水色
│ │ ╚══════════════════════════════════╝   │
│ │ システム開発・運用                       │
│ │   B U D G E T                          │ ← 灰色
│ │   ▸  100万円～300万円                    │ ← 金色
│ │                                        │
│ │ 📅　Posted    2026-09-21                │
│ │ ⏰　Deadline  2026-09-23                │
│ │ 😀　Client    hiroya | miyawaki27       │
│ │ 📎　Link      https://www.lancers.jp/…  │
│ │ ──────────────────────────             │
│ │ 📋　Copy URL                            │
│ │ ┌────────────────────────────────┐  │
│ │ │ https://www.lancers.jp/work/detail/… │  │
│ │ └────────────────────────────────┘  │
│ │ Client・hiroya | miyawaki27             │
└─┴────────────────────────────────────────┘
  ↑ カラーバー #00D6E0
```

枠線は Discord の ANSI カラー対応コードブロックで描いています。
**枠の内側には半角英字しか置きません** — 等幅フォントでは日本語が2桁ぶんの幅になり、
混ぜると右端がずれるためです。日本語（案件名・予算・カテゴリ）は枠の外か、
右端の罫線を持たない行に出しています。桁ぞろえはテストで検証しています。

ANSI に対応していない古いクライアントでは、色が付かない等幅テキストとして
そのまま読める状態で表示されます（情報が欠けることはありません）。

### 他のデザイン

| style | 特徴 |
| --- | --- |
| `royal` | メッセージ上部に大見出しを置き、罫線で囲む構え。いちばん壮大 |
| `grid` | Discord のフィールド機能で格子に並べる。いちばんコンパクト |
| `neon` | ANSI カラーの枠と金色の予算。電光掲示板のような見た目（既定） |

| 項目 | 内容 | Lancers 側の取得元 |
| --- | --- | --- |
| タイトル | 案件名（クリックで案件ページへ） | 検索結果カード |
| 📅 Posted | 掲載日 | 検出時刻（数秒間隔で巡回しているため掲載時刻とほぼ一致） |
| 💰 Budget | 予算 | 検索結果カードの金額を整形 |
| 😀 Client | 表示名 \| ユーザー名 | クライアント欄 |
| 📎 Link | クライアントページのURL | `/client/<ユーザー名>` |
| ⏰ Deadline | 応募期限 | カードの「あと6日」から日付を逆算 |
| 📋 Copy URL | 案件URL（コードブロックでワンクリックコピー可） | `/work/detail/<案件ID>` |
| サムネイル | クライアントのアイコン | クライアント欄の画像 |

### 取得できない項目がある案件

Lancers には「限定公開の仕事」という、クライアント名も応募期限も伏せられたカードがあります。
その場合は該当行を `—` で表示し、フッターはカテゴリ名に切り替えます（通知自体は行います）。

またクライアント画像は `//static.lancers.jp/...` のようにスキームを省いた形で返ることがあり、
そのまま渡すと Discord が Embed ごと 400 で拒否します。
`scraper.absolute_url()` で必ず `https://` 付きの絶対URLに直しています。

### 絵文字について

Discord は Unicode 絵文字を **Twemoji** で描画します。本文の絵文字は Unicode 文字を
そのまま埋め込み、Embed 見出しの ⭐ だけは画像URLが必要なので
[jsDelivr 上の Twemoji](https://cdn.jsdelivr.net/gh/jdecked/twemoji@15.1.0/assets/72x72/2b50.png)
を指定しています。これで本文とアイコンの絵文字デザインが完全に揃います。
定義は [`lancers_bot/emoji.py`](lancers_bot/emoji.py) にまとまっているので、
差し替えたい場合はここの定数を変えるだけです。

サーバー独自のカスタム絵文字を使いたい場合は、Discord サーバーに絵文字を登録したうえで
`<:name:123456789>` 形式の文字列を本文に埋め込んでください。

### 見た目の調整

`config.json` で変更できます。

| キー | 意味 | 既定値 |
| --- | --- | --- |
| `style` | デザイン（`neon` / `royal` / `grid`） | `neon` |
| `author_name` | Embed 上部の見出し | `New Projects` |
| `bot_name` | Webhook の表示名 | `Lancers bot` |
| `accent_color` | 左端のカラーバー | `0x00D6E0`（水色） |

チャンネルごとに色を変えたい場合は `accent_color` を別々の値にしてください。

---

## 4. 巡回間隔（掲載直後の通知）

既定は **4秒間隔**です（`.env` の `POLL_INTERVAL_SECONDS`、下限3秒）。
2つの検索URLは別スレッドで、開始時刻を半周期ずらして巡回します。

高頻度でも無駄な負荷をかけないよう、次の対策を入れています。

- **接続の再利用** — `requests.Session` で TLS ハンドシェイクを毎回行わない
- **gzip 圧縮** — 1ページ 約300KB → 約34KB
- **本文ハッシュの比較** — 前回とHTMLが1バイトも変わらなければ解析処理を丸ごと省略
- **自動バックオフ** — Lancers が 429 / 403 / 503 を返したら巡回間隔を3倍（最大120秒）に広げ、
  回復したら徐々に元へ戻す

> **負荷についての注意**
> 4秒間隔・2URLだと1日あたり約43,000リクエスト（約1.4GB）になります。
> `robots.txt` で `/work/search` は禁止されておらず、`User-agent: *` に `Crawl-delay` の
> 指定もありませんが、アクセス制限を受ける可能性はゼロではありません。
> ログに「Lancers が 429 を返しました」が繰り返し出るようなら
> `POLL_INTERVAL_SECONDS` を 10〜30 秒へ広げてください。

Lancers には ETag / Last-Modified が無いため、条件付きリクエストによる転送量削減はできません。

---

## 5. PR案件（上位固定枠）への対応

Lancers では、PR枠として出稿された案件や掲載日を更新した案件が**掲載順の最上部に固定**されます。
実際、既定の「おすすめ順」では最新ID `5604034` の案件が18番目に表示され、
古いID `5586723` が上位に来ていました。「一番上＝最新」ではありません。

このBotは掲載位置・並び順を新着判定に一切使いません。

1. **案件IDで判定する** — `/work/detail/<ID>` の ID を全カードから取り出し、
   `data/seen_*.json` の既知IDと突き合わせます。未知のIDだけが通知対象です。
   PR枠で上位固定されている案件は既知なので、何度上に出てきても再通知されません。
2. **初回はシードのみ** — 初回巡回では掲載中の全件を既知として登録し、通知しません。
   以前から PR枠に居る既存案件を「新着」と誤認しません。
3. **ページ全体を走査する** — 上位数件ではなく検索結果のカードを全件チェックするので、
   PR案件に押し下げられた新着も取りこぼしません。
4. **並び順を新着順に固定** — 検索URLに `sort=started` を自動付与します。
5. **通知順は案件IDの昇順** — 古い→新しい順に送るので、チャンネルの一番下が最新になります。

---

## 6. 予算の表記

| Lancers の表記 | 通知での表示 |
| --- | --- |
| `1,000,000 円 ~ 3,000,000 円 / 固定` | **100万円～300万円** |
| `500,000 円 ~ 1,000,000 円 / 固定` | **50万円～100万円** |
| `~ 5,000 円 / 固定` | **～5,000円** |
| `300,000 円 ~ / 固定` | **30万円～** |
| 記載なし | **要相談** |

1万円未満は `5,000円` のままカンマ区切り、1万円以上は `万円` 表記にします。

---

## 7. ファイル構成

```
lancers_bot/
├── main.py                       エントリポイント
├── LancersBot.spec               PyInstaller の設定（exeビルド用）
├── build_exe.sh                  Wine で Windows用 exe をビルド
├── assets/lancers_bot.ico        exe のアイコン
├── dist/                         配布用一式（exe + 起動/停止 bat + 手順書）
├── dist_helpers/                 dist に入れる bat と手順書の原本
├── config.json                   監視対象（検索URL・見出し・色）
├── .env                          Webhook URL・巡回間隔（Git管理外）
├── run.sh                        起動スクリプト
├── lancers_bot/
│   ├── config.py                 設定の読み込み（exe対応）
│   ├── console.py                コンソール接続と文字化け対策
│   ├── winui.py                  メッセージボックス表示
│   ├── single_instance.py        二重起動の防止
│   ├── models.py                 案件データ構造
│   ├── scraper.py                検索ページの取得・解析
│   ├── formatting.py             予算表記の変換
│   ├── emoji.py                  絵文字と Twemoji のURL
│   ├── styles.py                 通知デザイン（neon / royal / grid）
│   ├── state.py                  通知済みIDの永続化（PR枠対策の要）
│   ├── discord_notifier.py       Embed組み立てと送信
│   └── cli.py                    巡回ループ／CLI
├── tests/test_formatting.py      予算変換・URL正規化のテスト
├── tests/test_styles.py          全デザインで項目が欠けないことのテスト
├── data/seen_*.json              通知済み案件ID（自動生成）
└── logs/lancers_bot.log          ログ（自動ローテート）
```

## 8. その他の注意点

- 1回の巡回での通知は既定 10 件まで（`MAX_NOTIFICATIONS_PER_POLL`）。超過分は通知せず既知として記録します。
- HTML構造が変わると解析できなくなります。その場合は「案件を1件も取得できませんでした」という警告がログに出ます。
- Discord の Webhook レート制限（429）は自動で待機・再送します。
- 通常運転時のログは5分ごとの稼働サマリだけです。毎回の巡回を見たい場合は `LOG_LEVEL=DEBUG`。

## 9. テスト

```bash
./.venv/bin/python -m unittest discover -s tests -v
```
