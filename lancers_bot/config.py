"""設定の読み込み（.env と config.json）。

PyInstaller で1つの .exe にまとめた場合、設定ファイルは「exeと同じフォルダ」を見る。
無ければ exe に同梱した雛形をそこへ書き出すので、初回起動後に .env を編集すればよい。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from .sites import SITES


def is_frozen() -> bool:
    """PyInstaller でビルドされた実行ファイルとして動いているか。"""
    return getattr(sys, "frozen", False)


def app_dir() -> Path:
    """設定ファイル・データ・ログを置くフォルダ（exe またはソースの隣）。"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def bundled_dir() -> Path:
    """exe に同梱したファイルの展開先（開発中はソースのフォルダ）。"""
    return Path(getattr(sys, "_MEIPASS", str(app_dir())))


ROOT_DIR = app_dir()
DATA_DIR = ROOT_DIR / "data"
LOG_DIR = ROOT_DIR / "logs"


def _ensure_from_bundle(name: str, destination: Path) -> bool:
    """同梱の雛形を実行フォルダへ書き出す。新しく作ったら True。"""
    if destination.exists():
        return False
    source = bundled_dir() / name
    if not source.is_file():
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    return True


def load_dotenv(path: Path | None = None) -> None:
    """依存ライブラリなしの簡易 .env ローダー。既存の環境変数は上書きしない。"""
    path = path or ROOT_DIR / ".env"
    if not path.is_file():
        _ensure_from_bundle(".env.example", path)
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Target:
    """1つの検索URL = 1つのDiscordチャンネル。"""

    key: str
    label: str
    accent_color: int
    search_url: str
    webhook_url: str
    #: Embed 上部の見出し（参考画像の「New Projects」）。
    author_name: str
    #: Webhook の表示名（参考画像の「CW bot」にあたる部分）。
    bot_name: str
    #: Embed のデザイン（royal / grid / neon）。
    style: str
    #: 巡回するサイト（lancers / crowdworks / coconala）。
    site: str = "lancers"
    #: 巡回間隔（秒）。POLL_INTERVAL_<SITE> があればサイトごとに上書きする。
    poll_interval: float = 4.0
    #: このサイトへのアクセスに使うプロキシ（PROXY_<SITE>）。空なら直接つなぐ。
    proxy: str = ""

    @property
    def state_path(self) -> Path:
        return DATA_DIR / f"seen_{self.key}.json"


@dataclass(frozen=True)
class Settings:
    targets: tuple[Target, ...]
    poll_interval: float
    pages_per_poll: int
    max_notifications_per_poll: int
    log_level: str
    #: Webhook が未設定のため監視しないターゲット（起動時にログへ出す）。
    skipped: tuple[str, ...] = ()
    #: 起動したことを各チャンネルへ知らせるか（NOTIFY_STARTUP）。
    notify_startup: bool = True


class ConfigError(Exception):
    """設定が足りない・壊れている。"""


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float, minimum: float) -> float:
    try:
        return max(minimum, float(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return default


def load_settings(config_path: Path | None = None) -> Settings:
    load_dotenv()
    config_path = config_path or ROOT_DIR / "config.json"
    if not config_path.is_file():
        _ensure_from_bundle("config.json", config_path)
    if not config_path.is_file():
        raise ConfigError(f"config.json が見つかりません: {config_path}")

    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"config.json の書式が不正です: {exc}") from exc

    # 掲載直後に通知したいので秒単位まで許可する。
    # ただし巡回先への負荷を考え、下限は 3 秒。
    poll_interval = _env_float("POLL_INTERVAL_SECONDS", 4.0, minimum=3.0)

    targets: list[Target] = []
    missing: list[str] = []
    skipped: list[str] = []
    for entry in raw["targets"]:
        site = entry.get("site", "lancers")
        if site not in SITES:
            raise ConfigError(
                f"config.json の site が不正です: {site!r}（{' / '.join(SITES)} のいずれか）"
            )
        webhook_env = entry["webhook_env"]
        webhook_url = (os.environ.get(webhook_env) or "").strip()
        if not webhook_url or "xxxxxxxx" in webhook_url:
            if webhook_env not in missing:
                missing.append(webhook_env)
            skipped.append(f"{entry['key']}（{webhook_env} が未設定）")
            continue
        targets.append(
            Target(
                key=entry["key"],
                label=entry["label"],
                accent_color=int(str(entry.get("accent_color", "0x3BA55D")), 16),
                search_url=entry["search_url"],
                webhook_url=webhook_url,
                author_name=entry.get("author_name", "New Projects"),
                bot_name=entry.get("bot_name", "Lancers bot"),
                style=entry.get("style", "royal"),
                site=site,
                poll_interval=_env_float(
                    f"POLL_INTERVAL_{site.upper()}", poll_interval, minimum=3.0
                ),
                proxy=(os.environ.get(f"PROXY_{site.upper()}") or "").strip(),
            )
        )

    if not targets:
        raise ConfigError(
            "Discord の Webhook URL が設定されていません。\n"
            f"  {ROOT_DIR / '.env'} をテキストエディタで開き、\n"
            "  " + " と ".join(missing or ["DISCORD_WEBHOOK_*"]) + " に URL を貼り付けてください。"
        )

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    return Settings(
        targets=tuple(targets),
        poll_interval=poll_interval,
        pages_per_poll=_env_int("PAGES_PER_POLL", 1),
        max_notifications_per_poll=_env_int("MAX_NOTIFICATIONS_PER_POLL", 10),
        log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        skipped=tuple(skipped),
        notify_startup=os.environ.get("NOTIFY_STARTUP", "1").strip().lower()
        not in ("0", "false", "no", "off"),
    )
