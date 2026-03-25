# IV急変ランキング

米国株オプションのプット候補を監視し、IV急変アラートと日次CSP候補ランキングを出力する最小実装です。保存先の本体はSQLite、共有用途としてSlack通知とGoogle Sheets出力に対応しています。

## 構成

```text
project/
  app/
    api_client.py
    alerts.py
    config.py
    filters.py
    indicators.py
    logging_utils.py
    main_earnings.py
    main_monitor.py
    main_ranking.py
    models.py
    repository.py
    scheduler.py
    sheets.py
  data/
  tests/
  .env.example
  config.yaml
  requirements.txt
  README.md
```

## セットアップ

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

`.env` に以下を設定します。

- `OPTIONS_API_BASE_URL`
- `OPTIONS_API_KEY`
- `SLACK_WEBHOOK_URL`
- `GOOGLE_SERVICE_ACCOUNT_JSON`
- `GOOGLE_SHEET_ID`

`config.yaml` では、監視銘柄、デルタ帯、DTE帯、流動性閾値、通知先、ランキング時間帯などを変更できます。

## 実行

監視ジョブ:

```bash
python -m app.main_monitor
```

日次ランキング:

```bash
python -m app.main_ranking
```

決算カレンダー更新:

```bash
python -m app.main_earnings
```

常駐監視ループ:

```bash
python -c "from app.scheduler import run_monitor_loop; run_monitor_loop()"
```

## 実装メモ

- `app/api_client.py` はサンプル実装です。実API未確定のため、現在は `base_url` 未設定時にサンプルチェーンを返します。
- `app/main_monitor.py` は API取得 → 条件抽出 → SQLite保存 → IV判定 → Slack送信 → Sheets追記 の流れです。
- `app/main_ranking.py` は当日最新スナップショットから `annualized_yield_strike` 降順でランキングを作成します。
- `app/main_earnings.py` は暫定のサンプル決算日更新です。実運用時は専用データソースへ差し替えてください。

## SQLiteテーブル

- `option_snapshots`
- `alerts`
- `daily_rankings`
- `earnings_calendar`

初回実行時に自動作成されます。

## テスト

```bash
pytest
```

## 今後の差し替えポイント

- `app/api_client.py`: provider固有のエンドポイント、認証、レスポンス正規化
- `app/main_earnings.py`: 本番用earnings calendar取得
- `app/alerts.py`: Slack以外のTelegram / Discord / email通知
- `app/sheets.py`: Config / Universe シートの双方向同期
