<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { marked } from 'marked'
import { api, BacktestResponse, PoolInfo, StrategyRule } from '@/api'
import { ElMessage, ElMessageBox } from 'element-plus'
import { registerTheme, TECH_THEME } from '@/utils/echartsTheme'
import StrategyBuilder from '@/components/StrategyBuilder.vue'

const pools = ref<PoolInfo[]>([])
const activePool = ref('')
const items = computed(() => pools.value.find(p => p.code === activePool.value)?.items || [])
const selected = ref<string[]>([])

// V0.5：全市场远程搜索模式
const remoteSearchMode = ref(false)
const remoteOptions = ref<{ ts_code: string; name: string; industry?: string }[]>([])
const remoteLoading = ref(false)
const selectedNameMap = ref<Record<string, string>>({})  // ts_code → name
async function remoteSearch(q: string) {
  if (!q || q.length < 1) { remoteOptions.value = []; return }
  remoteLoading.value = true
  try {
    const r = await api.stockList({ keyword: q, page: 1, page_size: 100 })
    remoteOptions.value = r.items.map((it: any) => ({ ts_code: it.ts_code, name: it.name, industry: it.industry }))
    // 缓存名字
    for (const it of r.items) selectedNameMap.value[it.ts_code] = it.name
  } finally {
    remoteLoading.value = false
  }
}

// 把所有内置池里的 ts_code → name 也缓存进 selectedNameMap，
// 这样无论用户从哪种方式选标的，都能展示中文名
function indexPoolNames() {
  for (const pool of pools.value) {
    for (const it of pool.items || []) {
      if (it.ts_code && it.name) selectedNameMap.value[it.ts_code] = it.name
    }
  }
}

// V0.5：股票池分组
const backtestPoolGroups = computed(() => {
  const order = [
    { key: 'broad',    label: '🌐 全市场 / 宽基' },
    { key: 'stock',    label: '📊 头部个股' },
    { key: 'etf',      label: '💼 ETF' },
    { key: 'industry', label: '🏭 行业（动态）' },
    { key: 'board',    label: '📋 板块（动态）' },
  ]
  const out: { label: string; items: PoolInfo[] }[] = []
  for (const g of order) {
    const matched = pools.value.filter(p => p.category === g.key)
    if (matched.length) out.push({ label: g.label, items: matched })
  }
  const known = new Set(order.map(g => g.key))
  const others = pools.value.filter(p => !known.has(p.category))
  if (others.length) out.push({ label: '其他', items: others })
  return out
})

const dateRange = ref<[string, string] | null>(null)
const initialCash = ref(100000)
const commission = ref(0.0003)
const slippage = ref(0.001)
const strategyDesc = ref('5日均线上穿20日均线时买入，下穿时卖出')
const strategyName = ref('双均线 5/20')
const strategyNameDirty = ref(false)   // 用户是否手改过策略名
const useLLM = ref(false)

// V0.3: 策略输入模式（builder 可视化 / nlp 自然语言）
const inputMode = ref<'builder' | 'nlp'>('builder')
const builderRule = ref<StrategyRule | null>({
  type: 'ma_cross',
  params: { short: 5, long: 20 },
  description: '5日均线上穿20日均线时买入，下穿时卖出'
})

// V0.6.2：NLP 解析结果（必须先解析才能提交）
const nlpParsedRules = ref<StrategyRule[]>([])
const nlpParsing = ref(false)
const nlpParseMsg = ref('')
const nlpUsedLlm = ref(false)
async function parseNlp() {
  const text = (strategyDesc.value || '').trim()
  if (!text) { ElMessage.warning('请输入策略描述'); return }
  nlpParsing.value = true
  try {
    const resp = useLLM.value
      ? await api.parseMultiLlm(text)
      : await api.parseMulti(text)
    if (!resp.success) {
      nlpParsedRules.value = []
      nlpParseMsg.value = resp.message || '解析失败'
      ElMessage.error(resp.message || '解析失败')
      return
    }
    nlpParsedRules.value = resp.rules.map(r => ({ ...r, params: { ...r.params } }))
    nlpParseMsg.value = resp.message
    nlpUsedLlm.value = !!resp.used_llm
    // 同步到 selectedStrats，用户在卡片上可继续编辑
    selectedStrats.value = nlpParsedRules.value.map(r => ({
      type: r.type,
      rule: { ...r, params: { ...r.params } },
      name: autoStrategyName(r),
      nameDirty: false,
    }))
    activeStratIdx.value = 0
    ElMessage.success(resp.message)
  } catch (e: any) {
    ElMessage.error(e.message || '解析失败')
  } finally {
    nlpParsing.value = false
  }
}
function clearNlpResult() {
  nlpParsedRules.value = []
  nlpParseMsg.value = ''
}
// 描述变化时清空已解析结果，强制重新解析
watch(strategyDesc, () => { if (nlpParsedRules.value.length) clearNlpResult() })

// 策略类型 → 中文名映射（用于自动生成策略名）
const STRATEGY_NAME_MAP: Record<string, string> = {
  ma_cross: '双均线', ma_arrange: '均线多头', ma_pullback: '回踩均线',
  macd: 'MACD', macd_zero: 'MACD零轴金叉', breakout: '突破', turtle: '海龟',
  boll_breakout: '布林突破',
  rsi: 'RSI', kdj: 'KDJ', cci: 'CCI', wr: 'Williams%R',
  boll: '布林带', swing: '波段',
  volume_breakout: '放量突破', vol_quiet_break: '缩量后放量', obv: 'OBV',
  momentum: 'N日动量', new_high: '52周新高',
  atr_trailing: 'ATR跟踪止损', stop_loss: '止损止盈',
  grid: '网格', dca: '定投', dca_smart: '智能定投', buy_hold: '买入持有',
}

function autoStrategyName(rule: StrategyRule | null): string {
  if (!rule) return '未命名策略'
  const base = STRATEGY_NAME_MAP[rule.type] || rule.type
  const p = rule.params || {}
  // 给几个常见策略加上关键参数后缀
  if (rule.type === 'ma_cross' && p.short && p.long) return `${base} ${p.short}/${p.long}`
  if (rule.type === 'rsi' && p.period) return `${base} ${p.period}`
  if (rule.type === 'macd') return base
  if (rule.type === 'kdj' && p.n) return `${base}(${p.n})`
  if (rule.type === 'cci' && p.period) return `${base}(${p.period})`
  if (rule.type === 'breakout' && p.period) return `${base} ${p.period}日`
  if (rule.type === 'turtle' && p.in_period && p.out_period) return `${base} ${p.in_period}/${p.out_period}`
  if (rule.type === 'grid' && p.grids) return `${base}(${p.grids}格)`
  if (rule.type === 'dca' && p.interval_days) return `${base} 每${p.interval_days}日`
  return base
}

// 当 builderRule 变化时自动联动策略名（除非用户手动修改过）
watch(builderRule, (v) => {
  if (!strategyNameDirty.value) {
    strategyName.value = autoStrategyName(v)
  }
}, { deep: true, immediate: true })

// === V0.6.1：多策略并行回测模式 ===
interface MultiStratItem {
  type: string
  rule: StrategyRule
  name: string
  nameDirty: boolean
}

// 所有可选策略类型 + 元信息（icon/brief/category）
interface StratMeta {
  type: string; name: string; icon: string; color: string; category: string; brief: string;
  defaults: Record<string, any>;
}
const ALL_STRAT_META: StratMeta[] = [
  { type: 'ma_cross',       name: '双均线',         icon: '📈', color: '#60a5fa', category: '趋势', brief: '短均线上穿长均线买入', defaults: { short: 5, long: 20 } },
  { type: 'ma_arrange',     name: '均线多头排列',    icon: '🐲', color: '#60a5fa', category: '趋势', brief: '5/10/20/60 多头排列时持有', defaults: { periods: [5, 10, 20, 60], require_above_ma60: false } },
  { type: 'ma_pullback',    name: '回踩均线',       icon: '🎯', color: '#60a5fa', category: '趋势', brief: '上升趋势中回踩均线买入', defaults: { ma: 60, tolerance: 0.02, uptrend_period: 20 } },
  { type: 'macd',           name: 'MACD',           icon: '📊', color: '#a78bfa', category: '趋势', brief: 'DIFF 上穿 DEA 买入', defaults: { fast: 12, slow: 26, signal: 9 } },
  { type: 'macd_zero',      name: 'MACD 零轴金叉',  icon: '⚡', color: '#a78bfa', category: '趋势', brief: '零轴上方金叉买入', defaults: { fast: 12, slow: 26, signal: 9 } },
  { type: 'breakout',       name: '突破',           icon: '🚀', color: '#22d3ee', category: '趋势', brief: '突破 N 日新高买入', defaults: { period: 20 } },
  { type: 'turtle',         name: '海龟',           icon: '🐢', color: '#10b981', category: '趋势', brief: '唐奇安通道双周期', defaults: { in_period: 20, out_period: 10 } },
  { type: 'boll_breakout',  name: '布林带突破',     icon: '💥', color: '#10b981', category: '趋势', brief: '上穿布林上轨买入', defaults: { period: 20, std: 2 } },
  { type: 'rsi',            name: 'RSI',            icon: '⚡', color: '#fbbf24', category: '震荡', brief: '超卖买入，超买卖出', defaults: { period: 14, oversold: 30, overbought: 70 } },
  { type: 'kdj',            name: 'KDJ',            icon: '🔀', color: '#fbbf24', category: '震荡', brief: '低位金叉买入，高位死叉卖出', defaults: { n: 9, m1: 3, m2: 3, buy: 20, sell: 80 } },
  { type: 'cci',            name: 'CCI',            icon: '🌐', color: '#fbbf24', category: '震荡', brief: 'CCI < -100 买入，> +100 卖出', defaults: { period: 20, buy: -100, sell: 100 } },
  { type: 'wr',             name: 'Williams %R',    icon: '〽️', color: '#fbbf24', category: '震荡', brief: '超卖反弹买，超买回落卖', defaults: { period: 14, buy: -80, sell: -20 } },
  { type: 'boll',           name: '布林带',         icon: '🎯', color: '#f97316', category: '震荡', brief: '触下轨买入，触上轨卖出', defaults: { period: 20, std: 2 } },
  { type: 'swing',          name: '波段',           icon: '🌊', color: '#ec4899', category: '震荡', brief: '高位回撤买，低位反弹卖', defaults: { drawdown: 0.1, rebound: 0.05 } },
  { type: 'volume_breakout',name: '放量突破',       icon: '🔥', color: '#fb923c', category: '量价', brief: '放量突破 N 日新高', defaults: { price_period: 20, vol_ratio: 2.0, exit_period: 10 } },
  { type: 'vol_quiet_break',name: '缩量后放量',     icon: '💎', color: '#fb923c', category: '量价', brief: '缩量整理后放量突破', defaults: { quiet_period: 20, quiet_vol_ratio: 0.7, break_vol_ratio: 1.5 } },
  { type: 'obv',            name: 'OBV',            icon: '🌀', color: '#fb923c', category: '量价', brief: 'OBV 上穿均线买入', defaults: { period: 20 } },
  { type: 'momentum',       name: 'N 日动量',       icon: '🏃', color: '#f472b6', category: '动量', brief: '强者恒强：N 日涨幅过阈值', defaults: { period: 20, buy_pct: 0.05, sell_pct: -0.05 } },
  { type: 'new_high',       name: '52 周新高',      icon: '👑', color: '#f472b6', category: '动量', brief: '突破 250 日新高买入', defaults: { period: 250, exit_pct: -0.07 } },
  { type: 'atr_trailing',   name: 'ATR 跟踪止损',   icon: '🛡️', color: '#ef4444', category: '风控', brief: '入场后用 K×ATR 跟踪止损', defaults: { atr_period: 14, atr_mult: 3.0, entry_short: 5, entry_long: 20 } },
  { type: 'stop_loss',      name: '止损止盈',       icon: '🚦', color: '#ef4444', category: '风控', brief: '亏 5% 止损，盈 15% 止盈', defaults: { entry_short: 5, entry_long: 20, stop_loss: -0.05, take_profit: 0.15 } },
  { type: 'grid',           name: '网格',           icon: '🎰', color: '#06b6d4', category: '网格', brief: '区间分格逐格加减仓', defaults: { lower_pct: -0.10, upper_pct: 0.10, grids: 10 } },
  { type: 'dca',            name: '定投',           icon: '💰', color: '#4ade80', category: '定投', brief: '定期定额买入', defaults: { interval_days: 20, amount_per_buy: 1000 } },
  { type: 'dca_smart',      name: '智能定投',       icon: '🤖', color: '#4ade80', category: '定投', brief: '跌破年线加倍买入', defaults: { interval_days: 5, base_amount: 500, drop_5pct_extra: 1.5, drop_10pct_extra: 2.5, ma: 250 } },
  { type: 'buy_hold',       name: '买入持有',       icon: '🏛', color: '#94a3b8', category: '基准', brief: '起始日买入持有到底', defaults: {} },
]
const STRAT_META_MAP: Record<string, StratMeta> = Object.fromEntries(ALL_STRAT_META.map(s => [s.type, s]))

