"""Pydantic 请求/响应模型。"""
from datetime import date, datetime
from typing import Any, Optional, List, Dict

from pydantic import BaseModel, Field, ConfigDict


# ---------- 股票 ----------
class StockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ts_code: str
    name: str
    market: str
    pool: str
    industry: Optional[str] = None
    symbol: Optional[str] = None
    area: Optional[str] = None
    market_type: Optional[str] = None
    exchange: Optional[str] = None
    list_date: Optional[date] = None
    is_delisted: Optional[bool] = False
    # V0.6：附带更多档案字段，便于股票池表格直接展示
    fullname: Optional[str] = None
    pinyin: Optional[str] = None
    actual_controller: Optional[str] = None
    controller_type: Optional[str] = None


class StockDetailOut(StockOut):
    """股票详细档案。"""
    fullname: Optional[str] = None
    enname: Optional[str] = None
    pinyin: Optional[str] = None
    delist_date: Optional[date] = None
    actual_controller: Optional[str] = None
    controller_type: Optional[str] = None
    list_status: Optional[str] = None


class PoolInfo(BaseModel):
    code: str
    name: str
    market: str            # A / HK / MIX
    category: str          # etf / stock / broad
    count: int
    items: List[StockOut]


class StockListQuery(BaseModel):
    """股票池筛选/分页查询参数。"""
    keyword: Optional[str] = None         # 代码 / 名称 / 拼音
    industry: Optional[str] = None
    area: Optional[str] = None
    market_type: Optional[str] = None     # 主板 / 创业板 / 科创板 / 北交所
    exchange: Optional[str] = None        # SSE / SZSE / BSE
    controller_type: Optional[str] = None # 央企 / 民企 ...
    is_delisted: Optional[bool] = None
    page: int = 1
    page_size: int = 50


class StockListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[StockOut]


class StockFacets(BaseModel):
    """股票池可用的筛选维度（用于前端构建下拉）。"""
    industries: List[Dict[str, Any]] = []        # [{name, count}]
    areas: List[Dict[str, Any]] = []
    market_types: List[Dict[str, Any]] = []
    exchanges: List[Dict[str, Any]] = []
    controller_types: List[Dict[str, Any]] = []
    total: int = 0
    delisted_count: int = 0


class DailyBarOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    adj_type: Optional[str] = "none"
    open: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    close: Optional[float] = None
    pre_close: Optional[float] = None
    change: Optional[float] = None
    pct_chg: Optional[float] = None
    amplitude: Optional[float] = None
    turnover_rate: Optional[float] = None
    vol: Optional[float] = None
    amount: Optional[float] = None


class SyncRequest(BaseModel):
    pool: Optional[str] = Field(None, description="同步指定池；为空则同步全部")
    ts_codes: Optional[List[str]] = Field(None, description="同步指定标的")
    start_date: Optional[str] = Field(None, description="YYYYMMDD，默认 3 年前")
    end_date: Optional[str] = Field(None, description="YYYYMMDD，默认今天")


class SyncResponse(BaseModel):
    success: bool
    total_codes: int
    success_codes: int
    failed_codes: int
    failed_list: List[str] = []
    message: str = ""


# ---------- 策略 ----------
class StrategyParseRequest(BaseModel):
    description: str = Field(..., description="自然语言策略描述")


class StrategyRule(BaseModel):
    """结构化策略。"""

    type: str = Field(..., description="策略类型：ma_cross / rsi / macd / boll / buy_hold")
    params: Dict[str, Any] = Field(default_factory=dict)
    description: str = ""        # 人类可读说明


class StrategyParseResponse(BaseModel):
    success: bool
    rule: Optional[StrategyRule] = None
    message: str = ""


class StrategySaveRequest(BaseModel):
    name: str
    description: str
    rule: StrategyRule


class StrategyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: Optional[str] = None
    parsed_json: Optional[str] = None
    created_at: datetime


# ---------- 回测 ----------
class BacktestRequest(BaseModel):
    rule: StrategyRule
    ts_codes: List[str] = Field(..., min_length=1, description="回测标的，可多选")
    start_date: str = Field(..., description="YYYYMMDD")
    end_date: str = Field(..., description="YYYYMMDD")
    initial_cash: float = Field(100000, gt=0)
    commission: float = Field(0.0003, ge=0, description="单边手续费率")
    slippage: float = Field(0.001, ge=0, description="滑点率")
    strategy_name: Optional[str] = "未命名策略"


class TradeRecord(BaseModel):
    date: str
    ts_code: str
    action: str        # BUY / SELL
    price: float
    shares: float
    amount: float
    cash_after: float
    reason: str = ""


class EquityPoint(BaseModel):
    date: str
    value: float
    cash: float
    position_value: float


class BacktestResponse(BaseModel):
    id: Optional[int] = None
    success: bool
    initial_cash: float = 0
    final_value: float = 0
    total_return: float = 0          # 0.12 表示 12%
    annual_return: float = 0
    max_drawdown: float = 0
    sharpe: float = 0
    win_rate: float = 0
    trade_count: int = 0
    trades: List[TradeRecord] = []
    equity_curve: List[EquityPoint] = []
    report_md: str = ""
    message: str = ""
