# 🚀 AI-Trade-Assistant

**🌐 Language / 语言 / 言語 / 언어**：[简体中文](README.md) · **English** · [日本語](README.ja.md) · [한국어](README.ko.md)

> **Let AI pick your stocks, write your strategies, and run your backtests — go from *"find me blue-chips with PE < 20 that keep falling"* to a full backtest report with equity curve and risk metrics, in under a minute.**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Vue](https://img.shields.io/badge/Vue-3.4-4FC08D?logo=vue.js&logoColor=white)](https://vuejs.org)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Data](https://img.shields.io/badge/Data-5800%2B%20Stocks-orange)]()
[![LLM](https://img.shields.io/badge/LLM-Qwen3%20%2F%20DeepSeek-9333EA)]()

An **AI quantitative-analysis assistant for retail investors and quant enthusiasts**. Express a trading idea in natural language, and the AI closes the full loop: **screening → strategy parsing → historical backtest → report generation**. Ships with a tech-styled dark UI, a professional candlestick chart, and a bundled offline dataset of 5,800+ A-share tickers — SQL window functions scan the whole market in seconds, no market-data account required.

---

## ✨ Why choose it

| Traditional quant tools | AI-Trade-Assistant |
|---|---|
| Hand-write Python strategy code | 🗣️ **One sentence** to configure a strategy |
| Bring your own data source & tokens | 📦 **Batteries included** — 5,800+ stocks offline |
| Write SQL for screening | 🧠 **LLM parses intent** and translates to filters |
| Backtest = a wall of numbers | 📊 **Dark tech UI** + K-line + equity curve + Markdown report |
| One strategy at a time | 🧬 **Pipelines**: multi-account × multi-strategy in parallel + comparison |
| Single-node SQLite feels toy | ⚡ Optional **Doris columnar store** for 100M-row datasets |

### Key capabilities

- 🎯 **Smart Screener** — *"PE < 20, cap > 100 B, 3-day drop"* → scans 5,800 A-shares in ~34 s
- 🗣️ **Natural-language strategies** — 13+ built-in templates: dual MA, RSI, MACD, Bollinger, grid, DCA, turtle, N-day breakout…
- 🖱️ **Visual strategy builder** — drag sliders, live JSON preview + grid diagram, no code required
- 💰 **Virtual accounts & pipeline backtests** — run aggressive/balanced/conservative accounts in parallel with multiple strategies
- 📈 **Professional candlestick chart** — candles + MA(5/10/20/60) + volume subplot + crosshair + zoom, pure ECharts
- 🧾 **One-click Markdown reports** — return, CAGR, max-DD, Sharpe, win rate, trade log, yearly breakdown
- 🔌 **Multi-source hot-swap** — Tencent / Sina / EastMoney / Yahoo / AKShare / Tushare, six-source fallback
- 🧪 **ML lab** — LightGBM / XGBoost / RandomForest for up/down prediction (optional module)

---

## 🖼️ UI preview

> Dark tech aesthetic · green-up / red-down · glass-morphism cards · neon accents.

| Page | Function |
|---|---|
| **Dashboard** | 12 stock-pool overview + 4-step onboarding |
| **Data Center** | Stock list on the left, professional candlestick chart on the right |
| **Screener** | Chinese/English input → LLM parse → SQL market-wide scan → hits |
| **Strategy** | 3 tabs: visual builder / natural language / template library |
| **Quick Backtest** | Symbols × range × capital × strategy → equity curve + 6 KPI cards + report |
| **Accounts** | Aggressive / Balanced / Conservative presets, color-coded |
| **Pipelines** | Account + selection strategy + trading strategy → run in one click |
| **Compare** | Normalized equity curves overlaid + KPI comparison table |

---

## 🚀 Quick start (up in 3 minutes)

### Prerequisites
- Python 3.10+
- Node.js 18+
- (Optional) LLM API key — powers smart screener & strategy parsing. Recommended: [SiliconFlow](https://cloud.siliconflow.cn/) (Qwen3 / DeepSeek, very cheap)

### 1️⃣ Clone

```bash
git clone https://github.com/<your-name>/AI-Trade-Assistant.git
cd AI-Trade-Assistant
```

### 2️⃣ Data preparation

#### 🎁 Out-of-the-box: built-in sample data (no request needed)

The repo ships with **~6 MB of sample data** (`data/sample/`), covering **40 A-share tickers** (banking / liquor / EV / semiconductor / pharma / defense, 10+ sectors) with daily candles (forward-adjusted) from 2020 to present — **60,000+ K-line rows** in total.

On first startup the backend **auto-detects** an empty database and seeds the sample data after `init_db()` (takes ~2 seconds). The log prints `🌱 Empty database detected, loading built-in sample data`. After seeding you can immediately try screening / backtesting / K-line charting.

> 💡 The sample lives in `data/sample/` (whitelisted in `.gitignore`), so it's already there after `git clone` — no extra steps needed.

#### 📦 Full dataset (optional, 5,800+ all A-shares)

`data/` is where you place the offline K-line dataset for 5,800+ A-shares (9 zips: daily/weekly/monthly × none/qfq/hfq + per-stock CSVs + delisted stocks, **~1.9 GB total**).

> 📦 **Data is NOT committed to the repo**: total size ≈ 1.9 GB, largest single file 483 MB — well beyond GitHub's 100 MB per-file limit. `data/*.zip` and `data/*.csv` are gitignored.
>
> 📮 **Need the data pack?** Email **854505315@qq.com** with your GitHub ID and intended use (research only, no commercial redistribution).
>
> 🔄 **Don't want to wait?** After starting the backend, use the "Data Center" page to pull data on demand (Tencent / Sina / EastMoney fallback, seconds per ticker), or configure a Tushare token for scripted incremental sync.

#### 📁 Directory layout

Once you have the pack, extract into `data/` so it looks like:

```
data/
├── 股票列表.csv          # Metadata: ts_code / name / industry / list_date …
├── 交易日历.csv          # A-share trading calendar (SSE / SZSE / BSE)
├── daily.zip             # Daily · unadjusted
├── daily_qfq.zip         # Daily · forward-adjusted   ⭐ recommended for backtest
├── daily_hfq.zip         # Daily · backward-adjusted  (factor research)
├── weekly.zip / weekly_qfq.zip / weekly_hfq.zip
├── monthly.zip / monthly_qfq.zip / monthly_hfq.zip
├── 个股_daily.zip        # One CSV per stock, packaged
└── 退市股票/             # Delisted stocks archive (optional)
```

> Note: filenames use Chinese characters — `股票列表.csv` = *stock_list*, `交易日历.csv` = *trading_calendar*, `个股_daily.zip` = *per_stock_daily*, `退市股票` = *delisted_stocks*. Keep them as-is; the import script depends on the exact names.

#### 📊 Data format

**Inside every K-line zip**: many UTF-8 CSV files named like `600519_daily.csv` / `000001_daily_qfq.csv`. Each CSV has **12 Chinese-headed columns**:

| Column | Type | Meaning |
|---|---|---|
| `日期` (date) | `YYYY-MM-DD` or `YYYYMMDD` | Trading day |
| `开盘` / `收盘` / `最高` / `最低` (open/close/high/low) | float | OHLC (per adj type) |
| `涨跌额` (change) / `涨跌幅` (pct_chg) | float | vs. prior close |
| `振幅` (amplitude) / `换手率` (turnover) | float | % |
| `成交量` (volume) | float | Lots (A-share) |
| `成交额` (amount) | float | CNY |

The importer resolves the market suffix from the leading 6 digits (`6/9→.SH`, `4/8→.BJ`, else `→.SZ`), then loads into `daily_bars / weekly_bars / monthly_bars` with an extra `adj_type ∈ {none, qfq, hfq}` column. Full schema in [`backend/app/models.py`](backend/app/models.py).

#### 🗄️ Import into the local database

No unzip required — the script reads zips directly. **Recommended order: metadata → K-lines → delisted**:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# ① Metadata (stock list + trading calendar) — seconds
python scripts/import_offline.py meta --data-dir ../data

# ② Daily forward-adjusted (most common for backtests) — ~3 min, 7.52 M rows
python scripts/import_offline.py bars --kind daily   --adj qfq --zip ../data/daily_qfq.zip --start 20200101

# ③ Weekly / monthly (optional, mid-/long-term studies)
python scripts/import_offline.py bars --kind weekly  --adj qfq --zip ../data/weekly_qfq.zip  --start 20200101
python scripts/import_offline.py bars --kind monthly --adj qfq --zip ../data/monthly_qfq.zip --start 20200101

# ④ Delisted archive (optional, survivor-bias studies)
python scripts/import_offline.py delisted --data-dir ../data
```

**CLI reference**:
- `--kind` : `daily` / `weekly` / `monthly`
- `--adj`  : `none` / `qfq` (forward-adj) / `hfq` (backward-adj)
- `--start`: start date (`YYYYMMDD`), skips earlier rows
- `--limit N` : import only the first N tickers, for smoke testing
- `--skip-existing` : incremental — tickers already having ≥100 rows are skipped

Once done you'll have `backend/trade_assistant.db` (~1.5 GB SQLite). Time to boot the backend.

### 3️⃣ Configure environment

```bash
cd backend
cp .env.example .env
# Edit and fill in:
#   TUSHARE_TOKEN=xxx    (for online data pulls; leave empty to run offline-only)
#   LLM_API_KEY=sk-xxx   (enables smart screener & strategy parsing)
```

### 4️⃣ Start backend

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

- API root: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`

### 5️⃣ Start frontend

```bash
cd frontend
npm install
npm run dev          # opens http://localhost:5173
```

Open `http://localhost:5173` and go! 🎉

---

## 🎬 Try it

### Example 1: One-line smart screener

On the **Screener** page, type:
```
Find stocks with PE < 15, market cap > 50 B, and dropping for 5 consecutive days
```
LLM parses → SQL window-function scan of 5,800 tickers → hit list (~30 s).

### Example 2: Natural-language strategy

On the **Strategy** page:
```
Buy when the 5-day MA crosses above the 20-day MA, sell when it crosses below
```
Structured rule generated → straight to backtest.

### Example 3: Multi-strategy pipeline

On the **Pipelines** page:
- Account: **Aggressive-A** (1 M CNY, 90% position)
- Symbol source: **Screener** (low-PE blue chips)
- Trading strategies: **Dual MA 5/20** + **Turtle 20/10** + **Grid ±10%**

Run once → three equity curves side by side → find what fits current market best.

---

## 🏗️ Architecture at a glance

```
┌────────────────────────────────────────────────────────┐
│               Vue 3 + Vite + Element Plus              │
│   Dashboard · DataCenter · Screener · Strategy · ...   │
└────────────┬───────────────────────────────────────────┘
             │ HTTPS  (Vite Proxy → :8000)
┌────────────▼───────────────────────────────────────────┐
│              FastAPI  (11 routers, 60+ endpoints)      │
│                                                        │
│  ┌─────────┐  ┌──────────┐  ┌─────────┐  ┌─────────┐   │
│  │Screener │  │ Strategy │  │Backtest │  │Pipeline │   │
│  └────┬────┘  └────┬─────┘  └────┬────┘  └────┬────┘   │
│       │            │             │             │       │
│  ┌────▼────────────▼─────────────▼─────────────▼────┐  │
│  │         LLM Adapter (OpenAI-compatible)          │  │
│  │       Qwen3 / DeepSeek / GPT / Claude            │  │
│  └──────────────────┬───────────────────────────────┘  │
│                     │                                  │
│  ┌──────────────────▼───────────────────────────────┐  │
│  │         Data Source Router (fallback)            │  │
│  │  Tencent → Sina → EastMoney → Yahoo → AKShare    │  │
│  └──────────────────┬───────────────────────────────┘  │
│                     │                                  │
│  ┌──────────────────▼───────────────────────────────┐  │
│  │  Storage Abstraction  (SQLite | Doris )          │  │
│  └──────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────┘
```

📖 **Full architecture doc**: [`docs/ARCHITECTURE.en.md`](docs/ARCHITECTURE.en.md)

---

## 📂 Repository layout

```
AI-Trade-Assistant/
├── README.md / README.en.md / README.ja.md / README.ko.md
├── docs/
│   └── ARCHITECTURE.md (+ .en / .ja / .ko)   # architecture doc, 4 languages
├── backend/                     # Python + FastAPI
│   ├── app/
│   │   ├── main.py             # FastAPI entry
│   │   ├── api/                # 11 route modules
│   │   ├── data/               # 6 market-data adapters + router
│   │   ├── strategy/           # parser / built-in templates / signal gen
│   │   ├── backtest/           # backtest engine + pipeline engine
│   │   ├── screener/           # dual SQL & Python screening engines
│   │   ├── llm/                # LLM client + prompt engineering
│   │   ├── ml/                 # ML features & models
│   │   ├── report/             # Markdown report generator
│   │   ├── startup_seed.py     # auto-seed sample data on startup
│   │   └── store/              # SQLite / Doris storage abstraction
│   ├── scripts/
│   │   ├── import_offline.py   # zip → SQLite importer
│   │   ├── build_sample_data.py # build the built-in sample dataset
│   │   ├── build_factors.py    # factor builder
│   │   └── refresh_snapshot.py # realtime snapshot refresher
│   ├── requirements.txt
│   └── .env.example
├── frontend/                    # Vue 3 + TS + Element Plus
│   ├── src/
│   │   ├── views/              # 12 pages
│   │   ├── components/         # KLineChart / StrategyBuilder
│   │   ├── api/index.ts        # axios + I/O types
│   │   ├── router/index.ts
│   │   └── utils/              # ECharts theme / strategy docs
│   ├── package.json
│   └── vite.config.ts
├── data/                        # offline data folder (zips NOT committed; email to request)
│   ├── README.md               # data format & import guide
│   └── sample/                 # 🎁 built-in sample (~6 MB, 40 A-shares, committed)
└── scripts/
    └── doris.sh                # optional Doris up/down script
```

---

## ⚙️ Tech stack

| Layer | Tech |
|---|---|
| **Frontend** | Vue 3 · TypeScript · Vite · Element Plus · ECharts · Pinia · Vue Router |
| **Backend** | Python 3.10+ · FastAPI · SQLAlchemy · pandas · numpy · pydantic |
| **AI/LLM** | OpenAI Python SDK (compatible with SiliconFlow / DeepSeek / OpenAI / Anthropic) |
| **Storage** | SQLite (default, 7.52 M rows in 251 ms) · Doris (optional, columnar, 100 M+) |
| **Data sources** | Tushare Pro · AKShare · Tencent · Sina · EastMoney · Yahoo Finance |
| **ML** | scikit-learn · lightgbm · xgboost (optional) |

---

## 🗺️ Roadmap

- [x] MVP: data sync + dual MA / RSI / MACD / Bollinger backtests
- [x] V0.2: multi-source fallback + LLM strategy parsing + smart screener
- [x] V0.3: 13 strategy templates + grid / DCA / turtle
- [x] V0.4: visual builder + virtual accounts + pipeline backtests
- [x] V0.5: ML lab (LightGBM/XGBoost up/down prediction)
- [ ] V0.6: money management (Kelly / ATR sizing) + parallel strategies + walk-forward optimization
- [ ] V0.7: PDF / Excel report export + WebSocket live push
- [ ] V0.8: broker paper-trading API integration

---

## 🤝 Contributing

PRs and issues welcome! Especially:
- New strategy templates (`backend/app/strategy/templates.py`)
- New data-source adapters (`backend/app/data/`)
- New UI pages / components

Read [`docs/ARCHITECTURE.en.md`](docs/ARCHITECTURE.en.md) first for module boundaries.

---

## ⚠️ Disclaimer

**This project is for technical learning and research purposes only. It does NOT constitute investment advice.**
- Past backtest performance does not predict future returns
- Live trading carries capital-loss risk
- Do not deploy any strategy to real money without fully understanding its logic

---

## 📄 License

MIT © 2026 AI-Trade-Assistant Contributors

If this project helps you, please ⭐ Star to support!
