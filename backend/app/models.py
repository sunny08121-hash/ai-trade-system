"""ORM 模型。"""
from datetime import datetime

from sqlalchemy import Column, Integer, String, Float, Date, DateTime, Text, Index, UniqueConstraint, Boolean

from app.database import Base


class Stock(Base):
    """股票主信息（与离线数据《股票列表.csv》字段全对齐）。"""

    __tablename__ = "stocks"

    id = Column(Integer, primary_key=True)
    ts_code = Column(String(20), unique=True, index=True, nullable=False)   # TS代码：000001.SZ
    symbol = Column(String(16), index=True)                                  # 股票代码：000001（不带市场后缀）
    name = Column(String(64), nullable=False)                                # 股票名称
    fullname = Column(String(256))                                           # 股票全称：平安银行股份有限公司
    enname = Column(String(256))                                             # 英文全称
    pinyin = Column(String(32))                                              # 拼音缩写：PAYH
    area = Column(String(64), index=True)                                    # 地域：深圳
    industry = Column(String(64), index=True)                                # 所属行业：银行
    market_type = Column(String(32), index=True)                             # 市场类型：主板 / 创业板 / 科创板 / 北交所
    exchange = Column(String(16), index=True)                                # 交易所代码：SSE / SZSE / BSE
    market = Column(String(16), nullable=False)                              # 大类：A / HK
    pool = Column(String(32), nullable=False, index=True)                    # 内置池标签
    list_date = Column(Date, index=True)                                     # 上市日期
    delist_date = Column(Date, index=True)                                   # 退市日期（在 stocks 直接保留，便于联合查询）
    is_delisted = Column(Boolean, default=False, index=True)                 # 是否已退市
    actual_controller = Column(String(128))                                  # 实控人名称
    controller_type = Column(String(64))                                     # 实控人企业性质：央企/地方国企/民企/外资/其他
    list_status = Column(String(8), default="L")                             # L 上市 / D 退市 / P 暂停
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class DailyBar(Base):
    """日线行情（含离线数据中的振幅、换手率、复权类型）。"""

    __tablename__ = "daily_bars"

    id = Column(Integer, primary_key=True)
    ts_code = Column(String(20), index=True, nullable=False)
    trade_date = Column(Date, index=True, nullable=False)
    adj_type = Column(String(8), nullable=False, default="none", index=True)  # none / qfq / hfq
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    pre_close = Column(Float)
    change = Column(Float)         # 涨跌额
    pct_chg = Column(Float)        # 涨跌幅 %
    amplitude = Column(Float)      # 振幅 %
    turnover_rate = Column(Float)  # 换手率 %
    vol = Column(Float)            # 成交量（手 / 股）
    amount = Column(Float)         # 成交额（元）

    __table_args__ = (
        UniqueConstraint("ts_code", "trade_date", "adj_type", name="uix_ts_date_adj"),
        Index("ix_ts_date", "ts_code", "trade_date"),
        Index("ix_ts_adj_date", "ts_code", "adj_type", "trade_date"),
    )


class WeeklyBar(Base):
    """周线行情。"""

    __tablename__ = "weekly_bars"

    id = Column(Integer, primary_key=True)
    ts_code = Column(String(20), index=True, nullable=False)
    trade_date = Column(Date, index=True, nullable=False)
    adj_type = Column(String(8), nullable=False, default="none", index=True)
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    pre_close = Column(Float)
    change = Column(Float)
    pct_chg = Column(Float)
    amplitude = Column(Float)
    turnover_rate = Column(Float)
    vol = Column(Float)
    amount = Column(Float)

    __table_args__ = (
        UniqueConstraint("ts_code", "trade_date", "adj_type", name="uix_w_ts_date_adj"),
        Index("ix_w_ts_date", "ts_code", "trade_date"),
    )


class MonthlyBar(Base):
    """月线行情。"""

    __tablename__ = "monthly_bars"

    id = Column(Integer, primary_key=True)
    ts_code = Column(String(20), index=True, nullable=False)
    trade_date = Column(Date, index=True, nullable=False)
    adj_type = Column(String(8), nullable=False, default="none", index=True)
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    pre_close = Column(Float)
    change = Column(Float)
    pct_chg = Column(Float)
    amplitude = Column(Float)
    turnover_rate = Column(Float)
    vol = Column(Float)
    amount = Column(Float)

    __table_args__ = (
        UniqueConstraint("ts_code", "trade_date", "adj_type", name="uix_m_ts_date_adj"),
        Index("ix_m_ts_date", "ts_code", "trade_date"),
    )


