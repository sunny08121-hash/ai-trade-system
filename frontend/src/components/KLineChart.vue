<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { registerTheme, TECH_THEME } from '@/utils/echartsTheme'

interface Bar {
  trade_date: string
  open: number
  high: number
  low: number
  close: number
  vol?: number
  amount?: number
  pct_chg?: number
}

const props = defineProps<{
  bars: Bar[]
  title?: string
  height?: string
  showVolume?: boolean
  showMA?: boolean
}>()

const chartRef = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null

function ma(arr: number[], n: number): (number | '-')[] {
  const out: (number | '-')[] = []
  for (let i = 0; i < arr.length; i++) {
    if (i < n - 1) { out.push('-'); continue }
    let s = 0
    for (let j = 0; j < n; j++) s += arr[i - j]
    out.push(+(s / n).toFixed(4))
  }
  return out
}

function formatDate(d: string): string {
  // 统一为 YYYY-MM-DD
  if (d.includes('-')) return d.slice(0, 10)
  if (d.length === 8) return `${d.slice(0,4)}-${d.slice(4,6)}-${d.slice(6,8)}`
  return d
}

function render() {
  if (!chartRef.value) return
  registerTheme()
  if (!chart) chart = echarts.init(chartRef.value, TECH_THEME)

  const bars = props.bars || []
  if (!bars.length) {
    chart.clear()
    chart.setOption({
      title: { text: '暂无数据', left: 'center', top: 'middle', textStyle: { color: '#5a6480' } }
    })
    return
  }

  const dates = bars.map(b => formatDate(b.trade_date))
  // ECharts candlestick 格式 [open, close, low, high]
  const candles = bars.map(b => [b.open, b.close, b.low, b.high])
  const volumes = bars.map((b, i) => [i, b.vol || 0, b.close >= b.open ? 1 : -1])
  const closes = bars.map(b => b.close)

  const showVol = props.showVolume !== false
  const showMA = props.showMA !== false

  const series: any[] = [
    {
      name: 'K线',
      type: 'candlestick',
      data: candles,
      itemStyle: {
        color: '#4ade80',          // 阳线填充
        color0: '#f87171',         // 阴线填充
        borderColor: '#4ade80',
        borderColor0: '#f87171',
      },
    },
  ]

  if (showMA) {
    const maConfigs = [
      { n: 5, color: '#60a5fa' },
      { n: 10, color: '#fbbf24' },
      { n: 20, color: '#a78bfa' },
      { n: 60, color: '#22d3ee' },
    ]
    for (const cfg of maConfigs) {
      series.push({
        name: `MA${cfg.n}`,
        type: 'line',
        data: ma(closes, cfg.n),
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 1.2, color: cfg.color, opacity: 0.85 },
      })
    }
  }

  if (showVol) {
    series.push({
      name: '成交量',
      type: 'bar',
      xAxisIndex: 1, yAxisIndex: 1,
      data: volumes,
      itemStyle: {
        color: (params: any) => params.data[2] > 0 ? 'rgba(74,222,128,0.55)' : 'rgba(248,113,113,0.55)',
      },
      barWidth: '60%',
    })
  }

  const option: any = {
    title: props.title ? { text: props.title, left: 12, top: 6, textStyle: { fontSize: 13, color: '#e6ecff' } } : undefined,
    animation: false,
    legend: showMA ? {
      top: 6, right: 16,
      data: ['MA5', 'MA10', 'MA20', 'MA60'],
      itemWidth: 12, itemHeight: 2,
      textStyle: { fontSize: 11, color: '#8a96b8' },
    } : undefined,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross', crossStyle: { color: '#60a5fa', type: 'dashed' } },
      formatter: (ps: any[]) => {
        const idx = ps[0].dataIndex
        const b = bars[idx]
        if (!b) return ''
        const change = b.close - b.open
        const pct = b.pct_chg !== undefined ? b.pct_chg : ((b.close / b.open - 1) * 100)
        const cl = pct >= 0 ? '#4ade80' : '#f87171'
        let html = `<div style="line-height:1.7;">
          <div style="color:#8a96b8;font-size:11px;">${dates[idx]}</div>
          <div>开 <span class="num">${b.open.toFixed(3)}</span>　高 <span class="num">${b.high.toFixed(3)}</span></div>
          <div>收 <span class="num" style="color:${cl}">${b.close.toFixed(3)}</span>　低 <span class="num">${b.low.toFixed(3)}</span></div>
          <div style="color:${cl}">涨跌 <span class="num">${change >= 0 ? '+' : ''}${change.toFixed(3)} (${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%)</span></div>`
        if (b.vol) html += `<div style="color:#8a96b8;font-size:11px;margin-top:4px;">成交量 ${(b.vol / 10000).toFixed(0)}万</div>`
        if (showMA) {
          html += '<div style="margin-top:4px;font-size:11px;">'
          for (const p of ps) {
            if (p.seriesType !== 'line') continue
            if (p.value === '-' || p.value === undefined) continue
            html += `<span style="color:${p.color};margin-right:8px;">${p.seriesName}:<span class="num">${(+p.value).toFixed(3)}</span></span>`
          }
          html += '</div>'
        }
        html += '</div>'
        return html
      },
    },
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    grid: showVol ? [
      { left: 50, right: 16, top: 40, height: '64%' },
      { left: 50, right: 16, top: '76%', height: '16%' },
    ] : [
      { left: 50, right: 16, top: 40, bottom: 50 },
    ],
    xAxis: showVol ? [
      { type: 'category', data: dates, scale: true, boundaryGap: false, axisLine: { onZero: false }, splitLine: { show: false }, min: 'dataMin', max: 'dataMax' },
      { type: 'category', gridIndex: 1, data: dates, scale: true, boundaryGap: false, axisLine: { onZero: false }, axisTick: { show: false }, splitLine: { show: false }, axisLabel: { show: false }, min: 'dataMin', max: 'dataMax' },
    ] : [
      { type: 'category', data: dates, scale: true, boundaryGap: false, splitLine: { show: false } },
    ],
    yAxis: showVol ? [
      { scale: true, splitArea: { show: false } },
      { gridIndex: 1, splitNumber: 2, axisLabel: { show: false }, axisLine: { show: false }, axisTick: { show: false }, splitLine: { show: false } },
    ] : [
      { scale: true, splitArea: { show: false } },
    ],
    dataZoom: [
      { type: 'inside', xAxisIndex: showVol ? [0, 1] : [0], start: 70, end: 100 },
      { show: true, xAxisIndex: showVol ? [0, 1] : [0], type: 'slider', bottom: 10, height: 18, start: 70, end: 100 },
    ],
    series,
  }

  chart.setOption(option, true)
}

const ro = new ResizeObserver(() => chart?.resize())

onMounted(() => {
  render()
  if (chartRef.value) ro.observe(chartRef.value)
})

onUnmounted(() => {
  ro.disconnect()
  chart?.dispose()
  chart = null
})

watch(() => props.bars, render, { deep: false })
watch(() => [props.showVolume, props.showMA], render)
</script>

<template>
  <div ref="chartRef" class="kline-chart" :style="{ height: height || '420px' }"></div>
</template>

<style scoped>
.kline-chart { width: 100%; }
</style>
