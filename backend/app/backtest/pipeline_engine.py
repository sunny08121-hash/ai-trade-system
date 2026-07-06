"""策略组合（Pipeline）回测引擎。

支持：
- 一个账号 × 多个标的（已选定 OR 通过选股策略动态生成）× 多个交易策略
- 多账号并行（每个账号独立资金/手续费/风控）
- 输出每个 (账号, 交易策略) 组合的独立净值曲线，便于对比
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.backtest.engine import run_backtest
from app.models import (
    Account, Pipeline, PipelineRun, SelectionStrategy, TradingStrategy,
)
from app.report.generator import render
from app.schemas import BacktestRequest, StrategyRule
from app.screener.engine import run_screen

logger = logging.getLogger(__name__)


def _to_date_str(s: str) -> str:
    return str(s).replace("-", "")[:8]


def resolve_ts_codes(
    db: Session,
    pipeline_body: Dict[str, Any],
) -> List[str]:
    """根据 pipeline 配置确定回测标的。

    优先级：直接指定 ts_codes > selection_id（选股策略）
    """
    direct = pipeline_body.get("ts_codes") or []
    if direct:
        return list(direct)

    sel_id = pipeline_body.get("selection_id")
    if sel_id:
        sel = db.query(SelectionStrategy).filter(SelectionStrategy.id == sel_id).first()
        if not sel:
            raise ValueError(f"选股策略 {sel_id} 不存在")
        body = json.loads(sel.body_json)
        filters = dict(body.get("filters") or {})
        if body.get("pool") and "pool" not in filters:
            filters["pool"] = body["pool"]
        if body.get("max_count"):
            filters["limit"] = int(body["max_count"])
        rows = run_screen(db, filters)
        return [r["ts_code"] for r in rows]

    raise ValueError("Pipeline 必须指定 ts_codes 或 selection_id")


def run_pipeline(
    db: Session,
    pipeline: Pipeline,
) -> List[PipelineRun]:
    """执行 Pipeline，对每个交易策略产出一条 PipelineRun。"""
    body = json.loads(pipeline.body_json)

    account_id = int(body["account_id"])
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise ValueError(f"账号 {account_id} 不存在")

    trading_ids = body.get("trading_ids") or []
    if not trading_ids:
        raise ValueError("Pipeline 至少需要一个交易策略")
    trading_strategies: List[TradingStrategy] = (
        db.query(TradingStrategy).filter(TradingStrategy.id.in_(trading_ids)).all()
    )
    if not trading_strategies:
        raise ValueError("交易策略未找到")

    ts_codes = resolve_ts_codes(db, body)
    if not ts_codes:
        raise ValueError("未解析到任何标的")

    start_date = _to_date_str(body.get("start_date") or "20240101")
    end_date = _to_date_str(body.get("end_date") or datetime.now().strftime("%Y%m%d"))

    runs: List[PipelineRun] = []

    for ts in trading_strategies:
        rule_dict = json.loads(ts.body_json)
        rule = StrategyRule(
            type=rule_dict.get("type", "buy_hold"),
            params=rule_dict.get("params", {}),
            description=rule_dict.get("description", ""),
        )

        req = BacktestRequest(
            rule=rule,
            ts_codes=ts_codes,
            start_date=start_date,
            end_date=end_date,
            initial_cash=account.initial_cash,
            commission=account.commission,
            slippage=account.slippage,
            strategy_name=f"{account.name} × {ts.name}",
        )

        resp = run_backtest(db, req)
        if not resp.success:
            logger.warning(f"Pipeline run {pipeline.name} / {ts.name} failed: {resp.message}")
            continue

        resp.report_md = render(req, resp)

        run = PipelineRun(
            pipeline_id=pipeline.id,
            account_id=account_id,
            name=f"{account.name} × {ts.name}",
            start_date=datetime.strptime(start_date, "%Y%m%d").date(),
            end_date=datetime.strptime(end_date, "%Y%m%d").date(),
            initial_cash=resp.initial_cash,
            final_value=resp.final_value,
            total_return=resp.total_return,
            annual_return=resp.annual_return,
            max_drawdown=resp.max_drawdown,
            sharpe=resp.sharpe,
            win_rate=resp.win_rate,
            trade_count=resp.trade_count,
            trades_json=json.dumps([t.model_dump() for t in resp.trades], ensure_ascii=False),
            equity_curve_json=json.dumps([p.model_dump() for p in resp.equity_curve], ensure_ascii=False),
            report_md=resp.report_md,
        )
        db.add(run)
        runs.append(run)

    db.commit()
    for r in runs:
        db.refresh(r)
    return runs
