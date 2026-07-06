"""回测 API（V0.6：支持异步任务 + 历史记录 + 多策略对比）。"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.backtest.engine import run_backtest
from app.database import SessionLocal, get_db
from app.models import BacktestCompareCache, BacktestResult, BacktestTask
from app.report.generator import render
from app.schemas import BacktestRequest, BacktestResponse, StrategyRule

router = APIRouter(prefix="/api/backtest", tags=["backtest"])

logger = logging.getLogger(__name__)


def _to_date(s: str):
    s = s.replace("-", "")
    return datetime.strptime(s, "%Y%m%d").date()


def _summarize_codes(codes):
    if not codes:
        return ""
    if len(codes) == 1:
        return codes[0]
    return f"{codes[0]} 等 {len(codes)} 只"


# ============================== 同步执行（保留兼容） ==============================
@router.post("/run", response_model=BacktestResponse)
def run(req: BacktestRequest, db: Session = Depends(get_db)):
    try:
        resp = run_backtest(db, req)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    if not resp.success:
        return resp

    resp.report_md = render(req, resp)

    rec = BacktestResult(
        strategy_id=None,
        pool=",".join(req.ts_codes),
        start_date=_to_date(req.start_date),
        end_date=_to_date(req.end_date),
        initial_cash=req.initial_cash,
        final_value=resp.final_value,
        total_return=resp.total_return,
        annual_return=resp.annual_return,
        max_drawdown=resp.max_drawdown,
        sharpe=resp.sharpe,
        win_rate=resp.win_rate,
        trades_json=json.dumps([t.model_dump() for t in resp.trades], ensure_ascii=False),
        equity_curve_json=json.dumps([p.model_dump() for p in resp.equity_curve], ensure_ascii=False),
        report_md=resp.report_md,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    resp.id = rec.id
    return resp


@router.get("/{bid}", response_model=BacktestResponse)
def get_one(bid: int, db: Session = Depends(get_db)):
    rec = db.query(BacktestResult).filter(BacktestResult.id == bid).first()
    if not rec:
        raise HTTPException(status_code=404, detail="not found")

    return BacktestResponse(
        id=rec.id,
        success=True,
        initial_cash=rec.initial_cash,
        final_value=rec.final_value,
        total_return=rec.total_return,
        annual_return=rec.annual_return,
        max_drawdown=rec.max_drawdown,
        sharpe=rec.sharpe,
        win_rate=rec.win_rate,
        trade_count=len(json.loads(rec.trades_json or "[]")),
        trades=json.loads(rec.trades_json or "[]"),
        equity_curve=json.loads(rec.equity_curve_json or "[]"),
        report_md=rec.report_md or "",
        message="OK",
    )


# ============================== 异步任务 ==============================
def _run_task_in_background(task_id: int, req_dict: dict):
    """后台线程内部执行：开新 Session，更新 task 状态，落库 BacktestResult。"""
    db = SessionLocal()
    try:
        task = db.query(BacktestTask).filter(BacktestTask.id == task_id).first()
        if not task:
            return

        # === 标记开始 ===
        task.status = "running"
        task.started_at = datetime.utcnow()
        task.progress = 0.05
        task.progress_msg = "加载行情数据..."
        db.commit()

        try:
            req = BacktestRequest(**req_dict)
        except Exception as e:
            task.status = "failed"
            task.error = f"参数错误：{e}"
            task.finished_at = datetime.utcnow()
            db.commit()
            return

        # === 执行回测 ===
        try:
            task.progress = 0.2
            task.progress_msg = "执行回测引擎..."
            db.commit()

            resp = run_backtest(db, req)

            if not resp.success:
                task.status = "failed"
                task.error = resp.message or "回测失败（未知原因）"
                task.finished_at = datetime.utcnow()
                db.commit()
                return

            task.progress = 0.85
            task.progress_msg = "生成报告..."
            db.commit()

            resp.report_md = render(req, resp)

            # 落库 BacktestResult（与同步路径保持一致）
            rec = BacktestResult(
                strategy_id=None,
                pool=",".join(req.ts_codes),
                start_date=_to_date(req.start_date),
                end_date=_to_date(req.end_date),
                initial_cash=req.initial_cash,
                final_value=resp.final_value,
                total_return=resp.total_return,
                annual_return=resp.annual_return,
                max_drawdown=resp.max_drawdown,
                sharpe=resp.sharpe,
                win_rate=resp.win_rate,
                trades_json=json.dumps([t.model_dump() for t in resp.trades], ensure_ascii=False),
                equity_curve_json=json.dumps([p.model_dump() for p in resp.equity_curve], ensure_ascii=False),
                report_md=resp.report_md,
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)

            # === 标记成功 + 冗余指标 ===
            task.status = "succeeded"
            task.progress = 1.0
            task.progress_msg = "完成"
            task.result_id = rec.id
            task.final_value = resp.final_value
            task.total_return = resp.total_return
            task.annual_return = resp.annual_return
            task.max_drawdown = resp.max_drawdown
            task.sharpe = resp.sharpe
            task.trade_count = resp.trade_count
            task.finished_at = datetime.utcnow()
            db.commit()

        except Exception as e:
            logger.exception("backtest task %s failed", task_id)
            task.status = "failed"
            task.error = f"{type(e).__name__}: {e}"
            task.finished_at = datetime.utcnow()
            db.commit()
    finally:
        db.close()


@router.post("/run_async")
def run_async(req: BacktestRequest, db: Session = Depends(get_db)):
    """提交异步回测任务，立即返回 task_id。"""
    task = BacktestTask(
        name=req.strategy_name or "未命名策略",
        status="pending",
        progress=0.0,
        progress_msg="排队中",
        request_json=json.dumps(req.model_dump(), ensure_ascii=False),
        ts_codes_summary=_summarize_codes(req.ts_codes),
        start_date=_to_date(req.start_date),
        end_date=_to_date(req.end_date),
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # 启动后台线程（FastAPI 同步引擎下足够用）
    th = threading.Thread(
        target=_run_task_in_background,
        args=(task.id, req.model_dump()),
        daemon=True,
    )
    th.start()

    return {
        "success": True,
        "task_id": task.id,
        "status": task.status,
        "message": "任务已提交",
    }


# ============================== 多策略并行 ==============================
class MultiBacktestRequest(BaseModel):
    """一次提交多个策略，所有共享同一份标的/区间/资金。

    后端为每个 rule 各创建一条 BacktestTask，用同一个 batch_id 关联，
    便于前端做"多策略对比"。
    """
    rules: List[StrategyRule] = Field(..., min_length=1)
    strategy_names: Optional[List[str]] = None     # 与 rules 一一对应（可空：自动用 type）
    ts_codes: List[str] = Field(..., min_length=1)
    start_date: str
    end_date: str
    initial_cash: float = 100000
    commission: float = 0.0003
    slippage: float = 0.001


@router.post("/run_multi_async")
def run_multi_async(req: MultiBacktestRequest, db: Session = Depends(get_db)):
    """批量提交：每个 rule 创建一个 task，共享 batch_id。"""
    batch_id = f"batch_{int(datetime.utcnow().timestamp() * 1000)}"
    n = len(req.rules)
    created: List[dict] = []
    for idx, rule in enumerate(req.rules):
        name = (
            req.strategy_names[idx]
            if req.strategy_names and idx < len(req.strategy_names) and req.strategy_names[idx]
            else f"{rule.type}"
        )
        sub_req = BacktestRequest(
            rule=rule,
            ts_codes=req.ts_codes,
            start_date=req.start_date,
            end_date=req.end_date,
            initial_cash=req.initial_cash,
            commission=req.commission,
            slippage=req.slippage,
            strategy_name=name,
        )
        task = BacktestTask(
            name=name,
            status="pending",
            progress=0.0,
            progress_msg=f"批次 {batch_id[-6:]} · 排队中",
            request_json=json.dumps({**sub_req.model_dump(), "_batch_id": batch_id}, ensure_ascii=False),
            ts_codes_summary=_summarize_codes(sub_req.ts_codes),
            start_date=_to_date(sub_req.start_date),
            end_date=_to_date(sub_req.end_date),
            batch_id=batch_id,
            batch_size=n,
            batch_index=idx,
        )
        db.add(task)
        db.commit()
        db.refresh(task)

        th = threading.Thread(
            target=_run_task_in_background,
            args=(task.id, sub_req.model_dump()),
            daemon=True,
        )
        th.start()
        created.append({"task_id": task.id, "name": name, "type": rule.type})

    return {
        "success": True,
        "batch_id": batch_id,
        "task_count": len(created),
        "tasks": created,
        "message": f"已提交 {len(created)} 个策略任务",
    }


def _enrich_metrics(equity_curve: list, trades: list, initial_cash: float) -> dict:
    """从 equity_curve + trades 计算更多衍生指标。"""
    out: Dict[str, Any] = {
        "drawdown_curve": [],     # 每日回撤 %（与 equity_curve 等长）
        "monthly_returns": [],    # [{month: '2024-01', ret: 0.05}, ...]
        "volatility": 0.0,        # 年化波动率
        "calmar": 0.0,            # 卡玛比 = 年化收益 / |最大回撤|
        "best_trade_pnl": 0.0,    # 单笔最大盈利金额
        "worst_trade_pnl": 0.0,   # 单笔最大亏损金额
        "avg_holding_days": 0.0,  # 平均持仓天数
        "buy_trades": 0,
        "sell_trades": 0,
        "win_loss_ratio": 0.0,    # 平均盈利 / 平均亏损 绝对值
        "current_drawdown": 0.0,  # 期末回撤
        "peak_value": 0.0,        # 历史最高资产净值
        "peak_date": "",          # 最高净值出现的日期
        "peak_profit": 0.0,       # 最高浮盈金额（peak_value - initial_cash）
        "peak_return": 0.0,       # 最高浮盈百分比
        "final_value": 0.0,       # 最终资产净值
    }
    if not equity_curve:
        return out

    # 回撤序列 + 峰值
    peak = equity_curve[0]["value"]
    peak_date = equity_curve[0]["date"]
    dd_curve = []
    for p in equity_curve:
        v = p["value"]
        if v > peak:
            peak = v
            peak_date = p["date"]
        dd = (v - peak) / peak if peak > 0 else 0
        dd_curve.append({"date": p["date"], "drawdown": round(dd, 6)})
    out["drawdown_curve"] = dd_curve
    out["current_drawdown"] = dd_curve[-1]["drawdown"] if dd_curve else 0.0
    out["peak_value"] = round(peak, 2)
    out["peak_date"] = peak_date
    out["peak_profit"] = round(peak - initial_cash, 2)
    out["peak_return"] = round((peak - initial_cash) / initial_cash, 6) if initial_cash > 0 else 0.0
    out["final_value"] = round(equity_curve[-1]["value"], 2)

    # 月度收益（每月最后一天的 value 比上月）
    monthly: Dict[str, float] = {}
    for p in equity_curve:
        # date 形如 2024-01-15
        ym = p["date"][:7]
        monthly[ym] = p["value"]   # 不断覆盖，最后保留每月最后一日
    months = sorted(monthly.keys())
    monthly_rets = []
    prev_value = initial_cash
    for ym in months:
        ret = monthly[ym] / prev_value - 1 if prev_value > 0 else 0
        monthly_rets.append({"month": ym, "ret": round(ret, 6), "value": round(monthly[ym], 2)})
        prev_value = monthly[ym]
    out["monthly_returns"] = monthly_rets

    # 年化波动率：按日收益率算
    daily_rets = []
    for i in range(1, len(equity_curve)):
        v0 = equity_curve[i - 1]["value"]
        v1 = equity_curve[i]["value"]
        if v0 > 0:
            daily_rets.append(v1 / v0 - 1)
    if daily_rets:
        import math
        mean_r = sum(daily_rets) / len(daily_rets)
        var = sum((r - mean_r) ** 2 for r in daily_rets) / len(daily_rets)
        out["volatility"] = round(math.sqrt(var) * math.sqrt(252), 6)

    # 交易侧
    buy_trades = [t for t in trades if t.get("action") == "BUY"]
    sell_trades = [t for t in trades if t.get("action") == "SELL"]
    out["buy_trades"] = len(buy_trades)
    out["sell_trades"] = len(sell_trades)

    # 简化"单笔盈亏"：把买卖配对（FIFO）算出每对盈亏
    # 这里用近似：用 sell.amount - 之前累计 buy.amount/buy_shares 平均成本
    pnls: List[float] = []
    holding_days: List[int] = []
    by_code: Dict[str, list] = {}
    for t in trades:
        by_code.setdefault(t["ts_code"], []).append(t)
    from datetime import datetime as _dt
    for code, ts in by_code.items():
        # 维护一个 FIFO 队列（shares, price, date）
        queue: List[tuple] = []
        for t in ts:
            d = t["date"]
            try:
                dd = _dt.strptime(d, "%Y-%m-%d").date()
            except Exception:
                dd = None
            shares = t.get("shares", 0)
            price = t.get("price", 0)
            if t["action"] == "BUY":
                queue.append((shares, price, dd))
            else:
                # 卖出：从队列头部消耗
                rem = shares
                while rem > 1e-9 and queue:
                    bs, bp, bd = queue[0]
                    use = min(bs, rem)
                    pnl = (price - bp) * use
                    pnls.append(pnl)
                    if bd and dd:
                        holding_days.append((dd - bd).days)
                    if use >= bs:
                        queue.pop(0)
                    else:
                        queue[0] = (bs - use, bp, bd)
                    rem -= use
    if pnls:
        out["best_trade_pnl"] = round(max(pnls), 2)
        out["worst_trade_pnl"] = round(min(pnls), 2)
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p < 0]
        if wins and losses:
            avg_w = sum(wins) / len(wins)
            avg_l = abs(sum(losses) / len(losses))
            out["win_loss_ratio"] = round(avg_w / avg_l, 3) if avg_l > 0 else 0
    if holding_days:
        out["avg_holding_days"] = round(sum(holding_days) / len(holding_days), 1)

    # 卡玛比
    # 后续在 compare 里用 annual_return 和 max_drawdown 计算
    return out


@router.post("/compare")
def compare(payload: dict, db: Session = Depends(get_db)):
    """对比多个已完成的回测任务。

    入参：{ "task_ids": [1, 2, 3] }
    返回：每个任务的 metrics + equity_curve + 衍生指标（用于专业对比报告）
    """
    task_ids = payload.get("task_ids") or []
    if not task_ids or not isinstance(task_ids, list):
        raise HTTPException(status_code=400, detail="task_ids 必填且为数组")
    if len(task_ids) > 8:
        raise HTTPException(status_code=400, detail="一次最多对比 8 个任务")

    out: List[dict] = []
    for tid in task_ids:
        task = db.query(BacktestTask).filter(BacktestTask.id == tid).first()
        if not task:
            continue
        if task.status != "succeeded" or not task.result_id:
            out.append({
                "task_id": task.id,
                "name": task.name,
                "status": task.status,
                "error": task.error,
                "skip": True,
            })
            continue
        rec = db.query(BacktestResult).filter(BacktestResult.id == task.result_id).first()
        if not rec:
            continue

        equity_curve = json.loads(rec.equity_curve_json or "[]")
        trades = json.loads(rec.trades_json or "[]")
        enrich = _enrich_metrics(equity_curve, trades, rec.initial_cash)

        # 卡玛比
        if rec.max_drawdown and rec.max_drawdown < 0:
            enrich["calmar"] = round((rec.annual_return or 0) / abs(rec.max_drawdown), 3)

        # 解析策略类型（从 request_json 里取 rule.type）
        rule_type = ""
        try:
            req_obj = json.loads(task.request_json or "{}")
            rule_type = (req_obj.get("rule") or {}).get("type", "")
        except Exception:
            pass

        out.append({
            "task_id": task.id,
            "name": task.name,
            "rule_type": rule_type,
            "status": "succeeded",
            "result_id": rec.id,
            "initial_cash": rec.initial_cash,
            "final_value": rec.final_value,
            "total_return": rec.total_return,
            "annual_return": rec.annual_return,
            "max_drawdown": rec.max_drawdown,
            "sharpe": rec.sharpe,
            "win_rate": rec.win_rate,
            "trade_count": len(trades),
            "equity_curve": equity_curve,
            "trades": trades,
            "report_md": rec.report_md or "",
            **enrich,
            "skip": False,
        })
    return {"success": True, "items": out}


# ============================== AI 分析（多策略对比） ==============================
@router.post("/compare/analyze")
def compare_analyze(payload: dict, db: Session = Depends(get_db)):
    """让 LLM 基于多策略指标给出分析结论 + 操作建议。

    入参：{ "task_ids": [1,2,3], "force": false }
    返回：{ success, analysis_md, used_llm, cached }

    缓存逻辑：
    - cache_key = 排序后的 task_ids 用 - 拼接（与顺序无关）
    - 默认走缓存；force=true 或 缓存不存在 时调用 LLM
    """
    task_ids = payload.get("task_ids") or []
    force = bool(payload.get("force"))
    if not task_ids:
        raise HTTPException(status_code=400, detail="task_ids 必填")

    # === 缓存查找 ===
    cache_key = "-".join(str(x) for x in sorted(task_ids))
    cache = (
        db.query(BacktestCompareCache)
        .filter(BacktestCompareCache.cache_key == cache_key)
        .first()
    )
    if cache and not force:
        return {
            "success": True,
            "analysis_md": cache.analysis_md,
            "used_llm": bool(cache.used_llm),
            "cached": True,
            "cached_at": cache.updated_at.strftime("%Y-%m-%d %H:%M:%S") if cache.updated_at else None,
        }

    # 复用 compare 的数据
    items: List[dict] = []
    batch_id_hint: Optional[str] = None
    for tid in task_ids:
        task = db.query(BacktestTask).filter(BacktestTask.id == tid).first()
        if not task or task.status != "succeeded" or not task.result_id:
            continue
        if task.batch_id and not batch_id_hint:
            batch_id_hint = task.batch_id
        rec = db.query(BacktestResult).filter(BacktestResult.id == task.result_id).first()
        if not rec:
            continue
        equity_curve = json.loads(rec.equity_curve_json or "[]")
        trades = json.loads(rec.trades_json or "[]")
        enrich = _enrich_metrics(equity_curve, trades, rec.initial_cash)
        rule_type = ""
        try:
            req_obj = json.loads(task.request_json or "{}")
            rule_type = (req_obj.get("rule") or {}).get("type", "")
        except Exception:
            pass
        calmar = 0.0
        if rec.max_drawdown and rec.max_drawdown < 0:
            calmar = (rec.annual_return or 0) / abs(rec.max_drawdown)
        items.append({
            "name": task.name,
            "rule_type": rule_type,
            "total_return": rec.total_return,
            "annual_return": rec.annual_return,
            "max_drawdown": rec.max_drawdown,
            "sharpe": rec.sharpe,
            "calmar": round(calmar, 3),
            "win_rate": rec.win_rate,
            "trade_count": len(trades),
            "volatility": enrich["volatility"],
            "win_loss_ratio": enrich["win_loss_ratio"],
            "avg_holding_days": enrich["avg_holding_days"],
            "best_trade_pnl": enrich["best_trade_pnl"],
            "worst_trade_pnl": enrich["worst_trade_pnl"],
        })

    if not items:
        raise HTTPException(status_code=400, detail="没有有效的任务可分析")

    # 构建 LLM Prompt
    summary_lines = []
    for it in items:
        summary_lines.append(
            f"- {it['name']}（{it['rule_type']}）: "
            f"总收益 {(it['total_return'] or 0)*100:+.2f}%, "
            f"年化 {(it['annual_return'] or 0)*100:+.2f}%, "
            f"最大回撤 {(it['max_drawdown'] or 0)*100:+.2f}%, "
            f"夏普 {it['sharpe'] or 0:.2f}, "
            f"卡玛 {it['calmar']:.2f}, "
            f"胜率 {(it['win_rate'] or 0)*100:.1f}%, "
            f"盈亏比 {it['win_loss_ratio']:.2f}, "
            f"交易次数 {it['trade_count']}, "
            f"年化波动 {it['volatility']*100:.1f}%, "
            f"平均持仓 {it['avg_holding_days']:.0f} 天"
        )
    summary = "\n".join(summary_lines)

    system_prompt = """你是一名资深量化交易分析师，需要基于多策略回测对比数据，输出一份**专业、犀利、有洞察力**的对比分析报告（中文，Markdown 格式）。

