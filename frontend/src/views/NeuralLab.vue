<script setup lang="ts">
import { ref, reactive, computed, onMounted, onBeforeUnmount, nextTick, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as echarts from 'echarts'
import { api, type StockItem } from '@/api'

// ============================ 通用 ============================
const TAB = ref<'lab' | 'manage' | 'test' | 'ensemble'>('lab')
const algos = ref<any[]>([])
const algoMap = computed(() => Object.fromEntries(algos.value.map(a => [a.key, a])))

onMounted(async () => {
  try {
    const r = await api.mlAlgos()
    algos.value = r.algos
  } catch (e: any) {
    ElMessage.error('加载算法元信息失败：' + e.message)
  }
  await loadModels()
  await loadTasks()
})

// ============================ Tab 1：模型探索 ============================
const labForm = reactive({
  name: '',
  algo: 'mlp',
  ts_code: '',
  start_date: '',
  end_date: '',
  window_size: 20,
  train_ratio: 0.8,
  epochs: 50,
  lr: 0.001,
  feature_set: 'tech' as 'basic' | 'tech',
  // 超参（动态根据算法）
  hidden: '64,32',
  activation: 'relu',
  l2: 0.00001,
  batch_size: 32,
  hidden_size: 32,
  clip: 5.0,
  note: '',
})

// 默认时间段：近 2 年
function setDefaultDates() {
  const end = new Date()
  const start = new Date(); start.setFullYear(end.getFullYear() - 2)
  const f = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  labForm.start_date = f(start)
  labForm.end_date = f(end)
}
setDefaultDates()

// 当前算法元数据
const currentAlgoMeta = computed(() => algoMap.value[labForm.algo])

// 动态超参：按当前算法的 default_hyper 自动初始化
const dynHyper = reactive<Record<string, any>>({})

function syncDefaultHyper(k: string) {
  const meta = algoMap.value[k]
  if (!meta) return
  labForm.epochs = meta.epochs_default
  labForm.lr = meta.lr_default
  // 清掉旧 key
  for (const key of Object.keys(dynHyper)) delete dynHyper[key]
  for (const [hk, hv] of Object.entries(meta.default_hyper || {})) {
    if (Array.isArray(hv)) {
      // 数组：用逗号串展示
      dynHyper[hk] = (hv as any[]).join(',')
    } else {
      dynHyper[hk] = hv
    }
  }
}

// 当算法切换时同步默认超参
watch(() => labForm.algo, syncDefaultHyper)
// 算法元数据加载完后，初始化一次
watch(() => algos.value.length, () => {
  if (Object.keys(dynHyper).length === 0) syncDefaultHyper(labForm.algo)
})

// UI label 映射
const HYPER_LABELS: Record<string, string> = {
  hidden: '隐藏层', activation: '激活函数', l2: 'L2 正则', batch_size: '批大小',
  hidden_size: '隐藏维度', clip: '梯度裁剪', p: 'AR 阶数 p',
  channels: '卷积通道', kernel: '卷积核', dense: '全连接维度',
  d_model: '模型维度', ff: 'FFN 维度',
  n_trees: '树数量', max_depth: '最大深度', min_samples: '最小样本',
  feature_frac: '特征采样比', sample_frac: '样本采样比',
  learning_rate: '学习率（boost）', quantiles: '分位数（逗号）',
}
function hyperLabel(k: string): string {
  return HYPER_LABELS[k] || k
}

// 数字字段范围/精度推断
function hyperRange(key: string, defaultVal: any) {
  const v = Number(defaultVal)
  // 概率/比例类
  if (['feature_frac', 'sample_frac', 'learning_rate'].includes(key)) {
    return { min: 0.001, max: 1, step: 0.01, precision: 3 }
  }
  if (key === 'l2') return { min: 0, max: 1, step: 0.00001, precision: 6 }
  if (key === 'clip') return { min: 0.5, max: 20, step: 0.5, precision: 1 }
  if (key === 'p') return { min: 1, max: 30, step: 1, precision: 0 }
  if (key === 'max_depth') return { min: 2, max: 16, step: 1, precision: 0 }
  if (key === 'min_samples') return { min: 1, max: 50, step: 1, precision: 0 }
  if (key === 'n_trees') return { min: 5, max: 300, step: 5, precision: 0 }
  if (key === 'channels') return { min: 4, max: 64, step: 4, precision: 0 }
  if (key === 'kernel') return { min: 2, max: 7, step: 1, precision: 0 }
  if (key === 'dense' || key === 'ff' || key === 'd_model' || key === 'hidden_size') {
    return { min: 8, max: 128, step: 8, precision: 0 }
  }
  if (key === 'batch_size') return { min: 4, max: 256, step: 4, precision: 0 }
  // 兜底：根据默认值大小估算
  if (Number.isInteger(v)) return { min: 1, max: 1000, step: 1, precision: 0 }
  return { min: 0, max: 100, step: 0.01, precision: 4 }
}

// 股票搜索（远程）
const stockOptions = ref<StockItem[]>([])
const stockSearchLoading = ref(false)
async function searchStocks(kw: string) {
  if (!kw) { stockOptions.value = []; return }
  stockSearchLoading.value = true
  try {
    const r = await api.stockSearch(kw)
    stockOptions.value = r.slice(0, 30)
  } catch { /* ignore */ }
  finally { stockSearchLoading.value = false }
}

const selectedStock = computed(() => stockOptions.value.find(s => s.ts_code === labForm.ts_code))

// 提交训练
const submitting = ref(false)
const currentTaskId = ref<string | null>(null)
const currentTask = ref<any | null>(null)
let pollTimer: any = null

function buildHyper(): Record<string, any> {
  const meta = algoMap.value[labForm.algo]
  if (!meta) return {}
  const out: Record<string, any> = {}
  for (const [hk, defaultVal] of Object.entries(meta.default_hyper || {})) {
    const cur = dynHyper[hk]
    if (Array.isArray(defaultVal)) {
      // 数组：解析 "64,32" → [64, 32]，浮点数也支持
      const isFloat = (defaultVal as any[]).some(v => !Number.isInteger(v))
      out[hk] = String(cur || (defaultVal as any[]).join(','))
        .split(',').map(s => s.trim()).filter(Boolean)
        .map(s => isFloat ? parseFloat(s) : parseInt(s))
        .filter(n => !isNaN(n))
    } else if (typeof defaultVal === 'string') {
      out[hk] = cur || defaultVal
    } else {
      out[hk] = Number(cur ?? defaultVal)
    }
  }
  return out
}

async function submitTrain() {
  if (!labForm.name) return ElMessage.warning('请填写模型名称')
  if (!labForm.ts_code) return ElMessage.warning('请选择股票')
  if (!labForm.start_date || !labForm.end_date) return ElMessage.warning('请选择时间段')
  submitting.value = true
  try {
    const r = await api.mlSubmitTrain({
      name: labForm.name,
      algo: labForm.algo,
      ts_code: labForm.ts_code,
      start_date: labForm.start_date,
      end_date: labForm.end_date,
      window_size: labForm.window_size,
      train_ratio: labForm.train_ratio,
      epochs: labForm.epochs,
      lr: labForm.lr,
      feature_set: labForm.feature_set,
      hyper: buildHyper(),
      note: labForm.note,
    })
    currentTaskId.value = r.task_id
    ElMessage.success('训练任务已提交')
    startPolling()
  } catch (e: any) {
    ElMessage.error('提交失败：' + e.message)
  } finally {
    submitting.value = false
  }
}

function startPolling() {
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = setInterval(async () => {
    if (!currentTaskId.value) return
    try {
      const t = await api.mlGetTrainTask(currentTaskId.value)
      currentTask.value = t
      drawLossChart()
      if (t.status === 'succeeded' || t.status === 'failed') {
        clearInterval(pollTimer); pollTimer = null
        if (t.status === 'succeeded') {
          ElMessage.success(`训练完成 · MAE=${t.metrics?.mae?.toFixed(4)} · 方向准确率=${t.metrics?.dir_acc?.toFixed(1)}%`)
          await loadModels()
          await loadTasks()
        } else {
          ElMessage.error('训练失败：' + (t.error || ''))
        }
      }
    } catch { /* keep polling */ }
  }, 1000)
}

onBeforeUnmount(() => { if (pollTimer) clearInterval(pollTimer) })

// 损失图
const lossChartRef = ref<HTMLDivElement | null>(null)
let lossChart: echarts.ECharts | null = null

function drawLossChart() {
  if (!lossChartRef.value || !currentTask.value) return
  if (!lossChart) lossChart = echarts.init(lossChartRef.value)
  const losses = currentTask.value.losses || []
  const valLosses = currentTask.value.val_losses || []
  const xs = losses.map((_: any, i: number) => i + 1)
  lossChart.setOption({
    animation: false,
    grid: { left: 50, right: 20, top: 30, bottom: 30 },
    legend: { data: ['训练 Loss', '验证 Loss'], top: 0, textStyle: { color: '#cbd5e1' } },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: xs, name: 'Epoch' },
    yAxis: { type: 'value', scale: true, splitLine: { lineStyle: { type: 'dashed' } } },
    series: [
      { name: '训练 Loss', type: 'line', data: losses, smooth: 0.4, smoothMonotone: 'x', showSymbol: false, lineStyle: { color: '#60a5fa', width: 2 } },
      { name: '验证 Loss', type: 'line', data: valLosses, smooth: 0.4, smoothMonotone: 'x', showSymbol: false, lineStyle: { color: '#fbbf24', width: 2, type: 'dashed' } },
    ],
  }, true)
}

