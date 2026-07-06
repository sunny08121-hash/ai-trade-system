import axios from 'axios'

const http = axios.create({ baseURL: '/api', timeout: 600000 })

http.interceptors.response.use(
  (r) => r,
  (e) => {
    const msg = e?.response?.data?.detail || e?.message || '请求失败'
    return Promise.reject(new Error(msg))
  }
)

// ---- 类型 ----
export interface StockItem {
  ts_code: string
  name: string
  market: string
  pool: string
  industry?: string
  symbol?: string
  area?: string
  market_type?: string
  exchange?: string
  list_date?: string
  is_delisted?: boolean
  fullname?: string
  pinyin?: string
  actual_controller?: string
  controller_type?: string
}

export interface StockDetail extends StockItem {
  fullname?: string
  enname?: string
  pinyin?: string
  delist_date?: string
  actual_controller?: string
  controller_type?: string
  list_status?: string
}

export interface StockListResponse {
  total: number
  page: number
  page_size: number
  items: StockItem[]
}

export interface StockFacets {
  industries: { name: string; count: number }[]
  areas: { name: string; count: number }[]
  market_types: { name: string; count: number }[]
  exchanges: { name: string; count: number }[]
  controller_types: { name: string; count: number }[]
  total: number
  delisted_count: number
}

export interface StockListQuery {
  keyword?: string
  industry?: string
  area?: string
  market_type?: string
  exchange?: string
  controller_type?: string
  is_delisted?: boolean
  page?: number
  page_size?: number
}

export interface PoolInfo {
  code: string
  name: string
  market: string
  category: string
  count: number
  items: StockItem[]
}

export interface DailyBar {
  trade_date: string
  adj_type?: string
  open: number
  high: number
  low: number
  close: number
  pre_close: number
  change?: number
  pct_chg: number
  amplitude?: number
  turnover_rate?: number
  vol: number
  amount: number
}

export interface StrategyRule {
  type: string
  params: Record<string, any>
  description?: string
}

export interface BacktestRequest {
  rule: StrategyRule
  ts_codes: string[]
  start_date: string
  end_date: string
  initial_cash: number
  commission?: number
  slippage?: number
  strategy_name?: string
}

export interface TradeRecord {
  date: string
  ts_code: string
  action: string
  price: number
  shares: number
  amount: number
  cash_after: number
  reason?: string
}

export interface EquityPoint {
  date: string
  value: number
  cash: number
  position_value: number
}

export interface BacktestResponse {
  id?: number
  success: boolean
  initial_cash: number
  final_value: number
  total_return: number
  annual_return: number
  max_drawdown: number
  sharpe: number
  win_rate: number
  trade_count: number
  trades: TradeRecord[]
  equity_curve: EquityPoint[]
  report_md: string
  message?: string
}

