<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { StrategyRule, api } from '@/api'
import { ElMessage } from 'element-plus'
import { STRATEGY_DOCS } from '@/utils/strategyDocs'

interface Props {
  modelValue?: StrategyRule | null
  showSave?: boolean        // 是否显示「保存为交易策略」按钮
  hideCardGrid?: boolean    // 是否隐藏顶部"选择策略类型"网格（外部已用下拉控制）
}
const props = withDefaults(defineProps<Props>(), { showSave: true, hideCardGrid: false })
const emit = defineEmits<{
  (e: 'update:modelValue', v: StrategyRule | null): void
  (e: 'change', v: StrategyRule): void
  (e: 'saved', v: any): void
}>()

interface StrategyDef {
  type: string
  name: string
  icon: string
  color: string
  category: string
  brief: string
  defaults: Record<string, any>
  paramHints?: Record<string, { min?: number; max?: number; step?: number; label?: string; suffix?: string }>
}

const STRATEGIES: StrategyDef[] = [
  // === 趋势 / 均线 ===
  { type: 'ma_cross', name: '双均线', icon: '📈', color: '#60a5fa', category: '趋势', brief: '短均线上穿长均线买入', defaults: { short: 5, long: 20 } },
  { type: 'ma_arrange', name: '均线多头排列', icon: '🐲', color: '#60a5fa', category: '趋势',
    brief: '5/10/20/60 均线多头排列时持有',
    defaults: { periods: [5, 10, 20, 60], require_above_ma60: false },
    paramHints: { periods: { label: '均线周期数组（JSON）' } } },
  { type: 'ma_pullback', name: '回踩均线', icon: '🎯', color: '#60a5fa', category: '趋势',
    brief: '上升趋势中回踩 N 日均线买入',
    defaults: { ma: 60, tolerance: 0.02, uptrend_period: 20 },
    paramHints: { ma: { min: 5, max: 250, label: '参考均线' }, tolerance: { min: 0, max: 0.1, step: 0.005, suffix: '×100%', label: '容差' }, uptrend_period: { min: 5, max: 60 } } },
  { type: 'macd', name: 'MACD', icon: '📊', color: '#a78bfa', category: '趋势', brief: 'DIFF 上穿 DEA 买入', defaults: { fast: 12, slow: 26, signal: 9 } },
  { type: 'macd_zero', name: 'MACD 零轴金叉', icon: '⚡', color: '#a78bfa', category: '趋势',
    brief: '零轴上方金叉买入，跌破零轴卖出',
    defaults: { fast: 12, slow: 26, signal: 9 } },
  { type: 'breakout', name: '突破', icon: '🚀', color: '#22d3ee', category: '趋势', brief: '突破 N 日新高买入', defaults: { period: 20 } },
  { type: 'turtle', name: '海龟', icon: '🐢', color: '#10b981', category: '趋势', brief: '唐奇安通道双周期', defaults: { in_period: 20, out_period: 10 } },
  { type: 'boll_breakout', name: '布林带突破', icon: '💥', color: '#10b981', category: '趋势',
    brief: '上穿布林上轨买入',
    defaults: { period: 20, std: 2 } },

  // === 震荡 ===
  { type: 'rsi', name: 'RSI', icon: '⚡', color: '#fbbf24', category: '震荡', brief: '超卖买入，超买卖出', defaults: { period: 14, oversold: 30, overbought: 70 } },
  { type: 'kdj', name: 'KDJ', icon: '🔀', color: '#fbbf24', category: '震荡',
    brief: '低位金叉买入，高位死叉卖出',
    defaults: { n: 9, m1: 3, m2: 3, buy: 20, sell: 80 } },
  { type: 'cci', name: 'CCI', icon: '🌐', color: '#fbbf24', category: '震荡',
    brief: 'CCI < -100 买入，> +100 卖出',
    defaults: { period: 20, buy: -100, sell: 100 } },
  { type: 'wr', name: 'Williams %R', icon: '〽️', color: '#fbbf24', category: '震荡',
    brief: '超卖反弹买，超买回落卖',
    defaults: { period: 14, buy: -80, sell: -20 } },
  { type: 'boll', name: '布林带', icon: '🎯', color: '#f97316', category: '震荡', brief: '触下轨买入，触上轨卖出', defaults: { period: 20, std: 2 } },
  { type: 'swing', name: '波段', icon: '🌊', color: '#ec4899', category: '震荡', brief: '高位回撤买，低位反弹卖', defaults: { drawdown: 0.1, rebound: 0.05 } },

  // === 量价 ===
  { type: 'volume_breakout', name: '放量突破', icon: '🔥', color: '#fb923c', category: '量价',
    brief: '放量突破 N 日新高',
    defaults: { price_period: 20, vol_ratio: 2.0, exit_period: 10 } },
  { type: 'vol_quiet_break', name: '缩量后放量', icon: '💎', color: '#fb923c', category: '量价',
    brief: '缩量整理后放量突破',
    defaults: { quiet_period: 20, quiet_vol_ratio: 0.7, break_vol_ratio: 1.5 } },
  { type: 'obv', name: 'OBV', icon: '🌀', color: '#fb923c', category: '量价',
    brief: 'OBV 上穿均线买入',
    defaults: { period: 20 } },

  // === 动量 ===
  { type: 'momentum', name: 'N 日动量', icon: '🏃', color: '#f472b6', category: '动量',
    brief: '强者恒强：N 日涨幅过阈值买入',
    defaults: { period: 20, buy_pct: 0.05, sell_pct: -0.05 } },
  { type: 'new_high', name: '52 周新高', icon: '👑', color: '#f472b6', category: '动量',
    brief: '突破 250 日新高买入',
    defaults: { period: 250, exit_pct: -0.07 } },

  // === 风控 ===
  { type: 'atr_trailing', name: 'ATR 跟踪止损', icon: '🛡️', color: '#ef4444', category: '风控',
    brief: '入场后用 K×ATR 跟踪止损',
    defaults: { atr_period: 14, atr_mult: 3.0, entry_short: 5, entry_long: 20 } },
  { type: 'stop_loss', name: '止损止盈', icon: '🚦', color: '#ef4444', category: '风控',
    brief: '亏 5% 止损，盈 15% 止盈',
    defaults: { entry_short: 5, entry_long: 20, stop_loss: -0.05, take_profit: 0.15 } },

  // === 网格 ===
  { type: 'grid', name: '网格', icon: '🎰', color: '#06b6d4', category: '网格', brief: '区间分格逐格加减仓', defaults: { lower_pct: -0.10, upper_pct: 0.10, grids: 10 } },

  // === 定投 ===
  { type: 'dca', name: '定投', icon: '💰', color: '#4ade80', category: '定投', brief: '定期定额买入', defaults: { interval_days: 20, amount_per_buy: 1000 } },
  { type: 'dca_smart', name: '智能定投', icon: '🤖', color: '#4ade80', category: '定投',
    brief: '跌破年线加倍买入',
    defaults: { interval_days: 5, base_amount: 500, drop_5pct_extra: 1.5, drop_10pct_extra: 2.5, ma: 250 } },

  // === 基准 ===
  { type: 'buy_hold', name: '买入持有', icon: '🏛', color: '#94a3b8', category: '基准', brief: '起始日买入持有到底', defaults: {} },
]