// 训练任务历史
const tasks = ref<any[]>([])
async function loadTasks() {
  try {
    const r = await api.mlListTrainTasks(20)
    tasks.value = r.items
  } catch { /* ignore */ }
}

function reuseTask(t: any) {
  if (!t.request) return
  const r = t.request
  labForm.name = r.name + ' (副本)'
  labForm.algo = r.algo
  labForm.ts_code = r.ts_code
  labForm.start_date = r.start_date
  labForm.end_date = r.end_date
  labForm.window_size = r.window_size
  labForm.train_ratio = r.train_ratio
  labForm.epochs = r.epochs
  labForm.lr = r.lr
  // 把 hyper 里的字段同步到 dynHyper（数组转回逗号串）
  if (r.hyper) {
    nextTick(() => {
      for (const [hk, hv] of Object.entries(r.hyper)) {
        dynHyper[hk] = Array.isArray(hv) ? (hv as any[]).join(',') : hv
      }
    })
  }
  // 加载该股票到下拉选项
  if (r.ts_code) searchStocks(r.ts_code)
  ElMessage.info('已填充配置，可调整后重新训练')
}

// ============================ Tab 2：模型管理 ============================
const models = ref<any[]>([])
const modelFilter = reactive({ algo: '', keyword: '' })
const modelLoading = ref(false)

async function loadModels() {
  modelLoading.value = true
  try {
    const params: any = {}
    if (modelFilter.algo) params.algo = modelFilter.algo
    if (modelFilter.keyword) params.keyword = modelFilter.keyword
    const r = await api.mlListModels(params)
    models.value = r.items
  } catch (e: any) {
    ElMessage.error('加载模型失败：' + e.message)
  } finally {
    modelLoading.value = false
  }
}

async function deleteModel(m: any) {
  try {
    await ElMessageBox.confirm(`确定删除模型「${m.name}」？此操作不可恢复。`, '删除确认', { type: 'warning' })
    await api.mlDeleteModel(m.id)
    ElMessage.success('已删除')
    await loadModels()
    if (testForm.model_id === m.id) testForm.model_id = null as any
  } catch (e: any) {
    if (e !== 'cancel') ElMessage.error('删除失败：' + e.message)
  }
}

const detailModel = ref<any | null>(null)
const detailVisible = ref(false)
let detailChart: echarts.ECharts | null = null
const detailChartRef = ref<HTMLDivElement | null>(null)

async function viewDetail(m: any) {
  try {
    const data = await api.mlGetModel(m.id)
    detailModel.value = data
    detailVisible.value = true
    await nextTick()
    drawDetailChart()
  } catch (e: any) {
    ElMessage.error('加载详情失败：' + e.message)
  }
}

function drawDetailChart() {
  if (!detailChartRef.value || !detailModel.value?.history) return
  if (detailChart) { try { detailChart.dispose() } catch {} detailChart = null }
  detailChart = echarts.init(detailChartRef.value)
  const h = detailModel.value.history
  const dates = [...(h.dates_train || []), ...(h.dates_test || [])]
  const real = [...(h.real_train_y || []), ...(h.real_test_y || [])]
  const predTrain = [...(h.pred_train || []), ...new Array(h.dates_test?.length || 0).fill(null)]
  const predTest = [...new Array(h.dates_train?.length || 0).fill(null), ...(h.pred_test || [])]
  const splitIdx = (h.dates_train || []).length

  detailChart.setOption({
    animation: false,
    legend: { data: ['真实价格', '训练拟合', '测试预测'], top: 0, textStyle: { color: '#cbd5e1' } },
    grid: { left: 60, right: 20, top: 40, bottom: 50 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: dates, boundaryGap: false },
    yAxis: { type: 'value', scale: true, splitLine: { lineStyle: { type: 'dashed' } }, name: '价格' },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 12 }],
    series: [
      { name: '真实价格', type: 'line', data: real, smooth: 0.4, smoothMonotone: 'x', showSymbol: false, lineStyle: { color: '#94a3b8', width: 1.5 } },
      { name: '训练拟合', type: 'line', data: predTrain, smooth: 0.4, smoothMonotone: 'x', showSymbol: false, lineStyle: { color: '#60a5fa', width: 1.8 } },
      {
        name: '测试预测', type: 'line', data: predTest, smooth: 0.4, smoothMonotone: 'x', showSymbol: false,
        lineStyle: { color: '#f87171', width: 2 },
        // 用 markArea 直观标识"测试区间"
        markArea: splitIdx > 0 && splitIdx < dates.length ? {
          silent: true,
          itemStyle: { color: 'rgba(248, 113, 113, 0.06)' },
          data: [[{ xAxis: dates[splitIdx], name: '测试区' }, { xAxis: dates[dates.length - 1] }]],
          label: { color: '#f87171', fontSize: 11, position: 'insideTopLeft' },
        } : undefined,
      },
    ],
  } as any, true)
}

// ============================ Tab 3：模型测试 ============================
const testForm = reactive({
  model_id: null as number | null,
  test_start: '',
  test_end: '',
  future_days: 10,
})

const testLoading = ref(false)
const testResult = ref<any | null>(null)
const testChartRef = ref<HTMLDivElement | null>(null)
let testChart: echarts.ECharts | null = null

async function runPredict() {
  if (!testForm.model_id) return ElMessage.warning('请先选择模型')
  testLoading.value = true
  try {
    const r = await api.mlPredict({
      model_id: testForm.model_id,
      test_start: testForm.test_start || undefined,
      test_end: testForm.test_end || undefined,
      future_days: testForm.future_days,
    })
    testResult.value = r
    await nextTick()
    drawTestChart()
  } catch (e: any) {
    ElMessage.error('预测失败：' + e.message)
  } finally {
    testLoading.value = false
  }
}

