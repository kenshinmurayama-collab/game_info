"""SQLiteストレージ"""

import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from app.models import Confidence, EventType, NewsItem, Platform

logger = logging.getLogger(__name__)

JST = ZoneInfo("Asia/Tokyo")


class SQLiteStorage:
    """SQLiteを使用した永続化ストレージ"""

    def __init__(self, db_path: Optional[Path] = None):
        """
        Args:
            db_path: データベースファイルのパス
        """
        if db_path is None:
            db_path = Path(__file__).parent.parent.parent / "data" / "game_info.db"

        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._init_db()

    def _init_db(self):
        """データベースを初期化する"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS news_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    normalized_url TEXT NOT NULL,
                    normalized_title TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    title TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    platforms TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    confidence TEXT NOT NULL,
                    importance INTEGER NOT NULL,
                    what_changed TEXT,
                    description TEXT,
                    published_at TEXT,
                    fetched_at TEXT NOT NULL,
                    notified_at TEXT,
                    webhook_type TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(normalized_url, normalized_title)
                )
            """)

            # アプリケーション状態テーブル（last_digest_at等）
            conn.execute("""
                CREATE TABLE IF NOT EXISTS app_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_source_id
                ON news_items(source_id)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_fetched_at
                ON news_items(fetched_at)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_notified_at
                ON news_items(notified_at)
            """)

            conn.commit()

    def is_duplicate(self, item: NewsItem) -> bool:
        """
        重複チェック（正規化URL + 正規化タイトル）

        Args:
            item: チェック対象のアイテム

        Returns:
            bool: 重複ならTrue
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                SELECT content_hash FROM news_items
                WHERE normalized_url = ? AND normalized_title = ?
                """,
                (item.normalized_url, item.normalized_title),
            )
            row = cursor.fetchone()

            if row is None:
                return False

            # content_hashが異なれば更新があったとみなす
            return row[0] == item.content_hash

    def is_updated(self, item: NewsItem) -> bool:
        """
        更新チェック（content_hashの変化）

        Args:
            item: チェック対象のアイテム

        Returns:
            bool: 更新があればTrue
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                SELECT content_hash FROM news_items
                WHERE normalized_url = ? AND normalized_title = ?
                """,
                (item.normalized_url, item.normalized_title),
            )
            row = cursor.fetchone()

            if row is None:
                return False  # 新規なので更新ではない

            return row[0] != item.content_hash

    def save(self, item: NewsItem) -> int:
        """
        アイテムを保存する（重複時は更新）

        Args:
            item: 保存するアイテム

        Returns:
            int: レコードID
        """
        platforms_str = ",".join(p.value for p in item.platforms)
        published_at_str = item.published_at.isoformat() if item.published_at else None
        fetched_at_str = item.fetched_at.isoformat()

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO news_items (
                    normalized_url, normalized_title, content_hash,
                    title, source_url, source_id, platforms,
                    event_type, confidence, importance,
                    what_changed, description, published_at, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(normalized_url, normalized_title) DO UPDATE SET
                    content_hash = excluded.content_hash,
                    title = excluded.title,
                    event_type = excluded.event_type,
                    confidence = excluded.confidence,
                    importance = excluded.importance,
                    what_changed = excluded.what_changed,
                    description = excluded.description,
                    published_at = excluded.published_at,
                    fetched_at = excluded.fetched_at
                """,
                (
                    item.normalized_url,
                    item.normalized_title,
                    item.content_hash,
                    item.title,
                    item.source_url,
                    item.source_id,
                    platforms_str,
                    item.event_type.value,
                    item.confidence.value,
                    item.importance,
                    item.what_changed,
                    item.description,
                    published_at_str,
                    fetched_at_str,
                ),
            )
            conn.commit()
            return cursor.lastrowid or 0

    def mark_notified(self, item: NewsItem, webhook_type: str):
        """
        通知済みとしてマークする

        Args:
            item: 通知したアイテム
            webhook_type: "main" or "rumor"
        """
        now_str = datetime.now(JST).isoformat()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                UPDATE news_items
                SET notified_at = ?, webhook_type = ?
                WHERE normalized_url = ? AND normalized_title = ?
                """,
                (now_str, webhook_type, item.normalized_url, item.normalized_title),
            )
            conn.commit()

    def get_unnotified_items(self, since_hours: int = 24) -> list[NewsItem]:
        """
        未通知のアイテムを取得する

        Args:
            since_hours: 何時間以内のアイテムを対象にするか

        Returns:
            list[NewsItem]: 未通知アイテムのリスト
        """
        # SQLiteのdatetime()はタイムゾーン付きISO8601を正しく比較できないため
        # Python側でフィルタリングする
        cutoff = datetime.now(JST) - timedelta(hours=since_hours)

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                """
                SELECT * FROM news_items
                WHERE notified_at IS NULL
                ORDER BY importance DESC, fetched_at DESC
                """,
            )
            rows = cursor.fetchall()

        items = [self._row_to_news_item(row) for row in rows]
        return [item for item in items if item.fetched_at >= cutoff]

    def get_items_for_digest(self, since_hours: int = 24) -> list[NewsItem]:
        """
        ダイジェスト用のアイテムを取得する（通知済み含む）

        Args:
            since_hours: 何時間以内のアイテムを対象にするか

        Returns:
            list[NewsItem]: アイテムのリスト
        """
        # SQLiteのdatetime()はタイムゾーン付きISO8601を正しく比較できないため
        # Python側でフィルタリングする
        cutoff = datetime.now(JST) - timedelta(hours=since_hours)

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                """
                SELECT * FROM news_items
                ORDER BY importance DESC, fetched_at DESC
                """,
            )
            rows = cursor.fetchall()

        items = [self._row_to_news_item(row) for row in rows]
        return [item for item in items if item.fetched_at >= cutoff]

    def _row_to_news_item(self, row: sqlite3.Row) -> NewsItem:
        """SQLite行をNewsItemに変換"""
        platforms = [Platform(p) for p in row["platforms"].split(",") if p]

        published_at = None
        if row["published_at"]:
            try:
                published_at = datetime.fromisoformat(row["published_at"])
            except ValueError:
                pass

        fetched_at = datetime.fromisoformat(row["fetched_at"])

        return NewsItem(
            title=row["title"],
            source_url=row["source_url"],
            source_id=row["source_id"],
            platforms=platforms,
            event_type=EventType(row["event_type"]),
            confidence=Confidence(row["confidence"]),
            importance=row["importance"],
            what_changed=row["what_changed"] or "",
            description=row["description"] or "",
            published_at=published_at,
            fetched_at=fetched_at,
            content_hash=row["content_hash"],
            normalized_url=row["normalized_url"],
            normalized_title=row["normalized_title"],
        )

    def cleanup_old_items(self, days: int = 30):
        """
        古いアイテムを削除する

        Args:
            days: 何日より前のアイテムを削除するか
        """
        # カットオフ日時をISO形式で計算
        cutoff = datetime.now(JST) - timedelta(days=days)
        cutoff_str = cutoff.isoformat()

        with sqlite3.connect(self.db_path) as conn:
            # ISO8601文字列は辞書順で比較可能（同一タイムゾーンなら）
            cursor = conn.execute(
                """
                DELETE FROM news_items
                WHERE fetched_at < ?
                """,
                (cutoff_str,),
            )
            conn.commit()
            logger.info(f"Cleaned up {cursor.rowcount} old items")

    def get_last_digest_at(self, webhook_type: str) -> Optional[datetime]:
        """
        前回ダイジェスト実行時刻を取得する

        Args:
            webhook_type: "main" or "rumor"

        Returns:
            datetime: 前回実行時刻（なければNone）
        """
        key = f"last_digest_at_{webhook_type}"

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT value FROM app_state WHERE key = ?",
                (key,),
            )
            row = cursor.fetchone()

            if row is None:
                return None

            try:
                return datetime.fromisoformat(row[0])
            except ValueError:
                return None

    def set_last_digest_at(self, webhook_type: str, dt: datetime):
        """
        前回ダイジェスト実行時刻を保存する

        Args:
            webhook_type: "main" or "rumor"
            dt: 実行時刻（timezone-aware）
        """
        key = f"last_digest_at_{webhook_type}"
        value = dt.isoformat()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO app_state (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )
            conn.commit()
            logger.info(f"Updated {key} to {value}")

    def get_items_since(
        self, since: datetime, webhook_type: Optional[str] = None
    ) -> list[NewsItem]:
        """
        指定時刻以降のアイテムを取得する

        Args:
            since: この時刻以降のアイテムを取得（timezone-aware）
            webhook_type: "main" or "rumor"（Noneなら全て）

        Returns:
            list[NewsItem]: アイテムのリスト
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                """
                SELECT * FROM news_items
                ORDER BY importance DESC, fetched_at DESC
                """,
            )
            rows = cursor.fetchall()

        items = [self._row_to_news_item(row) for row in rows]

        # fetched_at でフィルタ（Python側）
        filtered = [item for item in items if item.fetched_at >= since]

        # webhook_type でフィルタ
        if webhook_type:
            filtered = [item for item in filtered if item.webhook_type == webhook_type]

        return filtered
