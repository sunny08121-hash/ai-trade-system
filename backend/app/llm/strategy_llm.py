"""LLM 增强版策略解析：支持复杂自然语言。"""
from __future__ import annotations

import re
from typing import List, Optional

from app.llm.client import chat_json
from app.schemas import StrategyRule

SYSTEM = """你是量化策略解析助手。把用户的自然语言策略描述转换为严格 JSON。

输出 JSON Schema：
{
  "type": "ma_cross | rsi | macd | boll | breakout | buy_hold | grid | swing | turtle | dca",
  "params": { ... },
  "description": "..."
}

各策略参数说明（⚠️ 所有"百分比/比例"参数必须是小数：10% 必须写 0.10。但 RSI 阈值是 0~100 的整数指标值，不是百分比！）：
- ma_cross  : { "short": int, "long": int } 默认 5, 20
- rsi       : { "period": int, "oversold": float, "overbought": float }
              ⚠️ oversold/overbought 是 0~100 的 RSI 指标值，不是百分比！
              典型值：oversold=30, overbought=70；保守一些：oversold=20, overbought=80
- macd      : { "fast": 12, "slow": 26, "signal": 9 }
- boll      : { "period": int, "std": float } 默认 20, 2
- breakout  : { "period": int } 默认 20
- buy_hold  : {}
- grid      : { "lower_pct": float, "upper_pct": float, "grids": int }（小数）
- swing     : { "drawdown": float, "rebound": float }（小数）默认 0.10, 0.05
- turtle    : { "in_period": int, "out_period": int } 默认 20, 10
- dca       : { "interval_days": int, "amount_per_buy": float } 默认 20, 1000

📋 网格示例：
  "±10% 10 格"  → {"lower_pct": -0.10, "upper_pct":  0.10, "grids": 10}
  "±25% 20 格"  → {"lower_pct": -0.25, "upper_pct":  0.25, "grids": 20}

📋 RSI 示例：
  "RSI 14 低于 30 买入高于 70 卖出"  → {"period": 14, "oversold": 30, "overbought": 70}
  "RSI 21 低于 25 买入高于 75 卖出"  → {"period": 21, "oversold": 25, "overbought": 75}

只输出 JSON，不要解释，不要 markdown 代码块。"""


# 提取自然语言中所有百分比，如 "±25%" → [25.0], "上跌15%上涨20%" → [15.0, 20.0]
_PCT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def _extract_pcts(text: str) -> List[float]:
    return [float(m) for m in _PCT_RE.findall(text or "")]


def _to_decimal_safe(v) -> Optional[float]:
    """把 LLM 输出强转为小数：abs > 1 视为百分制 ÷ 100。"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if abs(f) > 1:
        f = f / 100.0
    return f


def _normalize_params(rule_type: str, params: dict, raw_text: str) -> dict:
    """归一化：对 grid/swing 的百分比参数做强校准，必要时用原文中的百分比覆盖 LLM 错值。"""
    p = dict(params or {})
    pcts_in_text = _extract_pcts(raw_text)
    # 文本中第一个百分数（用于 ±N% 场景）
    first_pct = pcts_in_text[0] / 100.0 if pcts_in_text else None

    if rule_type == "grid":
        # 先用通用归一化
        for key in ("lower_pct", "upper_pct"):
            if key in p:
                d = _to_decimal_safe(p[key])
                if d is not None:
                    p[key] = d
        # 健全性检查：如果原文有百分数，但 LLM 给出的值与原文偏差很大，用原文覆盖
        if first_pct is not None and "lower_pct" in p and "upper_pct" in p:
            try:
                lo = float(p["lower_pct"]); up = float(p["upper_pct"])
                # LLM 的绝对值与原文百分数偏差超过 3 倍 → 用原文覆盖
                if pcts_in_text and len(pcts_in_text) >= 1:
                    target_low = -pcts_in_text[0] / 100.0
                    target_up = pcts_in_text[1] / 100.0 if len(pcts_in_text) >= 2 else pcts_in_text[0] / 100.0
                    if abs(abs(lo) - abs(target_low)) > abs(target_low) * 0.5:
                        p["lower_pct"] = target_low
                        p["upper_pct"] = target_up
                # lower_pct 必须是负数
                if float(p["lower_pct"]) > 0:
                    p["lower_pct"] = -float(p["lower_pct"])
                # 保证 lower < upper
                if float(p["lower_pct"]) > float(p["upper_pct"]):
                    p["lower_pct"], p["upper_pct"] = p["upper_pct"], p["lower_pct"]
            except (TypeError, ValueError):
                pass
    elif rule_type == "swing":
        for key in ("drawdown", "rebound"):
            if key in p:
                d = _to_decimal_safe(p[key])
                if d is not None:
                    p[key] = abs(d)  # 总为正
    elif rule_type == "rsi":
        # RSI 阈值范围 0~100，如果 LLM 输出了 0.3 这种小数，自动 ×100
        for key in ("oversold", "overbought"):
            if key in p:
                try:
                    f = float(p[key])
                    if 0 < f < 1:
                        p[key] = f * 100
                except (TypeError, ValueError):
                    pass
    return p


def parse_via_llm(description: str) -> StrategyRule:
    if not description.strip():
        raise ValueError("策略描述不能为空")
    obj = chat_json(SYSTEM, f"自然语言策略：{description}")
    rule_type = obj.get("type", "buy_hold")
    params = _normalize_params(rule_type, obj.get("params", {}), description)
    return StrategyRule(
        type=rule_type,
        params=params,
        description=obj.get("description", description),
    )


# === 多策略 LLM 解析 ===
SYSTEM_MULTI = """你是量化策略解析助手。把用户的自然语言描述（可能含多个策略，常见分隔："策略1：xxx 策略2：yyy"、"1) ... 2) ..."、"\\n"、"，"、"、"、"和"等）转换为严格 JSON 数组。

