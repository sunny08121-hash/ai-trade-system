"""默认策略模板：开箱即用的策略库（30+ 经典实战策略）。

分类：
- 趋势：均线系、突破系、海龟、ADX
- 震荡：RSI / KDJ / CCI / Williams %R / 布林带均值回归
- 量价：放量突破、量比异动、量价齐升、OBV
- 动量：N 日动量、均线多头排列、52 周新高
- 风控：ATR 跟踪止损、固定止损止盈、跌破均线退出
- 网格 & 定投：标准网格 / 宽幅网格 / 周/月定投 / 动态定投
- A 股本土：龙抬头、低吸高抛、回踩 60 均线、缩量整理突破
- 基准：买入持有
"""
from __future__ import annotations

from typing import Any, Dict, List


TEMPLATES: List[Dict[str, Any]] = [
    # =================== 趋势 / 均线系 ===================
    {
        "key": "ma_cross_5_20",
        "name": "经典双均线 5/20",
        "category": "趋势",
        "type": "ma_cross",
        "params": {"short": 5, "long": 20},
        "description": "5日均线上穿20日均线买入，下穿卖出。最经典的趋势跟踪策略。",
        "fit_for": "趋势性较强的标的，如指数 ETF、大市值蓝筹。",
    },
    {
        "key": "ma_cross_10_30",
        "name": "双均线 10/30",
        "category": "趋势",
        "type": "ma_cross",
        "params": {"short": 10, "long": 30},
        "description": "10/30 双均线交叉。比 5/20 更稳健，过滤短期噪声。",
        "fit_for": "中线持有；适合波动相对中等的标的。",
    },
    {
        "key": "ma_cross_20_60",
        "name": "中长线双均线 20/60",
        "category": "趋势",
        "type": "ma_cross",
        "params": {"short": 20, "long": 60},
        "description": "20日均线上穿60日均线买入，下穿卖出。换手低、抗噪强。",
        "fit_for": "长线投资者，避开日内震荡。",
    },
    {
        "key": "ma_arrange_long",
        "name": "均线多头排列（5>10>20>60）",
        "category": "趋势",
        "type": "ma_arrange",
        "params": {"periods": [5, 10, 20, 60]},
        "description": "短中长期均线全部多头排列时持有；任一被跌破退出。强趋势确认。",
        "fit_for": "强势行情；规避震荡。",
    },
    {
        "key": "ma_pullback_60",
        "name": "回踩 60 日均线买入",
        "category": "趋势",
        "type": "ma_pullback",
        "params": {"ma": 60, "tolerance": 0.02, "uptrend_period": 20},
        "description": "上升趋势中（20日均线向上），价格回踩 60 日均线 ±2% 以内时买入；跌破 60 日均线卖出。",
        "fit_for": "趋势市的低吸；A 股牛市常见战法。",
    },

    # =================== MACD / KDJ ===================
    {
        "key": "macd_default",
        "name": "MACD 金叉死叉",
        "category": "趋势",
        "type": "macd",
        "params": {"fast": 12, "slow": 26, "signal": 9},
        "description": "MACD 快线（DIFF）上穿慢线（DEA）买入，下穿卖出。",
        "fit_for": "通用型趋势跟踪。",
    },
    {
        "key": "macd_zero_filter",
        "name": "MACD 零轴上方金叉",
        "category": "趋势",
        "type": "macd_zero",
        "params": {"fast": 12, "slow": 26, "signal": 9},
        "description": "MACD 在零轴上方金叉买入，跌破零轴卖出。过滤弱势区金叉，质量更高。",
        "fit_for": "中长线持有，规避反弹陷阱。",
    },
    {
        "key": "kdj_default",
        "name": "KDJ 金叉",
        "category": "震荡",
        "type": "kdj",
        "params": {"n": 9, "m1": 3, "m2": 3, "buy": 20, "sell": 80},
        "description": "K 线在低位（<20）上穿 D 线买入；K 线在高位（>80）下穿 D 线卖出。",
        "fit_for": "震荡行情捕捉短线反弹。",
    },

    # =================== RSI / CCI / W%R ===================
    {
        "key": "rsi_14",
        "name": "RSI 14 超买超卖",
        "category": "震荡",
        "type": "rsi",
        "params": {"period": 14, "oversold": 30, "overbought": 70},
        "description": "RSI < 30 视为超卖买入；> 70 视为超买卖出。",
        "fit_for": "区间震荡的标的，趋势市效果差。",
    },
    {
        "key": "rsi_6",
        "name": "RSI 6 短线敏感",
        "category": "震荡",
        "type": "rsi",
        "params": {"period": 6, "oversold": 20, "overbought": 80},
        "description": "短周期 RSI 6，更敏感的超买超卖信号。",
        "fit_for": "高频短线交易；噪声较大。",
    },
    {
        "key": "cci_20",
        "name": "CCI 顺势指标",
        "category": "震荡",
        "type": "cci",
        "params": {"period": 20, "buy": -100, "sell": 100},
        "description": "CCI < -100 买入（超卖）、> +100 卖出（超买）。捕捉超出常规波动区间的机会。",
        "fit_for": "震荡 + 突破混合行情。",
    },
    {
        "key": "wr_14",
        "name": "Williams %R 14",
        "category": "震荡",
        "type": "wr",
        "params": {"period": 14, "buy": -80, "sell": -20},
        "description": "%R 跌破 -80 买入（超卖反弹），上穿 -20 卖出（超买回落）。",
        "fit_for": "短线反弹/反转交易。",
    },

    # =================== 布林带 ===================
    {
        "key": "boll_20_2",
        "name": "布林带均值回归 (20, 2σ)",
        "category": "震荡",
        "type": "boll",
        "params": {"period": 20, "std": 2},
        "description": "价格触及布林下轨买入，触及上轨卖出。",
        "fit_for": "震荡市；趋势市可能频繁止损。",
    },
    {
        "key": "boll_breakout",
        "name": "布林带突破（趋势）",
        "category": "趋势",
        "type": "boll_breakout",
        "params": {"period": 20, "std": 2},
        "description": "突破布林上轨买入（强势），跌破中轨卖出。与均值回归相反，捕捉突破行情。",
        "fit_for": "强势突破型标的。",
    },

    # =================== 突破 / 海龟 / ATR ===================
    {
        "key": "breakout_20",
        "name": "20日通道突破",
        "category": "趋势",
        "type": "breakout",
        "params": {"period": 20},
        "description": "突破 20 日新高买入，跌破 20 日新低卖出。",
        "fit_for": "捕捉中期趋势启动。",
    },
    {
        "key": "breakout_60",
        "name": "60 日通道突破（中长线）",
        "category": "趋势",
        "type": "breakout",
        "params": {"period": 60},
        "description": "突破 60 日新高买入，跌破 60 日新低卖出。换手更低。",
        "fit_for": "中长线趋势捕捉。",
    },
    {
        "key": "turtle_20_10",
        "name": "海龟 20/10（唐奇安通道）",
        "category": "趋势",
        "type": "turtle",
        "params": {"in_period": 20, "out_period": 10},
        "description": "突破 20 日通道高买入，跌破 10 日通道低卖出。经典海龟系统。",
        "fit_for": "强趋势市场；商品 / 指数 ETF。",
    },
    {
        "key": "atr_trailing",
        "name": "ATR 跟踪止损（趋势）",
        "category": "风控",
        "type": "atr_trailing",
        "params": {"atr_period": 14, "atr_mult": 3.0, "entry_short": 5, "entry_long": 20},
        "description": "5/20 均线金叉入场；持仓期用 3×ATR 跟踪止损（最高价 - 3×ATR）。",
        "fit_for": "强趋势中保护浮盈、放大盈亏比。",
    },

    # =================== 动量 / 新高 ===================
    {
        "key": "momentum_n_day",
        "name": "20 日动量（N 日涨幅排序）",
        "category": "动量",
        "type": "momentum",
        "params": {"period": 20, "buy_pct": 0.05, "sell_pct": -0.05},
        "description": "近 20 日涨幅 > +5% 买入；近 20 日跌幅 > -5% 卖出。简化版动量轮动。",
        "fit_for": "成长 + 题材股；牛市效果佳。",
    },
    {
        "key": "new_high_52w",
        "name": "52 周新高（年线突破）",
        "category": "动量",
        "type": "new_high",
        "params": {"period": 250, "exit_pct": -0.07},
        "description": "突破 250 日（约 1 年）新高买入；持仓期回撤 7% 卖出。",
        "fit_for": "强势龙头股；牛市/题材主升浪。",
    },

    # =================== 量价 ===================
    {
        "key": "volume_breakout",
        "name": "放量突破",
        "category": "量价",
        "type": "volume_breakout",
        "params": {"price_period": 20, "vol_ratio": 2.0, "exit_period": 10},
        "description": "突破 20 日新高 + 量比 ≥ 2（成交量是 20 日均量 2 倍）买入；跌破 10 日新低卖出。",
        "fit_for": "题材启动期；A 股活跃个股。",
    },
    {
        "key": "volume_quiet_breakout",
        "name": "缩量整理后放量突破",
        "category": "量价",
        "type": "vol_quiet_break",
        "params": {"quiet_period": 20, "quiet_vol_ratio": 0.7, "break_vol_ratio": 1.5},
        "description": "近 20 日缩量整理（量比 < 0.7），突破时量比 > 1.5 买入。",
        "fit_for": "底部启动捕捉；筹码集中后的爆发。",
    },
    {
        "key": "obv_trend",
        "name": "OBV 资金流入",
        "category": "量价",
        "type": "obv",
        "params": {"period": 20},
        "description": "OBV 指标向上突破其 20 日均线买入，下穿卖出。资金累计流入逻辑。",
        "fit_for": "中长线判断主力建仓 / 出货。",
    },

    # =================== 波段 / 网格 / 定投 ===================
    {
        "key": "swing_10_5",
        "name": "波段（回撤10% 反弹5%）",
        "category": "震荡",
        "type": "swing",
        "params": {"drawdown": 0.10, "rebound": 0.05},
        "description": "20 日高点回撤 10% 买入，20 日低点反弹 5% 卖出。",
        "fit_for": "波动较大的成长股 / 行业 ETF。",
    },
    {
        "key": "grid_10_pct_10",
        "name": "网格 ±10% 10 格",
        "category": "网格",
        "type": "grid",
        "params": {"lower_pct": -0.10, "upper_pct": 0.10, "grids": 10},
        "description": "以起始价为中枢，±10% 区间均匀分 10 格。涨格减仓、跌格加仓。",
        "fit_for": "震荡明显的 ETF / 蓝筹。",
    },
    {
        "key": "grid_20_pct_20",
        "name": "宽幅网格 ±20% 20 格",
        "category": "网格",
        "type": "grid",
        "params": {"lower_pct": -0.20, "upper_pct": 0.20, "grids": 20},
        "description": "宽幅网格，对大波动标的容错更高。",
        "fit_for": "中高波动 ETF（科技/新能源/创业板）。",
    },
    {
        "key": "dca_monthly",
        "name": "月度定投",
        "category": "定投",
        "type": "dca",
        "params": {"interval_days": 20, "amount_per_buy": 1000},
        "description": "每 20 个交易日（约 1 月）买入固定金额，长期持有。",
        "fit_for": "宽基指数 / 长期看好的优质标的。",
    },
    {
        "key": "dca_weekly",
        "name": "周度定投",
        "category": "定投",
        "type": "dca",
        "params": {"interval_days": 5, "amount_per_buy": 500},
        "description": "每周买入一次固定金额。",
        "fit_for": "现金流稳定的小额投资者。",
    },
    {
        "key": "dca_smart",
        "name": "智能定投（跌多买多）",
        "category": "定投",
        "type": "dca_smart",
        "params": {"interval_days": 5, "base_amount": 500, "drop_5pct_extra": 1.5, "drop_10pct_extra": 2.5, "ma": 250},
        "description": "周度定投，价格低于年线时按比例加倍买入：跌破 5% 加 1.5×、跌破 10% 加 2.5×。",
        "fit_for": "宽基 ETF；优于普通定投的资金利用率。",
    },

    # =================== 止损止盈 / 风控 ===================
    {
        "key": "stop_loss_take_profit",
        "name": "固定止损止盈（5%/15%）",
        "category": "风控",
        "type": "stop_loss",
        "params": {"entry_short": 5, "entry_long": 20, "stop_loss": -0.05, "take_profit": 0.15},
        "description": "5/20 均线金叉入场，亏损 5% 止损或盈利 15% 止盈。",
        "fit_for": "新手友好；明确盈亏边界。",
    },

    # =================== A 股本土战法 ===================
    {
        "key": "a_share_dragon_head",
        "name": "🐲 龙抬头（多头排列 + 站上 60 均线）",
        "category": "A 股战法",
        "type": "ma_arrange",
        "params": {"periods": [5, 10, 20, 60], "require_above_ma60": True},
        "description": "5/10/20/60 均线全部多头排列且收盘在 60 均线之上买入；任一被跌破即出。A 股最经典的趋势确认。",
        "fit_for": "强势趋势确认；过滤震荡。",
    },
    {
        "key": "a_share_low_buy_high_sell",
        "name": "💰 低吸高抛（20 日布林 + 缩量）",
        "category": "A 股战法",
        "type": "boll",
        "params": {"period": 20, "std": 2},
        "description": "价格触及布林下轨买入，触及上轨卖出。简化版的 A 股震荡战法。",
        "fit_for": "波动率适中的票，箱体震荡。",
    },

    # =================== 基准 ===================
    {
        "key": "buy_hold",
        "name": "买入并持有（基准）",
        "category": "基准",
        "type": "buy_hold",
        "params": {},
        "description": "回测起始日全仓买入，持有到结束。常用作其他策略的对比基准。",
        "fit_for": "用于和主动策略对比。",
    },
]


def list_templates() -> List[Dict[str, Any]]:
    return TEMPLATES


def get_template(key: str) -> Dict[str, Any] | None:
    for t in TEMPLATES:
        if t["key"] == key:
            return t
    return None