class TradeCalendar(Base):
    """交易日历（来自《交易日历.csv》）。"""

    __tablename__ = "trade_calendar"

    id = Column(Integer, primary_key=True)
    exchange = Column(String(16), nullable=False, index=True)   # SSE / SZSE / BSE
    cal_date = Column(Date, nullable=False, index=True)
    is_open = Column(Boolean, nullable=False, default=False)    # 是否交易
    pretrade_date = Column(Date)                                # 上一个交易日

    __table_args__ = (
        UniqueConstraint("exchange", "cal_date", name="uix_cal"),
    )


class DelistedStock(Base):
    """退市股票档案（《退市股票/》目录数据）。"""

    __tablename__ = "delisted_stocks"

    id = Column(Integer, primary_key=True)
    ts_code = Column(String(20), unique=True, index=True, nullable=False)
    symbol = Column(String(16), index=True)
    name = Column(String(64))
    list_date = Column(Date)
    delist_date = Column(Date, index=True)
    delist_reason = Column(String(128))
    industry = Column(String(64))
    extra_json = Column(Text)                                   # 兜底保留全量原始字段


class AppSetting(Base):
    """应用动态配置（可在网页修改的）。

    用 KV 形式存储 JSON 字符串。当前用于：
      - market_store: { "backend": "sqlite" | "doris", "doris": {...} }
    """

    __tablename__ = "app_settings"

    key = Column(String(64), primary_key=True)
    value_json = Column(Text, nullable=False, default="{}")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class StockSnapshot(Base):
    """股票实时快照（PE/PB/市值/换手率/涨跌幅）—— 缓存到本地，避免每次选股都拉外网。

    刷新策略：每日收盘后批量刷新一次；选股时直接读本地。
    """

    __tablename__ = "stock_snapshots"

    ts_code = Column(String(20), primary_key=True)
    name = Column(String(64))
    close = Column(Float)
    pre_close = Column(Float)
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    pct_chg = Column(Float, index=True)        # 当日涨跌幅 %
    turnover_rate = Column(Float, index=True)  # 当日换手率 %
    pe = Column(Float, index=True)             # 动态市盈率
    pb = Column(Float, index=True)             # 市净率
    total_mv = Column(Float, index=True)       # 总市值（亿）
    circ_mv = Column(Float, index=True)        # 流通市值（亿）
    snapshot_date = Column(Date, index=True)   # 快照日期
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class DailyFactor(Base):
    """每日预计算因子表 —— 选股引擎的核心加速器。

    每天/按需批量计算每只股票在该交易日的衍生指标，
    选股时一条 SQL 即可在毫秒级完成数千条标的的多维筛选。
    """

    __tablename__ = "daily_factors"

    id = Column(Integer, primary_key=True)
    ts_code = Column(String(20), nullable=False, index=True)
    trade_date = Column(Date, nullable=False, index=True)

    # 价格 & 涨跌
    close = Column(Float, index=True)
    pct_chg = Column(Float, index=True)              # 当日涨跌幅 %
    turnover_rate = Column(Float, index=True)
    amplitude = Column(Float, index=True)
    vol = Column(Float)
    amount = Column(Float, index=True)               # 成交额（元）

    # 均线
    ma5 = Column(Float)
    ma10 = Column(Float)
    ma20 = Column(Float, index=True)
    ma60 = Column(Float, index=True)
    ma250 = Column(Float)

    # 动量 / 涨跌幅累计
    ret_5d = Column(Float, index=True)               # 近 5 日累计涨跌幅
    ret_10d = Column(Float, index=True)
    ret_20d = Column(Float, index=True)
    ret_60d = Column(Float, index=True)
    ret_120d = Column(Float, index=True)
    ret_250d = Column(Float, index=True)             # 近 1 年涨跌幅

    # 极值 & 距离
    high_60d = Column(Float)
    low_60d = Column(Float)
    high_250d = Column(Float)
    low_250d = Column(Float)
    drawdown_60d = Column(Float, index=True)         # 距 60 日高点回撤 %
    drawdown_250d = Column(Float, index=True)        # 距 250 日高点回撤 %
    pct_from_low_250d = Column(Float)                # 距 250 日低点涨幅 %

    # 波动 / 流动性
    vol_ratio_20d = Column(Float, index=True)        # 当日量比（vol / 20日均量）
    avg_amount_20d = Column(Float, index=True)       # 20 日均成交额
    volatility_20d = Column(Float, index=True)       # 20 日年化波动率（pct_chg 标准差）

    # 形态
    consec_up = Column(Integer, index=True)          # 连涨天数
    consec_down = Column(Integer, index=True)        # 连跌天数
    above_ma20 = Column(Boolean, index=True)
    above_ma60 = Column(Boolean, index=True)
    golden_cross_ma5_20 = Column(Boolean, index=True)  # 5日上穿20日
    new_high_60d = Column(Boolean, index=True)
    new_low_60d = Column(Boolean, index=True)
    new_high_250d = Column(Boolean, index=True)
    new_low_250d = Column(Boolean, index=True)

    __table_args__ = (
        UniqueConstraint("ts_code", "trade_date", name="uix_factor"),
        Index("ix_factor_date_code", "trade_date", "ts_code"),
    )


