# 📦 离线数据说明

本目录存放 AI-Trade-Assistant 的离线 K 线数据，用于**免 token 快速跑通全流程**。

> ⚠️ **仓库不发行数据文件**：压缩包总计约 **1.9 GB**（单文件最大 483 MB），远超 GitHub 单文件 100 MB 限制，因此 `data/*.zip`、`data/*.csv` 已在 `.gitignore` 中排除，仓库仅保留本说明。
>
> 📮 **需要数据包**：请邮件联系 **854505315@qq.com**，注明 GitHub ID 与用途（仅限技术研究，请勿商业分发）。
>
> 🔄 **也可以在线拉取**：启动后端后，前端「数据中心」按需同步单只/池子级数据；或配置 Tushare Token 后由内置脚本增量同步。

---

## 一、数据清单

拿到数据包后，直接解压/放入本目录，结构如下：

| 文件 | 内容 | 大小（zip） | 说明 |
|---|---|---:|---|
| `股票列表.csv` | 股票元信息（TS代码 / 名称 / 行业 / 上市日期 / 实控人 …） | 1 MB | 主索引 |
| `交易日历.csv` | A 股交易日历（SSE / SZSE / BSE） | 424 KB | 对齐用 |
| `daily.zip` | 日线不复权 | 473 MB | 5800+ 只 A 股 |
| `daily_qfq.zip` | 日线前复权 | 463 MB | ⭐ **回测推荐**，避免除权跳空 |
| `daily_hfq.zip` | 日线后复权 | 483 MB | 因子研究常用 |
| `weekly.zip` / `weekly_qfq.zip` / `weekly_hfq.zip` | 周线（三种复权） | ~110 MB × 3 | 中长线 |
| `monthly.zip` / `monthly_qfq.zip` / `monthly_hfq.zip` | 月线（三种复权） | ~30 MB × 3 | 长线 |
| `个股_daily.zip` | 逐只个股 CSV 打包 | 17 MB | 便于单只离线分析 |
| `退市股票/` 或 `退市股票.zip` | 退市股档案 | 116 MB | 幸存者偏差研究 |

**合计 ≈ 1.9 GB**（压缩状态）。覆盖时间范围：**2020-01-01 ~ 数据快照制作时点**。

---

## 二、数据格式

### 2.1 K 线 CSV（zip 内文件）

每个 K 线 zip 里是一堆 UTF-8 CSV，命名规则：

```
600519_daily.csv          → 600519.SH 日线不复权
000001_daily_qfq.csv      → 000001.SZ 日线前复权
002415_weekly_hfq.csv     → 002415.SZ 周线后复权
```

导入时按前 6 位数字判定市场后缀：`6/9 → .SH`，`4/8 → .BJ`，其余 `→ .SZ`。

**CSV 表头（12 列，中文）**：

| 字段 | 类型 | 说明 |
|---|---|---|
| `日期` | `YYYY-MM-DD` 或 `YYYYMMDD` | 交易日 |
| `开盘` / `收盘` / `最高` / `最低` | float | OHLC 价（按复权类型） |
| `涨跌额` | float | 相对上一交易日的价差 |
| `涨跌幅` | float | % |
| `振幅` | float | %，`(高-低)/前收*100` |
| `换手率` | float | % |
| `成交量` | float | 手（A 股） |
| `成交额` | float | 元 |

### 2.2 股票列表 CSV

主字段：`TS代码`、`股票代码`、`股票名称`、`股票全称`、`英文全称`、`拼音缩写`、`地域`、`所属行业`、`市场类型`、`交易所代码`、`上市日期`、`实控人名称`、`实控人企业性质`。

### 2.3 交易日历 CSV

主字段：`交易所`、`日期`、`是否交易`（"交易" / "休市"）、`上一个交易日`。

### 2.4 落库表结构

导入后进入 SQLite（默认 `backend/trade_assistant.db`），核心表：

| 表 | 关键字段 | 说明 |
|---|---|---|
| `stocks` | `ts_code, symbol, name, industry, market_type, list_date, is_delisted …` | 股票主档 |
| `trade_calendar` | `exchange, cal_date, is_open, pretrade_date` | 交易日历 |
| `daily_bars` / `weekly_bars` / `monthly_bars` | `ts_code, trade_date, adj_type, open, high, low, close, pre_close, change, pct_chg, amplitude, turnover_rate, vol, amount` | K 线（`adj_type ∈ {none, qfq, hfq}`） |
| `delisted_stocks` | `ts_code, name, list_date, delist_date, delist_reason …` | 退市档案 |