function drawTestChart() {
  if (!testChartRef.value || !testResult.value) return
  if (testChart) { try { testChart.dispose() } catch {} testChart = null }
  testChart = echarts.init(testChartRef.value)

  const seg = testResult.value.test_segment
  const fut = testResult.value.future
  const hist = testResult.value.history || {}

  // 默认展示训练原区间 + 未来预测；如果有 test_segment 则替换为 test_segment + future
  let dates: string[] = []
  let real: (number | null)[] = []
  let pred: (number | null)[] = []
  let futureSeries: (number | null)[] = []

  if (seg) {
    dates = [...seg.dates]
    real = [...seg.actual]
    pred = [...seg.predicted]
  } else if (hist.dates_test && hist.dates_test.length) {
    dates = [...hist.dates_train, ...hist.dates_test]
    real = [...hist.real_train_y, ...hist.real_test_y]
    pred = [...new Array(hist.dates_train.length).fill(null), ...hist.pred_test]
  }

  // 拼接未来
  if (fut && fut.dates && fut.dates.length) {
    futureSeries = new Array(dates.length).fill(null)
    futureSeries.push(fut.anchor_close)
    dates.push(fut.anchor_date.endsWith('(锚点)') ? fut.anchor_date : '锚点 ' + fut.anchor_date)
    real.push(fut.anchor_close)
    pred.push(null)
    fut.dates.forEach((d: string, i: number) => {
      dates.push(d)
      real.push(null)
      pred.push(null)
      futureSeries.push(fut.predicted[i])
    })
  }

  testChart.setOption({
    animation: false,
    legend: { data: ['真实价格', '模型拟合', '未来预测'], top: 0, textStyle: { color: '#cbd5e1' } },
    grid: { left: 60, right: 20, top: 40, bottom: 60 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: dates, boundaryGap: false },
    yAxis: { type: 'value', scale: true, splitLine: { lineStyle: { type: 'dashed' } }, name: '价格' },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 20, bottom: 16 }],
    series: [
      { name: '真实价格', type: 'line', data: real, smooth: 0.4, smoothMonotone: 'x', showSymbol: false, lineStyle: { color: '#94a3b8', width: 1.5 } },
      { name: '模型拟合', type: 'line', data: pred, smooth: 0.4, smoothMonotone: 'x', showSymbol: false, lineStyle: { color: '#60a5fa', width: 2 } },
      {
        name: '未来预测', type: 'line', data: futureSeries, smooth: 0.4, smoothMonotone: 'x',
        showSymbol: true, symbolSize: 6,
        lineStyle: { color: '#f59e0b', width: 2.5, type: 'dashed' },
        itemStyle: { color: '#f59e0b' },
        areaStyle: { color: 'rgba(245, 158, 11, 0.15)' },
      },
    ],
  } as any, true)
}

const testMetrics = computed(() => testResult.value?.test_segment?.metrics)
const testFuture = computed(() => testResult.value?.future)

const algoLabel = (k: string) => algoMap.value[k]?.name || k
const algoColor = (k: string) => algoMap.value[k]?.color || '#60a5fa'
const algoIcon = (k: string) => algoMap.value[k]?.icon || '⚡'

const fmt = (v: any, d = 4) => v == null ? '—' : Number(v).toFixed(d)
const fmtPct = (v: any) => v == null ? '—' : `${Number(v).toFixed(2)}%`

// ============================ Tab 4：模型融合 ============================
const ensembleForm = reactive({
  model_ids: [] as number[],
  weight_strategy: 'inverse_mae' as 'equal' | 'inverse_mae' | 'custom',
  custom_weights: '' as string,    // 逗号分隔
  test_start: '',
  test_end: '',
  future_days: 10,
})
const ensembleLoading = ref(false)
const ensembleResult = ref<any | null>(null)
const ensembleChartRef = ref<HTMLDivElement | null>(null)
let ensembleChart: echarts.ECharts | null = null

// 同标的限制：选了第一个后，只允许同标的的其它模型
const ensembleStock = computed(() => {
  if (!ensembleForm.model_ids.length) return ''
  const first = models.value.find(m => m.id === ensembleForm.model_ids[0])
  return first?.ts_code || ''
})
const ensembleAvailable = computed(() => {
  if (!ensembleStock.value) return models.value
  return models.value.filter(m => m.ts_code === ensembleStock.value)
})
const ensembleChosen = computed(() =>
  ensembleForm.model_ids.map(id => models.value.find(m => m.id === id)).filter(Boolean)
)

async function runEnsemble() {
  if (ensembleForm.model_ids.length < 2) return ElMessage.warning('请至少选择 2 个模型')
  ensembleLoading.value = true
  try {
    const body: any = {
      model_ids: ensembleForm.model_ids,
      weight_strategy: ensembleForm.weight_strategy,
      future_days: ensembleForm.future_days,
    }
    if (ensembleForm.test_start) body.test_start = ensembleForm.test_start
    if (ensembleForm.test_end) body.test_end = ensembleForm.test_end
    if (ensembleForm.weight_strategy === 'custom') {
      body.weights = ensembleForm.custom_weights.split(',').map(s => parseFloat(s.trim())).filter(n => !isNaN(n))
    }
    const r = await api.mlEnsemble(body)
    ensembleResult.value = r
    await nextTick()
    drawEnsembleChart()
  } catch (e: any) {
    ElMessage.error('融合失败：' + e.message)
  } finally {
    ensembleLoading.value = false
  }
}

function drawEnsembleChart() {
  if (!ensembleChartRef.value || !ensembleResult.value) return
  if (ensembleChart) { try { ensembleChart.dispose() } catch {} ensembleChart = null }
  ensembleChart = echarts.init(ensembleChartRef.value)

  const seg = ensembleResult.value.test_segment
  const fut = ensembleResult.value.future
  const subColors = ['#60a5fa', '#a78bfa', '#34d399', '#22d3ee', '#f472b6', '#fbbf24', '#84cc16', '#06b6d4', '#94a3b8']

  // 拼接区间预测 + 未来预测
  let dates: string[] = []
  let actual: (number | null)[] = []
  let fused: (number | null)[] = []
  const subSeries: any[] = []

  if (seg) {
    dates = [...seg.dates]
    actual = [...seg.actual]
    fused = [...seg.fused]
    seg.subs.forEach((s: any, idx: number) => {
      subSeries.push({
        name: `${algoIcon(s.algo)} ${s.name}`,
        type: 'line', data: [...s.predicted],
        smooth: 0.4, smoothMonotone: 'x', showSymbol: false,
        lineStyle: { color: subColors[idx % subColors.length], width: 1, opacity: 0.6, type: 'dashed' },
      })
    })
  }
  if (fut) {
    // 接续锚点
    const anchorIdx = dates.length
    dates.push(fut.anchor_date)
    actual.push(fut.anchor_close)
    fused.push(fut.anchor_close)
    subSeries.forEach(s => s.data.push(null))

    fut.dates.forEach((d: string, i: number) => {
      dates.push(d)
      actual.push(null)
      fused.push(fut.fused[i])
      fut.subs.forEach((s: any, sidx: number) => {
        subSeries[sidx].data.push(s.predicted[i])
      })
    })
  }

  ensembleChart.setOption({
    animation: false,
    legend: { type: 'scroll', top: 0, textStyle: { color: '#cbd5e1' } },
    grid: { left: 60, right: 20, top: 40, bottom: 60 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: dates, boundaryGap: false },
    yAxis: { type: 'value', scale: true, splitLine: { lineStyle: { type: 'dashed' } }, name: '价格' },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 20, bottom: 16 }],
    series: [
      ...subSeries,
      { name: '真实价格', type: 'line', data: actual, smooth: 0.4, smoothMonotone: 'x', showSymbol: false, lineStyle: { color: '#94a3b8', width: 1.5 } },
      {
        name: '🎯 融合预测', type: 'line', data: fused,
        smooth: 0.4, smoothMonotone: 'x', showSymbol: false,
        lineStyle: { color: '#f59e0b', width: 3 },
        z: 99,
        emphasis: { lineStyle: { width: 4 } },
      },
    ],
  } as any, true)
}

const ensembleMetrics = computed(() => ensembleResult.value?.test_segment?.metrics)

</script>

