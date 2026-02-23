# ゲーム情報お知らせツール

PS5 / Switch2 / 次世代ハードの最新情報を複数ソースから収集し、Discord Webhookに通知するツールです。

## 機能

- **情報収集**: PlayStation Blog、Nintendo、Gematsu、VGC、ファミ通等から最新情報を取得
- **自動分類**: 発売日決定、延期、予約開始、価格発表などを自動分類
- **確度ラベル**: CONFIRMED / REPORTED / SIGNAL / RUMOR の4段階で確度を付与
- **通知振り分け**:
  - Main Webhook: CONFIRMED / REPORTED（確定・報道）
  - Rumor Webhook: SIGNAL / RUMOR（兆候・噂）
- **即時通知**: 重要度4以上のニュースは即時通知
- **デイリーダイジェスト**: 毎日08:00 JSTにまとめて通知

## 動作環境

- **Python 3.11以上**（推奨: 3.11.x）
- macOS / Linux / Windows

## セットアップ

### 1. Python 3.11のインストール（macOS）

```bash
# Homebrewでインストール
brew install python@3.11

# バージョン確認
python3.11 --version
```

### 2. 依存関係のインストール

```bash
# venvを作成（Python 3.11を明示）
python3.11 -m venv venv
source venv/bin/activate  # macOS/Linux
# または
.\venv\Scripts\activate  # Windows

# pipを更新
pip install -U pip

# 依存関係をインストール
pip install -e .

# 開発用（テスト実行に必要）
pip install -e ".[dev]"
```

### 3. 環境変数の設定

`.env`ファイルを作成し、Discord Webhook URLを設定します。

```bash
cp .env.example .env
# .envを編集してWebhook URLを設定
```

```bash
# 必須: Discord Webhook URL
DISCORD_WEBHOOK_MAIN=https://discord.com/api/webhooks/YOUR_MAIN_WEBHOOK
DISCORD_WEBHOOK_RUMOR=https://discord.com/api/webhooks/YOUR_RUMOR_WEBHOOK

# オプション: 通知制御
DRY_RUN=false          # true にすると通知を送信しない（テスト用）
ALERTS_ENABLED=true    # false にすると即時通知を無効化
```

### 4. Discord Webhookの作成

1. Discordサーバーの設定 → 連携サービス → ウェブフック
2. 「新しいウェブフック」を作成
3. Main（確定情報用）とRumor（噂・兆候用）の2つを作成
4. URLをそれぞれ`.env`に設定

## 使い方

**注意**: `-v`（詳細ログ）オプションはサブコマンドの**前**に置きます。

### 1回実行（テスト用）

```bash
# 情報取得 + 即時通知
python -m app run --once

# 詳細ログ付き（-v はサブコマンドの前）
python -m app -v run --once

# 即時通知なしで取得のみ
python -m app run --once --no-alerts

# 取得 + ダイジェスト送信
python -m app run --once --digest

# DRY_RUN: 通知を送信せずにテスト
DRY_RUN=true python -m app -v run --once
```

### 通知テスト

```bash
# Main/Rumor両方にテスト通知
python -m app test-notify

# Mainのみ
python -m app test-notify --webhook main

# Rumorのみ
python -m app test-notify --webhook rumor
```

### 常駐モード（デーモン）

```bash
# 通常起動
python -m app run --daemon

# 詳細ログ付き
python -m app -v run --daemon

# 通知なしでテスト（DRY_RUN）
DRY_RUN=true python -m app -v run --daemon
```

常駐モードでは以下のスケジュールで動作します：
- **15分ごと**: 情報取得 + 即時通知（重要度4以上）
- **毎日08:00 JST**: デイリーダイジェスト送信
- **毎週日曜03:00 JST**: 古いデータのクリーンアップ

**短時間テスト**: Ctrl+C で停止できます。起動直後に1回フェッチが実行されます。

### ダイジェストのみ送信

```bash
python -m app digest
```

