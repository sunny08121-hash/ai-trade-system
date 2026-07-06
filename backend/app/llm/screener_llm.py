"""LLM 解析自然语言 → 选股条件 JSON。"""
from __future__ import annotations

from datetime import datetime

from app.llm.client import chat_json


def _build_system() -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    return f"""你是 A 股智能选股助手。把用户描述转换为严格 JSON 选股条件。

⏰ 今天是 {today}。当用户提到"4月30日"等没有年份的相对日期时，默认指今年（{today[:4]} 年）。

可用字段（任选其中若干）：

【基本面】
- pe_lt / pe_gt          市盈率(动态) 上下限
- pb_lt / pb_gt          市净率 上下限
- total_mv_gt / total_mv_lt   总市值（亿）上下限

【近期行情，相对今天】
- recent_window          近 N 日窗口（默认 5）
- recent_pct_lt          近 N 日累计涨跌幅 < x（小数，如 -0.05 表示跌 5%）
- recent_drawdown_lt    近 N 日最大回撤 < x（负值）
- consecutive_down_days  连续下跌天数 ≥ N
- consecutive_up_days    连续上涨天数 ≥ N

【任意区间】当用户给出明确日期（如"4月30日到5月12日"）时优先使用：
- date_start             区间起始日期，YYYYMMDD 或 YYYY-MM-DD
- date_end               区间结束日期
- range_pct_lt           区间累计涨跌幅 < x（小数，如 -0.05）
- range_pct_gt           区间累计涨跌幅 > x
- range_drawdown_lt      区间从最高点回撤 < x（负值）

⚠️ 重要：如果用户已经给出了 date_start/date_end，**不要**再加 consecutive_down_days 和 recent_pct_lt 等"近 N 日"字段
（避免把同一意图重复表达）。用 range_pct_lt 表示"区间下跌"即可。

【其他】
- pool                   股票池：all_a (默认全 A 股) / hs300 / zz500 / sz50 / a_large_cap / hk_large_cap / a_tech_etf 等
- limit                  返回前几只（默认 20）
- order_by               排序：pe / pb / total_mv / recent_pct / drawdown / range_pct / range_drawdown
- order_desc             true/false（默认 false 升序）

输出 JSON Schema：
{{
  "filters": {{ ... }},
  "human_summary": "..."
}}

只输出 JSON。"""


def parse_screener(description: str) -> dict:
    obj = chat_json(_build_system(), f"用户描述：{description}")
    valid_pools = {
        "all_a", "a_large_cap", "broad_etf", "a_tech_etf", "a_newenergy_etf",
        "a_consumer_etf", "a_medical_etf", "a_finance_etf",
        "hk_etf", "hk_large_cap",
        "a_defense_etf", "a_resource_etf", "a_media_etf",
        "hs300", "zz500", "sz50",
    }
    filters = obj.get("filters") or {}
    if filters.get("pool") and filters["pool"] not in valid_pools:
        filters["pool"] = "all_a"
    if not filters.get("pool"):
        filters["pool"] = "all_a"

    # 性能保护：如果有 date_start/end，移除 consecutive_*（避免 5800 只逐只查）
    if filters.get("date_start") and filters.get("date_end"):
        filters.pop("consecutive_down_days", None)
        filters.pop("consecutive_up_days", None)
        filters.pop("recent_pct_lt", None)
        filters.pop("recent_drawdown_lt", None)

    obj["filters"] = filters
    return obj