<template>
  <div class="page" style="padding: 16px;">
    <!-- Hero -->
    <div class="tech-card neural-hero">
      <div style="display: flex; align-items: center; gap: 16px;">
        <div class="hero-emoji">🧠</div>
        <div style="flex: 1;">
          <div style="font-size: 20px; font-weight: 700; color: var(--text-primary);">
            神经网络实验室
            <el-tag size="small" type="primary" effect="dark" style="margin-left: 8px;">V0.7</el-tag>
          </div>
          <div class="muted" style="font-size: 13px; margin-top: 4px;">
            选股票 · 选时间段 · 选算法 → 训练神经网络 → 保存模型 → 历史回测 + 未来预测
          </div>
        </div>
        <div style="display: flex; gap: 8px; align-items: center;">
          <div class="hero-stat">
            <div class="hero-stat-num">{{ models.length }}</div>
            <div class="hero-stat-lbl">已保存模型</div>
          </div>
          <div class="hero-stat">
            <div class="hero-stat-num">{{ tasks.filter(t => t.status === 'running').length }}</div>
            <div class="hero-stat-lbl">训练中</div>
          </div>
          <div class="hero-stat">
            <div class="hero-stat-num">{{ algos.length }}</div>
            <div class="hero-stat-lbl">支持算法</div>
          </div>
        </div>
      </div>
    </div>

    <el-tabs v-model="TAB" type="border-card" style="margin-top: 12px;" class="neural-tabs">
      <!-- ============= Tab 1：模型探索 ============= -->
      <el-tab-pane name="lab">
        <template #label>
          <span><el-icon><Promotion /></el-icon> 🧪 模型探索</span>
        </template>

        <el-row :gutter="12">
          <!-- 左：算法卡片 -->
          <el-col :span="8">
            <div class="section-title-mini">① 选择算法</div>
            <div class="algo-grid">
              <div v-for="a in algos" :key="a.key"
                   class="algo-card" :class="{ active: labForm.algo === a.key }"
                   :style="{ borderColor: labForm.algo === a.key ? a.color : 'var(--border)' }"
                   @click="labForm.algo = a.key">
                <div class="algo-card-head">
                  <div class="algo-icon" :style="{ background: a.color + '22', color: a.color }">{{ a.icon }}</div>
                  <div>
                    <div class="algo-name" :style="{ color: labForm.algo === a.key ? a.color : 'var(--text-primary)' }">{{ a.name }}</div>
                    <div class="algo-tag muted">{{ a.tagline }}</div>
                  </div>
                </div>
                <div class="algo-desc muted">{{ a.description }}</div>
              </div>
            </div>
          </el-col>

          <!-- 中：股票/区间/超参 -->
          <el-col :span="9">
            <div class="section-title-mini">② 数据 & 超参数</div>
            <div class="form-card">
              <el-form label-width="80px" size="small">
                <el-form-item label="模型名">
                  <el-input v-model="labForm.name" placeholder="如：贵州茅台-LSTM-2024" maxlength="64" />
                </el-form-item>
                <el-form-item label="股票">
                  <el-select v-model="labForm.ts_code" filterable remote
                             :remote-method="searchStocks"
                             :loading="stockSearchLoading"
                             placeholder="输入代码或名称搜索" style="width: 100%;">
                    <el-option v-for="s in stockOptions" :key="s.ts_code"
                               :label="`${s.ts_code} · ${s.name}`" :value="s.ts_code" />
                  </el-select>
                </el-form-item>
                <el-form-item label="时间段">
                  <el-date-picker v-model="labForm.start_date" type="date" placeholder="起" value-format="YYYY-MM-DD" style="width: 47%;" />
                  <span style="margin: 0 6px; color: var(--text-muted);">~</span>
                  <el-date-picker v-model="labForm.end_date" type="date" placeholder="止" value-format="YYYY-MM-DD" style="width: 47%;" />
                </el-form-item>
                <el-form-item label="窗口长度">
                  <el-slider v-model="labForm.window_size" :min="5" :max="60" :step="1" show-input :show-input-controls="false" />
                </el-form-item>
                <el-form-item label="训练占比">
                  <el-slider v-model="labForm.train_ratio" :min="0.5" :max="0.95" :step="0.05" show-input :show-input-controls="false" :format-tooltip="(v: number) => (v * 100).toFixed(0) + '%'" />
                </el-form-item>
                <el-form-item label="特征集">
                  <el-radio-group v-model="labForm.feature_set" size="small">
                    <el-radio-button value="tech">
                      <el-tooltip placement="top">
                        <template #content>
                          25 维技术指标：均线/RSI/MACD/布林带/ATR/量价/滞后<br/>
                          推荐神经网络（MLP/LSTM/GRU）使用
                        </template>
                        <span>🧪 25 维技术指标</span>
                      </el-tooltip>
                    </el-radio-button>
                    <el-radio-button value="basic">
                      <el-tooltip placement="top">
                        <template #content>
                          5 维基础特征：close/high/low/vol/pct_chg<br/>
                          推荐树模型（GBDT/RF）使用
                        </template>
                        <span>📊 5 维基础</span>
                      </el-tooltip>
                    </el-radio-button>
                  </el-radio-group>
                </el-form-item>
                <el-form-item label="Epochs">
                  <el-input-number v-model="labForm.epochs" :min="1" :max="500" :step="10" />
                </el-form-item>
                <el-form-item v-if="labForm.algo !== 'linear'" label="学习率">
                  <el-input-number v-model="labForm.lr" :min="0.00001" :max="0.5" :step="0.001" :precision="5" />
                </el-form-item>

                <!-- 算法专属超参（按当前算法的 default_hyper 动态生成） -->
                <template v-if="currentAlgoMeta">
                  <el-form-item v-for="(val, key) in currentAlgoMeta.default_hyper" :key="key"
                                :label="hyperLabel(key)">
                    <!-- 数组：hidden / quantiles -->
                    <el-input v-if="Array.isArray(val)"
                              v-model="dynHyper[key]"
                              :placeholder="`如 ${val.join(',')}`" />
                    <!-- 字符串：activation -->
                    <el-radio-group v-else-if="key === 'activation'" v-model="dynHyper[key]" size="small">
                      <el-radio-button value="relu">ReLU</el-radio-button>
                      <el-radio-button value="tanh">Tanh</el-radio-button>
                      <el-radio-button value="sigmoid">Sigmoid</el-radio-button>
                    </el-radio-group>
                    <!-- 数字：自动选 step / precision -->
                    <el-input-number v-else
                                     v-model="dynHyper[key]"
                                     :min="hyperRange(key, val).min"
                                     :max="hyperRange(key, val).max"
                                     :step="hyperRange(key, val).step"
                                     :precision="hyperRange(key, val).precision"
                                     style="width: 160px;" />
                  </el-form-item>
                </template>
                <el-form-item label="备注">
                  <el-input v-model="labForm.note" type="textarea" :rows="1" placeholder="可选" />
                </el-form-item>

                <el-button type="primary" :loading="submitting" :disabled="currentTask?.status === 'running'"
                           style="width: 100%;" @click="submitTrain">
                  <el-icon><Promotion /></el-icon>
                  <span style="margin-left: 4px;">🚀 开始训练</span>
                </el-button>
              </el-form>
            </div>
          </el-col>

          <!-- 右：训练进度 + 损失图 + 任务历史 -->
          <el-col :span="7">
            <div class="section-title-mini">③ 训练进度</div>
            <div class="form-card" style="padding: 12px;">
              <div v-if="!currentTask" class="muted" style="text-align: center; padding: 40px 0;">
                ⏳ 还没开始训练
              </div>
              <div v-else>
                <div style="display: flex; align-items: center; gap: 8px;">
                  <el-tag size="small" :type="currentTask.status === 'succeeded' ? 'success' : currentTask.status === 'failed' ? 'danger' : currentTask.status === 'running' ? 'warning' : 'info'">
                    {{ currentTask.status }}
                  </el-tag>
                  <span class="muted" style="font-size: 12px;">{{ currentTask.progress_msg }}</span>
                </div>
                <el-progress :percentage="Math.round((currentTask.progress || 0) * 100)" :stroke-width="6" style="margin-top: 8px;" />
                <div ref="lossChartRef" style="height: 200px; margin-top: 8px;"></div>
                <div v-if="currentTask.status === 'succeeded' && currentTask.metrics" class="metrics-row">
                  <div class="metric-pill"><span class="muted">MAE</span><span class="num">{{ fmt(currentTask.metrics.mae, 4) }}</span></div>
                  <div class="metric-pill"><span class="muted">RMSE</span><span class="num">{{ fmt(currentTask.metrics.rmse, 4) }}</span></div>
                  <div class="metric-pill"><span class="muted">方向</span>
                    <span class="num" :style="{ color: (currentTask.metrics.dir_acc || 0) >= 50 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ fmtPct(currentTask.metrics.dir_acc) }}
                    </span>
                  </div>
                  <div class="metric-pill"><span class="muted">大涨命中</span>
                    <span class="num" :style="{ color: (currentTask.metrics.big_move_acc || 0) >= 50 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ fmtPct(currentTask.metrics.big_move_acc) }}
                    </span>
                  </div>
                  <div class="metric-pill"><span class="muted">策略</span>
                    <span class="num" :style="{ color: (currentTask.metrics.strategy_return || 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ (currentTask.metrics.strategy_return || 0) >= 0 ? '+' : '' }}{{ fmt(currentTask.metrics.strategy_return, 2) }}%
                    </span>
                  </div>
                  <div class="metric-pill"><span class="muted">Alpha</span>
                    <span class="num" :style="{ color: (currentTask.metrics.alpha || 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ (currentTask.metrics.alpha || 0) >= 0 ? '+' : '' }}{{ fmt(currentTask.metrics.alpha, 2) }}%
                    </span>
                  </div>
                  <div class="metric-pill"><span class="muted">R²</span><span class="num">{{ fmt(currentTask.metrics.r2, 3) }}</span></div>
                </div>
                <div v-if="currentTask.error" class="muted" style="font-size: 11px; color: var(--color-down); margin-top: 6px;">{{ currentTask.error }}</div>
              </div>
            </div>

            <div class="section-title-mini" style="margin-top: 14px;">📜 最近训练任务</div>
            <div class="form-card" style="padding: 0; max-height: 280px; overflow-y: auto;">
              <div v-if="tasks.length === 0" class="muted" style="padding: 18px; text-align: center;">暂无</div>
              <div v-for="t in tasks" :key="t.task_id" class="task-row" @click="reuseTask(t)">
                <span class="algo-icon-mini" :style="{ background: algoColor(t.request?.algo) + '33', color: algoColor(t.request?.algo) }">{{ algoIcon(t.request?.algo) }}</span>
                <div style="flex: 1; min-width: 0;">
                  <div style="font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ t.request?.name || '(未命名)' }}</div>
                  <div class="muted" style="font-size: 10px;">{{ t.created_at }}</div>
                </div>
                <el-tag size="small" :type="t.status === 'succeeded' ? 'success' : t.status === 'failed' ? 'danger' : 'info'" effect="plain">{{ t.status }}</el-tag>
              </div>
            </div>
          </el-col>
        </el-row>
      </el-tab-pane>

      <!-- ============= Tab 2：模型管理 ============= -->
      <el-tab-pane name="manage">
        <template #label>
          <span><el-icon><Files /></el-icon> 📚 模型管理</span>
        </template>

        <div style="display: flex; gap: 8px; align-items: center; margin-bottom: 12px;">
          <el-input v-model="modelFilter.keyword" placeholder="🔍 搜索：模型名 / 股票代码 / 股票名"
                    clearable style="width: 320px;" @change="loadModels" />
          <el-select v-model="modelFilter.algo" placeholder="所有算法" clearable style="width: 180px;" @change="loadModels">
            <el-option v-for="a in algos" :key="a.key" :label="`${a.icon} ${a.name}`" :value="a.key" />
          </el-select>
          <el-button @click="loadModels"><el-icon><Refresh /></el-icon> 刷新</el-button>
          <span class="muted" style="margin-left: auto;">共 {{ models.length }} 个模型</span>
        </div>

        <el-table :data="models" v-loading="modelLoading" stripe style="width: 100%;" size="small">
          <el-table-column label="ID" prop="id" width="60" />
          <el-table-column label="模型名" min-width="180">
            <template #default="{row}">
              <div style="font-weight: 600;">{{ row.name }}</div>
              <div class="muted" style="font-size: 11px;">{{ row.note || '—' }}</div>
            </template>
          </el-table-column>
          <el-table-column label="算法" width="130">
            <template #default="{row}">
              <el-tag size="small" :style="{ background: algoColor(row.algo) + '22', color: algoColor(row.algo), border: 'none' }">
                {{ algoIcon(row.algo) }} {{ algoLabel(row.algo) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="标的" width="150">
            <template #default="{row}">
              <span class="num">{{ row.ts_code }}</span>
              <span class="muted" style="margin-left: 4px;">{{ row.stock_name }}</span>
            </template>
          </el-table-column>
          <el-table-column label="区间" width="170">
            <template #default="{row}">
              <span class="num" style="font-size: 11px;">{{ row.start_date }} → {{ row.end_date }}</span>
            </template>
          </el-table-column>
          <el-table-column label="样本" width="90" align="right">
            <template #default="{row}"><span class="num">{{ row.n_train }}/{{ row.n_test }}</span></template>
          </el-table-column>
          <el-table-column label="MAE" width="75" align="right">
            <template #default="{row}"><span class="num">{{ fmt(row.mae, 3) }}</span></template>
          </el-table-column>
          <el-table-column label="RMSE" width="75" align="right">
            <template #default="{row}"><span class="num">{{ fmt(row.rmse, 3) }}</span></template>
          </el-table-column>
          <el-table-column label="方向准确" width="85" align="right">
            <template #default="{row}">
              <span class="num" :style="{ color: (row.dir_acc || 0) >= 50 ? 'var(--color-up)' : 'var(--color-down)' }">
                {{ fmtPct(row.dir_acc) }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="大涨命中" width="85" align="right">
            <template #default="{row}">
              <el-tooltip content="|涨跌|>2% 的大动作日方向准确率" placement="top">
                <span class="num" :style="{ color: (row.big_move_acc || 0) >= 50 ? 'var(--color-up)' : 'var(--color-down)' }">
                  {{ fmtPct(row.big_move_acc) }}
                </span>
              </el-tooltip>
            </template>
          </el-table-column>
          <el-table-column label="策略收益" width="90" align="right">
            <template #default="{row}">
              <el-tooltip placement="top">
                <template #content>
                  策略：预测涨就持仓<br/>
                  Buy&Hold: {{ fmt(row.buyhold_return, 2) }}%
                </template>
                <span class="num" :style="{ color: (row.strategy_return || 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                  {{ (row.strategy_return || 0) >= 0 ? '+' : '' }}{{ fmt(row.strategy_return, 2) }}%
                </span>
              </el-tooltip>
            </template>
          </el-table-column>
          <el-table-column label="Alpha" width="80" align="right">
            <template #default="{row}">
              <el-tooltip content="策略 - Buy&Hold（>0 = 跑赢基准）" placement="top">
                <span class="num" :style="{ color: (row.alpha || 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                  {{ (row.alpha || 0) >= 0 ? '+' : '' }}{{ fmt(row.alpha, 2) }}%
                </span>
              </el-tooltip>
            </template>
          </el-table-column>
          <el-table-column label="特征" width="80" align="center">
            <template #default="{row}">
              <el-tag size="small" effect="plain" :type="row.feature_set === 'tech' ? 'success' : 'info'">
                {{ row.feature_set === 'tech' ? '🧪 25维' : '📊 5维' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="R²" width="70" align="right">
            <template #default="{row}"><span class="num">{{ fmt(row.r2, 3) }}</span></template>
          </el-table-column>
          <el-table-column label="创建时间" width="150">
            <template #default="{row}"><span class="num" style="font-size: 11px;">{{ row.created_at }}</span></template>
          </el-table-column>
          <el-table-column label="操作" width="140" fixed="right" align="center">
            <template #default="{row}">
              <div class="action-row">
                <el-tooltip content="详情" placement="top">
                  <button class="ico-btn ico-detail" @click="viewDetail(row)"><el-icon><View /></el-icon></button>
                </el-tooltip>
                <el-tooltip content="测试" placement="top">
                  <button class="ico-btn ico-test" @click="TAB = 'test'; testForm.model_id = row.id"><el-icon><MagicStick /></el-icon></button>
                </el-tooltip>
                <el-tooltip content="删除" placement="top">
                  <button class="ico-btn ico-del" @click="deleteModel(row)"><el-icon><Delete /></el-icon></button>
                </el-tooltip>
              </div>
            </template>
          </el-table-column>
        </el-table>

        <!-- 详情抽屉 -->
        <el-drawer v-model="detailVisible" title="模型详情" size="68%">
          <div v-if="detailModel">
            <!-- 基本信息 -->
            <div style="display: flex; gap: 12px; margin-bottom: 12px; flex-wrap: wrap;">
              <div class="kv-card"><div class="muted">模型名</div><div>{{ detailModel.name }}</div></div>
              <div class="kv-card"><div class="muted">算法</div><div>{{ algoIcon(detailModel.algo) }} {{ algoLabel(detailModel.algo) }}</div></div>
              <div class="kv-card"><div class="muted">标的</div><div>{{ detailModel.ts_code }} {{ detailModel.stock_name }}</div></div>
              <div class="kv-card"><div class="muted">区间</div><div>{{ detailModel.start_date }} → {{ detailModel.end_date }}</div></div>
              <div class="kv-card"><div class="muted">特征集</div>
                <div>
                  <el-tag size="small" :type="detailModel.feature_set === 'tech' ? 'success' : 'info'">
                    {{ detailModel.feature_set === 'tech' ? '🧪 25 维技术指标' : '📊 5 维基础' }}
                  </el-tag>
                </div>
              </div>
            </div>

            <!-- 价格回归指标 -->
            <div class="muted" style="font-size: 12px; margin-bottom: 6px;">📐 价格回归</div>
            <div style="display: flex; gap: 12px; margin-bottom: 12px;">
              <div class="kv-card"><div class="muted">MAE</div><div class="num">{{ fmt(detailModel.mae, 4) }}</div></div>
              <div class="kv-card"><div class="muted">RMSE</div><div class="num">{{ fmt(detailModel.rmse, 4) }}</div></div>
              <div class="kv-card"><div class="muted">MAPE</div><div class="num">{{ fmtPct(detailModel.mape) }}</div></div>
              <div class="kv-card"><div class="muted">R²</div><div class="num">{{ fmt(detailModel.r2, 3) }}</div></div>
              <div class="kv-card"><div class="muted">涨跌幅 MAE</div><div class="num">{{ fmt(detailModel.pct_mae, 3) }} bp</div></div>
            </div>

            <!-- 涨跌方向指标 -->
            <div class="muted" style="font-size: 12px; margin-bottom: 6px;">🎯 涨跌方向预测能力</div>
            <div style="display: flex; gap: 12px; margin-bottom: 12px;">
              <div class="kv-card">
                <div class="muted">方向准确率</div>
                <div class="num" :style="{ color: (detailModel.dir_acc || 0) >= 50 ? 'var(--color-up)' : 'var(--color-down)' }">
                  {{ fmtPct(detailModel.dir_acc) }}
                </div>
              </div>
              <div class="kv-card">
                <div class="muted">上涨精确率</div>
                <div class="num">{{ fmtPct(detailModel.up_precision) }}</div>
              </div>
              <div class="kv-card">
                <div class="muted">上涨召回率</div>
                <div class="num">{{ fmtPct(detailModel.up_recall) }}</div>
              </div>
              <div class="kv-card">
                <div class="muted">大涨大跌命中</div>
                <div class="num" :style="{ color: (detailModel.big_move_acc || 0) >= 50 ? 'var(--color-up)' : 'var(--color-down)' }">
                  {{ fmtPct(detailModel.big_move_acc) }}
                </div>
              </div>
            </div>

            <!-- 收益模拟 -->
            <div class="muted" style="font-size: 12px; margin-bottom: 6px;">💰 简易策略收益模拟（"预测涨就持仓"）</div>
            <div style="display: flex; gap: 12px; margin-bottom: 12px;">
              <div class="kv-card">
                <div class="muted">策略累计收益</div>
                <div class="num" :style="{ color: (detailModel.strategy_return || 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                  {{ (detailModel.strategy_return || 0) >= 0 ? '+' : '' }}{{ fmt(detailModel.strategy_return, 2) }}%
                </div>
              </div>
              <div class="kv-card">
                <div class="muted">Buy & Hold</div>
                <div class="num" :style="{ color: (detailModel.buyhold_return || 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                  {{ (detailModel.buyhold_return || 0) >= 0 ? '+' : '' }}{{ fmt(detailModel.buyhold_return, 2) }}%
                </div>
              </div>
              <div class="kv-card" :style="{ borderColor: (detailModel.alpha || 0) >= 0 ? 'rgba(74,222,128,0.5)' : 'rgba(248,113,113,0.5)' }">
                <div class="muted">超额收益 Alpha</div>
                <div class="num" :style="{ color: (detailModel.alpha || 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)', fontWeight: 700 }">
                  {{ (detailModel.alpha || 0) >= 0 ? '+' : '' }}{{ fmt(detailModel.alpha, 2) }}%
                </div>
              </div>
            </div>

            <div class="muted" style="font-size: 12px; margin-bottom: 6px;">📈 训练 / 测试拟合（左训练区 · 右测试区）</div>
            <div ref="detailChartRef" style="height: 360px; background: var(--bg-elev-1); border-radius: 8px; padding: 8px;"></div>
            <div style="margin-top: 12px;">
              <div class="muted" style="font-size: 12px;">超参数</div>
              <pre class="hyper-box">{{ JSON.stringify(detailModel.hyper, null, 2) }}</pre>
            </div>
          </div>
        </el-drawer>
      </el-tab-pane>

      <!-- ============= Tab 3：模型测试 ============= -->
      <el-tab-pane name="test">
        <template #label>
          <span><el-icon><Aim /></el-icon> 🔮 模型测试</span>
        </template>

        <el-row :gutter="12">
          <el-col :span="7">
            <div class="section-title-mini">① 选择模型</div>
            <div class="form-card" style="padding: 12px;">
              <el-form label-width="80px" size="small">
                <el-form-item label="模型">
                  <el-select v-model="testForm.model_id" placeholder="请选择已保存模型" filterable style="width: 100%;">
                    <el-option v-for="m in models" :key="m.id"
                               :label="`#${m.id} · ${m.name} · ${m.ts_code}`" :value="m.id">
                      <div style="display: flex; align-items: center; gap: 6px;">
                        <span :style="{ color: algoColor(m.algo) }">{{ algoIcon(m.algo) }}</span>
                        <span>{{ m.name }}</span>
                        <span class="muted">{{ m.ts_code }}</span>
                      </div>
                    </el-option>
                  </el-select>
                </el-form-item>
                <el-form-item label="对比区间">
                  <el-date-picker v-model="testForm.test_start" type="date" placeholder="起（可空）" value-format="YYYY-MM-DD" style="width: 47%;" />
                  <span style="margin: 0 6px; color: var(--text-muted);">~</span>
                  <el-date-picker v-model="testForm.test_end" type="date" placeholder="止（可空）" value-format="YYYY-MM-DD" style="width: 47%;" />
                </el-form-item>
                <el-form-item label="未来 N 日">
                  <el-input-number v-model="testForm.future_days" :min="0" :max="60" :step="1" style="width: 100%;" />
                </el-form-item>
                <el-button type="primary" :loading="testLoading" style="width: 100%;" @click="runPredict">
                  <el-icon><MagicStick /></el-icon>
                  <span style="margin-left: 4px;">🔮 预测</span>
                </el-button>
              </el-form>

              <!-- 指标 -->
              <div v-if="testMetrics" style="margin-top: 12px;">
                <div class="muted" style="font-size: 12px; margin-bottom: 4px;">📊 区间评估</div>
                <div class="metrics-row">
                  <div class="metric-pill"><span class="muted">MAE</span><span class="num">{{ fmt(testMetrics.mae, 3) }}</span></div>
                  <div class="metric-pill"><span class="muted">RMSE</span><span class="num">{{ fmt(testMetrics.rmse, 3) }}</span></div>
                  <div class="metric-pill"><span class="muted">方向</span>
                    <span class="num" :style="{ color: testMetrics.dir_acc >= 50 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ fmtPct(testMetrics.dir_acc) }}
                    </span>
                  </div>
                  <div class="metric-pill"><span class="muted">大涨命中</span>
                    <span class="num" :style="{ color: (testMetrics.big_move_acc || 0) >= 50 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ fmtPct(testMetrics.big_move_acc) }}
                    </span>
                  </div>
                  <div class="metric-pill"><span class="muted">涨精</span><span class="num">{{ fmtPct(testMetrics.up_precision) }}</span></div>
                  <div class="metric-pill"><span class="muted">涨召</span><span class="num">{{ fmtPct(testMetrics.up_recall) }}</span></div>
                  <div class="metric-pill"><span class="muted">策略</span>
                    <span class="num" :style="{ color: (testMetrics.strategy_return || 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ (testMetrics.strategy_return || 0) >= 0 ? '+' : '' }}{{ fmt(testMetrics.strategy_return, 2) }}%
                    </span>
                  </div>
                  <div class="metric-pill"><span class="muted">B&amp;H</span>
                    <span class="num" :style="{ color: (testMetrics.buyhold_return || 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ (testMetrics.buyhold_return || 0) >= 0 ? '+' : '' }}{{ fmt(testMetrics.buyhold_return, 2) }}%
                    </span>
                  </div>
                  <div class="metric-pill"><span class="muted">Alpha</span>
                    <span class="num" style="font-weight: 700;" :style="{ color: (testMetrics.alpha || 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ (testMetrics.alpha || 0) >= 0 ? '+' : '' }}{{ fmt(testMetrics.alpha, 2) }}%
                    </span>
                  </div>
                </div>
              </div>

              <!-- 未来预测列表 -->
              <div v-if="testFuture" style="margin-top: 12px;">
                <div class="muted" style="font-size: 12px; margin-bottom: 4px;">
                  🔮 未来 {{ testFuture.days }} 个交易日预测（起点 {{ testFuture.anchor_close?.toFixed(2) }}）
                </div>
                <el-table :data="testFuture.dates.map((d: string, i: number) => ({
                  date: d, price: testFuture.predicted[i],
                  diff: testFuture.predicted[i] - testFuture.anchor_close,
                  pct: (testFuture.predicted[i] - testFuture.anchor_close) / testFuture.anchor_close * 100,
                }))" size="small" max-height="220" stripe>
                  <el-table-column label="日期" prop="date" min-width="100">
                    <template #default="{row}"><span class="num" style="font-size: 11px;">{{ row.date }}</span></template>
                  </el-table-column>
                  <el-table-column label="预测价" width="80" align="right">
                    <template #default="{row}"><span class="num">{{ row.price?.toFixed(2) }}</span></template>
                  </el-table-column>
                  <el-table-column label="涨跌幅" width="80" align="right">
                    <template #default="{row}">
                      <span class="num" :style="{ color: row.pct >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                        {{ row.pct >= 0 ? '+' : '' }}{{ row.pct.toFixed(2) }}%
                      </span>
                    </template>
                  </el-table-column>
                </el-table>
              </div>
            </div>
          </el-col>

          <el-col :span="17">
            <div class="section-title-mini">② 预测结果</div>
            <div class="form-card" style="padding: 12px; min-height: 480px;">
              <div v-if="!testResult" class="muted" style="text-align: center; padding: 80px 0;">
                <div style="font-size: 32px; margin-bottom: 8px;">🔮</div>
                选择模型后点击"预测"查看：<br/>
                · 对比区间：实际价格 vs 模型预测<br/>
                · 未来 N 日的递归预测（橙色）
              </div>
              <div v-else ref="testChartRef" style="height: 480px;"></div>
            </div>
          </el-col>
        </el-row>
      </el-tab-pane>

      <!-- ============= Tab 4：模型融合（Ensemble） ============= -->
      <el-tab-pane name="ensemble">
        <template #label>
          <span><el-icon><Connection /></el-icon> 🎯 模型融合</span>
        </template>

        <el-row :gutter="12">
          <el-col :span="8">
            <div class="section-title-mini">① 选择参与融合的模型</div>
            <div class="form-card" style="padding: 12px;">
              <div class="muted" style="font-size: 11px; margin-bottom: 8px;">
                💡 必须同标的，至少 2 个；建议算法风格不同（如 LSTM + GBDT + Transformer）
              </div>
              <el-select v-model="ensembleForm.model_ids" multiple filterable placeholder="选择模型" style="width: 100%;">
                <el-option v-for="m in ensembleAvailable" :key="m.id"
                           :label="`#${m.id} · ${algoIcon(m.algo)} ${m.name} · MAE=${fmt(m.mae,3)}`"
                           :value="m.id" />
              </el-select>
              <div v-if="ensembleStock" class="muted" style="font-size: 11px; margin-top: 6px;">
                标的：<span class="num">{{ ensembleStock }}</span>
                · 已选 <b>{{ ensembleForm.model_ids.length }}</b> 个
              </div>

              <div class="section-title-mini" style="margin-top: 14px;">② 权重策略</div>
              <el-radio-group v-model="ensembleForm.weight_strategy" size="small" style="margin-top: 6px;">
                <el-radio-button value="inverse_mae">📊 按 1/MAE</el-radio-button>
                <el-radio-button value="equal">⚖️ 等权</el-radio-button>
                <el-radio-button value="custom">✏️ 自定义</el-radio-button>
              </el-radio-group>
              <el-input v-if="ensembleForm.weight_strategy === 'custom'"
                        v-model="ensembleForm.custom_weights"
                        placeholder="逗号分隔，如 0.5,0.3,0.2（自动归一化）"
                        size="small" style="margin-top: 6px;" />

              <div class="section-title-mini" style="margin-top: 14px;">③ 区间 & 未来</div>
              <el-form label-width="80px" size="small" style="margin-top: 6px;">
                <el-form-item label="对比区间">
                  <el-date-picker v-model="ensembleForm.test_start" type="date" placeholder="起（可空）" value-format="YYYY-MM-DD" style="width: 47%;" />
                  <span style="margin: 0 6px; color: var(--text-muted);">~</span>
                  <el-date-picker v-model="ensembleForm.test_end" type="date" placeholder="止（可空）" value-format="YYYY-MM-DD" style="width: 47%;" />
                </el-form-item>
                <el-form-item label="未来 N 日">
                  <el-input-number v-model="ensembleForm.future_days" :min="0" :max="60" :step="1" style="width: 100%;" />
                </el-form-item>
              </el-form>

              <el-button type="primary" :loading="ensembleLoading" style="width: 100%; margin-top: 6px;" @click="runEnsemble">
                <el-icon><Aim /></el-icon>
                <span style="margin-left: 4px;">🎯 执行融合预测</span>
              </el-button>

              <!-- 子模型列表 + 权重 -->
              <div v-if="ensembleResult?.models?.length" style="margin-top: 14px;">
                <div class="muted" style="font-size: 12px; margin-bottom: 6px;">📊 各子模型权重</div>
                <div v-for="m in ensembleResult.models" :key="m.id" class="weight-row">
                  <span class="algo-icon-mini" :style="{ background: algoColor(m.algo) + '33', color: algoColor(m.algo) }">{{ algoIcon(m.algo) }}</span>
                  <span style="flex: 1; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ m.name }}</span>
                  <div class="weight-bar">
                    <div class="weight-bar-fill" :style="{ width: (m.weight * 100) + '%', background: algoColor(m.algo) }"></div>
                  </div>
                  <span class="num" style="font-size: 11px; min-width: 42px; text-align: right;">{{ (m.weight * 100).toFixed(1) }}%</span>
                </div>
              </div>

              <!-- 融合指标 -->
              <div v-if="ensembleMetrics" style="margin-top: 12px;">
                <div class="muted" style="font-size: 12px; margin-bottom: 4px;">🏆 融合后指标</div>
                <div class="metrics-row">
                  <div class="metric-pill"><span class="muted">MAE</span><span class="num" style="color: var(--color-up);">{{ fmt(ensembleMetrics.mae, 3) }}</span></div>
                  <div class="metric-pill"><span class="muted">RMSE</span><span class="num">{{ fmt(ensembleMetrics.rmse, 3) }}</span></div>
                  <div class="metric-pill"><span class="muted">R²</span><span class="num">{{ fmt(ensembleMetrics.r2, 3) }}</span></div>
                  <div class="metric-pill"><span class="muted">方向</span>
                    <span class="num" :style="{ color: ensembleMetrics.dir_acc >= 50 ? 'var(--color-up)' : 'var(--color-down)' }">
                      {{ fmtPct(ensembleMetrics.dir_acc) }}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </el-col>

          <el-col :span="16">
            <div class="section-title-mini">融合结果对比图</div>
            <div class="form-card" style="padding: 12px; min-height: 520px;">
              <div v-if="!ensembleResult" class="muted" style="text-align: center; padding: 100px 0;">
                <div style="font-size: 36px; margin-bottom: 8px;">🎯</div>
                <div>把 LSTM、GBDT、Transformer 等不同风格模型组合起来</div>
                <div style="margin-top: 4px;">融合后误差通常比单个模型更小，方向准确率也更稳定</div>
              </div>
              <div v-else>
                <div ref="ensembleChartRef" style="height: 460px;"></div>
                <!-- 未来预测明细表 -->
                <div v-if="ensembleResult.future?.fused?.length" style="margin-top: 12px;">
                  <div class="muted" style="font-size: 12px; margin-bottom: 4px;">
                    🔮 未来 {{ ensembleResult.future.fused.length }} 日融合预测
                    （锚点 {{ ensembleResult.future.anchor_date }} 收盘 {{ ensembleResult.future.anchor_close?.toFixed(2) }}）
                  </div>
                  <el-table size="small" :data="ensembleResult.future.dates.map((d: string, i: number) => ({
                    date: d,
                    fused: ensembleResult.future.fused[i],
                    pct: (ensembleResult.future.fused[i] - ensembleResult.future.anchor_close) / ensembleResult.future.anchor_close * 100,
                  }))" max-height="200" stripe>
                    <el-table-column label="日期" prop="date" min-width="100">
                      <template #default="{row}"><span class="num" style="font-size: 11px;">{{ row.date }}</span></template>
                    </el-table-column>
                    <el-table-column label="融合预测价" width="110" align="right">
                      <template #default="{row}"><span class="num" style="color: #f59e0b; font-weight: 600;">{{ row.fused?.toFixed(2) }}</span></template>
                    </el-table-column>
                    <el-table-column label="较锚点" width="100" align="right">
                      <template #default="{row}">
                        <span class="num" :style="{ color: row.pct >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                          {{ row.pct >= 0 ? '+' : '' }}{{ row.pct.toFixed(2) }}%
                        </span>
                      </template>
                    </el-table-column>
                  </el-table>
                </div>
              </div>
            </div>
          </el-col>
        </el-row>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<style scoped>
