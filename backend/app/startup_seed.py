"""启动时自动种子数据：若数据库为空，自动加载内置样本数据。

样本位于 `data/sample/`，包含 40 只 A 股标的 2020 年至今的日线（前复权），
总体积约 6 MB，入库后约 6 万行 K 线 + 40 条股票元信息 + 2500+ 交易日历。

用户拿到仓库后 `git clone` → `pip install` → `uvicorn` 即可开跑，无需申请
完整数据包即可体验选股 / 回测 / K 线等全流程。
"""
from __future__ import annotations

import csv
import logging
from datetime import datetime
from pathlib import Path

from sqlalchemy import text

from app.database import engine

logger = logging.getLogger(__name__)

SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data" / "sample"


# -------------------- 工具 --------------------

def _to_ts_code(code: str) -> str:
    code = str(code).strip().zfill(6)
    if code.startswith(("6", "9")):
        return f"{code}.SH"
    if code.startswith(("4", "8")):
        return f"{code}.BJ"
    return f"{code}.SZ"


def _norm_date(s: str | None) -> str | None:
    if not s:
        return None
    s = str(s).strip().replace("/", "-")
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        return s
    return None


def _safe_float(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# -------------------- 检测 --------------------

def _table_row_count(table_name: str) -> int:
    """安全获取表行数，表不存在返回 0。"""
    try:
        with engine.connect() as conn:
            return conn.execute(text(f"SELECT COUNT(*) FROM {table_name}")).scalar() or 0
    except Exception:
        return 0


def is_seed_needed() -> bool:
    """判断是否需要播种：daily_bars 表行数为 0 即视为空库。"""
    return _table_row_count("daily_bars") == 0


# -------------------- 导入 --------------------

def _seed_stocks(csv_path: Path) -> int:
    if not csv_path.exists():
        logger.warning("样本股票列表不存在：%s", csv_path)
        return 0
    n = 0
    with csv_path.open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            ts = (row.get("TS代码") or "").strip()
            symbol = (row.get("股票代码") or "").strip()
            if not ts:
                ts = _to_ts_code(symbol) if symbol else None
            if not ts:
                continue
            rows.append({
                "ts_code": ts,
                "symbol": symbol or ts.split(".")[0],
                "name": (row.get("股票名称") or "").strip() or ts,
                "fullname": (row.get("股票全称") or "").strip() or None,
                "enname": (row.get("英文全称") or "").strip() or None,
                "pinyin": (row.get("拼音缩写") or "").strip() or None,
                "area": (row.get("地域") or "").strip() or None,
                "industry": (row.get("所属行业") or "").strip() or None,
                "market_type": (row.get("市场类型") or "").strip() or None,
                "exchange": (row.get("交易所代码") or "").strip() or None,
                "market": "A",
                "pool": "all_a",
                "list_date": _norm_date(row.get("上市日期")),
                "is_delisted": 0,
                "actual_controller": (row.get("实控人名称") or "").strip() or None,
                "controller_type": (row.get("实控人企业性质") or "").strip() or None,
                "list_status": "L",
                "updated_at": datetime.utcnow().isoformat(),
            })
        if not rows:
            return 0
        with engine.begin() as conn:
            for r in rows:
                conn.execute(text("""
                    INSERT INTO stocks
                      (ts_code, symbol, name, fullname, enname, pinyin, area, industry,
                       market_type, exchange, market, pool, list_date, is_delisted,
                       actual_controller, controller_type, list_status, updated_at)
                    VALUES (:ts_code, :symbol, :name, :fullname, :enname, :pinyin, :area, :industry,
                       :market_type, :exchange, :market, :pool, :list_date, :is_delisted,
                       :actual_controller, :controller_type, :list_status, :updated_at)
                    ON CONFLICT(ts_code) DO UPDATE SET
                      symbol=excluded.symbol, name=excluded.name,
                      industry=COALESCE(excluded.industry, stocks.industry),
                      list_date=COALESCE(excluded.list_date, stocks.list_date),
                      updated_at=excluded.updated_at
                """), r)
                n += 1
    return n


def _seed_calendar(csv_path: Path) -> int:
    if not csv_path.exists():
        logger.warning("样本交易日历不存在：%s", csv_path)
        return 0
    rows = []
    with csv_path.open("r", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ex = (r.get("交易所") or "").strip()
            d = _norm_date(r.get("日期"))
            if not ex or not d:
                continue
            is_open = 1 if (r.get("是否交易") or "").strip() == "交易" else 0
            pre = _norm_date(r.get("上一个交易日"))
            rows.append({"ex": ex, "d": d, "is_open": is_open, "pre": pre})
    if not rows:
        return 0
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO trade_calendar(exchange, cal_date, is_open, pretrade_date)
            VALUES (:ex, :d, :is_open, :pre)
            ON CONFLICT(exchange, cal_date) DO UPDATE SET
              is_open=excluded.is_open, pretrade_date=excluded.pretrade_date
        """), rows)
    return len(rows)


def _seed_bars(csv_path: Path) -> int:
    """导入样本日线（前复权）。

    CSV 表头：ts_code, 日期, 开盘, 收盘, 最高, 最低, 涨跌额, 涨跌幅, 振幅, 换手率, 成交量, 成交额
    """
    if not csv_path.exists():
        logger.warning("样本日线不存在：%s", csv_path)
        return 0
    rows = []
    with csv_path.open("r", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ts = (r.get("ts_code") or "").strip()
            d = _norm_date(r.get("日期"))
            if not ts or not d:
                continue
            rows.append({
                "ts_code": ts, "trade_date": d, "adj_type": "qfq",
                "open": _safe_float(r.get("开盘")),
                "high": _safe_float(r.get("最高")),
                "low": _safe_float(r.get("最低")),
                "close": _safe_float(r.get("收盘")),
                "pre_close": None,
                "change": _safe_float(r.get("涨跌额")),
                "pct_chg": _safe_float(r.get("涨跌幅")),
                "amplitude": _safe_float(r.get("振幅")),
                "turnover_rate": _safe_float(r.get("换手率")),
                "vol": _safe_float(r.get("成交量")),
                "amount": _safe_float(r.get("成交额")),
            })
    if not rows:
        return 0

    # 分批插入（每批 2000 行）
    BATCH = 2000
    total = 0
    with engine.begin() as conn:
        for i in range(0, len(rows), BATCH):
            batch = rows[i:i + BATCH]
            conn.execute(text("""
                INSERT INTO daily_bars
                  (ts_code, trade_date, adj_type, open, high, low, close, pre_close,
                   change, pct_chg, amplitude, turnover_rate, vol, amount)
                VALUES (:ts_code, :trade_date, :adj_type, :open, :high, :low, :close, :pre_close,
                   :change, :pct_chg, :amplitude, :turnover_rate, :vol, :amount)
                ON CONFLICT(ts_code, trade_date, adj_type) DO UPDATE SET
                  open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close,
                  change=excluded.change, pct_chg=excluded.pct_chg,
                  amplitude=excluded.amplitude, turnover_rate=excluded.turnover_rate,
                  vol=excluded.vol, amount=excluded.amount
            """), batch)
            total += len(batch)
    return total


# -------------------- 入口 --------------------

def seed_if_empty() -> None:
    """若数据库为空，自动加载 `data/sample/` 下的样本数据。"""
    if not is_seed_needed():
        logger.info("数据库已有数据，跳过样本播种")
        return

    if not SAMPLE_DIR.exists():
        logger.info("data/sample/ 不存在（未内置样本），跳过自动播种")
        return

    logger.info("🌱 检测到空数据库，开始加载内置样本数据 (data/sample/)...")
    t0 = datetime.utcnow()

    n_stocks = _seed_stocks(SAMPLE_DIR / "sample_stocks.csv")
    n_cal = _seed_calendar(SAMPLE_DIR / "sample_calendar.csv")
    n_bars = _seed_bars(SAMPLE_DIR / "sample_daily_qfq.csv")

    # 构建索引
    with engine.begin() as conn:
        try:
            conn.execute(text("ANALYZE"))
        except Exception:
            pass

    elapsed = (datetime.utcnow() - t0).total_seconds()
    logger.info(
        "✅ 样本数据加载完成：%d 只股票 / %d 个交易日 / %d 条日线（用时 %.1fs）",
        n_stocks, n_cal, n_bars, elapsed,
    )
    logger.info(
        "   样本覆盖 40 只 A 股标的（2020 至今，前复权），"
        "可直接体验选股/回测/K 线。完整数据请邮件 854505315@qq.com 申请。"
    )
