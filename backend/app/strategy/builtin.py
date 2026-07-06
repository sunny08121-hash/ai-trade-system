"""内置策略：根据 StrategyRule 生成信号序列（1=持仓，0=空仓），或返回特殊信号。

注意：网格 / 定投 类策略需要的是分批仓位变化（不是简单的 0/1），
这两类策略我们用"虚拟持仓比例"来表示（0.0 ~ 1.0），引擎会按比例处理。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.schemas import StrategyRule


def _ma_cross(df: pd.DataFrame, short: int, long_: int) -> pd.Series:
    s = df["close"].rolling(short).mean()
    l = df["close"].rolling(long_).mean()
    sig = (s > l).astype(int)
    sig.iloc[: long_] = 0
    return sig


def _rsi(df: pd.DataFrame, period: int, oversold: float, overbought: float) -> pd.Series:
    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(period).mean()
    avg_loss = loss.rolling(period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)

    pos = pd.Series(0, index=df.index)
    holding = 0
    for i, v in enumerate(rsi.values):
        if np.isnan(v):
            pos.iloc[i] = holding
            continue
        if holding == 0 and v < oversold:
            holding = 1
        elif holding == 1 and v > overbought:
            holding = 0
        pos.iloc[i] = holding
    return pos


def _macd(df: pd.DataFrame, fast: int, slow: int, signal: int) -> pd.Series:
    ema_fast = df["close"].ewm(span=fast, adjust=False).mean()
    ema_slow = df["close"].ewm(span=slow, adjust=False).mean()
    diff = ema_fast - ema_slow
    dea = diff.ewm(span=signal, adjust=False).mean()
    sig = (diff > dea).astype(int)
    sig.iloc[: slow] = 0
    return sig


def _boll(df: pd.DataFrame, period: int, std: float) -> pd.Series:
    mid = df["close"].rolling(period).mean()
    sd = df["close"].rolling(period).std()
    upper = mid + std * sd
    lower = mid - std * sd

    pos = pd.Series(0, index=df.index)
    holding = 0
    closes = df["close"].values
    for i in range(len(df)):
        if np.isnan(lower.iloc[i]) or np.isnan(upper.iloc[i]):
            pos.iloc[i] = holding
            continue
        if holding == 0 and closes[i] <= lower.iloc[i]:
            holding = 1
        elif holding == 1 and closes[i] >= upper.iloc[i]:
            holding = 0
        pos.iloc[i] = holding
    return pos


def _breakout(df: pd.DataFrame, period: int) -> pd.Series:
    high_n = df["close"].rolling(period).max()
    low_n = df["close"].rolling(period).min()
    pos = pd.Series(0, index=df.index)
    holding = 0
    for i in range(len(df)):
        if np.isnan(high_n.iloc[i]):
            pos.iloc[i] = holding
            continue
        c = df["close"].iloc[i]
        if holding == 0 and c >= high_n.iloc[i]:
            holding = 1
        elif holding == 1 and c <= low_n.iloc[i]:
            holding = 0
        pos.iloc[i] = holding
    return pos


def _turtle(df: pd.DataFrame, in_period: int, out_period: int) -> pd.Series:
    """海龟交易系统：突破 in_period 日新高买入，跌破 out_period 日新低卖出。"""
    high_in = df["close"].rolling(in_period).max().shift(1)
    low_out = df["close"].rolling(out_period).min().shift(1)
    pos = pd.Series(0, index=df.index)
    holding = 0
    closes = df["close"].values
    for i in range(len(df)):
        hin = high_in.iloc[i]
        lout = low_out.iloc[i]
        if pd.isna(hin) or pd.isna(lout):
            pos.iloc[i] = holding
            continue
        if holding == 0 and closes[i] > hin:
            holding = 1
        elif holding == 1 and closes[i] < lout:
            holding = 0
        pos.iloc[i] = holding
    return pos


def _swing(df: pd.DataFrame, drawdown: float, rebound: float) -> pd.Series:
    """波段操作：从 20 日高回撤 drawdown 买入，从 20 日低反弹 rebound 卖出。"""
    high20 = df["close"].rolling(20).max()
    low20 = df["close"].rolling(20).min()
    pos = pd.Series(0, index=df.index)
    holding = 0
    closes = df["close"].values
    for i in range(len(df)):
        h = high20.iloc[i]
        l = low20.iloc[i]
        if pd.isna(h) or pd.isna(l):
            pos.iloc[i] = holding
            continue
        cur = closes[i]
        # 已在持仓：从最低点反弹 rebound 卖出
        if holding == 1 and l > 0 and cur >= l * (1 + rebound) and cur < h:
            # 但只在回升初期就卖容易过早，加额外条件：当下不是 20 日高
            holding = 0
        # 空仓：从最高点回撤 drawdown 买入
        elif holding == 0 and h > 0 and cur <= h * (1 - drawdown):
            holding = 1
        pos.iloc[i] = holding
    return pos


def _grid(df: pd.DataFrame, lower_pct: float, upper_pct: float, grids: int) -> pd.Series:
    """网格交易：以首日收盘为基准，价格区间 [base*(1+lower_pct), base*(1+upper_pct)] 平均切 grids 格。
    价格每跌穿一格 → 加仓 1/grids；每涨穿一格 → 减仓 1/grids。
    返回值 0~1，表示目标仓位比例。
    """
    if df.empty:
        return pd.Series(dtype=float)
    base = float(df["close"].iloc[0])
    if base <= 0:
        return pd.Series(0, index=df.index)
    low = base * (1 + lower_pct)
    high = base * (1 + upper_pct)
    levels = np.linspace(low, high, grids + 1)  # grids+1 个价格点
    # 价格越低仓位越高：grid_pos[k] 表示价格 <= levels[k] 时的目标仓位
    # 仓位线性：从 levels[-1]=high → 0% 到 levels[0]=low → 100%
    pos = pd.Series(0.0, index=df.index)
    for i, c in enumerate(df["close"].values):
        if c is None or np.isnan(c):
            pos.iloc[i] = pos.iloc[i - 1] if i > 0 else 0.0
            continue
        if c >= high:
            ratio = 0.0
        elif c <= low:
            ratio = 1.0
        else:
            ratio = (high - c) / (high - low)
        # 离散化到 grids 档
        ratio = round(ratio * grids) / grids
        pos.iloc[i] = float(np.clip(ratio, 0.0, 1.0))
    return pos


def _dca(df: pd.DataFrame, interval_days: int, amount_per_buy: float) -> pd.DataFrame:
    """定投：返回 DataFrame，列 buy_amount 表示当日买入金额。

    引擎对 dca 类型有特殊处理；信号使用 buy_amount 列。
    """
    out = pd.DataFrame(index=df.index)
    out["buy_amount"] = 0.0
    if df.empty:
        return out
    # 每 interval_days 个交易日买一次
    idx = list(range(0, len(df), max(interval_days, 1)))
    for i in idx:
        out["buy_amount"].iloc[i] = float(amount_per_buy)
    return out


# ============== 新增：均线多头排列 / 回踩 ==============
def _ma_arrange(df: pd.DataFrame, periods, require_above_ma60: bool = False) -> pd.Series:
    """均线多头排列：periods 列表中的均线必须依次递减（短>中>长）。"""
    periods = sorted([int(p) for p in periods])
    mas = [df["close"].rolling(p).mean() for p in periods]
    cond = pd.Series(True, index=df.index)
    for i in range(len(periods) - 1):
        cond &= (mas[i] > mas[i + 1])
    if require_above_ma60:
        ma60 = df["close"].rolling(60).mean()
        cond &= (df["close"] > ma60)
    sig = cond.fillna(False).astype(int)
    sig.iloc[: max(periods)] = 0
    return sig


def _ma_pullback(df: pd.DataFrame, ma: int, tolerance: float, uptrend_period: int) -> pd.Series:
    """回踩 ma 均线：上升趋势中（ma 上行 uptrend_period），价格在 ±tolerance 容差内回踩 ma。"""
    ma_line = df["close"].rolling(ma).mean()
    uptrend = ma_line > ma_line.shift(uptrend_period)  # ma 高于 N 天前
    near_ma = (df["close"] - ma_line).abs() / ma_line < tolerance
    pos = pd.Series(0, index=df.index)
    holding = 0
    closes = df["close"].values
    for i in range(len(df)):
        m = ma_line.iloc[i]
        if pd.isna(m):
            pos.iloc[i] = holding
            continue
        if holding == 0 and uptrend.iloc[i] and near_ma.iloc[i]:
            holding = 1
        elif holding == 1 and closes[i] < m:
            holding = 0
        pos.iloc[i] = holding
    return pos


# ============== MACD 零轴上方金叉 ==============
def _macd_zero(df: pd.DataFrame, fast: int, slow: int, signal: int) -> pd.Series:
    ema_fast = df["close"].ewm(span=fast, adjust=False).mean()
    ema_slow = df["close"].ewm(span=slow, adjust=False).mean()
    diff = ema_fast - ema_slow
    dea = diff.ewm(span=signal, adjust=False).mean()
    pos = pd.Series(0, index=df.index)
    holding = 0
    for i in range(1, len(df)):
        d_now = diff.iloc[i]; d_prev = diff.iloc[i - 1]
        a_now = dea.iloc[i]; a_prev = dea.iloc[i - 1]
        if pd.isna(d_now) or pd.isna(a_now):
            pos.iloc[i] = holding
            continue
        # 零轴上方金叉买入
        if holding == 0 and d_prev <= a_prev and d_now > a_now and d_now > 0:
            holding = 1
        # 跌破零轴卖出
        elif holding == 1 and d_now < 0:
            holding = 0
        pos.iloc[i] = holding
    return pos


# ============== KDJ ==============
def _kdj(df: pd.DataFrame, n: int, m1: int, m2: int, buy: float, sell: float) -> pd.Series:
    low_n = df["low"].rolling(n).min() if "low" in df else df["close"].rolling(n).min()
    high_n = df["high"].rolling(n).max() if "high" in df else df["close"].rolling(n).max()
    rsv = (df["close"] - low_n) / (high_n - low_n).replace(0, np.nan) * 100
    k = rsv.ewm(alpha=1 / m1, adjust=False).mean()
    d = k.ewm(alpha=1 / m2, adjust=False).mean()
    pos = pd.Series(0, index=df.index)
    holding = 0
    for i in range(1, len(df)):
        ki, kp = k.iloc[i], k.iloc[i - 1]
        di, dp = d.iloc[i], d.iloc[i - 1]
        if pd.isna(ki) or pd.isna(di):
            pos.iloc[i] = holding
            continue
        if holding == 0 and kp <= dp and ki > di and ki < buy + 30:  # 低位金叉
            holding = 1
        elif holding == 1 and kp >= dp and ki < di and ki > sell - 30:  # 高位死叉
            holding = 0
        pos.iloc[i] = holding
    return pos


# ============== CCI ==============
def _cci(df: pd.DataFrame, period: int, buy: float, sell: float) -> pd.Series:
    tp = (df["high"] + df["low"] + df["close"]) / 3 if all(c in df for c in ("high", "low")) else df["close"]
    ma = tp.rolling(period).mean()
    md = (tp - ma).abs().rolling(period).mean()
    cci = (tp - ma) / (0.015 * md.replace(0, np.nan))
    pos = pd.Series(0, index=df.index)
    holding = 0
    for i, v in enumerate(cci.values):
        if pd.isna(v):
            pos.iloc[i] = holding
            continue
        if holding == 0 and v < buy:
            holding = 1
        elif holding == 1 and v > sell:
            holding = 0
        pos.iloc[i] = holding
    return pos


# ============== Williams %R ==============
def _wr(df: pd.DataFrame, period: int, buy: float, sell: float) -> pd.Series:
    h = df["high"].rolling(period).max() if "high" in df else df["close"].rolling(period).max()
    l = df["low"].rolling(period).min() if "low" in df else df["close"].rolling(period).min()
    wr = (h - df["close"]) / (h - l).replace(0, np.nan) * -100  # 负值
    pos = pd.Series(0, index=df.index)
    holding = 0
    for i, v in enumerate(wr.values):
        if pd.isna(v):
            pos.iloc[i] = holding
            continue
        if holding == 0 and v < buy:
            holding = 1
        elif holding == 1 and v > sell:
            holding = 0
        pos.iloc[i] = holding
    return pos


# ============== 布林带突破（趋势） ==============
def _boll_breakout(df: pd.DataFrame, period: int, std: float) -> pd.Series:
    mid = df["close"].rolling(period).mean()
    sd = df["close"].rolling(period).std()
    upper = mid + std * sd
    pos = pd.Series(0, index=df.index)
    holding = 0
    closes = df["close"].values
    for i in range(len(df)):
        if pd.isna(upper.iloc[i]) or pd.isna(mid.iloc[i]):
            pos.iloc[i] = holding
            continue
        if holding == 0 and closes[i] > upper.iloc[i]:
            holding = 1
        elif holding == 1 and closes[i] < mid.iloc[i]:
            holding = 0
        pos.iloc[i] = holding
    return pos


# ============== ATR 跟踪止损 ==============
def _atr_trailing(df: pd.DataFrame, atr_period: int, atr_mult: float, entry_short: int, entry_long: int) -> pd.Series:
    # 入场：均线金叉
    s = df["close"].rolling(entry_short).mean()
    l = df["close"].rolling(entry_long).mean()
    cross_up = (s > l) & (s.shift(1) <= l.shift(1))

    # ATR
    if all(c in df for c in ("high", "low")):
        h, lo, c = df["high"], df["low"], df["close"]
        tr = pd.concat([(h - lo), (h - c.shift()).abs(), (lo - c.shift()).abs()], axis=1).max(axis=1)
    else:
        tr = df["close"].diff().abs()
    atr = tr.rolling(atr_period).mean()

    pos = pd.Series(0, index=df.index)
    holding = 0
    peak = 0.0
    closes = df["close"].values
    for i in range(len(df)):
        if pd.isna(atr.iloc[i]) or pd.isna(s.iloc[i]) or pd.isna(l.iloc[i]):
            pos.iloc[i] = holding
            continue
        if holding == 0 and cross_up.iloc[i]:
            holding = 1
            peak = closes[i]
        elif holding == 1:
            peak = max(peak, closes[i])
            stop = peak - atr_mult * atr.iloc[i]
            if closes[i] < stop:
                holding = 0
                peak = 0.0
        pos.iloc[i] = holding
    return pos


# ============== N 日动量 ==============
def _momentum(df: pd.DataFrame, period: int, buy_pct: float, sell_pct: float) -> pd.Series:
    ret = df["close"] / df["close"].shift(period) - 1
    pos = pd.Series(0, index=df.index)
    holding = 0
    for i, v in enumerate(ret.values):
        if pd.isna(v):
            pos.iloc[i] = holding
            continue
        if holding == 0 and v >= buy_pct:
            holding = 1
        elif holding == 1 and v <= sell_pct:
            holding = 0
        pos.iloc[i] = holding
    return pos


# ============== 52 周新高 ==============
def _new_high(df: pd.DataFrame, period: int, exit_pct: float) -> pd.Series:
    hi = df["close"].rolling(period).max().shift(1)
    pos = pd.Series(0, index=df.index)
    holding = 0
    peak = 0.0
    closes = df["close"].values
    for i in range(len(df)):
        if pd.isna(hi.iloc[i]):
            pos.iloc[i] = holding
            continue
        if holding == 0 and closes[i] > hi.iloc[i]:
            holding = 1
            peak = closes[i]
        elif holding == 1:
            peak = max(peak, closes[i])
            if closes[i] / peak - 1 < exit_pct:  # exit_pct 是负数
                holding = 0
                peak = 0.0
        pos.iloc[i] = holding
    return pos


# ============== 量价：放量突破 ==============
def _volume_breakout(df: pd.DataFrame, price_period: int, vol_ratio: float, exit_period: int) -> pd.Series:
    if "vol" not in df:
        return pd.Series(0, index=df.index)
    hi = df["close"].rolling(price_period).max().shift(1)
    lo = df["close"].rolling(exit_period).min().shift(1)
    avg_vol = df["vol"].rolling(price_period).mean()
    pos = pd.Series(0, index=df.index)
    holding = 0
    for i in range(len(df)):
        if pd.isna(hi.iloc[i]) or pd.isna(avg_vol.iloc[i]):
            pos.iloc[i] = holding
            continue
        c = df["close"].iloc[i]; v = df["vol"].iloc[i]
        if holding == 0 and c > hi.iloc[i] and v > avg_vol.iloc[i] * vol_ratio:
            holding = 1
        elif holding == 1 and c < lo.iloc[i]:
            holding = 0
        pos.iloc[i] = holding
    return pos


# ============== 量价：缩量整理后放量突破 ==============
def _vol_quiet_break(df: pd.DataFrame, quiet_period: int, quiet_vol_ratio: float, break_vol_ratio: float) -> pd.Series:
    if "vol" not in df:
        return pd.Series(0, index=df.index)
    avg_vol_long = df["vol"].rolling(60).mean()
    avg_vol_short = df["vol"].rolling(quiet_period).mean()
    hi = df["close"].rolling(quiet_period).max().shift(1)
    lo = df["close"].rolling(quiet_period).min().shift(1)
    quiet = avg_vol_short < avg_vol_long * quiet_vol_ratio
    pos = pd.Series(0, index=df.index)
    holding = 0
    for i in range(len(df)):
        if pd.isna(avg_vol_long.iloc[i]) or pd.isna(hi.iloc[i]):
            pos.iloc[i] = holding
            continue
        c = df["close"].iloc[i]; v = df["vol"].iloc[i]
        if holding == 0 and quiet.iloc[i] and c > hi.iloc[i] and v > avg_vol_long.iloc[i] * break_vol_ratio:
            holding = 1
        elif holding == 1 and c < lo.iloc[i]:
            holding = 0
        pos.iloc[i] = holding
    return pos


# ============== OBV 资金流入 ==============
def _obv(df: pd.DataFrame, period: int) -> pd.Series:
    if "vol" not in df:
        return pd.Series(0, index=df.index)
    sign = np.sign(df["close"].diff().fillna(0))
    obv = (sign * df["vol"]).cumsum()
    obv_ma = obv.rolling(period).mean()
    sig = (obv > obv_ma).astype(int)
    sig.iloc[: period] = 0
    return sig


# ============== 智能定投（跌多买多） ==============
def _dca_smart(df: pd.DataFrame, interval_days: int, base_amount: float,
               drop_5pct_extra: float, drop_10pct_extra: float, ma: int) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["buy_amount"] = 0.0
    if df.empty:
        return out
    ma_line = df["close"].rolling(ma).mean()
    idx = list(range(0, len(df), max(interval_days, 1)))
    for i in idx:
        m = ma_line.iloc[i]
        c = df["close"].iloc[i]
        amt = base_amount
        if not pd.isna(m) and m > 0:
            diff = c / m - 1
            if diff <= -0.10:
                amt = base_amount * drop_10pct_extra
            elif diff <= -0.05:
                amt = base_amount * drop_5pct_extra
        out["buy_amount"].iloc[i] = float(amt)
    return out


# ============== 固定止损止盈 ==============
def _stop_loss_take_profit(df: pd.DataFrame, entry_short: int, entry_long: int,
                            stop_loss: float, take_profit: float) -> pd.Series:
    s = df["close"].rolling(entry_short).mean()
    l = df["close"].rolling(entry_long).mean()
    cross_up = (s > l) & (s.shift(1) <= l.shift(1))
    pos = pd.Series(0, index=df.index)
    holding = 0
    entry_price = 0.0
    closes = df["close"].values
    for i in range(len(df)):
        if pd.isna(s.iloc[i]) or pd.isna(l.iloc[i]):
            pos.iloc[i] = holding
            continue
        if holding == 0 and cross_up.iloc[i]:
            holding = 1
            entry_price = closes[i]
        elif holding == 1 and entry_price > 0:
            ret = closes[i] / entry_price - 1
            if ret <= stop_loss or ret >= take_profit:
                holding = 0
                entry_price = 0.0
        pos.iloc[i] = holding
    return pos


def generate_signals(df: pd.DataFrame, rule: StrategyRule):
    """根据策略规则生成持仓信号。"""
    if df.empty:
        return pd.Series(dtype=float)

    p = rule.params or {}
    t = rule.type
    if t == "buy_hold":
        return pd.Series(1, index=df.index)
    if t == "ma_cross":
        return _ma_cross(df, int(p.get("short", 5)), int(p.get("long", 20)))
    if t == "ma_arrange":
        return _ma_arrange(df, p.get("periods", [5, 10, 20, 60]),
                           bool(p.get("require_above_ma60", False)))
    if t == "ma_pullback":
        return _ma_pullback(df, int(p.get("ma", 60)),
                            float(p.get("tolerance", 0.02)),
                            int(p.get("uptrend_period", 20)))
    if t == "rsi":
        return _rsi(df, int(p.get("period", 14)),
                    float(p.get("oversold", 30)), float(p.get("overbought", 70)))
    if t == "macd":
        return _macd(df, int(p.get("fast", 12)), int(p.get("slow", 26)), int(p.get("signal", 9)))
    if t == "macd_zero":
        return _macd_zero(df, int(p.get("fast", 12)), int(p.get("slow", 26)), int(p.get("signal", 9)))
    if t == "kdj":
        return _kdj(df, int(p.get("n", 9)), int(p.get("m1", 3)), int(p.get("m2", 3)),
                    float(p.get("buy", 20)), float(p.get("sell", 80)))
    if t == "cci":
        return _cci(df, int(p.get("period", 20)),
                    float(p.get("buy", -100)), float(p.get("sell", 100)))
    if t == "wr":
        return _wr(df, int(p.get("period", 14)),
                   float(p.get("buy", -80)), float(p.get("sell", -20)))
    if t == "boll":
        return _boll(df, int(p.get("period", 20)), float(p.get("std", 2)))
    if t == "boll_breakout":
        return _boll_breakout(df, int(p.get("period", 20)), float(p.get("std", 2)))
    if t == "breakout":
        return _breakout(df, int(p.get("period", 20)))
    if t == "turtle":
        return _turtle(df, int(p.get("in_period", 20)), int(p.get("out_period", 10)))
    if t == "atr_trailing":
        return _atr_trailing(df, int(p.get("atr_period", 14)),
                             float(p.get("atr_mult", 3.0)),
                             int(p.get("entry_short", 5)),
                             int(p.get("entry_long", 20)))
    if t == "momentum":
        return _momentum(df, int(p.get("period", 20)),
                         float(p.get("buy_pct", 0.05)),
                         float(p.get("sell_pct", -0.05)))
    if t == "new_high":
        return _new_high(df, int(p.get("period", 250)),
                         float(p.get("exit_pct", -0.07)))
    if t == "volume_breakout":
        return _volume_breakout(df, int(p.get("price_period", 20)),
                                float(p.get("vol_ratio", 2.0)),
                                int(p.get("exit_period", 10)))
    if t == "vol_quiet_break":
        return _vol_quiet_break(df, int(p.get("quiet_period", 20)),
                                float(p.get("quiet_vol_ratio", 0.7)),
                                float(p.get("break_vol_ratio", 1.5)))
    if t == "obv":
        return _obv(df, int(p.get("period", 20)))
    if t == "swing":
        return _swing(df, float(p.get("drawdown", 0.10)), float(p.get("rebound", 0.05)))
    if t == "grid":
        return _grid(df, float(p.get("lower_pct", -0.20)),
                     float(p.get("upper_pct", 0.20)),
                     int(p.get("grids", 10)))
    if t == "dca":
        return _dca(df, int(p.get("interval_days", 20)),
                    float(p.get("amount_per_buy", 1000)))
    if t == "dca_smart":
        return _dca_smart(df, int(p.get("interval_days", 5)),
                          float(p.get("base_amount", 500)),
                          float(p.get("drop_5pct_extra", 1.5)),
                          float(p.get("drop_10pct_extra", 2.5)),
                          int(p.get("ma", 250)))
    if t == "stop_loss":
        return _stop_loss_take_profit(df, int(p.get("entry_short", 5)),
                                      int(p.get("entry_long", 20)),
                                      float(p.get("stop_loss", -0.05)),
                                      float(p.get("take_profit", 0.15)))
    raise ValueError(f"未知策略类型: {rule.type}")