// ---- API ----
export const api = {
  pools: () => http.get<PoolInfo[]>('/stocks/pools').then(r => r.data),
  bars: (ts_code: string, start_date?: string, end_date?: string, adj?: string) =>
    http.get<DailyBar[]>(`/stocks/${ts_code}/bars`, { params: { start_date, end_date, adj } }).then(r => r.data),
  sync: (body: { pool?: string; ts_codes?: string[]; start_date?: string; end_date?: string }) =>
    http.post('/stocks/sync', body).then(r => r.data),

  // 全市场股票池：分页 + 多维筛选
  stockList: (params: StockListQuery = {}) =>
    http.get<StockListResponse>('/stocks/list', { params }).then(r => r.data),
  stockFacets: () => http.get<StockFacets>('/stocks/facets').then(r => r.data),
  stockDetail: (ts_code: string) => http.get<StockDetail>(`/stocks/${ts_code}/detail`).then(r => r.data),
  stockSearch: (keyword: string) =>
    http.get<StockItem[]>('/stocks/search', { params: { keyword } }).then(r => r.data),

  // 策略
  parse: (description: string) =>
    http.post<{ success: boolean; rule: StrategyRule | null; message: string }>(
      '/strategy/parse', { description }
    ).then(r => r.data),
  parseLlm: (description: string) =>
    http.post<{ success: boolean; rule: StrategyRule | null; message: string }>(
      '/strategy/parse_llm', { description }
    ).then(r => r.data),
  parseMulti: (description: string) =>
    http.post<{ success: boolean; rules: StrategyRule[]; message: string; used_llm: boolean }>(
      '/strategy/parse_multi', { description }
    ).then(r => r.data),
  parseMultiLlm: (description: string) =>
    http.post<{ success: boolean; rules: StrategyRule[]; message: string; used_llm: boolean }>(
      '/strategy/parse_multi_llm', { description }
    ).then(r => r.data),
  templates: () => http.get<any[]>('/strategy/templates').then(r => r.data),
  saveStrategy: (name: string, description: string, rule: StrategyRule) =>
    http.post('/strategy/save', { name, description, rule }).then(r => r.data),
  listStrategies: () => http.get('/strategy/list').then(r => r.data),

  // 回测
  runBacktest: (req: BacktestRequest) =>
    http.post<BacktestResponse>('/backtest/run', req).then(r => r.data),

  // 回测任务（异步）
  runBacktestAsync: (req: BacktestRequest) =>
    http.post<{ success: boolean; task_id: number; status: string; message: string }>(
      '/backtest/run_async', req
    ).then(r => r.data),
  runBacktestMultiAsync: (req: {
    rules: StrategyRule[]
    strategy_names?: string[]
    ts_codes: string[]
    start_date: string
    end_date: string
    initial_cash: number
    commission?: number
    slippage?: number
  }) =>
    http.post<{
      success: boolean
      batch_id: string
      task_count: number
      tasks: { task_id: number; name: string; type: string }[]
      message: string
    }>('/backtest/run_multi_async', req).then(r => r.data),
  compareBacktestTasks: (task_ids: number[]) =>
    http.post<{ success: boolean; items: any[] }>('/backtest/compare', { task_ids }).then(r => r.data),
  compareBacktestAnalyze: (task_ids: number[], force = false) =>
    http.post<{
      success: boolean
      analysis_md: string
      used_llm: boolean
      cached?: boolean
      cached_at?: string
      llm_error?: string
    }>('/backtest/compare/analyze', { task_ids, force }).then(r => r.data),
  listBacktestTasks: (params?: {
    status?: string
    keyword?: string
    rule_type?: string
    start_from?: string
    start_to?: string
    page?: number
    page_size?: number
  }) =>
    http.get<{ total: number; page: number; page_size: number; active_count: number; items: any[] }>(
      '/backtest/tasks/list', { params }
    ).then(r => r.data),
  getBacktestTask: (task_id: number) =>
    http.get<any>(`/backtest/tasks/${task_id}`).then(r => r.data),
  deleteBacktestTask: (task_id: number) =>
    http.delete(`/backtest/tasks/${task_id}`).then(r => r.data),
  getBacktestResult: (id: number) =>
    http.get<BacktestResponse>(`/backtest/${id}`).then(r => r.data),

  // 智能选股
  screenerParse: (description: string) =>
    http.post<{ success: boolean; filters: any; human_summary: string; message: string }>(
      '/screener/parse', { description }
    ).then(r => r.data),
  screenerRun: (filters: Record<string, any>) =>
    http.post<{ success: boolean; count: number; items: any[]; message: string }>(
      '/screener/run', { filters }
    ).then(r => r.data),
  screenerSmartRun: (description: string) =>
    http.post<{ success: boolean; count: number; items: any[]; message: string }>(
      '/screener/smart_run', { description }
    ).then(r => r.data),

  // -------- V0.3：虚拟账号 + 策略管理 + Pipeline --------
  // 账号
  listAccounts: () => http.get<any[]>('/accounts/').then(r => r.data),
  createAccount: (body: any) => http.post('/accounts/', body).then(r => r.data),
  updateAccount: (id: number, body: any) => http.put(`/accounts/${id}`, body).then(r => r.data),
  deleteAccount: (id: number) => http.delete(`/accounts/${id}`).then(r => r.data),

  // 选股策略
  listSelections: () => http.get<any[]>('/selections').then(r => r.data),
  createSelection: (name: string, description: string, body: any) =>
    http.post('/selections', { name, description, body }).then(r => r.data),
  deleteSelection: (id: number) => http.delete(`/selections/${id}`).then(r => r.data),

  // 交易策略
  listTradings: () => http.get<any[]>('/tradings').then(r => r.data),
  createTrading: (name: string, description: string, body: any, template_key?: string) =>
    http.post('/tradings', { name, description, body, template_key }).then(r => r.data),
  deleteTrading: (id: number) => http.delete(`/tradings/${id}`).then(r => r.data),

  // Pipeline
  listPipelines: () => http.get<any[]>('/pipelines').then(r => r.data),
  createPipeline: (name: string, description: string, body: any) =>
    http.post('/pipelines', { name, description, body }).then(r => r.data),
  deletePipeline: (id: number) => http.delete(`/pipelines/${id}`).then(r => r.data),
  runPipeline: (id: number) => http.post(`/pipelines/${id}/run`).then(r => r.data),

  // Pipeline 运行记录
  listRuns: (params?: { pipeline_id?: number; account_id?: number; limit?: number }) =>
    http.get<any[]>('/pipeline_runs', { params }).then(r => r.data),
  getRun: (id: number) => http.get<any>(`/pipeline_runs/${id}`).then(r => r.data),
  compareRuns: (run_ids: number[]) =>
    http.post<any[]>('/pipeline_runs/compare', { run_ids }).then(r => r.data),

  // -------- V0.5：仪表盘聚合 --------
  dashboardOverview: () => http.get<any>('/dashboard/overview').then(r => r.data),

  // -------- V0.5：系统设置 / 双数据库 --------
  getStoreConfig: () => http.get<any>('/system/store/config').then(r => r.data),
  saveStoreConfig: (cfg: any) => http.post('/system/store/config', cfg).then(r => r.data),
  testStoreConnection: (cfg: any) => http.post<any>('/system/store/test', cfg).then(r => r.data),
  switchStoreBackend: (backend: string, init_schema = true) =>
    http.post<any>('/system/store/switch', { backend, init_schema }).then(r => r.data),
  getStoreStats: () => http.get<any>('/system/store/stats').then(r => r.data),
  migrateToDoris: (body: { tables?: string[]; batch_size?: number; start_date?: string; init_schema?: boolean }) =>
    http.post<any>('/system/store/migrate_to_doris', body).then(r => r.data),

  // -------- V0.7：神经网络实验室 --------
  mlAlgos: () => http.get<{ algos: any[] }>('/ml/algos').then(r => r.data),
  mlSubmitTrain: (body: {
    name: string
    algo: string
    ts_code: string
    start_date: string
    end_date: string
    window_size?: number
    train_ratio?: number
    epochs?: number
    lr?: number
    feature_set?: 'basic' | 'tech'
    hyper?: Record<string, any>
    note?: string
  }) =>
    http.post<{ success: boolean; task_id: string; status: string }>('/ml/train', body).then(r => r.data),
  mlGetTrainTask: (tid: string) => http.get<any>(`/ml/train/tasks/${tid}`).then(r => r.data),
  mlListTrainTasks: (limit = 30) =>
    http.get<{ items: any[] }>('/ml/train/tasks', { params: { limit } }).then(r => r.data),
  mlListModels: (params?: { algo?: string; ts_code?: string; keyword?: string }) =>
    http.get<{ total: number; items: any[] }>('/ml/models', { params }).then(r => r.data),
  mlGetModel: (mid: number) => http.get<any>(`/ml/models/${mid}`).then(r => r.data),
  mlDeleteModel: (mid: number) => http.delete(`/ml/models/${mid}`).then(r => r.data),
  mlPredict: (body: { model_id: number; test_start?: string; test_end?: string; future_days?: number }) =>
    http.post<any>('/ml/predict', body).then(r => r.data),
  mlEnsemble: (body: {
    model_ids: number[]
    weight_strategy?: 'equal' | 'inverse_mae' | 'custom'
    weights?: number[]
    test_start?: string
    test_end?: string
    future_days?: number
  }) => http.post<any>('/ml/ensemble', body).then(r => r.data),
}
