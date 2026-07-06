<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, StrategyRule } from '@/api'
import { ElMessage } from 'element-plus'
import StrategyBuilder from '@/components/StrategyBuilder.vue'

const tab = ref<'builder' | 'nlp' | 'templates'>('builder')

// ---------- 通用：解析后的策略 ----------
const rule = ref<StrategyRule | null>({ type: 'ma_cross', params: { short: 5, long: 20 }, description: '5日均线上穿20日均线时买入，下穿时卖出' })
const name = ref('')

async function doSave() {
  if (!rule.value) { ElMessage.warning('请先配置策略'); return }
  if (!name.value) { ElMessage.warning('请填写策略名'); return }
  await api.saveStrategy(name.value, rule.value.description || '', rule.value)
  ElMessage.success('保存成功')
  name.value = ''
}

// ---------- NLP Tab ----------
const desc = ref('5日均线上穿20日均线时买入，下穿时卖出')
const samples = [
  '5日均线上穿20日均线时买入，下穿时卖出',
  'RSI 14 低于 30 买入，高于 70 卖出',
  'MACD 金叉买入，死叉卖出',
  '布林带 20 2 触下轨买入，触上轨卖出',
  '突破 20 日新高买入，跌破新低卖出',
  '网格交易，区间 ±10%，10 格',
  '波段：从近期高点回撤 10% 买入，反弹 5% 卖出',
  '海龟交易：突破 20 日高买入，跌破 10 日低卖出',
  '每 20 个交易日定投 1000 元',
]

async function doParse() {
  const r = await api.parse(desc.value)
  if (!r.success) { ElMessage.warning(r.message); return }
  rule.value = r.rule
  ElMessage.success('关键词解析成功')
}

async function doParseLlm() {
  ElMessage.info('LLM 解析中（Qwen3-235B）...')
  const r = await api.parseLlm(desc.value)
  if (!r.success) { ElMessage.error(r.message); return }
  rule.value = r.rule
  ElMessage.success('LLM 解析成功')
}

// ---------- Templates Tab ----------
const templates = ref<any[]>([])
onMounted(async () => { templates.value = await api.templates() })

function applyTemplate(t: any) {
  rule.value = { type: t.type, params: t.params, description: t.description }
  name.value = t.name
  ElMessage.success(`已套用：${t.name}`)
  tab.value = 'builder'  // 切到构建器，可继续微调
}

const grouped = computed(() => {
  const m: Record<string, any[]> = {}
  for (const t of templates.value) {
    if (!m[t.category]) m[t.category] = []
    m[t.category].push(t)
  }
  return m
})

const categoryColor: Record<string, string> = {
  '趋势': '#60a5fa', '震荡': '#fbbf24', '网格': '#22d3ee', '定投': '#4ade80', '基准': '#a78bfa',
  '动量': '#f472b6', '量价': '#fb923c', '风控': '#ef4444', 'A 股战法': '#f43f5e',
}

function syncFromNlp() {
  // 切到 builder，让构建器接管
  tab.value = 'builder'
}
</script>