// 核心数据：当前已选的策略列表（统一处理单/多策略）
// 单策略 = 1 项，多策略 = N 项；提交时若 length===1 走 run_async，>=2 走 run_multi_async
const selectedStrats = ref<MultiStratItem[]>([
  { type: 'ma_cross', rule: { type: 'ma_cross', params: { short: 5, long: 20 }, description: '' }, name: '双均线 5/20', nameDirty: false },
])
// 当前在右侧"参数面板"中正在编辑的策略 index（用于顶部 tabs 切换）
const activeStratIdx = ref(0)
// 下拉多选时使用的 type 数组（v-model 绑定）
const selectedStratTypes = computed({
  get: () => selectedStrats.value.map(s => s.type),
  set: (newTypes: string[]) => {
    if (!newTypes.length) {
      ElMessage.warning('至少需要选择 1 个策略')
      return
    }
    if (newTypes.length > 6) {
      ElMessage.warning('一次最多对比 6 个策略，超出已忽略')
      newTypes = newTypes.slice(0, 6)
    }
    // 保留已配置的策略参数；新增的用 defaults
    const oldByType: Record<string, MultiStratItem> = {}
    for (const s of selectedStrats.value) {
      // 如果同 type 多次出现，按出现顺序使用
      const k = s.type + ':' + (oldByType[s.type] ? Object.keys(oldByType).filter(x => x.startsWith(s.type + ':')).length : 0)
      oldByType[k] = s
    }
    const out: MultiStratItem[] = []
    const usedKeys = new Set<string>()
    for (const t of newTypes) {
      // 优先复用已有
      let reused = false
      for (const k of Object.keys(oldByType)) {
        if (k.startsWith(t + ':') && !usedKeys.has(k)) {
          out.push(oldByType[k])
          usedKeys.add(k)
          reused = true
          break
        }
      }
      if (!reused) {
        const meta = STRAT_META_MAP[t]
        out.push({
          type: t,
          rule: { type: t, params: { ...(meta?.defaults || {}) }, description: '' },
          name: meta?.name || t,
          nameDirty: false,
        })
      }
    }
    selectedStrats.value = out
    if (activeStratIdx.value >= out.length) activeStratIdx.value = Math.max(0, out.length - 1)
  },
})
// 是否多策略对比模式（基于 length 自动）
const isMulti = computed(() => selectedStrats.value.length >= 2)

// 按分类分组（用于下拉的 option-group）
const stratGroupedOptions = computed(() => {
  const order = ['趋势', '震荡', '量价', '动量', '风控', '网格', '定投', '基准']
  const m: Record<string, StratMeta[]> = {}
  for (const s of ALL_STRAT_META) {
    if (!m[s.category]) m[s.category] = []
    m[s.category].push(s)
  }
  return order.filter(k => m[k]).map(k => ({ category: k, items: m[k] }))
})

function removeStrategy(idx: number) {
  if (selectedStrats.value.length <= 1) {
    ElMessage.warning('至少保留一个策略')
    return
  }
  selectedStrats.value.splice(idx, 1)
  if (activeStratIdx.value >= selectedStrats.value.length) {
    activeStratIdx.value = selectedStrats.value.length - 1
  }
}

// 监听当前活跃策略的 rule 变化，自动联动 name
watch(() => selectedStrats.value[activeStratIdx.value]?.rule, (v) => {
  const it = selectedStrats.value[activeStratIdx.value]
  if (it && !it.nameDirty && v) {
    it.name = autoStrategyName(v)
    it.type = v.type
  }
}, { deep: true })

const result = ref<BacktestResponse | null>(null)
const running = ref(false)
const chartRef = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null

const templates = ref<any[]>([])

// === V0.6：异步任务 ===
const tasks = ref<any[]>([])
const tasksTotal = ref(0)
const tasksPage = ref(1)
const tasksPageSize = ref(10)
const tasksActiveCount = ref(0)
const tasksLoading = ref(false)
const currentTaskId = ref<number | null>(null)   // 当前正在跑/查看的任务
let pollTimer: any = null
let lastTasksHash = ''   // 上次任务列表 hash，用于跳过无变化的更新

// === 多策略对比 ===
const selectedCompareIds = ref<number[]>([])     // 用户勾选准备对比的任务
const compareDialog = ref(false)
const compareLoading = ref(false)
const compareItems = ref<any[]>([])              // /compare 返回的对比数据
const compareChartRef = ref<HTMLDivElement | null>(null)         // 净值对比图
const drawdownChartRef = ref<HTMLDivElement | null>(null)        // 回撤对比图
const scatterChartRef = ref<HTMLDivElement | null>(null)         // 风险收益散点
const heatmapChartRef = ref<HTMLDivElement | null>(null)         // 月度收益热力
let compareChart: echarts.ECharts | null = null
let drawdownChart: echarts.ECharts | null = null
let scatterChart: echarts.ECharts | null = null
let heatmapChart: echarts.ECharts | null = null

// AI 分析
const aiAnalysisMd = ref('')
const aiAnalysisLoading = ref(false)
const aiAnalysisUsedLlm = ref(false)
const aiAnalysisError = ref('')
const aiAnalysisCached = ref(false)
const aiAnalysisCachedAt = ref('')

// 当前查看交易明细的策略 idx（tabs 切换）
const tradesTabIdx = ref(0)

const autoCompareBatch = ref(false)              // 多策略提交后，所有任务完成时自动弹对比
const autoCompareBatchId = ref<string | null>(null)   // 当前要自动对比的批次 ID

function tasksHash(arr: any[]): string {
  // 仅取关键字段做 hash，避免 progress_msg 等噪音字段触发重渲染
  return arr.map(t => {
    if (t.kind === 'batch') {
      const memHash = (t.members || []).map((m: any) =>
        `${m.id}:${m.status}:${(m.progress || 0).toFixed(2)}`
      ).join(',')
      return `B${t.batch_id}:${t.status}:${(t.progress || 0).toFixed(2)}:[${memHash}]`
    }
    return `S${t.id}:${t.status}:${(t.progress || 0).toFixed(2)}:${t.result_id || ''}`
  }).join('|')
}

// V0.6.3：搜索筛选
const filterStatus = ref<string>('')
const filterRuleType = ref<string>('')
const filterKeyword = ref<string>('')
const filterDateRange = ref<[string, string] | null>(null)
const hasActiveFilters = computed(() =>
  !!(filterStatus.value || filterRuleType.value || filterKeyword.value || filterDateRange.value)
)
function clearFilters() {
  filterStatus.value = ''
  filterRuleType.value = ''
  filterKeyword.value = ''
  filterDateRange.value = null
  tasksPage.value = 1
  refreshTasks(true)
}
// 输入框 keyword 防抖
let keywordDebounceTimer: any = null
function onKeywordInput() {
  if (keywordDebounceTimer) clearTimeout(keywordDebounceTimer)
  keywordDebounceTimer = setTimeout(() => {
    tasksPage.value = 1
    refreshTasks(true)
  }, 350)
}

async function refreshTasks(force = false) {
  try {
    tasksLoading.value = true
    const params: any = {
      page: tasksPage.value,
      page_size: tasksPageSize.value,
    }
    if (filterStatus.value) params.status = filterStatus.value
    if (filterRuleType.value) params.rule_type = filterRuleType.value
    if (filterKeyword.value.trim()) params.keyword = filterKeyword.value.trim()
    if (filterDateRange.value && filterDateRange.value.length === 2) {
      params.start_from = filterDateRange.value[0]
      params.start_to = filterDateRange.value[1]
    }
    const data = await api.listBacktestTasks(params)
    tasksTotal.value = data.total
    tasksActiveCount.value = data.active_count
    const h = tasksHash(data.items)
    if (force || h !== lastTasksHash) {
      lastTasksHash = h
      tasks.value = data.items
    }
  } catch (e: any) {
    console.warn('refreshTasks failed', e)
  } finally {
    tasksLoading.value = false
  }
}

function onTasksPageChange(p: number) {
  tasksPage.value = p
  refreshTasks(true)
}
function onTasksPageSizeChange(s: number) {
  tasksPageSize.value = s
  tasksPage.value = 1
  refreshTasks(true)
}

function startFastPolling() {
  stopPolling()
  pollTimer = setInterval(async () => {
    await refreshTasks()
    // 没有 running/pending 任务时降级到低频
    if (tasksActiveCount.value === 0) {
      // 多策略提交后 → 找到对应 batch 行，自动开对比
      if (autoCompareBatch.value && autoCompareBatchId.value) {
        autoCompareBatch.value = false
        const target = tasks.value.find(
          (t: any) => t.kind === 'batch' && t.batch_id === autoCompareBatchId.value
        )
        autoCompareBatchId.value = null
        if (target) {
          await openBatchCompare(target)
        }
      }
      startSlowPolling()
    }
  }, 3000)
}

function startSlowPolling() {
  stopPolling()
  pollTimer = setInterval(() => refreshTasks(), 30000)
}

function stopPolling() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

onUnmounted(() => stopPolling())

onMounted(async () => {
  pools.value = await api.pools()
  if (pools.value.length) activePool.value = pools.value[0].code
  indexPoolNames()   // 缓存所有内置池标的的中文名
  templates.value = await api.templates()
  const now = new Date()
  const start = new Date(now.getFullYear() - 2, now.getMonth(), now.getDate())
  const fmt = (d: Date) => `${d.getFullYear()}${String(d.getMonth()+1).padStart(2,'0')}${String(d.getDate()).padStart(2,'0')}`
  dateRange.value = [fmt(start), fmt(now)]
  // 加载任务列表 + 初始低频轮询；只有提交新任务时才会切到高频
  await refreshTasks(true)
  tasksActiveCount.value > 0 ? startFastPolling() : startSlowPolling()
})

watch(activePool, () => { selected.value = [] })

function applyTemplate(t: any) {
  // 模板套用策略：
  // - 单策略模式（length==1）：替换当前策略
  // - 多策略模式（length>=2）：追加为新策略（最多 6 个），自动 focus 到新 tab
  const newItem: MultiStratItem = {
    type: t.type,
    rule: { type: t.type, params: { ...t.params }, description: t.description || '' },
    name: t.name,
    nameDirty: false,
  }

  if (selectedStrats.value.length <= 1) {
    // 单策略：直接替换
    selectedStrats.value = [newItem]
    activeStratIdx.value = 0
    ElMessage.success(`已套用模板：${t.name}`)
  } else {
    // 多策略：追加（去重——若同名+同参已存在则不重复加）
    if (selectedStrats.value.length >= 6) {
      ElMessage.warning('已达最大对比数量 6 个，请先移除一个再套用')
      return
    }
    const dupIdx = selectedStrats.value.findIndex(s =>
      s.type === newItem.type &&
      JSON.stringify(s.rule.params) === JSON.stringify(newItem.rule.params)
    )
    if (dupIdx >= 0) {
      activeStratIdx.value = dupIdx
      ElMessage.info(`已存在相同策略：${selectedStrats.value[dupIdx].name}，已自动切换`)
      return
    }
    selectedStrats.value.push(newItem)
    activeStratIdx.value = selectedStrats.value.length - 1
    ElMessage.success(`已加入对比：${t.name}（当前共 ${selectedStrats.value.length} 个策略）`)
  }

  // 自然语言模式下也同步 desc 字段
  strategyDesc.value = t.description || strategyDesc.value
}

