# 架构设计文档 · AI-Trade-Assistant

**🌐 语言 / Language / 言語 / 언어**：**简体中文** · [English](ARCHITECTURE.en.md) · [日本語](ARCHITECTURE.ja.md) · [한국어](ARCHITECTURE.ko.md)

> 版本：v0.5 · 最后更新：2026-07-06

本文面向 **代码贡献者 / 二次开发者**，系统性描述项目的模块划分、数据流、扩展点。若你只是想跑起来，请回到 [README.md](../README.md)。

---

## 目录

1. [设计目标](#1-设计目标)
2. [总体架构](#2-总体架构)
3. [核心模块](#3-核心模块)
4. [关键数据流](#4-关键数据流)
5. [存储层设计](#5-存储层设计)
6. [LLM 集成](#6-llm-集成)
7. [扩展指南](#7-扩展指南)
8. [性能与可观测](#8-性能与可观测)
9. [安全考量](#9-安全考量)

---

## 1. 设计目标

| 目标 | 落地方式 |
|---|---|
| **零门槛上手** | 前后端启动 3 条命令；离线数据一键导入；无需 Tushare 高积分 |
| **AI 优先** | LLM 用于选股意图解析、策略解析；关键路径可降级为规则模板 |
| **多数据源韧性** | 6 个数据源按优先级 fallback，任一挂掉不影响主流程 |
| **可扩展存储** | SQLite 默认（够 5800 只 A 股），Doris 可选（亿级行情） |
| **模块化易替换** | 策略、数据源、存储、LLM 都是接口 + 实现，方便 PR |
| **专业但不臃肿** | 单机部署即可跑；不搞 K8s / 微服务；一份 requirements.txt 搞定 |

---

## 2. 总体架构

### 2.1 分层视图

```
┌────────────────────── Presentation Layer ──────────────────────┐
│  Vue 3 SPA · Element Plus · ECharts · 12 pages · 深色主题     │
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
│  │            → tushare（fallback，需 token）               │  │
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

### 2.2 部署视图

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
                  │ 6.1 GB    │                        │ (HTTP APIs)   │    │
                  └───────────┘                        └───────────────┘    │
                       │                                                    │
                       └────────────────►  ┌──────────────┐  ◄──────────────┘
                                           │ LLM Provider │
                                           │ (Qwen3 etc.) │
                                           └──────────────┘
```

---

## 3. 核心模块

### 3.1 后端目录职责

```
backend/app/
├── main.py            # FastAPI 入口，装配所有 router，CORS，startup 钩子
├── config.py          # pydantic-settings 读 .env
├── database.py        # SQLAlchemy engine / session factory
├── models.py          # ORM 模型（Stock / Bar / Strategy / Backtest / Account / Pipeline …）
├── schemas.py         # Pydantic I/O schemas
│
├── api/               # HTTP 路由层
│   ├── stocks.py           # 股票池、K 线、搜索、同步
│   ├── strategy.py         # 策略解析（规则 + LLM）、CRUD
│   ├── backtest.py         # 单次回测
│   ├── screener.py         # 智能选股（parse / run / smart_run）
│   ├── accounts.py         # 虚拟账号 CRUD
│   ├── pipelines.py        # 策略组合 + 运行 + 对比
│   ├── data_ops.py         # 数据运维（离线导入触发、快照刷新）
│   ├── ml.py               # ML 训练/推理
│   ├── system.py           # 健康检查、配置查看
│   └── dashboard.py        # 首页聚合数据
│
├── data/              # 数据接入层
│   ├── source_router.py    # ★ 关键：按 DATA_SOURCE_ORDER fallback
│   ├── tencent_client.py   # 腾讯 qt.gtimg.cn（A/HK 最稳）
│   ├── sina_client.py      # 新浪财经
│   ├── eastmoney_client.py # 东方财富 push2his
│   ├── yahoo_client.py     # Yahoo Finance
│   ├── akshare_client.py   # AKShare SDK
│   ├── tushare_client.py   # Tushare Pro HTTP
│   ├── realtime_quote.py   # 实时行情快照（PE/PB/市值/涨跌）
│   ├── pools.py            # 12 个内置股票池
│   ├── index_constituents.py # 指数成分
│   └── data_service.py     # 领域服务：入库、增量同步、查询
│
├── strategy/          # 策略层
│   ├── parser.py           # 关键词规则解析（无需 LLM）
│   ├── builtin.py          # 13 类策略的信号生成（pandas）
│   └── templates.py        # 内置策略模板 & 元信息
│
├── backtest/          # 回测层
│   ├── engine.py           # 多标的等权回测（含手续费/滑点/3种信号语义）
│   └── pipeline_engine.py  # 组合回测编排（账号 × 多策略 → 多个 Run）
│
├── screener/          # 选股层
│   ├── engine.py           # Python 引擎（少量候选）
│   └── sql_engine.py       # ★ SQL 窗口函数（5800 只 251ms）
│
├── llm/               # LLM 适配层
│   ├── client.py           # OpenAI-compatible 客户端（含 <think> 剥离）
│   ├── strategy_llm.py     # 策略解析 prompt + 后处理
│   └── screener_llm.py     # 选股意图 → 结构化条件
│
├── ml/                # 机器学习模块
│   ├── features.py         # 因子/技术指标特征工程
│   ├── models.py           # 基线模型
│   ├── models_extra.py     # LightGBM/XGBoost/RF
│   └── registry.py         # 模型注册表 + pkl 持久化
│
├── report/
│   └── generator.py        # Markdown 报告生成
│
├── startup_seed.py        # ★ 启动时自动播种样本数据（data/sample/ → 空库）
│
└── store/             # 存储抽象
    ├── base.py             # Store 接口
    ├── sqlite_store.py     # SQLite 实现（含 WAL/cache 优化）
    ├── doris_store.py      # Doris 实现（可选）
    ├── screen_sql.py       # 通用 SQL 片段（区间统计、连跌等）
    ├── factory.py          # 按配置返回 Store 实例
    ├── migrator.py         # 版本迁移（v0.5 加了新字段）
    └── settings.py
```

### 3.2 前端目录职责

```
frontend/src/
├── main.ts / App.vue / styles.css   # 入口 + 全局样式
├── env.d.ts                          # TS 类型声明
├── router/index.ts                   # 12 个页面路由
├── api/index.ts                      # axios 封装 + I/O 类型
├── utils/
│   ├── echartsTheme.ts              # 自定义 tech-dark 主题
│   └── strategyDocs.ts              # 策略科普文档
├── components/
│   ├── KLineChart.vue               # ★ 专业蜡烛图（MA/量能/十字光标）
│   └── StrategyBuilder.vue          # ★ 可视化策略构建器（10+ 类型）
└── views/
    ├── Dashboard.vue                # 首页
    ├── DataCenter.vue               # 数据中心（K 线）
    ├── StockPool.vue                # 股票池管理
    ├── StockDetail.vue              # 个股详情页
    ├── Screener.vue                 # 智能选股
    ├── Strategy.vue                 # 策略配置（3 tabs）
    ├── Backtest.vue                 # 快速回测
    ├── Accounts.vue                 # 虚拟账号
    ├── Pipelines.vue                # 策略组合
    ├── Compare.vue                  # 多账号对比
    ├── NeuralLab.vue                # ML 实验室
    └── Settings.vue                 # 系统设置
```

---

## 4. 关键数据流

### 4.1 智能选股（Screener）

```
User Input（自然语言）
   │
   ▼
POST /api/screener/smart_run
   │
   ├─► LLM: screener_llm.parse_intent()
   │      Input: "PE<15 且最近5日连跌 且市值>500亿"
   │      Output: {pool: "all_a", pe_lt: 15, range_days: 5,
   │              range_drawdown_lt: 0, market_cap_gt: 500e8}
   │
   ├─► SQL Engine: sql_engine.run_screen()
   │      窗口函数一次扫全 A 股（<300ms）
   │
   ├─► Realtime Quote: 补 PE/PB/市值/涨跌快照
   │
   └─► 返回命中列表 + 命中原因
```

### 4.2 回测流水线（Backtest）

```
User: 选标的 + 策略 + 资金 + 区间
   │
   ▼
POST /api/backtest/run
   │
   ├─► StrategyParser（关键词规则，无 LLM 也能跑）
   │      or LLMParser（复杂描述 → JSON 规则）
   │
   ├─► Builtin.generate_signals(bars, rule)
   │      根据 rule.type 分派到 dual_ma / rsi / macd / grid / dca ...
   │      产出 signal（0/1 二值 or 0~1 比例 or 买入金额）
   │
   ├─► Engine.run(signals, cash, fee, slippage)
   │      逐日撮合 → 净值曲线 + 交易明细
   │
   ├─► Metrics: 总收益/年化/回撤/夏普/胜率/最大连亏
   │
   └─► Report.generate(md) → 存库 + 返回前端
```

### 4.3 组合回测（Pipeline）

```
Pipeline = Account × 标的来源 × [Strategy1, Strategy2, ...]

pipeline_engine.run(pipeline_id)
   │
   ├─ 若标的来源是「选股策略」→ 先跑 Screener 获得动态标的
   │
   ├─ 对每个 Strategy 独立跑 Engine.run()
   │
   ├─ 每个 Strategy → 生成一个 PipelineRun（持久化）
   │
   └─ 前端 Compare.vue 多选 Run，归一化叠加曲线
```

---

## 5. 存储层设计

### 5.1 抽象接口（`store/base.py`）

```python
class BaseStore(ABC):
    def upsert_stocks(self, rows) -> int: ...
    def upsert_bars(self, ts_code, rows) -> int: ...
    def query_bars(self, ts_code, start, end) -> pd.DataFrame: ...
    def screen(self, filters, pool) -> list[str]: ...
    def get_range_stats(self, codes, start, end) -> pd.DataFrame: ...
```

### 5.2 SQLite（默认）

- 文件：`backend/trade_assistant.db`
- 规模：5800 股 × ~1300 天 = **752 万行 K 线**，1.5 GB
- 关键优化：
  ```sql
  PRAGMA journal_mode = WAL;
  PRAGMA synchronous = NORMAL;
  PRAGMA cache_size = -300000;   -- 300 MB 缓存
  PRAGMA temp_store = MEMORY;
  ```
- 索引：`(ts_code, trade_date)` 联合唯一索引 + `trade_date` 单列索引
- 复杂窗口函数（区间涨跌 + 连跌天数 + 最大回撤）实测 **251 ms**

### 5.3 Doris（可选）

- 触发条件：数据规模超 5000 万行 或 需要高并发多用户
- 建表：`DUPLICATE KEY(ts_code, trade_date) DISTRIBUTED BY HASH(ts_code) BUCKETS 10`
- 一键脚本：`scripts/doris.sh`（启停 Doris 单机版）
- 迁移：`store/factory.py` 按 `STORE_BACKEND=doris` 环境变量切换

### 5.4 表结构（关键）

| 表 | 说明 |
|---|---|
| `stocks` | 股票基础信息（ts_code / name / market / list_date） |
| `bars` | 日线数据（ts_code / trade_date / open / high / low / close / vol / amount） |
| `snapshots` | 实时快照（PE / PB / 市值 / 涨跌幅） |
| `strategies` | 用户保存的策略（JSON DSL） |
| `backtests` | 单次回测结果 |
| `accounts` | 虚拟账号 |
| `selection_strategies` | 选股策略 |
| `trading_strategies` | 交易策略 |
| `pipelines` | 策略组合 |
| `pipeline_runs` | 组合运行明细（每策略一条） |

### 5.5 开箱样本数据（`app/startup_seed.py`）

仓库内置一份 **~6 MB 的样本数据**（`data/sample/`），覆盖 40 只 A 股标的 2020 年至今的日线（前复权），共 6 万+ 行 K 线。

**自动播种机制**：
- `main.py` 的 `startup` 钩子在 `init_db()` 之后调用 `seed_if_empty()`
- 检测 `daily_bars` 表行数为 0 → 视为空库 → 自动导入样本
- 已有数据时跳过，零开销
- 导入来源：`data/sample/sample_stocks.csv` + `sample_calendar.csv` + `sample_daily_qfq.csv`
- 用时约 2 秒，导入后日志打印条数

**设计意图**：用户 `git clone` → `pip install` → `uvicorn` 即可开跑，无需申请完整数据包即可体验选股 / 回测 / K 线全流程。需要全量 5800+ 只股票数据时再邮件申请。

**样本构建脚本**：`backend/scripts/build_sample_data.py` 从完整 `daily_qfq.zip` 抽取 40 只标的（覆盖 10+ 行业），合并为单个 CSV。

---

## 6. LLM 集成

### 6.1 客户端设计（`llm/client.py`）

```python
class LLMClient:
    def __init__(self, api_key, base_url, model):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def chat_json(self, system, user, temperature=0.1) -> dict:
        # 强制 JSON 输出 + 剥离 <think> 标签（应对推理模型）
        # 失败重试 + 温度回退
```

**兼容协议**：所有 OpenAI-Compatible 端点，实测过：
- 硅基流动 SiliconFlow（推荐，Qwen3-235B / DeepSeek-V3.1）
- OpenAI（GPT-4o / GPT-4-turbo）
- DeepSeek 官方
- Anthropic（通过 openai-compatible gateway）

### 6.2 Prompt 工程要点

| 场景 | 关键设计 |
|---|---|
| **策略解析** | few-shot 例子 + 严格 JSON schema + 单位归一化兜底（防 25 vs 0.25） |
| **选股意图** | 注入"今天日期"防幻觉 + 性能保护规则（当 pool=all_a 且区间过长时降级） |
| **降级** | LLM 挂了 → 走 `parser.py` 关键词规则；关键词也挂 → 报错并给示例 |

### 6.3 成本控制

- 默认模型：`Qwen/Qwen3-235B-A22B-Instruct-2507`（每 1M token ~ ¥3）
- 单次策略解析 ~ 800 tokens ≈ ¥0.002
- 单次选股解析 ~ 1200 tokens ≈ ¥0.004
- 免费替代：`Qwen/Qwen3-8B`（JSON 严格度略差）

---

## 7. 扩展指南

### 7.1 新增策略

1. `backend/app/strategy/templates.py` 加模板元信息
2. `backend/app/strategy/builtin.py` 加 `generate_XXX_signal(bars, params)`
3. `backend/app/strategy/parser.py` 加关键词规则（可选）
4. `frontend/src/utils/strategyDocs.ts` 加科普文档
5. `frontend/src/components/StrategyBuilder.vue` 加 UI 参数面板
6. 单测：`backend/tests/test_strategy_XXX.py`

### 7.2 新增数据源

1. 在 `backend/app/data/` 新建 `xxx_client.py`，实现：
   ```python
   def get_daily(ts_code, start, end) -> pd.DataFrame  # cols: date/open/high/low/close/vol
   ```
2. 在 `source_router.py` 注册到 fallback 顺序
3. `.env.example` 加对应配置项（如需 token）

### 7.3 新增 API 路由

1. `backend/app/api/xxx.py` 定义 `router = APIRouter(prefix="/api/xxx")`
2. `backend/app/main.py` 注册 `app.include_router(xxx_api.router)`
3. `frontend/src/api/index.ts` 加 axios 方法 + I/O 类型
4. 前端 `views/` 加对应页面

---

## 8. 性能与可观测

### 8.1 性能基线（M1 Pro / 16GB）

| 场景 | 耗时 |
|---|---|
| 5800 股 K 线导入（zip → SQLite） | ~3 分钟 |
| 单只 3 年 K 线查询 | < 20 ms |
| 5800 股窗口函数扫描 | 251 ms |
| 单策略回测（3 只 × 3 年） | < 500 ms |
| LLM 策略解析（Qwen3-235B） | 3-5 s |
| 智能选股端到端（含实时快照） | 20-40 s |

### 8.2 日志

- Python `logging` 分级：DEBUG / INFO / WARNING / ERROR
- 每个模块 `logger = logging.getLogger(__name__)` 便于按模块过滤
- 后续可接 OpenTelemetry / Sentry（未内置）

### 8.3 监控点

- `/api/health` 心跳
- 数据源可用性：`data/source_router.py` 记录每个源的成功率
- LLM 调用耗时 & token 用量：可在 `llm/client.py` 加统计钩子

---

## 9. 安全考量

| 风险 | 缓解 |
|---|---|
| **Secret 泄漏** | 所有敏感 key 走 `.env`，`.gitignore` 强制排除；`config.py` 用 pydantic-settings 读环境变量，代码里不写死 |
| **SQL 注入** | 所有 SQL 走 SQLAlchemy 参数化 或 命名参数 `:code`；用户输入不拼字符串 |
| **LLM 幻觉** | JSON 强 schema + 类型校验 + 单位归一化兜底；关键决策（金额）二次确认 |
| **SSRF** | 数据源客户端固定域名白名单（tencent/sina/em/yahoo/tushare 官方域），不接受用户输入 URL |
| **反序列化** | ML 模型 `joblib.load` 仅加载本项目 `ml_models/` 目录下的白名单 pkl |
| **CORS** | 开发默认 `allow_origins=["*"]`，生产部署请改成实际域名 |
| **回测数据完整性** | 离线数据引入前经过股票列表校验 + 交易日历对齐；坏数据落到隔离表 |

---

## 附录 A：请求示例

### A.1 智能选股

```bash
curl -X POST http://localhost:8000/api/screener/smart_run \
  -H "Content-Type: application/json" \
  -d '{
    "query": "PE 低于 20 且最近 5 天连跌的科技股",
    "limit": 20
  }'
```

### A.2 快速回测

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

## 附录 B：已知限制

- 单机 SQLite 上限约 **1 亿行**，超过请切 Doris
- LLM 依赖第三方服务，网络抖动会影响体验（已做重试 + 规则兜底）
- 回测未考虑：分红除权（用后复权数据可缓解）、涨跌停无法成交、T+1 已考虑
- 未内置：期权/期货、组合优化（马科维茨）、多因子模型

---

**Contributors welcome!** 有问题欢迎开 Issue 讨论 → 或直接 PR 到对应模块。
