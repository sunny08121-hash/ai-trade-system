<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, PoolInfo, StrategyRule } from '@/api'
import { ElMessage, ElMessageBox } from 'element-plus'
import StrategyBuilder from '@/components/StrategyBuilder.vue'

const router = useRouter()

// ===== 数据 =====
const accounts = ref<any[]>([])
const tradings = ref<any[]>([])
const selections = ref<any[]>([])
const pipelines = ref<any[]>([])
const pools = ref<PoolInfo[]>([])

async function loadAll() {
  [accounts.value, tradings.value, selections.value, pipelines.value, pools.value] = await Promise.all([
    api.listAccounts(), api.listTradings(), api.listSelections(), api.listPipelines(), api.pools(),
  ])
}
onMounted(loadAll)

// ===== Tab =====
const tab = ref<'pipelines' | 'tradings' | 'selections'>('pipelines')

// ===== 创建交易策略 =====
const tradingDialog = ref(false)
const tradingForm = ref<{ name: string; description: string; rule: StrategyRule | null }>({
  name: '', description: '',
  rule: { type: 'ma_cross', params: { short: 5, long: 20 }, description: '' },
})

function openTrading() {
  tradingForm.value = { name: '', description: '', rule: { type: 'ma_cross', params: { short: 5, long: 20 }, description: '5日均线上穿20日均线时买入，下穿时卖出' } }
  tradingDialog.value = true
}
async function saveTrading() {
  if (!tradingForm.value.name) { ElMessage.warning('请填写策略名'); return }
  if (!tradingForm.value.rule) { ElMessage.warning('请配置策略'); return }
  await api.createTrading(tradingForm.value.name, tradingForm.value.description, tradingForm.value.rule)
  ElMessage.success('已创建')
  tradingDialog.value = false
  tradings.value = await api.listTradings()
}
async function delTrading(t: any) {
  try { await ElMessageBox.confirm(`删除「${t.name}」？`, '确认', { type: 'warning' }) } catch { return }
  await api.deleteTrading(t.id); ElMessage.success('已删除')
  tradings.value = await api.listTradings()
}

// ===== 创建选股策略 =====
const selectionDialog = ref(false)
const selectionForm = ref({
  name: '', description: '',
  pool: 'a_large_cap', max_count: 10,
  use_llm: true,
  llm_desc: 'PE 低于 20、市值超过 1000 亿',
  filters: {} as Record<string, any>,
})

function openSelection() {
  selectionForm.value = { name: '', description: '', pool: 'a_large_cap', max_count: 10, use_llm: true, llm_desc: 'PE 低于 20、市值超过 1000 亿', filters: {} }
  selectionDialog.value = true
}
async function llmParseSelection() {
  ElMessage.info('LLM 解析中...')
  const r = await api.screenerParse(selectionForm.value.llm_desc)
  if (!r.success) { ElMessage.error(r.message); return }
  selectionForm.value.filters = r.filters || {}
  ElMessage.success('解析成功')
}
async function saveSelection() {
  if (!selectionForm.value.name) { ElMessage.warning('请填写选股策略名'); return }
  const body = {
    pool: selectionForm.value.pool,
    filters: selectionForm.value.filters,
    max_count: selectionForm.value.max_count,
  }
  await api.createSelection(selectionForm.value.name, selectionForm.value.description, body)
  ElMessage.success('已创建')
  selectionDialog.value = false
  selections.value = await api.listSelections()
}
async function delSelection(s: any) {
  try { await ElMessageBox.confirm(`删除「${s.name}」？`, '确认', { type: 'warning' }) } catch { return }
  await api.deleteSelection(s.id); ElMessage.success('已删除')
  selections.value = await api.listSelections()
}

// ===== 创建 Pipeline =====
const pipelineDialog = ref(false)
const pipelineForm = ref({
  name: '', description: '',
  account_id: null as number | null,
  selection_mode: 'direct' as 'direct' | 'selection',
  ts_codes: [] as string[],
  selection_id: null as number | null,
  pool: 'a_large_cap',
  trading_ids: [] as number[],
  start_date: '20240101',
  end_date: '20251231',
})

const poolItems = computed(() => pools.value.find(p => p.code === pipelineForm.value.pool)?.items || [])

function openPipeline() {
  pipelineForm.value = {
    name: '', description: '',
    account_id: accounts.value[0]?.id || null,
    selection_mode: 'direct', ts_codes: [], selection_id: null,
    pool: 'a_large_cap',
    trading_ids: [],
    start_date: '20240101', end_date: '20251231',
  }
  pipelineDialog.value = true
}

