<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/api'

const router = useRouter()

const loading = ref(false)
const data = ref<any>(null)

async function load() {
  loading.value = true
  try {
    data.value = await api.dashboardOverview()
  } finally {
    loading.value = false
  }
}

onMounted(load)

// === 派生 ===
const sqlite = computed(() => data.value?.store?.sqlite)
const sentiment = computed(() => data.value?.sentiment)
const stocks = computed(() => data.value?.stocks)
const upRatio = computed(() => {
  const s = sentiment.value
  if (!s?.cnt) return 0
  return (s.up_cnt || 0) / s.cnt * 100
})
const downRatio = computed(() => {
  const s = sentiment.value
  if (!s?.cnt) return 0
  return (s.down_cnt || 0) / s.cnt * 100
})

const flowSteps = [
  { i: 1, t: '同步 / 导入数据', d: '5800+ A股 / 1500万行行情', icon: '📡', color: '#60a5fa' },
  { i: 2, t: '智能选股', d: 'SQL 引擎 + LLM · 50ms 选 5800 只', icon: '🔍', color: '#22d3ee' },
  { i: 3, t: '配置策略', d: '34+ 内置策略 / 自然语言生成', icon: '🧠', color: '#a78bfa' },
  { i: 4, t: '回测 / 多账号对比', d: '虚拟账号 + 组合回测 + 多策略并行', icon: '📊', color: '#4ade80' },
]
</script>

