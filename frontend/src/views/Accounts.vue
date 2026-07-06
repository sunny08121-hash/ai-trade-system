<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '@/api'
import { ElMessage, ElMessageBox } from 'element-plus'

const accounts = ref<any[]>([])
const dialogVisible = ref(false)
const editing = ref<any>(null)

const PRESET_COLORS = ['#60a5fa', '#a78bfa', '#22d3ee', '#fbbf24', '#4ade80', '#f87171', '#10b981', '#ec4899']

const form = ref({
  name: '',
  description: '',
  initial_cash: 100000,
  commission: 0.0003,
  slippage: 0.001,
  stamp_tax: 0.001,
  max_positions: 10,
  max_position_pct: 0.3,
  color: '#60a5fa',
})

async function load() {
  accounts.value = await api.listAccounts()
}

onMounted(load)

function openCreate() {
  editing.value = null
  form.value = {
    name: '', description: '', initial_cash: 100000,
    commission: 0.0003, slippage: 0.001, stamp_tax: 0.001,
    max_positions: 10, max_position_pct: 0.3, color: '#60a5fa',
  }
  dialogVisible.value = true
}

function openEdit(a: any) {
  editing.value = a
  form.value = { ...a }
  dialogVisible.value = true
}

async function save() {
  if (!form.value.name) { ElMessage.warning('请填写账号名'); return }
  if (editing.value) {
    await api.updateAccount(editing.value.id, form.value)
    ElMessage.success('已更新')
  } else {
    await api.createAccount(form.value)
    ElMessage.success('已创建')
  }
  dialogVisible.value = false
  await load()
}

async function del(a: any) {
  try {
    await ElMessageBox.confirm(`确认删除账号「${a.name}」？相关 Pipeline 历史不会被删除`, '删除确认', { type: 'warning' })
    await api.deleteAccount(a.id)
    ElMessage.success('已删除')
    await load()
  } catch {}
}

// 预置 3 个账号方案
const PRESETS = [
  { name: '激进 A', description: '高频小资金试错', initial_cash: 50000, commission: 0.0003, slippage: 0.0015, stamp_tax: 0.001, max_positions: 5, max_position_pct: 0.4, color: '#f87171' },
  { name: '稳健 B', description: '中等仓位 + 严格止盈止损', initial_cash: 200000, commission: 0.0003, slippage: 0.001, stamp_tax: 0.001, max_positions: 10, max_position_pct: 0.2, color: '#4ade80' },
  { name: '保守 C', description: '低换手 + 大仓位长持', initial_cash: 500000, commission: 0.0003, slippage: 0.0005, stamp_tax: 0.001, max_positions: 20, max_position_pct: 0.15, color: '#60a5fa' },
]

async function createPreset(p: any) {
  await api.createAccount(p)
  ElMessage.success(`已创建账号「${p.name}」`)
  await load()
}
</script>

