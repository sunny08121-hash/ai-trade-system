"""策略管理 + Pipeline + 多账号对比 API。"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.backtest.pipeline_engine import run_pipeline
from app.database import get_db
from app.models import (
    Pipeline, PipelineRun, SelectionStrategy, TradingStrategy,
)

router = APIRouter(prefix="/api", tags=["pipelines"])


# ============ 选股策略 ============
class SelectionIn(BaseModel):
    name: str
    description: Optional[str] = None
    body: Dict[str, Any] = Field(..., description="包含 pool / filters / max_count")


class SelectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: Optional[str] = None
    body_json: str


@router.get("/selections", response_model=List[SelectionOut])
def list_selections(db: Session = Depends(get_db)):
    return db.query(SelectionStrategy).order_by(SelectionStrategy.id.desc()).all()


@router.post("/selections", response_model=SelectionOut)
def create_selection(req: SelectionIn, db: Session = Depends(get_db)):
    s = SelectionStrategy(name=req.name, description=req.description,
                          body_json=json.dumps(req.body, ensure_ascii=False))
    db.add(s); db.commit(); db.refresh(s)
    return s


@router.delete("/selections/{sid}")
def delete_selection(sid: int, db: Session = Depends(get_db)):
    s = db.query(SelectionStrategy).filter(SelectionStrategy.id == sid).first()
    if not s: raise HTTPException(404, "not found")
    db.delete(s); db.commit()
    return {"success": True}


# ============ 交易策略 ============
class TradingIn(BaseModel):
    name: str
    description: Optional[str] = None
    body: Dict[str, Any] = Field(..., description="StrategyRule: type / params / description")
    template_key: Optional[str] = None


class TradingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: Optional[str] = None
    body_json: str
    template_key: Optional[str] = None


@router.get("/tradings", response_model=List[TradingOut])
def list_tradings(db: Session = Depends(get_db)):
    return db.query(TradingStrategy).order_by(TradingStrategy.id.desc()).all()


@router.post("/tradings", response_model=TradingOut)
def create_trading(req: TradingIn, db: Session = Depends(get_db)):
    t = TradingStrategy(name=req.name, description=req.description,
                        body_json=json.dumps(req.body, ensure_ascii=False),
                        template_key=req.template_key)
    db.add(t); db.commit(); db.refresh(t)
    return t


@router.delete("/tradings/{tid}")
def delete_trading(tid: int, db: Session = Depends(get_db)):
    t = db.query(TradingStrategy).filter(TradingStrategy.id == tid).first()
    if not t: raise HTTPException(404, "not found")
    db.delete(t); db.commit()
    return {"success": True}


# ============ Pipeline ============
class PipelineIn(BaseModel):
    name: str
    description: Optional[str] = None
    body: Dict[str, Any] = Field(..., description="account_id, selection_id?, ts_codes?, trading_ids[], start_date, end_date")


class PipelineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: Optional[str] = None
    body_json: str


@router.get("/pipelines", response_model=List[PipelineOut])
def list_pipelines(db: Session = Depends(get_db)):
    return db.query(Pipeline).order_by(Pipeline.id.desc()).all()


@router.post("/pipelines", response_model=PipelineOut)
def create_pipeline(req: PipelineIn, db: Session = Depends(get_db)):
    p = Pipeline(name=req.name, description=req.description,
                 body_json=json.dumps(req.body, ensure_ascii=False))
    db.add(p); db.commit(); db.refresh(p)
    return p


@router.delete("/pipelines/{pid}")
def delete_pipeline(pid: int, db: Session = Depends(get_db)):
    p = db.query(Pipeline).filter(Pipeline.id == pid).first()
    if not p: raise HTTPException(404, "not found")
    db.delete(p); db.commit()
    return {"success": True}


@router.post("/pipelines/{pid}/run")
def run_pipeline_api(pid: int, db: Session = Depends(get_db)):
    p = db.query(Pipeline).filter(Pipeline.id == pid).first()
    if not p:
        raise HTTPException(404, "pipeline not found")
    try:
        runs = run_pipeline(db, p)
    except Exception as e:
        raise HTTPException(500, str(e))
    return {
        "success": True,
        "run_count": len(runs),
        "run_ids": [r.id for r in runs],
        "runs": [
            {
                "id": r.id,
                "name": r.name,
                "account_id": r.account_id,
                "total_return": r.total_return,
                "annual_return": r.annual_return,
                "max_drawdown": r.max_drawdown,
                "sharpe": r.sharpe,
                "trade_count": r.trade_count,
                "final_value": r.final_value,
            } for r in runs
        ]
    }


# ============ Pipeline 运行记录 ============
@router.get("/pipeline_runs")
def list_runs(
    pipeline_id: Optional[int] = None,
    account_id: Optional[int] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    q = db.query(PipelineRun)
    if pipeline_id is not None:
        q = q.filter(PipelineRun.pipeline_id == pipeline_id)
    if account_id is not None:
        q = q.filter(PipelineRun.account_id == account_id)
    rows = q.order_by(PipelineRun.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "pipeline_id": r.pipeline_id,
            "account_id": r.account_id,
            "name": r.name,
            "start_date": str(r.start_date) if r.start_date else None,
            "end_date": str(r.end_date) if r.end_date else None,
            "initial_cash": r.initial_cash,
            "final_value": r.final_value,
            "total_return": r.total_return,
            "annual_return": r.annual_return,
            "max_drawdown": r.max_drawdown,
            "sharpe": r.sharpe,
            "win_rate": r.win_rate,
            "trade_count": r.trade_count,
            "created_at": str(r.created_at) if r.created_at else None,
        } for r in rows
    ]


@router.get("/pipeline_runs/{rid}")
def get_run(rid: int, db: Session = Depends(get_db)):
    r = db.query(PipelineRun).filter(PipelineRun.id == rid).first()
    if not r: raise HTTPException(404, "not found")
    return {
        "id": r.id, "name": r.name,
        "pipeline_id": r.pipeline_id, "account_id": r.account_id,
        "initial_cash": r.initial_cash, "final_value": r.final_value,
        "total_return": r.total_return, "annual_return": r.annual_return,
        "max_drawdown": r.max_drawdown, "sharpe": r.sharpe, "win_rate": r.win_rate,
        "trade_count": r.trade_count,
        "trades": json.loads(r.trades_json or "[]"),
        "equity_curve": json.loads(r.equity_curve_json or "[]"),
        "report_md": r.report_md or "",
    }


class CompareReq(BaseModel):
    run_ids: List[int]


@router.post("/pipeline_runs/compare")
def compare_runs(req: CompareReq, db: Session = Depends(get_db)):
    """对比多个 run 的净值曲线 + 指标。"""
    rows = db.query(PipelineRun).filter(PipelineRun.id.in_(req.run_ids)).all()
    return [
        {
            "id": r.id, "name": r.name,
            "account_id": r.account_id, "initial_cash": r.initial_cash,
            "final_value": r.final_value,
            "total_return": r.total_return, "annual_return": r.annual_return,
            "max_drawdown": r.max_drawdown, "sharpe": r.sharpe, "win_rate": r.win_rate,
            "trade_count": r.trade_count,
            "equity_curve": json.loads(r.equity_curve_json or "[]"),
        } for r in rows
    ]
