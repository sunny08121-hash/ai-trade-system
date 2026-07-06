# アーキテクチャ設計 · AI-Trade-Assistant

**🌐 言語 / Language / 语言 / 언어**：[简体中文](ARCHITECTURE.md) · [English](ARCHITECTURE.en.md) · **日本語** · [한국어](ARCHITECTURE.ko.md)

> バージョン：v0.5 · 最終更新：2026-07-06

本ドキュメントは **コントリビュータ / フォーカー** 向けに、モジュール構成・データフロー・拡張点を体系的に説明します。単に動かしたいだけの方は [README.ja.md](../README.ja.md) をご覧ください。

---

## 目次

1. [設計目標](#1-設計目標)
2. [全体アーキテクチャ](#2-全体アーキテクチャ)
3. [コアモジュール](#3-コアモジュール)
4. [主要データフロー](#4-主要データフロー)
5. [ストレージ層](#5-ストレージ層)
6. [LLM 統合](#6-llm-統合)
7. [拡張ガイド](#7-拡張ガイド)
8. [性能と可観測性](#8-性能と可観測性)
9. [セキュリティ](#9-セキュリティ)

---

## 1. 設計目標

| 目標 | 実現方法 |
|---|---|
| **導入のハードルゼロ** | 起動 3 コマンド、オフラインデータをワンコマンド取り込み、Tushare 高積分不要 |
| **AI ファースト** | LLM でスクリーニング意図と戦略を解析、失敗時はルールテンプレートに降格 |
| **マルチデータソース耐障害性** | 6 ソースを優先度順で fallback、単独障害は主フローに影響しない |
| **拡張可能なストレージ** | SQLite 既定（5,800 銘柄で十分）、Doris 任意（億行対応） |
| **モジュール化・置換容易** | 戦略、データソース、ストレージ、LLM は全てインタフェース + 実装、PR しやすい |
| **プロ仕様だが肥大化しない** | 単ノードで動く、K8s / マイクロサービス不要、`requirements.txt` 一枚 |

---

## 2. 全体アーキテクチャ

### 2.1 レイヤ図

```
┌────────────────────── Presentation Layer ──────────────────────┐
│  Vue 3 SPA · Element Plus · ECharts · 12 pages · dark theme    │
└──────────────────────────┬─────────────────────────────────────┘
                           │ REST (JSON) via Vite proxy
┌──────────────────────────▼─────────────────────────────────────┐
│                       API Layer (FastAPI)                      │
│  stocks · strategy · backtest · screener · pipelines · ml ...  │
└──────────────────────────┬─────────────────────────────────────┘
                           │
┌──────────────────────────▼─────────────────────────────────────┐
│                       Service Layer                            │
│  ┌──────────┐ ┌────────────┐ ┌───────────┐ ┌──────────────┐    │
│  │Strategy  │ │Backtest    │ │Screener   │ │Pipeline      │    │
│  │Parser+   │ │Engine      │ │Engine     │ │Orchestrator  │    │
│  │Builtin   │ │(pandas)    │ │(SQL+Py)   │ │              │    │
│  └────┬─────┘ └────┬───────┘ └────┬──────┘ └──────┬───────┘    │
│       │            │              │                │           │
│  ┌────▼────────────▼──────────────▼────────────────▼────────┐  │
│  │                  LLM Adapter (OpenAI SDK)                │  │
│  │   strategy_llm.py · screener_llm.py · client.py          │  │
│  └────┬─────────────────────────────────────────────────────┘  │
│       │                                                        │
│  ┌────▼─────────────────────────────────────────────────────┐  │
│  │              Data Source Router                          │  │
│  │  優先度: tencent → sina → eastmoney → yahoo → akshare    │  │
│  │          → tushare（fallback、トークン必要）             │  │
│  └────┬─────────────────────────────────────────────────────┘  │
└───────┼────────────────────────────────────────────────────────┘
        │
┌───────▼────────────────────────────────────────────────────────┐
│                       Storage Layer                            │
│      ┌─────────────────┐          ┌─────────────────┐          │
│      │  SQLite Store   │  or/and  │  Doris Store    │          │
│      │  (default)      │          │  (optional)     │          │
│      └─────────────────┘          └─────────────────┘          │
└────────────────────────────────────────────────────────────────┘
```

### 2.2 デプロイ図

```
┌────────────┐   HTTP :5173   ┌──────────────┐  HTTP :8000  ┌──────────┐
│  Browser   │ ─────────────► │  Vite Dev    │ ───────────► │ FastAPI  │
└────────────┘                │  (proxy)     │              │  :8000   │
                              └──────────────┘              └────┬─────┘
                                                                 │
                       ┌─────────────────────────────────────────┼──────────┐
                       │                                         │          │
                  ┌────▼──────┐                        ┌─────────▼─────┐    │
                  │ SQLite    │                        │ Data Sources  │    │
                  │ ~1.5 GB   │                        │ (HTTP APIs)   │    │
                  └───────────┘                        └───────────────┘    │
                       │                                                    │
                       └────────────────►  ┌──────────────┐  ◄──────────────┘
                                           │ LLM Provider │
                                           │ (Qwen3 etc.) │
                                           └──────────────┘
```

---

## 3. コアモジュール

### 3.1 バックエンド構成

```
backend/app/
├── main.py            # FastAPI エントリ、ルータ・CORS・startup フック
├── config.py          # pydantic-settings で .env 読み込み
├── database.py        # SQLAlchemy engine / session factory
├── models.py          # ORM（Stock / Bar / Strategy / Backtest / Account / Pipeline …）
├── schemas.py         # Pydantic I/O スキーマ
│
├── api/               # HTTP ルーティング層
│   ├── stocks.py           # 銘柄プール、K 線、検索、同期
│   ├── strategy.py         # 戦略解析（ルール + LLM）、CRUD
│   ├── backtest.py         # 単発バックテスト
│   ├── screener.py         # スマート選銘（parse / run / smart_run）
│   ├── accounts.py         # 仮想口座 CRUD
│   ├── pipelines.py        # パイプライン + 実行 + 比較
│   ├── data_ops.py         # データ運用（インポート起動、スナップショット更新）
│   ├── ml.py               # ML 学習・推論
│   ├── system.py           # ヘルスチェック、設定確認
│   └── dashboard.py        # ホーム集計データ
│
├── data/              # データアクセス層
│   ├── source_router.py    # ★ 要 : DATA_SOURCE_ORDER で fallback
│   ├── tencent_client.py   # 騰訊 qt.gtimg.cn（A/HK 最安定）
│   ├── sina_client.py      # 新浪財経
│   ├── eastmoney_client.py # 東方財富 push2his
│   ├── yahoo_client.py     # Yahoo Finance
│   ├── akshare_client.py   # AKShare SDK
│   ├── tushare_client.py   # Tushare Pro HTTP
│   ├── realtime_quote.py   # リアルタイム（PER/PBR/時価/騰落）
│   ├── pools.py            # 内蔵 12 プール
│   ├── index_constituents.py # 指数構成銘柄
│   └── data_service.py     # ドメインサービス：登録、増分同期、クエリ
│
├── strategy/          # 戦略層
│   ├── parser.py           # キーワードルール解析（LLM 不要）
│   ├── builtin.py          # 13 戦略のシグナル生成（pandas）
│   └── templates.py        # 内蔵テンプレ & メタ情報
│
├── backtest/          # バックテスト層
│   ├── engine.py           # 複数銘柄等ウェイト（手数料/スリッページ/3 種シグナル）
│   └── pipeline_engine.py  # パイプラインオーケストレーション（口座 × 複数戦略）
│
├── screener/          # スクリーニング層
│   ├── engine.py           # Python エンジン（少数候補用）
│   └── sql_engine.py       # ★ SQL ウィンドウ関数（5,800 銘柄 251 ms）
│
├── llm/               # LLM 適合層
│   ├── client.py           # OpenAI 互換クライアント（<think> 除去付き）
│   ├── strategy_llm.py     # 戦略プロンプト + 後処理
│   └── screener_llm.py     # 選銘意図 → 構造化条件
│
├── ml/                # 機械学習
│   ├── features.py         # ファクター/テクニカル特徴
│   ├── models.py           # ベースラインモデル
│   ├── models_extra.py     # LightGBM/XGBoost/RF
│   └── registry.py         # モデルレジストリ + pkl 永続化
│
├── report/
│   └── generator.py        # Markdown レポート生成
│
├── startup_seed.py        # ★ 起動時サンプル自動インポート（data/sample/ → 空DB）
│
└── store/             # ストレージ抽象
    ├── base.py             # Store インタフェース
    ├── sqlite_store.py     # SQLite 実装（WAL/cache 最適化）
    ├── doris_store.py      # Doris 実装（任意）
    ├── screen_sql.py       # 共通 SQL 断片（区間統計、連続下落等）
    ├── factory.py          # 設定に基づき Store インスタンス返却
    ├── migrator.py         # バージョン移行（v0.5 で新フィールド）
    └── settings.py
```

### 3.2 フロントエンド構成

```
frontend/src/
├── main.ts / App.vue / styles.css   # エントリ + グローバルスタイル
├── env.d.ts                          # TS 型宣言
├── router/index.ts                   # 12 ページのルーティング
├── api/index.ts                      # axios ラッパ + I/O 型
├── utils/
│   ├── echartsTheme.ts              # tech-dark カスタムテーマ
│   └── strategyDocs.ts              # 戦略解説
├── components/
│   ├── KLineChart.vue               # ★ プロ仕様ローソク（MA/出来高/十字）
│   └── StrategyBuilder.vue          # ★ ビジュアル戦略ビルダー（10+ 種）
└── views/
    ├── Dashboard.vue                # ホーム
    ├── DataCenter.vue               # データセンター（K 線）
    ├── StockPool.vue                # 銘柄プール管理
    ├── StockDetail.vue              # 銘柄詳細
    ├── Screener.vue                 # スマート選銘
    ├── Strategy.vue                 # 戦略設定（3 タブ）
    ├── Backtest.vue                 # クイックバックテスト
    ├── Accounts.vue                 # 仮想口座
    ├── Pipelines.vue                # パイプライン
    ├── Compare.vue                  # 複数口座比較
    ├── NeuralLab.vue                # ML ラボ
    └── Settings.vue                 # 設定
```

---

## 4. 主要データフロー

### 4.1 スマート選銘

```
ユーザ入力（自然言語）
   │
   ▼
POST /api/screener/smart_run
   │
   ├─► LLM: screener_llm.parse_intent()
   │      入力: "PER<15 かつ 直近 5 日連続下落 かつ 時価 500 億超"
   │      出力: {pool: "all_a", pe_lt: 15, range_days: 5,
   │             range_drawdown_lt: 0, market_cap_gt: 5e10}
   │
   ├─► SQL エンジン: sql_engine.run_screen()
   │      ウィンドウ関数で全 A 株を一気にスキャン（<300 ms）
   │
   ├─► Realtime Quote: PER/PBR/時価/騰落を補完
   │
   └─► ヒットリスト + ヒット理由を返却
```

### 4.2 バックテスト

```
ユーザ: 銘柄 + 戦略 + 資金 + 期間
   │
   ▼
POST /api/backtest/run
   │
   ├─► StrategyParser（キーワードルール、LLM なしでも可）
   │      or LLMParser（複雑な記述 → JSON ルール）
   │
   ├─► Builtin.generate_signals(bars, rule)
   │      rule.type で dual_ma / rsi / macd / grid / dca … に分派
   │      signal（0/1、0～1 比率、または買付金額）を出力
   │
   ├─► Engine.run(signals, cash, fee, slippage)
   │      日次マッチング → 資産曲線 + 取引履歴
   │
   ├─► 指標: 総リターン/年率/DD/シャープ/勝率/最大連続負け
   │
   └─► Report.generate(md) → 保存 + フロントに返却
```

### 4.3 パイプライン（複合バックテスト）

```
Pipeline = Account × 銘柄ソース × [Strategy1, Strategy2, …]

pipeline_engine.run(pipeline_id)
   │
   ├─ 銘柄ソースが「選銘戦略」の場合 → 先にスクリーナ実行
   │
   ├─ 各 Strategy を独立に Engine.run()
   │
   ├─ Strategy ごとに PipelineRun を生成（永続化）
   │
   └─ フロント Compare.vue で複数選択 → 正規化して重ね表示
```

---

## 5. ストレージ層

### 5.1 抽象インタフェース (`store/base.py`)

```python
class BaseStore(ABC):
    def upsert_stocks(self, rows) -> int: ...
    def upsert_bars(self, ts_code, rows) -> int: ...
    def query_bars(self, ts_code, start, end) -> pd.DataFrame: ...
    def screen(self, filters, pool) -> list[str]: ...
    def get_range_stats(self, codes, start, end) -> pd.DataFrame: ...
```

### 5.2 SQLite（既定）

- ファイル: `backend/trade_assistant.db`
- 規模: 5,800 銘柄 × 約 1,300 日 = **752 万行**、約 1.5 GB
- 主要チューニング:
  ```sql
  PRAGMA journal_mode = WAL;
  PRAGMA synchronous = NORMAL;
  PRAGMA cache_size = -300000;   -- 300 MB キャッシュ
  PRAGMA temp_store = MEMORY;
  ```
- インデックス: 複合ユニーク `(ts_code, trade_date)` + 単一 `trade_date`
- 複雑なウィンドウクエリ（区間騰落 + 連続下落 + 最大 DD）実測 **251 ms**

### 5.3 Doris（任意）

- 適用条件: 5,000 万行超 または 高並列マルチユーザ
- DDL: `DUPLICATE KEY(ts_code, trade_date) DISTRIBUTED BY HASH(ts_code) BUCKETS 10`
- ワンコマンド: `scripts/doris.sh`（単ノード Doris の起動/停止）
- 切替: `store/factory.py` が環境変数 `STORE_BACKEND=doris` を見て切替

### 5.4 主要テーブル

| テーブル | 説明 |
|---|---|
| `stocks` | 銘柄マスタ（ts_code / 名称 / 市場 / 上場日） |
| `bars` | 日足（ts_code / trade_date / OHLCV / 売買代金） |
| `snapshots` | リアルタイムスナップショット（PER / PBR / 時価 / 騰落率） |
| `strategies` | ユーザ保存戦略（JSON DSL） |
| `backtests` | 単発バックテスト結果 |
| `accounts` | 仮想口座 |
| `selection_strategies` | 選銘戦略 |
| `trading_strategies` | 売買戦略 |
| `pipelines` | パイプライン定義 |
| `pipeline_runs` | パイプライン内の戦略ごとの実行結果 |

### 5.5 内蔵サンプルデータ（`app/startup_seed.py`）

リポジトリに **約 6 MB のサンプルデータ**（`data/sample/`）が同梱。40 銘柄の A 株（2020 年～現在、前方修正）、6 万行以上の K 線を含みます。

**自動播种メカニズム**：
- `main.py` の `startup` フックが `init_db()` の後に `seed_if_empty()` を呼出
- `daily_bars` テーブル行数 0 → 空DB と判定 → サンプルを自動インポート
- 既存データがある場合はスキップ（オーバーヘッド ゼロ）
- インポート元：`data/sample/sample_stocks.csv` + `sample_calendar.csv` + `sample_daily_qfq.csv`
- 所要約 2 秒

**設計意図**：`git clone` → `pip install` → `uvicorn` だけでスクリーニング / バックテスト / K 線を即体験可能。完全データ 5800+ 銘柄が必要な場合はメール申請。

**サンプル構築スクリプト**：`backend/scripts/build_sample_data.py` が完全 `daily_qfq.zip` から 40 銘柄（10+ 業種）を抽出し単一 CSV にマージ。

---

## 6. LLM 統合

### 6.1 クライアント設計 (`llm/client.py`)

```python
class LLMClient:
    def __init__(self, api_key, base_url, model):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def chat_json(self, system, user, temperature=0.1) -> dict:
        # 強制 JSON 出力 + <think> 除去（推論モデル対応）
        # 失敗時リトライ + 温度フォールバック
```

**互換プロトコル**：任意の OpenAI 互換エンドポイント。動作確認済み：
- SiliconFlow（推奨、Qwen3-235B / DeepSeek-V3.1）
- OpenAI（GPT-4o / GPT-4-turbo）
- DeepSeek 公式
- Anthropic（openai-compatible ゲートウェイ経由）

### 6.2 プロンプトエンジニアリング要点

| シーン | 主要設計 |
|---|---|
| **戦略解析** | few-shot + 厳格 JSON schema + 単位正規化ガード（25 vs 0.25） |
| **選銘意図** | 「今日の日付」注入で幻覚防止 + 性能ガード（pool=all_a かつ長期間の時に降格） |
| **降格** | LLM 障害 → キーワード `parser.py`；キーワードも失敗 → 例示付きエラー |

### 6.3 コスト管理

- 既定モデル: `Qwen/Qwen3-235B-A22B-Instruct-2507`（1M トークン ¥3 前後）
- 戦略解析 1 回: ~800 トークン ≈ ¥0.002
- 選銘解析 1 回: ~1,200 トークン ≈ ¥0.004
- 無料代替: `Qwen/Qwen3-8B`（JSON 厳格性やや劣る）

---

## 7. 拡張ガイド

### 7.1 戦略の追加

1. `backend/app/strategy/templates.py` にメタ情報
2. `backend/app/strategy/builtin.py` に `generate_XXX_signal(bars, params)` 実装
3. （任意）`backend/app/strategy/parser.py` にキーワードルール
4. `frontend/src/utils/strategyDocs.ts` に解説
5. `frontend/src/components/StrategyBuilder.vue` にパラメータ UI
6. 単体テスト: `backend/tests/test_strategy_XXX.py`

### 7.2 データソースの追加

1. `backend/app/data/` に `xxx_client.py` を新規作成し、以下を実装:
   ```python
   def get_daily(ts_code, start, end) -> pd.DataFrame  # cols: date/open/high/low/close/vol
   ```
2. `source_router.py` の fallback 順に登録
3. `.env.example` に対応設定を追加（トークン必要な場合）

### 7.3 API ルート追加

1. `backend/app/api/xxx.py` で `router = APIRouter(prefix="/api/xxx")`
2. `backend/app/main.py` で `app.include_router(xxx_api.router)` 登録
3. `frontend/src/api/index.ts` に axios メソッド + I/O 型を追加
4. `views/` に対応ページ

---

## 8. 性能と可観測性

### 8.1 性能ベースライン（M1 Pro / 16 GB）

| シーン | 所要時間 |
|---|---|
| 5,800 銘柄 K 線インポート（zip → SQLite） | 約 3 分 |
| 単一銘柄 3 年分クエリ | < 20 ms |
| 5,800 銘柄ウィンドウ関数スキャン | 251 ms |
| 単戦略バックテスト（3 銘柄 × 3 年） | < 500 ms |
| LLM 戦略解析（Qwen3-235B） | 3–5 秒 |
| スマート選銘 E2E（リアルタイム含む） | 20–40 秒 |

### 8.2 ロギング

- Python `logging` の DEBUG / INFO / WARNING / ERROR
- モジュールごとに `logger = logging.getLogger(__name__)`、モジュール別フィルタ可
- OpenTelemetry / Sentry は将来組込み可（現状未内蔵）

### 8.3 モニタリング

- `/api/health` ヘルスチェック
- データソース可用性: `data/source_router.py` が各ソースの成功率を記録
- LLM 所要時間 & トークン量: `llm/client.py` に統計フックを追加可能

---

## 9. セキュリティ

| リスク | 対策 |
|---|---|
| **シークレット漏洩** | 機密キーは `.env` 経由、`.gitignore` で強制排除。`config.py` は pydantic-settings で環境変数から読み込み、コード直書き禁止 |
| **SQL インジェクション** | すべての SQL は SQLAlchemy パラメータ化 or 名前付き `:code`。ユーザ入力は文字列連結しない |
| **LLM 幻覚** | JSON 厳格 schema + 型検証 + 単位正規化。金額など重要決定は二重確認 |
| **SSRF** | データソースクライアントはドメイン許可リスト固定（tencent/sina/em/yahoo/tushare 公式）、ユーザ URL は受けない |
| **デシリアライズ** | ML モデルは `joblib.load` を本プロジェクト `ml_models/` の許可リスト pkl に限定 |
| **CORS** | 開発既定 `allow_origins=["*"]`、本番は実ドメインに制限 |
| **バックテストデータ整合性** | オフラインデータ取込前に銘柄一覧 + 取引カレンダーで検証、不良行は隔離テーブルへ |

---

## 付録 A：リクエスト例

### A.1 スマート選銘

```bash
curl -X POST http://localhost:8000/api/screener/smart_run \
  -H "Content-Type: application/json" \
  -d '{
    "query": "PER 20 未満で直近 5 日連続下落のテック銘柄",
    "limit": 20
  }'
```

### A.2 クイックバックテスト

```bash
curl -X POST http://localhost:8000/api/backtest/run \
  -H "Content-Type: application/json" \
  -d '{
    "codes": ["600519.SH", "300750.SZ"],
    "start": "2023-01-01",
    "end": "2025-12-31",
    "cash": 1000000,
    "strategy": {"type": "dual_ma", "fast": 5, "slow": 20},
    "fee": 0.0003,
    "slippage": 0.001
  }'
```

---

## 付録 B：既知の制約

- 単ノード SQLite の上限は約 **1 億行**、それを超えたら Doris に切替
- LLM は第三者サービス依存、ネットワーク揺らぎで体験に影響（リトライ + ルール降格で緩和）
- バックテスト未考慮: 分配落ち（後方修正データで緩和）、ストップ高安の不成立、T+1 は考慮済み
- 未内蔵: オプション / 先物、ポートフォリオ最適化（マーコウィッツ）、マルチファクター

---

**Contributors welcome!** Issue で議論、または該当モジュールへ直接 PR をお寄せください。
