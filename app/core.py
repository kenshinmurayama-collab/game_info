"""コア処理（オーケストレーション）"""

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.classifiers import RuleBasedClassifier
from app.config import Config
from app.fetchers import HTMLFetcher, RSSFetcher
from app.models import NewsItem
from app.notifiers import DiscordNotifier
from app.site_generator import SiteGenerator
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
        self.site_generator = SiteGenerator(
            output_dir=config.site_output_dir,
            site_base_url=config.site_base_url,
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

            # 通知済みマーク（成功したwebhook_typeのアイテムのみ）
            for item in items_for_digest:
                if item.webhook_type == "main" and main_ok:
                    self.storage.mark_notified(item, item.webhook_type)
                elif item.webhook_type == "rumor" and rumor_ok:
                    self.storage.mark_notified(item, item.webhook_type)

        return stats

    def run_digest_only(self) -> dict:
        """ダイジェストのみ送信（旧方式: embed大量送信）"""
        return self.run_once(send_alerts=False, send_digest=True)

    def run_digest_link(self) -> dict:
        """
        新方式ダイジェスト実行（静的サイト生成 + URLリンク通知）

        フロー:
        1. last_digest_at を取得（main/rumor共通）
        2. dt以降のitemsを取得
        3. サイト生成（public/更新）
        4. DiscordにURL通知（main/rumor）
        5. 成功した webhook_type の last_digest_at を now に更新

        Returns:
            dict: 実行結果
        """
        now = datetime.now(self.jst)
        stats = {
            "main_items": 0,
            "rumor_items": 0,
            "main_sent": False,
            "rumor_sent": False,
            "site_generated": False,
            "period_start": None,
            "period_end": now.isoformat(),
        }

        # 1. 前回ダイジェスト時刻を取得（main/rumor共通）
        last_digest_at = self.storage.get_last_digest_at("main")  # 共通で管理
        if last_digest_at is None:
            # 初回フォールバック
            last_digest_at = now - timedelta(hours=self.config.fallback_hours)
            logger.info(f"No previous digest found, using fallback: {last_digest_at}")

        stats["period_start"] = last_digest_at.isoformat()

        # 2. dt以降のitemsを取得
        main_items = self.storage.get_items_since(last_digest_at, webhook_type="main")
        rumor_items = self.storage.get_items_since(last_digest_at, webhook_type="rumor")

        stats["main_items"] = len(main_items)
        stats["rumor_items"] = len(rumor_items)

        logger.info(f"Digest items - Main: {len(main_items)}, Rumor: {len(rumor_items)}")

        # 3. サイト生成
        try:
            site_result = self.site_generator.generate(
                main_items=main_items,
                rumor_items=rumor_items,
                period_start=last_digest_at,
                period_end=now,
            )
            stats["site_generated"] = True
            logger.info(f"Site generated: {site_result['output_dir']}")
        except Exception as e:
            logger.error(f"Site generation failed: {e}")
            return stats

        # 4. Discord通知（URL中心）
        # 重要度上位アイテムを取得（オプション）
        all_items = main_items + rumor_items
        top_items = sorted(all_items, key=lambda x: x.importance, reverse=True)[:10]

        # Main 通知
        if main_items or self.config.site_base_url:  # アイテムがなくても通知
            main_url = site_result.get("main_url", "")
            main_stats = {"new": len(main_items), "updated": 0}
            stats["main_sent"] = self.notifier.send_digest_link(
                webhook_type="main",
                site_url=main_url,
                stats=main_stats,
                top_items=top_items,
            )

        # Rumor 通知
        if rumor_items or self.config.site_base_url:  # アイテムがなくても通知
            rumor_url = site_result.get("rumor_url", "")
            rumor_stats = {"new": len(rumor_items), "updated": 0}
            stats["rumor_sent"] = self.notifier.send_digest_link(
                webhook_type="rumor",
                site_url=rumor_url,
                stats=rumor_stats,
                top_items=top_items,
            )

        # 5. 成功時のみ last_digest_at を更新
        # main/rumor 両方成功した場合のみ更新（取りこぼし防止）
        if stats["main_sent"] and stats["rumor_sent"]:
            self.storage.set_last_digest_at("main", now)
            self.storage.set_last_digest_at("rumor", now)
            logger.info(f"Updated last_digest_at to {now}")
        else:
            logger.warning("Digest partially failed, last_digest_at not updated")

        return stats

    def cleanup(self, days: int = 30):
        """古いデータをクリーンアップ"""
        self.storage.cleanup_old_items(days=days)