const STRATEGY_MAP = Object.fromEntries(STRATEGIES.map(s => [s.type, s]))

const activeType = ref<string>(props.modelValue?.type || 'ma_cross')
const params = ref<Record<string, any>>(
  props.modelValue ? { ...props.modelValue.params } : { ...STRATEGIES[0].defaults }
)

watch(() => props.modelValue, (v) => {
  if (v && v.type) {
    activeType.value = v.type
    params.value = { ...v.params }
  }
})

function selectType(type: string) {
  activeType.value = type
  params.value = { ...STRATEGY_MAP[type].defaults }
  emitChange()
}

function emitChange() {
  const rule: StrategyRule = {
    type: activeType.value,
    params: { ...params.value },
    description: humanDesc.value,
  }
  emit('update:modelValue', rule)
  emit('change', rule)
}

watch(params, emitChange, { deep: true })
watch(activeType, emitChange)

const currentDef = computed(() => STRATEGY_MAP[activeType.value])
const grouped = computed(() => {
  const m: Record<string, StrategyDef[]> = {}
  for (const s of STRATEGIES) {
    if (!m[s.category]) m[s.category] = []
    m[s.category].push(s)
  }
  return m
})

const humanDesc = computed<string>(() => {
  const t = activeType.value
  const p = params.value
  switch (t) {
    case 'ma_cross':  return `${p.short}日均线上穿${p.long}日均线时买入，下穿时卖出`
    case 'ma_arrange': return `${(p.periods || []).join('/')} 均线多头排列时持有${p.require_above_ma60 ? '（且收盘 > MA60）' : ''}`
    case 'ma_pullback': return `上升趋势中价格回踩 ${p.ma} 日均线 ±${(p.tolerance*100).toFixed(1)}% 容差买入，跌破即出`
    case 'rsi':       return `RSI(${p.period}) 低于 ${p.oversold} 买入，高于 ${p.overbought} 卖出`
    case 'macd':      return `MACD(${p.fast},${p.slow},${p.signal}) 金叉买入，死叉卖出`
    case 'macd_zero': return `MACD(${p.fast},${p.slow},${p.signal}) 零轴上方金叉买入，跌破零轴卖出`
    case 'kdj':       return `KDJ(${p.n},${p.m1},${p.m2}) 低位金叉买入，高位死叉卖出`
    case 'cci':       return `CCI(${p.period}) 跌破 ${p.buy} 买入，上穿 ${p.sell} 卖出`
    case 'wr':        return `Williams %R(${p.period}) 跌破 ${p.buy} 买入，上穿 ${p.sell} 卖出`
    case 'boll':      return `布林带(${p.period}, ${p.std}σ) 触下轨买入，触上轨卖出`
    case 'boll_breakout': return `突破布林上轨(${p.period}, ${p.std}σ)买入，跌破中轨卖出`
    case 'breakout':  return `突破${p.period}日新高买入，跌破${p.period}日新低卖出`
    case 'turtle':    return `海龟系统：突破${p.in_period}日高买入，跌破${p.out_period}日低卖出`
    case 'atr_trailing': return `${p.entry_short}/${p.entry_long} 金叉入场，${p.atr_mult}×ATR(${p.atr_period}) 跟踪止损`
    case 'momentum':  return `近${p.period}日涨幅>${(p.buy_pct*100).toFixed(1)}%买入，跌幅>${(p.sell_pct*100).toFixed(1)}%卖出`
    case 'new_high':  return `突破${p.period}日新高买入，回撤${(p.exit_pct*100).toFixed(1)}%卖出`
    case 'volume_breakout': return `突破${p.price_period}日新高 + 量比≥${p.vol_ratio}买入，跌破${p.exit_period}日新低卖出`
    case 'vol_quiet_break': return `${p.quiet_period}日缩量整理(<${p.quiet_vol_ratio}×60日均量)后放量(>${p.break_vol_ratio}×)突破买入`
    case 'obv':       return `OBV 上穿其${p.period}日均线买入，下穿卖出`
    case 'swing':     return `波段：从近期高点回撤 ${(p.drawdown*100).toFixed(1)}% 买入，从低点反弹 ${(p.rebound*100).toFixed(1)}% 卖出`
    case 'grid':      return `网格交易：区间[${(p.lower_pct*100).toFixed(0)}%, ${(p.upper_pct*100).toFixed(0)}%]，分${p.grids}格`
    case 'dca':       return `每${p.interval_days}个交易日定投${p.amount_per_buy}元`
    case 'dca_smart': return `每${p.interval_days}日定投${p.base_amount}元，跌破${p.ma}日均线 5%/10% 时加倍 ${p.drop_5pct_extra}×/${p.drop_10pct_extra}×`
    case 'stop_loss': return `${p.entry_short}/${p.entry_long} 金叉入场，亏${Math.abs(p.stop_loss*100).toFixed(0)}%止损 / 盈${(p.take_profit*100).toFixed(0)}%止盈`
    case 'buy_hold':  return `买入并持有到回测结束`
    default: return ''
  }
})