<template>
  <div class="page" v-loading="loading">
    <!-- Hero -->
    <div class="tech-card" style="background: var(--gradient-card); border: 1px solid rgba(96,165,250,0.25); padding: 28px;">
      <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 20px;">
        <div>
          <div style="font-size: 12px; color: var(--color-primary); letter-spacing: 2px; font-weight: 600;">⚡ AI · QUANT · ASSISTANT</div>
          <div style="font-size: 28px; font-weight: 700; margin-top: 8px; background: var(--gradient-primary); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">
            智能量化分析助手
          </div>
          <div class="muted" style="margin-top: 6px; font-size: 13px;">
            历史行情 · 自然语言策略 · 资金回测 · AI 选股 · 自动报告
          </div>
          <div v-if="sentiment?.latest_date" class="muted" style="font-size: 11px; margin-top: 4px;">
            数据日期：<span class="num">{{ sentiment.latest_date }}</span> · 当前后端：<span class="num text-primary">{{ data?.current_backend?.toUpperCase() }}</span>
          </div>
        </div>
        <div style="display: flex; gap: 8px;">
          <button class="btn-glow" @click="router.push('/screener')">🚀 开始智能选股</button>
        </div>
      </div>
    </div>

    <!-- 4 个核心数字（来自 SQLite store） -->
    <el-row :gutter="16" style="margin-top: 16px;" v-if="sqlite">
      <el-col :span="6">
        <div class="metric-card glow-primary">
          <div class="label">📊 全市场股票</div>
          <div class="value text-primary num">{{ stocks?.total?.toLocaleString() }}</div>
          <div class="sub">{{ stocks?.delisted }} 已退市 · {{ stocks?.industries }} 个行业</div>
        </div>
      </el-col>
      <el-col :span="6">
        <div class="metric-card glow-up">
          <div class="label">🕯️ 行情数据</div>
          <div class="value num">{{ (sqlite.bars_count / 10000).toFixed(0) }}<span style="font-size: 14px; color: var(--text-secondary);">万行</span></div>
          <div class="sub">最新 {{ sqlite.latest_bar_date || '—' }} · {{ sqlite.size_mb }} MB</div>
        </div>
      </el-col>
      <el-col :span="6">
        <div class="metric-card">
          <div class="label">⚡ 因子表</div>
          <div class="value num" style="color: var(--color-cyan);">{{ (sqlite.factors_count / 10000).toFixed(0) }}<span style="font-size: 14px; color: var(--text-secondary);">万行</span></div>
          <div class="sub">毫秒级选股 · 最新 {{ sqlite.latest_factor_date || '—' }}</div>
        </div>
      </el-col>
      <el-col :span="6">
        <div class="metric-card">
          <div class="label">🧠 内置选股策略</div>
          <div class="value num" style="color: var(--color-purple);">{{ data?.strategy_summary?.screener_count || 0 }}</div>
          <div class="sub">{{ data?.strategy_summary?.screener_categories?.length || 0 }} 个类别 · 一键执行</div>
        </div>
      </el-col>
    </el-row>

    <!-- 市场情绪 -->
    <div class="tech-card" style="margin-top: 16px; padding: 18px;" v-if="sentiment?.cnt">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px;">
        <div style="font-size: 14px; font-weight: 600;">🌡️ 市场情绪 · {{ sentiment.latest_date }}</div>
        <span class="muted" style="font-size: 11px;">基于全市场 {{ sentiment.cnt }} 只股票当日因子</span>
      </div>

      <el-row :gutter="12">
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">🔴 上涨家数</div>
            <div class="value text-up num">{{ sentiment.up_cnt }}</div>
            <div class="sub">{{ upRatio.toFixed(1) }}%</div>
          </div>
        </el-col>
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">🟢 下跌家数</div>
            <div class="value text-down num">{{ sentiment.down_cnt }}</div>
            <div class="sub">{{ downRatio.toFixed(1) }}%</div>
          </div>
        </el-col>
        <el-col :span="4">
          <div class="metric-card glow-up">
            <div class="label">🚀 涨停</div>
            <div class="value text-up num">{{ sentiment.limit_up }}</div>
            <div class="sub">≥9.5% 涨幅</div>
          </div>
        </el-col>
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">⚠️ 跌停</div>
            <div class="value text-down num">{{ sentiment.limit_down }}</div>
            <div class="sub">≤-9.5% 跌幅</div>
          </div>
        </el-col>
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">📈 站上 MA20</div>
            <div class="value num">{{ sentiment.above_ma20 }}</div>
            <div class="sub">{{ ((sentiment.above_ma20 / sentiment.cnt) * 100).toFixed(1) }}%</div>
          </div>
        </el-col>
        <el-col :span="4">
          <div class="metric-card">
            <div class="label">💰 全市场成交</div>
            <div class="value text-primary num">{{ sentiment.total_amount_yi?.toLocaleString() }}<span style="font-size: 14px;">亿</span></div>
            <div class="sub">{{ sentiment.new_high_60d }} 只 60日新高</div>
          </div>
        </el-col>
      </el-row>

      <!-- 涨跌进度条 -->
      <div style="margin-top: 14px; padding: 8px 0;">
        <div style="display: flex; align-items: center; gap: 8px; font-size: 11px; color: var(--text-secondary); margin-bottom: 6px;">
          <span>红跌绿涨</span>
          <span class="num text-up">{{ sentiment.up_cnt }} 红</span>
          <span style="margin-left: auto;" class="num text-down">{{ sentiment.down_cnt }} 绿</span>
        </div>
        <div style="display: flex; height: 8px; border-radius: 4px; overflow: hidden;">
          <div :style="{ width: `${upRatio}%`, background: 'var(--color-up)' }"></div>
          <div :style="{ width: `${100 - upRatio - downRatio}%`, background: 'var(--bg-elev-2)' }"></div>
          <div :style="{ width: `${downRatio}%`, background: 'var(--color-down)' }"></div>
        </div>
      </div>
    </div>

    <!-- 工作流 -->
    <div class="tech-card" style="margin-top: 16px; padding: 18px;">
      <div style="font-size: 14px; font-weight: 600; margin-bottom: 14px;">🔄 使用流程</div>
      <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px;">
        <div v-for="s in flowSteps" :key="s.i"
             style="position: relative; padding: 14px; background: var(--bg-elev-2); border-radius: 8px; border: 1px solid var(--border);">
          <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
            <div :style="{ width: '24px', height: '24px', borderRadius: '6px', background: s.color, color: '#0a0e1a', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: '12px' }">{{ s.i }}</div>
            <span style="font-size: 18px;">{{ s.icon }}</span>
            <span style="font-weight: 600;">{{ s.t }}</span>
          </div>
          <div class="muted" style="font-size: 12px;">{{ s.d }}</div>
        </div>
      </div>
    </div>

    <!-- 行业 + 实控人 + 交易所分布 -->
    <el-row :gutter="16" style="margin-top: 16px;" v-if="data">
      <el-col :span="8">
        <div class="tech-card" style="padding: 16px;">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
            <span style="font-size: 13px; font-weight: 600;">🏭 热门行业 Top 6</span>
            <el-button size="small" text @click="router.push('/stocks')">查看全部 →</el-button>
          </div>
          <div v-for="it in data.industries_top" :key="it.name" style="display: flex; align-items: center; gap: 8px; padding: 6px 0; border-bottom: 1px dashed var(--border);">
            <span style="flex: 0 0 110px; font-size: 13px;">{{ it.name }}</span>
            <div style="flex: 1; height: 6px; background: var(--bg-elev-2); border-radius: 3px; overflow: hidden;">
              <div :style="{ width: `${(it.count / data.industries_top[0].count * 100)}%`, height: '100%', background: 'var(--gradient-primary)' }"></div>
            </div>
            <span class="num" style="flex: 0 0 50px; text-align: right; font-size: 12px;">{{ it.count }}</span>
          </div>
        </div>
      </el-col>

      <el-col :span="8">
        <div class="tech-card" style="padding: 16px;">
          <div style="font-size: 13px; font-weight: 600; margin-bottom: 10px;">🏛️ 实控人性质</div>
          <div v-for="it in stocks?.controller_types?.slice(0, 6)" :key="it.name"
               style="display: flex; align-items: center; gap: 8px; padding: 6px 0; border-bottom: 1px dashed var(--border);">
            <span style="flex: 0 0 110px; font-size: 13px;">{{ it.name }}</span>
            <div style="flex: 1; height: 6px; background: var(--bg-elev-2); border-radius: 3px; overflow: hidden;">
              <div :style="{ width: `${(it.count / stocks.controller_types[0].count * 100)}%`, height: '100%', background: 'linear-gradient(90deg, #f472b6, #a78bfa)' }"></div>
            </div>
            <span class="num" style="flex: 0 0 50px; text-align: right; font-size: 12px;">{{ it.count }}</span>
          </div>
        </div>
      </el-col>

      <el-col :span="8">
        <div class="tech-card" style="padding: 16px;">
          <div style="font-size: 13px; font-weight: 600; margin-bottom: 10px;">🏦 交易所与板块</div>
          <div v-for="it in stocks?.exchanges" :key="it.name"
               style="display: flex; align-items: center; gap: 8px; padding: 6px 0; border-bottom: 1px dashed var(--border);">
            <span style="flex: 0 0 110px; font-size: 13px;">
              {{ ({SSE:'上交所', SZSE:'深交所', BSE:'北交所'} as any)[it.name] || it.name }}
            </span>
            <div style="flex: 1; height: 6px; background: var(--bg-elev-2); border-radius: 3px; overflow: hidden;">
              <div :style="{ width: `${(it.count / stocks.exchanges[0].count * 100)}%`, height: '100%', background: 'linear-gradient(90deg, #22d3ee, #4ade80)' }"></div>
            </div>
            <span class="num" style="flex: 0 0 50px; text-align: right; font-size: 12px;">{{ it.count }}</span>
          </div>
          <div v-for="it in stocks?.market_types?.slice(0, 4)" :key="`mt-${it.name}`"
               style="display: flex; align-items: center; gap: 8px; padding: 6px 0; border-bottom: 1px dashed var(--border);">
            <span style="flex: 0 0 110px; font-size: 13px;">{{ it.name }}</span>
            <div style="flex: 1; height: 6px; background: var(--bg-elev-2); border-radius: 3px; overflow: hidden;">
              <div :style="{ width: `${(it.count / (stocks.market_types[0]?.count||1) * 100)}%`, height: '100%', background: 'linear-gradient(90deg, #fbbf24, #fb923c)' }"></div>
            </div>
            <span class="num" style="flex: 0 0 50px; text-align: right; font-size: 12px;">{{ it.count }}</span>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 内置 ETF / 头部池 -->
    <div class="tech-card" style="margin-top: 16px; padding: 16px;" v-if="data?.builtin_pools?.length">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
        <div style="font-size: 14px; font-weight: 600;">📦 内置股票池</div>
        <span class="muted">共 {{ data.builtin_pool_summary.pool_count }} 个池 · ETF {{ data.builtin_pool_summary.etf_count }} 只</span>
      </div>
      <el-row :gutter="12">
        <el-col :span="6" v-for="p in data.builtin_pools" :key="p.code" style="margin-bottom: 12px;">
          <div class="tech-card tech-card-hover" style="cursor: pointer; padding: 14px;" @click="router.push('/data')">
            <div style="display: flex; justify-content: space-between; align-items: flex-start;">
              <div>
                <div style="font-size: 12px; font-weight: 500;">{{ p.name }}</div>
                <div class="muted" style="font-size: 10px; margin-top: 2px;">{{ p.code }}</div>
              </div>
              <span class="chip">{{ p.category.toUpperCase() }}</span>
            </div>
            <div style="margin-top: 10px; display: flex; align-items: baseline; gap: 6px;">
              <span class="num" style="font-size: 22px; font-weight: 600;">{{ p.count }}</span>
              <span class="muted">只</span>
              <span class="muted" style="margin-left: auto;">{{ p.market }}</span>
            </div>
          </div>
        </el-col>
      </el-row>
    </div>
  </div>
</template>