.neural-hero {
  padding: 16px 20px;
  background: linear-gradient(135deg, rgba(96, 165, 250, 0.08), rgba(167, 139, 250, 0.08));
  border: 1px solid rgba(96, 165, 250, 0.25);
}
.hero-emoji {
  width: 56px; height: 56px;
  display: flex; align-items: center; justify-content: center;
  font-size: 32px;
  background: linear-gradient(135deg, #60a5fa, #a78bfa);
  border-radius: 14px;
  box-shadow: 0 4px 16px rgba(96, 165, 250, 0.4);
}
.hero-stat {
  text-align: center;
  padding: 8px 16px;
  background: var(--bg-elev-1);
  border-radius: 8px;
  border: 1px solid var(--border);
  min-width: 80px;
}
.hero-stat-num { font-size: 22px; font-weight: 700; color: var(--text-primary); font-family: var(--font-mono); }
.hero-stat-lbl { font-size: 11px; color: var(--text-muted); margin-top: 2px; }

.neural-tabs :deep(.el-tabs__header) { padding: 4px 8px 0 !important; }
.neural-tabs :deep(.el-tabs__item) { font-size: 13px; }

.section-title-mini {
  font-size: 12px;
  color: var(--text-secondary);
  letter-spacing: 1px;
  margin-bottom: 6px;
  font-weight: 600;
}

.algo-grid { display: flex; flex-direction: column; gap: 8px; }
.algo-card {
  background: var(--bg-elev-1);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
  cursor: pointer;
  transition: all 0.15s;
}
.algo-card:hover { transform: translateY(-1px); box-shadow: 0 2px 12px rgba(0,0,0,0.18); }
.algo-card.active {
  background: rgba(96, 165, 250, 0.06);
  border-width: 2px;
}
.algo-card-head { display: flex; align-items: center; gap: 10px; margin-bottom: 6px; }
.algo-icon {
  width: 36px; height: 36px;
  display: flex; align-items: center; justify-content: center;
  font-size: 18px; border-radius: 8px;
}
.algo-name { font-weight: 600; font-size: 14px; }
.algo-tag { font-size: 11px; }
.algo-desc { font-size: 12px; line-height: 1.5; }

.form-card {
  background: var(--bg-elev-1);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
}

.metrics-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.metric-pill {
  display: flex; gap: 6px; align-items: center;
  background: var(--bg-elev-2);
  padding: 4px 10px; border-radius: 6px;
  font-size: 12px;
}
.metric-pill .num { font-weight: 600; }

.task-row {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--border);
  cursor: pointer;
  transition: background 0.15s;
}
.task-row:hover { background: var(--bg-elev-2); }
.task-row:last-child { border-bottom: none; }
.algo-icon-mini {
  width: 24px; height: 24px;
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; border-radius: 6px;
  flex-shrink: 0;
}

