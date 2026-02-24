"""Discord Webhook通知"""

import logging
import os
import time
from typing import Optional

import requests

from app.models import Confidence, DigestMessage, NewsItem

logger = logging.getLogger(__name__)

# Discord Webhookの制限
MAX_EMBEDS_PER_MESSAGE = 10
RATE_LIMIT_DELAY = 1.0  # 秒
MAX_RETRIES = 3  # 最大リトライ回数


class DiscordNotifier:
    """Discord Webhookを使用した通知"""

    def __init__(
        self,
        webhook_main: Optional[str] = None,
        webhook_rumor: Optional[str] = None,
        dry_run: Optional[bool] = None,
    ):
        """
        Args:
            webhook_main: Main Webhook URL（CONFIRMED/REPORTED用）
            webhook_rumor: Rumor Webhook URL（SIGNAL/RUMOR用）
            dry_run: Trueなら通知を送信しない（テスト用）
        """
        self.webhook_main = webhook_main or os.getenv("DISCORD_WEBHOOK_MAIN", "")
        self.webhook_rumor = webhook_rumor or os.getenv("DISCORD_WEBHOOK_RUMOR", "")

        # DRY_RUN: 環境変数または引数で設定
        if dry_run is not None:
            self.dry_run = dry_run
        else:
            self.dry_run = os.getenv("DRY_RUN", "false").lower() in ("true", "1", "yes")

        if self.dry_run:
            logger.info("DRY_RUN mode: notifications will NOT be sent")

        if not self.webhook_main:
            logger.warning("DISCORD_WEBHOOK_MAIN is not set")
        if not self.webhook_rumor:
            logger.warning("DISCORD_WEBHOOK_RUMOR is not set")

    def _get_webhook_url(self, webhook_type: str) -> str:
        """webhook_typeに応じたURLを返す"""
        if webhook_type == "main":
            return self.webhook_main
        return self.webhook_rumor

    def send_alert(self, item: NewsItem) -> bool:
        """
        即時通知を送信する

        Args:
            item: 通知するアイテム

        Returns:
            bool: 成功ならTrue
        """
        webhook_url = self._get_webhook_url(item.webhook_type)
        if not webhook_url:
            logger.error(f"Webhook URL not configured for {item.webhook_type}")
            return False

        # 警告プレフィックス
        alert_prefix = ""
        if item.confidence == Confidence.RUMOR:
            alert_prefix = "⚠️ **[RUMOR]** "
        elif item.confidence == Confidence.SIGNAL:
            alert_prefix = "⚠️ **[SIGNAL]** "
        else:
            alert_prefix = "🔔 **[速報]** "

        # Embed作成
        digest = DigestMessage(items=[item], webhook_type=item.webhook_type, is_alert=True)
        embeds = digest.to_discord_embeds(max_items=1)

        payload = {
            "content": f"{alert_prefix}{item.title}",
            "embeds": embeds,
        }

        return self._send(webhook_url, payload)

    def send_digest(
        self,
        items: list[NewsItem],
        webhook_type: str,
        title: str = "デイリーダイジェスト",
    ) -> bool:
        """
        ダイジェストを送信する（10件ずつ分割）

        Args:
            items: 通知するアイテムのリスト
            webhook_type: "main" or "rumor"
            title: ダイジェストのタイトル

        Returns:
            bool: 全て成功ならTrue
        """
        if not items:
            logger.info(f"No items to send for {webhook_type} digest")
            return True

        webhook_url = self._get_webhook_url(webhook_type)
        if not webhook_url:
            logger.error(f"Webhook URL not configured for {webhook_type}")
            return False

        # webhook_typeでフィルタリング
        filtered_items = [item for item in items if item.webhook_type == webhook_type]
        if not filtered_items:
            logger.info(f"No items matching {webhook_type}")
            return True

        # 10件ずつ分割
        success = True
        for i in range(0, len(filtered_items), MAX_EMBEDS_PER_MESSAGE):
            chunk = filtered_items[i : i + MAX_EMBEDS_PER_MESSAGE]
            chunk_num = i // MAX_EMBEDS_PER_MESSAGE + 1
            total_chunks = (len(filtered_items) - 1) // MAX_EMBEDS_PER_MESSAGE + 1

            digest = DigestMessage(items=chunk, webhook_type=webhook_type)
            embeds = digest.to_discord_embeds(max_items=MAX_EMBEDS_PER_MESSAGE)

            # ヘッダーメッセージ
            if webhook_type == "rumor":
                header = f"📢 **{title}（噂・兆候）** ({chunk_num}/{total_chunks})"
            else:
                header = f"📢 **{title}** ({chunk_num}/{total_chunks})"

            payload = {
                "content": header,
                "embeds": embeds,
            }

            if not self._send(webhook_url, payload):
                success = False

            # レート制限対策
            if i + MAX_EMBEDS_PER_MESSAGE < len(filtered_items):
                time.sleep(RATE_LIMIT_DELAY)

        return success

    def send_both_digests(
        self,
        items: list[NewsItem],
        title: str = "デイリーダイジェスト",
    ) -> tuple[bool, bool]:
        """
        Main と Rumor 両方のダイジェストを送信する

        Args:
            items: 通知するアイテムのリスト
            title: ダイジェストのタイトル

        Returns:
            tuple[bool, bool]: (main成功, rumor成功)
        """
        main_success = self.send_digest(items, "main", title)
        rumor_success = self.send_digest(items, "rumor", title)
        return main_success, rumor_success

    def send_digest_link(
        self,
        webhook_type: str,
        site_url: str,
        stats: dict,
        top_items: Optional[list[NewsItem]] = None,
        max_top_items: int = 5,
    ) -> bool:
        """
        ダイジェストリンク通知を送信する（URL中心、1通のみ）

        Args:
            webhook_type: "main" or "rumor"
            site_url: サイトURL（例: https://user.github.io/game_info/main.html）
            stats: 統計情報 {"new": int, "updated": int}
            top_items: 重要度上位のアイテム（オプション）
            max_top_items: 上位アイテムの最大表示数

        Returns:
            bool: 成功ならTrue
        """
        webhook_url = self._get_webhook_url(webhook_type)
        if not webhook_url:
            logger.error(f"Webhook URL not configured for {webhook_type}")
            return False

        # ヘッダー
        from datetime import datetime
        from zoneinfo import ZoneInfo

        jst = ZoneInfo("Asia/Tokyo")
        now_str = datetime.now(jst).strftime("%Y-%m-%d %H:%M")

        new_count = stats.get("new", 0)
        updated_count = stats.get("updated", 0)

        if webhook_type == "rumor":
            header = f"📢 **Digest ({now_str}) - Rumor** / New: {new_count} Updated: {updated_count}"
        else:
            header = f"📢 **Digest ({now_str}) - Main** / New: {new_count} Updated: {updated_count}"

        # 本文
        lines = [header, "", f"🔗 **詳細はこちら:** {site_url}"]

        # 上位アイテムを箇条書き（オプション）
        if top_items:
            items_to_show = [
                item for item in top_items
                if item.webhook_type == webhook_type
            ][:max_top_items]

            if items_to_show:
                lines.append("")
                lines.append("**📌 注目トピック:**")
                for item in items_to_show:
                    platforms = "/".join(p.value for p in item.platforms) if item.platforms else ""
                    prefix = f"[{platforms}] " if platforms else ""
                    lines.append(f"• {prefix}{item.title[:60]}{'...' if len(item.title) > 60 else ''}")

        if webhook_type == "rumor":
            lines.append("")
            lines.append("⚠️ _Rumorには未確認情報が含まれます_")

        content = "\n".join(lines)

        payload = {"content": content}

        return self._send_text(webhook_url, payload)

    def _send(self, webhook_url: str, payload: dict, retry_count: int = 0) -> bool:
        """
        Discord Webhookにペイロードを送信する

        Args:
            webhook_url: Webhook URL
            payload: 送信データ
            retry_count: 現在のリトライ回数

        Returns:
            bool: 成功ならTrue
        """
        # DRY_RUNモードなら送信せずに成功を返す
        if self.dry_run:
            logger.info(f"[DRY_RUN] Would send: {payload.get('content', '')[:50]}...")
            return True

        # embedsが空の場合は送信しない
        embeds = payload.get("embeds", [])
        if not embeds:
            logger.info("Skipping send: no embeds to send")
            return True

        try:
            response = requests.post(
                webhook_url,
                json=payload,
                timeout=30,
            )

            if response.status_code == 429:
                # レート制限
                if retry_count >= MAX_RETRIES:
                    logger.error(f"Max retries ({MAX_RETRIES}) exceeded for rate limit")
                    return False

                retry_after = response.json().get("retry_after", 5)
                # 指数バックオフ: retry_after * (2 ^ retry_count)
                wait_time = min(retry_after * (2 ** retry_count), 60)
                logger.warning(f"Rate limited, waiting {wait_time}s (retry {retry_count + 1}/{MAX_RETRIES})")
                time.sleep(wait_time)
                return self._send(webhook_url, payload, retry_count + 1)

            # 4xx エラー（429除く）の場合はレスポンスボディをログ出力
            if 400 <= response.status_code < 500 and response.status_code != 429:
                logger.error(
                    f"Discord API error {response.status_code}: {response.text[:500]}"
                )
                return False

            response.raise_for_status()
            logger.info("Discord notification sent successfully")
            return True

        except requests.RequestException as e:
            logger.error(f"Discord notification failed: {e}")
            return False

    def _send_text(self, webhook_url: str, payload: dict, retry_count: int = 0) -> bool:
        """
        テキストのみのペイロードを送信する（embeds不要）

        Args:
            webhook_url: Webhook URL
            payload: 送信データ
            retry_count: 現在のリトライ回数

        Returns:
            bool: 成功ならTrue
        """
        # DRY_RUNモードなら送信せずに成功を返す
        if self.dry_run:
            logger.info(f"[DRY_RUN] Would send: {payload.get('content', '')[:100]}...")
            return True

        try:
            response = requests.post(
                webhook_url,
                json=payload,
                timeout=30,
            )

            if response.status_code == 429:
                # レート制限
                if retry_count >= MAX_RETRIES:
                    logger.error(f"Max retries ({MAX_RETRIES}) exceeded for rate limit")
                    return False

                retry_after = response.json().get("retry_after", 5)
                wait_time = min(retry_after * (2 ** retry_count), 60)
                logger.warning(f"Rate limited, waiting {wait_time}s (retry {retry_count + 1}/{MAX_RETRIES})")
                time.sleep(wait_time)
                return self._send_text(webhook_url, payload, retry_count + 1)

            # 4xx エラー（429除く）の場合はレスポンスボディをログ出力
            if 400 <= response.status_code < 500 and response.status_code != 429:
                logger.error(
                    f"Discord API error {response.status_code}: {response.text[:500]}"
                )
                return False

            response.raise_for_status()
            logger.info("Discord notification sent successfully")
            return True

        except requests.RequestException as e:
            logger.error(f"Discord notification failed: {e}")
            return False
