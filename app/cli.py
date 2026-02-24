"""CLI"""

import argparse
import logging
import sys

from app.config import Config
from app.core import GameInfoCore
from app.scheduler import GameInfoScheduler


def setup_logging(verbose: bool = False):
    """ログ設定"""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def cmd_run(args):
    """runサブコマンド"""
    setup_logging(args.verbose)
    config = Config()

    if args.daemon:
        # 常駐モード
        scheduler = GameInfoScheduler(config)
        scheduler.start()
    else:
        # 1回実行
        core = GameInfoCore(config)
        stats = core.run_once(
            send_alerts=not args.no_alerts,
            send_digest=args.digest,
        )

        print(f"Fetched: {stats['fetched']}")
        print(f"New: {stats['new']}")
        print(f"Updated: {stats['updated']}")
        print(f"Alerts sent: {stats['alerts_sent']}")

        if stats["errors"]:
            print(f"Errors: {len(stats['errors'])}")
            for err in stats["errors"]:
                print(f"  - {err}")


def cmd_digest(args):
    """digestサブコマンド（旧方式: embed大量送信）"""
    setup_logging(args.verbose)
    config = Config()
    core = GameInfoCore(config)
    stats = core.run_digest_only()

    print(f"Digest sent: {stats['digest_sent']}")


def cmd_digest_link(args):
    """digest-linkサブコマンド（新方式: 静的サイト + URL通知）"""
    setup_logging(args.verbose)
    config = Config()
    core = GameInfoCore(config)
    stats = core.run_digest_link()

    print(f"Period: {stats['period_start']} - {stats['period_end']}")
    print(f"Main items: {stats['main_items']}")
    print(f"Rumor items: {stats['rumor_items']}")
    print(f"Site generated: {stats['site_generated']}")
    print(f"Main sent: {stats['main_sent']}")
    print(f"Rumor sent: {stats['rumor_sent']}")


def cmd_cleanup(args):
    """cleanupサブコマンド"""
    setup_logging(args.verbose)
    config = Config()
    core = GameInfoCore(config)
    core.cleanup(days=args.days)

    print(f"Cleaned up items older than {args.days} days")


def cmd_test_notify(args):
    """test-notifyサブコマンド（通知テスト）"""
    setup_logging(args.verbose)
    config = Config()

    from app.models import Confidence, EventType, NewsItem, Platform, now_jst
    from app.notifiers import DiscordNotifier

    notifier = DiscordNotifier(
        webhook_main=config.webhook_main,
        webhook_rumor=config.webhook_rumor,
    )

    # テスト用アイテム
    test_item = NewsItem(
        title="テスト通知: ゲーム情報お知らせツール",
        source_url="https://example.com/test",
        source_id="test",
        platforms=[Platform.PS5, Platform.SWITCH2],
        event_type=EventType.ANNOUNCED,
        confidence=Confidence.CONFIRMED,
        importance=5,
        what_changed="これはテスト通知です",
        published_at=now_jst(),
    )

    if args.webhook == "main":
        success = notifier.send_alert(test_item)
    elif args.webhook == "rumor":
        test_item.confidence = Confidence.RUMOR
        success = notifier.send_alert(test_item)
    else:
        # 両方テスト
        test_item_rumor = NewsItem(
            title="テスト通知（噂）: ゲーム情報お知らせツール",
            source_url="https://example.com/test-rumor",
            source_id="test",
            platforms=[Platform.HARDWARE],
            event_type=EventType.HARDWARE_RUMOR,
            confidence=Confidence.RUMOR,
            importance=2,
            what_changed="これは噂チャンネルのテスト通知です",
            published_at=now_jst(),
        )
        notifier.send_alert(test_item)
        success = notifier.send_alert(test_item_rumor)

    print(f"Test notification sent: {success}")


def main():
    """メインエントリポイント"""
    parser = argparse.ArgumentParser(
        description="ゲーム情報お知らせツール",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="詳細ログを出力",
    )

    subparsers = parser.add_subparsers(dest="command", help="サブコマンド")

    # run
    run_parser = subparsers.add_parser("run", help="情報を取得して通知")
    run_parser.add_argument(
        "--once",
        action="store_true",
        default=True,
        help="1回だけ実行（デフォルト）",
    )
    run_parser.add_argument(
        "--daemon",
        action="store_true",
        help="常駐モードで実行",
    )
    run_parser.add_argument(
        "--digest",
        action="store_true",
        help="ダイジェストも送信",
    )
    run_parser.add_argument(
        "--no-alerts",
        action="store_true",
        help="即時通知を送信しない",
    )
    run_parser.set_defaults(func=cmd_run)

    # digest（旧方式）
    digest_parser = subparsers.add_parser("digest", help="ダイジェストのみ送信（旧方式: embed大量）")
    digest_parser.set_defaults(func=cmd_digest)

    # digest-link（新方式）
    digest_link_parser = subparsers.add_parser(
        "digest-link",
        help="ダイジェスト送信（新方式: 静的サイト + URL通知）"
    )
    digest_link_parser.set_defaults(func=cmd_digest_link)

    # cleanup
    cleanup_parser = subparsers.add_parser("cleanup", help="古いデータを削除")
    cleanup_parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="何日より前のデータを削除するか（デフォルト: 30）",
    )
    cleanup_parser.set_defaults(func=cmd_cleanup)

    # test-notify
    test_parser = subparsers.add_parser("test-notify", help="通知テスト")
    test_parser.add_argument(
        "--webhook",
        choices=["main", "rumor", "both"],
        default="both",
        help="テストするWebhook（デフォルト: both）",
    )
    test_parser.set_defaults(func=cmd_test_notify)

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()
