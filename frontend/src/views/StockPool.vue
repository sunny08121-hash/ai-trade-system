<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api, StockFacets, StockItem, StockListQuery } from '@/api'
import { ElMessage } from 'element-plus'

const router = useRouter()

const loading = ref(false)
const facets = ref<StockFacets | null>(null)
const items = ref<StockItem[]>([])
const total = ref(0)

const query = reactive<StockListQuery>({
  keyword: '',
  industry: '',
  area: '',
  market_type: '',
  exchange: '',
  controller_type: '',
  is_delisted: undefined,
  page: 1,
  page_size: 50,
})

async function loadFacets() {
  try {
    facets.value = await api.stockFacets()
  } catch (e: any) {
    ElMessage.error('加载筛选维度失败：' + e.message)
  }
}

async function search() {
  loading.value = true
  try {
    // 把空字符串去掉，避免 query 多余参数
    const params: StockListQuery = { ...query }
    Object.keys(params).forEach(k => {
      const v = (params as any)[k]
      if (v === '' || v === null) delete (params as any)[k]
    })
    const r = await api.stockList(params)
    items.value = r.items
    total.value = r.total
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function reset() {
  query.keyword = ''
  query.industry = ''
  query.area = ''
  query.market_type = ''
  query.exchange = ''
  query.controller_type = ''
  query.is_delisted = undefined
  query.page = 1
  search()
}

watch(() => [query.industry, query.area, query.market_type, query.exchange, query.controller_type, query.is_delisted], () => {
  query.page = 1
  search()
})

onMounted(async () => {
  await loadFacets()
  await search()
})

const exchangeLabel = (ex: string) => ({ SSE: '上交所', SZSE: '深交所', BSE: '北交所' } as any)[ex] || ex

const marketTypeTag = (mt?: string) => {
  if (!mt) return 'info'
  if (mt.includes('科创')) return 'warning'
  if (mt.includes('创业')) return 'success'
  if (mt.includes('北交')) return 'danger'
  return 'info'  // 主板
}
const controllerTypeTag = (ct?: string) => {
  if (!ct) return 'info'
  if (ct.includes('央企') || ct.includes('国企')) return 'danger'
  if (ct.includes('民企')) return 'warning'
  if (ct.includes('外资')) return 'success'
  return 'info'
}

function gotoDetail(ts: string) {
  router.push(`/stock/${ts}`)
}
</script>

<template>
  <div class="page">
    <!-- 顶部统计 -->
    <div class="tech-card" style="padding: 18px;">
      <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;">
        <div>
          <div style="font-size: 18px; font-weight: 700; color: var(--text-primary);">📚 全市场股票池</div>
          <div style="font-size: 12px; color: var(--text-secondary); margin-top: 4px;">
            来自离线数据《股票列表.csv》全字段：股票全称 / 英文名 / 拼音 / 上市日期 / 实控人 / 实控人性质 等
          </div>
        </div>
        <div v-if="facets" style="display: flex; gap: 12px;">
          <div class="metric-card" style="min-width: 110px;">
            <div class="label">总股票数</div>
            <div class="value num">{{ facets.total.toLocaleString() }}</div>
          </div>
          <div class="metric-card" style="min-width: 110px;">
            <div class="label">已退市</div>
            <div class="value num text-down">{{ facets.delisted_count }}</div>
          </div>
          <div class="metric-card" style="min-width: 110px;">
            <div class="label">行业数</div>
            <div class="value num">{{ facets.industries.length }}</div>
          </div>
          <div class="metric-card" style="min-width: 110px;">
            <div class="label">交易所</div>
            <div class="value num">{{ facets.exchanges.length }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 筛选区 -->
    <div class="tech-card" style="margin-top: 16px; padding: 16px;" v-if="facets">
      <el-row :gutter="12">
        <el-col :span="6">
          <el-input v-model="query.keyword" placeholder="代码 / 名称 / 拼音 / 全称（如 PAYH 平安）"
                    clearable @keyup.enter="search" @clear="search">
            <template #prefix><el-icon>🔍</el-icon></template>
          </el-input>
        </el-col>
        <el-col :span="3">
          <el-select v-model="query.industry" placeholder="所属行业" clearable filterable style="width:100%;">
            <el-option v-for="it in facets.industries" :key="it.name"
                       :label="`${it.name} (${it.count})`" :value="it.name" />
          </el-select>
        </el-col>
        <el-col :span="3">
          <el-select v-model="query.area" placeholder="地域" clearable filterable style="width:100%;">
            <el-option v-for="it in facets.areas" :key="it.name"
                       :label="`${it.name} (${it.count})`" :value="it.name" />
          </el-select>
        </el-col>
        <el-col :span="3">
          <el-select v-model="query.market_type" placeholder="市场类型" clearable style="width:100%;">
            <el-option v-for="it in facets.market_types" :key="it.name"
                       :label="`${it.name} (${it.count})`" :value="it.name" />
          </el-select>
        </el-col>
        <el-col :span="3">
          <el-select v-model="query.exchange" placeholder="交易所" clearable style="width:100%;">
            <el-option v-for="it in facets.exchanges" :key="it.name"
                       :label="`${exchangeLabel(it.name)} (${it.count})`" :value="it.name" />
          </el-select>
        </el-col>
        <el-col :span="3">
          <el-select v-model="query.controller_type" placeholder="实控人性质" clearable style="width:100%;">
            <el-option v-for="it in facets.controller_types" :key="it.name"
                       :label="`${it.name} (${it.count})`" :value="it.name" />
          </el-select>
        </el-col>
        <el-col :span="3" style="display:flex; gap:6px;">
          <el-button type="primary" @click="search">查询</el-button>
          <el-button @click="reset">重置</el-button>
        </el-col>
      </el-row>

      <div style="margin-top: 12px; display: flex; gap: 8px; flex-wrap: wrap; align-items: center;">
        <span style="font-size: 12px; color: var(--text-secondary);">上市状态：</span>
        <el-radio-group v-model="query.is_delisted" size="small" @change="search">
          <el-radio-button :value="undefined">全部</el-radio-button>
          <el-radio-button :value="false">在市</el-radio-button>
          <el-radio-button :value="true">退市</el-radio-button>
        </el-radio-group>
        <span style="margin-left: auto; font-size: 12px; color: var(--text-secondary);">
          命中 <span class="num text-up">{{ total.toLocaleString() }}</span> 只
        </span>
      </div>
    </div>

    <!-- 表格 -->
    <div class="tech-card" style="margin-top: 16px; padding: 0;">
      <el-table v-loading="loading" :data="items" size="default" stripe
                @row-click="(r) => gotoDetail(r.ts_code)"
                style="cursor: pointer; width: 100%;">
        <el-table-column label="TS代码" width="110">
          <template #default="{row}"><span class="num" style="color: var(--text-primary); font-weight:600;">{{ row.ts_code }}</span></template>
        </el-table-column>
        <el-table-column label="名称" width="120">
          <template #default="{row}">
            <div style="font-weight: 600;">{{ row.name }}</div>
            <div v-if="row.pinyin" class="muted" style="font-size: 10px; letter-spacing: 1px;">{{ row.pinyin }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="fullname" label="股票全称" min-width="200" show-overflow-tooltip>
          <template #default="{row}">
            <span v-if="row.fullname" style="font-size: 12px;">{{ row.fullname }}</span>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column prop="industry" label="行业" min-width="110" show-overflow-tooltip />
        <el-table-column prop="area" label="地域" width="80" />
        <el-table-column prop="market_type" label="市场" width="90">
          <template #default="{row}">
            <el-tag size="small" effect="plain" :type="marketTypeTag(row.market_type)">
              {{ row.market_type || '—' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="交易所" width="80">
          <template #default="{row}">{{ exchangeLabel(row.exchange) }}</template>
        </el-table-column>
        <el-table-column label="实控人" min-width="160" show-overflow-tooltip>
          <template #default="{row}">
            <div v-if="row.actual_controller">
              <div style="font-size: 12px;">{{ row.actual_controller }}</div>
              <el-tag v-if="row.controller_type" size="small" effect="plain"
                      :type="controllerTypeTag(row.controller_type)" style="margin-top: 2px;">
                {{ row.controller_type }}
              </el-tag>
            </div>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="上市日期" width="110">
          <template #default="{row}"><span class="num" style="font-size: 12px;">{{ row.list_date || '—' }}</span></template>
        </el-table-column>
        <el-table-column label="状态" width="80">
          <template #default="{row}">
            <el-tag size="small" v-if="!row.is_delisted" type="success">在市</el-tag>
            <el-tag size="small" v-else type="danger">退市</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="120" align="center">
          <template #default="{row}">
            <el-button size="small" type="primary" plain @click.stop="gotoDetail(row.ts_code)">
              查看详情 →
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <div style="padding: 16px; display: flex; justify-content: flex-end;">
        <el-pagination
          background
          :current-page="query.page"
          @update:current-page="(v: number) => { query.page = v; search() }"
          :page-size="query.page_size"
          @update:page-size="(v: number) => { query.page_size = v; query.page = 1; search() }"
          :page-sizes="[20, 50, 100, 200]"
          layout="total, sizes, prev, pager, next, jumper"
          :total="total"
        />
      </div>
    </div>
  </div>
</template>