async function parseAndRun() {
  if (!selected.value.length) { ElMessage.warning('请至少选择一个标的'); return }
  if (!dateRange.value) { ElMessage.warning('请选择回测区间'); return }

  // 自然语言模式：必须先解析
  if (inputMode.value === 'nlp') {
    if (!nlpParsedRules.value.length) {
      ElMessage.warning('请先点击「🪄 解析」按钮，解析自然语言策略后再提交')
      return
    }
    // 把解析结果应用到 selectedStrats（用户可能已经做了进一步编辑）
    selectedStrats.value = nlpParsedRules.value.map(r => ({
      type: r.type,
      rule: { ...r, params: { ...r.params } },
      name: autoStrategyName(r),
      nameDirty: false,
    }))
  }

  if (!selectedStrats.value.length) {
    ElMessage.warning('请至少选择一个策略')
    return
  }

  running.value = true
  try {
    const fmt = (s: string) => `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`
    const codeSummary = selected.value.length === 1
      ? selected.value[0]
      : `${selected.value[0]} 等 ${selected.value.length} 只`

    if (selectedStrats.value.length === 1) {
      // === 单策略 ===
      const item = selectedStrats.value[0]
      const resp = await api.runBacktestAsync({
        rule: item.rule, ts_codes: selected.value,
        start_date: dateRange.value[0], end_date: dateRange.value[1],
        initial_cash: initialCash.value, commission: commission.value, slippage: slippage.value,
        strategy_name: item.name,
      })
      if (!resp.success) { ElMessage.error(resp.message || '提交失败'); return }
      currentTaskId.value = resp.task_id
      ElMessage.success(`已提交任务 #${resp.task_id}`)

      tasksPage.value = 1
      tasks.value = [
        {
          kind: 'single',
          id: resp.task_id,
          name: item.name,
          status: 'pending', progress: 0, progress_msg: '排队中',
          ts_codes_summary: codeSummary,
          start_date: fmt(dateRange.value[0]),
          end_date: fmt(dateRange.value[1]),
          result_id: null, error: null,
          created_at: new Date().toLocaleString('sv-SE').slice(0, 19),
        },
        ...tasks.value,
      ]
      tasksTotal.value += 1
      tasksActiveCount.value += 1
    } else {
      // === 多策略并行 ===
      const resp = await api.runBacktestMultiAsync({
        rules: selectedStrats.value.map(s => s.rule),
        strategy_names: selectedStrats.value.map(s => s.name),
        ts_codes: selected.value,
        start_date: dateRange.value[0], end_date: dateRange.value[1],
        initial_cash: initialCash.value, commission: commission.value, slippage: slippage.value,
      })
      if (!resp.success) { ElMessage.error(resp.message || '提交失败'); return }
      ElMessage.success(`已提交 ${resp.task_count} 个策略对比任务（批次 ${resp.batch_id.slice(-6)}）`)

      tasksPage.value = 1
      const placeholderMembers = resp.tasks.map((t, idx) => ({
        id: t.task_id, name: t.name, status: 'pending', progress: 0, progress_msg: '排队中',
        result_id: null, ts_codes_summary: codeSummary,
        start_date: fmt(dateRange.value![0]), end_date: fmt(dateRange.value![1]),
        batch_id: resp.batch_id, batch_size: resp.task_count, batch_index: idx,
      }))
      tasks.value = [
        {
          kind: 'batch',
          id: `batch:${resp.batch_id}`, batch_id: resp.batch_id,
          name: `🔬 多策略对比（${resp.task_count} 个）`,
          status: 'pending', progress: 0, progress_msg: `已完成 0/${resp.task_count}`,
          ts_codes_summary: codeSummary,
          start_date: fmt(dateRange.value[0]), end_date: fmt(dateRange.value[1]),
          size: resp.task_count, members: placeholderMembers,
          created_at: new Date().toLocaleString('sv-SE').slice(0, 19),
        },
        ...tasks.value,
      ]
      tasksTotal.value += 1
      tasksActiveCount.value += resp.task_count
      autoCompareBatch.value = true
      autoCompareBatchId.value = resp.batch_id
    }

    await refreshTasks(true)
    startFastPolling()
  } catch (err: any) {
    ElMessage.error(err.message)
  } finally {
    running.value = false
  }
}

// === V0.6：查看任务报告 ===
async function viewTaskReport(task: any) {
  if (task.status !== 'succeeded') {
    ElMessage.warning(`任务状态为「${statusLabel(task.status)}」，无法查看报告`)
    return
  }
  if (!task.result_id) {
    ElMessage.warning('未找到回测结果（result_id 为空）')
    return
  }
  try {
    const resp = await api.getBacktestResult(task.result_id)
    if (!resp || !resp.success) {
      ElMessage.error((resp && resp.message) || '加载报告失败')
      return
    }
    result.value = resp
    currentTaskId.value = task.id
    // 等结果区 v-if 渲染 + ref 绑定完成
    await nextTick()
    await new Promise(r => setTimeout(r, 50))
    drawChart()
    // 滚动到结果区
    setTimeout(() => {
      const el = document.querySelector('.result-anchor')
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }, 100)
    ElMessage.success(`已加载任务 #${task.id} 的回测报告`)
  } catch (e: any) {
    console.error('viewTaskReport error', e)
    ElMessage.error(e?.message || '加载报告失败（控制台有详细堆栈）')
  }
}

