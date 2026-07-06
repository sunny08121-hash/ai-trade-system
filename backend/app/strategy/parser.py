"""自然语言 → 结构化策略 JSON。

不依赖 LLM，使用关键词规则即可识别常见策略：
- 双均线（金叉/死叉）
- RSI 超买超卖
- MACD 金叉/死叉
- 布林带触及上下轨
- 买入持有
"""
from __future__ import annotations

import re
from typing import Tuple

from app.schemas import StrategyRule


_NUM = re.compile(r"\d+\.?\d*")


def _extract_numbers(text: str) -> list[float]:
    return [float(x) for x in _NUM.findall(text)]


def parse(description: str) -> Tuple[bool, StrategyRule | None, str]:
    """解析自然语言策略。返回 (success, rule, message)。"""
    if not description or not description.strip():
        return False, None, "策略描述不能为空"

    text = description.strip()
    low = text.lower()
    nums = _extract_numbers(text)

    # ---- 1. 买入持有 ----
    if any(k in text for k in ["买入持有", "持有不动", "buy and hold", "一直持有"]):
        return True, StrategyRule(
            type="buy_hold",
            params={},
            description="买入并持有到回测结束",
        ), "OK"

    # ---- 2. 双均线（MA 金叉/死叉）----
    if any(k in text for k in ["均线", "MA", "ma", "金叉", "死叉", "上穿", "下穿"]) and "macd" not in low:
        # 找两个数字作为短/长周期；默认 5、20
        short = int(nums[0]) if len(nums) >= 1 else 5
        long_ = int(nums[1]) if len(nums) >= 2 else 20
        if short > long_:
            short, long_ = long_, short
        return True, StrategyRule(
            type="ma_cross",
            params={"short": short, "long": long_},
            description=f"{short}日均线上穿{long_}日均线买入，下穿卖出",
        ), "OK"

    # ---- 3. RSI ----
    if "rsi" in low or "相对强弱" in text:
        period = 14
        oversold = 30.0
        overbought = 70.0
        # 尝试识别参数：rsi(14)、超卖30、超买70
        # 取出至多三个数字
        if len(nums) >= 1:
            period = int(nums[0])
        if len(nums) >= 2:
            oversold = float(nums[1])
        if len(nums) >= 3:
            overbought = float(nums[2])
        if oversold > overbought:
            oversold, overbought = overbought, oversold
        return True, StrategyRule(
            type="rsi",
            params={"period": period, "oversold": oversold, "overbought": overbought},
            description=f"RSI({period}) 低于 {oversold} 买入，高于 {overbought} 卖出",
        ), "OK"

    # ---- 4. MACD ----
    if "macd" in low:
        return True, StrategyRule(
            type="macd",
            params={"fast": 12, "slow": 26, "signal": 9},
            description="MACD 金叉买入，死叉卖出（12/26/9）",
        ), "OK"

    # ---- 5. 布林带 ----
    if any(k in text for k in ["布林", "boll", "BOLL"]):
        period = int(nums[0]) if len(nums) >= 1 else 20
        std = float(nums[1]) if len(nums) >= 2 else 2.0
        return True, StrategyRule(
            type="boll",
            params={"period": period, "std": std},
            description=f"布林带({period},{std}) 触下轨买入，触上轨卖出",
        ), "OK"

    # ---- 6. 突破 N 日新高 ----
    if "新高" in text or "突破" in text:
        period = int(nums[0]) if len(nums) >= 1 else 20
        return True, StrategyRule(
            type="breakout",
            params={"period": period},
            description=f"突破{period}日新高买入，跌破{period}日新低卖出",
        ), "OK"

    # ---- 7. 网格交易 ----
    if "网格" in text or "grid" in low:
        lower = -0.20
        upper = 0.20
        grids = 10
        if len(nums) >= 1:
            lower = -abs(nums[0]) / 100 if nums[0] > 1 else -abs(nums[0])
        if len(nums) >= 2:
            upper = abs(nums[1]) / 100 if nums[1] > 1 else abs(nums[1])
        if len(nums) >= 3:
            grids = int(nums[2])
        return True, StrategyRule(
            type="grid",
            params={"lower_pct": lower, "upper_pct": upper, "grids": grids},
            description=f"网格交易，区间[{lower*100:.1f}%, {upper*100:.1f}%]，{grids}格",
        ), "OK"

    # ---- 8. 波段操作 ----
    if "波段" in text or "swing" in low:
        dd = 0.10
        rb = 0.05
        if len(nums) >= 1:
            dd = nums[0] / 100 if nums[0] > 1 else nums[0]
        if len(nums) >= 2:
            rb = nums[1] / 100 if nums[1] > 1 else nums[1]
        return True, StrategyRule(
            type="swing",
            params={"drawdown": dd, "rebound": rb},
            description=f"波段：从近 20 日高回撤 {dd*100:.1f}% 买入，从近 20 日低反弹 {rb*100:.1f}% 卖出",
        ), "OK"

    # ---- 9. 海龟交易 ----
    if "海龟" in text or "turtle" in low or "唐奇安" in text:
        in_p = int(nums[0]) if len(nums) >= 1 else 20
        out_p = int(nums[1]) if len(nums) >= 2 else 10
        return True, StrategyRule(
            type="turtle",
            params={"in_period": in_p, "out_period": out_p},
            description=f"海龟交易：突破 {in_p} 日高买入，跌破 {out_p} 日低卖出",
        ), "OK"

    # ---- 10. 定投 ----
    if "定投" in text or "dca" in low or "定期" in text:
        interval = int(nums[0]) if len(nums) >= 1 else 20
        amount = float(nums[1]) if len(nums) >= 2 else 1000
        return True, StrategyRule(
            type="dca",
            params={"interval_days": interval, "amount_per_buy": amount},
            description=f"每 {interval} 个交易日定投 {amount}",
        ), "OK"

    return False, None, (
        "未识别到已知策略类型。当前支持："
        "双均线 / RSI / MACD / 布林带 / 突破 / 买入持有 / 网格 / 波段 / 海龟 / 定投"
    )