async function savePipeline() {
  if (!pipelineForm.value.name) { ElMessage.warning('请填写组合名'); return }
  if (!pipelineForm.value.account_id) { ElMessage.warning('请选择账号'); return }
  if (!pipelineForm.value.trading_ids.length) { ElMessage.warning('请至少选一个交易策略'); return }
  if (pipelineForm.value.selection_mode === 'direct' && !pipelineForm.value.ts_codes.length) {
    ElMessage.warning('请选择标的'); return
  }
  if (pipelineForm.value.selection_mode === 'selection' && !pipelineForm.value.selection_id) {
    ElMessage.warning('请选择选股策略'); return
  }
  const body: any = {
    account_id: pipelineForm.value.account_id,
    trading_ids: pipelineForm.value.trading_ids,
    start_date: pipelineForm.value.start_date,
    end_date: pipelineForm.value.end_date,
  }
  if (pipelineForm.value.selection_mode === 'direct') body.ts_codes = pipelineForm.value.ts_codes
  else body.selection_id = pipelineForm.value.selection_id

  await api.createPipeline(pipelineForm.value.name, pipelineForm.value.description, body)
  ElMessage.success('已创建')
  pipelineDialog.value = false
  pipelines.value = await api.listPipelines()
}

async function delPipeline(p: any) {
  try { await ElMessageBox.confirm(`删除「${p.name}」？`, '确认', { type: 'warning' }) } catch { return }
  await api.deletePipeline(p.id); ElMessage.success('已删除')
  pipelines.value = await api.listPipelines()
}

const running = ref<Record<number, boolean>>({})
async function runPipeline(p: any) {
  running.value[p.id] = true
  try {
    const r = await api.runPipeline(p.id)
    ElMessage.success(`运行完成，产出 ${r.run_count} 条结果`)
    router.push('/compare')
  } catch (e: any) {
    ElMessage.error(e.message || '运行失败')
  } finally {
    running.value[p.id] = false
  }
}

function parseBody(j: string): any { try { return JSON.parse(j) } catch { return {} } }
function accountColor(id: number) { return accounts.value.find(a => a.id === id)?.color || '#60a5fa' }
function accountName(id: number) { return accounts.value.find(a => a.id === id)?.name || `#${id}` }
function tradingName(id: number) { return tradings.value.find(t => t.id === id)?.name || `#${id}` }
</script>