要求：
1. 报告结构清晰，使用 Markdown 三级标题分节
2. 每节给出**数据驱动**的判断，引用具体指标
3. 结论要犀利、可执行，避免空话
4. 输出必须包含以下章节（按顺序）：
   - ### 🏆 策略表现总评
   - ### 📊 收益与风险维度对比
   - ### ⚖️ 策略风格剖析（趋势/震荡/动量等不同风格的适应场景）
   - ### 🎯 实战操作建议
   - ### ⚠️ 风险提示

直接输出 Markdown，不要 ```markdown 代码块包裹。"""

    user_prompt = f"以下是 {len(items)} 个策略在同一标的、同一区间下的回测结果：\n\n{summary}\n\n请输出对比分析报告。"

    analysis_md: str = ""
    used_llm: bool = False
    llm_error: Optional[str] = None
    try:
        from app.llm.client import chat_text
        analysis_md = chat_text(system_prompt, user_prompt, temperature=0.4)
        used_llm = True
    except Exception as e:
        logger.warning("LLM 分析失败，回退到规则分析: %s", e)
        analysis_md = _rule_based_analysis(items)
        used_llm = False
        llm_error = str(e)

    # === 写入缓存（覆盖旧值）===
    if cache:
        cache.analysis_md = analysis_md
        cache.used_llm = used_llm
        cache.task_ids = ",".join(str(x) for x in task_ids)
        if batch_id_hint:
            cache.batch_id = batch_id_hint
    else:
        cache = BacktestCompareCache(
            cache_key=cache_key,
            task_ids=",".join(str(x) for x in task_ids),
            batch_id=batch_id_hint,
            analysis_md=analysis_md,
            used_llm=used_llm,
        )
        db.add(cache)
    try:
        db.commit()
    except Exception as e:
        db.rollback()
        logger.warning("缓存 AI 分析失败: %s", e)

    resp = {
        "success": True,
        "analysis_md": analysis_md,
        "used_llm": used_llm,
        "cached": False,
    }
    if llm_error:
        resp["llm_error"] = llm_error
    return resp


def _rule_based_analysis(items: List[dict]) -> str:
    """LLM 不可用时的兜底：基于规则生成简单分析。"""
    if not items:
        return "无可分析数据"
    sorted_items = sorted(items, key=lambda x: x["total_return"] or 0, reverse=True)
    best = sorted_items[0]
    worst = sorted_items[-1]
    lines = []
    lines.append(f"### 🏆 策略表现总评\n")
    lines.append(
        f"在本次对比的 **{len(items)}** 个策略中，**{best['name']}** 以 "
        f"**{(best['total_return'] or 0)*100:+.2f}%** 的总收益位居榜首，"
        f"夏普比率 {best['sharpe'] or 0:.2f}，最大回撤 {(best['max_drawdown'] or 0)*100:+.2f}%。\n"
    )
    if len(items) >= 2:
        lines.append(
            f"表现最差的是 **{worst['name']}**，总收益 **{(worst['total_return'] or 0)*100:+.2f}%**，"
            f"与最优策略相差 **{((best['total_return'] or 0) - (worst['total_return'] or 0))*100:.2f}** 个百分点。\n"
        )
    lines.append(f"\n### 📊 收益与风险维度对比\n")
    for it in sorted_items:
        risk_grade = "✅ 低风险" if (it['max_drawdown'] or 0) > -0.1 else ("⚠️ 中风险" if (it['max_drawdown'] or 0) > -0.2 else "🔴 高风险")
        sharpe_grade = "优秀" if (it['sharpe'] or 0) >= 1.5 else ("良好" if (it['sharpe'] or 0) >= 1 else ("一般" if (it['sharpe'] or 0) >= 0 else "较差"))
        lines.append(f"- **{it['name']}**: 风险等级 {risk_grade}, 夏普 {sharpe_grade}, 卡玛 {it['calmar']:.2f}")

    lines.append(f"\n### ⚖️ 策略风格剖析\n")
    for it in items:
        rt = it.get("rule_type") or "未知"
        style_map = {
            "ma_cross": "趋势跟踪", "macd": "趋势跟踪", "breakout": "趋势突破",
            "rsi": "均值回归", "kdj": "震荡反转", "boll": "震荡反转",
            "grid": "网格震荡", "dca": "定投积累",
        }
        style = style_map.get(rt, "复合")
        lines.append(f"- **{it['name']}**（{rt}）：风格偏【{style}】，平均持仓 {it['avg_holding_days']:.0f} 天，全程交易 {it['trade_count']} 次")

    lines.append(f"\n### 🎯 实战操作建议\n")
    lines.append(f"- ✅ **首选**：**{best['name']}** —— 综合得分最高，适合作为主力配置\n")
    if best['sharpe'] and best['sharpe'] < 1:
        lines.append("- ⚠️ 但请注意：最优策略的夏普 < 1，意味着风险调整后的收益并不出色，不建议大仓位\n")
    if (best['max_drawdown'] or 0) < -0.2:
        lines.append("- ⚠️ 最大回撤超过 20%，建议搭配仓位管理（如分批建仓、ATR 跟踪止损）\n")
    if best['win_rate'] and best['win_rate'] < 0.4:
        lines.append("- 💡 胜率较低（<40%），属于「高赔率低胜率」模式，需严格执行止损/止盈\n")

    lines.append(f"\n### ⚠️ 风险提示\n")
    lines.append("- 本回测结果基于历史数据，未来表现可能因市场风格切换而有显著差异")
    lines.append("- 建议在不同市场阶段（牛/熊/震荡）分别回测以验证鲁棒性")
    lines.append("- 实盘前请用小资金做模拟盘验证 1~3 个月")

    return "\n".join(lines)


def _task_to_dict(task: BacktestTask) -> dict:
    return {
        "id": task.id,
        "name": task.name,
        "status": task.status,
        "progress": task.progress or 0.0,
        "progress_msg": task.progress_msg or "",
        "result_id": task.result_id,
        "error": task.error,
        "ts_codes_summary": task.ts_codes_summary,
        "start_date": task.start_date.strftime("%Y-%m-%d") if task.start_date else None,
        "end_date": task.end_date.strftime("%Y-%m-%d") if task.end_date else None,
        "final_value": task.final_value,
        "total_return": task.total_return,
        "annual_return": task.annual_return,
        "max_drawdown": task.max_drawdown,
        "sharpe": task.sharpe,
        "trade_count": task.trade_count,
        "batch_id": task.batch_id,
        "batch_size": task.batch_size,
        "batch_index": task.batch_index,
        "created_at": task.created_at.strftime("%Y-%m-%d %H:%M:%S") if task.created_at else None,
        "started_at": task.started_at.strftime("%Y-%m-%d %H:%M:%S") if task.started_at else None,
        "finished_at": task.finished_at.strftime("%Y-%m-%d %H:%M:%S") if task.finished_at else None,
    }


@router.get("/tasks/list")
def list_tasks(
    status: Optional[str] = None,
    keyword: Optional[str] = Query(None, description="按策略名 / 标的代码模糊搜索"),
    rule_type: Optional[str] = Query(None, description="按策略类型过滤，如 ma_cross"),
    start_from: Optional[str] = Query(None, description="提交时间起 YYYY-MM-DD"),
    start_to: Optional[str] = Query(None, description="提交时间止 YYYY-MM-DD"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=200),
    grouped: bool = Query(True, description="是否按 batch_id 折叠多策略对比为单行"),
    db: Session = Depends(get_db),
):
    """分页列出回测任务（支持过滤搜索）。

    grouped=true 时：同一 batch_id 的多策略任务合并成一行返回（kind=batch），
    单独任务正常显示（kind=single）。前端展开 batch 行可看到子任务详情。

    过滤参数会先作用在 task 级别：keyword 匹配 name 或 ts_codes_summary；
    rule_type 通过 request_json LIKE 命中（如 \"ma_cross\"）。
    """
    # === 通用过滤构造器 ===
    def _apply_filters(q):
        if status:
            q = q.filter(BacktestTask.status == status)
        if keyword:
            k = f"%{keyword}%"
            q = q.filter(or_(
                BacktestTask.name.ilike(k),
                BacktestTask.ts_codes_summary.ilike(k),
            ))
        if rule_type:
            # rule.type 存在 request_json 里，用 LIKE 近似匹配（容忍空格）
            q = q.filter(or_(
                BacktestTask.request_json.like(f'%"type":"{rule_type}"%'),
                BacktestTask.request_json.like(f'%"type": "{rule_type}"%'),
            ))
        if start_from:
            try:
                df = datetime.strptime(start_from, "%Y-%m-%d")
                q = q.filter(BacktestTask.created_at >= df)
            except ValueError:
                pass
        if start_to:
            try:
                dt = datetime.strptime(start_to, "%Y-%m-%d")
                # 包含当天
                dt_end = dt.replace(hour=23, minute=59, second=59)
                q = q.filter(BacktestTask.created_at <= dt_end)
            except ValueError:
                pass
        return q

    if not grouped:
        q = _apply_filters(db.query(BacktestTask))
        total = q.count()
        rows = (
            q.order_by(BacktestTask.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        active_count = (
            db.query(BacktestTask)
            .filter(BacktestTask.status.in_(["running", "pending"]))
            .count()
        )
        items = [{**_task_to_dict(r), "kind": "single"} for r in rows]
        return {
            "total": total, "page": page, "page_size": page_size,
            "active_count": active_count, "items": items,
        }

    # === 折叠模式 ===
    q = _apply_filters(db.query(BacktestTask))
    # 多取一些以便聚合后凑够 page_size
    fetch_limit = max(page * page_size * 6, 200)
    raw = (
        q.order_by(BacktestTask.created_at.desc())
        .limit(fetch_limit)
        .all()
    )

    seen_batches: Dict[str, List[BacktestTask]] = {}
    singletons: List[BacktestTask] = []
    order_keys: List[Any] = []
    for t in raw:
        if t.batch_id:
            if t.batch_id not in seen_batches:
                seen_batches[t.batch_id] = []
                order_keys.append(("batch", t.batch_id))
            seen_batches[t.batch_id].append(t)
        else:
            singletons.append(t)
            order_keys.append(("single", t.id))

    def _build_batch_row(batch_id: str, members: List[BacktestTask]) -> dict:
        members_sorted = sorted(members, key=lambda m: (m.batch_index if m.batch_index is not None else 0))
        statuses = [m.status for m in members_sorted]
        agg_status = (
            "failed"   if all(s == "failed" for s in statuses) else
            "running"  if any(s in ("running", "pending") for s in statuses) else
            "succeeded"
        )
        if agg_status == "running":
            done = sum(1 for s in statuses if s in ("succeeded", "failed"))
            progress = done / len(statuses) if statuses else 0.0
            progress_msg = f"已完成 {done}/{len(statuses)}"
        elif agg_status == "succeeded":
            ok_n = sum(1 for s in statuses if s == "succeeded")
            progress = 1.0
            progress_msg = f"全部完成（{ok_n} 成功 / {len(statuses) - ok_n} 失败）" if ok_n < len(statuses) else f"{ok_n} 个策略全部完成"
        else:
            progress = 1.0
            progress_msg = f"全部失败（{len(statuses)} 个）"

        ok_members = [m for m in members_sorted if m.status == "succeeded" and m.total_return is not None]
        best = max(ok_members, key=lambda m: m.total_return) if ok_members else None
        worst = min(ok_members, key=lambda m: m.total_return) if ok_members else None

        head = members_sorted[0]
        return {
            "kind": "batch",
            "batch_id": batch_id,
            "id": f"batch:{batch_id}",
            "name": f"🔬 多策略对比（{len(members_sorted)} 个）",
            "status": agg_status,
            "progress": progress,
            "progress_msg": progress_msg,
            "ts_codes_summary": head.ts_codes_summary,
            "start_date": head.start_date.strftime("%Y-%m-%d") if head.start_date else None,
            "end_date": head.end_date.strftime("%Y-%m-%d") if head.end_date else None,
            "created_at": head.created_at.strftime("%Y-%m-%d %H:%M:%S") if head.created_at else None,
            "best_return": best.total_return if best else None,
            "best_name": best.name if best else None,
            "worst_return": worst.total_return if worst else None,
            "worst_name": worst.name if worst else None,
            "size": len(members_sorted),
            "members": [_task_to_dict(m) for m in members_sorted],
        }

    logical_rows: List[dict] = []
    seen_batch_added: set = set()
    for kind, key in order_keys:
        if kind == "batch":
            if key in seen_batch_added:
                continue
            seen_batch_added.add(key)
            logical_rows.append(_build_batch_row(key, seen_batches[key]))
        else:
            t = next((s for s in singletons if s.id == key), None)
            if t:
                logical_rows.append({**_task_to_dict(t), "kind": "single"})

    # 过滤后的逻辑行总数
    has_filter = bool(status or keyword or rule_type or start_from or start_to)
    if has_filter:
        # 过滤场景下用过滤后的窗口逻辑行数（前提 fetch_limit 足够大）
        true_total = len(logical_rows)
    else:
        # 全量场景下用更准确的统计
        distinct_batch_count = (
            db.query(BacktestTask.batch_id)
            .filter(BacktestTask.batch_id.isnot(None))
            .distinct()
            .count()
        )
        singleton_count = (
            db.query(BacktestTask)
            .filter(BacktestTask.batch_id.is_(None))
            .count()
        )
        true_total = singleton_count + distinct_batch_count

    start = (page - 1) * page_size
    paged = logical_rows[start: start + page_size]

    active_count = (
        db.query(BacktestTask)
        .filter(BacktestTask.status.in_(["running", "pending"]))
        .count()
    )

    return {
        "total": true_total,
        "page": page,
        "page_size": page_size,
        "active_count": active_count,
        "items": paged,
    }


@router.get("/tasks/{task_id}")
def get_task(task_id: int, db: Session = Depends(get_db)):
    """查询单个任务状态。"""
    task = db.query(BacktestTask).filter(BacktestTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="task not found")
    return _task_to_dict(task)


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, db: Session = Depends(get_db)):
    """删除一条任务记录（不删除关联的 BacktestResult）。"""
    task = db.query(BacktestTask).filter(BacktestTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="task not found")
    if task.status == "running":
        raise HTTPException(status_code=400, detail="任务正在运行，无法删除")
    db.delete(task)
    db.commit()
    return {"success": True}
