"""特征工程：日线 → 监督学习数据集。

V0.7.2 升级：
- 输入特征从 5 维 → 25 维（含均线、RSI、MACD、布林带、ATR、量价、滞后特征）
- 新增 `feature_set` 参数：'basic'（5维兼容旧版） / 'tech'（默认 25 维）
- close 仍然是第 0 列，scaler.inverse_close 不变（保持兼容）
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import numpy as np


# ============================================================
# 特征集合定义
# ============================================================
BASIC_FEATURES = ["close", "high", "low", "vol_log", "pct_chg"]

TECH_FEATURES = [
    # 价格 (5)
    "close", "high_low_ratio", "typical_price_ratio", "close_to_ma5", "close_to_ma20",
    # 均线相对位置 (4)
    "ma5_ratio", "ma10_ratio", "ma20_ratio", "ma60_ratio",
    # 动量 (5)
    "rsi14", "roc5", "roc10", "macd_dif", "macd_hist",
    # 波动 (4)
    "std5", "std20", "atr14", "boll_pos",
    # 量价 (3)
    "vol_log", "vol_ratio_5d", "turnover_proxy",
    # 时序滞后 (4)
    "pct_chg", "pct_chg_lag1", "pct_chg_lag2", "pct_chg_lag3",
]

FEATURE_NAMES = BASIC_FEATURES   # 兼容旧代码引用


# ============================================================
# Scaler
# ============================================================
@dataclass
class FeatureScaler:
    """逐特征 min-max 归一化（[0,1]）。close 始终是第 0 列。"""

    mins: List[float] = field(default_factory=list)
    maxs: List[float] = field(default_factory=list)

    def fit(self, X_2d: np.ndarray) -> "FeatureScaler":
        self.mins = X_2d.min(axis=0).tolist()
        self.maxs = X_2d.max(axis=0).tolist()
        return self

    def transform(self, X_2d: np.ndarray) -> np.ndarray:
        mins = np.array(self.mins, dtype=np.float64)
        maxs = np.array(self.maxs, dtype=np.float64)
        rng = np.where((maxs - mins) < 1e-12, 1.0, maxs - mins)
        return (X_2d - mins) / rng

    def inverse_close(self, y_norm: np.ndarray) -> np.ndarray:
        cmin, cmax = float(self.mins[0]), float(self.maxs[0])
        rng = (cmax - cmin) if (cmax - cmin) > 1e-12 else 1.0
        return y_norm * rng + cmin

    def transform_close(self, y_real: np.ndarray) -> np.ndarray:
        cmin, cmax = float(self.mins[0]), float(self.maxs[0])
        rng = (cmax - cmin) if (cmax - cmin) > 1e-12 else 1.0
        return (y_real - cmin) / rng

    def to_dict(self) -> Dict:
        return {"mins": list(self.mins), "maxs": list(self.maxs)}

    @classmethod
    def from_dict(cls, d: Dict) -> "FeatureScaler":
        s = cls()
        s.mins = [float(x) for x in d.get("mins", [])]
        s.maxs = [float(x) for x in d.get("maxs", [])]
        return s


# ============================================================
# 技术指标计算工具
# ============================================================
def _safe_div(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.where(np.abs(b) < 1e-12, 0.0, a / np.where(b == 0, 1, b))


def _rolling_mean(x: np.ndarray, window: int) -> np.ndarray:
    """滑动均值，前 window-1 项用前缀平均填充（避免 NaN）。"""
    out = np.full_like(x, np.nan, dtype=np.float64)
    cumsum = np.cumsum(np.insert(x, 0, 0.0))
    for i in range(len(x)):
        if i + 1 < window:
            out[i] = cumsum[i + 1] / (i + 1)   # 前缀平均
        else:
            out[i] = (cumsum[i + 1] - cumsum[i + 1 - window]) / window
    return out


def _rolling_std(x: np.ndarray, window: int) -> np.ndarray:
    """滑动标准差。"""
    out = np.zeros_like(x, dtype=np.float64)
    for i in range(len(x)):
        s = max(0, i + 1 - window)
        chunk = x[s : i + 1]
        if len(chunk) >= 2:
            out[i] = chunk.std()
        else:
            out[i] = 0.0
    return out


def _ema(x: np.ndarray, span: int) -> np.ndarray:
    """指数移动平均。"""
    alpha = 2.0 / (span + 1)
    out = np.zeros_like(x, dtype=np.float64)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = alpha * x[i] + (1 - alpha) * out[i - 1]
    return out


def _rsi(close: np.ndarray, n: int = 14) -> np.ndarray:
    """RSI 相对强弱指标。"""
    diff = np.diff(close, prepend=close[0])
    gain = np.where(diff > 0, diff, 0.0)
    loss = np.where(diff < 0, -diff, 0.0)
    avg_gain = _rolling_mean(gain, n)
    avg_loss = _rolling_mean(loss, n)
    rs = _safe_div(avg_gain, np.maximum(avg_loss, 1e-9))
    rsi = 100 - 100 / (1 + rs)
    return np.clip(rsi, 0, 100) / 100.0   # 归一化到 [0,1]


def _atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, n: int = 14) -> np.ndarray:
    """ATR 平均真实波幅。"""
    prev_close = np.roll(close, 1)
    prev_close[0] = close[0]
    tr = np.maximum.reduce([
        high - low,
        np.abs(high - prev_close),
        np.abs(low - prev_close),
    ])
    return _rolling_mean(tr, n)


def _macd(close: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """MACD: (DIF, DEA, HIST)。"""
    ema12 = _ema(close, 12)
    ema26 = _ema(close, 26)
    dif = ema12 - ema26
    dea = _ema(dif, 9)
    hist = (dif - dea) * 2
    return dif, dea, hist


def _bollinger_pos(close: np.ndarray, n: int = 20, k: float = 2.0) -> np.ndarray:
    """返回 close 在布林带中的位置：(close - lower) / (upper - lower)。"""
    ma = _rolling_mean(close, n)
    sd = _rolling_std(close, n)
    upper = ma + k * sd
    lower = ma - k * sd
    rng = np.where(upper - lower < 1e-9, 1.0, upper - lower)
    pos = (close - lower) / rng
    return np.clip(pos, -0.5, 1.5)


# ============================================================
# 主特征矩阵构造
# ============================================================
def _build_feature_matrix(bars: List[Dict], feature_set: str = "tech") -> Tuple[np.ndarray, List[str], List[str]]:
    """从日线行情列表构造特征矩阵。

    Returns:
        feat: (T, F) 特征矩阵（close 始终在第 0 列）
        dates: 日期列表
        feature_names: 实际使用的特征名
    """
    closes = np.array([float(b.get("close") or 0) for b in bars], dtype=np.float64)
    highs = np.array([float(b.get("high") or 0) for b in bars], dtype=np.float64)
    lows = np.array([float(b.get("low") or 0) for b in bars], dtype=np.float64)
    vols = np.array([float(b.get("vol") or 0) for b in bars], dtype=np.float64)
    pct = np.array([float(b.get("pct_chg") or 0) for b in bars], dtype=np.float64)
    dates = [str(b.get("trade_date")) for b in bars]

    vol_log = np.log1p(np.maximum(vols, 0.0))

    if feature_set == "basic":
        feat = np.stack([closes, highs, lows, vol_log, pct], axis=1)
        return feat, dates, BASIC_FEATURES

    # === tech 特征集 ===
    # 价格类
    high_low_ratio = _safe_div(highs - lows, closes) * 100   # 当日振幅 %
    typical = (highs + lows + closes) / 3.0
    typical_ratio = _safe_div(typical - closes, closes) * 100

    # 均线
    ma5 = _rolling_mean(closes, 5)
    ma10 = _rolling_mean(closes, 10)
    ma20 = _rolling_mean(closes, 20)
    ma60 = _rolling_mean(closes, 60)
    close_to_ma5 = _safe_div(closes - ma5, ma5) * 100
    close_to_ma20 = _safe_div(closes - ma20, ma20) * 100
    ma5_ratio = _safe_div(ma5, closes)
    ma10_ratio = _safe_div(ma10, closes)
    ma20_ratio = _safe_div(ma20, closes)
    ma60_ratio = _safe_div(ma60, closes)

    # 动量
    rsi14 = _rsi(closes, 14)
    roc5 = np.zeros_like(closes)
    roc10 = np.zeros_like(closes)
    roc5[5:] = (closes[5:] / np.maximum(closes[:-5], 1e-9) - 1) * 100
    roc10[10:] = (closes[10:] / np.maximum(closes[:-10], 1e-9) - 1) * 100
    dif, dea, hist = _macd(closes)
    macd_dif = dif / np.maximum(np.abs(closes), 1e-9) * 100   # 归一化
    macd_hist = hist / np.maximum(np.abs(closes), 1e-9) * 100

    # 波动
    std5 = _rolling_std(pct, 5)
    std20 = _rolling_std(pct, 20)
    atr14 = _atr(highs, lows, closes, 14) / np.maximum(closes, 1e-9) * 100
    boll_pos = _bollinger_pos(closes, 20, 2.0)

    # 量价
    vol_ma5 = _rolling_mean(vols, 5)
    vol_ratio_5d = _safe_div(vols, np.maximum(vol_ma5, 1e-9))
    turnover_proxy = pct * vol_log / 100.0

    # 滞后
    pct_lag1 = np.roll(pct, 1); pct_lag1[0] = 0
    pct_lag2 = np.roll(pct, 2); pct_lag2[:2] = 0
    pct_lag3 = np.roll(pct, 3); pct_lag3[:3] = 0

    # 拼接（顺序对应 TECH_FEATURES）
    feat = np.stack([
        closes,            # 0 价格
        high_low_ratio,
        typical_ratio,
        close_to_ma5,
        close_to_ma20,

        ma5_ratio,         # 5 均线
        ma10_ratio,
        ma20_ratio,
        ma60_ratio,

        rsi14,             # 9 动量
        roc5,
        roc10,
        macd_dif,
        macd_hist,

        std5,              # 14 波动
        std20,
        atr14,
        boll_pos,

        vol_log,           # 18 量价
        vol_ratio_5d,
        turnover_proxy,

        pct,               # 21 时序
        pct_lag1,
        pct_lag2,
        pct_lag3,
    ], axis=1)

    # 替换 NaN/Inf（早期窗口边界可能产生）
    feat = np.nan_to_num(feat, nan=0.0, posinf=0.0, neginf=0.0)
    return feat, dates, TECH_FEATURES


# ============================================================
# 数据集构造
# ============================================================
def make_dataset(
    bars: List[Dict],
    window_size: int = 20,
    train_ratio: float = 0.8,
    flatten: bool = True,
    feature_set: str = "tech",
) -> Dict:
    """构造监督学习数据集。

    Args:
        bars: 日线列表（按日期升序）
        window_size: 滑动窗口长度
        train_ratio: 训练集占比
        flatten: True → MLP/线性 用平铺 (N, W*F)；False → 序列 (N, W, F)
        feature_set: 'basic' (5 维兼容) / 'tech' (25 维默认)
    """
    if not bars or len(bars) < window_size + 5:
        raise ValueError(f"数据样本不足，至少需要 {window_size + 5} 个交易日")

    feat, dates, feat_names = _build_feature_matrix(bars, feature_set=feature_set)
    T, F = feat.shape

    # === 关键修复：先按时间切训练/测试，再用训练段拟合 scaler，避免数据泄漏 ===
    # 训练样本数（在窗口化之后才知道精确数量，这里用近似切点）
    n_total_after_window = T - window_size
    if n_total_after_window < 5:
        raise ValueError(f"窗口化后样本太少：{n_total_after_window}")
    n_train_approx = max(1, int(n_total_after_window * train_ratio))
    train_end_idx = window_size + n_train_approx          # 训练段 end（不含）
    scaler = FeatureScaler().fit(feat[:train_end_idx])
    feat_n = scaler.transform(feat)

    # 滑动窗口：用 [t-W, t-1] 预测 t 的 close
    X_seq, y_seq, y_seq_real, target_dates, prev_closes = [], [], [], [], []
    for t in range(window_size, T):
        X_seq.append(feat_n[t - window_size : t])
        y_seq.append(feat_n[t, 0])
        y_seq_real.append(feat[t, 0])
        target_dates.append(dates[t])
        prev_closes.append(feat[t - 1, 0])         # 用于方向评估

    X_seq = np.array(X_seq, dtype=np.float64)
    y_seq = np.array(y_seq, dtype=np.float64)
    y_seq_real = np.array(y_seq_real, dtype=np.float64)
    prev_closes = np.array(prev_closes, dtype=np.float64)

    n = len(X_seq)
    n_train = max(1, int(n * train_ratio))
    X_train_seq, X_test_seq = X_seq[:n_train], X_seq[n_train:]
    y_train, y_test = y_seq[:n_train], y_seq[n_train:]
    y_train_real, y_test_real = y_seq_real[:n_train], y_seq_real[n_train:]
    prev_train, prev_test = prev_closes[:n_train], prev_closes[n_train:]
    dates_train, dates_test = target_dates[:n_train], target_dates[n_train:]

    if flatten:
        X_train = X_train_seq.reshape(n_train, -1)
        X_test = X_test_seq.reshape(n - n_train, -1) if n > n_train else np.zeros((0, window_size * F))
    else:
        X_train = X_train_seq
        X_test = X_test_seq

    return {
        "X_train": X_train,
        "y_train": y_train,
        "X_test": X_test,
        "y_test": y_test,
        "real_train_y": y_train_real,
        "real_test_y": y_test_real,
        "prev_train_close": prev_train,
        "prev_test_close": prev_test,
        "dates_train": dates_train,
        "dates_test": dates_test,
        "scaler": scaler,
        "n_train": n_train,
        "n_test": n - n_train,
        "window_size": window_size,
        "n_features": F,
        "feature_names": feat_names,
        "feature_set": feature_set,
        "feat_n": feat_n,
        "all_dates": dates,
    }


def build_next_window(feat_n: np.ndarray, window_size: int, flatten: bool) -> np.ndarray:
    last = feat_n[-window_size:]
    if flatten:
        return last.reshape(1, -1)
    return last.reshape(1, window_size, -1)
