# Slack App

Slackメッセージの分析・可視化ツール群。キーワード検索、ワードクラウド生成、未回答メンション検出、リアクション分析などをDockerコンテナ上で実行する。

## セットアップ

```bash
# Docker イメージのビルド
docker build -t slackapp .

# 依存パッケージのインストール（ローカル開発用）
pip install -r requirements.txt
```

## スクリプト一覧

### ワードクラウド生成

```bash
docker run --volume $PWD:/app slackapp wordclouds.py \
  --token $SLACK_TOKEN --channel $CHANNEL_ID --keyword KEYWORD \
  --days 30 --output outputs/wordcloud.png
```

### 週次メッセージ集計

```bash
docker run --volume $PWD:/app slackapp weekly_message_count.py \
  --token $SLACK_TOKEN --channel $CHANNEL_ID --keyword "検索文言" \
  --days 30 --output outputs/weekly_count_$(date +%Y%m%d).json
```

### 月次メッセージ集計

```bash
docker run --volume $PWD:/app slackapp monthly_message_count.py \
  --token $SLACK_TOKEN --channel $CHANNEL_ID --keyword "検索文言" \
  --months 3 --output outputs/monthly_count_$(date +%Y%m%d).json
```

### 未回答メンション検出

メンションされた本人が、返信も終止符系リアクション（`:done:` 系、`:white_check_mark:` など）もしていない投稿を拾う。
`:ok_hand:` のように了承にも読めるリアクションだけの投稿は、返信が要るかを人が確かめるため拾い、出力の `reaction` にその名前を入れる（それ以外は null）。
メンションは search.messages で探すため、親が期間より前のスレッドに来たものも拾える（トークンに `search:read` が要る）。
スレッド内では、メンションより後の本人の返信だけを回答とみなす。出力の `thread_ts` はスレッドの親の ts（スレッド外なら null）。

```bash
# Search API 使用（推奨・高速）
docker run --volume $PWD:/app slackapp unanswered_mentions.py \
  --token $SLACK_TOKEN --mentioned-user $SLACK_USER_ID \
  --days 30 --output outputs/unanswered_mentions_$(date +%Y%m%d).json \
  --use-search-api

# 従来方式（チャンネルごと検索）
docker run --volume $PWD:/app slackapp unanswered_mentions.py \
  --token $SLACK_TOKEN --mentioned-user $SLACK_USER_ID \
  --days 30 --output outputs/unanswered_mentions_$(date +%Y%m%d).json

# 特定チャンネルのみ
docker run --volume $PWD:/app slackapp unanswered_mentions.py \
  --token $SLACK_TOKEN --mentioned-user $SLACK_USER_ID \
  --channel $CHANNEL_ID --days 7 \
  --output outputs/unanswered_mentions_$(date +%Y%m%d).json --use-search-api
```

### チャンネル日次投稿取得

```bash
docker run --volume $PWD:/app -e SLACK_TOKEN=$SLACK_TOKEN slackapp channel_daily_posts.py \
  --channel $CHANNEL_ID --date 2026-03-25 \
  --output outputs/channel_daily_posts_$(date +%Y%m%d).json
```

### チャンネル全投稿の取得

指定チャンネルの投稿をスレッド返信も含めてすべて JSON に取り出す（投稿内容の検査用）。
各件には日時(JST)・本文・attachments・blocks・ファイルのメタデータ・スレッド返信かどうかが入る。
投稿者は保存しない。ファイルの中身はダウンロードしない。

```bash
# 全期間
docker run --volume $PWD:/app -e SLACK_TOKEN=$SLACK_TOKEN slackapp channel_all_posts.py \
  --channel $CHANNEL_ID --output outputs/channel_all_posts_$CHANNEL_ID.json

# 期間を絞る（両端の日を含む、JST）
docker run --volume $PWD:/app -e SLACK_TOKEN=$SLACK_TOKEN slackapp channel_all_posts.py \
  --channel $CHANNEL_ID --after 2026-11-01 --before 2026-11-18 \
  --output outputs/channel_all_posts_$CHANNEL_ID.json
```

