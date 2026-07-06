"""SQLite vs Doris 选股性能对比基准。

用相同的 11 个查询，对比两个后端的 took_ms。
SQLite 数据更全（2024-06 起），Doris 只有 2025-11 起；
但选股 SQL 默认会 JOIN 最新一天的 daily_factors，差异主要在因子表的扫描范围。
"""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.store.doris_store import DorisMarketStore  # noqa
from app.store.sqlite_store import SqliteMarketStore  # noqa


CASES: List[Dict[str, Any]] = [
    # 1) 简单 — 行业过滤
    {"name": "1. 行业=银行 + 限 30",
     "filters": {"industry": "银行", "limit": 30}},

    # 2) 简单 — 连跌天数
    {"name": "2. 连跌≥5 日（仅因子）",
     "filters": {"consec_down_min": 5, "limit": 30}},

    # 3) 中等 — 因子+排序
    {"name": "3. 60日跌幅≤-20% + 按 60日跌幅升序",
     "filters": {"ret_60d_lt": -20, "order_by": "ret_60d", "limit": 30}},

    # 4) 中等 — 多因子组合
    {"name": "4. 站上MA60 + 量比>1.5 + 60日新高",
     "filters": {"above_ma60": True, "vol_ratio_20d_gt": 1.5, "new_high_60d": True, "limit": 30}},

    # 5) 中等 — 5/20金叉
    {"name": "5. 5/20金叉 + 5日涨幅排序",
     "filters": {"golden_cross_ma5_20": True, "order_by": "ret_5d", "order_desc": True, "limit": 30}},

    # 6) 复杂 — 多维度过滤
    {"name": "6. 央企 + 民营 + 主板（地区+市场+实控人）",
     "filters": {"market_type": "主板", "controller_type": "中央企业", "limit": 30}},

    # 7) 复杂 — 区间统计（窗口子查询，最重的查询）
    {"name": "7. 任意区间下跌≥5%（2026-04 到 2026-05）",
     "filters": {"date_start": "20260401", "date_end": "20260512",
                 "range_pct_lt": -0.05, "limit": 30}},

    # 8) 复杂 — 区间下跌+连跌
    {"name": "8. 区间下跌≥5% + 当前连跌≥3",
     "filters": {"date_start": "20260401", "date_end": "20260512",
                 "range_pct_lt": -0.05, "consec_down_min": 3, "limit": 30}},

    # 9) 复杂 — 行业内分位
    {"name": "9. 行业内 PE 最低 20%（行业窗口分位）",
     "filters": {"pe_industry_pct_lt": 0.2, "limit": 30}},

    # 10) 复杂 — 多个范围+布尔+排序
    {"name": "10. 60日回撤<-20% + 站上MA20 + PB<2",
     "filters": {"drawdown_60d_lt": -20, "above_ma20": True, "pb_lt": 2,
                 "order_by": "drawdown_60d", "limit": 30}},

    # 11) 极端 — 不限 limit（命中量大）
    {"name": "11. 量比>1（全市场，limit=500）",
     "filters": {"vol_ratio_20d_gt": 1, "limit": 500}},
]


def bench_one(store, filters, runs: int = 5) -> Dict[str, Any]:
    times: List[int] = []
    last = None
    for i in range(runs + 1):  # 第一次 warm
        t0 = time.time()
        r = store.run_screen(filters)
        ms = int((time.time() - t0) * 1000)
        if i == 0:
            warm = ms
            last = r
            continue
        times.append(ms)
    return {
        "warm_ms": warm,
        "p50_ms": int(statistics.median(times)),
        "min_ms": min(times),
        "max_ms": max(times),
        "took_ms_avg": int(statistics.mean(times)),
        "total": last["total"],
        "count": last["count"],
    }


def main():
    sq = SqliteMarketStore()
    do = DorisMarketStore("127.0.0.1", 9030, 8030, "root", "", "trade_assistant")

    print("=" * 100)
    print(f"{'#':<3} {'场景':<48} {'SQLite warm':>11} {'p50':>6} {'min':>6} {'avg':>6} | {'Doris warm':>11} {'p50':>6} {'min':>6} {'avg':>6}  total")
    print("=" * 100)
    speedups = []
    for i, case in enumerate(CASES, 1):
        try:
            sr = bench_one(sq, case["filters"])
        except Exception as e:
            sr = {"warm_ms": -1, "p50_ms": -1, "min_ms": -1, "max_ms": -1, "took_ms_avg": -1, "total": 0, "count": 0, "error": str(e)}
        try:
            dr = bench_one(do, case["filters"])
        except Exception as e:
            dr = {"warm_ms": -1, "p50_ms": -1, "min_ms": -1, "max_ms": -1, "took_ms_avg": -1, "total": 0, "count": 0, "error": str(e)}

        if sr["p50_ms"] > 0 and dr["p50_ms"] > 0:
            speedup = sr["p50_ms"] / dr["p50_ms"]
            speedups.append(speedup)
            label = f"{speedup:.2f}x"
        else:
            label = "—"

        print(f"{i:<3} {case['name'][:46]:<48} "
              f"{sr['warm_ms']:>9}ms {sr['p50_ms']:>4}ms {sr['min_ms']:>4}ms {sr['took_ms_avg']:>4}ms "
              f"| {dr['warm_ms']:>9}ms {dr['p50_ms']:>4}ms {dr['min_ms']:>4}ms {dr['took_ms_avg']:>4}ms "
              f" SQLite-total={sr['total']} Doris-total={dr['total']}  {label}")
    if speedups:
        print(f"\n>>> 平均加速比（SQLite/Doris p50）: {statistics.mean(speedups):.2f}x")
        print(f">>> 最快加速: {max(speedups):.2f}x  最慢加速: {min(speedups):.2f}x")


if __name__ == "__main__":
    main()
