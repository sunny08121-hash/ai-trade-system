<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api, DailyBar, PoolInfo, StockItem } from '@/api'
import { ElMessage, ElMessageBox } from 'element-plus'
import KLineChart from '@/components/KLineChart.vue'

const router = useRouter()

const pools = ref<PoolInfo[]>([])
const activePool = ref<string>('')
const items = computed<StockItem[]>(() => pools.value.find(p => p.code === activePool.value)?.items || [])
const selected = ref<string>('')
const bars = ref<DailyBar[]>([])
const dateRange = ref<[string, string] | null>(null)
const syncing = ref(false)
const loading = ref(false)
const search = ref('')

// V0.5: 全市场远程搜索结果（输入 ≥1 字时叠加）
const remoteResults = ref<StockItem[]>([])
const remoteLoading = ref(false)
let remoteTimer: any = null

watch(search, (kw) => {
  // 如果输入了任何文字，触发后端全市场搜索（防抖 300ms）
  if (remoteTimer) clearTimeout(remoteTimer)
  if (!kw || !kw.trim()) {
    remoteResults.value = []
    return
  }
  remoteTimer = setTimeout(async () => {
    remoteLoading.value = true
    try {
      const r = await api.stockList({ keyword: kw.trim(), page: 1, page_size: 80 })
      remoteResults.value = r.items as any
    } finally {
      remoteLoading.value = false
    }
  }, 300)
})

const filteredItems = computed<StockItem[]>(() => {
  const kw = search.value.trim().toLowerCase()
  if (!kw) return items.value
  // 内置池本地过滤
  const local = items.value.filter(it =>
    it.ts_code.toLowerCase().includes(kw) ||
    it.name.toLowerCase().includes(kw)
  )
  // 远程结果，去重
  const localCodes = new Set(local.map(x => x.ts_code))
  const remote = remoteResults.value.filter(x => !localCodes.has(x.ts_code))
  return [...local, ...remote]
})

// 把 pools 按 category 分组（让下拉清晰）
const poolGroups = computed(() => {
  const groupOrder = [
    { key: 'broad',    label: '🌐 全市场 / 宽基' },
    { key: 'stock',    label: '📊 头部个股' },
    { key: 'etf',      label: '💼 ETF' },
    { key: 'industry', label: '🏭 行业（动态）' },
    { key: 'board',    label: '📋 板块（动态）' },
  ]
  const out: { label: string; items: PoolInfo[] }[] = []
  for (const g of groupOrder) {
    const items = pools.value.filter(p => p.category === g.key)
    if (items.length) out.push({ label: g.label, items })
  }
  // 兜底：未归类的
  const known = new Set(groupOrder.map(g => g.key))
  const others = pools.value.filter(p => !known.has(p.category))
  if (others.length) out.push({ label: '其他', items: others })
  return out
})

onMounted(async () => {
  pools.value = await api.pools()
  if (pools.value.length) activePool.value = pools.value[0].code
  // 默认 1 年区间
  const now = new Date()
  const start = new Date(now); start.setFullYear(start.getFullYear() - 1)
  const fmt = (d: Date) => `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}`
  dateRange.value = [fmt(start), fmt(now)]
})

watch(filteredItems, (it) => {
  if (it.length && !it.find(x => x.ts_code === selected.value)) selected.value = it[0].ts_code
})
watch(selected, () => loadBars())

async function loadBars() {
  if (!selected.value) return
  loading.value = true
  try {
    const [s, e] = dateRange.value || [undefined as any, undefined as any]
    bars.value = await api.bars(selected.value, s, e)
  } catch (err: any) {
    ElMessage.error(err.message)
  } finally {
    loading.value = false
  }
}

async function doSync(scope: 'pool' | 'one') {
  if (scope === 'pool') {
    try {
      await ElMessageBox.confirm(`将同步整个池「${pools.value.find(p => p.code === activePool.value)?.name}」（${items.value.length} 只），可能耗时数十秒，是否继续？`, '确认同步', { type: 'info' })
    } catch { return }
  }
  syncing.value = true
  try {
    const body: any = {}
    const [s, e] = dateRange.value || [undefined as any, undefined as any]
    body.start_date = s
    body.end_date = e
    if (scope === 'pool') body.pool = activePool.value
    else body.ts_codes = [selected.value]
    const r = await api.sync(body)
    ElMessage.success(`成功 ${r.success_codes}/${r.total_codes}` + (r.failed_codes ? `，失败 ${r.failed_codes}` : ''))
    if (scope === 'one') await loadBars()
  } catch (err: any) {
    ElMessage.error(err.message)
  } finally {
    syncing.value = false
  }
}

function gotoDetail(ts_code: string) {
  router.push(`/stock/${encodeURIComponent(ts_code)}`)
}

const currentItem = computed(() => items.value.find(x => x.ts_code === selected.value))
</script>

