"""コア処理（オーケストレーション）"""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from app.classifiers import RuleBasedClassifier
from app.config import Config
from app.fetchers import HTMLFetcher, RSSFetcher
from app.models import NewsItem
from app.notifiers import DiscordNotifier
from app.storage import SQLiteStorage

logger = logging.getLogger(__name__)


class GameInfoCore:
    """ゲーム情報取得・通知のコア処理"""

    def __init__(self, config: Config):
        self.config = config
        self.storage = SQLiteStorage()
        self.classifier = RuleBasedClassifier(config.rules_path)
        self.notifier = DiscordNotifier(
            webhook_main=config.webhook_main,
            webhook_rumor=config.webhook_rumor,
            dry_run=config.dry_run,
        )
        self.jst = ZoneInfo(config.timezone)

    def run_once(self, send_alerts: bool = True, send_digest: bool = False) -> dict:
        """
        1回実行する

        Args:
            send_alerts: 即時通知を送信するか
            send_digest: ダイジェストを送信するか

        Returns:
            dict: 実行結果の統計
        """
        stats = {
            "fetched": 0,
            "new": 0,
            "updated": 0,
            "alerts_sent": 0,
            "digest_sent": False,
            "errors": [],
        }

        # 全ソースからフェッチ
        all_items = []

        # RSS
        for source_config in self.config.get_rss_sources():
            try:
                fetcher = RSSFetcher(source_config)
                result = fetcher.fetch()

                if result.success:
                    stats["fetched"] += result.item_count
                    for item_data in result.items:
                        news_item = self.classifier.classify(item_data)
                        all_items.append(news_item)
                else:
                    stats["errors"].append(f"{source_config['id']}: {result.error}")
            except Exception as e:
                logger.error(f"Error fetching {source_config['id']}: {e}")
                stats["errors"].append(f"{source_config['id']}: {e}")

        # HTML
        for source_config in self.config.get_html_sources():
            try:
                fetcher = HTMLFetcher(source_config)
                result = fetcher.fetch()

                if result.success:
                    stats["fetched"] += result.item_count
                    for item_data in result.items:
                        news_item = self.classifier.classify(item_data)
                        all_items.append(news_item)
                else:
                    stats["errors"].append(f"{source_config['id']}: {result.error}")
            except Exception as e:
                logger.error(f"Error fetching {source_config['id']}: {e}")
                stats["errors"].append(f"{source_config['id']}: {e}")

        # 重複チェックと保存
        new_items = []
        for item in all_items:
            if not self.storage.is_duplicate(item):
                if self.storage.is_updated(item):
                    stats["updated"] += 1
                else:
                    stats["new"] += 1
                    new_items.append(item)

                self.storage.save(item)

        logger.info(
            f"Fetched: {stats['fetched']}, New: {stats['new']}, "
            f"Updated: {stats['updated']}"
        )

        # 即時通知
        if send_alerts and self.config.alerts_enabled:
            alert_items = [
                item for item in new_items
                if item.is_alert_target
            ]

            for item in alert_items:
                if self.notifier.send_alert(item):
                    self.storage.mark_notified(item, item.webhook_type)
                    stats["alerts_sent"] += 1

            logger.info(f"Alerts sent: {stats['alerts_sent']}")

        # ダイジェスト
        if send_digest:
            items_for_digest = self.storage.get_items_for_digest(since_hours=24)
            main_ok, rumor_ok = self.notifier.send_both_digests(
                items_for_digest,
                title=f"デイリーダイジェスト ({datetime.now(self.jst).strftime('%Y-%m-%d')})",
            )
            stats["digest_sent"] = main_ok and rumor_ok

            # 通知済みマーク
            for item in items_for_digest:
                self.storage.mark_notified(item, item.webhook_type)

        return stats

    def run_digest_only(self) -> dict:
        """ダイジェストのみ送信"""
        return self.run_once(send_alerts=False, send_digest=True)

    def cleanup(self, days: int = 30):
        """古いデータをクリーンアップ"""
        self.storage.cleanup_old_items(days=days)