### 古いデータの削除

```bash
# 30日より前のデータを削除（デフォルト）
python -m app cleanup

# 日数を指定
python -m app cleanup --days 7
```

## Cronでの定期実行

常駐モードを使わず、cronで定期実行する場合：

```cron
# 15分ごとに情報取得（即時通知あり）
*/15 * * * * cd /path/to/game_info && /path/to/venv/bin/python -m app run --once

# 毎日08:00にダイジェスト
0 8 * * * cd /path/to/game_info && /path/to/venv/bin/python -m app digest

# 毎週日曜03:00にクリーンアップ
0 3 * * 0 cd /path/to/game_info && /path/to/venv/bin/python -m app cleanup
```

## launchd（macOS）での常駐

`~/Library/LaunchAgents/com.gameinfo.plist`を作成：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.gameinfo</string>
    <key>ProgramArguments</key>
    <array>
        <string>/path/to/venv/bin/python</string>
        <string>-m</string>
        <string>app</string>
        <string>run</string>
        <string>--daemon</string>
    </array>
    <key>WorkingDirectory</key>
    <string>/path/to/game_info</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>/path/to/game_info/logs/stdout.log</string>
    <key>StandardErrorPath</key>
    <string>/path/to/game_info/logs/stderr.log</string>
</dict>
</plist>
```

```bash
# 登録
launchctl load ~/Library/LaunchAgents/com.gameinfo.plist

# 解除
launchctl unload ~/Library/LaunchAgents/com.gameinfo.plist
```

## 設定ファイル

### config/sources.yaml

情報取得元の定義。各ソースには以下を設定：
- `id`: 識別子
- `tier`: primary（公式）/ aggregator（まとめ）/ signal（兆候）
- `fetch`: rss / html / playwright
- `url`: 取得URL
- `platforms`: 対象プラットフォーム
- `poll_minutes`: ポーリング間隔

### config/rules.yaml

分類ルールの定義：
- `event_rules`: イベントタイプと重要度の判定パターン
- `confidence_rules`: 確度の判定ルール
- `url_normalization`: URL正規化設定

## テストの実行

```bash
# 全テスト実行
pytest

# 詳細出力
pytest -v

# カバレッジ付き
pytest --cov=app
```

## トラブルシューティング

### Webhook URLが設定されていない

```
WARNING - DISCORD_WEBHOOK_MAIN is not set
```

→ `.env`ファイルにWebhook URLを正しく設定してください。

### RSS取得エラー

```
ERROR - [source_id] Fetch error: ...
```

→ ネットワーク接続を確認してください。一時的なエラーの場合、次回の実行で再取得されます。

### HTMLスクレイピングが動作しない

サイト構造の変更により、パーサーが正しく動作しない場合があります。
`app/fetchers/html.py`の該当パーサーを更新してください。

### 重複通知が発生する

SQLiteデータベース（`data/game_info.db`）を削除すると、履歴がリセットされます。

```bash
rm data/game_info.db
```

## ディレクトリ構成

```
game_info/
├── app/
│   ├── __init__.py
│   ├── __main__.py      # エントリポイント
│   ├── cli.py           # CLI
│   ├── config.py        # 設定読み込み
│   ├── core.py          # コア処理
│   ├── models.py        # データモデル
│   ├── scheduler.py     # スケジューラ
│   ├── classifiers/     # 分類器
│   ├── fetchers/        # 情報取得
│   ├── notifiers/       # 通知
│   ├── parsers/         # パーサー
│   └── storage/         # ストレージ
├── config/
│   ├── sources.yaml     # ソース定義
│   └── rules.yaml       # 分類ルール
├── data/
│   └── game_info.db     # SQLiteデータベース
├── tests/               # テスト
├── .env                 # 環境変数（git管理外）
├── .env.example         # 環境変数テンプレート
├── pyproject.toml       # プロジェクト設定
└── README.md
```

## ライセンス

個人利用向け
