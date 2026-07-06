<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, DailyBar, StockDetail } from '@/api'
import { ElMessage } from 'element-plus'
import KLineChart from '@/components/KLineChart.vue'

const route = useRoute()
const router = useRouter()
const tsCode = computed(() => String(route.params.ts_code || ''))

const bars = ref<DailyBar[]>([])
const loading = ref(false)
const period = ref<'3M' | '6M' | '1Y' | '2Y' | 'ALL'>('1Y')
const showVolume = ref(true)
const showMA = ref(true)
const adjType = ref<'qfq' | 'hfq' | 'none'>('qfq')
const stockMeta = ref<StockDetail | null>(null)
const syncing = ref(false)

async function loadMeta() {
  try {
    stockMeta.value = await api.stockDetail(tsCode.value)
  } catch (e) {
    // 兜底：从 pools 拿名字
    const pools = await api.pools()
    for (const p of pools) {
      const it = p.items.find(x => x.ts_code === tsCode.value)
      if (it) {
        stockMeta.value = {
          ts_code: it.ts_code, name: it.name, market: it.market,
          pool: p.code, industry: it.industry,
        } as StockDetail
        return
      }
    }
  }
}

function periodToDates(p: typeof period.value): [string, string] {
  const now = new Date()
  const end = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}`
  const start = new Date(now)
  if (p === '3M') start.setMonth(start.getMonth() - 3)
  else if (p === '6M') start.setMonth(start.getMonth() - 6)
  else if (p === '1Y') start.setFullYear(start.getFullYear() - 1)
  else if (p === '2Y') start.setFullYear(start.getFullYear() - 2)
  else start.setFullYear(2010)
  const s = `${start.getFullYear()}${String(start.getMonth() + 1).padStart(2, '0')}${String(start.getDate()).padStart(2, '0')}`
  return [s, end]
}

async function loadBars() {
  if (!tsCode.value) return
  loading.value = true
  try {
    const [s, e] = periodToDates(period.value)
    bars.value = await api.bars(tsCode.value, s, e, adjType.value)
  } catch (err: any) {
    ElMessage.error(err.message)
  } finally {
    loading.value = false
  }
}

async function syncOne() {
  syncing.value = true
  try {
    const [s, e] = periodToDates(period.value)
    const r = await api.sync({ ts_codes: [tsCode.value], start_date: s, end_date: e })
    ElMessage.success(`同步完成`)
    await loadBars()
  } catch (err: any) {
    ElMessage.error(err.message)
  } finally {
    syncing.value = false
  }
}

onMounted(async () => {
  await loadMeta()
  await loadBars()
})

watch(period, loadBars)
watch(adjType, loadBars)
watch(() => route.params.ts_code, async () => {
  await loadMeta()
  await loadBars()
})

const stats = computed(() => {
  if (!bars.value.length) return null
  const last = bars.value[bars.value.length - 1]
  const first = bars.value[0]
  const totalRet = (last.close / first.close - 1) * 100
  const high = Math.max(...bars.value.map(b => b.high))
  const low = Math.min(...bars.value.map(b => b.low))
  const avgVol = bars.value.reduce((a, b) => a + (b.vol || 0), 0) / bars.value.length
  // 区间最大回撤
  let peak = first.close
  let mdd = 0
  for (const b of bars.value) {
    if (b.close > peak) peak = b.close
    const dd = (b.close / peak - 1) * 100
    if (dd < mdd) mdd = dd
  }
  return {
    last: last.close,
    pct_today: last.pct_chg ?? ((last.close / last.pre_close - 1) * 100),
    high, low, totalRet, mdd, avgVol,
    days: bars.value.length,
    range: `${first.trade_date.slice(0,10)} ~ ${last.trade_date.slice(0,10)}`,
  }
})

const periods = ['3M', '6M', '1Y', '2Y', 'ALL'] as const
</script>

<template>
  <div class="page">
    <!-- 头部 -->
    <div class="tech-card" style="padding: 20px;">
      <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 16px;">
        <div>
          <div style="display: flex; align-items: center; gap: 12px;">
            <el-button text @click="router.back()" style="padding: 4px 8px;">
              <el-icon><ArrowLeft /></el-icon>
            </el-button>
            <div>
              <div style="font-size: 22px; font-weight: 700; color: var(--text-primary);">
                {{ stockMeta?.name || tsCode }}
                <span class="num" style="font-size: 13px; color: var(--text-secondary); margin-left: 8px;">{{ tsCode }}</span>
              </div>
              <div style="display: flex; gap: 8px; margin-top: 6px; flex-wrap: wrap;">
                <el-tag size="small">{{ stockMeta?.market === 'HK' ? '🇭🇰 港股' : '🇨🇳 A股' }}</el-tag>
                <el-tag size="small" type="info" v-if="stockMeta?.industry">🏭 {{ stockMeta.industry }}</el-tag>
                <el-tag size="small" type="warning" v-if="stockMeta?.market_type">{{ stockMeta.market_type }}</el-tag>
                <el-tag size="small" v-if="stockMeta?.area">📍 {{ stockMeta.area }}</el-tag>
                <el-tag size="small" type="danger" v-if="stockMeta?.is_delisted">已退市{{ stockMeta?.delist_date ? ' '+stockMeta.delist_date : '' }}</el-tag>
              </div>
            </div>
          </div>
        </div>

        <div v-if="stats" style="display: flex; gap: 16px; align-items: center; flex-wrap: wrap;">
          <div style="text-align: right;">
            <div class="num" :style="{ fontSize: '32px', fontWeight: 600, color: stats.pct_today >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
              {{ stats.last.toFixed(3) }}
            </div>
            <div :style="{ color: stats.pct_today >= 0 ? 'var(--color-up)' : 'var(--color-down)', fontSize: 13 }">
              {{ stats.pct_today >= 0 ? '+' : '' }}{{ stats.pct_today?.toFixed(2) }}%
            </div>
          </div>
          <el-button :loading="syncing" @click="syncOne">⟳ 重新同步</el-button>
        </div>
      </div>

      <!-- 区间统计 -->
      <el-row :gutter="12" style="margin-top: 16px;" v-if="stats">
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">区间收益</div>
            <div class="value" :style="{ color: stats.totalRet >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
              {{ stats.totalRet >= 0 ? '+' : '' }}{{ stats.totalRet.toFixed(2) }}%
            </div>
          </div>
        </el-col>
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">区间最高</div>
            <div class="value">{{ stats.high.toFixed(3) }}</div>
          </div>
        </el-col>
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">区间最低</div>
            <div class="value">{{ stats.low.toFixed(3) }}</div>
          </div>
        </el-col>
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">最大回撤</div>
            <div class="value text-down">{{ stats.mdd.toFixed(2) }}%</div>
          </div>
        </el-col>
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">日均成交量</div>
            <div class="value">{{ (stats.avgVol / 10000).toFixed(0) }}<span class="muted" style="font-size:13px;"> 万</span></div>
          </div>
        </el-col>
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">数据天数</div>
            <div class="value">{{ stats.days }}</div>
            <div class="sub">{{ stats.range }}</div>
          </div>
        </el-col>
      </el-row>
    </div>

    <!-- 公司档案 -->
    <div class="tech-card" style="margin-top: 16px; padding: 16px;" v-if="stockMeta">
      <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 12px;">
        <span style="font-size: 13px; font-weight: 600;">📑 公司档案</span>
        <span style="font-size: 11px; color: var(--text-secondary);">来自离线数据股票列表（含全称/英文名/拼音/上市日/实控人）</span>
      </div>
      <el-descriptions :column="3" size="small" border>
        <el-descriptions-item label="股票全称">{{ stockMeta.fullname || '—' }}</el-descriptions-item>
        <el-descriptions-item label="英文全称">{{ stockMeta.enname || '—' }}</el-descriptions-item>
        <el-descriptions-item label="拼音缩写">{{ stockMeta.pinyin || '—' }}</el-descriptions-item>
        <el-descriptions-item label="所属行业">{{ stockMeta.industry || '—' }}</el-descriptions-item>
        <el-descriptions-item label="地域">{{ stockMeta.area || '—' }}</el-descriptions-item>
        <el-descriptions-item label="市场类型">{{ stockMeta.market_type || '—' }}</el-descriptions-item>
        <el-descriptions-item label="交易所">{{ stockMeta.exchange || '—' }}</el-descriptions-item>
        <el-descriptions-item label="上市日期">{{ stockMeta.list_date || '—' }}</el-descriptions-item>
        <el-descriptions-item label="上市状态">{{ stockMeta.is_delisted ? '已退市 ' + (stockMeta.delist_date || '') : (stockMeta.list_status || 'L 上市') }}</el-descriptions-item>
        <el-descriptions-item label="实控人" :span="2">{{ stockMeta.actual_controller || '—' }}</el-descriptions-item>
        <el-descriptions-item label="实控人性质">{{ stockMeta.controller_type || '—' }}</el-descriptions-item>
      </el-descriptions>
    </div>

    <!-- K 线 -->
    <div class="tech-card" style="margin-top: 16px; padding: 0;">
      <div style="display: flex; align-items: center; padding: 12px 16px; border-bottom: 1px solid var(--border); flex-wrap: wrap; gap: 8px;">
        <span style="font-size: 13px; font-weight: 600;">📈 K 线</span>
        <el-radio-group v-model="adjType" size="small" style="margin-left: 8px;">
          <el-radio-button value="qfq">前复权</el-radio-button>
          <el-radio-button value="hfq">后复权</el-radio-button>
          <el-radio-button value="none">不复权</el-radio-button>
        </el-radio-group>
        <div style="margin-left: 16px; display: flex; gap: 6px;">
          <span v-for="p in periods" :key="p"
                :class="['chip', { active: period === p }]"
                @click="period = p">{{ p }}</span>
        </div>
        <div style="margin-left: auto; display: flex; gap: 6px;">
          <span :class="['chip', { active: showMA }]" @click="showMA = !showMA">MA</span>
          <span :class="['chip', { active: showVolume }]" @click="showVolume = !showVolume">VOL</span>
        </div>
      </div>
      <div v-loading="loading" style="padding: 4px;">
        <KLineChart :bars="bars" :show-volume="showVolume" :show-ma="showMA" height="480px" />
      </div>
    </div>

    <!-- 最近行情 -->
    <div class="tech-card" style="margin-top: 16px; padding: 0;" v-if="bars.length">
      <div style="padding: 12px 16px; border-bottom: 1px solid var(--border); font-size: 13px; font-weight: 600;">
        📋 最近 30 个交易日
      </div>
      <el-table :data="bars.slice(-30).reverse()" size="small" stripe>
        <el-table-column prop="trade_date" label="日期" width="110">
          <template #default="{row}">
            <span class="num">{{ row.trade_date.slice(0,10) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="open" label="开盘"><template #default="{row}"><span class="num">{{ row.open?.toFixed(3) }}</span></template></el-table-column>
        <el-table-column prop="high" label="最高"><template #default="{row}"><span class="num">{{ row.high?.toFixed(3) }}</span></template></el-table-column>
        <el-table-column prop="low" label="最低"><template #default="{row}"><span class="num">{{ row.low?.toFixed(3) }}</span></template></el-table-column>
        <el-table-column label="收盘">
          <template #default="{row}">
            <span class="num" :style="{ color: row.close >= row.open ? 'var(--color-up)' : 'var(--color-down)' }">
              {{ row.close?.toFixed(3) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="涨跌幅%">
          <template #default="{row}">
            <span class="num" :style="{ color: (row.pct_chg ?? 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
              {{ (row.pct_chg ?? 0) >= 0 ? '+' : '' }}{{ row.pct_chg?.toFixed(2) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="振幅%">
          <template #default="{row}"><span class="num">{{ row.amplitude?.toFixed(2) ?? '-' }}</span></template>
        </el-table-column>
        <el-table-column label="换手率%">
          <template #default="{row}"><span class="num">{{ row.turnover_rate?.toFixed(2) ?? '-' }}</span></template>
        </el-table-column>
        <el-table-column label="成交量">
          <template #default="{row}"><span class="num">{{ row.vol ? (row.vol / 10000).toFixed(0) + '万' : '-' }}</span></template>
        </el-table-column>
        <el-table-column label="成交额">
          <template #default="{row}"><span class="num">{{ row.amount ? (row.amount / 100000000).toFixed(2) + '亿' : '-' }}</span></template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>