<template>
  <div class="page">
    <!-- 头 + tab -->
    <div class="tech-card" style="padding: 16px 18px;">
      <div style="display: flex; gap: 8px; align-items: center;">
        <button :class="['tab-btn', { active: tab === 'pipelines' }]" @click="tab = 'pipelines'">🧬 策略组合 ({{ pipelines.length }})</button>
        <button :class="['tab-btn', { active: tab === 'tradings' }]" @click="tab = 'tradings'">📊 交易策略 ({{ tradings.length }})</button>
        <button :class="['tab-btn', { active: tab === 'selections' }]" @click="tab = 'selections'">🔍 选股策略 ({{ selections.length }})</button>

        <div style="margin-left: auto;">
          <button v-if="tab === 'pipelines'" class="btn-glow" @click="openPipeline">＋ 新建组合</button>
          <button v-else-if="tab === 'tradings'" class="btn-glow" @click="openTrading">＋ 新建交易策略</button>
          <button v-else-if="tab === 'selections'" class="btn-glow" @click="openSelection">＋ 新建选股策略</button>
        </div>
      </div>
    </div>

    <!-- Pipelines -->
    <div v-if="tab === 'pipelines'" style="margin-top: 14px;">
      <el-row :gutter="14">
        <el-col :span="12" v-for="p in pipelines" :key="p.id" style="margin-bottom: 14px;">
          <div class="tech-card tech-card-hover" style="padding: 16px;">
            <div style="display: flex; justify-content: space-between; align-items: flex-start;">
              <div>
                <div style="font-size: 15px; font-weight: 600;">{{ p.name }}</div>
                <div class="muted" style="font-size: 11px; margin-top: 4px;">{{ p.description || '—' }}</div>
              </div>
              <div style="display: flex; gap: 6px;">
                <el-button size="small" type="primary" :loading="running[p.id]" @click="runPipeline(p)">▶ 运行</el-button>
                <el-button size="small" link type="danger" @click="delPipeline(p)">删除</el-button>
              </div>
            </div>

            <div style="margin-top: 12px; display: flex; gap: 8px; flex-wrap: wrap;">
              <template v-if="parseBody(p.body_json).account_id">
                <el-tag>
                  <span class="dot" :style="{ background: accountColor(parseBody(p.body_json).account_id) }"></span>
                  {{ accountName(parseBody(p.body_json).account_id) }}
                </el-tag>
              </template>
              <el-tag v-for="tid in (parseBody(p.body_json).trading_ids || [])" :key="tid" type="info">
                {{ tradingName(tid) }}
              </el-tag>
              <el-tag v-if="parseBody(p.body_json).ts_codes" type="success">
                标的 {{ parseBody(p.body_json).ts_codes.length }} 只
              </el-tag>
              <el-tag v-else-if="parseBody(p.body_json).selection_id" type="warning">
                动态选股
              </el-tag>
              <el-tag>
                {{ parseBody(p.body_json).start_date }} ~ {{ parseBody(p.body_json).end_date }}
              </el-tag>
            </div>
          </div>
        </el-col>
      </el-row>
      <div v-if="pipelines.length === 0" class="muted" style="text-align: center; padding: 40px;">
        还没有策略组合，点右上角 ＋ 新建一个吧
      </div>
    </div>

    <!-- Tradings -->
    <div v-if="tab === 'tradings'" style="margin-top: 14px;">
      <el-row :gutter="12">
        <el-col :span="8" v-for="t in tradings" :key="t.id" style="margin-bottom: 12px;">
          <div class="tech-card tech-card-hover" style="padding: 14px;">
            <div style="display: flex; justify-content: space-between;">
              <div style="font-weight: 600;">{{ t.name }}</div>
              <el-button size="small" link type="danger" @click="delTrading(t)">删除</el-button>
            </div>
            <div class="muted" style="font-size: 11px; margin-top: 4px;">{{ t.description || '—' }}</div>
            <div style="margin-top: 8px;">
              <el-tag size="small">{{ parseBody(t.body_json).type }}</el-tag>
              <el-tag size="small" type="info" v-for="(v,k) in parseBody(t.body_json).params || {}" :key="k" style="margin-left: 4px;">{{ k }}={{ v }}</el-tag>
            </div>
          </div>
        </el-col>
      </el-row>
      <div v-if="tradings.length === 0" class="muted" style="text-align: center; padding: 40px;">
        还没有交易策略
      </div>
    </div>

    <!-- Selections -->
    <div v-if="tab === 'selections'" style="margin-top: 14px;">
      <el-row :gutter="12">
        <el-col :span="8" v-for="s in selections" :key="s.id" style="margin-bottom: 12px;">
          <div class="tech-card tech-card-hover" style="padding: 14px;">
            <div style="display: flex; justify-content: space-between;">
              <div style="font-weight: 600;">{{ s.name }}</div>
              <el-button size="small" link type="danger" @click="delSelection(s)">删除</el-button>
            </div>
            <div class="muted" style="font-size: 11px; margin-top: 4px;">{{ s.description || '—' }}</div>
            <div style="margin-top: 8px;">
              <el-tag size="small">{{ parseBody(s.body_json).pool || 'a_large_cap' }}</el-tag>
              <el-tag size="small" type="info" v-for="(v,k) in parseBody(s.body_json).filters || {}" :key="k" style="margin-left: 4px;">{{ k }}={{ v }}</el-tag>
            </div>
          </div>
        </el-col>
      </el-row>
      <div v-if="selections.length === 0" class="muted" style="text-align: center; padding: 40px;">
        还没有选股策略
      </div>
    </div>

    <!-- ============ 弹窗：新建交易策略 ============ -->
    <el-dialog v-model="tradingDialog" title="新建交易策略" width="80%" top="5vh">
      <el-form label-width="80px">
        <el-form-item label="名称"><el-input v-model="tradingForm.name" placeholder="如：双均线 5/20" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="tradingForm.description" /></el-form-item>
        <el-form-item label="策略">
          <div style="width: 100%;">
            <StrategyBuilder v-model="tradingForm.rule" />
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="tradingDialog = false">取消</el-button>
        <el-button type="primary" @click="saveTrading">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 弹窗：新建选股策略 ============ -->
    <el-dialog v-model="selectionDialog" title="新建选股策略" width="640px">
      <el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="selectionForm.name" placeholder="如：低估值蓝筹" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="selectionForm.description" /></el-form-item>
        <el-form-item label="股票池">
          <el-select v-model="selectionForm.pool" style="width: 100%;">
            <el-option v-for="p in pools" :key="p.code" :label="p.name" :value="p.code" />
          </el-select>
        </el-form-item>
        <el-form-item label="选出几只">
          <el-input-number v-model="selectionForm.max_count" :min="1" :max="100" />
        </el-form-item>
        <el-form-item label="筛选条件">
          <el-input v-model="selectionForm.llm_desc" type="textarea" :rows="2" placeholder="自然语言描述，如：PE 低于 20、市值超过 1000 亿" />
          <el-button size="small" type="primary" style="margin-top: 6px;" @click="llmParseSelection">🧠 LLM 解析</el-button>
        </el-form-item>
        <el-form-item label="过滤项">
          <div style="display: flex; flex-wrap: wrap; gap: 4px;">
            <el-tag v-for="(v,k) in selectionForm.filters" :key="k" type="info">{{ k }} = {{ v }}</el-tag>
            <span v-if="!Object.keys(selectionForm.filters).length" class="muted">还未解析筛选条件</span>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="selectionDialog = false">取消</el-button>
        <el-button type="primary" @click="saveSelection">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 弹窗：新建 Pipeline ============ -->
    <el-dialog v-model="pipelineDialog" title="新建策略组合" width="720px">
      <el-form label-width="100px">
        <el-form-item label="组合名"><el-input v-model="pipelineForm.name" placeholder="如：激进 × 双均线" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="pipelineForm.description" /></el-form-item>
        <el-form-item label="账号">
          <el-select v-model="pipelineForm.account_id" style="width: 100%;" placeholder="选择虚拟账号">
            <el-option v-for="a in accounts" :key="a.id" :label="`${a.name} （¥${a.initial_cash.toLocaleString()}）`" :value="a.id" />
          </el-select>
          <span v-if="!accounts.length" class="muted" style="font-size: 11px;">还没有账号？请先到「虚拟账号」页创建</span>
        </el-form-item>
        <el-form-item label="标的来源">
          <el-radio-group v-model="pipelineForm.selection_mode">
            <el-radio value="direct">直接选标的</el-radio>
            <el-radio value="selection">用选股策略动态生成</el-radio>
          </el-radio-group>
        </el-form-item>
        <template v-if="pipelineForm.selection_mode === 'direct'">
          <el-form-item label="股票池">
            <el-select v-model="pipelineForm.pool" style="width: 100%;">
              <el-option v-for="p in pools" :key="p.code" :label="p.name" :value="p.code" />
            </el-select>
          </el-form-item>
          <el-form-item label="标的">
            <el-select v-model="pipelineForm.ts_codes" multiple filterable collapse-tags collapse-tags-tooltip style="width: 100%;">
              <el-option v-for="it in poolItems" :key="it.ts_code" :label="`${it.ts_code} ${it.name}`" :value="it.ts_code" />
            </el-select>
          </el-form-item>
        </template>
        <template v-else>
          <el-form-item label="选股策略">
            <el-select v-model="pipelineForm.selection_id" style="width: 100%;">
              <el-option v-for="s in selections" :key="s.id" :label="s.name" :value="s.id" />
            </el-select>
          </el-form-item>
        </template>
        <el-form-item label="交易策略">
          <el-select v-model="pipelineForm.trading_ids" multiple style="width: 100%;" placeholder="可多选，每个都会独立执行">
            <el-option v-for="t in tradings" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
          <span class="muted" style="font-size: 11px;">选择多个 → 每个交易策略 × 该账号生成一条独立运行结果</span>
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="起始日"><el-input v-model="pipelineForm.start_date" placeholder="YYYYMMDD" /></el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="结束日"><el-input v-model="pipelineForm.end_date" placeholder="YYYYMMDD" /></el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <template #footer>
        <el-button @click="pipelineDialog = false">取消</el-button>
        <el-button type="primary" @click="savePipeline">保存</el-button>
      </template>
    </el-dialog>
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
.tab-btn:hover { border-color: var(--border-strong); color: var(--text-primary); }
.tab-btn.active {
  background: rgba(96,165,250,0.12);
  border-color: var(--color-primary);
  color: var(--color-primary);
  font-weight: 600;
}
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; margin-right: 4px; }
</style>