- トークンには `channels:history`（プライベートチャンネルは `groups:history`）が必要
- スレッドを1件ずつ取るため、スレッド数 × 約1.5秒かかる
- 取れなかったスレッドは中断せず、出力の `skipped_threads` に ts を残す
- 期間を絞った場合、親投稿が期間外のスレッドは返信が期間内でも取得されない
- 削除済みの投稿は取れない。編集された投稿は最新の文面だけになる
- 出力はチャンネルの全文を含む。共有する相手がそのチャンネルを閲覧できるか確認すること

### リアクション付き投稿の取得

```bash
docker run --volume $PWD:/app slackapp posts_with_my_reactions.py \
  --token $SLACK_TOKEN --days $NUMDAYS \
  --output outputs/posts_with_my_reactions_$(date +%Y%m%d).json
```

### リアクションレポート生成

```bash
# 特定ユーザーの投稿に対するリアクションレポート（全チャンネル、過去30日）
docker run --volume $PWD:/app slackapp reactions_report.py \
  --token $SLACK_TOKEN --user $SLACK_USER_ID --days 30 \
  --output outputs/reactions_report_$(date +%Y%m%d).json

# 特定チャンネルに絞り込み
docker run --volume $PWD:/app slackapp reactions_report.py \
  --token $SLACK_TOKEN --user $SLACK_USER_ID --channel $CHANNEL_ID --days 7 \
  --output outputs/reactions_report_$(date +%Y%m%d).json
```

### メッセージのリアクション取得

```bash
docker run --volume $PWD:/app slackapp message_reactions.py \
  --token $SLACK_TOKEN --channel $CHANNEL_ID --message $MESSAGE_TIMESTAMP \
  --include-user-details --output outputs/reactions_to_$MESSAGE_TIMESTAMP.json
```

### 全チャンネル取得

```bash
docker run --volume $PWD:/app slackapp get_all_channels.py \
  --token $SLACK_TOKEN --user $SLACK_USER_ID \
  --output outputs/all_channels.json
```

### 非アクティブチャンネル検出

```bash
docker run --volume $PWD:/app slackapp inactive_channels.py \
  --token $SLACK_TOKEN --channels-json outputs/all_channels.json \
  --output outputs/inactive_channels_$(date +%Y%m%d).json
```

### 日付指定収集（collect_daily.py）

指定日に特定ユーザーが投稿したチャンネル/DM を収集して、中間 JSON を出力

```bash
docker run --volume $PWD:/app slackapp collect_daily.py \
  --source slack --date 2026-07-01 --token $SLACK_TOKEN
# → outputs/daily/2026-07-01.slack.json
```

### 役割サマリ

指定したユーザーの発言頻度（`from:`）と他者からの被メンション頻度をチャンネル横断で集計

```bash
docker run --volume $PWD:/app slackapp collect_role_summary.py \
  --user hihats --days 180 --token $SLACK_TOKEN
# → outputs/role_summary/<user_id>_180d.json
```

### 指定ユーザーの発言取得

指定したユーザーの発言（`from:`）だけを JSON で取り出す。
各件には日時(JST)・チャンネル・本文・permalink・スレッド返信かどうかが入る。

```bash
# 過去30日、全チャンネル
docker run --volume $PWD:/app -e SLACK_TOKEN=$SLACK_TOKEN slackapp user_posts.py \
  --user hihats

# 期間（両端の日を含む）・チャンネル・キーワードで絞る
docker run --volume $PWD:/app -e SLACK_TOKEN=$SLACK_TOKEN slackapp user_posts.py \
  --user hihats --after 2026-10-01 --before 2026-10-07 \
  --channel C789012 --keyword リリース --output outputs/user_posts.json
```

`--days` と `--after`/`--before` は同時に指定できない。トークンには `search:read` スコープが必要。

### 質問と回答のセット収集

