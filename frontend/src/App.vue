<script setup lang="ts">
import { RouterView, useRoute, useRouter } from 'vue-router'
import { computed } from 'vue'

const route = useRoute()
const router = useRouter()
const active = computed(() => '/' + (route.path.split('/')[1] || 'dashboard'))
const go = (p: string) => router.push(p)
</script>

<template>
  <el-container style="height: 100vh; background: var(--bg-base);">
    <el-aside width="220px" style="background: var(--bg-elev-1); border-right: 1px solid var(--border);">
      <div class="brand">
        <div class="brand-logo">⚡</div>
        <div>
          <div class="brand-name">AI Trade</div>
          <div class="brand-sub">QUANT ASSISTANT</div>
        </div>
      </div>
      <el-menu
        :default-active="active"
        @select="go"
        style="border-right: none; padding-top: 8px;"
      >
        <el-menu-item index="/dashboard">
          <el-icon><Odometer /></el-icon><span>仪表盘</span>
        </el-menu-item>
        <el-menu-item index="/data">
          <el-icon><Coin /></el-icon><span>数据中心</span>
        </el-menu-item>
        <el-menu-item index="/stocks">
          <el-icon><Tickets /></el-icon><span>股票池</span>
        </el-menu-item>
        <el-menu-item index="/screener">
          <el-icon><Search /></el-icon><span>智能选股</span>
        </el-menu-item>
        <el-menu-item index="/strategy">
          <el-icon><MagicStick /></el-icon><span>策略配置</span>
        </el-menu-item>
        <el-menu-item index="/backtest">
          <el-icon><DataLine /></el-icon><span>快速回测</span>
        </el-menu-item>
        <el-menu-item index="/neural">
          <el-icon><Cpu /></el-icon><span>神经网络实验室</span>
        </el-menu-item>

        <div style="padding: 12px 16px 4px;">
          <div style="height: 1px; background: var(--border);"></div>
          <div class="muted" style="font-size: 10px; letter-spacing: 1px; margin-top: 10px;">⚡ ADVANCED</div>
        </div>

        <el-menu-item index="/accounts">
          <el-icon><Wallet /></el-icon><span>虚拟账号</span>
        </el-menu-item>
        <el-menu-item index="/pipelines">
          <el-icon><Connection /></el-icon><span>策略组合</span>
        </el-menu-item>
        <el-menu-item index="/compare">
          <el-icon><TrendCharts /></el-icon><span>多账号对比</span>
        </el-menu-item>
        <el-menu-item index="/settings">
          <el-icon><Tools /></el-icon><span>系统设置</span>
        </el-menu-item>
      </el-menu>

      <div style="position: absolute; bottom: 16px; left: 16px; right: 16px; display: none;">
        <div class="tech-card" style="padding: 12px;">
          <div class="muted" style="font-size: 10px; letter-spacing: 1px;">⚡ POWERED BY</div>
          <div style="margin-top: 4px; font-size: 12px; color: var(--text-secondary);">
            Qwen3-235B · 多源行情<br/>
            FastAPI · Vue3
          </div>
        </div>
      </div>
    </el-aside>
    <el-container>
      <el-header class="app-header">
        <div style="display: flex; align-items: center; gap: 12px;">
          <span style="color: var(--color-primary); font-weight: 600;">{{ route.meta?.title || '' }}</span>
          <span style="width: 4px; height: 4px; background: var(--color-up); border-radius: 50%; box-shadow: 0 0 6px var(--color-up); animation: pulse 2s infinite;"></span>
          <span class="muted">实时·多源·AI 驱动</span>
        </div>
        <div style="margin-left: auto; display: flex; gap: 12px; align-items: center;">
          <span class="muted">基于 Tushare · 腾讯 · 新浪 · Qwen3</span>
        </div>
      </el-header>
      <el-main style="padding: 0;">
        <RouterView />
      </el-main>
    </el-container>
  </el-container>
</template>

<style>
@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}
</style>
