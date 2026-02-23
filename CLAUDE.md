あなたはシニアソフトウェアエンジニアです。
目的：PS5 / Switch2 / 次世代ハード(企業が開発するハード含む)の「最新情報」を複数ソースから収集し、Discord webhookに通知する“ゲーム情報お知らせツール”を作る。
噂の扱い：網羅的に拾う（ただし確度ラベルを付け、公式確定と混在させない）

# 1) 仕様（必須）
- 通知先：Discord Incoming Webhook
  - URLは環境変数 DISCORD_WEBHOOK_MAIN / DISCORD_WEBHOOK_RUMOR
- 毎日 08:00 (Asia/Tokyo) にデイリーまとめを送信（digest）
  - 毎日 08:00 JST のdigestは MainとRUmorを別々に送信
- 重要ニュースは即時通知（alert）
  - 即時通知の対象：発売日決定/延期/予約開始/価格発表/対応機種追加/公式イベント発表/ハード公式言及
- 収集対象：
  - PS5ソフト
  - Switch2ソフト（可能なら“発売予定の全作品”。無理なら「インディー除外の近似」を行うか、インディーっぽいものをタグ付けして分離）
  - ハード：Sony/Nintendo/Microsoftに限らず「企業が開発するハード」の確定情報と兆候
- 噂の扱い：
  - confidence を CONFIRMED / REPORTED / SIGNAL / RUMOR の4段階で必ず付ける
  - RUMOR/SIGNAL は文面で明確に注意書きし、CONFIRMEDと同格に扱わない

# 2) 入力ソース（このURLを使う。utm等は正規化して除去）
- https://blog.playstation.com/
- https://store.playstation.com/ja-jp/category/82ced94c-ed3f-4d81-9b50-4d4cf1da170b/1
- https://sonyinteractive.com/jp/news/press-releases/
- https://www.nintendo.com/us/whatsnew/
- https://www.nintendo.com/us/nintendo-direct/archive/
- https://www.nintendo.com/us/store/coming-soon/
- https://www.famitsu.com/schedule/ps5
- https://www.4gamer.net/script/search/index.php?mode=schedule
- https://www.gematsu.com/tag/release-dates
- https://www.videogameschronicle.com/news/new-game-release-dates/
- https://www.esrb.org/ratings/
- https://www.cero.biz/search/
- https://pegi.info/  (PEGI検索)
- https://www.sony.com/en/SonyInfo/IR/library/presen/business_segment_meeting/archive.html
- https://www.nintendo.co.jp/ir/en/index.html
- https://news.xbox.com/en-us/
- https://patentscope.wipo.int/search/en/WO2025027803  (将来はPATENTSCOPEのRSS監視に拡張)
- https://www.fcc.gov/oet/ea/fccid
- https://www.uspto.gov/trademarks/search

RSSが使える場合はRSS優先：
- https://blog.playstation.com/feed/
- https://www.nintendo.co.jp/news/whatsnew.xml
- https://www.gematsu.com/feed
- VGCは /feed や /category/news/feed 等のRSSがあるので可能なら使用

# 3) 期待する出力（Discord投稿フォーマット）
- 1メッセージにつき最大10件（多ければ複数メッセージに分割）
- 各アイテムは以下のフィールドを必ず含む：
  - [TAG] platforms: PS5 / Switch2 / Hardware / Multi
  - event_type（例：RELEASE_DATE_CONFIRMED, DELAYED, PREORDER_OPEN, ANNOUNCED, DEV_UPDATE, HARDWARE_SIGNAL, HARDWARE_RUMOR など）
  - confidence（CONFIRMED / REPORTED / SIGNAL / RUMOR）
  - title
  - what_changed（発売日決定、予約開始、など1行）
  - published_at（分かれば）
  - source（URL）
- 噂/兆候の場合は先頭に注意：例「⚠️ SIGNAL」「⚠️ RUMOR」

# 4) 実装要件（重要）
- 言語：Python 3.11
- 構成：CLI + スケジューラ
  - `python -m app run --once` ですぐ1回実行
  - `python -m app run --daemon` で常駐（APScheduler等）
- 永続化：SQLite（重複通知防止）
  - 同一URL（正規化後）+ 同一タイトル を基本キーにし、本文ハッシュで更新検知
- 取得方式：
  - RSS：feedparser
  - HTML：requests + BeautifulSoup、JSが強い場合はPlaywrightをオプションで使えるようにする
- 正規化：
  - URLのutm_*を除去
  - タイトル空白・記号揺れを正規化
- ルール分類（まずはルールベースでOK、将来LLM拡張しやすく）
  - 「発売日決定」「Release date」「予約開始」「延期」「Coming soon」「available today」等のキーワードで event_type と importance を推定
  - 特許/認証/商標/レーティングは SIGNAL
  - “leak/rumor/insider/unconfirmed”は RUMOR

# 5) 成果物（出力してほしいもの）
- 完成コード一式
- `config/sources.yaml` と `config/rules.yaml`
- README（セットアップ、環境変数、実行方法、Cron例、トラブルシュート）
- 最低限のユニットテスト（URL正規化、重複排除、分類）

この仕様でまず動くv1を作り、動かないソース（ブロックされる等）があればPlaywright化/代替URL提案も行ってください。