async function deleteTask(task: any) {
  try {
    await ElMessageBox.confirm(`确定删除任务 #${task.id}（${task.name}）的记录？`, '确认', {
      confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning',
    })
  } catch { return }
  try {
    await api.deleteBacktestTask(task.id)
    ElMessage.success('已删除')
    // 同时从对比勾选中移除
    selectedCompareIds.value = selectedCompareIds.value.filter(i => i !== task.id)
    await refreshTasks()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

// === 多策略对比 ===
async function openBatchCompare(batchRow: any) {
  // 收集 batch 内所有 succeeded 子任务的 id
  const ids = (batchRow.members || [])
    .filter((m: any) => m.status === 'succeeded' && m.result_id)
    .map((m: any) => m.id)
  if (ids.length < 2) {
    ElMessage.warning('该批次成功完成的任务不足 2 个，无法对比')
    return
  }
  selectedCompareIds.value = ids
  await openCompareDialog()
}

async function deleteBatch(batchRow: any) {
  try {
    await ElMessageBox.confirm(
      `确定删除整个批次「${batchRow.name}」？将删除其下 ${batchRow.size} 个子任务的所有记录。`,
      '确认', { confirmButtonText: '全部删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch { return }
  try {
    for (const m of batchRow.members || []) {
      if (m.status !== 'running') {
        try { await api.deleteBacktestTask(m.id) } catch { /* ignore */ }
      }
    }
    ElMessage.success('已删除批次')
    await refreshTasks(true)
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function openCompareDialog() {
  if (selectedCompareIds.value.length < 2) {
    ElMessage.warning('请至少勾选 2 个任务进行对比')
    return
  }
  compareDialog.value = true
  compareLoading.value = true
  aiAnalysisMd.value = ''
  aiAnalysisError.value = ''
  aiAnalysisCached.value = false
  aiAnalysisCachedAt.value = ''
  tradesTabIdx.value = 0
  try {
    const resp = await api.compareBacktestTasks(selectedCompareIds.value)
    compareItems.value = resp.items || []
    await nextTick()
    drawAllCompareCharts()
    // 异步加载 AI 分析
    loadAiAnalysis()
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    compareLoading.value = false
  }
}

async function loadAiAnalysis(force = false) {
  aiAnalysisLoading.value = true
  aiAnalysisError.value = ''
  try {
    const resp = await api.compareBacktestAnalyze(selectedCompareIds.value, force)
    aiAnalysisMd.value = resp.analysis_md || ''
    aiAnalysisUsedLlm.value = !!resp.used_llm
    aiAnalysisCached.value = !!resp.cached
    aiAnalysisCachedAt.value = resp.cached_at || ''
    if (resp.llm_error) aiAnalysisError.value = resp.llm_error
  } catch (e: any) {
    aiAnalysisError.value = e.message || '分析失败'
  } finally {
    aiAnalysisLoading.value = false
  }
}

const COMPARE_COLORS = ['#60a5fa', '#a78bfa', '#fbbf24', '#10b981', '#f472b6', '#22d3ee', '#fb923c', '#ef4444']

function drawAllCompareCharts() {
  drawCompareChart()
  drawDrawdownChart()
  drawScatterChart()
  drawHeatmapChart()
}

const validCompareItems = computed(() =>
  compareItems.value.filter(it => !it.skip && it.equity_curve?.length)
)

function drawCompareChart() {
  if (!compareChartRef.value) return
  registerTheme()
  if (compareChart) { try { compareChart.dispose() } catch {} compareChart = null }
  compareChart = echarts.init(compareChartRef.value, TECH_THEME)

  const validItems = validCompareItems.value
  if (!validItems.length) {
    compareChart.setOption({ title: { text: '无可对比数据', left: 'center', top: 'middle', textStyle: { color: '#94a3b8' } } }, true)
    return
  }
  const dateSet = new Set<string>()
  validItems.forEach(it => it.equity_curve.forEach((p: any) => dateSet.add(p.date)))
  const dates = Array.from(dateSet).sort()

  const series = validItems.map((it, idx) => {
    const map = new Map<string, number>()
    for (const p of it.equity_curve) map.set(p.date, p.value)
    let last = it.initial_cash
    const data = dates.map(d => {
      const v = map.get(d)
      if (v != null) last = v
      return +(last / it.initial_cash).toFixed(4)
    })
    return {
      name: `${it.name}`,
      type: 'line', data, smooth: 0.6, smoothMonotone: 'x', showSymbol: false, sampling: 'lttb',
      lineStyle: { width: 2.2, color: COMPARE_COLORS[idx % COMPARE_COLORS.length] },
      itemStyle: { color: COMPARE_COLORS[idx % COMPARE_COLORS.length] },
      emphasis: { focus: 'series', lineStyle: { width: 3 } },
    }
  })
  series.push({
    name: '基准 1.0', type: 'line', data: dates.map(() => 1), smooth: false, showSymbol: false,
    lineStyle: { color: '#5a6480', type: 'dashed', width: 1 } as any,
    itemStyle: { color: '#5a6480' } as any,
  } as any)

  compareChart.setOption({
    animation: false,
    legend: { type: 'scroll', top: 6 },
    grid: { left: 60, right: 24, top: 50, bottom: 60 },
    tooltip: {
      trigger: 'axis',
      valueFormatter: (v: any) => typeof v === 'number' ? v.toFixed(4) : String(v),
    },
    xAxis: { type: 'category', data: dates, boundaryGap: false },
    yAxis: { type: 'value', scale: true, splitLine: { lineStyle: { type: 'dashed' } }, name: '净值倍数' },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 20, bottom: 20 }],
    series,
  } as any, true)
}

function drawDrawdownChart() {
  if (!drawdownChartRef.value) return
  registerTheme()
  if (drawdownChart) { try { drawdownChart.dispose() } catch {} drawdownChart = null }
  drawdownChart = echarts.init(drawdownChartRef.value, TECH_THEME)

  const validItems = validCompareItems.value
  if (!validItems.length) return

  const dateSet = new Set<string>()
  validItems.forEach(it => (it.drawdown_curve || []).forEach((p: any) => dateSet.add(p.date)))
  const dates = Array.from(dateSet).sort()

  const series = validItems.map((it, idx) => {
    const map = new Map<string, number>()
    for (const p of it.drawdown_curve || []) map.set(p.date, p.drawdown)
    let last = 0
    const data = dates.map(d => {
      const v = map.get(d)
      if (v != null) last = v
      return +(last * 100).toFixed(2)
    })
    return {
      name: it.name,
      type: 'line', data, smooth: 0.6, smoothMonotone: 'x', showSymbol: false, sampling: 'lttb',
      lineStyle: { width: 1.8, color: COMPARE_COLORS[idx % COMPARE_COLORS.length] },
      itemStyle: { color: COMPARE_COLORS[idx % COMPARE_COLORS.length] },
      areaStyle: { color: COMPARE_COLORS[idx % COMPARE_COLORS.length], opacity: 0.08 },
    }
  })

  drawdownChart.setOption({
    animation: false,
    legend: { type: 'scroll', top: 6 },
    grid: { left: 60, right: 24, top: 50, bottom: 50 },
    tooltip: {
      trigger: 'axis',
      valueFormatter: (v: any) => typeof v === 'number' ? `${v.toFixed(2)}%` : String(v),
    },
    xAxis: { type: 'category', data: dates, boundaryGap: false },
    yAxis: { type: 'value', scale: true, name: '回撤 %', max: 0,
             axisLabel: { formatter: (v: number) => `${v.toFixed(0)}%` },
             splitLine: { lineStyle: { type: 'dashed' } } },
    dataZoom: [{ type: 'inside' }],
    series,
  } as any, true)
}

function drawScatterChart() {
  if (!scatterChartRef.value) return
  registerTheme()
  if (scatterChart) { try { scatterChart.dispose() } catch {} scatterChart = null }
  scatterChart = echarts.init(scatterChartRef.value, TECH_THEME)

  const validItems = validCompareItems.value
  if (!validItems.length) return

  const data = validItems.map((it, idx) => ({
    name: it.name,
    value: [
      +((it.max_drawdown || 0) * 100).toFixed(2),     // x: 最大回撤
      +((it.annual_return || 0) * 100).toFixed(2),    // y: 年化收益
      Math.max(8, Math.min(40, (it.sharpe || 0) * 20 + 20)),  // 气泡大小
      it.sharpe || 0,
    ],
    itemStyle: { color: COMPARE_COLORS[idx % COMPARE_COLORS.length] },
  }))

  scatterChart.setOption({
    animation: false,
    grid: { left: 70, right: 30, top: 30, bottom: 60 },
    tooltip: {
      trigger: 'item',
      formatter: (p: any) => `<b>${p.data.name}</b><br/>
        最大回撤: ${p.data.value[0].toFixed(2)}%<br/>
        年化收益: ${p.data.value[1].toFixed(2)}%<br/>
        夏普: ${p.data.value[3].toFixed(2)}`,
    },
    xAxis: {
      type: 'value', name: '最大回撤 %', nameLocation: 'middle', nameGap: 30,
      max: 0, axisLabel: { formatter: (v: number) => `${v}%` },
      splitLine: { lineStyle: { type: 'dashed' } },
    },
    yAxis: {
      type: 'value', name: '年化收益 %', nameLocation: 'middle', nameGap: 50,
      axisLabel: { formatter: (v: number) => `${v}%` },
      splitLine: { lineStyle: { type: 'dashed' } },
    },
    series: [{
      type: 'scatter',
      symbolSize: (val: any) => val[2],
      data,
      label: {
        show: true, position: 'top', formatter: (p: any) => p.data.name, fontSize: 11,
      },
      emphasis: { scale: 1.3 },
    }],
  } as any, true)
}

function drawHeatmapChart() {
  if (!heatmapChartRef.value) return
  registerTheme()
  if (heatmapChart) { try { heatmapChart.dispose() } catch {} heatmapChart = null }
  heatmapChart = echarts.init(heatmapChartRef.value, TECH_THEME)

  const validItems = validCompareItems.value
  if (!validItems.length) return

  // 收集所有月份 union
  const monthSet = new Set<string>()
  validItems.forEach(it => (it.monthly_returns || []).forEach((m: any) => monthSet.add(m.month)))
  const months = Array.from(monthSet).sort()
  const stratNames = validItems.map(it => it.name)

  const data: any[] = []
  let maxAbs = 0
  validItems.forEach((it, sidx) => {
    const map = new Map<string, number>()
    for (const m of it.monthly_returns || []) map.set(m.month, m.ret)
    months.forEach((mo, midx) => {
      const r = map.get(mo)
      if (r == null) {
        data.push([midx, sidx, '-'])
      } else {
        const pct = +(r * 100).toFixed(2)
        data.push([midx, sidx, pct])
        if (Math.abs(pct) > maxAbs) maxAbs = Math.abs(pct)
      }
    })
  })

  heatmapChart.setOption({
    animation: false,
    grid: { left: 140, right: 30, top: 30, bottom: 80 },
    tooltip: {
      formatter: (p: any) => {
        if (p.data[2] === '-') return `${stratNames[p.data[1]]} - ${months[p.data[0]]}<br/>无数据`
        return `<b>${stratNames[p.data[1]]}</b><br/>${months[p.data[0]]}: ${p.data[2] >= 0 ? '+' : ''}${p.data[2]}%`
      },
    },
    xAxis: {
      type: 'category', data: months, splitArea: { show: true },
      axisLabel: { fontSize: 10, rotate: 45 },
    },
    yAxis: {
      type: 'category', data: stratNames, splitArea: { show: true },
      axisLabel: { fontSize: 11 },
    },
    visualMap: {
      min: -maxAbs, max: maxAbs, calculable: true, orient: 'horizontal',
      left: 'center', bottom: 5, itemWidth: 12, itemHeight: 100,
      inRange: { color: ['#ef4444', '#1f2937', '#10b981'] },
      textStyle: { color: '#94a3b8' },
    },
    series: [{
      type: 'heatmap', data,
      label: {
        show: true, fontSize: 10,
        formatter: (p: any) => p.data[2] === '-' ? '' : (p.data[2] >= 0 ? '+' : '') + p.data[2],
      },
      emphasis: { itemStyle: { borderColor: '#fff', borderWidth: 1 } },
    }],
  } as any, true)
}

const compareSorted = computed(() => {
  return [...compareItems.value]
    .filter(it => !it.skip)
    .sort((a, b) => (b.total_return || 0) - (a.total_return || 0))
})

const comparePct = (x: number | null | undefined) => x == null ? '—' : `${x >= 0 ? '+' : ''}${(x * 100).toFixed(2)}%`

// 选中的策略的交易明细（含日期格式化）
const currentTrades = computed(() => {
  const it = validCompareItems.value[tradesTabIdx.value]
  if (!it) return []
  return (it.trades || []).slice().reverse()  // 最新的在前
})

// AI 分析 markdown → html
const aiAnalysisHtml = computed(() => aiAnalysisMd.value ? marked.parse(aiAnalysisMd.value) as string : '')

function statusTagType(status: string) {
  return ({
    pending:   'info',
    running:   'warning',
    succeeded: 'success',
    failed:    'danger',
  } as any)[status] || 'info'
}
function statusLabel(status: string) {
  return ({
    pending:   '排队中',
    running:   '运行中',
    succeeded: '已完成',
    failed:    '失败',
  } as any)[status] || status
}
// 把任务的 ts_codes_summary（"600519.SH" / "600519.SH 等 3 只"）替换成"600519.SH 茅台 等 3 只"
function decorateSummary(summary?: string): string {
  if (!summary) return ''
  // 提取首个 ts_code
  const m = summary.match(/^([0-9A-Z]{6}\.[A-Z]{2})/)
  if (!m) return summary
  const code = m[1]
  const name = selectedNameMap.value[code]
  if (!name) return summary
  return summary.replace(code, `${code} ${name}`)
}

function drawChart() {
  if (!result.value || !chartRef.value) return
  registerTheme()
  // dispose 旧实例（DOM 可能已被 v-if 销毁重建过），重新初始化更稳健
  if (chart) {
    try { chart.dispose() } catch { /* ignore */ }
    chart = null
  }
  chart = echarts.init(chartRef.value, TECH_THEME)

  const curve = result.value.equity_curve || []
  const dates = curve.map(p => p.date)
  const values = curve.map(p => p.value)
  const cash = curve.map(p => p.cash)
  const pos = curve.map(p => p.position_value)
  const initial = result.value.initial_cash

  if (!dates.length) {
    // 空数据兜底
    chart.setOption({
      title: { text: '无净值数据', left: 'center', top: 'middle', textStyle: { color: '#94a3b8', fontSize: 14 } },
    }, true)
    return
  }

  chart.setOption({
    animation: false,
    legend: { data: ['总净值', '现金', '持仓市值', '基准（初始资金）'], top: 6 },
    grid: { left: 60, right: 24, top: 40, bottom: 60 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: dates, boundaryGap: false },
    yAxis: { type: 'value', scale: true, splitLine: { lineStyle: { type: 'dashed' } } },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 20, bottom: 20 }],
    series: [
      {
        name: '总净值', type: 'line', data: values, smooth: 0.6, smoothMonotone: 'x', showSymbol: false, sampling: 'lttb',
        lineStyle: { width: 2.2, color: '#60a5fa' },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(96,165,250,0.4)' },
            { offset: 1, color: 'rgba(96,165,250,0)' },
          ]),
        },
      },
      { name: '现金', type: 'line', data: cash, smooth: 0.6, smoothMonotone: 'x', showSymbol: false, sampling: 'lttb', lineStyle: { width: 1, color: '#fbbf24', type: 'dashed' } },
      { name: '持仓市值', type: 'line', data: pos, smooth: 0.6, smoothMonotone: 'x', showSymbol: false, sampling: 'lttb', lineStyle: { width: 1, color: '#a78bfa', type: 'dashed' } },
      { name: '基准（初始资金）', type: 'line', data: dates.map(() => initial), showSymbol: false, lineStyle: { color: '#5a6480', type: 'dashed', width: 1 } },
    ],
  }, true)
}

const reportHtml = computed(() => result.value?.report_md ? marked.parse(result.value.report_md) as string : '')
const pct = (x: number) => (x * 100).toFixed(2) + '%'
</script>

