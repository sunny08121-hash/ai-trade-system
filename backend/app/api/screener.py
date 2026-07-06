"""智能选股 API（V0.5：SQL 引擎，毫秒级）。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.llm.client import LLMNotConfigured
from app.llm.screener_llm import parse_screener
from app.store import get_market_store

router = APIRouter(prefix="/api/screener", tags=["screener"])


class ScreenerParseRequest(BaseModel):
    description: str = Field(..., min_length=1)


class ScreenerParseResponse(BaseModel):
    success: bool
    filters: Dict[str, Any] | None = None
    human_summary: str = ""
    message: str = ""


class ScreenerRunRequest(BaseModel):
    filters: Dict[str, Any]


class ScreenerRunResponse(BaseModel):
    success: bool
    count: int = 0
    total: int = 0
    took_ms: int = 0
    items: List[Dict[str, Any]] = []
    message: str = ""


@router.post("/parse", response_model=ScreenerParseResponse)
def parse(req: ScreenerParseRequest):
    """LLM 解析自然语言筛选条件。"""
    try:
        obj = parse_screener(req.description)
        filters = obj.get("filters", {}) or {}
        summary = obj.get("human_summary", "")
        return ScreenerParseResponse(success=True, filters=filters, human_summary=summary, message="OK")
    except LLMNotConfigured as e:
        return ScreenerParseResponse(success=False, message=str(e))
    except Exception as e:
        return ScreenerParseResponse(success=False, message=f"解析失败：{e}")


@router.post("/run", response_model=ScreenerRunResponse)
def run(req: ScreenerRunRequest, db: Session = Depends(get_db)):
    try:
        r = get_market_store().run_screen(req.filters)
        return ScreenerRunResponse(
            success=True,
            count=r["count"],
            total=r["total"],
            took_ms=r["took_ms"],
            items=r["items"],
            message=f"OK · {r['took_ms']}ms · backend={get_market_store().backend}",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class SmartRunRequest(BaseModel):
    description: str


@router.post("/smart_run", response_model=ScreenerRunResponse)
def smart_run(req: SmartRunRequest, db: Session = Depends(get_db)):
    """自然语言一站式：解析 + 执行。"""
    try:
        obj = parse_screener(req.description)
        filters = obj.get("filters", {}) or {}
        r = get_market_store().run_screen(filters)
        return ScreenerRunResponse(
            success=True,
            count=r["count"],
            total=r["total"],
            took_ms=r["took_ms"],
            items=r["items"],
            message=obj.get("human_summary", "") or f"OK · {r['took_ms']}ms",
        )
    except LLMNotConfigured as e:
        return ScreenerRunResponse(success=False, message=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/strategies")
def list_strategies():
    """内置选股策略模板（一键执行）。"""
    return [
        {
            "key": "low_pe_consec_down",
            "name": "💎 低估值 + 持续下跌",
            "tag": "价值",
            "description": "PE < 15 且最近 3 日连续下跌的股票，排除已退市",
            "filters": {
                "pe_lt": 15, "pe_gt": 0,
                "consec_down_min": 3,
                "order_by": "pe", "order_desc": False,
                "limit": 30,
            },
        },
        {
            "key": "tech_breakout",
            "name": "🚀 技术突破：站上 60 均线 + 量比放大",
            "tag": "技术",
            "description": "收盘价站上 60 日均线 + 量比 > 1.5 + 60 日新高",
            "filters": {
                "above_ma60": True,
                "vol_ratio_20d_gt": 1.5,
                "new_high_60d": True,
                "order_by": "vol_ratio_20d", "order_desc": True,
                "limit": 30,
            },
        },
        {
            "key": "golden_cross",
            "name": "🌟 5/20 金叉",
            "tag": "技术",
            "description": "5 日均线刚刚上穿 20 日均线（黄金交叉）",
            "filters": {
                "golden_cross_ma5_20": True,
                "order_by": "ret_5d", "order_desc": True,
                "limit": 30,
            },
        },
        {
            "key": "deep_drawdown_value",
            "name": "🩹 深度回调价值股",
            "tag": "价值",
            "description": "PE < 20 + 距 60 日高点回撤 > 20%（左侧布局）",
            "filters": {
                "pe_lt": 20, "pe_gt": 0,
                "drawdown_60d_lt": -20,
                "total_mv_gt": 50,
                "order_by": "drawdown_60d", "order_desc": False,
                "limit": 30,
            },
        },
        {
            "key": "high_dividend_blue_chip",
            "name": "🏦 大盘蓝筹（市值 > 500 亿 + PB < 2）",
            "tag": "价值",
            "description": "总市值 > 500 亿 + PB < 2 + PE < 20",
            "filters": {
                "total_mv_gt": 500,
                "pb_lt": 2, "pb_gt": 0,
                "pe_lt": 20, "pe_gt": 0,
                "order_by": "total_mv", "order_desc": True,
                "limit": 30,
            },
        },
        {
            "key": "small_cap_growth",
            "name": "🌱 小盘成长股（30 亿 < 市值 < 100 亿 + 60 日涨幅 > 20%）",
            "tag": "成长",
            "description": "总市值在 30~100 亿 + 近 60 日涨幅 > 20%",
            "filters": {
                "total_mv_gt": 30, "total_mv_lt": 100,
                "ret_60d_gt": 20,
                "order_by": "ret_60d", "order_desc": True,
                "limit": 30,
            },
        },
        {
            "key": "near_year_low",
            "name": "📉 接近 1 年低点",
            "tag": "反转",
            "description": "距 250 日低点涨幅 < 10% + PE < 30",
            "filters": {
                "pct_from_low_250d_lt": 10,
                "pe_lt": 30, "pe_gt": 0,
                "order_by": "pct_from_low_250d", "order_desc": False,
                "limit": 30,
            },
        },
        {
            "key": "high_turnover_momentum",
            "name": "🔥 高换手动量股",
            "tag": "动量",
            "description": "今日换手率 > 5% + 5 日涨幅 > 5% + 站上 20 均线",
            "filters": {
                "today_turnover_gt": 5,
                "ret_5d_gt": 5,
                "above_ma20": True,
                "order_by": "today_turnover", "order_desc": True,
                "limit": 30,
            },
        },
        {
            "key": "industry_cheapest",
            "name": "🎯 行业内最便宜（PE 行业分位 < 20%）",
            "tag": "价值",
            "description": "PE 在所属行业里处于最低 20%",
            "filters": {
                "pe_industry_pct_lt": 0.2,
                "pe_gt": 0, "pe_lt": 100,
                "total_mv_gt": 30,
                "order_by": "pe", "order_desc": False,
                "limit": 30,
            },
        },
        {
            "key": "central_soe_value",
            "name": "🏛️ 央企价值（中央企业 + PB < 1.5）",
            "tag": "价值",
            "description": "实控人为中央企业 + PB < 1.5 + 市值 > 100 亿",
            "filters": {
                "controller_type": "中央企业",
                "pb_lt": 1.5, "pb_gt": 0,
                "total_mv_gt": 100,
                "order_by": "pb", "order_desc": False,
                "limit": 30,
            },
        },
        {
            "key": "low_volatility",
            "name": "🛡️ 低波动稳健股",
            "tag": "稳健",
            "description": "20 日波动率 < 1.5 + PE < 25 + 市值 > 100 亿",
            "filters": {
                "volatility_20d_lt": 1.5,
                "pe_lt": 25, "pe_gt": 0,
                "total_mv_gt": 100,
                "order_by": "volatility_20d", "order_desc": False,
                "limit": 30,
            },
        },
        {
            "key": "new_listing_strong",
            "name": "🆕 次新强势股（上市 < 1 年 + 5 日涨幅 > 5%）",
            "tag": "次新",
            "description": "上市天数 < 365 + 近 5 日涨幅 > 5%",
            "filters": {
                "list_age_max": 365,
                "ret_5d_gt": 5,
                "order_by": "ret_5d", "order_desc": True,
                "limit": 30,
            },
        },
    ]
