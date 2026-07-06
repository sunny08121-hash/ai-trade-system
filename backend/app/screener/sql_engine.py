"""V0.5 SQL 选股引擎：毫秒级。

核心思路：
- 把所有筛选逻辑下沉到一条 SQL（JOIN stocks + stock_snapshots + daily_factors）
- 利用预计算因子表 + 索引，避免 Python 循环 5800 次
- 不再走外网（数据全部来自本地）

支持的过滤维度（远比旧版丰富）：
  【基础筛选】
    - keyword / industry / area / market_type / exchange / controller_type
    - is_delisted / pool / ts_codes（白名单）
    - list_age_min / list_age_max（上市天数 = 今天 - list_date）

  【实时快照】(stock_snapshots)
    - pe_lt / pe_gt / pe_in_range
    - pb_lt / pb_gt
    - total_mv_gt / total_mv_lt / circ_mv_gt / circ_mv_lt
    - close_gt / close_lt（股价范围）
    - today_pct_lt / today_pct_gt / today_turnover_gt

  【因子（任意交易日）】(daily_factors，需要指定 trade_date 或默认最新)
    - factor_date（默认 None → 取每只标的最新一天）
    - ret_5d_lt / ret_5d_gt（同样支持 ret_10d / 20d / 60d / 120d / 250d）
    - drawdown_60d_lt / drawdown_250d_lt
    - pct_from_low_250d_gt
    - vol_ratio_20d_gt / amount_gt（成交额，元）
    - volatility_20d_gt / volatility_20d_lt
    - consec_up_min / consec_down_min
    - above_ma20 / above_ma60 / golden_cross_ma5_20（布尔）
    - new_high_60d / new_high_250d / new_low_60d / new_low_250d

  【任意区间统计】date_start + date_end
    - range_pct_lt / range_pct_gt
    - range_drawdown_lt
    - range_amplitude_avg_gt（区间日均振幅）

  【行业内相对值】（高级筛选）
    - pe_industry_pct_lt（行业 PE 分位低于 X，如 0.2 = 行业最便宜 20%）
    - ret_5d_industry_pct_gt（行业内 5 日涨幅前 X%）

  【排序 / 分页】
    - order_by, order_desc, limit, offset
"""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def _normalize_date(d: Optional[str]) -> Optional[str]:
    if not d:
        return None
    s = str(d).replace("-", "").replace("/", "")[:8]
    if len(s) != 8:
        return None
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"


# 字段映射：用户字段 → SQL 表达式
FACTOR_FIELDS = {
    "ret_5d", "ret_10d", "ret_20d", "ret_60d", "ret_120d", "ret_250d",
    "drawdown_60d", "drawdown_250d", "pct_from_low_250d",
    "vol_ratio_20d", "avg_amount_20d", "volatility_20d",
    "consec_up", "consec_down",
    "amount", "turnover_rate", "pct_chg", "amplitude",
}

BOOL_FACTORS = {
    "above_ma20", "above_ma60", "golden_cross_ma5_20",
    "new_high_60d", "new_low_60d", "new_high_250d", "new_low_250d",
}