输出 JSON Schema：
{
  "rules": [
    { "type": "ma_cross|rsi|macd|boll|breakout|buy_hold|grid|swing|turtle|dca|kdj|cci|wr|momentum|new_high|atr_trailing|stop_loss|volume_breakout|obv|ma_arrange|ma_pullback|macd_zero|boll_breakout|dca_smart|vol_quiet_break",
      "params": { ... },
      "name": "简短中文名（可省略）",
      "description": "原文片段或简述"
    },
    ...
  ]
}

各策略参数说明（⚠️ 所有"百分比/比例"参数必须是小数：10% 必须写 0.10。但 RSI/KDJ/CCI 阈值是指标原始值，不要 ÷100！）：
- ma_cross  : { "short": int, "long": int } 默认 5, 20
- rsi       : { "period": int, "oversold": float, "overbought": float } oversold/overbought 取 0~100 的值
- macd      : { "fast": 12, "slow": 26, "signal": 9 }
- kdj       : { "n": 9, "m1": 3, "m2": 3, "buy": 20, "sell": 80 }
- cci       : { "period": 20, "buy": -100, "sell": 100 }
- boll      : { "period": int, "std": float } 默认 20, 2
- breakout  : { "period": int } 默认 20
- buy_hold  : {}
- grid      : { "lower_pct": float, "upper_pct": float, "grids": int }（小数）
- swing     : { "drawdown": float, "rebound": float }（小数）默认 0.10, 0.05
- turtle    : { "in_period": int, "out_period": int } 默认 20, 10
- dca       : { "interval_days": int, "amount_per_buy": float } 默认 20, 1000
- momentum  : { "period": 20, "buy_pct": 0.05, "sell_pct": -0.05 }（小数）
- new_high  : { "period": 250, "exit_pct": -0.07 }（小数）
- atr_trailing : { "atr_period": 14, "atr_mult": 3.0, "entry_short": 5, "entry_long": 20 }
- stop_loss : { "entry_short": 5, "entry_long": 20, "stop_loss": -0.05, "take_profit": 0.15 }（小数）

📋 多策略示例：
"策略1：双均线 5/20；策略2：RSI 14 30/70；策略3：MACD 12/26/9"
→ {"rules": [
  {"type":"ma_cross","params":{"short":5,"long":20},"name":"双均线 5/20"},
  {"type":"rsi","params":{"period":14,"oversold":30,"overbought":70},"name":"RSI 14"},
  {"type":"macd","params":{"fast":12,"slow":26,"signal":9},"name":"MACD"}
]}

如果只描述了一个策略，也要返回 rules 数组（长度为 1）。
只输出 JSON，不要解释，不要 markdown 代码块。"""


def parse_multi_via_llm(description: str) -> List[StrategyRule]:
    """支持多策略：LLM 返回 rules 数组。

    回退：当 LLM 输出是单策略 dict（没有 rules 字段）时，自动包装成 [rule]。
    """
    if not description.strip():
        raise ValueError("策略描述不能为空")
    obj = chat_json(SYSTEM_MULTI, f"自然语言策略：{description}")
    rules_raw = obj.get("rules")
    if not rules_raw or not isinstance(rules_raw, list):
        # 兜底：当作单策略
        if obj.get("type"):
            rules_raw = [obj]
        else:
            raise ValueError("LLM 未返回有效 rules 数组")

    out: List[StrategyRule] = []
    for r in rules_raw:
        if not isinstance(r, dict):
            continue
        rule_type = r.get("type", "buy_hold")
        params = _normalize_params(rule_type, r.get("params", {}), description)
        desc = r.get("description") or r.get("name") or rule_type
        out.append(StrategyRule(type=rule_type, params=params, description=desc))
    if not out:
        raise ValueError("LLM 解析后未得到任何有效策略")
    return out
