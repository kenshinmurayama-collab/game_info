"""スケジューラ（常駐モード用）"""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.config import Config
from app.core import GameInfoCore

logger = logging.getLogger(__name__)


class GameInfoScheduler:
    """APSchedulerを使用したスケジューラ"""

    def __init__(self, config: Config):
        self.config = config
        self.core = GameInfoCore(config)
        self.jst = ZoneInfo(config.timezone)
        self.scheduler = BlockingScheduler(timezone=self.jst)

    def setup(self):
        """スケジュールを設定する"""
        # ダイジェスト（08:00, 20:00 JST等）
        digest_times = self.config.digest_times
        for i, digest_time in enumerate(digest_times):
            hour, minute = map(int, digest_time.split(":"))

            self.scheduler.add_job(
                self._run_digest_link,
                CronTrigger(hour=hour, minute=minute, timezone=self.jst),
                id=f"digest_{i}",
                name=f"Digest ({digest_time})",
                replace_existing=True,
            )
            logger.info(f"Scheduled digest at {digest_time} JST")

        # 定期フェッチ（15分ごと）
        self.scheduler.add_job(
            self._run_fetch,
            IntervalTrigger(minutes=15),
            id="periodic_fetch",
            name="Periodic Fetch",
            replace_existing=True,
        )
        logger.info("Scheduled periodic fetch every 15 minutes")

        # 週次クリーンアップ（毎週日曜 03:00）
        self.scheduler.add_job(
            self._run_cleanup,
            CronTrigger(day_of_week="sun", hour=3, minute=0, timezone=self.jst),
            id="weekly_cleanup",
            name="Weekly Cleanup",
            replace_existing=True,
        )
        logger.info("Scheduled weekly cleanup on Sundays at 03:00 JST")

    def _run_fetch(self):
        """定期フェッチを実行"""
        logger.info("Running periodic fetch...")
        try:
            stats = self.core.run_once(send_alerts=True, send_digest=False)
            logger.info(f"Fetch completed: {stats}")
        except Exception as e:
            logger.error(f"Fetch failed: {e}")

    def _run_digest(self):
        """デイリーダイジェストを実行（旧方式: embed大量送信）"""
        logger.info("Running daily digest (legacy)...")
        try:
            stats = self.core.run_digest_only()
            logger.info(f"Digest completed: {stats}")
        except Exception as e:
            logger.error(f"Digest failed: {e}")

    def _run_digest_link(self):
        """ダイジェストを実行（新方式: 静的サイト + URL通知）"""
        logger.info("Running digest link...")
        try:
            stats = self.core.run_digest_link()
            logger.info(
                f"Digest link completed: Main={stats['main_items']}, "
                f"Rumor={stats['rumor_items']}, "
                f"Sent: main={stats['main_sent']}, rumor={stats['rumor_sent']}"
            )
        except Exception as e:
            logger.error(f"Digest link failed: {e}")

    def _run_cleanup(self):
        """週次クリーンアップを実行"""
        logger.info("Running weekly cleanup...")
        try:
            self.core.cleanup(days=30)
            logger.info("Cleanup completed")
        except Exception as e:
            logger.error(f"Cleanup failed: {e}")

    def start(self):
        """スケジューラを開始する"""
        self.setup()
        logger.info("Starting scheduler...")
        logger.info(f"Current time: {datetime.now(self.jst)}")

        # 起動時に1回フェッチ
        self._run_fetch()

        try:
            self.scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Scheduler stopped")
