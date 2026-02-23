"""ルールベース分類器"""

import logging
import re
from pathlib import Path
from typing import Optional

import yaml

from app.models import Confidence, EventType, NewsItem, Platform
from app.parsers.normalizers import compute_content_hash, normalize_title, normalize_url

logger = logging.getLogger(__name__)


class RuleBasedClassifier:
    """ルールベースでニュースを分類する"""

    def __init__(self, rules_path: Optional[Path] = None):
        """
        Args:
            rules_path: rules.yamlのパス
        """
        if rules_path is None:
            rules_path = Path(__file__).parent.parent.parent / "config" / "rules.yaml"

        self.rules_path = rules_path
        self.rules = self._load_rules()

    def _load_rules(self) -> dict:
        """rules.yamlを読み込む"""
        try:
            with open(self.rules_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            logger.error(f"Failed to load rules: {e}")
            return {}

    def classify(self, item: dict) -> NewsItem:
        """
        アイテムを分類してNewsItemを生成する

        Args:
            item: Fetcherから取得したアイテム

        Returns:
            NewsItem: 分類済みのニュースアイテム
        """
        title = item.get("title", "")
        url = item.get("url", "")
        description = item.get("description", "")
        source_id = item.get("source_id", "")
        tier = item.get("tier", "aggregator")
        platforms_raw = item.get("platforms", [])

        # 正規化
        normalized_title = normalize_title(title)
        normalized_url = normalize_url(url)
        content_hash = compute_content_hash(f"{normalized_title}{description}")

        # プラットフォーム変換
        platforms = self._parse_platforms(platforms_raw)

        # イベントタイプと重要度を判定
        event_type, importance = self._classify_event(normalized_title, description)

        # 確度を判定
        confidence = self._classify_confidence(tier, normalized_title, description)

        # ハードウェア関連の特別処理
        if Platform.HARDWARE in platforms:
            if confidence == Confidence.SIGNAL:
                event_type = EventType.HARDWARE_SIGNAL
            elif confidence == Confidence.RUMOR:
                event_type = EventType.HARDWARE_RUMOR

        # what_changedを生成
        what_changed = self._generate_what_changed(event_type, item)

        return NewsItem(
            title=title,
            source_url=url,
            source_id=source_id,
            platforms=platforms,
            event_type=event_type,
            confidence=confidence,
            importance=importance,
            what_changed=what_changed,
            description=description[:500] if description else "",
            published_at=item.get("published"),
            content_hash=content_hash,
            normalized_url=normalized_url,
            normalized_title=normalized_title,
            raw_data=item,
        )

    def _parse_platforms(self, platforms_raw: list) -> list[Platform]:
        """プラットフォーム文字列をEnumに変換"""
        platforms = []
        for p in platforms_raw:
            try:
                platforms.append(Platform(p))
            except ValueError:
                logger.warning(f"Unknown platform: {p}")
        return platforms or [Platform.MULTI]

    def _classify_event(self, title: str, description: str) -> tuple[EventType, int]:
        """
        イベントタイプと重要度を判定する

        Returns:
            tuple[EventType, int]: (イベントタイプ, 重要度)
        """
        text = f"{title} {description}".lower()
        event_rules = self.rules.get("event_rules", [])

        for rule in event_rules:
            patterns = rule.get("patterns", [])
            for pattern in patterns:
                try:
                    if re.search(pattern, text, re.IGNORECASE):
                        event_type_str = rule.get("event_type", "OTHER")
                        importance = rule.get("importance", 3)

                        try:
                            event_type = EventType(event_type_str)
                        except ValueError:
                            event_type = EventType.OTHER

                        return event_type, importance
                except re.error as e:
                    logger.warning(f"Invalid regex pattern '{pattern}': {e}")
                    continue

        return EventType.OTHER, 3

    def _classify_confidence(self, tier: str, title: str, description: str) -> Confidence:
        """
        確度を判定する

        Args:
            tier: ソースのtier（primary/aggregator/signal）
            title: タイトル
            description: 説明文

        Returns:
            Confidence: 確度ラベル
        """
        confidence_rules = self.rules.get("confidence_rules", {})

        # まずtierで決定
        tier_mapping = confidence_rules.get("by_source_tier", {})
        base_confidence_str = tier_mapping.get(tier, "REPORTED")

        try:
            confidence = Confidence(base_confidence_str)
        except ValueError:
            confidence = Confidence.REPORTED

        # 噂ワードがあればRUMORに落とす
        override_patterns = confidence_rules.get("override_to_rumor_if_patterns", [])
        text = f"{title} {description}".lower()

        for pattern in override_patterns:
            if pattern.lower() in text:
                return Confidence.RUMOR

        return confidence

    def _generate_what_changed(self, event_type: EventType, item: dict) -> str:
        """what_changed（1行要約）を生成する"""
        extra = item.get("extra", {})

        messages = {
            EventType.RELEASE_DATE_CONFIRMED: "発売日が決定しました",
            EventType.DELAYED: "発売が延期されました",
            EventType.PREORDER_OPEN: "予約受付が開始されました",
            EventType.PRICE_ANNOUNCED: "価格が発表されました",
            EventType.ANNOUNCED: "新たに発表されました",
            EventType.EVENT_ANNOUNCED: "イベントが発表されました",
            EventType.DEMO_AVAILABLE: "体験版が配信開始",
            EventType.DEV_UPDATE: "開発状況がアップデートされました",
            EventType.PATCH_NOTES: "アップデートが配信されました",
            EventType.HARDWARE_CONFIRMED: "ハードウェアが正式発表されました",
            EventType.HARDWARE_SIGNAL: "ハードウェアの兆候が検出されました",
            EventType.HARDWARE_RUMOR: "ハードウェアの噂があります",
            EventType.RUMOR: "未確認の情報です",
            EventType.OTHER: "新着情報",
        }

        base_message = messages.get(event_type, "新着情報")

        # 発売日情報があれば追加
        if release_date := extra.get("release_date"):
            base_message = f"{base_message} ({release_date})"

        return base_message

    def is_indie(self, title: str, description: str) -> bool:
        """インディーゲームかどうかを判定"""
        indie_heuristics = self.rules.get("indie_heuristics", {})
        patterns = indie_heuristics.get("mark_indie_if_patterns", [])

        text = f"{title} {description}".lower()
        for pattern in patterns:
            if pattern.lower() in text:
                return True

        return False
