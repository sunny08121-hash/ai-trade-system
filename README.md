# 🚀 AI-Trade-Assistant

**🌐 语言 / Language / 言語 / 언어**：**简体中文** · [English](README.en.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

> **让 AI 帮你选股、写策略、跑回测 —— 一句话，从"我想找 PE 低于 20 又持续下跌的蓝筹股"到一份带净值曲线和风险指标的完整回测报告，全程不到 1 分钟。**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Vue](https://img.shields.io/badge/Vue-3.4-4FC08D?logo=vue.js&logoColor=white)](https://vuejs.org)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Data](https://img.shields.io/badge/Data-5800%2B%20Stocks-orange)]()
[![LLM](https://img.shields.io/badge/LLM-Qwen3%20%2F%20DeepSeek-9333EA)]()

一款 **面向散户和量化爱好者的 AI 量化分析助手**：用自然语言表达交易想法，AI 自动完成 **选股 → 策略解析 → 历史回测 → 生成报告** 的全流程闭环。前端配备科技风深色 UI + 专业蜡烛图，后端内置 5800+ A股 K线离线数据集，秒级 SQL 窗口函数扫全市场，无需自备行情源即可开跑。

---

## ✨ 为什么选它

| 传统量化工具 | AI-Trade-Assistant |
|---|---|
| 需要手写 Python 策略代码 | 🗣️ **一句中文** 就能配置策略 |
| 数据源要自己接、要 token | 📦 **开箱即用** 5800+ 股离线数据 |
| 选股要手动写 SQL | 🧠 **LLM 自动理解意图**，翻译成筛选规则 |
| 回测结果只有干巴巴数字 | 📊 **深色科技风 UI** + K 线 + 净值曲线 + Markdown 报告 |
| 只能测一个策略 | 🧬 **策略组合**：多账号 × 多策略并行回测 + 对比分析 |
| 单机 SQLite 上不了台面 | ⚡ 内置 **Doris 列式存储** 可选，亿级行情秒级返回 |

### 核心能力一览

- 🎯 **智能选股（AI Screener）** — "PE < 20，市值 > 1000 亿，最近连跌 3 天"，34 秒扫全 A 股 5800 只标的
- 🗣️ **自然语言策略** — 支持双均线、RSI、MACD、布林带、网格、定投、海龟、突破 N 日新高等 13+ 内置模板
- 🖱️ **可视化策略构建器** — 拖 slider 调参，实时 JSON 预览 + 网格示意图，不写代码也能做量化
- 💰 **虚拟账号 & 组合回测** — 激进/稳健/保守多账号并行，同时跑多个策略，一键对比净值曲线
- 📈 **专业 K 线图** — 蜡烛 + MA(5/10/20/60) + 成交量副图 + 十字光标 + 缩放，纯前端 ECharts 实现
- 🧾 **一键 Markdown 报告** — 收益、年化、最大回撤、夏普、胜率、交易明细、分年度分析全都有
- 🔌 **多数据源热切换** — 腾讯 / 新浪 / 东方财富 / Yahoo / AKShare / Tushare 六源 fallback，永不掉链
- 🧪 **机器学习实验室** — LightGBM / XGBoost / RandomForest 训练涨跌预测模型（可选模块）

---

## 🖼️ 界面预览

> 深色科技风 UI + 涨绿跌红 + 玻璃拟态卡片 + 霓虹强调色。

| 页面 | 功能 |
|---|---|
| **仪表盘** | 12 个股票池概览、4 步流程引导 |
| **数据中心** | 左侧股票列表 + 右侧专业蜡烛图 K 线 |
| **智能选股** | 中文输入 → LLM 解析 → SQL 全市场扫描 → 命中列表 |
| **策略配置** | 3 Tab：可视化构建器 / 自然语言 / 模板库 |
| **快速回测** | 多标的 × 区间 × 资金 × 策略 → 净值曲线 + 6 指标卡 + 报告 |
| **虚拟账号** | 激进 / 稳健 / 保守 3 种预设方案，颜色标识 |
| **策略组合** | 账号 + 选股策略 + 交易策略 → Pipeline，一次跑多组 |
| **多账号对比** | 归一化净值曲线叠加 + 指标对比表 |

---

## 🚀 快速开始（3 分钟跑起来）

### 前置依赖
- Python 3.10+
- Node.js 18+
- （可选）LLM API Key —— 用于智能选股 & 策略解析，推荐 [硅基流动](https://cloud.siliconflow.cn/)（Qwen3 / DeepSeek 都很便宜）

### 1️⃣ 拉代码

```bash
git clone https://github.com/<your-name>/AI-Trade-Assistant.git
cd AI-Trade-Assistant
```

### 2️⃣ 数据准备

#### 🎁 开箱即用：内置样本数据（无需申请）

仓库已内置一份 **~6 MB 的样本数据**（`data/sample/`），包含 **40 只 A 股标的**（覆盖银行 / 白酒 / 新能源 / 半导体 / 医药 / 军工等 10+ 行业）2020 年至今的日线（前复权），共 **6 万+ 条 K 线**。

后端首次启动时会**自动检测**：如果数据库为空，会在 `init_db()` 之后自动导入样本数据（约 2 秒），日志会打印 `🌱 检测到空数据库，开始加载内置样本数据`。导入后即可直接体验选股 / 回测 / K 线全流程。

> 💡 样本数据位于 `data/sample/`，已入仓库（`.gitignore` 白名单），clone 后即有，无需任何额外操作。

#### 📦 完整数据（可选，5800+ 只全 A 股）

`data/` 目录用于存放 5800+ 只 A 股离线 K 线数据（zip 压缩包，日/周/月 × 前复权/后复权/不复权 共 9 份 + 个股 CSV + 退市股票，合计约 **1.9 GB**）。

> 📦 **数据不进仓库**：由于压缩包总大小 ≈ 1.9 GB、单文件最大 483 MB，远超 GitHub 100 MB 单文件限制，本仓库**不发行**离线数据。
>
> 📮 **需要离线数据包**：请邮件联系 **854505315@qq.com**，注明 GitHub ID 与用途（仅限技术研究，不用于商业分发）。
>
> 🔄 **不想等邮件？** 也可以在启动后端后，通过前端「数据中心」按需在线拉取（腾讯 / 新浪 / 东方财富 fallback，几秒到位），或配置 Tushare Token 后由内置脚本自动增量同步。

#### 📁 数据目录约定

拿到数据包后，直接解压/放入项目 `data/` 目录，最终应为如下结构：

```
data/
├── 股票列表.csv          # 元数据：ts_code / 名称 / 行业 / 上市日期 …
├── 交易日历.csv          # A 股交易日历（SSE / SZSE / BSE）
├── daily.zip             # 日线 · 不复权
├── daily_qfq.zip         # 日线 · 前复权   ⭐ 回测推荐
├── daily_hfq.zip         # 日线 · 后复权   （因子研究）
├── weekly.zip / weekly_qfq.zip / weekly_hfq.zip
├── monthly.zip / monthly_qfq.zip / monthly_hfq.zip
├── 个股_daily.zip        # 每只股票单独一个 CSV，逐只离线分析用
└── 退市股票/             # 退市股档案（可选）
```

#### 📊 数据格式

**每个 K 线 zip 内**是若干 UTF-8 CSV 文件，命名形如 `600519_daily.csv` / `000001_daily_qfq.csv`。字段为 **12 列中文表头**：

| 字段 | 类型 | 说明 |
|---|---|---|
| `日期` | `YYYY-MM-DD` 或 `YYYYMMDD` | 交易日 |
| `开盘` / `收盘` / `最高` / `最低` | float | OHLC 价（对应复权类型） |
| `涨跌额` / `涨跌幅` | float | 相对上一交易日 |
| `振幅` / `换手率` | float | % |
| `成交量` | float | 手（A 股） |
| `成交额` | float | 元 |

导入脚本会根据文件名前 6 位数字自动补市场后缀（`6/9→.SH`、`4/8→.BJ`、其它 `→.SZ`），落库为 `daily_bars / weekly_bars / monthly_bars` 三张表，字段与 CSV 一一对应，另附 `adj_type ∈ {none, qfq, hfq}` 区分复权类型。详细表结构见 [`backend/app/models.py`](backend/app/models.py)。

#### 🗄️ 一键导入到本地数据库

无需解压，导入脚本直接读 zip。**推荐顺序：先元数据，再 K 线，最后退市股**：

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# ① 元数据（股票列表 + 交易日历）—— 秒级
python scripts/import_offline.py meta --data-dir ../data

# ② 日线（前复权，2020 起，回测最常用）—— 约 3 分钟，752 万行
python scripts/import_offline.py bars --kind daily   --adj qfq --zip ../data/daily_qfq.zip --start 20200101

# ③ 周线 / 月线（可选，中长线研究）
python scripts/import_offline.py bars --kind weekly  --adj qfq --zip ../data/weekly_qfq.zip  --start 20200101
python scripts/import_offline.py bars --kind monthly --adj qfq --zip ../data/monthly_qfq.zip --start 20200101

# ④ 退市股档案（可选，做幸存者偏差研究用）
python scripts/import_offline.py delisted --data-dir ../data
```

**参数说明**：
- `--kind` : `daily` / `weekly` / `monthly`
- `--adj`  : `none`（不复权） / `qfq`（前复权） / `hfq`（后复权）
- `--start`: 起始日期（`YYYYMMDD`），可用于只导近几年
- `--limit N` : 只导前 N 只，快速试跑
- `--skip-existing` : 增量导入，已导入满 100 行的股票直接跳过

导入完成后会生成 `backend/trade_assistant.db`（约 1.5 GB，SQLite）；随后即可启动后端跑回测/选股。

### 3️⃣ 配置环境变量

```bash
cd backend
cp .env.example .env
# 用编辑器填入：
#   TUSHARE_TOKEN=xxx    （在线拉数据用，可留空只用离线数据）
#   LLM_API_KEY=sk-xxx   （启用智能选股/策略解析）
```

### 4️⃣ 启动后端

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

- API 根：`http://localhost:8000`
- 交互式文档：`http://localhost:8000/docs`

### 5️⃣ 启动前端

```bash
cd frontend
npm install
npm run dev          # 打开 http://localhost:5173
```

浏览器访问 `http://localhost:5173`，开跑！🎉

---

## 🎬 玩法示例

### 示例 1：一句话智能选股

在「智能选股」页输入：
```
帮我找市盈率低于 15 倍、市值大于 500 亿、最近 5 个交易日连续下跌的股票
```

LLM 自动解析 → SQL 窗口函数扫 5800 只 → 返回命中列表（约 30 秒）。

### 示例 2：自然语言写策略

在「策略配置」页输入：
```
5 日均线上穿 20 日均线时买入，跌破时卖出
```

自动生成结构化规则，直接进入回测。

### 示例 3：多策略组合回测

在「策略组合」页配置：
- 账号：**激进 A**（100 万，仓位 90%）
- 标的来源：**智能选股**（低 PE 蓝筹）
- 交易策略：**双均线 5/20** + **海龟 20/10** + **网格 ±10%**

一键运行 → 3 条净值曲线并排对比 → 找到最适合当前市场的策略。

---

## 🏗️ 架构总览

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

📖 **详细架构说明**：[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

---

## 📂 目录结构

```
AI-Trade-Assistant/
├── README.md                    # 你正在看
├── docs/
│   └── ARCHITECTURE.md          # 架构设计文档
├── backend/                     # Python + FastAPI
│   ├── app/
│   │   ├── main.py             # FastAPI 入口
│   │   ├── api/                # 11 个路由模块
│   │   ├── data/               # 6 个行情数据源封装 + 路由器
│   │   ├── strategy/           # 策略解析 / 内置模板 / 信号生成
│   │   ├── backtest/           # 回测引擎 + Pipeline 引擎
│   │   ├── screener/           # SQL & Python 双引擎选股
│   │   ├── llm/                # LLM 客户端 + 提示词工程
│   │   ├── ml/                 # 机器学习特征 & 模型
│   │   ├── report/             # Markdown 报告生成
│   │   ├── startup_seed.py     # 启动时自动播种样本数据
│   │   └── store/              # SQLite / Doris 存储抽象
│   ├── scripts/
│   │   ├── import_offline.py   # 离线 zip → SQLite 导入
│   │   ├── build_sample_data.py # 构建内置样本数据集
│   │   ├── build_factors.py    # 因子构建
│   │   └── refresh_snapshot.py # 实时快照刷新
│   ├── requirements.txt
│   └── .env.example
├── frontend/                    # Vue 3 + TS + Element Plus
│   ├── src/
│   │   ├── views/              # 12 个页面
│   │   ├── components/         # KLineChart / StrategyBuilder
│   │   ├── api/index.ts        # axios + 类型定义
│   │   ├── router/index.ts
│   │   └── utils/              # ECharts 主题 / 策略科普文档
│   ├── package.json
│   └── vite.config.ts
├── data/                        # 离线数据目录（zip 不入仓库，需邮件申请）
│   ├── README.md               # 数据格式说明 & 导入指引
│   └── sample/                 # 🎁 内置样本数据（~6 MB，40 只 A 股，入仓库）
└── scripts/
    └── doris.sh                # Doris 一键启停脚本（可选）
```

---

## ⚙️ 技术栈

| 分层 | 技术 |
|---|---|
| **前端** | Vue 3 · TypeScript · Vite · Element Plus · ECharts · Pinia · Vue Router |
| **后端** | Python 3.10+ · FastAPI · SQLAlchemy · pandas · numpy · pydantic |
| **AI/LLM** | OpenAI Python SDK（兼容硅基流动 / DeepSeek / OpenAI / Anthropic） |
| **存储** | SQLite（默认，752 万行 251 ms 查询）· Doris（可选，列式，亿级） |
| **数据源** | Tushare Pro · AKShare · 腾讯财经 · 新浪财经 · 东方财富 · Yahoo Finance |
| **ML** | scikit-learn · lightgbm · xgboost（可选模块） |

---

## 🗺️ Roadmap

- [x] MVP：数据同步 + 双均线 / RSI / MACD / 布林带回测
- [x] V0.2：多数据源 fallback + LLM 策略解析 + 智能选股
- [x] V0.3：13 个策略模板 + 网格 / 定投 / 海龟
- [x] V0.4：可视化构建器 + 虚拟账号 + Pipeline 组合回测
- [x] V0.5：ML 实验室（LightGBM/XGBoost 涨跌预测）
- [ ] V0.6：资金管理（Kelly / ATR 仓位）+ 多策略并行 + 滚动窗口优化
- [ ] V0.7：报告导出 PDF / Excel + WebSocket 实时推送
- [ ] V0.8：接入券商模拟盘 API，实盘化

---

## 🤝 贡献

欢迎 PR 和 Issue！特别欢迎：
- 新增策略模板（放到 `backend/app/strategy/templates.py`）
- 新增数据源适配器（放到 `backend/app/data/`）
- 新增 UI 页面 / 组件

请先阅读 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) 了解模块边界。

---

## ⚠️ 免责声明

**本项目仅用于技术学习与研究目的，不构成任何投资建议。**
- 历史回测结果不代表未来收益
- 实盘交易存在本金亏损风险
- 请勿在未充分理解策略逻辑的情况下将其用于真实资金操作

---

## 📄 License

MIT © 2026 AI-Trade-Assistant Contributors

如果这个项目对你有帮助，请 ⭐ Star 支持一下！