<template>
  <div class="page">
    <!-- 配置区 -->
    <div class="tech-card" style="padding: 18px;">
      <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 14px;">
        <el-icon style="color: var(--color-primary);"><DataLine /></el-icon>
        <span style="font-weight: 600; font-size: 14px;">回测配置</span>
      </div>

      <el-row :gutter="12">
        <el-col :span="6">
          <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px;">
            <span class="muted">📂 股票池</span>
            <el-switch v-model="remoteSearchMode" size="small" inline-prompt
                       active-text="🌐 全市场" inactive-text="📦 内置池" style="margin-left: auto;" />
          </div>
          <el-select v-if="!remoteSearchMode" v-model="activePool" style="width: 100%;" filterable>
            <el-option-group v-for="grp in backtestPoolGroups" :key="grp.label" :label="grp.label">
              <el-option v-for="p in grp.items" :key="p.code" :label="`${p.name} (${p.count})`" :value="p.code" />
            </el-option-group>
          </el-select>
          <div v-else class="muted" style="font-size: 11px; padding: 6px 0; line-height: 1.5;">
            🔎 在右侧框中输入代码 / 名称 / 拼音<br/>
            从全市场 6000+ A 股中筛选
          </div>
        </el-col>
        <el-col :span="10">
          <div class="muted" style="margin-bottom: 4px;">🎯 标的（可多选）</div>
          <!-- 内置池模式：直接列出 -->
          <el-select v-if="!remoteSearchMode" v-model="selected" multiple filterable collapse-tags collapse-tags-tooltip style="width: 100%;" placeholder="选择回测标的">
            <el-option v-for="it in items" :key="it.ts_code" :label="`${it.ts_code}  ${it.name}`" :value="it.ts_code" />
          </el-select>
          <!-- 全市场远程搜索 -->
          <el-select v-else v-model="selected" multiple filterable collapse-tags collapse-tags-tooltip
                     remote :remote-method="remoteSearch" :loading="remoteLoading"
                     style="width: 100%;" placeholder="输入代码/名称/拼音搜索（如 600519 / 茅台 / GZMT）">
            <el-option v-for="it in remoteOptions" :key="it.ts_code"
                       :label="`${it.ts_code}  ${it.name}${it.industry ? ' · '+it.industry : ''}`"
                       :value="it.ts_code" />
          </el-select>
        </el-col>
        <el-col :span="8">
          <div class="muted" style="margin-bottom: 4px;">🗓 区间</div>
          <el-date-picker v-model="dateRange" type="daterange" value-format="YYYYMMDD"
                          start-placeholder="起" end-placeholder="止" style="width: 100%;" />
        </el-col>
      </el-row>

      <el-row :gutter="12" style="margin-top: 12px;">
        <el-col :span="6">
          <div class="muted" style="margin-bottom: 4px;">💰 初始资金</div>
          <el-input-number v-model="initialCash" :min="1000" :step="10000" style="width: 100%;" />
        </el-col>
        <el-col :span="4">
          <div class="muted" style="margin-bottom: 4px;">手续费率</div>
          <el-input-number v-model="commission" :min="0" :max="0.01" :step="0.0001" :precision="4" style="width: 100%;" />
        </el-col>
        <el-col :span="4">
          <div class="muted" style="margin-bottom: 4px;">滑点率</div>
          <el-input-number v-model="slippage" :min="0" :max="0.01" :step="0.0001" :precision="4" style="width: 100%;" />
        </el-col>
        <el-col :span="10">
          <div class="muted" style="margin-bottom: 4px;">🏷 策略名 <span style="font-size: 11px; color: var(--text-secondary);">（自动生成，可修改）</span></div>
          <el-input v-model="strategyName" @input="strategyNameDirty = true" />
        </el-col>
      </el-row>

      <div class="strat-config-section">
        <!-- 大标题栏：策略配置 + 输入模式切换 + 模式徽章 -->
        <div class="strat-section-header">
          <div class="strat-section-title">
            <span class="strat-section-icon">🧪</span>
            <div>
              <div class="strat-section-name">策略配置</div>
              <div class="strat-section-sub">
                配置一个或多个策略，多策略将自动并行回测并生成对比报告
              </div>
            </div>
          </div>
          <div class="strat-mode-tabs">
            <button :class="['strat-mode-btn', { active: inputMode === 'builder' }]" @click="inputMode = 'builder'">
              🎛 可视化构建器
            </button>
            <button :class="['strat-mode-btn', { active: inputMode === 'nlp' }]" @click="inputMode = 'nlp'">
              🧠 自然语言
            </button>
          </div>
        </div>

        <!-- 模板快捷栏 -->
        <div class="strat-template-bar">
          <div class="strat-template-head">
            <span class="strat-template-label">⚡ 经典模板</span>
            <span class="strat-template-tip">点击套用 · 单策略=替换 / 多策略=追加</span>
          </div>
          <div class="strat-template-chips">
            <span v-for="t in templates.slice(0, 12)" :key="t.key"
                  class="strat-template-chip"
                  @click="applyTemplate(t)">
              <span class="chip-plus">+</span>{{ t.name }}
            </span>
          </div>
        </div>

        <!-- ============ 可视化构建器：下拉多选 + 选中卡片 + 参数 ============ -->
        <div v-if="inputMode === 'builder'" class="strat-builder-area">
          <div class="strat-picker-row">
            <span class="strat-picker-label">📦 选择策略</span>
            <el-select v-model="selectedStratTypes" multiple filterable collapse-tags collapse-tags-tooltip
                       placeholder="搜索/勾选 1~6 个策略，单个=普通回测，多个=并行对比"
                       style="flex: 1; max-width: none;" :max-collapse-tags="6" size="large">
              <el-option-group v-for="g in stratGroupedOptions" :key="g.category" :label="g.category">
                <el-option v-for="s in g.items" :key="s.type" :value="s.type" :label="s.name">
                  <div style="display: flex; align-items: center; gap: 8px;">
                    <span style="font-size: 14px;">{{ s.icon }}</span>
                    <span style="flex: 1;">{{ s.name }}</span>
                    <span class="muted" style="font-size: 11px;">{{ s.brief }}</span>
                  </div>
                </el-option>
              </el-option-group>
            </el-select>
            <el-tag v-if="selectedStrats.length === 1" size="default" type="info" effect="plain">单策略模式</el-tag>
            <el-tag v-else size="default" type="warning" effect="dark">🔬 {{ selectedStrats.length }} 策略对比</el-tag>
          </div>

          <!-- 多策略提示条 -->
          <div v-if="selectedStrats.length > 1" class="strat-multi-tip">
            <el-icon style="color: var(--color-primary); font-size: 16px;"><MagicStick /></el-icon>
            <span>
              共享同一份股票池/区间/资金 · 提交后<b>并行</b>回测，全部完成后<b>自动弹出对比报告</b>
            </span>
          </div>

          <!-- 策略 Tabs：每个策略一个 tab，内含对应参数面板 -->
          <el-tabs v-model="activeStratIdx" type="card" :closable="selectedStrats.length > 1"
                   class="strat-tabs"
                   @tab-remove="(idx: any) => removeStrategy(Number(idx))">
            <el-tab-pane v-for="(s, idx) in selectedStrats" :key="idx" :name="idx">
              <template #label>
                <span :style="{ color: COMPARE_COLORS[idx % 8], fontSize: '15px' }">
                  {{ STRAT_META_MAP[s.type]?.icon || '●' }}
                </span>
                <span style="margin-left: 4px; font-weight: 600;">{{ s.name }}</span>
              </template>

              <div class="strat-tab-body">
                <!-- 选中策略的介绍卡片 -->
                <div class="strat-intro-card">
                  <div style="display: flex; align-items: center; gap: 14px;">
                    <span style="font-size: 32px;">{{ STRAT_META_MAP[s.type]?.icon }}</span>
                    <div style="flex: 1;">
                      <div style="font-size: 18px; font-weight: 700;" :style="{ color: STRAT_META_MAP[s.type]?.color }">
                        {{ STRAT_META_MAP[s.type]?.name }}
                      </div>
                      <div class="muted" style="font-size: 12px; margin-top: 4px;">
                        <el-tag size="small" type="info" effect="plain" style="margin-right: 6px;">
                          {{ STRAT_META_MAP[s.type]?.category }}
                        </el-tag>
                        {{ STRAT_META_MAP[s.type]?.brief }}
                      </div>
                    </div>
                    <div style="display: flex; align-items: center; gap: 8px;">
                      <span class="muted" style="font-size: 12px;">策略名：</span>
                      <el-input v-model="s.name" size="default" style="width: 260px;"
                                @input="s.nameDirty = true" />
                    </div>
                  </div>
                </div>

                <!-- 参数配置 -->
                <StrategyBuilder v-model="s.rule" :show-save="false" :hide-card-grid="true" />
              </div>
            </el-tab-pane>
          </el-tabs>
        </div>

        <!-- ============ 自然语言：先解析，后提交 ============ -->
        <div v-else class="strat-builder-area">
          <div class="nlp-tip">
            <el-icon style="color: var(--color-primary);"><InfoFilled /></el-icon>
            <span style="font-size: 12px;">
              支持单/多策略，多策略请用「；」「策略1：xxx 策略2：yyy」「1) ... 2) ...」等分隔。
              <b>必须先解析才能提交</b>。
            </span>
          </div>
          <el-input v-model="strategyDesc" type="textarea" :rows="4"
                    placeholder="单策略：5日均线上穿20日均线时买入，下穿时卖出&#10;多策略：策略1：双均线 5/20；策略2：RSI 14 30/70；策略3：MACD 12/26/9" />
          <div style="display: flex; align-items: center; gap: 12px; margin-top: 10px;">
            <el-checkbox v-model="useLLM" style="color: var(--text-secondary);">使用 LLM 解析（Qwen3-235B，更智能）</el-checkbox>
            <el-button type="primary" :loading="nlpParsing" size="default" @click="parseNlp">
              🪄 {{ nlpParsing ? '解析中...' : '解析策略' }}
            </el-button>
            <el-button v-if="nlpParsedRules.length" size="default" @click="clearNlpResult">清空解析</el-button>
            <el-tag v-if="nlpParsedRules.length" size="default" type="success">
              ✅ 已识别 {{ nlpParsedRules.length }} 个策略{{ nlpUsedLlm ? '（LLM）' : '（关键词）' }}
            </el-tag>
            <span v-else class="muted" style="font-size: 11px;">未解析</span>
          </div>
          <div v-if="nlpParseMsg" class="muted" style="font-size: 11px; margin-top: 6px;">
            {{ nlpParseMsg }}
          </div>

          <!-- 解析结果展示 -->
          <div v-if="selectedStrats.length && nlpParsedRules.length" style="margin-top: 16px;">
            <div style="font-size: 13px; font-weight: 600; margin-bottom: 10px; display: flex; align-items: center; gap: 6px;">
              <span>📋 解析结果</span>
              <span class="muted" style="font-size: 11px; font-weight: 400;">（可继续编辑参数）</span>
            </div>
            <el-tabs v-model="activeStratIdx" type="card" :closable="selectedStrats.length > 1"
                     class="strat-tabs"
                     @tab-remove="(idx: any) => removeStrategy(Number(idx))">
              <el-tab-pane v-for="(s, idx) in selectedStrats" :key="idx" :name="idx">
                <template #label>
                  <span :style="{ color: COMPARE_COLORS[idx % 8], fontSize: '15px' }">
                    {{ STRAT_META_MAP[s.type]?.icon || '●' }}
                  </span>
                  <span style="margin-left: 4px; font-weight: 600;">{{ s.name }}</span>
                </template>
                <div class="strat-tab-body">
                  <div class="strat-intro-card">
                    <div style="display: flex; align-items: center; gap: 14px;">
                      <span style="font-size: 32px;">{{ STRAT_META_MAP[s.type]?.icon }}</span>
                      <div style="flex: 1;">
                        <div style="font-size: 17px; font-weight: 700;" :style="{ color: STRAT_META_MAP[s.type]?.color }">
                          {{ STRAT_META_MAP[s.type]?.name }}
                        </div>
                        <div class="muted" style="font-size: 12px; margin-top: 3px;">
                          {{ STRAT_META_MAP[s.type]?.brief }}
                        </div>
                      </div>
                      <el-input v-model="s.name" size="default" style="width: 240px;"
                                @input="s.nameDirty = true" />
                    </div>
                  </div>
                  <StrategyBuilder v-model="s.rule" :show-save="false" :hide-card-grid="true" />
                </div>
              </el-tab-pane>
            </el-tabs>
          </div>
        </div>
      </div>

      <div style="display: flex; gap: 12px; margin-top: 14px; align-items: center;">
        <el-button type="primary" :loading="running" size="large" @click="parseAndRun"
                   :disabled="inputMode === 'nlp' && !nlpParsedRules.length">
          {{ isMulti
            ? `🔬 提交 ${selectedStrats.length} 个策略对比回测`
            : '🚀 提交回测任务' }}
        </el-button>
        <span class="muted" style="font-size: 12px;">
          {{ isMulti
            ? '所有策略并行执行，完成后自动弹出对比报告'
            : (inputMode === 'nlp' && !nlpParsedRules.length)
              ? '⚠️ 请先点击「🪄 解析」按钮解析策略'
              : '任务将在后台异步执行，可在下方查看进度，完成后点击「查看报告」查看详情'
          }}
        </span>
      </div>
    </div>

    <!-- V0.6：回测任务列表 -->
    <div class="task-list-card">
      <div class="task-list-header">
        <el-icon style="color: var(--color-primary); margin-right: 6px;"><List /></el-icon>
        <span style="font-weight: 600; font-size: 14px;">📋 回测任务</span>
        <el-tag size="small" type="info">共 {{ tasksTotal }} 条</el-tag>
        <el-tag v-if="tasksActiveCount > 0" size="small" type="warning">
          🔄 {{ tasksActiveCount }} 个进行中
        </el-tag>
        <el-tag v-if="hasActiveFilters" size="small" type="success" effect="plain">已筛选</el-tag>
        <span class="muted" style="font-size: 11px;">
          {{ tasksActiveCount > 0 ? '每 3 秒自动刷新' : '空闲 · 每 30 秒刷新' }} · 多策略对比已自动折叠，点击 ▶ 展开
        </span>
        <div style="margin-left: auto; display: flex; gap: 6px;">
          <el-button size="small" v-if="hasActiveFilters" type="warning" plain @click="clearFilters">
            清空筛选
          </el-button>
          <el-button size="small" :loading="tasksLoading"
                     @click="() => refreshTasks(true)">🔄 手动刷新</el-button>
        </div>
      </div>

      <!-- 搜索筛选栏 -->
      <div class="task-filter-bar">
        <div class="filter-item">
          <el-input v-model="filterKeyword" size="default"
                    placeholder="🔍 搜索策略名 / 标的代码 / 名称（模糊）"
                    clearable
                    @input="onKeywordInput" @clear="onKeywordInput"
                    style="width: 280px;">
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
        </div>
        <div class="filter-item">
          <el-select v-model="filterStatus" size="default" placeholder="所有状态" clearable
                     @change="() => { tasksPage = 1; refreshTasks(true) }" style="width: 140px;">
            <el-option label="🟢 已完成" value="succeeded" />
            <el-option label="🟡 运行中" value="running" />
            <el-option label="⚪ 排队中" value="pending" />
            <el-option label="🔴 失败" value="failed" />
          </el-select>
        </div>
        <div class="filter-item">
          <el-select v-model="filterRuleType" size="default" placeholder="所有策略类型" clearable
                     filterable
                     @change="() => { tasksPage = 1; refreshTasks(true) }" style="width: 200px;">
            <el-option-group v-for="g in stratGroupedOptions" :key="g.category" :label="g.category">
              <el-option v-for="s in g.items" :key="s.type" :value="s.type">
                <span style="margin-right: 6px;">{{ s.icon }}</span>{{ s.name }}
              </el-option>
            </el-option-group>
          </el-select>
        </div>
        <div class="filter-item">
          <el-date-picker v-model="filterDateRange" type="daterange"
                          value-format="YYYY-MM-DD"
                          start-placeholder="提交时间起" end-placeholder="止"
                          size="default" style="width: 280px;"
                          @change="() => { tasksPage = 1; refreshTasks(true) }" />
        </div>
      </div>

      <el-table :data="tasks" size="small" stripe row-key="id" class="task-table">
        <!-- batch 行可展开看子任务 -->
        <el-table-column type="expand" width="40">
          <template #default="{row}">
            <div v-if="row.kind === 'batch'" style="padding: 4px 24px;">
              <div class="muted" style="font-size: 12px; margin-bottom: 6px;">
                批次 ID：<span class="num">{{ row.batch_id?.slice(-8) }}</span>
                · 共 {{ row.size }} 个子策略
              </div>
              <el-table :data="row.members" size="small" border>
                <el-table-column label="序号" width="60" align="center">
                  <template #default="{row: m, $index}">
                    <span :style="{ color: COMPARE_COLORS[$index % 8] }">●</span>
                    <span class="num" style="margin-left: 4px;">{{ m.id }}</span>
                  </template>
                </el-table-column>
                <el-table-column prop="name" label="策略" min-width="160" show-overflow-tooltip />
                <el-table-column label="状态" width="120">
                  <template #default="{row: m}">
                    <el-tag size="small" :type="statusTagType(m.status)">{{ statusLabel(m.status) }}</el-tag>
                    <el-progress v-if="m.status === 'running' || m.status === 'pending'"
                                 :percentage="Math.round((m.progress || 0) * 100)"
                                 :stroke-width="3" :show-text="false" style="margin-top: 4px;" />
                  </template>
                </el-table-column>
                <el-table-column label="收益" width="100" align="right">
                  <template #default="{row: m}">
                    <span v-if="m.total_return != null" class="num"
                          :style="{ color: m.total_return >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ m.total_return >= 0 ? '+' : '' }}{{ (m.total_return * 100).toFixed(2) }}%
                    </span>
                    <span v-else class="muted">—</span>
                  </template>
                </el-table-column>
                <el-table-column label="夏普" width="80" align="right">
                  <template #default="{row: m}">
                    <span v-if="m.sharpe != null" class="num">{{ m.sharpe.toFixed(2) }}</span>
                    <span v-else class="muted">—</span>
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="160">
                  <template #default="{row: m}">
                    <el-button size="small" type="primary" plain
                               class="task-action-btn"
                               :disabled="m.status !== 'succeeded'"
                               @click="viewTaskReport(m)">单独查看</el-button>
                    <el-button size="small" type="danger" plain
                               class="task-action-btn"
                               :disabled="m.status === 'running'"
                               @click="deleteTask(m)">删除</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="#" width="60">
          <template #default="{row}">
            <span v-if="row.kind === 'batch'" class="num" style="font-size: 10px;">🔬</span>
            <span v-else class="num">{{ row.id }}</span>
          </template>
        </el-table-column>
        <el-table-column label="策略名" min-width="180" show-overflow-tooltip>
          <template #default="{row}">
            <span v-if="row.kind === 'batch'" style="font-weight: 600;">
              {{ row.name }}
              <el-tag v-if="row.best_name && row.status === 'succeeded'" size="small" type="success" style="margin-left: 6px;">
                🏆 {{ row.best_name }}
              </el-tag>
            </span>
            <span v-else>{{ row.name }}</span>
          </template>
        </el-table-column>
        <el-table-column label="标的" min-width="160" show-overflow-tooltip>
          <template #default="{row}">
            <span style="font-size: 12px;">{{ decorateSummary(row.ts_codes_summary) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="区间" width="170">
          <template #default="{row}">
            <span class="num" style="font-size: 11px;">{{ row.start_date }} → {{ row.end_date }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="140">
          <template #default="{row}">
            <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
            <el-progress
              v-if="row.status === 'running' || row.status === 'pending'"
              :percentage="Math.round((row.progress || 0) * 100)"
              :stroke-width="3" :show-text="false"
              style="margin-top: 4px;"
            />
            <div v-if="row.status === 'running'" class="muted" style="font-size: 10px; margin-top: 2px;"
                 :title="row.progress_msg">
              {{ (row.progress_msg || '').slice(0, 16) }}
            </div>
            <div v-else-if="row.status === 'failed'" class="muted" style="font-size: 10px; margin-top: 2px; color: var(--color-down);"
                 :title="row.error">
              {{ (row.error || '失败').slice(0, 18) }}
            </div>
            <div v-else-if="row.kind === 'batch' && row.status === 'succeeded'" class="muted" style="font-size: 10px; margin-top: 2px;"
                 :title="row.progress_msg">
              {{ (row.progress_msg || '').slice(0, 16) }}
            </div>
          </template>
        </el-table-column>
        <el-table-column label="收益" width="110" align="right">
          <template #default="{row}">
            <template v-if="row.kind === 'batch' && row.best_return != null">
              <div class="num" :style="{ color: row.best_return >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                🥇 {{ row.best_return >= 0 ? '+' : '' }}{{ (row.best_return * 100).toFixed(2) }}%
              </div>
              <div class="num" style="font-size: 10px; color: var(--text-muted);">
                🥉 {{ (row.worst_return * 100).toFixed(2) }}%
              </div>
            </template>
            <span v-else-if="row.total_return != null" class="num"
                  :style="{ color: row.total_return >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
              {{ row.total_return >= 0 ? '+' : '' }}{{ (row.total_return * 100).toFixed(2) }}%
            </span>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="夏普" width="65" align="right">
          <template #default="{row}">
            <span v-if="row.sharpe != null" class="num">{{ row.sharpe.toFixed(2) }}</span>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="提交时间" width="140">
          <template #default="{row}">
            <span class="num" style="font-size: 11px;">{{ row.created_at }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" min-width="140">
          <template #default="{row}">
            <el-button v-if="row.kind === 'batch'" size="small" type="primary" plain
                       class="task-action-btn"
                       :disabled="row.status === 'running' || row.status === 'pending'"
                       @click="openBatchCompare(row)">📊 对比</el-button>
            <el-button v-else size="small" type="primary" plain
                       class="task-action-btn"
                       :disabled="row.status !== 'succeeded'"
                       @click="viewTaskReport(row)">查看报告</el-button>
            <el-button size="small" type="danger" plain
                       class="task-action-btn"
                       :disabled="row.status === 'running' || row.status === 'pending'"
                       @click="row.kind === 'batch' ? deleteBatch(row) : deleteTask(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <div class="muted" style="padding: 20px;">暂无回测任务，点击上方"🚀 提交回测任务"开始</div>
        </template>
      </el-table>
      <!-- 分页器 -->
      <div style="display: flex; justify-content: flex-end; padding: 12px 24px; border-top: 1px solid var(--border);">
        <el-pagination
          v-model:current-page="tasksPage"
          v-model:page-size="tasksPageSize"
          :total="tasksTotal"
          :page-sizes="[5, 10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          small
          @current-change="onTasksPageChange"
          @size-change="onTasksPageSizeChange"
        />
      </div>
    </div>

    <!-- 结果锚点 -->
    <div class="result-anchor"></div>

    <!-- 多策略对比抽屉（专业报告） -->
    <el-drawer v-model="compareDialog" direction="btt" size="92%" :destroy-on-close="false"
               class="compare-drawer">
      <template #header>
        <div style="display: flex; align-items: center; gap: 10px;">
          <span style="font-size: 18px;">🔬</span>
          <span style="font-weight: 700; font-size: 16px; background: linear-gradient(90deg, #60a5fa, #a78bfa); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">
            多策略量化对比报告
          </span>
          <el-tag size="small" type="info">{{ validCompareItems.length }} 个策略</el-tag>
          <span class="muted" style="font-size: 11px; margin-left: 8px;">
            {{ validCompareItems[0]?.equity_curve?.[0]?.date }} ~ {{ validCompareItems[0]?.equity_curve?.slice(-1)?.[0]?.date }}
          </span>
        </div>
      </template>

      <div v-loading="compareLoading" element-loading-text="生成专业对比报告..."
           class="compare-body">

        <!-- ============ ① 概览卡片 ============ -->
        <div v-if="compareSorted.length" class="hero-banner">
          <div class="hero-bg"></div>
          <div class="hero-content">
            <div class="hero-left">
              <div class="hero-trophy">🏆</div>
              <div>
                <div class="hero-label">本次对比胜出策略</div>
                <div class="hero-name" :style="{ color: COMPARE_COLORS[0] }">
                  {{ compareSorted[0].name }}
                </div>
                <div class="muted" style="font-size: 11px; margin-top: 4px;">
                  策略类型：{{ compareSorted[0].rule_type }} · 任务 #{{ compareSorted[0].task_id }}
                </div>
              </div>
            </div>
            <div class="hero-stats">
              <div class="hero-stat">
                <div class="hero-stat-label">总收益</div>
                <div class="hero-stat-value text-up">{{ comparePct(compareSorted[0].total_return) }}</div>
              </div>
              <div class="hero-stat">
                <div class="hero-stat-label">年化</div>
                <div class="hero-stat-value">{{ comparePct(compareSorted[0].annual_return) }}</div>
              </div>
              <div class="hero-stat">
                <div class="hero-stat-label">最高浮盈</div>
                <div class="hero-stat-value text-up" style="font-size: 16px;">
                  +¥{{ compareSorted[0].peak_profit?.toLocaleString() || '—' }}
                </div>
              </div>
              <div class="hero-stat">
                <div class="hero-stat-label">最终净值</div>
                <div class="hero-stat-value" :style="{ color: (compareSorted[0].final_value || 0) >= (compareSorted[0].initial_cash || 0) ? 'var(--color-up)' : 'var(--color-down)', fontSize: '16px' }">
                  ¥{{ compareSorted[0].final_value?.toLocaleString() || '—' }}
                </div>
              </div>
              <div class="hero-stat">
                <div class="hero-stat-label">夏普</div>
                <div class="hero-stat-value">{{ compareSorted[0].sharpe?.toFixed(2) || '—' }}</div>
              </div>
              <div class="hero-stat">
                <div class="hero-stat-label">最大回撤</div>
                <div class="hero-stat-value text-down">{{ comparePct(compareSorted[0].max_drawdown) }}</div>
              </div>
              <div class="hero-stat">
                <div class="hero-stat-label">胜率</div>
                <div class="hero-stat-value">{{ comparePct(compareSorted[0].win_rate) }}</div>
              </div>
            </div>
          </div>
        </div>

        <!-- ============ ② 核心指标对比表 ============ -->
        <div class="section-card">
          <div class="section-title">
            <span class="section-icon" style="background: rgba(96,165,250,0.16); color: #60a5fa;">📊</span>
            <span>核心指标全维度对比</span>
            <span class="muted" style="font-size: 11px; margin-left: 6px;">按总收益降序</span>
          </div>
          <el-table :data="compareSorted" size="small" stripe class="compare-table">
            <el-table-column label="排名" width="60" align="center">
              <template #default="{ $index }">
                <span class="rank-badge" :class="`rank-${$index + 1}`">
                  {{ $index === 0 ? '🥇' : ($index === 1 ? '🥈' : ($index === 2 ? '🥉' : '#' + ($index + 1))) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="策略" min-width="180">
              <template #default="{row}">
                <span :style="{ color: COMPARE_COLORS[validCompareItems.findIndex((v: any) => v.task_id === row.task_id) % 8], fontSize: '14px' }">●</span>
                <span style="margin-left: 6px; font-weight: 600;">{{ row.name }}</span>
                <el-tag size="small" type="info" style="margin-left: 6px;">{{ row.rule_type }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="总收益" width="100" align="right">
              <template #default="{row}">
                <span class="num" :style="{ color: row.total_return >= 0 ? 'var(--color-up)' : 'var(--color-down)', fontWeight: 700 }">
                  {{ comparePct(row.total_return) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="年化" width="90" align="right">
              <template #default="{row}">
                <span class="num" :style="{ color: row.annual_return >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                  {{ comparePct(row.annual_return) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="最大回撤" width="95" align="right">
              <template #default="{row}"><span class="num text-down">{{ comparePct(row.max_drawdown) }}</span></template>
            </el-table-column>
            <el-table-column label="年化波动" width="90" align="right">
              <template #default="{row}"><span class="num">{{ row.volatility != null ? (row.volatility * 100).toFixed(1) + '%' : '—' }}</span></template>
            </el-table-column>
            <el-table-column label="夏普" width="70" align="right">
              <template #default="{row}">
                <span class="num" :style="{ color: row.sharpe >= 1 ? 'var(--color-up)' : (row.sharpe >= 0 ? 'var(--text-primary)' : 'var(--color-down)') }">
                  {{ row.sharpe?.toFixed(2) || '—' }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="卡玛" width="70" align="right">
              <template #default="{row}"><span class="num">{{ row.calmar?.toFixed(2) || '—' }}</span></template>
            </el-table-column>
            <el-table-column label="胜率" width="80" align="right">
              <template #default="{row}"><span class="num">{{ comparePct(row.win_rate) }}</span></template>
            </el-table-column>
            <el-table-column label="盈亏比" width="75" align="right">
              <template #default="{row}"><span class="num">{{ row.win_loss_ratio?.toFixed(2) || '—' }}</span></template>
            </el-table-column>
            <el-table-column label="交易数" width="70" align="right">
              <template #default="{row}"><span class="num">{{ row.trade_count }}</span></template>
            </el-table-column>
            <el-table-column label="平均持仓" width="80" align="right">
              <template #default="{row}"><span class="num">{{ row.avg_holding_days?.toFixed(0) || '—' }}天</span></template>
            </el-table-column>
            <el-table-column label="单笔最大盈" width="100" align="right">
              <template #default="{row}">
                <span class="num text-up">+{{ row.best_trade_pnl?.toFixed(0) || '—' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="单笔最大亏" width="100" align="right">
              <template #default="{row}">
                <span class="num text-down">{{ row.worst_trade_pnl?.toFixed(0) || '—' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="最高浮盈" width="115" align="right">
              <template #default="{row}">
                <el-tooltip v-if="row.peak_date" placement="top">
                  <template #content>
                    最高净值出现于 <b>{{ row.peak_date }}</b><br/>
                    达到 ¥{{ row.peak_value?.toLocaleString() }}<br/>
                    （初始 ¥{{ row.initial_cash?.toLocaleString() }}）
                  </template>
                  <span>
                    <span class="num text-up" style="font-weight: 600;">+{{ row.peak_profit?.toLocaleString() || '—' }}</span>
                    <span class="muted" style="font-size: 10px; margin-left: 2px;">
                      ({{ row.peak_return >= 0 ? '+' : '' }}{{ ((row.peak_return || 0) * 100).toFixed(1) }}%)
                    </span>
                  </span>
                </el-tooltip>
                <span v-else class="muted">—</span>
              </template>
            </el-table-column>
            <el-table-column label="最高净值" width="110" align="right">
              <template #default="{row}">
                <span class="num">¥{{ row.peak_value?.toLocaleString() || '—' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="最终净值" width="110" align="right">
              <template #default="{row}">
                <span class="num" :style="{ color: (row.final_value || 0) >= (row.initial_cash || 0) ? 'var(--color-up)' : 'var(--color-down)', fontWeight: 600 }">
                  ¥{{ row.final_value?.toLocaleString() || '—' }}
                </span>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <!-- ============ ③ 净值 + 回撤 双图 ============ -->
        <el-row :gutter="12" style="margin-top: 12px;">
          <el-col :span="14">
            <div class="section-card" style="height: 100%;">
              <div class="section-title">
                <span class="section-icon" style="background: rgba(96,165,250,0.16); color: #60a5fa;">📈</span>
                <span>净值对比曲线</span>
                <span class="muted" style="font-size: 11px;">归一化为初始资金倍数</span>
              </div>
              <div ref="compareChartRef" style="height: 360px;"></div>
            </div>
          </el-col>
          <el-col :span="10">
            <div class="section-card" style="height: 100%;">
              <div class="section-title">
                <span class="section-icon" style="background: rgba(239,68,68,0.16); color: #ef4444;">📉</span>
                <span>回撤对比</span>
                <span class="muted" style="font-size: 11px;">水下深度 = 风险</span>
              </div>
              <div ref="drawdownChartRef" style="height: 360px;"></div>
            </div>
          </el-col>
        </el-row>

        <!-- ============ ④ 风险收益散点 + 月度热力 ============ -->
        <el-row :gutter="12" style="margin-top: 12px;">
          <el-col :span="10">
            <div class="section-card" style="height: 100%;">
              <div class="section-title">
                <span class="section-icon" style="background: rgba(167,139,250,0.16); color: #a78bfa;">🎯</span>
                <span>风险收益地图</span>
                <span class="muted" style="font-size: 11px;">气泡大小 = 夏普</span>
              </div>
              <div ref="scatterChartRef" style="height: 320px;"></div>
            </div>
          </el-col>
          <el-col :span="14">
            <div class="section-card" style="height: 100%;">
              <div class="section-title">
                <span class="section-icon" style="background: rgba(251,191,36,0.16); color: #fbbf24;">🔥</span>
                <span>月度收益热力图</span>
                <span class="muted" style="font-size: 11px;">绿涨红跌 · 一眼看穿稳定性</span>
              </div>
              <div ref="heatmapChartRef" style="height: 320px;"></div>
            </div>
          </el-col>
        </el-row>

        <!-- ============ ⑤ AI 分析报告 ============ -->
        <div class="section-card" style="margin-top: 12px;">
          <div class="section-title">
            <span class="section-icon" style="background: linear-gradient(135deg, #60a5fa, #a78bfa); color: #fff;">🤖</span>
            <span>AI 量化分析师 · 专业解读</span>
            <el-tag v-if="aiAnalysisUsedLlm" size="small" type="success">LLM 驱动</el-tag>
            <el-tag v-else-if="aiAnalysisMd" size="small" type="info">规则引擎</el-tag>
            <el-tag v-if="aiAnalysisCached && !aiAnalysisLoading" size="small" type="warning" effect="plain">
              💾 已缓存{{ aiAnalysisCachedAt ? ' · ' + aiAnalysisCachedAt : '' }}
            </el-tag>
            <!-- LLM 失败：精致小徽章 + hover 看完整原因 -->
            <el-tooltip v-if="aiAnalysisError" effect="dark" placement="top">
              <template #content>
                <div style="max-width: 360px; line-height: 1.6;">
                  <div style="font-weight: 600; margin-bottom: 4px;">LLM 调用失败，已回退到规则引擎</div>
                  <div style="font-size: 12px; opacity: 0.85; word-break: break-all;">{{ aiAnalysisError }}</div>
                </div>
              </template>
              <el-tag size="small" type="warning" effect="plain" style="cursor: help;">
                ⚠️ 已回退
              </el-tag>
            </el-tooltip>
            <span v-if="aiAnalysisLoading" class="muted" style="font-size: 11px;">分析中，请稍候...</span>
            <el-button size="small" :loading="aiAnalysisLoading" style="margin-left: auto;"
                       type="primary" plain
                       @click="loadAiAnalysis(true)">🔄 重新分析</el-button>
          </div>
          <div v-loading="aiAnalysisLoading" element-loading-text="🧠 AI 正在深度分析..."
               style="padding: 16px 24px; min-height: 240px;">
            <div v-if="aiAnalysisHtml" class="markdown-body ai-analysis-body" v-html="aiAnalysisHtml"></div>
            <div v-else-if="!aiAnalysisLoading" class="muted">暂无分析结果</div>
          </div>
        </div>

        <!-- ============ ⑥ 每日操作明细 ============ -->
        <div class="section-card" style="margin-top: 12px;">
          <div class="section-title">
            <span class="section-icon" style="background: rgba(74,222,128,0.16); color: #4ade80;">📋</span>
            <span>每日操作明细</span>
            <span class="muted" style="font-size: 11px;">每个策略的每一笔买卖（按日期倒序）</span>
          </div>
          <el-tabs v-model="tradesTabIdx" type="card" style="padding: 0 12px;">
            <el-tab-pane v-for="(it, idx) in validCompareItems" :key="idx" :name="idx">
              <template #label>
                <span :style="{ color: COMPARE_COLORS[idx % 8] }">●</span>
                <span style="margin-left: 4px;">{{ it.name }}</span>
                <span class="muted" style="font-size: 10px; margin-left: 4px;">({{ it.trade_count }})</span>
              </template>
              <el-table :data="currentTrades" size="small" stripe height="320">
                <el-table-column label="日期" prop="date" width="100">
                  <template #default="{row}"><span class="num">{{ row.date }}</span></template>
                </el-table-column>
                <el-table-column label="标的" prop="ts_code" width="110" />
                <el-table-column label="动作" width="70" align="center">
                  <template #default="{row}">
                    <el-tag size="small" :type="row.action === 'BUY' ? 'success' : 'danger'">{{ row.action }}</el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="价格" width="90" align="right">
                  <template #default="{row}"><span class="num">{{ row.price?.toFixed(3) }}</span></template>
                </el-table-column>
                <el-table-column label="股数" width="100" align="right">
                  <template #default="{row}"><span class="num">{{ row.shares?.toFixed(0) }}</span></template>
                </el-table-column>
                <el-table-column label="金额" width="110" align="right">
                  <template #default="{row}"><span class="num">{{ row.amount?.toFixed(0) }}</span></template>
                </el-table-column>
                <el-table-column label="剩余现金" width="120" align="right">
                  <template #default="{row}"><span class="num">{{ row.cash_after?.toFixed(0) }}</span></template>
                </el-table-column>
                <el-table-column label="原因" prop="reason" min-width="180" show-overflow-tooltip />
              </el-table>
            </el-tab-pane>
          </el-tabs>
        </div>

        <!-- 跳过提示 -->
        <div v-if="compareItems.some(it => it.skip)" style="margin-top: 12px;" class="muted">
          ⚠️ 已跳过 {{ compareItems.filter(it => it.skip).length }} 个未完成的任务
        </div>
      </div>
    </el-drawer>

    <!-- 结果 -->
    <template v-if="result">
      <!-- 指标卡 -->
      <div class="tech-card" style="margin-top: 16px; padding: 16px;">
        <div style="font-size: 13px; font-weight: 600; margin-bottom: 12px;">📊 核心指标</div>
        <el-row :gutter="12">
          <el-col :span="4">
            <div class="metric-card glow-primary">
              <div class="label">期末资产</div>
              <div class="value">{{ result.final_value.toFixed(0) }}</div>
            </div>
          </el-col>
          <el-col :span="4">
            <div class="metric-card" :class="result.total_return >= 0 ? 'glow-up' : 'glow-down'">
              <div class="label">总收益</div>
              <div class="value" :style="{ color: result.total_return >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                {{ result.total_return >= 0 ? '+' : '' }}{{ pct(result.total_return) }}
              </div>
            </div>
          </el-col>
          <el-col :span="4">
            <div class="metric-card">
              <div class="label">年化</div>
              <div class="value" :style="{ color: result.annual_return >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                {{ pct(result.annual_return) }}
              </div>
            </div>
          </el-col>
          <el-col :span="4">
            <div class="metric-card glow-down">
              <div class="label">最大回撤</div>
              <div class="value text-down">{{ pct(result.max_drawdown) }}</div>
            </div>
          </el-col>
          <el-col :span="4">
            <div class="metric-card">
              <div class="label">夏普</div>
              <div class="value" :style="{ color: result.sharpe >= 1 ? 'var(--color-up)' : (result.sharpe >= 0 ? 'var(--text-primary)' : 'var(--color-down)') }">
                {{ result.sharpe.toFixed(2) }}
              </div>
            </div>
          </el-col>
          <el-col :span="4">
            <div class="metric-card">
              <div class="label">交易 / 胜率</div>
              <div class="value" style="font-size: 18px;">
                <span class="num">{{ result.trade_count }}</span>
                <span class="muted" style="font-size: 12px;"> · {{ pct(result.win_rate) }}</span>
              </div>
            </div>
          </el-col>
        </el-row>
      </div>

      <!-- 净值曲线 -->
      <div class="tech-card" style="margin-top: 16px; padding: 0;">
        <div style="padding: 12px 16px; border-bottom: 1px solid var(--border); font-size: 13px; font-weight: 600;">
          📈 净值曲线
        </div>
        <div ref="chartRef" style="height: 400px;"></div>
      </div>

      <!-- 报告 + 交易 -->
      <el-row :gutter="16" style="margin-top: 16px;">
        <el-col :span="14">
          <div class="tech-card" style="padding: 0;">
            <div style="padding: 12px 16px; border-bottom: 1px solid var(--border); font-size: 13px; font-weight: 600;">📝 回测报告</div>
            <div class="markdown-body" style="padding: 16px;" v-html="reportHtml"></div>
          </div>
        </el-col>
        <el-col :span="10">
          <div class="tech-card" style="padding: 0;">
            <div style="padding: 12px 16px; border-bottom: 1px solid var(--border); font-size: 13px; font-weight: 600;">📋 交易明细（最近 100 条）</div>
            <el-table :data="result.trades.slice(-100).reverse()" size="small" stripe height="500">
              <el-table-column prop="date" label="日期" width="100">
                <template #default="{row}"><span class="num">{{ row.date }}</span></template>
              </el-table-column>
              <el-table-column prop="ts_code" label="标的" width="100" />
              <el-table-column label="动作" width="70">
                <template #default="{row}">
                  <el-tag size="small" :type="row.action === 'BUY' ? 'success' : 'danger'">{{ row.action }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="价格"><template #default="{row}"><span class="num">{{ row.price.toFixed(3) }}</span></template></el-table-column>
              <el-table-column label="金额"><template #default="{row}"><span class="num">{{ row.amount.toFixed(0) }}</span></template></el-table-column>
            </el-table>
          </div>
        </el-col>
      </el-row>
    </template>
  </div>
</template>

<style scoped>
/* ========== 任务列表卡片 — 全宽展示 ========== */
.task-list-card {
  margin-top: 16px;
  margin-left: -24px;
  margin-right: -24px;
  border-top: 1px solid var(--border);
  border-bottom: 1px solid var(--border);
  background: var(--bg-elev-1);
}
.task-list-header {
  display: flex; align-items: center; flex-wrap: wrap; gap: 10px;
  padding: 14px 24px;
  border-bottom: 1px solid var(--border);
  background: linear-gradient(90deg, rgba(96,165,250,0.04), transparent);
}
.task-filter-bar {
  display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  padding: 12px 24px;
  border-bottom: 1px solid var(--border);
  background: var(--bg-elev-2);
}
.filter-item { display: flex; align-items: center; }
.task-table {
  width: 100% !important;
}
.task-table :deep(.el-table__inner-wrapper) { width: 100%; }

/* 操作列按钮：高对比度，避免文字被高亮背景吞没 */
.task-action-btn {
  font-size: 12px !important;
  font-weight: 600 !important;
  padding: 5px 10px !important;
  height: 26px !important;
  letter-spacing: 0.3px;
}
:deep(.el-button.task-action-btn.el-button--primary.is-plain) {
  background: rgba(96,165,250,0.10) !important;
  border-color: rgba(96,165,250,0.45) !important;
  color: #93c5fd !important;
}
:deep(.el-button.task-action-btn.el-button--primary.is-plain:hover:not(.is-disabled)) {
  background: var(--color-primary) !important;
  border-color: var(--color-primary) !important;
  color: #fff !important;
}
:deep(.el-button.task-action-btn.el-button--danger.is-plain) {
  background: rgba(239,68,68,0.08) !important;
  border-color: rgba(239,68,68,0.4) !important;
  color: #fca5a5 !important;
}
:deep(.el-button.task-action-btn.el-button--danger.is-plain:hover:not(.is-disabled)) {
  background: #ef4444 !important;
  border-color: #ef4444 !important;
  color: #fff !important;
}
:deep(.el-button.task-action-btn.is-disabled) {
  opacity: 0.45 !important;
}

/* ========== 策略配置区 — 大块、突出、专业 ========== */
.strat-config-section {
  margin-top: 16px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: linear-gradient(135deg, rgba(96,165,250,0.04), rgba(167,139,250,0.02));
  overflow: hidden;
}
.strat-section-header {
  display: flex; align-items: center; justify-content: space-between;
  gap: 16px; padding: 16px 20px;
  border-bottom: 1px solid var(--border);
  background: rgba(11, 15, 26, 0.4);
}
.strat-section-title {
  display: flex; align-items: center; gap: 14px;
}
.strat-section-icon {
  width: 44px; height: 44px;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 22px;
  border-radius: 10px;
  background: linear-gradient(135deg, #60a5fa, #a78bfa);
  box-shadow: 0 4px 16px rgba(96,165,250,0.35);
}
.strat-section-name {
  font-size: 18px; font-weight: 700;
  background: linear-gradient(90deg, #e6ecff, #a78bfa);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.strat-section-sub {
  font-size: 12px; color: var(--text-muted); margin-top: 2px;
}
.strat-mode-tabs {
  display: flex; gap: 6px;
  padding: 4px;
  background: var(--bg-elev-2);
  border-radius: 8px;
}
.strat-mode-btn {
  padding: 8px 18px;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 6px;
  color: var(--text-secondary);
  font-size: 13px; font-weight: 500;
  cursor: pointer;
  transition: all 0.18s;
}
.strat-mode-btn:hover {
  color: var(--text-primary);
  background: rgba(96,165,250,0.06);
}
.strat-mode-btn.active {
  background: linear-gradient(135deg, rgba(96,165,250,0.18), rgba(167,139,250,0.14));
  border-color: var(--color-primary);
  color: var(--color-primary);
  font-weight: 600;
  box-shadow: 0 0 12px rgba(96,165,250,0.25);
}

/* 模板快捷栏 */
.strat-template-bar {
  display: flex; align-items: flex-start; gap: 14px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--border);
  background: rgba(96,165,250,0.03);
}
.strat-template-head {
  display: flex; flex-direction: column; gap: 2px;
  flex-shrink: 0;
  min-width: 100px;
  padding: 4px 0;
}
.strat-template-label {
  font-size: 13px; font-weight: 700;
  background: linear-gradient(90deg, #fbbf24, #fb923c);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  white-space: nowrap;
  letter-spacing: 0.3px;
}
.strat-template-tip {
  font-size: 10px; color: var(--text-muted);
  white-space: nowrap;
  line-height: 1.4;
}
.strat-template-chips {
  display: flex; gap: 8px; flex-wrap: wrap;
  flex: 1;
  align-items: center;
}
.strat-template-chip {
  display: inline-flex; align-items: center;
  padding: 6px 14px;
  font-size: 12px; font-weight: 500;
  background: var(--bg-elev-2);
  border: 1px solid var(--border);
  border-radius: 20px;
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.15s;
  user-select: none;
  white-space: nowrap;
}
.strat-template-chip .chip-plus {
  display: inline-flex; align-items: center; justify-content: center;
  width: 14px; height: 14px;
  margin-right: 5px;
  border-radius: 50%;
  background: rgba(96,165,250,0.18);
  color: var(--color-primary);
  font-size: 14px; font-weight: 700; line-height: 1;
}
.strat-template-chip:hover {
  background: rgba(96,165,250,0.12);
  border-color: var(--color-primary);
  color: var(--color-primary);
  transform: translateY(-1px);
  box-shadow: 0 2px 8px rgba(96,165,250,0.2);
}
.strat-template-chip:hover .chip-plus {
  background: var(--color-primary);
  color: #fff;
}
.strat-template-chip:active {
  transform: translateY(0);
}

.strat-builder-area {
  padding: 18px 20px;
}
.strat-picker-row {
  display: flex; align-items: center; gap: 12px;
  margin-bottom: 14px;
}
.strat-picker-label {
  font-size: 13px; font-weight: 600; color: var(--text-primary);
  white-space: nowrap;
}
.strat-multi-tip {
  display: flex; align-items: center; gap: 10px;
  margin-bottom: 14px;
  padding: 10px 14px;
  background: rgba(96,165,250,0.06);
  border: 1px dashed var(--color-primary);
  border-radius: 8px;
  font-size: 12.5px;
  color: var(--text-primary);
}

/* 策略 Tabs 样式增强 */
.strat-tabs :deep(.el-tabs__item) {
  font-size: 13px;
  height: 38px;
  line-height: 38px;
}
.strat-tabs :deep(.el-tabs__item.is-active) {
  background: rgba(96,165,250,0.08);
}

.strat-tab-body {
  padding: 12px 4px 4px;
}
.strat-intro-card {
  padding: 14px 18px;
  margin-bottom: 16px;
  border: 1px solid var(--border);
  background: linear-gradient(135deg, var(--bg-elev-2), var(--bg-elev-1));
  border-radius: 8px;
  position: relative;
  overflow: hidden;
}
.strat-intro-card::before {
  content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
  background: linear-gradient(180deg, #60a5fa, #a78bfa);
}

.nlp-tip {
  display: flex; align-items: center; gap: 8px;
  padding: 10px 14px; margin-bottom: 12px;
  background: rgba(96,165,250,0.06);
  border: 1px dashed var(--color-primary);
  border-radius: 8px;
  color: var(--text-primary);
}

/* ========== 多策略对比报告 ========== */
.compare-body {
  padding: 4px 12px 24px;
  background: var(--bg-base);
}

/* Hero 概览卡 */
.hero-banner {
  position: relative;
  margin-bottom: 14px;
  padding: 20px 24px;
  border-radius: 10px;
  border: 1px solid rgba(96,165,250,0.3);
  background: linear-gradient(135deg, rgba(96,165,250,0.08), rgba(167,139,250,0.04));
  overflow: hidden;
}
.hero-bg {
  position: absolute; inset: 0; pointer-events: none;
  background:
    radial-gradient(circle at 10% 20%, rgba(96,165,250,0.15), transparent 40%),
    radial-gradient(circle at 90% 80%, rgba(167,139,250,0.12), transparent 40%);
}
.hero-content {
  position: relative;
  display: flex; align-items: center; gap: 32px; flex-wrap: wrap;
}
.hero-left { display: flex; align-items: center; gap: 16px; flex: 1; min-width: 280px; }
.hero-trophy {
  font-size: 56px;
  filter: drop-shadow(0 0 24px rgba(251,191,36,0.5));
  animation: trophyFloat 3s ease-in-out infinite;
}
@keyframes trophyFloat {
  0%, 100% { transform: translateY(0) scale(1); }
  50% { transform: translateY(-4px) scale(1.05); }
}
.hero-label {
  font-size: 11px; color: var(--text-muted); letter-spacing: 2px; text-transform: uppercase;
}
.hero-name {
  font-size: 24px; font-weight: 800; line-height: 1.2; margin-top: 4px;
  text-shadow: 0 0 24px currentColor;
}
.hero-stats {
  display: flex; gap: 18px;
  padding: 12px 18px;
  background: rgba(11,15,26,0.5);
  backdrop-filter: blur(8px);
  border: 1px solid var(--border);
  border-radius: 8px;
}
.hero-stat { text-align: center; min-width: 70px; }
.hero-stat-label {
  font-size: 10px; color: var(--text-muted); letter-spacing: 1px; text-transform: uppercase;
}
.hero-stat-value {
  font-size: 18px; font-weight: 700; margin-top: 4px;
  font-family: var(--font-mono, monospace);
}

/* Section card */
.section-card {
  background: var(--bg-elev-1);
  border: 1px solid var(--border);
  border-radius: 8px;
  margin-bottom: 0;
}
.section-title {
  display: flex; align-items: center; gap: 8px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  font-size: 13px; font-weight: 600;
}
.section-icon {
  display: inline-flex; align-items: center; justify-content: center;
  width: 24px; height: 24px; border-radius: 6px; font-size: 14px;
}

/* 排名徽章 */
.rank-badge { font-weight: 700; font-size: 16px; }
.rank-1 { color: #fbbf24; text-shadow: 0 0 8px rgba(251,191,36,0.5); }
.rank-2 { color: #c7d2fe; }
.rank-3 { color: #fb923c; }

/* AI 分析正文 */
.ai-analysis-body {
  font-size: 13px;
  line-height: 1.85;
  color: var(--text-primary);
}
.ai-analysis-body :deep(h3) {
  display: flex; align-items: center; gap: 6px;
  font-size: 15px; font-weight: 700;
  margin: 18px 0 10px;
  padding-bottom: 6px;
  border-bottom: 1px dashed var(--border);
  color: var(--color-primary);
}
.ai-analysis-body :deep(h3:first-child) { margin-top: 0; }
.ai-analysis-body :deep(table) {
  width: 100%; border-collapse: collapse; margin: 12px 0;
  font-size: 12px;
}
.ai-analysis-body :deep(th) {
  background: var(--bg-elev-2);
  padding: 8px 12px; border: 1px solid var(--border);
  text-align: left; font-weight: 600;
}
.ai-analysis-body :deep(td) {
  padding: 6px 12px; border: 1px solid var(--border);
}
.ai-analysis-body :deep(strong) { color: var(--color-primary); }
.ai-analysis-body :deep(li) { margin-bottom: 4px; }
.ai-analysis-body :deep(blockquote) {
  border-left: 3px solid var(--color-primary);
  padding: 8px 14px; margin: 12px 0;
  background: rgba(96,165,250,0.06); color: var(--text-secondary);
}

/* 表格紧凑 */
.compare-table :deep(td), .compare-table :deep(th) {
  font-size: 12px;
  padding: 6px 8px !important;
}

.mode-btn {
  padding: 6px 14px;
  background: var(--bg-elev-2);
  border: 1px solid var(--border);
  border-radius: 6px;
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
}
.mode-btn:hover {
  border-color: var(--border-strong);
  color: var(--text-primary);
}
.mode-btn.active {
  background: rgba(96,165,250,0.12);
  border-color: var(--color-primary);
  color: var(--color-primary);
  font-weight: 600;
}
</style>