.kv-card {
  flex: 1;
  background: var(--bg-elev-1);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 12px;
}
.kv-card .muted { font-size: 10px; margin-bottom: 2px; }

.hyper-box {
  background: var(--bg-elev-2);
  padding: 10px;
  border-radius: 6px;
  font-size: 12px;
  font-family: var(--font-mono);
  color: var(--text-secondary);
  border: 1px solid var(--border);
  max-height: 160px;
  overflow: auto;
}

/* 模型管理表格 操作列 —— 紧凑图标按钮 */
.action-row {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  flex-wrap: nowrap;
  white-space: nowrap;
}
.ico-btn {
  width: 28px;
  height: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 1px solid var(--border);
  border-radius: 6px;
  cursor: pointer;
  color: var(--text-secondary);
  transition: all 0.15s ease;
  padding: 0;
  flex-shrink: 0;
}
.ico-btn :deep(.el-icon),
.ico-btn .el-icon { font-size: 14px; }
.ico-btn:hover { transform: translateY(-1px); }

.ico-detail { color: #93c5fd; border-color: rgba(96, 165, 250, 0.4); }
.ico-detail:hover { background: rgba(96, 165, 250, 0.9); color: #fff; border-color: transparent; }

.ico-test { color: #86efac; border-color: rgba(74, 222, 128, 0.4); }
.ico-test:hover { background: rgba(74, 222, 128, 0.9); color: #052e16; border-color: transparent; }

.ico-del { color: #fca5a5; border-color: rgba(248, 113, 113, 0.4); }
.ico-del:hover { background: rgba(248, 113, 113, 0.9); color: #fff; border-color: transparent; }

/* 模型融合 - 权重可视化 */
.weight-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
  font-size: 12px;
}
.weight-bar {
  flex: 1;
  height: 6px;
  background: var(--bg-elev-2);
  border-radius: 3px;
  overflow: hidden;
  min-width: 80px;
}
.weight-bar-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.3s;
}
</style>
