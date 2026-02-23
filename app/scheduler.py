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
        # デイリーダイジェスト（08:00 JST）
        digest_time = self.config.digest_time
        hour, minute = map(int, digest_time.split(":"))

        self.scheduler.add_job(
            self._run_digest,
            CronTrigger(hour=hour, minute=minute, timezone=self.jst),
            id="daily_digest",
            name="Daily Digest",
            replace_existing=True,
        )
        logger.info(f"Scheduled daily digest at {digest_time} JST")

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
        """デイリーダイジェストを実行"""
        logger.info("Running daily digest...")
        try:
            stats = self.core.run_digest_only()
            logger.info(f"Digest completed: {stats}")
        except Exception as e:
            logger.error(f"Digest failed: {e}")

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
