# Architecture · AI-Trade-Assistant

**🌐 Language / 语言 / 言語 / 언어**：[简体中文](ARCHITECTURE.md) · **English** · [日本語](ARCHITECTURE.ja.md) · [한국어](ARCHITECTURE.ko.md)

> Version: v0.5 · Last updated: 2026-07-06

This doc targets **contributors and forkers** who want to understand module boundaries, data flow, and extension points. If you just want to run the project, see [README.en.md](../README.en.md).

---

## Table of contents

1. [Design goals](#1-design-goals)
2. [High-level architecture](#2-high-level-architecture)
3. [Core modules](#3-core-modules)
4. [Key data flows](#4-key-data-flows)
5. [Storage layer](#5-storage-layer)
6. [LLM integration](#6-llm-integration)
7. [Extension guide](#7-extension-guide)
8. [Performance & observability](#8-performance--observability)
9. [Security](#9-security)

---

## 1. Design goals

| Goal | How we achieve it |
|---|---|
| **Zero friction to start** | 3 commands to boot; one-command offline import; no premium Tushare needed |
| **AI-first** | LLM handles screening intent & strategy parsing; graceful fallback to rule templates |
| **Multi-source resilience** | 6 data sources with priority-ordered fallback; any single failure is invisible |
| **Pluggable storage** | SQLite by default (fits 5,800 A-shares), Doris optional (100 M+ rows) |
| **Modular & swappable** | Strategy, data source, storage, LLM are all interface + impl for easy PRs |
| **Professional but not bloated** | Single-node deployment; no K8s, no microservices; one `requirements.txt` |

---

## 2. High-level architecture

### 2.1 Layered view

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
│  │  Priority: tencent → sina → eastmoney → yahoo → akshare  │  │
│  │            → tushare (fallback, needs token)             │  │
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

### 2.2 Deployment view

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

## 3. Core modules

### 3.1 Backend layout

```
backend/app/
├── main.py            # FastAPI entry: routers, CORS, startup hooks
├── config.py          # pydantic-settings, reads .env
├── database.py        # SQLAlchemy engine / session factory
├── models.py          # ORM (Stock / Bar / Strategy / Backtest / Account / Pipeline …)
├── schemas.py         # Pydantic I/O schemas
│
├── api/               # HTTP route layer
│   ├── stocks.py           # stock pool, K-line, search, sync
│   ├── strategy.py         # strategy parsing (rule + LLM), CRUD
│   ├── backtest.py         # single backtest
│   ├── screener.py         # smart screening (parse / run / smart_run)
│   ├── accounts.py         # virtual accounts CRUD
│   ├── pipelines.py        # pipelines + runs + comparisons
│   ├── data_ops.py         # data ops (offline import trigger, snapshot refresh)
│   ├── ml.py               # ML train / infer
│   ├── system.py           # health, config
│   └── dashboard.py        # home aggregate
│
├── data/              # data-access layer
│   ├── source_router.py    # ★ key: fallback via DATA_SOURCE_ORDER
│   ├── tencent_client.py   # Tencent qt.gtimg.cn (most reliable for A/HK)
│   ├── sina_client.py      # Sina Finance
│   ├── eastmoney_client.py # EastMoney push2his
│   ├── yahoo_client.py     # Yahoo Finance
│   ├── akshare_client.py   # AKShare SDK
│   ├── tushare_client.py   # Tushare Pro HTTP
│   ├── realtime_quote.py   # realtime snapshot (PE/PB/cap/change)
│   ├── pools.py            # 12 built-in stock pools
│   ├── index_constituents.py # index constituents
│   └── data_service.py     # domain service: import, incremental sync, query
│
├── strategy/          # strategy layer
│   ├── parser.py           # keyword rule parser (LLM-free)
│   ├── builtin.py          # signal generators for 13 strategies (pandas)
│   └── templates.py        # built-in templates & metadata
│
├── backtest/          # backtest layer
│   ├── engine.py           # multi-symbol equal-weight (fee/slippage/3 signal semantics)
│   └── pipeline_engine.py  # pipeline orchestrator (account × strategies → runs)
│
├── screener/          # screening layer
│   ├── engine.py           # Python engine (small candidate sets)
│   └── sql_engine.py       # ★ SQL window function (5,800 in 251 ms)
│
├── llm/               # LLM adapter layer
│   ├── client.py           # OpenAI-compatible client (with <think> stripping)
│   ├── strategy_llm.py     # strategy prompt + post-processing
│   └── screener_llm.py     # screening intent → structured filters
│
├── ml/                # machine-learning module
│   ├── features.py         # factor / TA feature engineering
│   ├── models.py           # baseline models
│   ├── models_extra.py     # LightGBM/XGBoost/RF
│   └── registry.py         # model registry + pkl persistence
│
├── report/
│   └── generator.py        # Markdown report generator
│
├── startup_seed.py        # ★ auto-seed sample data on startup (data/sample/ → empty DB)
│
└── store/             # storage abstraction
    ├── base.py             # Store interface
    ├── sqlite_store.py     # SQLite impl (WAL / cache tuning)
    ├── doris_store.py      # Doris impl (optional)
    ├── screen_sql.py       # shared SQL fragments (range stats, streak, …)
    ├── factory.py          # returns Store per config
    ├── migrator.py         # version migrations (v0.5 adds new fields)
    └── settings.py
```

### 3.2 Frontend layout

```
frontend/src/
├── main.ts / App.vue / styles.css   # entry + global styles
├── env.d.ts                          # TS declarations
├── router/index.ts                   # 12-page routing
├── api/index.ts                      # axios wrapper + I/O types
├── utils/
│   ├── echartsTheme.ts              # custom tech-dark theme
│   └── strategyDocs.ts              # strategy tutorials
├── components/
│   ├── KLineChart.vue               # ★ pro candlestick (MA / volume / crosshair)
│   └── StrategyBuilder.vue          # ★ visual strategy builder (10+ types)
└── views/
    ├── Dashboard.vue                # home
    ├── DataCenter.vue               # data center (K-line)
    ├── StockPool.vue                # stock-pool management
    ├── StockDetail.vue              # per-stock detail
    ├── Screener.vue                 # smart screener
    ├── Strategy.vue                 # strategy config (3 tabs)
    ├── Backtest.vue                 # quick backtest
    ├── Accounts.vue                 # virtual accounts
    ├── Pipelines.vue                # pipelines
    ├── Compare.vue                  # multi-account compare
    ├── NeuralLab.vue                # ML lab
    └── Settings.vue                 # settings
```

---

## 4. Key data flows

### 4.1 Smart screener

```
User input (natural language)
   │
   ▼
POST /api/screener/smart_run
   │
   ├─► LLM: screener_llm.parse_intent()
   │      Input:  "PE<15 AND 5-day drop AND cap>50B"
   │      Output: {pool: "all_a", pe_lt: 15, range_days: 5,
   │              range_drawdown_lt: 0, market_cap_gt: 5e10}
   │
   ├─► SQL Engine: sql_engine.run_screen()
   │      Window function scans full A-share market (<300 ms)
   │
   ├─► Realtime Quote: fill PE/PB/cap/change snapshot
   │
   └─► Return hit list + hit reasons
```

### 4.2 Backtest pipeline

```
User: symbols + strategy + capital + range
   │
   ▼
POST /api/backtest/run
   │
   ├─► StrategyParser (keyword rules, no LLM required)
   │      or LLMParser (complex descriptions → JSON rules)
   │
   ├─► Builtin.generate_signals(bars, rule)
   │      Dispatch by rule.type: dual_ma / rsi / macd / grid / dca / …
   │      Emit signals (0/1 binary, 0-1 ratio, or buy amount)
   │
   ├─► Engine.run(signals, cash, fee, slippage)
   │      Bar-by-bar matching → equity curve + trade log
   │
   ├─► Metrics: total return / CAGR / drawdown / Sharpe / win rate / max losing streak
   │
   └─► Report.generate(md) → persist + return
```

### 4.3 Pipeline (composed backtest)

```
Pipeline = Account × SymbolSource × [Strategy1, Strategy2, …]

pipeline_engine.run(pipeline_id)
   │
   ├─ If symbol source is a "selection strategy" → run screener first
   │
   ├─ For each strategy → Engine.run() independently
   │
   ├─ Each strategy → produces one PipelineRun (persisted)
   │
   └─ Frontend Compare.vue overlays normalized curves
```

---

## 5. Storage layer

### 5.1 Abstract interface (`store/base.py`)

```python
class BaseStore(ABC):
    def upsert_stocks(self, rows) -> int: ...
    def upsert_bars(self, ts_code, rows) -> int: ...
    def query_bars(self, ts_code, start, end) -> pd.DataFrame: ...
    def screen(self, filters, pool) -> list[str]: ...
    def get_range_stats(self, codes, start, end) -> pd.DataFrame: ...
```

### 5.2 SQLite (default)

- File: `backend/trade_assistant.db`
- Scale: 5,800 stocks × ~1,300 days = **7.52 M rows**, ~1.5 GB
- Key tuning:
  ```sql
  PRAGMA journal_mode = WAL;
  PRAGMA synchronous = NORMAL;
  PRAGMA cache_size = -300000;   -- 300 MB cache
  PRAGMA temp_store = MEMORY;
  ```
- Indexes: composite unique `(ts_code, trade_date)` + single `trade_date`
- Complex window queries (range change + drop streak + max drawdown) measured at **251 ms**

### 5.3 Doris (optional)

- Trigger: > 50 M rows or need concurrent multi-user
- DDL: `DUPLICATE KEY(ts_code, trade_date) DISTRIBUTED BY HASH(ts_code) BUCKETS 10`
- One-liner: `scripts/doris.sh` (start/stop single-node Doris)
- Migration: `store/factory.py` switches by env var `STORE_BACKEND=doris`

### 5.4 Key tables

| Table | Description |
|---|---|
| `stocks` | Stock master (ts_code / name / market / list_date) |
| `bars` | Daily K-line (ts_code / trade_date / OHLCV / amount) |
| `snapshots` | Realtime snapshot (PE / PB / cap / % change) |
| `strategies` | User-saved strategies (JSON DSL) |
| `backtests` | Single-run results |
| `accounts` | Virtual accounts |
| `selection_strategies` | Selection strategies |
| `trading_strategies` | Trading strategies |
| `pipelines` | Pipeline definitions |
| `pipeline_runs` | Per-strategy runs inside a pipeline |

### 5.5 Built-in sample data (`app/startup_seed.py`)

The repo ships with **~6 MB of sample data** (`data/sample/`), covering 40 A-share tickers (2020–present, forward-adjusted), 60,000+ K-line rows.

**Auto-seed mechanism**:
- `main.py`'s `startup` hook calls `seed_if_empty()` after `init_db()`
- Checks if `daily_bars` row count is 0 → treats as empty → auto-imports sample
- Skips if data already exists (zero overhead)
- Sources: `data/sample/sample_stocks.csv` + `sample_calendar.csv` + `sample_daily_qfq.csv`
- Takes ~2 seconds

**Design intent**: `git clone` → `pip install` → `uvicorn` — users can try screening / backtesting / K-line immediately without requesting the full data pack.

**Sample builder**: `backend/scripts/build_sample_data.py` extracts 40 tickers (10+ sectors) from the full `daily_qfq.zip` and merges them into a single CSV.

---

## 6. LLM integration

### 6.1 Client design (`llm/client.py`)

```python
class LLMClient:
    def __init__(self, api_key, base_url, model):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def chat_json(self, system, user, temperature=0.1) -> dict:
        # Force JSON output + strip <think> tags (for reasoning models)
        # Retry on failure + temperature back-off
```

**Compatible providers**: any OpenAI-Compatible endpoint. Verified with:
- SiliconFlow (recommended, Qwen3-235B / DeepSeek-V3.1)
- OpenAI (GPT-4o / GPT-4-turbo)
- DeepSeek official
- Anthropic (via openai-compatible gateway)

### 6.2 Prompt engineering essentials

| Scenario | Key design |
|---|---|
| **Strategy parsing** | few-shot examples + strict JSON schema + unit normalization guard (25 vs 0.25) |
| **Screening intent** | inject "today's date" to prevent hallucination + performance guard (downgrade when pool=all_a and range too long) |
| **Fallback** | LLM down → keyword `parser.py`; keyword also fails → error with example |

### 6.3 Cost control

- Default model: `Qwen/Qwen3-235B-A22B-Instruct-2507` (~¥3 / 1M tokens)
- Per strategy parse: ~800 tokens ≈ ¥0.002
- Per screening parse: ~1,200 tokens ≈ ¥0.004
- Free-tier alternative: `Qwen/Qwen3-8B` (JSON strictness slightly lower)

---

## 7. Extension guide

### 7.1 Add a strategy

1. Add metadata in `backend/app/strategy/templates.py`
2. Implement `generate_XXX_signal(bars, params)` in `backend/app/strategy/builtin.py`
3. (Optional) Add keyword rules in `backend/app/strategy/parser.py`
4. Add tutorial in `frontend/src/utils/strategyDocs.ts`
5. Add UI panel in `frontend/src/components/StrategyBuilder.vue`
6. Unit test: `backend/tests/test_strategy_XXX.py`

### 7.2 Add a data source

1. New `xxx_client.py` under `backend/app/data/` implementing:
   ```python
   def get_daily(ts_code, start, end) -> pd.DataFrame  # cols: date/open/high/low/close/vol
   ```
2. Register into fallback order in `source_router.py`
3. Add `.env.example` entry (if a token is required)

### 7.3 Add an API route

1. In `backend/app/api/xxx.py` define `router = APIRouter(prefix="/api/xxx")`
2. In `backend/app/main.py` do `app.include_router(xxx_api.router)`
3. Add axios method + I/O types in `frontend/src/api/index.ts`
4. Add page in `views/`

---

## 8. Performance & observability

### 8.1 Baselines (M1 Pro / 16 GB)

| Scenario | Time |
|---|---|
| 5,800-stock K-line import (zip → SQLite) | ~3 min |
| Single-stock 3-year query | < 20 ms |
| Full 5,800-stock window scan | 251 ms |
| Single-strategy backtest (3 stocks × 3 years) | < 500 ms |
| LLM strategy parsing (Qwen3-235B) | 3–5 s |
| End-to-end smart screener (with realtime snapshot) | 20–40 s |

### 8.2 Logging

- Python `logging` with DEBUG / INFO / WARNING / ERROR levels
- Each module `logger = logging.getLogger(__name__)` for per-module filtering
- Can integrate OpenTelemetry / Sentry later (not built-in)

### 8.3 Monitoring hooks

- `/api/health` heartbeat
- Data-source health: `data/source_router.py` records success rate per source
- LLM latency & token count: hookable in `llm/client.py`

---

## 9. Security

| Risk | Mitigation |
|---|---|
| **Secret leakage** | Sensitive keys via `.env`, gitignored; `config.py` uses pydantic-settings, no hardcoding |
| **SQL injection** | All SQL via SQLAlchemy parameterization or `:name` bind; user input never string-concatenated |
| **LLM hallucination** | Strict JSON schema + type validation + unit normalization; monetary decisions double-confirmed |
| **SSRF** | Data-source clients use fixed domain allowlist (Tencent / Sina / EM / Yahoo / Tushare official); no user-supplied URLs |
| **Deserialization** | ML models `joblib.load` only from allowlisted `ml_models/` pkl files |
| **CORS** | Dev default `allow_origins=["*"]`; production must restrict to real domains |
| **Backtest data integrity** | Offline data validated against stock list + trading calendar; bad rows quarantined |

---

## Appendix A: Request examples

### A.1 Smart screener

```bash
curl -X POST http://localhost:8000/api/screener/smart_run \
  -H "Content-Type: application/json" \
  -d '{
    "query": "tech stocks with PE below 20 dropping for 5 days",
    "limit": 20
  }'
```

### A.2 Quick backtest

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

## Appendix B: Known limitations

- Single-node SQLite caps around **100 M rows** — switch to Doris beyond that
- LLM depends on third-party services; network jitter affects UX (retry + rule fallback in place)
- Backtest ignores: dividend/rights events (mitigated by using hfq data), limit-up/limit-down, but T+1 is respected
- Not built-in: options / futures, portfolio optimization (Markowitz), multi-factor models

---

**Contributors welcome!** File an Issue for discussion, or send a PR straight to the relevant module.
