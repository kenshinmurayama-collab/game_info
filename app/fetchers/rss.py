"""RSS Fetcher"""

import logging
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Optional
from zoneinfo import ZoneInfo

import feedparser

from .base import BaseFetcher, FetchResult

logger = logging.getLogger(__name__)

JST = ZoneInfo("Asia/Tokyo")


class RSSFetcher(BaseFetcher):
    """RSSフィードを取得するFetcher"""

    def __init__(self, source_config: dict, timeout: int = 30):
        super().__init__(source_config)
        self.timeout = timeout

    def fetch(self) -> FetchResult:
        """
        RSSフィードを取得する

        Returns:
            FetchResult: 取得結果
        """
        try:
            logger.info(f"[{self.source_id}] Fetching RSS: {self.url}")

            feed = feedparser.parse(
                self.url,
                request_headers={"User-Agent": "GameInfoBot/1.0"},
            )

            # エラーチェック
            if feed.bozo and feed.bozo_exception:
                error_msg = str(feed.bozo_exception)
                logger.warning(f"[{self.source_id}] RSS parse warning: {error_msg}")
                # bozo=Trueでもentriesがあれば続行

            if not feed.entries:
                logger.warning(f"[{self.source_id}] No entries found")
                return FetchResult(
                    source_id=self.source_id,
                    url=self.url,
                    success=True,
                    items=[],
                )

            items = []
            for entry in feed.entries:
                item = self._parse_entry(entry)
                if item:
                    items.append(item)

            logger.info(f"[{self.source_id}] Fetched {len(items)} items")

            return FetchResult(
                source_id=self.source_id,
                url=self.url,
                success=True,
                items=items,
            )

        except Exception as e:
            logger.error(f"[{self.source_id}] Fetch error: {e}")
            return FetchResult(
                source_id=self.source_id,
                url=self.url,
                success=False,
                error=str(e),
            )

    def _parse_entry(self, entry: dict) -> Optional[dict]:
        """
        RSSエントリをパースする

        Args:
            entry: feedparserのエントリ

        Returns:
            dict: パース結果、失敗時はNone
        """
        try:
            title = entry.get("title", "").strip()
            link = entry.get("link", "").strip()

            if not title or not link:
                return None

            # 説明文（HTML含む場合あり）
            description = ""
            if "summary" in entry:
                description = entry.summary
            elif "description" in entry:
                description = entry.description

            # 公開日時
            published = self._parse_date(entry)

            return self._create_item(
                title=title,
                url=link,
                description=description,
                published=published,
                extra={
                    "author": entry.get("author", ""),
                    "tags": [tag.get("term", "") for tag in entry.get("tags", [])],
                },
            )

        except Exception as e:
            logger.warning(f"[{self.source_id}] Entry parse error: {e}")
            return None

    def _parse_date(self, entry: dict) -> Optional[datetime]:
        """
        エントリから日時をパースする

        Args:
            entry: feedparserのエントリ

        Returns:
            datetime: パース結果（timezone-aware）、失敗時はNone
        """
        # feedparserが提供するparsed形式を優先
        for key in ("published_parsed", "updated_parsed"):
            if key in entry and entry[key]:
                try:
                    dt = datetime(*entry[key][:6])
                    # naiveならJSTを仮定
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=JST)
                    return dt
                except Exception:
                    pass

        # 文字列からパース
        for key in ("published", "updated"):
            if key in entry and entry[key]:
                try:
                    dt = parsedate_to_datetime(entry[key])
                    return dt
                except Exception:
                    pass

        return None