指定したユーザーの発言から、本人が答えた質問（answerer）と、本人の質問への回答（asker）を集める。
スレッドの親を質問、返信を回答とみなす。スレッドに属さない投稿は `standalone_posts` に残し、
「回答かどうか」の判定と Markdown 化は `/qa-pairs` スキルが行う。
中間ファイルは実行ごとのディレクトリに置く（前回の実行のファイルを読み違えないため）。
collect が最後に、そのディレクトリ（RUN_DIR）と各ファイルのパスを表示する。
以降のサブコマンドには `--run-dir` でその値を渡す。

```bash
# スレッドの Q&A とスレッド外の投稿を集める
docker run --volume $PWD:/app -e SLACK_TOKEN=$SLACK_TOKEN slackapp qa_pairs.py collect \
  --user hihats --days 30
# → RUN_DIR と各ファイルのパスを表示

# 判定用の索引を作る（Slack は呼ばない）
docker run --volume $PWD:/app slackapp qa_pairs.py index --run-dir <RUN_DIR>

# targets（[{"channel_id", "ts"}]）に書いた投稿の直前 N 件を取る
docker run --volume $PWD:/app -e SLACK_TOKEN=$SLACK_TOKEN slackapp qa_pairs.py context \
  --run-dir <RUN_DIR> --limit 20

# judgement（その他に回すスレッドなど）を書いたあと、Markdown を作る（Slack は呼ばない）
docker run --volume $PWD:/app slackapp qa_pairs.py render --run-dir <RUN_DIR> --period "2026-10-01〜2026-10-07"

# Markdown をユーザー×チャンネルの蓄積ファイルに積み上げる（Slack は呼ばない）
docker run --volume $PWD:/app slackapp qa_pairs.py merge --run-dir <RUN_DIR> \
  --knowledge outputs/qa_pairs/<user_id>/knowledge_<channel_id>.md --period "2026-10-01〜2026-10-07"
```

merge は組（スレッド、またはスレッド外の投稿）単位で突き合わせ、新しい組は追記、同じ組は新しい内容に差し替える。
期間が前回と重なっても組は重ならない。「その他のスレッド」は蓄積しない。
古い組の見出しの次の行に `> 更新:` で始まる注記を入れると、差し替えても引き継がれる
（判断が覆ったときの注記。`/qa-pairs` スキルが候補を出す）。

トークンには `search:read` に加えて `channels:history` / `groups:history` / `im:history` / `mpim:history` が必要。
スレッドを1件ずつ取るため、スレッド数 × 約1.5秒かかる。

## コマンドライン引数

| 引数 | 説明 | 対象スクリプト |
|------|------|----------------|
| `--token` | Slack API トークン | 多数（channel_daily_posts は環境変数から取得） |
| `--channel` | チャンネルID or チャンネル名 | wordclouds, message_reactions, weekly/monthly_message_count, channel_daily_posts, channel_all_posts, user_posts, qa_pairs |
| `--user` | Slack ユーザーID or 表示名 | get_all_channels, collect_role_summary, user_posts, qa_pairs |
| `--mentioned-user` | メンション先ユーザーID | unanswered_mentions |
| `--channels-json` | all_channels.json のパス | inactive_channels |
| `--keyword` | 検索キーワード | wordclouds, weekly/monthly_message_count, user_posts, qa_pairs |
| `--after` / `--before` | 期間の開始日・終了日（YYYY-MM-DD、その日を含む。--days と併用不可） | user_posts, qa_pairs, channel_all_posts（--days なし。省略時は全期間） |
| `--run-dir` | collect が表示した実行ごとのディレクトリ | qa_pairs context / index / render |
| `--output-dir` | 実行ごとのディレクトリを作る場所（既定は --help を参照） | qa_pairs collect |
| `--period` | Markdown のタイトルに出す期間 | qa_pairs render |
| `--date` | 取得日付（YYYY-MM-DD） | channel_daily_posts, collect_daily |
| `--source` | 収集対象（slack のみ。互換性のため残置） | collect_daily |
| `--output-dir` | 中間JSONの出力先（デフォルト: outputs/daily） | collect_daily |
| `--days` | 遡る日数（デフォルト: 30。collect_role_summary は180） | 多数 |
| `--months` | 遡る月数（デフォルト: 3） | monthly_message_count |
| `--output` | 出力ファイルパス | 全スクリプト（qa_pairs を除く） |
| `--format` | 出力形式 json/csv（デフォルト: json） | channel_daily_posts |
| `--use-search-api` | Search API で高速検索 | unanswered_mentions |
| `--limit` | 処理チャンネル数上限 | テスト用 |
| `--limit` | 遡る件数（デフォルト: 20） | qa_pairs context |
| `--stopwords` | ストップワードファイル | wordclouds |
| `--min_freq` | 最小出現回数（デフォルト: 2） | wordclouds |
| `--positive_boost` | ポジティブワード倍率（デフォルト: 1.5） | wordclouds |