<template>
  <div class="page">
    <!-- 头 -->
    <div class="tech-card" style="padding: 18px;">
      <div style="display: flex; justify-content: space-between; align-items: center;">
        <div>
          <div style="font-size: 16px; font-weight: 600;">💼 虚拟账号管理</div>
          <div class="muted" style="margin-top: 4px;">每个账号有独立资金、手续费、风控配置，支持多账号对比表现</div>
        </div>
        <button class="btn-glow" @click="openCreate">＋ 新建账号</button>
      </div>

      <div v-if="accounts.length === 0" style="margin-top: 18px;">
        <div class="muted" style="font-size: 12px; margin-bottom: 8px;">还没有账号？快速创建预置方案：</div>
        <div style="display: flex; gap: 10px;">
          <div v-for="p in PRESETS" :key="p.name" class="preset-card" @click="createPreset(p)">
            <div style="display: flex; align-items: center; gap: 8px;">
              <span class="dot" :style="{ background: p.color }"></span>
              <span style="font-weight: 600;">{{ p.name }}</span>
            </div>
            <div class="muted" style="font-size: 11px; margin-top: 6px;">{{ p.description }}</div>
            <div class="num" style="font-size: 16px; margin-top: 8px;">¥{{ p.initial_cash.toLocaleString() }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 账号列表 -->
    <el-row :gutter="14" style="margin-top: 14px;" v-if="accounts.length">
      <el-col :span="8" v-for="a in accounts" :key="a.id" style="margin-bottom: 14px;">
        <div class="tech-card tech-card-hover" style="padding: 16px; border-left: 3px solid;" :style="{ borderLeftColor: a.color }">
          <div style="display: flex; justify-content: space-between; align-items: flex-start;">
            <div>
              <div style="display: flex; align-items: center; gap: 8px;">
                <span class="dot" :style="{ background: a.color }"></span>
                <span style="font-size: 15px; font-weight: 600;">{{ a.name }}</span>
              </div>
              <div class="muted" style="font-size: 11px; margin-top: 4px;">{{ a.description || '—' }}</div>
            </div>
            <div style="display: flex; gap: 4px;">
              <el-button size="small" link @click="openEdit(a)">编辑</el-button>
              <el-button size="small" link type="danger" @click="del(a)">删除</el-button>
            </div>
          </div>

          <div style="margin-top: 16px;">
            <div class="num" style="font-size: 26px; font-weight: 600; color: var(--text-primary);">
              ¥{{ a.initial_cash.toLocaleString() }}
            </div>
            <div class="muted" style="font-size: 11px;">初始资金</div>
          </div>

          <el-row :gutter="8" style="margin-top: 12px;">
            <el-col :span="12">
              <div style="background: var(--bg-elev-2); padding: 8px 10px; border-radius: 6px;">
                <div class="muted" style="font-size: 10px;">手续费率</div>
                <div class="num" style="font-size: 13px;">{{ (a.commission * 100).toFixed(3) }}%</div>
              </div>
            </el-col>
            <el-col :span="12">
              <div style="background: var(--bg-elev-2); padding: 8px 10px; border-radius: 6px;">
                <div class="muted" style="font-size: 10px;">滑点</div>
                <div class="num" style="font-size: 13px;">{{ (a.slippage * 100).toFixed(2) }}%</div>
              </div>
            </el-col>
            <el-col :span="12" style="margin-top: 8px;">
              <div style="background: var(--bg-elev-2); padding: 8px 10px; border-radius: 6px;">
                <div class="muted" style="font-size: 10px;">最大持仓数</div>
                <div class="num" style="font-size: 13px;">{{ a.max_positions }}</div>
              </div>
            </el-col>
            <el-col :span="12" style="margin-top: 8px;">
              <div style="background: var(--bg-elev-2); padding: 8px 10px; border-radius: 6px;">
                <div class="muted" style="font-size: 10px;">单标的上限</div>
                <div class="num" style="font-size: 13px;">{{ (a.max_position_pct * 100).toFixed(0) }}%</div>
              </div>
            </el-col>
          </el-row>
        </div>
      </el-col>
    </el-row>

    <!-- 编辑对话框 -->
    <el-dialog v-model="dialogVisible" :title="editing ? '编辑账号' : '新建账号'" width="560px">
      <el-form label-width="100px">
        <el-form-item label="账号名">
          <el-input v-model="form.name" placeholder="如：激进策略 A" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" placeholder="可选" />
        </el-form-item>
        <el-form-item label="初始资金">
          <el-input-number v-model="form.initial_cash" :min="1000" :step="10000" style="width: 100%;" />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="手续费率">
              <el-input-number v-model="form.commission" :min="0" :max="0.01" :step="0.0001" :precision="4" style="width: 100%;" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="滑点">
              <el-input-number v-model="form.slippage" :min="0" :max="0.01" :step="0.0001" :precision="4" style="width: 100%;" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="印花税">
              <el-input-number v-model="form.stamp_tax" :min="0" :max="0.01" :step="0.0001" :precision="4" style="width: 100%;" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="最大持仓">
              <el-input-number v-model="form.max_positions" :min="1" :max="100" style="width: 100%;" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="单仓上限">
          <el-slider v-model="form.max_position_pct" :min="0.05" :max="1" :step="0.05" show-input />
        </el-form-item>
        <el-form-item label="标识色">
          <div style="display: flex; gap: 8px;">
            <div v-for="c in PRESET_COLORS" :key="c"
                 @click="form.color = c"
                 :style="{
                   width: '28px', height: '28px', borderRadius: '6px', background: c, cursor: 'pointer',
                   border: form.color === c ? '2px solid white' : '2px solid transparent',
                   boxShadow: form.color === c ? `0 0 8px ${c}` : 'none',
                 }"></div>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; box-shadow: 0 0 8px currentColor; }
.preset-card {
  flex: 1;
  background: var(--bg-elev-2);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 14px;
  cursor: pointer;
  transition: all 0.15s;
}
.preset-card:hover {
  border-color: var(--color-primary);
  transform: translateY(-2px);
  box-shadow: var(--shadow-glow);
}
</style>