<template>
  <div class="page">
    <el-row :gutter="16">
      <!-- 左侧：池 + 列表 -->
      <el-col :span="6">
        <div class="tech-card" style="padding: 12px;">
          <div style="display: flex; align-items: center; gap: 8px;">
            <el-icon style="color: var(--color-primary);"><Coin /></el-icon>
            <span style="font-weight: 600;">股票池</span>
          </div>
          <el-select v-model="activePool" style="width: 100%; margin-top: 10px;" filterable>
            <el-option-group v-for="grp in poolGroups" :key="grp.label" :label="grp.label">
              <el-option v-for="p in grp.items" :key="p.code"
                         :label="`${p.name} (${p.count})`" :value="p.code" />
            </el-option-group>
          </el-select>

          <el-input v-model="search" placeholder="🔍 代码 / 名称 / 拼音（全市场 6000+）"
                    style="margin-top: 10px;" clearable :loading="remoteLoading" />

          <div v-if="search.trim() && remoteResults.length" class="muted" style="font-size: 11px; margin-top: 6px;">
            🌐 全市场命中 {{ remoteResults.length }} 只 · 共显示 {{ filteredItems.length }}
          </div>

          <div style="margin-top: 10px; max-height: calc(100vh - 280px); overflow-y: auto;">
            <div v-for="it in filteredItems" :key="it.ts_code"
                 :class="['stock-row', { active: it.ts_code === selected }]"
                 @click="selected = it.ts_code">
              <div style="display: flex; justify-content: space-between; align-items: center;">
                <div>
                  <div style="font-size: 12px; font-weight: 500;">{{ it.name }}</div>
                  <div class="muted num" style="font-size: 10px;">{{ it.ts_code }}</div>
                </div>
                <span class="chip" style="font-size: 9px;">{{ it.industry || it.market }}</span>
              </div>
            </div>
            <div v-if="!filteredItems.length" class="muted" style="text-align: center; padding: 20px;">
              {{ search.trim() ? '搜索中...' : '无匹配标的' }}
            </div>
          </div>
        </div>
      </el-col>

      <!-- 右侧：K 线 + 操作 -->
      <el-col :span="18">
        <div class="tech-card" style="padding: 16px;">
          <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;">
            <div>
              <div style="font-size: 16px; font-weight: 600;">
                {{ currentItem?.name || '-' }}
                <span class="num muted" style="margin-left: 8px; font-size: 12px;">{{ selected || '-' }}</span>
              </div>
              <div class="muted" style="font-size: 12px; margin-top: 4px;" v-if="currentItem">
                {{ currentItem.market === 'HK' ? '🇭🇰 港股' : '🇨🇳 A股' }} · {{ currentItem.industry || '-' }}
              </div>
            </div>

            <div style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap;">
              <el-date-picker v-model="dateRange" type="daterange"
                              start-placeholder="起" end-placeholder="止"
                              value-format="YYYYMMDD" size="default" />
              <el-button :loading="loading" @click="loadBars">加载</el-button>
              <el-button :loading="syncing" @click="doSync('one')">⟳ 同步当前</el-button>
              <el-button @click="gotoDetail(selected)" v-if="selected">详情 →</el-button>
            </div>
          </div>

          <div v-loading="loading" style="margin-top: 12px;">
            <KLineChart :bars="bars" height="450px" />
          </div>
        </div>

        <!-- 最近 20 条 -->
        <div class="tech-card" style="margin-top: 16px; padding: 0;" v-if="bars.length">
          <div style="padding: 12px 16px; border-bottom: 1px solid var(--border); font-size: 13px; font-weight: 600;">
            📋 最近 20 个交易日
          </div>
          <el-table :data="bars.slice(-20).reverse()" size="small" stripe>
            <el-table-column prop="trade_date" label="日期" width="110">
              <template #default="{row}"><span class="num">{{ row.trade_date.slice(0,10) }}</span></template>
            </el-table-column>
            <el-table-column label="开"><template #default="{row}"><span class="num">{{ row.open?.toFixed(3) }}</span></template></el-table-column>
            <el-table-column label="高"><template #default="{row}"><span class="num">{{ row.high?.toFixed(3) }}</span></template></el-table-column>
            <el-table-column label="低"><template #default="{row}"><span class="num">{{ row.low?.toFixed(3) }}</span></template></el-table-column>
            <el-table-column label="收">
              <template #default="{row}">
                <span class="num" :style="{ color: row.close >= row.open ? 'var(--color-up)' : 'var(--color-down)' }">{{ row.close?.toFixed(3) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="涨跌幅">
              <template #default="{row}">
                <span class="num" :style="{ color: (row.pct_chg ?? 0) >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                  {{ (row.pct_chg ?? 0) >= 0 ? '+' : '' }}{{ row.pct_chg?.toFixed(2) }}%
                </span>
              </template>
            </el-table-column>
            <el-table-column label="成交量">
              <template #default="{row}"><span class="num">{{ row.vol ? (row.vol / 10000).toFixed(0) + '万' : '-' }}</span></template>
            </el-table-column>
          </el-table>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<style scoped>
.stock-row {
  padding: 8px 10px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s;
  margin-bottom: 2px;
}
.stock-row:hover { background: var(--bg-elev-2); }
.stock-row.active {
  background: rgba(96,165,250,0.12);
  border-left: 2px solid var(--color-primary);
  padding-left: 8px;
}
</style>
