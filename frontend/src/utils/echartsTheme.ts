/* 自定义 ECharts 暗色科技主题 */
import * as echarts from 'echarts'

export const TECH_THEME = 'tech-dark'

const theme = {
  color: ['#60a5fa', '#a78bfa', '#22d3ee', '#fbbf24', '#4ade80', '#f87171'],
  backgroundColor: 'transparent',
  textStyle: { color: '#e6ecff' },
  title: { textStyle: { color: '#e6ecff' } },
  legend: { textStyle: { color: '#8a96b8' } },
  grid: {
    borderColor: '#1f2a44',
  },
  categoryAxis: {
    axisLine: { lineStyle: { color: '#2c3a5c' } },
    axisLabel: { color: '#8a96b8' },
    axisTick: { lineStyle: { color: '#2c3a5c' } },
    splitLine: { show: false },
  },
  valueAxis: {
    axisLine: { show: false },
    axisLabel: { color: '#8a96b8' },
    axisTick: { show: false },
    splitLine: { lineStyle: { color: '#1f2a44', type: 'dashed' } },
  },
  tooltip: {
    backgroundColor: 'rgba(15, 22, 38, 0.95)',
    borderColor: '#2c3a5c',
    borderWidth: 1,
    textStyle: { color: '#e6ecff', fontSize: 12 },
    padding: 10,
  },
  dataZoom: {
    backgroundColor: 'transparent',
    fillerColor: 'rgba(96, 165, 250, 0.12)',
    handleStyle: { color: '#60a5fa' },
    moveHandleStyle: { color: '#60a5fa' },
    dataBackground: { lineStyle: { color: '#2c3a5c' }, areaStyle: { color: '#1a2440' } },
    selectedDataBackground: { lineStyle: { color: '#60a5fa' }, areaStyle: { color: 'rgba(96,165,250,0.3)' } },
    textStyle: { color: '#8a96b8' },
  },
}

let registered = false

export function registerTheme() {
  if (registered) return
  echarts.registerTheme(TECH_THEME, theme as any)
  registered = true
}