class Strategy(Base):
    """旧版策略（保留兼容）。"""

    __tablename__ = "strategies"

    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)
    description = Column(Text)
    parsed_json = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class BacktestResult(Base):
    """旧版回测结果。"""

    __tablename__ = "backtest_results"

    id = Column(Integer, primary_key=True)
    strategy_id = Column(Integer, index=True)
    pool = Column(String(32))
    start_date = Column(Date)
    end_date = Column(Date)
    initial_cash = Column(Float)
    final_value = Column(Float)
    total_return = Column(Float)
    annual_return = Column(Float)
    max_drawdown = Column(Float)
    sharpe = Column(Float)
    win_rate = Column(Float)
    trades_json = Column(Text)
    equity_curve_json = Column(Text)
    report_md = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


# ==================== V0.3 新增：策略管理 + 虚拟账号 ====================

class Account(Base):
    """虚拟账号：独立资金 / 手续费 / 风控配置。"""

    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    name = Column(String(64), nullable=False)              # 账号名（"激进 A"、"稳健 B"…）
    description = Column(Text)
    initial_cash = Column(Float, nullable=False, default=100000)
    commission = Column(Float, default=0.0003)             # 单边手续费率
    slippage = Column(Float, default=0.001)                # 滑点率
    stamp_tax = Column(Float, default=0.001)               # 印花税（卖出，A 股 0.1%）
    max_positions = Column(Integer, default=10)            # 最大持仓数
    max_position_pct = Column(Float, default=0.3)          # 单标的最大占比
    color = Column(String(16), default="#60a5fa")          # UI 显示色
    created_at = Column(DateTime, default=datetime.utcnow)


class SelectionStrategy(Base):
    """选股策略：从候选池筛选标的。

    body_json 结构：
    {
      "pool": "a_large_cap",            # 候选池
      "filters": { ... },               # 同 Screener 的 filters
      "max_count": 10,                  # 选出多少只
      "rebalance_days": 0               # 0 = 一次性选股；>0 = 每 N 个交易日重新选股
    }
    """

    __tablename__ = "selection_strategies"

    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)
    description = Column(Text)
    body_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class TradingStrategy(Base):
    """交易策略：买卖信号生成。

    body_json = StrategyRule (type/params/description)
    """

    __tablename__ = "trading_strategies"

    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)
    description = Column(Text)
    body_json = Column(Text, nullable=False)
    template_key = Column(String(64))                       # 来自哪个模板（可选）
    created_at = Column(DateTime, default=datetime.utcnow)


