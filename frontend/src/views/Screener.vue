<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/api'
import { ElMessage } from 'element-plus'

const router = useRouter()
const desc = ref('找出 PE 低于 15、市值大于 1000 亿的低估值蓝筹')
const filters = ref<Record<string, any>>({ pe_lt: 15, total_mv_gt: 1000, pool: 'a_large_cap', limit: 20, order_by: 'pe' })
const summary = ref('')
const items = ref<any[]>([])
const loading = ref(false)

const samples = [
  '找出 PE 低于 15、市值超 1000 亿的低估值蓝筹',
  '近 5 天回撤超过 8% 的标的',
  '连续下跌 3 天以上的股票',
  '市值大于 2000 亿且 PB 低于 2 的标的',
  '最近 10 个交易日累计下跌超过 5%',
  '高股息：PE 低于 10 的银行保险',
]

async function smartRun() {
  loading.value = true
  try {
    const r = await api.screenerSmartRun(desc.value)
    if (!r.success) { ElMessage.warning(r.message); return }
    items.value = r.items
    summary.value = r.message
    ElMessage.success(`命中 ${r.count} 只`)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

async function parseOnly() {
  const r = await api.screenerParse(desc.value)
  if (!r.success) { ElMessage.warning(r.message); return }
  filters.value = r.filters || {}
  summary.value = r.human_summary
  ElMessage.success('解析成功')
}

async function runByFilters() {
  loading.value = true
  try {
    const r = await api.screenerRun(filters.value)
    items.value = r.items
    ElMessage.success(`命中 ${r.count} 只`)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

const num = (x: any, d = 2) => (x === null || x === undefined) ? '-' : Number(x).toFixed(d)
</script>

<template>
  <div class="page">
    <!-- 输入 -->
    <div class="tech-card" style="padding: 18px; background: var(--gradient-card); border-color: rgba(96,165,250,0.25);">
      <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 12px;">
        <el-icon style="color: var(--color-primary);"><Search /></el-icon>
        <span style="font-weight: 600; font-size: 14px;">🤖 AI 智能选股</span>
        <span class="muted">用自然语言描述选股条件，Qwen3-235B 自动解析</span>
      </div>

      <div style="display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px;">
        <span v-for="s in samples" :key="s" class="chip" @click="desc = s">{{ s }}</span>
      </div>

      <el-input v-model="desc" type="textarea" :rows="2"
                placeholder="例：PE 低于 15，市值大于 1000 亿，最近 5 天回撤大于 10%" />

      <div style="display: flex; gap: 10px; margin-top: 12px;">
        <el-button type="primary" :loading="loading" @click="smartRun" size="large">
          🚀 LLM 解析并执行
        </el-button>
        <el-button @click="parseOnly">仅解析（不执行）</el-button>
        <el-button :loading="loading" @click="runByFilters">按当前筛选项执行</el-button>
      </div>
    </div>

    <!-- 当前筛选条件 -->
    <div v-if="summary || Object.keys(filters).length" class="tech-card" style="margin-top: 12px; padding: 14px;">
      <div v-if="summary" style="font-size: 12px; color: var(--color-cyan); margin-bottom: 8px;">
        💡 {{ summary }}
      </div>
      <div style="display: flex; flex-wrap: wrap; gap: 6px;">
        <el-tag v-for="(v,k) in filters" :key="k" type="info" size="small">{{ k }} = {{ v }}</el-tag>
      </div>
    </div>

    <!-- 命中结果 -->
    <div v-if="items.length" class="tech-card" style="margin-top: 12px; padding: 0;">
      <div style="padding: 12px 16px; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; align-items: center; gap: 12px;">
        <span style="font-size: 13px; font-weight: 600;">🎯 命中 {{ items.length }} 只</span>
        <span class="muted" style="margin-left: auto;">点击代码进入详情</span>
      </div>
      <el-table :data="items" stripe size="small">
        <el-table-column label="代码" width="110" fixed>
          <template #default="{row}">
            <a class="num text-primary" style="cursor: pointer; text-decoration: none;"
               @click="router.push(`/stock/${row.ts_code}`)">{{ row.ts_code }}</a>
          </template>
        </el-table-column>
        <el-table-column prop="name" label="名称" width="100" fixed />
        <el-table-column label="行业" width="100">
          <template #default="{row}"><el-tag size="small" type="info">{{ row.industry || '-' }}</el-tag></template>
        </el-table-column>
        <el-table-column label="PE" width="75" sortable :sort-by="(row: any) => row.pe ?? Infinity">
          <template #default="{row}"><span class="num" :style="{color: row.pe && row.pe > 0 && row.pe < 15 ? 'var(--color-up)' : ''}">{{ num(row.pe) }}</span></template>
        </el-table-column>
        <el-table-column label="PB" width="75" sortable :sort-by="(row: any) => row.pb ?? Infinity">
          <template #default="{row}"><span class="num">{{ num(row.pb) }}</span></template>
        </el-table-column>
        <el-table-column label="总市值(亿)" width="100" sortable :sort-by="(row: any) => row.total_mv ?? -1">
          <template #default="{row}"><span class="num">{{ num(row.total_mv, 0) }}</span></template>
        </el-table-column>
        <el-table-column label="收盘价" width="85">
          <template #default="{row}"><span class="num">{{ num(row.close, 2) }}</span></template>
        </el-table-column>
        <el-table-column label="今日涨幅" width="95" sortable :sort-by="(row: any) => row.today_pct ?? 0">
          <template #default="{row}">
            <span class="num" :style="{color: (row.today_pct||0) >= 0 ? 'var(--color-up)' : 'var(--color-down)'}">
              {{ row.today_pct === null || row.today_pct === undefined ? '-' : (row.today_pct >= 0 ? '+' : '') + num(row.today_pct) + '%' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="今换手" width="85">
          <template #default="{row}"><span class="num">{{ row.today_turnover === null || row.today_turnover === undefined ? '-' : num(row.today_turnover) + '%' }}</span></template>
        </el-table-column>
        <el-table-column label="5日涨幅" width="90" sortable :sort-by="(row: any) => row.ret_5d ?? -999">
          <template #default="{row}">
            <span class="num" :style="{color: (row.ret_5d||0) >= 0 ? 'var(--color-up)' : 'var(--color-down)'}">
              {{ row.ret_5d === null || row.ret_5d === undefined ? '-' : (row.ret_5d >= 0 ? '+' : '') + num(row.ret_5d) + '%' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="20日涨幅" width="95" sortable :sort-by="(row: any) => row.ret_20d ?? -999">
          <template #default="{row}">
            <span class="num" :style="{color: (row.ret_20d||0) >= 0 ? 'var(--color-up)' : 'var(--color-down)'}">
              {{ row.ret_20d === null || row.ret_20d === undefined ? '-' : (row.ret_20d >= 0 ? '+' : '') + num(row.ret_20d) + '%' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="60日回撤" width="95" sortable :sort-by="(row: any) => row.drawdown_60d ?? 0">
          <template #default="{row}">
            <span class="num" :style="{color: (row.drawdown_60d||0) < -10 ? 'var(--color-down)' : ''}">
              {{ row.drawdown_60d === null || row.drawdown_60d === undefined ? '-' : num(row.drawdown_60d) + '%' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="量比" width="80" sortable :sort-by="(row: any) => row.vol_ratio_20d ?? 0">
          <template #default="{row}">
            <span class="num" :style="{color: (row.vol_ratio_20d||0) > 1.5 ? 'var(--color-up)' : ''}">
              {{ num(row.vol_ratio_20d, 2) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="形态" width="120">
          <template #default="{row}">
            <div style="display: flex; gap: 4px; flex-wrap: wrap;">
              <el-tag v-if="row.consec_down >= 3" size="small" type="danger">连跌 {{ row.consec_down }}d</el-tag>
              <el-tag v-else-if="row.consec_down >= 1" size="small">跌 {{ row.consec_down }}d</el-tag>
              <el-tag v-if="row.consec_up >= 3" size="small" type="success">连涨 {{ row.consec_up }}d</el-tag>
              <el-tag v-else-if="row.consec_up >= 1" size="small" type="success" effect="plain">涨 {{ row.consec_up }}d</el-tag>
              <el-tag v-if="row.new_high_60d" size="small" type="warning">60新高</el-tag>
              <el-tag v-if="row.new_high_250d" size="small" type="warning" effect="dark">年新高</el-tag>
              <el-tag v-if="row.golden_cross_ma5_20" size="small" type="success" effect="plain">金叉</el-tag>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="均线" width="95">
          <template #default="{row}">
            <div style="display: flex; gap: 3px;">
              <span :class="row.above_ma20 ? 'ma-on' : 'ma-off'">M20</span>
              <span :class="row.above_ma60 ? 'ma-on' : 'ma-off'">M60</span>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.ma-on {
  font-size: 10px; padding: 1px 5px; border-radius: 3px;
  background: rgba(74, 222, 128, 0.15); color: var(--color-up);
  border: 1px solid rgba(74, 222, 128, 0.3); font-family: var(--font-mono);
}
.ma-off {
  font-size: 10px; padding: 1px 5px; border-radius: 3px;
  background: var(--bg-elev-2); color: var(--text-muted);
  border: 1px solid var(--border); font-family: var(--font-mono);
}
</style>