// 网格预览数据：生成模拟价格 + 每格水平线
const gridPreview = computed(() => {
  if (activeType.value !== 'grid') return null
  const lo = params.value.lower_pct ?? -0.1
  const up = params.value.upper_pct ?? 0.1
  const n = params.value.grids ?? 10
  const lines: number[] = []
  for (let i = 0; i <= n; i++) lines.push(lo + (up - lo) * i / n)
  return { lo, up, n, lines }
})

const categoryColor: Record<string, string> = {
  '趋势': '#60a5fa', '震荡': '#fbbf24', '网格': '#22d3ee', '定投': '#4ade80', '基准': '#a78bfa',
  '动量': '#f472b6', '量价': '#fb923c', '风控': '#ef4444', 'A 股战法': '#f43f5e',
}

// ============ 保存为交易策略 ============
const saveDialog = ref(false)
const saveForm = ref({ name: '', description: '' })

function openSave() {
  // 默认用策略类型 + 关键参数生成名称建议
  const t = currentDef.value
  const p = params.value
  let suffix = ''
  if (activeType.value === 'ma_cross') suffix = ` ${p.short}/${p.long}`
  else if (activeType.value === 'rsi') suffix = ` ${p.period}`
  else if (activeType.value === 'grid') suffix = ` ±${(p.upper_pct*100).toFixed(0)}% ${p.grids}格`
  else if (activeType.value === 'turtle') suffix = ` ${p.in_period}/${p.out_period}`
  else if (activeType.value === 'dca') suffix = ` ${p.interval_days}日`
  saveForm.value = {
    name: t.name + suffix,
    description: humanDesc.value,
  }
  saveDialog.value = true
}

