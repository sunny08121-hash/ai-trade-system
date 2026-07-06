"""选股 SQL 构建器（方言中性：sqlite / doris）。

返回 (select_sql, count_sql, params)。

方言差异处理：
- 参数占位符：sqlite=':name'（SQLAlchemy）；doris='%s' 或 '%(name)s'（mysql.connector）
  本模块统一用 ':name' 命名占位符；DorisStore 内部转 %(name)s。
- 上市天数：
    sqlite: julianday('now') - julianday(list_date)
    doris : DATEDIFF(NOW(), list_date)
- 布尔常量：sqlite 0/1（已用整数），doris 也接受 0/1 → 一致。
- NULLS LAST：doris 默认 NULL 排在最后（DESC）/最前（ASC），与 sqlite 不同；统一在排序里包 CASE 处理。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple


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


def _normalize_date(d: Optional[str]) -> Optional[str]:
    if not d:
        return None
    s = str(d).replace("-", "").replace("/", "")[:8]
    if len(s) != 8:
        return None
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"


def build_screen_sql(filters: Dict[str, Any], dialect: str = "sqlite") -> Tuple[str, str, Dict[str, Any]]:
    f = filters or {}
    where: List[str] = ["s.market = 'A'"]
    params: Dict[str, Any] = {}
    join_range = False

    # ---------- 上市天数函数（方言区分） ----------
    if dialect == "doris":
        list_age_expr = "DATEDIFF(NOW(), s.list_date)"
    else:
        list_age_expr = "julianday('now') - julianday(s.list_date)"

    # ---------- 基础维度 ----------
    if f.get("keyword"):
        where.append(
            "(LOWER(s.ts_code) LIKE :kw OR LOWER(s.name) LIKE :kw "
            "OR LOWER(s.pinyin) LIKE :kw OR LOWER(s.fullname) LIKE :kw)"
        )
        params["kw"] = f"%{str(f['keyword']).strip().lower()}%"

    for col in ("industry", "area", "market_type", "exchange", "controller_type"):
        if f.get(col):
            where.append(f"s.{col} = :{col}")
            params[col] = f[col]
        if f.get(f"{col}_in") and isinstance(f[f"{col}_in"], list):
            placeholders = ",".join(f":{col}_{i}" for i in range(len(f[f"{col}_in"])))
            where.append(f"s.{col} IN ({placeholders})")
            for i, v in enumerate(f[f"{col}_in"]):
                params[f"{col}_{i}"] = v

    if f.get("is_delisted") is not None:
        where.append("COALESCE(s.is_delisted,0) = :is_delisted")
        params["is_delisted"] = 1 if f["is_delisted"] else 0
    else:
        where.append("COALESCE(s.is_delisted,0) = 0")

    if f.get("pool") and f["pool"] not in ("all", "all_a"):
        # 静态池（pools.py 里定义的，如 a_large_cap / a_tech_etf）→ 拿出 ts_codes 数组过滤
        # 数据库标签池（hs300 / zz500 / sz50 / all_a）→ 直接用 s.pool 字段
        try:
            from app.data import pools as _pool_mod
            static_pool = _pool_mod.POOLS.get(f["pool"])
        except Exception:
            static_pool = None
        if static_pool:
            codes = [it["ts_code"] for it in static_pool["items"] if it.get("market") == "A"]
            if codes:
                placeholders = ",".join(f":pool_code_{i}" for i in range(len(codes)))
                where.append(f"s.ts_code IN ({placeholders})")
                for i, v in enumerate(codes):
                    params[f"pool_code_{i}"] = v
        else:
            where.append("s.pool = :pool")
            params["pool"] = f["pool"]

    if f.get("ts_codes") and isinstance(f["ts_codes"], list):
        placeholders = ",".join(f":code_{i}" for i in range(len(f["ts_codes"])))
        where.append(f"s.ts_code IN ({placeholders})")
        for i, v in enumerate(f["ts_codes"]):
            params[f"code_{i}"] = v

    if f.get("list_age_min") is not None:
        where.append(f"{list_age_expr} >= :age_min")
        params["age_min"] = int(f["list_age_min"])
    if f.get("list_age_max") is not None:
        where.append(f"{list_age_expr} <= :age_max")
        params["age_max"] = int(f["list_age_max"])

    # ---------- snapshot ----------
    snap_filters = {
        "pe_lt": "snap.pe < :pe_lt AND snap.pe > 0",
        "pe_gt": "snap.pe > :pe_gt",
        "pb_lt": "snap.pb < :pb_lt AND snap.pb > 0",
        "pb_gt": "snap.pb > :pb_gt",
        "total_mv_gt": "snap.total_mv > :total_mv_gt",
        "total_mv_lt": "snap.total_mv < :total_mv_lt AND snap.total_mv > 0",
        "circ_mv_gt": "snap.circ_mv > :circ_mv_gt",
        "circ_mv_lt": "snap.circ_mv < :circ_mv_lt AND snap.circ_mv > 0",
        "close_gt": "snap.close > :close_gt",
        "close_lt": "snap.close < :close_lt AND snap.close > 0",
        "today_pct_gt": "snap.pct_chg > :today_pct_gt",
        "today_pct_lt": "snap.pct_chg < :today_pct_lt",
        "today_turnover_gt": "snap.turnover_rate > :today_turnover_gt",
    }
    for k, clause in snap_filters.items():
        if f.get(k) is not None:
            where.append(clause)
            params[k] = float(f[k])

    # ---------- factors ----------
    factor_date = _normalize_date(f.get("factor_date"))

    for fld in FACTOR_FIELDS:
        v_lt = f.get(f"{fld}_lt")
        v_gt = f.get(f"{fld}_gt")
        if v_lt is not None:
            where.append(f"fac.{fld} < :{fld}_lt")
            params[f"{fld}_lt"] = float(v_lt)
        if v_gt is not None:
            where.append(f"fac.{fld} > :{fld}_gt")
            params[f"{fld}_gt"] = float(v_gt)

    if f.get("consec_up_min") is not None:
        where.append("fac.consec_up >= :consec_up_min")
        params["consec_up_min"] = int(f["consec_up_min"])
    if f.get("consec_down_min") is not None:
        where.append("fac.consec_down >= :consec_down_min")
        params["consec_down_min"] = int(f["consec_down_min"])

    for b in BOOL_FACTORS:
        v = f.get(b)
        if v is not None:
            where.append(f"fac.{b} = :{b}")
            params[b] = 1 if v else 0

    # ---------- 区间 ----------
    date_start = _normalize_date(f.get("date_start"))
    date_end = _normalize_date(f.get("date_end"))
    if date_start and date_end:
        join_range = True
        params["d0"] = date_start
        params["d1"] = date_end
        if f.get("range_pct_lt") is not None:
            where.append("rng.range_pct < :range_pct_lt")
            params["range_pct_lt"] = float(f["range_pct_lt"]) * 100
        if f.get("range_pct_gt") is not None:
            where.append("rng.range_pct > :range_pct_gt")
            params["range_pct_gt"] = float(f["range_pct_gt"]) * 100
        if f.get("range_drawdown_lt") is not None:
            where.append("rng.range_dd < :range_dd_lt")
            params["range_dd_lt"] = float(f["range_drawdown_lt"]) * 100
        if f.get("range_amplitude_avg_gt") is not None:
            where.append("rng.range_amp_avg > :range_amp_avg_gt")
            params["range_amp_avg_gt"] = float(f["range_amplitude_avg_gt"])

    # ---------- 行业相对分位 ----------
    industry_pct_filters: List[Tuple[str, str, float, str, str]] = []
    if f.get("pe_industry_pct_lt") is not None:
        industry_pct_filters.append(("pe_pct", "<", float(f["pe_industry_pct_lt"]), "snap.pe", "s.industry"))
    if f.get("ret_5d_industry_pct_gt") is not None:
        industry_pct_filters.append(("ret5_pct", ">", float(f["ret_5d_industry_pct_gt"]), "fac.ret_5d", "s.industry"))

    # ---------- JOIN 拼装 ----------
    join_sql = ""
    if factor_date:
        join_sql += " LEFT JOIN daily_factors fac ON fac.ts_code=s.ts_code AND fac.trade_date=:fdate"
        params["fdate"] = factor_date
    else:
        # 取最新一天（注意：Doris 同样支持子查询关联）
        join_sql += (
            " LEFT JOIN daily_factors fac ON fac.ts_code=s.ts_code"
            " AND fac.trade_date=(SELECT MAX(trade_date) FROM daily_factors f2 WHERE f2.ts_code=s.ts_code)"
        )
    join_sql += " LEFT JOIN stock_snapshots snap ON snap.ts_code=s.ts_code"

    if join_range:
        # 区间子查询：Doris 也完整支持窗口函数与 CTE
        join_sql += """
        LEFT JOIN (
          SELECT ts_code,
            MAX(CASE WHEN rn_a=1 THEN close END) AS first_close,
            MAX(CASE WHEN rn_d=1 THEN close END) AS last_close,
            MAX(peak) AS peak, MIN(trough) AS trough,
            MAX(amp_avg) AS range_amp_avg,
            (MAX(CASE WHEN rn_d=1 THEN close END)/NULLIF(MAX(CASE WHEN rn_a=1 THEN close END),0)-1)*100 AS range_pct,
            (MAX(CASE WHEN rn_d=1 THEN close END)/NULLIF(MAX(peak),0)-1)*100 AS range_dd
          FROM (
            SELECT ts_code, trade_date, close, amplitude,
              ROW_NUMBER() OVER (PARTITION BY ts_code ORDER BY trade_date ASC)  AS rn_a,
              ROW_NUMBER() OVER (PARTITION BY ts_code ORDER BY trade_date DESC) AS rn_d,
              MAX(close) OVER (PARTITION BY ts_code) AS peak,
              MIN(close) OVER (PARTITION BY ts_code) AS trough,
              AVG(amplitude) OVER (PARTITION BY ts_code) AS amp_avg
            FROM daily_bars
            WHERE adj_type='qfq' AND trade_date>=:d0 AND trade_date<=:d1
          ) t
          GROUP BY ts_code
        ) rng ON rng.ts_code=s.ts_code
        """

    # 行业分位 CTE
    cte_sql = ""
    industry_select = ""
    industry_join = ""
    if industry_pct_filters:
        for label, op, threshold, expr, partition in industry_pct_filters:
            cte_sql += f"""
            ,{label}_cte AS (
              SELECT s.ts_code,
                PERCENT_RANK() OVER (PARTITION BY {partition} ORDER BY {expr}) AS pct
              FROM stocks s
              LEFT JOIN stock_snapshots snap ON snap.ts_code=s.ts_code
              LEFT JOIN daily_factors fac ON fac.ts_code=s.ts_code
                AND fac.trade_date=(SELECT MAX(trade_date) FROM daily_factors f2 WHERE f2.ts_code=s.ts_code)
              WHERE s.market='A' AND COALESCE(s.is_delisted,0)=0 AND ({expr}) IS NOT NULL
            )"""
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

    # NULLS 处理：用 CASE WHEN 把 NULL 始终排在最后，跨方言兼容
    null_handling = f"CASE WHEN {order_col} IS NULL THEN 1 ELSE 0 END, "

    limit = max(1, min(int(f.get("limit", 50)), 500))
    offset = max(0, int(f.get("offset", 0)))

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

    sql = f"""
    WITH _empty AS (SELECT 1) {cte_sql}
    SELECT {select_cols}{range_cols}{industry_select}
    FROM stocks s
    {join_sql}
    {industry_join}
    WHERE {where_sql}
    ORDER BY {null_handling}{order_col} {order_dir}, s.ts_code ASC
    LIMIT {limit} OFFSET {offset}
    """
    count_sql = f"""
    WITH _empty AS (SELECT 1) {cte_sql}
    SELECT COUNT(*) FROM stocks s {join_sql} {industry_join} WHERE {where_sql}
    """
    return sql, count_sql, params
