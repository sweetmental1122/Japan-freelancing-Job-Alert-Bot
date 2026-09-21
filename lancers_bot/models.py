"""スクレイピングで取り出した案件の表現。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Job:
    """通知に必要な項目だけを保持する（Discord Embed の構成に対応）。"""

    job_id: str
    title: str
    #: 案件ページ。Embed のタイトルリンク／Copy URL のコードブロックに使う。
    url: str
    #: 予算。すでに「100万円～300万円」形式へ整形済み。
    budget: str
    #: クライアントの表示名。
    client_name: str = ""
    #: クライアントのユーザー名（URLの /client/<ここ>）。
    client_username: str = ""
    #: クライアントページのURL。Embed の Link 行に出す。
    client_url: str = ""
    #: クライアントのアイコン。Embed のサムネイルに使う。
    client_avatar: str = ""
    #: 応募期限（YYYY-MM-DD）。カードの「あと6日」から算出する。
    deadline: str = ""
    #: 掲載日（YYYY-MM-DD）。検出時刻＝掲載直後とみなす。
    posted: str = ""
    #: Lancers の「PR枠（プロモーション）」として表示されていたか。
    is_pr: bool = False

    @property
    def client_label(self) -> str:
        """画像と同じ「表示名 | ユーザー名」形式。"""
        if self.client_name and self.client_username:
            if self.client_name == self.client_username:
                return self.client_name
            return f"{self.client_name} | {self.client_username}"
        return self.client_name or self.client_username or "—"