class Pipeline(Base):
    """策略组合：账号 + 选股 + 交易策略组合。

    body_json 结构：
    {
      "account_id": 1,
      "selection_id": 2,                # 可空：直接给 ts_codes
      "ts_codes": ["600519.SH"],        # 直接指定标的（可空：用 selection）
      "trading_ids": [3, 4],            # 多个交易策略并行
      "start_date": "20240101",
      "end_date": "20251231"
    }
    """

    __tablename__ = "pipelines"

    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)
    description = Column(Text)
    body_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class BacktestTask(Base):
    """异步回测任务（快速回测页提交的任务）。

    生命周期：pending → running → succeeded / failed / cancelled
    """

    __tablename__ = "backtest_tasks"

    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)               # 策略名
    status = Column(String(16), nullable=False, default="pending", index=True)
    progress = Column(Float, default=0.0)                    # 0.0 ~ 1.0
    progress_msg = Column(String(256), default="")           # 当前阶段描述
    request_json = Column(Text, nullable=False)              # 提交时的 BacktestRequest 全量
    result_id = Column(Integer, index=True)                  # 关联 BacktestResult.id（成功后填）
    error = Column(Text)                                     # 失败原因
    ts_codes_summary = Column(String(256))                   # 标的简述："600519.SH 等3只"
    start_date = Column(Date)
    end_date = Column(Date)
    final_value = Column(Float)                              # 冗余字段，列表展示用
    total_return = Column(Float)
    annual_return = Column(Float)
    max_drawdown = Column(Float)
    sharpe = Column(Float)
    trade_count = Column(Integer)
    # V0.6.2：多策略对比批次
    batch_id = Column(String(64), index=True)                # 同一批多策略对比任务共享
    batch_size = Column(Integer)                             # 批次内任务总数（冗余便于展示）
    batch_index = Column(Integer)                            # 批次内序号（从 0 开始）
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    started_at = Column(DateTime)
    finished_at = Column(DateTime)


class BacktestCompareCache(Base):
    """多策略对比 AI 分析缓存。

    key = 参与对比的 task_ids 排序后用 - 拼接 + (可选 batch_id 前缀)
    避免每次打开对比抽屉都重新调 LLM。
    """

    __tablename__ = "backtest_compare_cache"

    id = Column(Integer, primary_key=True)
    cache_key = Column(String(256), unique=True, index=True, nullable=False)
    task_ids = Column(String(512))                          # 逗号分隔的 task_id 列表
    batch_id = Column(String(64), index=True)               # 可选：来自哪个批次
    analysis_md = Column(Text, nullable=False)
    used_llm = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class NeuralModel(Base):
    """神经网络实验室：训练好的模型元数据（权重存 backend/ml_models/<id>.pkl）。"""

    __tablename__ = "neural_models"

    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)               # 模型名（用户给的）
    algo = Column(String(16), nullable=False, index=True)    # linear / mlp / lstm
    ts_code = Column(String(20), index=True, nullable=False) # 训练用的股票
    stock_name = Column(String(64))                          # 冗余存名称便于展示
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    window_size = Column(Integer, default=20)
    train_ratio = Column(Float, default=0.8)
    epochs = Column(Integer, default=50)
    lr = Column(Float, default=1e-3)
    hyper_json = Column(Text)                                # 模型完整超参（JSON）
    n_train = Column(Integer)
    n_test = Column(Integer)
    train_loss = Column(Float)                               # 最终训练 loss
    val_loss = Column(Float)                                 # 测试集 loss
    mae = Column(Float)                                      # 测试 MAE（真实价格量纲）
    rmse = Column(Float)
    mape = Column(Float)
    r2 = Column(Float)
    dir_acc = Column(Float)                                  # 方向准确率 %
    up_precision = Column(Float)                             # 预测涨且真涨 / 预测涨
    up_recall = Column(Float)                                # 预测涨且真涨 / 真涨
    big_move_acc = Column(Float)                             # |涨跌|>2% 时的方向准确率
    pct_mae = Column(Float)                                  # 涨跌幅 MAE（百分点）
    strategy_return = Column(Float)                          # 模拟策略收益 %
    buyhold_return = Column(Float)                           # Buy&Hold 收益 %
    alpha = Column(Float)                                    # strategy - buyhold
    feature_set = Column(String(16), default="tech")         # 'basic' or 'tech'
    artifact_path = Column(String(256))
    note = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class PipelineRun(Base):
    """组合执行记录（一次回测的完整快照）。"""

    __tablename__ = "pipeline_runs"

    id = Column(Integer, primary_key=True)
    pipeline_id = Column(Integer, index=True)
    account_id = Column(Integer, index=True)
    name = Column(String(128))                             # 运行名（账号 × 策略）
    start_date = Column(Date)
    end_date = Column(Date)
    initial_cash = Column(Float)
    final_value = Column(Float)
    total_return = Column(Float)
    annual_return = Column(Float)
    max_drawdown = Column(Float)
    sharpe = Column(Float)
    win_rate = Column(Float)
    trade_count = Column(Integer)
    trades_json = Column(Text)
    equity_curve_json = Column(Text)
    report_md = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
