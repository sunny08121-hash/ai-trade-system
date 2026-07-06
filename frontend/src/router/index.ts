import { createRouter, createWebHashHistory, RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/dashboard' },
  { path: '/dashboard', component: () => import('@/views/Dashboard.vue'), meta: { title: '仪表盘' } },
  { path: '/data', component: () => import('@/views/DataCenter.vue'), meta: { title: '数据中心' } },
  { path: '/stocks', component: () => import('@/views/StockPool.vue'), meta: { title: '股票池' } },
  { path: '/stock/:ts_code', component: () => import('@/views/StockDetail.vue'), meta: { title: '股票详情' } },
  { path: '/screener', component: () => import('@/views/Screener.vue'), meta: { title: '智能选股' } },
  { path: '/strategy', component: () => import('@/views/Strategy.vue'), meta: { title: '策略配置' } },
  { path: '/backtest', component: () => import('@/views/Backtest.vue'), meta: { title: '快速回测' } },
  { path: '/neural', component: () => import('@/views/NeuralLab.vue'), meta: { title: '神经网络实验室' } },
  { path: '/accounts', component: () => import('@/views/Accounts.vue'), meta: { title: '虚拟账号' } },
  { path: '/pipelines', component: () => import('@/views/Pipelines.vue'), meta: { title: '策略组合' } },
  { path: '/compare', component: () => import('@/views/Compare.vue'), meta: { title: '多账号对比' } },
  { path: '/settings', component: () => import('@/views/Settings.vue'), meta: { title: '系统设置' } },
]

export default createRouter({ history: createWebHashHistory(), routes })