## アーキテクチャ

### 主要コンポーネント

| ファイル | 役割 |
|----------|------|
| `slack_search.py` | search.messages API の共通モジュール（ページネーション・レート制限） |
| `wordclouds.py` | ワードクラウド生成 |
| `weekly_message_count.py` | 週次メッセージ集計 |
| `monthly_message_count.py` | 月次メッセージ集計 |
| `unanswered_mentions.py` | 未回答メンション検出 |
| `channel_daily_posts.py` | チャンネル日次投稿取得 |
| `channel_all_posts.py` | チャンネル全投稿の全文取得（スレッド返信を含む） |
| `posts_with_my_reactions.py` | 自分のリアクション付き投稿取得 |
| `reactions_report.py` | ユーザー投稿へのリアクションレポート生成 |
| `message_reactions.py` | メッセージのリアクション取得 |
| `get_all_channels.py` | 全チャンネル一覧取得 |
| `inactive_channels.py` | 非アクティブチャンネル検出 |
| `collect_daily.py` | 日別収集 |
| `collect_role_summary.py` | 指定ユーザーの発言・被メンションの収集 |
| `user_posts.py` | 指定ユーザーの発言だけを取得 |
| `qa_pairs.py` | 指定ユーザーの発言から質問と回答のセットを収集 |

### Docker 環境

- Python 3.11 slim ベースイメージ
- MeCab 形態素解析器 + NEologd 辞書
- 日本語フォント（Noto CJK）
- `/app/outputs/` にボリュームマウントで出力

### 設定ファイル

- `requirements.txt` — Python 依存パッケージ
- `Dockerfile` — コンテナ設定
- `stopwords.txt` — 日本語ストップワード
- `dict.csv` — MeCab カスタム辞書

## テスト

```bash
# 全テスト実行
python -m pytest tests/ -v

# slack_search モジュールのテストのみ
python -m pytest tests/test_slack_search.py -v
```

## Search API について

`--use-search-api` オプションは Slack の `search.messages` API を使用した高速検索を有効にする。

**要件:**
- ユーザートークン（Botトークン不可）+ `search:read` スコープ

**従来方式との比較:**

| | Search API | 従来方式 |
|---|---|---|
| 速度 | 1-3分 | 10-60分 |
| 準備 | 不要 | all_channels.json が必要 |
| スケーラビリティ | チャンネル数に依存しない | チャンネル数に比例 |

## Slack API レート制限

Slack Web API にはメソッドごとにレート制限がある。新しいスクリプトを作成する場合は以下を参考に適切な待機時間を設定すること。

| Tier | リクエスト/分 | 推奨間隔 |
|------|-------------|----------|
| Tier 1 | 1+ | 60秒 |
| Tier 2 | 20+ | 3秒 |
| Tier 3 | 50+ | 1.5秒 |
| Tier 4 | 100+ | 1秒 |

主なメソッドの Tier:

| メソッド | Tier | 備考 |
|----------|------|------|
| `reactions.list` | 特殊 | 2025年〜: 1リクエスト/分（非Marketplaceアプリ） |
| `conversations.history` / `conversations.replies` | Tier 3 | |
| `search.messages` | Tier 3 | |
| `users.info` | Tier 4 | |

レート制限に引っかかった場合は `Retry-After` ヘッダの値に従って待機する。共通モジュール `slack_search.py` の `handle_rate_limit()` でこの処理を自動化している。