async function doSave() {
  if (!saveForm.value.name) { ElMessage.warning('请填写策略名'); return }
  if (!props.modelValue) { ElMessage.warning('策略未配置'); return }
  try {
    const r = await api.createTrading(saveForm.value.name, saveForm.value.description, props.modelValue)
    ElMessage.success('已保存到交易策略库')
    saveDialog.value = false
    emit('saved', r)
  } catch (e: any) {
    ElMessage.error(e.message || '保存失败')
  }
}

// 获取策略科普文档
function docOf(type: string) { return STRATEGY_DOCS[type] }

// === 通用参数面板：标签翻译 + Hint 取值 ===
const PARAM_LABELS: Record<string, string> = {
  period: '计算周期',
  fast: '快线 EMA', slow: '慢线 EMA', signal: '信号线',
  short: '短周期', long: '长周期',
  in_period: '入场周期', out_period: '出场周期',
  std: '标准差倍数 σ',
  oversold: '超卖阈值', overbought: '超买阈值',
  buy: '买入阈值', sell: '卖出阈值',
  drawdown: '买入回撤阈值（小数）', rebound: '卖出反弹阈值（小数）',
  lower_pct: '下边界（小数）', upper_pct: '上边界（小数）', grids: '网格数',
  interval_days: '定投间隔（交易日）', amount_per_buy: '每次金额（元）', base_amount: '基础金额（元）',
  drop_5pct_extra: '跌 5% 加倍系数', drop_10pct_extra: '跌 10% 加倍系数',
  ma: '基准均线', uptrend_period: '判断上涨回看周期',
  tolerance: '容差（小数）',
  periods: '均线周期组合',
  require_above_ma60: '要求收盘价在 60 均线之上',
  buy_pct: '买入阈值（小数）', sell_pct: '卖出阈值（小数）',
  exit_pct: '退出阈值（小数）',
  price_period: '价格回看周期', vol_ratio: '量比阈值', exit_period: '退出回看周期',
  quiet_period: '整理周期', quiet_vol_ratio: '缩量比', break_vol_ratio: '突破放量比',
  atr_period: 'ATR 周期', atr_mult: 'ATR 倍数',
  entry_short: '入场短均线', entry_long: '入场长均线',
  stop_loss: '止损阈值（小数）', take_profit: '止盈阈值（小数）',
  n: 'RSV 周期', m1: 'K 平滑系数', m2: 'D 平滑系数',
}

function paramLabel(key: string): string {
  return PARAM_LABELS[key] || key
}

function paramHint(key: string) {
  return currentDef.value?.paramHints?.[key]
}
</script>

