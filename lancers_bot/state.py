"""通知済み案件IDの永続化。

「上に出ている＝新しい」とは限らない（PR枠の案件は古くても最上部に固定される）ため、
並び順や掲載位置には一切依存せず、案件IDを見たことがあるかどうかだけで判定する。
"""

from __future__ import annotations

import json
import logging
import tempfile
import time
from pathlib import Path

logger = logging.getLogger(__name__)

#: これより古い記録は捨てる（Lancers の募集期間より十分長く取る）。
RETENTION_SECONDS = 60 * 60 * 24 * 45
#: 保持する最大件数の上限。
MAX_ENTRIES = 20_000


class SeenStore:
    """案件ID -> 初回検出時刻(UNIX秒) の辞書をJSONで保存する。"""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._seen: dict[str, float] = {}
        self._initialized = False
        self._load()

    # ---------------------------------------------------------------- 入出力

    def _load(self) -> None:
        if not self.path.is_file():
            logger.info("状態ファイルが未作成です: %s（初回起動として扱います）", self.path.name)
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            self._seen = {str(k): float(v) for k, v in payload.get("seen", {}).items()}
            self._initialized = bool(payload.get("initialized", bool(self._seen)))
        except (json.JSONDecodeError, OSError, TypeError, ValueError):
            logger.exception("状態ファイルを読めませんでした: %s", self.path)

    def save(self) -> None:
        self._prune()
        payload = {
            "initialized": self._initialized,
            "updated_at": time.time(),
            "seen": self._seen,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 書き込み中に落ちても状態ファイルを壊さないよう、一時ファイル経由で差し替える
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=self.path.parent, delete=False
        ) as tmp:
            json.dump(payload, tmp, ensure_ascii=False)
            tmp_path = Path(tmp.name)
        tmp_path.replace(self.path)

    def _prune(self) -> None:
        cutoff = time.time() - RETENTION_SECONDS
        self._seen = {k: v for k, v in self._seen.items() if v >= cutoff}
        if len(self._seen) > MAX_ENTRIES:
            newest = sorted(self._seen.items(), key=lambda kv: kv[1], reverse=True)
            self._seen = dict(newest[:MAX_ENTRIES])

    # ------------------------------------------------------------------ 判定

    @property
    def is_first_run(self) -> bool:
        """一度も巡回していない状態。初回は通知せず、現状を既知として取り込む。"""
        return not self._initialized

    def __contains__(self, job_id: str) -> bool:
        return job_id in self._seen

    def mark(self, job_id: str) -> None:
        self._seen.setdefault(job_id, time.time())

    def mark_all(self, job_ids) -> None:
        for job_id in job_ids:
            self.mark(job_id)

    def finish_initialization(self) -> None:
        self._initialized = True

    def __len__(self) -> int:
        return len(self._seen)
