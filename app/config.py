"""設定読み込み"""

import os
from pathlib import Path
from typing import Optional

import yaml
from dotenv import load_dotenv

# .envを読み込む
load_dotenv()

# デフォルト値
DEFAULT_DIGEST_TIMES = ["08:00", "20:00"]
DEFAULT_FALLBACK_HOURS = 12


class Config:
    """アプリケーション設定"""

    def __init__(
        self,
        sources_path: Optional[Path] = None,
        rules_path: Optional[Path] = None,
    ):
        """
        Args:
            sources_path: sources.yamlのパス
            rules_path: rules.yamlのパス
        """
        base_dir = Path(__file__).parent.parent
        self.sources_path = sources_path or base_dir / "config" / "sources.yaml"
        self.rules_path = rules_path or base_dir / "config" / "rules.yaml"

        self.sources_config = self._load_yaml(self.sources_path)
        self.rules_config = self._load_yaml(self.rules_path)

    def _load_yaml(self, path: Path) -> dict:
        """YAMLファイルを読み込む"""
        try:
            with open(path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except FileNotFoundError:
            return {}

    @property
    def timezone(self) -> str:
        """タイムゾーン"""
        return self.sources_config.get("timezone", "Asia/Tokyo")

    @property
    def digest_time(self) -> str:
        """ダイジェスト送信時刻"""
        digest = self.sources_config.get("digest", {})
        return digest.get("time", "08:00")

    @property
    def max_items_per_message(self) -> int:
        """1メッセージあたりの最大アイテム数"""
        digest = self.sources_config.get("digest", {})
        return digest.get("max_items_per_message", 10)

    @property
    def dry_run(self) -> bool:
        """DRY_RUNモード（通知を送信しない）"""
        return os.getenv("DRY_RUN", "false").lower() in ("true", "1", "yes")

    @property
    def alerts_enabled(self) -> bool:
        """即時通知が有効か（環境変数でオーバーライド可能）"""
        # 環境変数が設定されていればそれを優先
        env_value = os.getenv("ALERTS_ENABLED")
        if env_value is not None:
            return env_value.lower() in ("true", "1", "yes")
        # なければsources.yamlの設定
        alerts = self.sources_config.get("alerts", {})
        return alerts.get("enabled", True)

    @property
    def importance_threshold(self) -> int:
        """即時通知の重要度閾値"""
        alerts = self.sources_config.get("alerts", {})
        return alerts.get("importance_threshold", 4)

    @property
    def sources(self) -> list[dict]:
        """ソース一覧"""
        return self.sources_config.get("sources", [])

    @property
    def signals(self) -> list[dict]:
        """シグナルソース一覧"""
        return self.sources_config.get("signals", [])

    @property
    def all_sources(self) -> list[dict]:
        """全ソース（sources + signals）"""
        return self.sources + self.signals

    @property
    def webhook_main(self) -> str:
        """Main Webhook URL"""
        return os.getenv("DISCORD_WEBHOOK_MAIN", "")

    @property
    def webhook_rumor(self) -> str:
        """Rumor Webhook URL"""
        return os.getenv("DISCORD_WEBHOOK_RUMOR", "")

    @property
    def digest_times(self) -> list[str]:
        """ダイジェスト送信時刻のリスト（HH:MM形式）"""
        env_value = os.getenv("DIGEST_TIMES")
        if env_value:
            return [t.strip() for t in env_value.split(",") if t.strip()]
        digest = self.sources_config.get("digest", {})
        return digest.get("times", DEFAULT_DIGEST_TIMES)

    @property
    def fallback_hours(self) -> int:
        """初回ダイジェスト時のフォールバック時間"""
        env_value = os.getenv("FALLBACK_HOURS")
        if env_value:
            try:
                return int(env_value)
            except ValueError:
                pass
        digest = self.sources_config.get("digest", {})
        return digest.get("fallback_hours", DEFAULT_FALLBACK_HOURS)

    @property
    def site_base_url(self) -> str:
        """静的サイトのベースURL"""
        return os.getenv("SITE_BASE_URL", "")

    @property
    def site_output_dir(self) -> Path:
        """静的サイトの出力ディレクトリ"""
        env_value = os.getenv("SITE_OUTPUT_DIR")
        if env_value:
            return Path(env_value)
        return Path(__file__).parent.parent / "public"

    def get_rss_sources(self) -> list[dict]:
        """RSS取得のソースを返す"""
        return [s for s in self.all_sources if s.get("fetch") == "rss"]

    def get_html_sources(self) -> list[dict]:
        """HTML取得のソースを返す"""
        return [s for s in self.all_sources if s.get("fetch") == "html"]

    def get_playwright_sources(self) -> list[dict]:
        """Playwright取得のソースを返す"""
        return [s for s in self.all_sources if s.get("fetch") == "playwright"]