<template>
  <div class="page">
    <!-- Tab 切换 -->
    <div class="tech-card" style="padding: 16px 18px; margin-bottom: 16px;">
      <div style="display: flex; gap: 8px; align-items: center;">
        <button :class="['tab-btn', { active: tab === 'builder' }]" @click="tab = 'builder'">
          🎛 可视化构建器
        </button>
        <button :class="['tab-btn', { active: tab === 'nlp' }]" @click="tab = 'nlp'">
          🧠 自然语言
        </button>
        <button :class="['tab-btn', { active: tab === 'templates' }]" @click="tab = 'templates'">
          📚 默认模板库
        </button>

        <div style="margin-left: auto; display: flex; gap: 10px; align-items: center;">
          <el-input v-model="name" placeholder="策略名（保存用）" style="width: 220px;" size="default" />
          <el-button type="primary" @click="doSave">💾 保存策略</el-button>
        </div>
      </div>
    </div>

    <!-- 可视化构建器 -->
    <div v-if="tab === 'builder'" class="tech-card" style="padding: 18px;">
      <StrategyBuilder v-model="rule" />
    </div>

    <!-- 自然语言 -->
    <div v-else-if="tab === 'nlp'" class="tech-card" style="padding: 18px;">
      <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 12px;">
        <span style="font-size: 14px; font-weight: 600;">🧠 自然语言策略</span>
        <span class="muted">关键词解析（即时）/ LLM 解析（更智能，Qwen3-235B）</span>
      </div>

      <div class="muted" style="margin-bottom: 6px;">💡 示例：</div>
      <div style="display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px;">
        <span v-for="s in samples" :key="s" class="chip" @click="desc = s">{{ s }}</span>
      </div>

      <el-input v-model="desc" type="textarea" :rows="3" placeholder="例如：5日均线上穿20日均线时买入，下穿时卖出" />

      <div style="display: flex; gap: 10px; margin-top: 14px; align-items: center;">
        <el-button type="primary" @click="doParse">⚡ 关键词解析</el-button>
        <el-button @click="doParseLlm" style="background: var(--gradient-up); border: none; color: white;">🧠 LLM 解析（Qwen3-235B）</el-button>
        <el-button @click="syncFromNlp" v-if="rule">→ 跳转到构建器微调</el-button>
      </div>

      <!-- 结果预览 -->
      <div v-if="rule" style="margin-top: 16px;">
        <div class="muted" style="font-size: 11px; margin-bottom: 6px;">解析结果（可在构建器中精调）：</div>
        <el-row :gutter="12">
          <el-col :span="6">
            <div class="metric-card glow-primary">
              <div class="label">类型</div>
              <div class="value text-primary" style="font-size: 18px;">{{ rule.type }}</div>
            </div>
          </el-col>
          <el-col :span="18">
            <div class="metric-card">
              <div class="label">参数</div>
              <div style="margin-top: 8px; display: flex; flex-wrap: wrap; gap: 6px;">
                <el-tag v-for="(v, k) in rule.params" :key="k">{{ k }} = {{ v }}</el-tag>
              </div>
              <div class="sub" style="margin-top: 10px;">📝 {{ rule.description }}</div>
            </div>
          </el-col>
        </el-row>
      </div>
    </div>

    <!-- 模板库 -->
    <div v-else-if="tab === 'templates'" class="tech-card" style="padding: 18px;">
      <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 14px;">
        <el-icon style="color: var(--color-primary);"><MagicStick /></el-icon>
        <span style="font-weight: 600; font-size: 14px;">📚 默认策略库（点击套用 → 自动跳转构建器）</span>
        <span class="muted" style="margin-left: auto;">{{ templates.length }} 个内置策略</span>
      </div>

      <div v-for="(list, cat) in grouped" :key="cat" style="margin-bottom: 14px;">
        <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
          <span :style="{ width: '3px', height: '14px', background: categoryColor[cat], borderRadius: '2px' }"></span>
          <span style="font-size: 12px; font-weight: 600; color: var(--text-secondary); letter-spacing: 1px;">{{ cat.toUpperCase() }}</span>
        </div>
        <el-row :gutter="10">
          <el-col :span="6" v-for="t in list" :key="t.key" style="margin-bottom: 10px;">
            <div class="tech-card tech-card-hover" style="padding: 12px; cursor: pointer; height: 100%;" @click="applyTemplate(t)">
              <div style="display: flex; justify-content: space-between; align-items: center;">
                <span style="font-size: 13px; font-weight: 600;">{{ t.name }}</span>
                <span class="chip" :style="{ borderColor: categoryColor[cat], color: categoryColor[cat] }">{{ t.type }}</span>
              </div>
              <div class="muted" style="font-size: 11px; margin-top: 6px; line-height: 1.5; height: 32px; overflow: hidden;">
                {{ t.description }}
              </div>
            </div>
          </el-col>
        </el-row>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tab-btn {
  padding: 8px 16px;
  background: var(--bg-elev-2);
  border: 1px solid var(--border);
  border-radius: 6px;
  color: var(--text-secondary);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}
.tab-btn:hover {
  border-color: var(--border-strong);
  color: var(--text-primary);
}
.tab-btn.active {
  background: rgba(96,165,250,0.12);
  border-color: var(--color-primary);
  color: var(--color-primary);
  font-weight: 600;
}
</style>
