<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { api } from '@/api'
import { ElMessage } from 'element-plus'
import { registerTheme, TECH_THEME } from '@/utils/echartsTheme'

const allRuns = ref<any[]>([])
const accounts = ref<any[]>([])
const selectedIds = ref<number[]>([])
const compareData = ref<any[]>([])
const loading = ref(false)

const chartRef = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null

async function load() {
  [allRuns.value, accounts.value] = await Promise.all([
    api.listRuns({ limit: 200 }),
    api.listAccounts(),
  ])
}
onMounted(load)

const accountColorMap = computed<Record<number, string>>(() => {
  const m: Record<number, string> = {}
  for (const a of accounts.value) m[a.id] = a.color
  return m
})

function colorOf(run: any): string {
  return accountColorMap.value[run.account_id] || '#60a5fa'
}

function toggleSelect(id: number) {
  const i = selectedIds.value.indexOf(id)
  if (i >= 0) selectedIds.value.splice(i, 1)
  else selectedIds.value.push(id)
}

async function doCompare() {
  if (selectedIds.value.length < 1) { ElMessage.warning('请至少选择一个运行'); return }
  loading.value = true
  try {
    compareData.value = await api.compareRuns(selectedIds.value)
    await nextTick()
    drawChart()
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function drawChart() {
  if (!chartRef.value) return
  registerTheme()
  if (!chart) chart = echarts.init(chartRef.value, TECH_THEME)

  if (!compareData.value.length) { chart.clear(); return }

  // 归一化为收益率（百分比），便于对比
  const series: any[] = []
  let allDates: Set<string> = new Set()

  for (const r of compareData.value) {
    const init = r.initial_cash || 1
    const data = r.equity_curve.map((p: any) => {
      allDates.add(p.date)
      return [p.date, ((p.value / init - 1) * 100).toFixed(4)]
    })
    series.push({
      name: r.name,
      type: 'line',
      data,
      smooth: true,
      showSymbol: false,
      lineStyle: { width: 2, color: colorOf(r) },
      emphasis: { focus: 'series' },
    })
  }

  const dates = Array.from(allDates).sort()

  chart.setOption({
    animation: false,
    legend: { top: 6, textStyle: { fontSize: 11 } },
    grid: { left: 60, right: 24, top: 40, bottom: 60 },
    tooltip: {
      trigger: 'axis',
      formatter: (ps: any[]) => {
        const date = ps[0].axisValue
        let html = `<div style="color:#8a96b8;font-size:11px;margin-bottom:6px;">${date}</div>`
        for (const p of ps) {
          const val = parseFloat(p.value[1] ?? p.value)
          const cl = val >= 0 ? '#4ade80' : '#f87171'
          html += `<div><span style="color:${p.color};">●</span> ${p.seriesName}　<span class="num" style="color:${cl}">${val >= 0 ? '+' : ''}${val.toFixed(2)}%</span></div>`
        }
        return html
      },
    },
    xAxis: { type: 'category', data: dates, boundaryGap: false },
    yAxis: {
      type: 'value', scale: true, name: '收益率 %',
      splitLine: { lineStyle: { type: 'dashed' } },
      axisLabel: { formatter: '{value}%' },
    },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 20, bottom: 20 }],
    series,
  }, true)
}

watch(compareData, drawChart)

const pct = (x: number) => (x * 100).toFixed(2) + '%'
</script>

