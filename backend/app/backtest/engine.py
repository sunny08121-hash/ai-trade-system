"""日级别回测引擎。

三种信号语义：
1. 0/1 整数（普通策略）：转换 0→1 全仓买入、1→0 全部卖出
2. 0.0~1.0 浮点（如 grid）：表示目标仓位比例，按差额加仓/减仓
3. DataFrame.buy_amount（dca）：当日定额买入

简化：以收盘价成交，commission 单边手续费，slippage 滑点。
多标的等权切分初始资金。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.data.data_service import query_bars_df
from app.schemas import (
    BacktestRequest,
    BacktestResponse,
    EquityPoint,
    StrategyRule,
    TradeRecord,
)
from app.strategy.builtin import generate_signals


@dataclass
class _Position:
    shares: float = 0.0
    avg_cost: float = 0.0


def _load_panel(
    db: Session, ts_codes: List[str], start_date: str, end_date: str
) -> Tuple[pd.DataFrame, Dict[str, pd.DataFrame]]:
    raw: Dict[str, pd.DataFrame] = {}
    closes: Dict[str, pd.Series] = {}
    for code in ts_codes:
        df = query_bars_df(db, code, start_date, end_date)
        if df.empty:
            continue
        raw[code] = df
        closes[code] = df["close"]
    if not closes:
        return pd.DataFrame(), {}
    panel = pd.DataFrame(closes).sort_index().ffill()
    return panel, raw


def _metrics(
    equity: pd.Series, initial_cash: float, trade_count: int, wins: int
) -> Dict[str, float]:
    if len(equity) < 2:
        return {"total_return": 0.0, "annual_return": 0.0, "max_drawdown": 0.0, "sharpe": 0.0, "win_rate": 0.0}

    final = float(equity.iloc[-1])
    total_return = final / initial_cash - 1
    days = (equity.index[-1] - equity.index[0]).days
    years = max(days / 365.25, 1 / 365.25)
    annual_return = (1 + total_return) ** (1 / years) - 1 if (1 + total_return) > 0 else -1.0

    daily_ret = equity.pct_change().dropna()
    sharpe = float(daily_ret.mean() / daily_ret.std() * np.sqrt(252)) if daily_ret.std() > 0 else 0.0

    cummax = equity.cummax()
    drawdown = (equity - cummax) / cummax
    max_drawdown = float(drawdown.min())

    win_rate = (wins / trade_count) if trade_count > 0 else 0.0

    return {
        "total_return": float(total_return),
        "annual_return": float(annual_return),
        "max_drawdown": float(max_drawdown),
        "sharpe": float(sharpe),
        "win_rate": float(win_rate),
    }


def run_backtest(db: Session, req: BacktestRequest) -> BacktestResponse:
    panel, raw = _load_panel(db, req.ts_codes, req.start_date, req.end_date)
    if panel.empty:
        return BacktestResponse(
            success=False,
            initial_cash=req.initial_cash,
            message="所选标的本地暂无数据，请先到「数据中心」同步。",
        )

    # 为每只标的生成信号
    signals: Dict[str, object] = {}
    is_dca = (req.rule.type == "dca")
    for code, df in raw.items():
        signals[code] = generate_signals(df, req.rule)

    codes = list(panel.columns)
    n_codes = len(codes)
    cash_per_stock_init = req.initial_cash / n_codes
    cash = req.initial_cash
    positions: Dict[str, _Position] = {c: _Position() for c in codes}

    trades: List[TradeRecord] = []
    equity_points: List[EquityPoint] = []

    open_costs: Dict[str, float] = {}
    wins = 0
    closed_trades = 0
    prev_pos_ratio: Dict[str, float] = {c: 0.0 for c in codes}

    def _do_trade(code: str, ts, action: str, target_amount: float, price: float, reason: str):
        """target_amount > 0 表示买入金额；target_amount < 0 表示卖出金额（绝对值）。"""
        nonlocal cash, wins, closed_trades
        pos = positions[code]
        if action == "BUY":
            if target_amount <= 0 or price <= 0:
                return
            target_amount = min(target_amount, cash)
            if target_amount <= 0:
                return
            eff_price = price * (1 + req.slippage)
            shares = target_amount / eff_price
            fee = target_amount * req.commission
            cash -= (target_amount + fee)
            new_shares = pos.shares + shares
            if new_shares > 0:
                pos.avg_cost = (pos.avg_cost * pos.shares + target_amount) / new_shares
            pos.shares = new_shares
            open_costs[code] = pos.avg_cost
            trades.append(TradeRecord(
                date=ts.strftime("%Y-%m-%d"), ts_code=code, action="BUY",
                price=float(eff_price), shares=float(shares), amount=float(target_amount),
                cash_after=float(cash), reason=reason,
            ))
        elif action == "SELL":
            sell_shares = abs(target_amount) / price if price > 0 else 0
            sell_shares = min(sell_shares, pos.shares)
            if sell_shares <= 0:
                return
            eff_price = price * (1 - req.slippage)
            proceeds = sell_shares * eff_price
            fee = proceeds * req.commission
            cash += (proceeds - fee)
            cost = open_costs.get(code, pos.avg_cost) * sell_shares
            if proceeds - fee > cost:
                wins += 1
            closed_trades += 1
            trades.append(TradeRecord(
                date=ts.strftime("%Y-%m-%d"), ts_code=code, action="SELL",
                price=float(eff_price), shares=float(sell_shares), amount=float(proceeds),
                cash_after=float(cash), reason=reason,
            ))
            pos.shares -= sell_shares
            if pos.shares <= 1e-8:
                pos.shares = 0
                pos.avg_cost = 0
                open_costs.pop(code, None)

    for ts in panel.index:
        for code in codes:
            price = panel.at[ts, code]
            if pd.isna(price):
                continue
            sig = signals[code]

            # ---- DCA：每日检查买入金额 ----
            if is_dca and isinstance(sig, pd.DataFrame):
                if ts in sig.index:
                    amt = float(sig.loc[ts, "buy_amount"])
                    if amt > 0:
                        _do_trade(code, ts, "BUY", amt, float(price), "定投")
                continue

            # ---- 比例仓位（grid 等：sig 为 float Series）----
            if isinstance(sig, pd.Series) and sig.dtype == float:
                target_ratio = float(sig.loc[ts]) if ts in sig.index else 0.0
                prev_ratio = prev_pos_ratio[code]
                # 期望持仓金额 = 等权预算 * target_ratio
                target_value = cash_per_stock_init * target_ratio
                cur_value = positions[code].shares * float(price)
                diff = target_value - cur_value
                if diff > cash_per_stock_init * 0.01:  # 超过 1% 才动
                    _do_trade(code, ts, "BUY", diff, float(price), f"网格→{target_ratio:.0%}")
                elif diff < -cash_per_stock_init * 0.01:
                    _do_trade(code, ts, "SELL", -diff, float(price), f"网格→{target_ratio:.0%}")
                prev_pos_ratio[code] = target_ratio
                continue

            # ---- 普通 0/1 信号 ----
            if isinstance(sig, pd.Series):
                sig_now = int(sig.loc[ts]) if ts in sig.index else 0
                sig_prev = int(prev_pos_ratio[code])
                if sig_prev == 0 and sig_now == 1:
                    _do_trade(code, ts, "BUY", cash_per_stock_init, float(price), "信号 0→1 买入")
                elif sig_prev == 1 and sig_now == 0:
                    pos = positions[code]
                    if pos.shares > 0:
                        _do_trade(code, ts, "SELL", pos.shares * float(price), float(price), "信号 1→0 卖出")
                prev_pos_ratio[code] = float(sig_now)

        # 当日收盘后净值
        position_value = 0.0
        for code, pos in positions.items():
            price = panel.at[ts, code]
            if not pd.isna(price):
                position_value += pos.shares * float(price)
        equity_points.append(EquityPoint(
            date=ts.strftime("%Y-%m-%d"),
            value=float(cash + position_value),
            cash=float(cash),
            position_value=float(position_value),
        ))

    equity_series = pd.Series(
        [p.value for p in equity_points],
        index=pd.to_datetime([p.date for p in equity_points]),
    )

    metrics = _metrics(equity_series, req.initial_cash, closed_trades, wins)

    return BacktestResponse(
        success=True,
        initial_cash=req.initial_cash,
        final_value=float(equity_series.iloc[-1]) if len(equity_series) else req.initial_cash,
        total_return=metrics["total_return"],
        annual_return=metrics["annual_return"],
        max_drawdown=metrics["max_drawdown"],
        sharpe=metrics["sharpe"],
        win_rate=metrics["win_rate"],
        trade_count=len(trades),
        trades=trades,
        equity_curve=equity_points,
        report_md="",
        message="OK",
    )
