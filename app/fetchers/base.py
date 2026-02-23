"""Fetcher基底クラス"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional


@dataclass
class FetchResult:
    """取得結果"""
    source_id: str
    url: str
    success: bool
    items: list[dict] = field(default_factory=list)
    error: Optional[str] = None
    fetched_at: datetime = field(default_factory=datetime.now)

    @property
    def item_count(self) -> int:
        return len(self.items)


class BaseFetcher(ABC):
    """Fetcher基底クラス"""

    def __init__(self, source_config: dict):
        """
        Args:
            source_config: sources.yamlのソース定義
        """
        self.source_id = source_config.get("id", "unknown")
        self.url = source_config.get("url", "")
        self.platforms = source_config.get("platforms", [])
        self.tier = source_config.get("tier", "aggregator")
        self.config = source_config

    @abstractmethod
    def fetch(self) -> FetchResult:
        """
        ソースからデータを取得する

        Returns:
            FetchResult: 取得結果
        """
        pass

    def _create_item(
        self,
        title: str,
        url: str,
        description: str = "",
        published: Optional[datetime] = None,
        extra: Optional[dict] = None,
    ) -> dict:
        """
        標準化されたアイテムを作成する

        Args:
            title: タイトル
            url: URL
            description: 説明文
            published: 公開日時
            extra: 追加データ

        Returns:
            dict: 標準化されたアイテム
        """
        return {
            "title": title,
            "url": url,
            "description": description,
            "published": published,
            "source_id": self.source_id,
            "platforms": self.platforms,
            "tier": self.tier,
            "extra": extra or {},
        }