<template>
  <div class="page">
    <!-- 头 -->
    <div class="tech-card" style="padding: 16px 18px;">
      <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;">
        <div>
          <div style="font-size: 16px; font-weight: 600;">📊 多账号 / 多策略对比</div>
          <div class="muted" style="margin-top: 4px;">勾选多个 Pipeline 运行结果，对比净值曲线（已统一归一化为收益率）</div>
        </div>
        <div style="display: flex; gap: 8px;">
          <el-button @click="load">⟳ 刷新</el-button>
          <el-button type="primary" :loading="loading" @click="doCompare" :disabled="!selectedIds.length">
            🔍 对比 {{ selectedIds.length }} 条
          </el-button>
        </div>
      </div>
    </div>

    <!-- 列表 -->
    <div class="tech-card" style="margin-top: 14px; padding: 0;">
      <div style="padding: 12px 16px; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between;">
        <span style="font-weight: 600; font-size: 13px;">📋 历史运行（共 {{ allRuns.length }} 条）</span>
        <span class="muted" style="font-size: 11px;">点击行选中</span>
      </div>
      <el-table :data="allRuns" size="small" stripe @row-click="(r: any) => toggleSelect(r.id)" style="cursor: pointer;">
        <el-table-column label="" width="40">
          <template #default="{row}">
            <el-checkbox :model-value="selectedIds.includes(row.id)" @click.stop="toggleSelect(row.id)" />
          </template>
        </el-table-column>
        <el-table-column label="" width="8">
          <template #default="{row}">
            <span :style="{ display: 'inline-block', width: '4px', height: '20px', background: accountColorMap[row.account_id], borderRadius: '2px' }"></span>
          </template>
        </el-table-column>
        <el-table-column prop="id" label="#" width="50" />
        <el-table-column prop="name" label="名称" />
        <el-table-column label="区间" width="180">
          <template #default="{row}"><span class="num muted">{{ row.start_date }} ~ {{ row.end_date }}</span></template>
        </el-table-column>
        <el-table-column label="初始资金" width="110">
          <template #default="{row}"><span class="num">{{ row.initial_cash?.toLocaleString() }}</span></template>
        </el-table-column>
        <el-table-column label="期末" width="110">
          <template #default="{row}"><span class="num">{{ row.final_value?.toFixed(0) }}</span></template>
        </el-table-column>
        <el-table-column label="总收益" width="100">
          <template #default="{row}">
            <span class="num" :style="{ color: row.total_return >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
              {{ row.total_return >= 0 ? '+' : '' }}{{ pct(row.total_return) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="年化" width="90">
          <template #default="{row}">
            <span class="num" :style="{ color: row.annual_return >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
              {{ pct(row.annual_return) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="最大回撤" width="100">
          <template #default="{row}"><span class="num text-down">{{ pct(row.max_drawdown) }}</span></template>
        </el-table-column>
        <el-table-column label="夏普" width="80">
          <template #default="{row}"><span class="num">{{ row.sharpe?.toFixed(2) }}</span></template>
        </el-table-column>
        <el-table-column label="交易" width="70">
          <template #default="{row}"><span class="num">{{ row.trade_count }}</span></template>
        </el-table-column>
      </el-table>
      <div v-if="!allRuns.length" class="muted" style="text-align: center; padding: 40px;">
        还没有运行记录，请先到「策略组合」页创建并运行 Pipeline
      </div>
    </div>

    <!-- 对比图 -->
    <div v-if="compareData.length" class="tech-card" style="margin-top: 14px; padding: 0;">
      <div style="padding: 12px 16px; border-bottom: 1px solid var(--border); font-size: 13px; font-weight: 600;">
        📈 净值收益率对比
      </div>
      <div ref="chartRef" style="height: 480px;"></div>

      <!-- 指标对比表 -->
      <div style="padding: 16px;">
        <el-table :data="compareData" size="small" stripe>
          <el-table-column label="">
            <template #default="{row}">
              <span :style="{ display: 'inline-block', width: '10px', height: '10px', background: colorOf(row), borderRadius: '50%' }"></span>
            </template>
          </el-table-column>
          <el-table-column prop="name" label="名称" />
          <el-table-column label="期末资产">
            <template #default="{row}"><span class="num">{{ row.final_value.toFixed(0) }}</span></template>
          </el-table-column>
          <el-table-column label="总收益">
            <template #default="{row}">
              <span class="num" :style="{ color: row.total_return >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                {{ row.total_return >= 0 ? '+' : '' }}{{ pct(row.total_return) }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="年化"><template #default="{row}"><span class="num">{{ pct(row.annual_return) }}</span></template></el-table-column>
          <el-table-column label="最大回撤"><template #default="{row}"><span class="num text-down">{{ pct(row.max_drawdown) }}</span></template></el-table-column>
          <el-table-column label="夏普"><template #default="{row}"><span class="num">{{ row.sharpe.toFixed(2) }}</span></template></el-table-column>
          <el-table-column label="胜率"><template #default="{row}"><span class="num">{{ pct(row.win_rate) }}</span></template></el-table-column>
          <el-table-column label="交易"><template #default="{row}"><span class="num">{{ row.trade_count }}</span></template></el-table-column>
        </el-table>
      </div>
    </div>
  </div>
</template>