<template>
  <div>
    <!-- 步骤 1：选策略类型（外部已用下拉控制时可隐藏） -->
    <div v-if="!hideCardGrid" style="margin-bottom: 16px;">
      <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 10px;">
        <span style="width: 18px; height: 18px; border-radius: 4px; background: var(--gradient-primary); color:#0a0e1a; display: inline-flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700;">1</span>
        <span style="font-weight: 600;">选择策略类型</span>
      </div>

      <div v-for="(list, cat) in grouped" :key="cat" style="margin-bottom: 10px;">
        <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 6px;">
          <span :style="{ width: '3px', height: '12px', background: categoryColor[cat], borderRadius: '2px' }"></span>
          <span class="muted" style="letter-spacing: 1px; font-size: 11px;">{{ cat.toUpperCase() }}</span>
        </div>
        <div style="display: grid; grid-template-columns: repeat(5, 1fr); gap: 8px;">
          <div v-for="s in list" :key="s.type"
               :class="['strat-card', { active: activeType === s.type }]"
               @click="selectType(s.type)">
            <div style="display: flex; align-items: center; gap: 6px;">
              <span style="font-size: 16px;">{{ s.icon }}</span>
              <span style="font-weight: 600; font-size: 13px;" :style="{ color: activeType === s.type ? s.color : 'var(--text-primary)' }">{{ s.name }}</span>
              <!-- ? 图标单独触发 popover；卡片其余区域纯点击切换，无 popover 干扰 -->
              <el-popover placement="top" :width="360" trigger="hover"
                          :hide-after="0" :show-after="500"
                          popper-class="strat-doc-popper">
                <template #reference>
                  <span class="strat-help-btn" @click.stop>?</span>
                </template>
                <div v-if="docOf(s.type)" class="strategy-doc">
                  <div class="doc-title">
                    <span style="font-size: 18px;">{{ s.icon }}</span>
                    <span>{{ docOf(s.type)!.title }}</span>
                  </div>
                  <div class="doc-section">
                    <span class="doc-label">📐 原理</span>
                    <div class="doc-text">{{ docOf(s.type)!.principle }}</div>
                  </div>
                  <div class="doc-section">
                    <span class="doc-label">🎯 适用场景</span>
                    <div class="doc-text">{{ docOf(s.type)!.scenario }}</div>
                  </div>
                  <div class="doc-section">
                    <span class="doc-label">⚙️ 参数</span>
                    <ul class="doc-list">
                      <li v-for="p in docOf(s.type)!.params" :key="p">{{ p }}</li>
                    </ul>
              </div>

              <div style="display: flex; gap: 12px; margin-top: 8px;">
                <div style="flex: 1;">
                  <div class="doc-label" style="color: var(--color-up);">✅ 优点</div>
                  <ul class="doc-list">
                    <li v-for="p in docOf(s.type)!.pros" :key="p">{{ p }}</li>
                  </ul>
                </div>
                <div style="flex: 1;">
                  <div class="doc-label" style="color: var(--color-down);">⚠️ 缺点</div>
                  <ul class="doc-list">
                    <li v-for="p in docOf(s.type)!.cons" :key="p">{{ p }}</li>
                  </ul>
                </div>
              </div>

              <div v-if="docOf(s.type)!.classic" class="doc-classic">
                💡 {{ docOf(s.type)!.classic }}
              </div>
                </div>
              </el-popover>
            </div>
            <div class="muted" style="font-size: 11px; margin-top: 4px; line-height: 1.4;">{{ s.brief }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 步骤 2：参数配置 -->
    <div class="tech-card" style="padding: 16px; background: var(--bg-elev-2);">
      <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 12px;">
        <span style="width: 18px; height: 18px; border-radius: 4px; background: var(--gradient-primary); color:#0a0e1a; display: inline-flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700;">2</span>
        <span style="font-weight: 600;">参数配置</span>
        <el-tag size="small" type="info" style="margin-left: auto;">{{ currentDef.icon }} {{ currentDef.name }}</el-tag>
      </div>

      <!-- 双均线 -->
      <div v-if="activeType === 'ma_cross'" class="param-grid">
        <div class="param-row">
          <label>短周期 <span class="num text-primary">{{ params.short }}</span> 日</label>
          <el-slider v-model="params.short" :min="2" :max="60" :marks="{2:'2',5:'5',10:'10',20:'20',60:'60'}" />
        </div>
        <div class="param-row">
          <label>长周期 <span class="num text-primary">{{ params.long }}</span> 日</label>
          <el-slider v-model="params.long" :min="5" :max="250" :marks="{5:'5',20:'20',60:'60',120:'120',250:'250'}" />
        </div>
      </div>

      <!-- RSI -->
      <div v-else-if="activeType === 'rsi'" class="param-grid">
        <div class="param-row">
          <label>RSI 周期 <span class="num text-primary">{{ params.period }}</span></label>
          <el-slider v-model="params.period" :min="2" :max="50" :marks="{6:'6',14:'14',21:'21',50:'50'}" />
        </div>
        <div class="param-row">
          <label>超卖阈值 <span class="num text-up">{{ params.oversold }}</span></label>
          <el-slider v-model="params.oversold" :min="0" :max="100" :marks="{20:'20',30:'30',40:'40'}" />
        </div>
        <div class="param-row">
          <label>超买阈值 <span class="num text-down">{{ params.overbought }}</span></label>
          <el-slider v-model="params.overbought" :min="0" :max="100" :marks="{60:'60',70:'70',80:'80'}" />
        </div>
      </div>

      <!-- MACD -->
      <div v-else-if="activeType === 'macd'" class="param-grid">
        <div class="param-row">
          <label>快线 EMA <span class="num text-primary">{{ params.fast }}</span></label>
          <el-slider v-model="params.fast" :min="3" :max="30" />
        </div>
        <div class="param-row">
          <label>慢线 EMA <span class="num text-primary">{{ params.slow }}</span></label>
          <el-slider v-model="params.slow" :min="10" :max="60" />
        </div>
        <div class="param-row">
          <label>信号线 <span class="num text-primary">{{ params.signal }}</span></label>
          <el-slider v-model="params.signal" :min="2" :max="20" />
        </div>
      </div>

      <!-- 布林带 -->
      <div v-else-if="activeType === 'boll'" class="param-grid">
        <div class="param-row">
          <label>周期 <span class="num text-primary">{{ params.period }}</span> 日</label>
          <el-slider v-model="params.period" :min="5" :max="60" :marks="{10:'10',20:'20',30:'30'}" />
        </div>
        <div class="param-row">
          <label>标准差倍数 <span class="num text-primary">{{ params.std }}</span> σ</label>
          <el-slider v-model="params.std" :min="1" :max="3" :step="0.1" :marks="{1.5:'1.5',2:'2',2.5:'2.5'}" />
        </div>
      </div>

      <!-- 突破 -->
      <div v-else-if="activeType === 'breakout'" class="param-grid">
        <div class="param-row">
          <label>突破周期 <span class="num text-primary">{{ params.period }}</span> 日</label>
          <el-slider v-model="params.period" :min="5" :max="120" :marks="{10:'10',20:'20',60:'60',120:'120'}" />
        </div>
      </div>

      <!-- 海龟 -->
      <div v-else-if="activeType === 'turtle'" class="param-grid">
        <div class="param-row">
          <label>入场周期（突破 N 日高）<span class="num text-up">{{ params.in_period }}</span></label>
          <el-slider v-model="params.in_period" :min="5" :max="60" :marks="{10:'10',20:'20',55:'55'}" />
        </div>
        <div class="param-row">
          <label>出场周期（跌破 N 日低）<span class="num text-down">{{ params.out_period }}</span></label>
          <el-slider v-model="params.out_period" :min="3" :max="40" :marks="{5:'5',10:'10',20:'20'}" />
        </div>
      </div>

      <!-- 波段 -->
      <div v-else-if="activeType === 'swing'" class="param-grid">
        <div class="param-row">
          <label>买入回撤阈值 <span class="num text-up">{{ (params.drawdown * 100).toFixed(1) }}%</span></label>
          <el-slider v-model="params.drawdown" :min="0.02" :max="0.30" :step="0.01" />
        </div>
        <div class="param-row">
          <label>卖出反弹阈值 <span class="num text-down">{{ (params.rebound * 100).toFixed(1) }}%</span></label>
          <el-slider v-model="params.rebound" :min="0.02" :max="0.20" :step="0.01" />
        </div>
      </div>

      <!-- 网格 -->
      <div v-else-if="activeType === 'grid'">
        <div class="param-grid">
          <div class="param-row">
            <label>下边界 <span class="num text-down">{{ (params.lower_pct * 100).toFixed(0) }}%</span></label>
            <el-slider v-model="params.lower_pct" :min="-0.5" :max="-0.02" :step="0.01" />
          </div>
          <div class="param-row">
            <label>上边界 <span class="num text-up">+{{ (params.upper_pct * 100).toFixed(0) }}%</span></label>
            <el-slider v-model="params.upper_pct" :min="0.02" :max="0.5" :step="0.01" />
          </div>
          <div class="param-row">
            <label>网格数 <span class="num text-primary">{{ params.grids }}</span> 格</label>
            <el-slider v-model="params.grids" :min="3" :max="50" :marks="{5:'5',10:'10',20:'20',50:'50'}" />
          </div>
        </div>
        <!-- 网格可视化 -->
        <div v-if="gridPreview" class="grid-preview" style="margin-top: 14px;">
          <div class="muted" style="font-size: 11px; margin-bottom: 6px;">📐 网格预览（基准 = 起始价 100%）</div>
          <div style="position: relative; height: 140px; background: var(--bg-elev-3); border-radius: 6px; padding: 0 12px;">
            <div v-for="(line, i) in gridPreview.lines" :key="i"
                 :style="{
                   position: 'absolute',
                   left: '12px', right: '12px',
                   bottom: ((line - gridPreview.lo) / (gridPreview.up - gridPreview.lo) * 130 + 5) + 'px',
                   height: '1px',
                   background: line === 0 ? 'var(--color-primary)' : 'var(--border-strong)',
                   opacity: line === 0 ? 1 : 0.5,
                 }">
              <span :style="{
                position: 'absolute', right: '0', top: '-9px',
                fontSize: '10px',
                color: line === 0 ? 'var(--color-primary)' : 'var(--text-muted)',
                fontFamily: 'var(--font-mono)',
              }">{{ (line * 100).toFixed(1) }}%</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 定投 -->
      <div v-else-if="activeType === 'dca'" class="param-grid">
        <div class="param-row">
          <label>定投间隔 <span class="num text-primary">{{ params.interval_days }}</span> 个交易日（≈ {{ Math.round(params.interval_days / 5) }} 周）</label>
          <el-slider v-model="params.interval_days" :min="1" :max="60" :marks="{5:'1周',20:'1月',60:'3月'}" />
        </div>
        <div class="param-row">
          <label>每次金额 <span class="num text-primary">¥{{ params.amount_per_buy }}</span></label>
          <el-input-number v-model="params.amount_per_buy" :min="100" :step="100" controls-position="right" style="width: 200px;" />
        </div>
      </div>

      <!-- 买入持有 -->
      <div v-else-if="activeType === 'buy_hold'" style="padding: 24px; text-align: center;">
        <div style="font-size: 32px;">🏛</div>
        <div class="muted" style="margin-top: 8px;">买入持有策略无参数配置</div>
        <div style="margin-top: 4px; font-size: 12px;">回测起始日按等权配置全仓买入，持有到结束</div>
      </div>

      <!-- 通用参数面板（兜底）：用于扩展类型 KDJ / CCI / W%R / 量价 / 动量 / 风控 / 智能定投等 -->
      <div v-else class="param-grid">
        <div v-for="(v, k) in params" :key="String(k)" class="param-row">
          <label>
            {{ paramLabel(String(k)) }}
            <span class="num text-primary">
              <template v-if="Array.isArray(v)">[{{ v.join(', ') }}]</template>
              <template v-else-if="typeof v === 'boolean'">{{ v ? '是' : '否' }}</template>
              <template v-else>{{ v }}</template>
            </span>
            <span v-if="paramHint(String(k))?.suffix" class="muted" style="font-size: 11px;">
              {{ paramHint(String(k))?.suffix }}
            </span>
          </label>

          <!-- 数组：直接 input 编辑 -->
          <el-input v-if="Array.isArray(v)"
                    :model-value="(v as any[]).join(',')"
                    @change="(s) => params[k] = String(s).split(',').map(x => Number(x.trim())).filter(n => !isNaN(n))"
                    placeholder="逗号分隔，如 5,10,20,60" size="small" />
          <!-- 布尔：开关 -->
          <el-switch v-else-if="typeof v === 'boolean'" v-model="params[k]" />
          <!-- 数字 + 0~1 浮点 → slider -->
          <el-slider v-else-if="typeof v === 'number' && Math.abs(v) <= 1 && !Number.isInteger(v)"
                     v-model="params[k]"
                     :min="paramHint(String(k))?.min ?? -1"
                     :max="paramHint(String(k))?.max ?? 1"
                     :step="paramHint(String(k))?.step ?? 0.01" />
          <!-- 数字整数 → slider -->
          <el-slider v-else-if="typeof v === 'number'"
                     v-model="params[k]"
                     :min="paramHint(String(k))?.min ?? 1"
                     :max="paramHint(String(k))?.max ?? Math.max(Number(v) * 4, 100)"
                     :step="paramHint(String(k))?.step ?? 1" />
          <!-- 兜底字符串 -->
          <el-input v-else v-model="params[k]" size="small" />
        </div>
      </div>
    </div>

    <!-- 步骤 3：实时预览 -->
    <div class="tech-card" style="padding: 14px; margin-top: 14px; background: linear-gradient(135deg, rgba(96,165,250,0.06) 0%, rgba(167,139,250,0.04) 100%); border-color: rgba(96,165,250,0.2);">
      <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 10px;">
        <span style="width: 18px; height: 18px; border-radius: 4px; background: var(--gradient-primary); color:#0a0e1a; display: inline-flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700;">3</span>
        <span style="font-weight: 600;">策略预览</span>
        <el-button v-if="showSave" size="small" type="primary" style="margin-left: auto;" @click="openSave">
          💾 保存为交易策略
        </el-button>
      </div>

      <div style="background: var(--bg-elev-2); border-radius: 6px; padding: 10px 12px; border-left: 3px solid var(--color-primary);">
        <div style="font-size: 13px;">📝 {{ humanDesc }}</div>
      </div>

      <div style="margin-top: 10px;">
        <div class="muted" style="font-size: 11px; margin-bottom: 4px;">JSON：</div>
        <pre style="background: var(--bg-elev-3); padding: 10px 12px; border-radius: 6px; font-size: 11px; color: var(--text-secondary); margin: 0; overflow-x: auto;"><code>{{ JSON.stringify({ type: activeType, params: params }, null, 2) }}</code></pre>
      </div>
    </div>

    <!-- 保存对话框 -->
    <el-dialog v-model="saveDialog" title="💾 保存为交易策略" width="480px">
      <el-form label-width="70px">
        <el-form-item label="策略名">
          <el-input v-model="saveForm.name" placeholder="如：双均线 5/20" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="saveForm.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <div class="muted" style="font-size: 11px;">
        💡 保存后可在「策略组合」页绑定到 Pipeline 重复使用
      </div>
      <template #footer>
        <el-button @click="saveDialog = false">取消</el-button>
        <el-button type="primary" @click="doSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.strat-card {
  background: var(--bg-elev-2);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
  cursor: pointer;
  transition: all 0.15s;
}
.strat-card:hover {
  border-color: var(--border-strong);
  background: var(--bg-elev-3);
  transform: translateY(-1px);
}
.strat-card.active {
  background: rgba(96,165,250,0.10);
  border-color: var(--color-primary);
  box-shadow: 0 0 0 1px var(--color-primary), 0 0 12px rgba(96,165,250,0.25);
}
.strat-help-btn {
  margin-left: auto;
  font-size: 11px;
  color: var(--text-muted);
  border: 1px solid var(--border);
  border-radius: 50%;
  width: 16px;
  height: 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: help;
  flex-shrink: 0;
  transition: all 0.15s;
}
.strat-help-btn:hover {
  color: var(--color-primary);
  border-color: var(--color-primary);
  background: rgba(96,165,250,0.12);
}
.param-grid { display: flex; flex-direction: column; gap: 18px; }
.param-row label {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 8px;
}
:deep(.el-slider__runway) { background: var(--bg-elev-3) !important; }
:deep(.el-slider__bar) { background: var(--gradient-primary) !important; }
:deep(.el-slider__button) { border-color: var(--color-primary) !important; }
:deep(.el-slider__marks-text) { color: var(--text-muted) !important; font-size: 10px; }
</style>
<style>
/* 全局：popover 内容样式（不能用 scoped，因为 popover 渲染在 body）*/
.strategy-doc { font-size: 12px; line-height: 1.6; color: #e6ecff; }
.strategy-doc .doc-title {
  display: flex; align-items: center; gap: 8px;
  font-size: 14px; font-weight: 600;
  padding-bottom: 8px; margin-bottom: 8px;
  border-bottom: 1px solid var(--border);
}
.strategy-doc .doc-section { margin-top: 8px; }
.strategy-doc .doc-label {
  display: inline-block; font-size: 11px; color: var(--color-primary);
  font-weight: 600; margin-bottom: 4px; letter-spacing: 0.5px;
}
.strategy-doc .doc-text { color: #c5cce0; }
.strategy-doc .doc-list { margin: 4px 0 0 0; padding-left: 16px; }
.strategy-doc .doc-list li { color: #c5cce0; margin: 2px 0; }
.strategy-doc .doc-classic {
  margin-top: 10px;
  padding: 8px 10px;
  background: rgba(96,165,250,0.08);
  border-left: 2px solid var(--color-primary);
  border-radius: 4px;
  font-size: 11px;
  color: var(--text-secondary);
}
.el-popper.is-light.strategy-popover {
  background: var(--bg-elev-2);
  border: 1px solid var(--border-strong);
  color: #e6ecff;
}
</style>