def run_screen_sql(db: Session, filters: Dict[str, Any]) -> Dict[str, Any]:
    """执行选股，返回 {items, count, sql, took_ms}。"""
    t0 = time.time()
    f = filters or {}

    where: List[str] = ["s.market = 'A'"]
    params: Dict[str, Any] = {}
    join_factors = False
    join_snapshot = False
    join_range = False

    # ---------- 基础维度（stocks 表） ----------
    if f.get("keyword"):
        where.append(
            "(LOWER(s.ts_code) LIKE :kw OR LOWER(s.name) LIKE :kw "
            "OR LOWER(s.pinyin) LIKE :kw OR LOWER(s.fullname) LIKE :kw)"
        )
        params["kw"] = f"%{str(f['keyword']).strip().lower()}%"

    for col, key in [
        ("industry", "industry"),
        ("area", "area"),
        ("market_type", "market_type"),
        ("exchange", "exchange"),
        ("controller_type", "controller_type"),
    ]:
        if f.get(key):
            where.append(f"s.{col} = :{key}")
            params[key] = f[key]
        if f.get(f"{key}_in") and isinstance(f[f"{key}_in"], list):
            placeholders = ",".join(f":{key}_{i}" for i in range(len(f[f"{key}_in"])))
            where.append(f"s.{col} IN ({placeholders})")
            for i, v in enumerate(f[f"{key}_in"]):
                params[f"{key}_{i}"] = v

    if f.get("is_delisted") is not None:
        where.append("COALESCE(s.is_delisted,0) = :is_delisted")
        params["is_delisted"] = 1 if f["is_delisted"] else 0
    else:
        # 默认排除退市
        where.append("COALESCE(s.is_delisted,0) = 0")

    if f.get("pool") and f["pool"] not in ("all", "all_a"):
        where.append("s.pool = :pool")
        params["pool"] = f["pool"]

    if f.get("ts_codes") and isinstance(f["ts_codes"], list):
        placeholders = ",".join(f":code_{i}" for i in range(len(f["ts_codes"])))
        where.append(f"s.ts_code IN ({placeholders})")
        for i, v in enumerate(f["ts_codes"]):
            params[f"code_{i}"] = v

    # 上市天数（今天 - list_date）
    if f.get("list_age_min") is not None:
        where.append("julianday('now') - julianday(s.list_date) >= :age_min")
        params["age_min"] = int(f["list_age_min"])
    if f.get("list_age_max") is not None:
        where.append("julianday('now') - julianday(s.list_date) <= :age_max")
        params["age_max"] = int(f["list_age_max"])

    # ---------- 实时快照维度（stock_snapshots） ----------
    snap_filters = {
        "pe_lt": ("snap.pe < :pe_lt AND snap.pe > 0",),
        "pe_gt": ("snap.pe > :pe_gt",),
        "pb_lt": ("snap.pb < :pb_lt AND snap.pb > 0",),
        "pb_gt": ("snap.pb > :pb_gt",),
        "total_mv_gt": ("snap.total_mv > :total_mv_gt",),
        "total_mv_lt": ("snap.total_mv < :total_mv_lt AND snap.total_mv > 0",),
        "circ_mv_gt": ("snap.circ_mv > :circ_mv_gt",),
        "circ_mv_lt": ("snap.circ_mv < :circ_mv_lt AND snap.circ_mv > 0",),
        "close_gt": ("snap.close > :close_gt",),
        "close_lt": ("snap.close < :close_lt AND snap.close > 0",),
        "today_pct_gt": ("snap.pct_chg > :today_pct_gt",),
        "today_pct_lt": ("snap.pct_chg < :today_pct_lt",),
        "today_turnover_gt": ("snap.turnover_rate > :today_turnover_gt",),
    }
    for k, (clause,) in snap_filters.items():
        if f.get(k) is not None:
            where.append(clause)
            params[k] = float(f[k])
            join_snapshot = True

    # ---------- 因子维度 ----------
    factor_date = _normalize_date(f.get("factor_date"))

    for fld in FACTOR_FIELDS:
        v_lt = f.get(f"{fld}_lt")
        v_gt = f.get(f"{fld}_gt")
        if v_lt is not None:
            where.append(f"fac.{fld} < :{fld}_lt")
            params[f"{fld}_lt"] = float(v_lt)
            join_factors = True
        if v_gt is not None:
            where.append(f"fac.{fld} > :{fld}_gt")
            params[f"{fld}_gt"] = float(v_gt)
            join_factors = True

    # 别名：consec_up_min / consec_down_min（更直观）
    if f.get("consec_up_min") is not None:
        where.append("fac.consec_up >= :consec_up_min")
        params["consec_up_min"] = int(f["consec_up_min"])
        join_factors = True
    if f.get("consec_down_min") is not None:
        where.append("fac.consec_down >= :consec_down_min")
        params["consec_down_min"] = int(f["consec_down_min"])
        join_factors = True

    for b in BOOL_FACTORS:
        v = f.get(b)
        if v is not None:
            where.append(f"fac.{b} = :{b}")
            params[b] = 1 if v else 0
            join_factors = True

    # ---------- 区间统计 ----------
    date_start = _normalize_date(f.get("date_start"))
    date_end = _normalize_date(f.get("date_end"))
    if date_start and date_end:
        join_range = True
        params["d0"] = date_start
        params["d1"] = date_end

        if f.get("range_pct_lt") is not None:
            where.append("rng.range_pct < :range_pct_lt")
            params["range_pct_lt"] = float(f["range_pct_lt"]) * 100  # 入参小数 → 百分比
        if f.get("range_pct_gt") is not None:
            where.append("rng.range_pct > :range_pct_gt")
            params["range_pct_gt"] = float(f["range_pct_gt"]) * 100
        if f.get("range_drawdown_lt") is not None:
            where.append("rng.range_dd < :range_dd_lt")
            params["range_dd_lt"] = float(f["range_drawdown_lt"]) * 100
        if f.get("range_amplitude_avg_gt") is not None:
            where.append("rng.range_amp_avg > :range_amp_avg_gt")
            params["range_amp_avg_gt"] = float(f["range_amplitude_avg_gt"])

    # ---------- 行业相对分位（CTE） ----------
    industry_pct_filters = []
    if f.get("pe_industry_pct_lt") is not None:
        industry_pct_filters.append(("pe_pct", "<", float(f["pe_industry_pct_lt"]), "snap.pe", "s.industry"))
        join_snapshot = True
    if f.get("ret_5d_industry_pct_gt") is not None:
        industry_pct_filters.append(("ret5_pct", ">", float(f["ret_5d_industry_pct_gt"]), "fac.ret_5d", "s.industry"))
        join_factors = True

    # ---------- 拼 SQL ----------
    join_sql = ""
    # 默认总是 LEFT JOIN factors 和 snapshot（这样 SELECT 列总能引用到，性能也无影响）
    if factor_date:
        join_sql += " LEFT JOIN daily_factors fac ON fac.ts_code=s.ts_code AND fac.trade_date=:fdate"
        params["fdate"] = factor_date
    else:
        join_sql += (
            " LEFT JOIN daily_factors fac ON fac.ts_code=s.ts_code"
            " AND fac.trade_date=(SELECT MAX(trade_date) FROM daily_factors f2 WHERE f2.ts_code=s.ts_code)"
        )
    join_sql += " LEFT JOIN stock_snapshots snap ON snap.ts_code=s.ts_code"
    if join_range:
        # 子查询：每只标的的区间 first/last/peak/trough/avg_amp
        join_sql += """
        LEFT JOIN (
          WITH r AS (
            SELECT ts_code, trade_date, close, amplitude,
              ROW_NUMBER() OVER (PARTITION BY ts_code ORDER BY trade_date ASC)  AS rn_a,
              ROW_NUMBER() OVER (PARTITION BY ts_code ORDER BY trade_date DESC) AS rn_d,
              MAX(close) OVER (PARTITION BY ts_code) AS peak,
              MIN(close) OVER (PARTITION BY ts_code) AS trough,
              AVG(amplitude) OVER (PARTITION BY ts_code) AS amp_avg
            FROM daily_bars
            WHERE adj_type='qfq' AND trade_date>=:d0 AND trade_date<=:d1
          )
          SELECT ts_code,
            MAX(CASE WHEN rn_a=1 THEN close END) AS first_close,
            MAX(CASE WHEN rn_d=1 THEN close END) AS last_close,
            MAX(peak) AS peak, MIN(trough) AS trough,
            MAX(amp_avg) AS range_amp_avg,
            (MAX(CASE WHEN rn_d=1 THEN close END)/NULLIF(MAX(CASE WHEN rn_a=1 THEN close END),0)-1)*100 AS range_pct,
            (MAX(CASE WHEN rn_d=1 THEN close END)/NULLIF(MAX(peak),0)-1)*100 AS range_dd
          FROM r GROUP BY ts_code
        ) rng ON rng.ts_code=s.ts_code
        """

    select_cols = """
        s.ts_code, s.name, s.industry, s.area, s.market_type, s.exchange,
        s.list_date, s.controller_type, s.is_delisted,
        snap.pe, snap.pb, snap.total_mv, snap.circ_mv,
        snap.close, snap.pct_chg AS today_pct, snap.turnover_rate AS today_turnover,
        fac.ret_5d, fac.ret_20d, fac.ret_60d, fac.ret_250d,
        fac.drawdown_60d, fac.drawdown_250d, fac.pct_from_low_250d,
        fac.vol_ratio_20d, fac.amount AS factor_amount, fac.volatility_20d,
        fac.consec_up, fac.consec_down,
        fac.above_ma20, fac.above_ma60, fac.new_high_60d, fac.new_high_250d,
        fac.golden_cross_ma5_20, fac.trade_date AS factor_date
    """

    range_cols = ", rng.range_pct, rng.range_dd, rng.range_amp_avg" if join_range else ""

    # 行业分位 CTE
    cte_sql = ""
    industry_select = ""
    industry_join = ""
    if industry_pct_filters:
        # 用 PERCENT_RANK 算每只标的在所属行业内的因子分位
        for label, op, threshold, expr, partition in industry_pct_filters:
            cte_sql_i = f"""
            ,{label}_cte AS (
              SELECT s.ts_code,
                PERCENT_RANK() OVER (PARTITION BY {partition} ORDER BY {expr}) AS pct
              FROM stocks s
              LEFT JOIN stock_snapshots snap ON snap.ts_code=s.ts_code
              LEFT JOIN daily_factors fac ON fac.ts_code=s.ts_code
                AND fac.trade_date=(SELECT MAX(trade_date) FROM daily_factors f2 WHERE f2.ts_code=s.ts_code)
              WHERE s.market='A' AND COALESCE(s.is_delisted,0)=0 AND ({expr}) IS NOT NULL
            )"""
            cte_sql += cte_sql_i
            industry_join += f" LEFT JOIN {label}_cte {label}_t ON {label}_t.ts_code=s.ts_code"
            industry_select += f", {label}_t.pct AS {label}"
            where.append(f"{label}_t.pct {op} :{label}_th")
            params[f"{label}_th"] = threshold

    where_sql = " AND ".join(where) if where else "1=1"

    # 排序
    order_by = f.get("order_by") or "s.ts_code"
    order_map = {
        "pe": "snap.pe", "pb": "snap.pb",
        "total_mv": "snap.total_mv", "circ_mv": "snap.circ_mv",
        "today_pct": "snap.pct_chg",
        "today_turnover": "snap.turnover_rate",
        "ret_5d": "fac.ret_5d", "ret_20d": "fac.ret_20d",
        "ret_60d": "fac.ret_60d", "ret_250d": "fac.ret_250d",
        "drawdown_60d": "fac.drawdown_60d",
        "drawdown_250d": "fac.drawdown_250d",
        "vol_ratio_20d": "fac.vol_ratio_20d",
        "amount": "fac.amount",
        "volatility_20d": "fac.volatility_20d",
        "consec_up": "fac.consec_up",
        "consec_down": "fac.consec_down",
        "list_date": "s.list_date",
        "range_pct": "rng.range_pct",
        "range_drawdown": "rng.range_dd",
    }
    order_col = order_map.get(order_by, "s.ts_code")
    order_dir = "DESC" if f.get("order_desc") else "ASC"
    null_last = " NULLS LAST" if order_dir == "DESC" else ""

    limit = max(1, min(int(f.get("limit", 50)), 500))
    offset = max(0, int(f.get("offset", 0)))

    sql = f"""
    WITH _empty AS (SELECT 1) {cte_sql}
    SELECT {select_cols}{range_cols}{industry_select}
    FROM stocks s
    {join_sql}
    {industry_join}
    WHERE {where_sql}
    ORDER BY {order_col} {order_dir}{null_last}, s.ts_code ASC
    LIMIT {limit} OFFSET {offset}
    """

    # 取总数（不带 limit）
    count_sql = f"""
    WITH _empty AS (SELECT 1) {cte_sql}
    SELECT COUNT(*) FROM stocks s {join_sql} {industry_join} WHERE {where_sql}
    """

    logger.debug(f"SCREEN SQL: {sql}")
    rows = db.execute(text(sql), params).mappings().all()
    total = db.execute(text(count_sql), params).scalar() or 0

    items = [dict(r) for r in rows]
    took_ms = int((time.time() - t0) * 1000)
    return {"items": items, "count": len(items), "total": total, "took_ms": took_ms}