完整定义见 [`backend/app/models.py`](../backend/app/models.py)。

---

## 三、导入到数据库

**无需解压**，导入脚本直接读 zip。推荐顺序：**元数据 → K 线 → 退市股**。

```bash
cd backend
source .venv/bin/activate       # 若尚未创建：python -m venv .venv && pip install -r requirements.txt

# ① 元数据（股票列表 + 交易日历）—— 秒级
python scripts/import_offline.py meta --data-dir ../data

# ② 日线前复权（回测最常用）—— 约 3 分钟 / 752 万行
python scripts/import_offline.py bars \
    --kind daily --adj qfq --zip ../data/daily_qfq.zip --start 20200101

# ③ 周线 / 月线（可选）
python scripts/import_offline.py bars --kind weekly  --adj qfq --zip ../data/weekly_qfq.zip  --start 20200101
python scripts/import_offline.py bars --kind monthly --adj qfq --zip ../data/monthly_qfq.zip --start 20200101

# ④ 不复权 / 后复权（可选，做因子/除权研究时再导）
python scripts/import_offline.py bars --kind daily --adj none --zip ../data/daily.zip     --start 20200101
python scripts/import_offline.py bars --kind daily --adj hfq  --zip ../data/daily_hfq.zip --start 20200101

# ⑤ 退市股档案（可选）
python scripts/import_offline.py delisted --data-dir ../data
```

### 参数说明

| 参数 | 取值 | 用途 |
|---|---|---|
| `--kind` | `daily` / `weekly` / `monthly` | K 线周期 |
| `--adj` | `none` / `qfq` / `hfq` | 复权类型；同一周期不同复权可共存于同表（`adj_type` 区分） |
| `--start` | `YYYYMMDD` | 起始日期，早于此日期的行会跳过 |
| `--limit N` | int | 只导前 N 只，快速冒烟 |
| `--skip-existing` | flag | 增量导入：已存 ≥100 行的股票整只跳过 |
| `--db PATH` | 路径 | 目标 SQLite 文件（默认 `trade_assistant.db`） |

### 预期效果

- 全量三种复权 daily 全跑完 ≈ 10 分钟
- 生成 `backend/trade_assistant.db` ≈ 1.5 GB
- 内含 5800+ 股票元信息、752 万条 K 线、A 股完整交易日历
- 全表齐备后即可启动后端进入回测 / 选股 / 组合 Pipeline

---

## 四、常见问题

**Q1：不想申请数据，能只跑几只股票演示吗？**  
可以。跳过离线导入，直接启动后端；在前端「数据中心」页选任意股票点「同步」，会经腾讯 / 新浪 / 东方财富 / Yahoo / AKShare fallback 拉取，几秒到位。

**Q2：拿到的 zip 里 CSV 表头是英文，怎么办？**  
本项目导入脚本认的是**中文表头**（`日期/开盘/收盘/…`）。如果拿到的是英文表头（例如 `date,open,close,…`），请先重命名列或联系数据提供方。

**Q3：想做增量更新怎么办？**  
新增一批 zip 后重跑 `bars` 命令即可，脚本用 `(ts_code, trade_date, adj_type)` 唯一键做 UPSERT，重复行会覆盖不会重复。加 `--skip-existing` 可只补新增股票。

**Q4：SQLite 撑得住吗，能上 Doris 吗？**  
SQLite 默认能撑亿级行、复杂选股 SQL 251 ms。如需更快或团队协作，改配置为 Doris 后端（详见 [`scripts/doris.sh`](../scripts/doris.sh) 和 `backend/app/store/doris_store.py`）。

**Q5：想自己在线拉数据，不用申请数据包？**  
配置 `backend/.env` 里的 `TUSHARE_TOKEN`，跑 `python scripts/refresh_snapshot.py` 或用前端「数据中心」在线同步；后端已内置 6 数据源 fallback。

---

## 五、License & 使用条款

- 数据文件遵循原始行情提供方（AKShare / 腾讯财经 / 东方财富 等）的使用条款
- 本项目仅做**格式整理与技术演示分发**
- **禁止**：商业售卖、二次分发牟利、用于生产实盘决策
- 使用产生的投资决策及后果由使用者自行承担
