# IV急変ランキング

米国株オプションのプット候補を監視し、IV急変に加えて downside skew を判定し、日次CSP候補ランキングを出力する最小実装です。保存先の本体はSQLite、共有用途としてSlack通知とGoogle Sheets出力に対応しています。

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

`config.yaml` では、監視銘柄、デルタ帯、DTE帯、流動性閾値に加えて、`skew`、`ranking`、`alerts` セクションで skew 判定、ランキングモード、通知強度ごとの送信可否を変更できます。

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
- `app/main_monitor.py` は API取得 → 同一symbol×満期で skew 計算 → 条件抽出 → SQLite保存 → IV+skew 判定 → Slack送信 → Sheets追記 の流れです。
- `app/main_ranking.py` は当日最新スナップショットから `yield_only` / `yield_plus_skew` / `yield_plus_skew_plus_iv` のモードでランキングを作成します。
- `app/main_earnings.py` は暫定のサンプル決算日更新です。実運用時は専用データソースへ差し替えてください。
- skew は同一満期内のみで計算し、優先順は `put_call`、fallback は `put_atm` です。板が薄い契約は skew 構成から除外します。

## SQLiteテーブル

- `option_snapshots`
- `alerts`
- `daily_rankings`
- `earnings_calendar`

初回実行時に自動作成され、既存SQLiteには migration で `skew_*` と `signal_strength` 関連カラムを追加します。既存データは保持されます。

## テスト

```bash
pytest
```

主な追加テスト:

- put-call skew 計算
- put-atm fallback
- skew 不可時の `None`
- skew change / z-score
- signal strength 分類
- skew 流動性除外
- ranking mode のスコア
- SQLite migration の後方互換

## 今後の差し替えポイント

- `app/api_client.py`: provider固有のエンドポイント、認証、レスポンス正規化
- `app/main_earnings.py`: 本番用earnings calendar取得
- `app/alerts.py`: Slack以外のTelegram / Discord / email通知
- `app/sheets.py`: Config / Universe シートの双方向同期
