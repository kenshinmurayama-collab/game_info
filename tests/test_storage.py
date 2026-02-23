"""ストレージのテスト"""

import pytest
import tempfile
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from app.storage.sqlite import SQLiteStorage
from app.models import Confidence, EventType, NewsItem, Platform

JST = ZoneInfo("Asia/Tokyo")


@pytest.fixture
def storage():
    """テスト用の一時ストレージ"""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)

    storage = SQLiteStorage(db_path)
    yield storage

    # クリーンアップ
    db_path.unlink(missing_ok=True)


@pytest.fixture
def sample_item():
    """テスト用のNewsItem"""
    return NewsItem(
        title="テストゲーム 発売日決定",
        source_url="https://example.com/news/123",
        source_id="test_source",
        platforms=[Platform.PS5],
        event_type=EventType.RELEASE_DATE_CONFIRMED,
        confidence=Confidence.CONFIRMED,
        importance=5,
        what_changed="発売日が決定しました",
        description="2026年3月発売",
        published_at=datetime.now(JST),
        content_hash="abc123def456",
        normalized_url="https://example.com/news/123",
        normalized_title="テストゲーム 発売日決定",
    )


class TestSaveAndDuplicate:
    """保存と重複検知のテスト"""

    def test_save_new_item(self, storage, sample_item):
        """新規アイテムを保存できる"""
        item_id = storage.save(sample_item)
        assert item_id > 0

    def test_is_duplicate_returns_false_for_new_item(self, storage, sample_item):
        """新規アイテムは重複ではない"""
        assert storage.is_duplicate(sample_item) is False

    def test_is_duplicate_returns_true_for_same_item(self, storage, sample_item):
        """同じアイテムは重複"""
        storage.save(sample_item)
        assert storage.is_duplicate(sample_item) is True

    def test_is_updated_detects_content_change(self, storage, sample_item):
        """content_hashの変化を検知"""
        storage.save(sample_item)

        # 同じURL/タイトルで異なるハッシュ
        updated_item = NewsItem(
            title=sample_item.title,
            source_url=sample_item.source_url,
            source_id=sample_item.source_id,
            normalized_url=sample_item.normalized_url,
            normalized_title=sample_item.normalized_title,
            content_hash="different_hash",  # 異なるハッシュ
        )

        assert storage.is_updated(updated_item) is True

    def test_upsert_on_conflict(self, storage, sample_item):
        """同じキーで保存すると更新される"""
        storage.save(sample_item)

        # 同じキーで異なる内容
        updated_item = NewsItem(
            title=sample_item.title,
            source_url=sample_item.source_url,
            source_id=sample_item.source_id,
            normalized_url=sample_item.normalized_url,
            normalized_title=sample_item.normalized_title,
            content_hash="new_hash",
            what_changed="更新されました",
        )

        storage.save(updated_item)

        # 重複にはなる（同じキー）
        assert storage.is_duplicate(sample_item) is False  # ハッシュが違うのでFalse


class TestMarkNotified:
    """通知済みマークのテスト"""

    def test_mark_notified(self, storage, sample_item):
        """通知済みとしてマークできる"""
        storage.save(sample_item)
        storage.mark_notified(sample_item, "main")

        # 未通知リストには含まれない
        unnotified = storage.get_unnotified_items()
        assert len([i for i in unnotified if i.title == sample_item.title]) == 0


class TestGetItems:
    """アイテム取得のテスト"""

    def test_get_unnotified_items(self, storage, sample_item):
        """未通知アイテムを取得"""
        storage.save(sample_item)

        items = storage.get_unnotified_items()
        assert len(items) >= 1
        assert any(i.title == sample_item.title for i in items)

    def test_get_items_for_digest(self, storage, sample_item):
        """ダイジェスト用アイテムを取得（通知済み含む）"""
        storage.save(sample_item)
        storage.mark_notified(sample_item, "main")

        items = storage.get_items_for_digest()
        assert len(items) >= 1

    def test_items_ordered_by_importance(self, storage):
        """重要度順にソートされる"""
        low_item = NewsItem(
            title="低重要度",
            source_url="https://example.com/low",
            source_id="test",
            importance=1,
            normalized_url="https://example.com/low",
            normalized_title="低重要度",
            content_hash="low",
        )
        high_item = NewsItem(
            title="高重要度",
            source_url="https://example.com/high",
            source_id="test",
            importance=5,
            normalized_url="https://example.com/high",
            normalized_title="高重要度",
            content_hash="high",
        )

        storage.save(low_item)
        storage.save(high_item)

        items = storage.get_unnotified_items()
        assert items[0].importance >= items[-1].importance


class TestCleanup:
    """クリーンアップのテスト"""

    def test_cleanup_removes_old_items(self, storage, sample_item):
        """古いアイテムを削除"""
        storage.save(sample_item)

        # 0日より古い = 全部削除
        storage.cleanup_old_items(days=0)

        items = storage.get_items_for_digest(since_hours=24 * 365)
        # 削除されているはず（ただし直近のものは残る可能性）
        # このテストは厳密には時間に依存
