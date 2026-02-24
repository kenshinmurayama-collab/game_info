"""データモデル定義"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
from zoneinfo import ZoneInfo

# デフォルトタイムゾーン
JST = ZoneInfo("Asia/Tokyo")


def now_jst() -> datetime:
    """現在時刻をJSTで取得"""
    return datetime.now(JST)


class Platform(str, Enum):
    """対象プラットフォーム"""
    PS5 = "PS5"
    SWITCH2 = "Switch2"
    HARDWARE = "Hardware"
    MULTI = "Multi"


class Confidence(str, Enum):
    """確度ラベル（4段階）"""
    CONFIRMED = "CONFIRMED"   # 公式確定
    REPORTED = "REPORTED"     # 報道・アグリゲータ
    SIGNAL = "SIGNAL"         # 兆候（特許・認証・レーティング）
    RUMOR = "RUMOR"           # 噂・リーク


class EventType(str, Enum):
    """イベント種別"""
    RELEASE_DATE_CONFIRMED = "RELEASE_DATE_CONFIRMED"
    DELAYED = "DELAYED"
    PREORDER_OPEN = "PREORDER_OPEN"
    PRICE_ANNOUNCED = "PRICE_ANNOUNCED"
    ANNOUNCED = "ANNOUNCED"
    EVENT_ANNOUNCED = "EVENT_ANNOUNCED"
    DEMO_AVAILABLE = "DEMO_AVAILABLE"
    DEV_UPDATE = "DEV_UPDATE"
    PATCH_NOTES = "PATCH_NOTES"
    HARDWARE_CONFIRMED = "HARDWARE_CONFIRMED"
    HARDWARE_SIGNAL = "HARDWARE_SIGNAL"
    HARDWARE_RUMOR = "HARDWARE_RUMOR"
    RUMOR = "RUMOR"
    OTHER = "OTHER"


@dataclass
class NewsItem:
    """ニュースアイテム"""
    # 必須フィールド
    title: str
    source_url: str
    source_id: str  # sources.yamlのid

    # 分類結果
    platforms: list[Platform] = field(default_factory=list)
    event_type: EventType = EventType.OTHER
    confidence: Confidence = Confidence.REPORTED
    importance: int = 3  # 1-5

    # 詳細
    what_changed: str = ""
    description: str = ""
    published_at: Optional[datetime] = None  # timezone-aware
    fetched_at: datetime = field(default_factory=now_jst)  # timezone-aware

    # 重複検知用
    content_hash: str = ""
    normalized_url: str = ""
    normalized_title: str = ""

    # メタデータ
    is_indie: bool = False
    raw_data: dict = field(default_factory=dict)

    @property
    def is_alert_target(self) -> bool:
        """即時通知対象かどうか（importance >= 4）"""
        return self.importance >= 4

    @property
    def webhook_type(self) -> str:
        """送信先Webhook種別（main / rumor）"""
        if self.confidence in (Confidence.CONFIRMED, Confidence.REPORTED):
            return "main"
        return "rumor"

    def to_discord_format(self) -> str:
        """Discord投稿用フォーマット（日本語）"""
        # 噂/兆候の場合は警告マーク
        prefix = ""
        if self.confidence == Confidence.RUMOR:
            prefix = "⚠️ **RUMOR** "
        elif self.confidence == Confidence.SIGNAL:
            prefix = "⚠️ **SIGNAL** "

        # プラットフォームタグ
        platform_tags = "/".join(p.value for p in self.platforms) if self.platforms else "不明"

        lines = [
            f"{prefix}**[{platform_tags}]** {self.title}",
            f"📌 {self.event_type.value}: {self.what_changed}" if self.what_changed else f"📌 {self.event_type.value}",
            f"🔖 確度: {self.confidence.value}",
        ]

        if self.published_at:
            lines.append(f"📅 {self.published_at.strftime('%Y-%m-%d %H:%M')}")

        lines.append(f"🔗 {self.source_url}")

        return "\n".join(lines)


@dataclass
class DigestMessage:
    """ダイジェストメッセージ（複数NewsItemをまとめる）"""
    items: list[NewsItem]
    webhook_type: str  # "main" or "rumor"
    is_alert: bool = False

    def to_discord_embeds(self, max_items: int = 10) -> list[dict]:
        """Discord Embed形式に変換（最大max_items件）"""
        embeds = []

        for item in self.items[:max_items]:
            platform_tags = "/".join(p.value for p in item.platforms) if item.platforms else "不明"

            embed = {
                "title": f"[{platform_tags}] {item.title}"[:256],
                "fields": [
                    {
                        "name": "イベント",
                        "value": item.event_type.value,
                        "inline": True,
                    },
                    {
                        "name": "確度",
                        "value": item.confidence.value,
                        "inline": True,
                    },
                ],
            }

            # URLが有効な絶対URLの場合のみ設定
            if item.source_url and item.source_url.startswith(("http://", "https://")):
                embed["url"] = item.source_url

            if item.what_changed:
                embed["description"] = item.what_changed[:2048]

            # timezone-aware datetime を ISO8601形式で出力
            if item.published_at:
                embed["timestamp"] = item.published_at.isoformat()

            # 噂/兆候の場合はフッターに注意書き
            if item.confidence in (Confidence.RUMOR, Confidence.SIGNAL):
                embed["footer"] = {
                    "text": "⚠️ 未確認情報です。公式発表をお待ちください。"
                }

            embeds.append(embed)

        return embeds
