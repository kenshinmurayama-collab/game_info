"""分類器のテスト"""

import pytest
from pathlib import Path

from app.classifiers.rule_based import RuleBasedClassifier
from app.models import Confidence, EventType, Platform


@pytest.fixture
def classifier():
    """テスト用の分類器"""
    return RuleBasedClassifier()


class TestClassifyEvent:
    """イベントタイプ分類のテスト"""

    def test_release_date_confirmed_japanese(self, classifier):
        item = {
            "title": "ゲームタイトルの発売日が決定",
            "url": "https://example.com/news",
            "description": "2026年3月発売",
            "source_id": "test",
            "platforms": ["PS5"],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert result.event_type == EventType.RELEASE_DATE_CONFIRMED
        assert result.importance >= 4

    def test_release_date_confirmed_english(self, classifier):
        item = {
            "title": "Game Title Release Date Announced",
            "url": "https://example.com/news",
            "description": "Coming March 2026",
            "source_id": "test",
            "platforms": ["PS5"],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert result.event_type == EventType.RELEASE_DATE_CONFIRMED

    def test_delayed(self, classifier):
        item = {
            "title": "人気タイトルが発売延期",
            "url": "https://example.com/news",
            "description": "",
            "source_id": "test",
            "platforms": ["Switch2"],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert result.event_type == EventType.DELAYED

    def test_preorder(self, classifier):
        item = {
            "title": "新作ゲームの予約受付開始",
            "url": "https://example.com/news",
            "description": "",
            "source_id": "test",
            "platforms": ["PS5"],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert result.event_type == EventType.PREORDER_OPEN

    def test_nintendo_direct(self, classifier):
        item = {
            "title": "Nintendo Direct showcase set for tomorrow",
            "url": "https://nintendo.com/direct",
            "description": "ニンテンドーダイレクト開催",
            "source_id": "test",
            "platforms": ["Switch2"],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert result.event_type == EventType.EVENT_ANNOUNCED


class TestClassifyConfidence:
    """確度分類のテスト"""

    def test_primary_tier_is_confirmed(self, classifier):
        item = {
            "title": "公式発表",
            "url": "https://example.com/news",
            "description": "",
            "source_id": "test",
            "platforms": ["PS5"],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert result.confidence == Confidence.CONFIRMED

    def test_aggregator_tier_is_reported(self, classifier):
        item = {
            "title": "ニュース記事",
            "url": "https://example.com/news",
            "description": "",
            "source_id": "test",
            "platforms": ["PS5"],
            "tier": "aggregator",
        }
        result = classifier.classify(item)
        assert result.confidence == Confidence.REPORTED

    def test_signal_tier_is_signal(self, classifier):
        item = {
            "title": "特許情報",
            "url": "https://example.com/patent",
            "description": "",
            "source_id": "test",
            "platforms": ["Hardware"],
            "tier": "signal",
        }
        result = classifier.classify(item)
        assert result.confidence == Confidence.SIGNAL

    def test_rumor_keyword_overrides(self, classifier):
        item = {
            "title": "噂: 新作の情報がリーク",
            "url": "https://example.com/news",
            "description": "",
            "source_id": "test",
            "platforms": ["PS5"],
            "tier": "primary",  # primaryでも噂ワードでRUMORに
        }
        result = classifier.classify(item)
        assert result.confidence == Confidence.RUMOR


class TestWebhookType:
    """Webhook振り分けのテスト"""

    def test_confirmed_goes_to_main(self, classifier):
        item = {
            "title": "公式発表",
            "url": "https://example.com/news",
            "description": "",
            "source_id": "test",
            "platforms": ["PS5"],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert result.webhook_type == "main"

    def test_reported_goes_to_main(self, classifier):
        item = {
            "title": "ニュース",
            "url": "https://example.com/news",
            "description": "",
            "source_id": "test",
            "platforms": ["PS5"],
            "tier": "aggregator",
        }
        result = classifier.classify(item)
        assert result.webhook_type == "main"

    def test_signal_goes_to_rumor(self, classifier):
        item = {
            "title": "特許",
            "url": "https://example.com/patent",
            "description": "",
            "source_id": "test",
            "platforms": ["Hardware"],
            "tier": "signal",
        }
        result = classifier.classify(item)
        assert result.webhook_type == "rumor"

    def test_rumor_goes_to_rumor(self, classifier):
        item = {
            "title": "リーク情報",
            "url": "https://example.com/news",
            "description": "",
            "source_id": "test",
            "platforms": ["PS5"],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert result.webhook_type == "rumor"


class TestPlatformParsing:
    """プラットフォーム変換のテスト"""

    def test_single_platform(self, classifier):
        item = {
            "title": "テスト",
            "url": "https://example.com",
            "description": "",
            "source_id": "test",
            "platforms": ["PS5"],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert Platform.PS5 in result.platforms

    def test_multiple_platforms(self, classifier):
        item = {
            "title": "テスト",
            "url": "https://example.com",
            "description": "",
            "source_id": "test",
            "platforms": ["PS5", "Switch2"],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert Platform.PS5 in result.platforms
        assert Platform.SWITCH2 in result.platforms

    def test_empty_platforms_defaults_to_multi(self, classifier):
        item = {
            "title": "テスト",
            "url": "https://example.com",
            "description": "",
            "source_id": "test",
            "platforms": [],
            "tier": "primary",
        }
        result = classifier.classify(item)
        assert Platform.MULTI in result.platforms
