<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { api } from '@/api'
import { ElMessage, ElMessageBox } from 'element-plus'

const loading = ref(false)
const stats = ref<any>(null)
const cfg = reactive<any>({
  backend: 'sqlite',
  doris: { host: '127.0.0.1', port: 9030, http_port: 8030, user: 'root', password: '', database: 'trade_assistant' },
})

const testing = ref<{ sqlite?: any; doris?: any }>({})
const switching = ref(false)
const migrating = ref(false)
const migrateResult = ref<any>(null)
const migrateForm = reactive({ start_date: '', batch_size: 5000, init_schema: true })

async function loadAll() {
  loading.value = true
  try {
    const [c, s] = await Promise.all([api.getStoreConfig(), api.getStoreStats()])
    Object.assign(cfg, c)
    cfg.doris = { ...cfg.doris, ...c.doris }
    stats.value = s
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

async function saveCfg() {
  try {
    await api.saveStoreConfig(cfg)
    ElMessage.success('已保存（未切换后端）')
    await loadAll()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function testConn(target: 'sqlite' | 'doris') {
  testing.value[target] = { ok: false, message: '测试中...' }
  try {
    const body = target === 'sqlite' ? { backend: 'sqlite', doris: cfg.doris } : { backend: 'doris', doris: cfg.doris }
    const r = await api.testStoreConnection(body)
    testing.value[target] = r
    if (r.ok) ElMessage.success(`${target.toUpperCase()} 连通：${r.version} (${r.latency_ms}ms)`)
    else ElMessage.error(r.message)
  } catch (e: any) {
    testing.value[target] = { ok: false, message: e.message }
    ElMessage.error(e.message)
  }
}

async function doSwitch(backend: string) {
  if (backend === stats.value?.current_backend) {
    ElMessage.info('已经是当前后端，无需切换')
    return
  }
  await ElMessageBox.confirm(
    `确定切换行情存储后端为 ${backend.toUpperCase()} 吗？\n\n业务数据（账号/策略/Pipeline）始终在 SQLite，不受影响。`,
    '切换确认',
    { type: 'warning' },
  )
  switching.value = true
  try {
    await api.saveStoreConfig(cfg) // 先保存配置
    const r = await api.switchStoreBackend(backend, true)
    ElMessage.success(`已切换到 ${r.backend.toUpperCase()}`)
    await loadAll()
  } catch (e: any) {
    ElMessage.error('切换失败：' + e.message)
  } finally {
    switching.value = false
  }
}

async function startMigrate() {
  await ElMessageBox.confirm(
    '将把 SQLite 当前的 stocks / snapshots / daily_bars / daily_factors 全量同步到 Doris。\n\n' +
      '过程不阻塞，但会持续占用网络。继续？',
    '迁移到 Doris',
    { type: 'info' },
  )
  migrating.value = true
  migrateResult.value = null
  try {
    const r = await api.migrateToDoris({
      start_date: migrateForm.start_date || undefined,
      batch_size: Number(migrateForm.batch_size) || 5000,
      init_schema: migrateForm.init_schema,
    })
    migrateResult.value = r
    ElMessage.success(`迁移完成，总耗时 ${r.total_took_s}s`)
    await loadAll()
  } catch (e: any) {
    ElMessage.error('迁移失败：' + e.message)
  } finally {
    migrating.value = false
  }
}

onMounted(loadAll)
</script>

<template>
  <div class="page" v-loading="loading">
    <!-- 当前状态 -->
    <div class="tech-card" style="padding: 18px;">
      <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;">
        <div>
          <div style="font-size: 18px; font-weight: 700;">⚙️ 系统设置 · 行情数据库后端</div>
          <div style="font-size: 12px; color: var(--text-secondary); margin-top: 4px;">
            业务元数据（账号 / 策略 / Pipeline）始终在 SQLite。本设置仅影响：
            <span class="num">stocks / stock_snapshots / daily_bars / daily_factors</span>
          </div>
          <div style="font-size: 11px; color: var(--text-secondary); margin-top: 6px;">
            💾 双后端的数据文件都存在本地：SQLite → <code>backend/trade_assistant.db</code>；
            Doris → <code>doris-data/</code>（FE 元数据 + BE 列存数据）。
            重启容器/电脑后数据仍在。运维：<code>./scripts/doris.sh {start|stop|restart|status|stats|backup}</code>
          </div>
        </div>
        <div v-if="stats" style="display: flex; gap: 12px;">
          <div class="metric-card" :style="{ minWidth: '160px', borderColor: stats.current_backend==='sqlite' ? 'var(--color-primary)' : 'var(--border)' }">
            <div class="label">当前后端</div>
            <div class="value" style="font-size: 22px;">{{ stats.current_backend.toUpperCase() }}</div>
            <div class="sub">行情查询走这里</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 双后端对比 -->
    <el-row :gutter="16" style="margin-top: 16px;">
      <el-col :span="12">
        <div class="tech-card" style="padding: 18px;">
          <div style="display: flex; justify-content: space-between; align-items: center;">
            <div style="font-size: 14px; font-weight: 600;">
              🗃️ SQLite
              <el-tag v-if="stats?.current_backend==='sqlite'" type="success" size="small" style="margin-left: 8px;">使用中</el-tag>
            </div>
            <div style="display: flex; gap: 6px;">
              <el-button size="small" @click="testConn('sqlite')">测试</el-button>
              <el-button size="small" type="primary" :loading="switching" @click="doSwitch('sqlite')"
                         :disabled="stats?.current_backend==='sqlite'">切换到 SQLite</el-button>
            </div>
          </div>
          <div style="margin-top: 12px; font-size: 12px; color: var(--text-secondary);">
            轻量、零部署、单文件。适合开发期 / 单人使用 / &lt; 50GB 数据。
          </div>
          <el-descriptions v-if="stats?.sqlite" :column="2" size="small" border style="margin-top: 12px;">
            <el-descriptions-item label="股票数">{{ stats.sqlite.stocks_count?.toLocaleString() }}</el-descriptions-item>
            <el-descriptions-item label="行情行数">{{ stats.sqlite.bars_count?.toLocaleString() }}</el-descriptions-item>
            <el-descriptions-item label="因子行数">{{ stats.sqlite.factors_count?.toLocaleString() }}</el-descriptions-item>
            <el-descriptions-item label="快照行数">{{ stats.sqlite.snapshots_count }}</el-descriptions-item>
            <el-descriptions-item label="最新行情">{{ stats.sqlite.latest_bar_date }}</el-descriptions-item>
            <el-descriptions-item label="最新因子">{{ stats.sqlite.latest_factor_date }}</el-descriptions-item>
            <el-descriptions-item label="DB 大小" :span="2">{{ stats.sqlite.size_mb }} MB</el-descriptions-item>
          </el-descriptions>
          <div v-if="testing.sqlite" style="margin-top: 10px; font-size: 12px;">
            <el-tag size="small" :type="testing.sqlite.ok ? 'success':'danger'">
              {{ testing.sqlite.ok ? '✓' : '✗' }} {{ testing.sqlite.version || testing.sqlite.message }}
            </el-tag>
          </div>
        </div>
      </el-col>

      <el-col :span="12">
        <div class="tech-card" style="padding: 18px;">
          <div style="display: flex; justify-content: space-between; align-items: center;">
            <div style="font-size: 14px; font-weight: 600;">
              🚀 Doris / StarRocks
              <el-tag v-if="stats?.current_backend==='doris'" type="success" size="small" style="margin-left: 8px;">使用中</el-tag>
            </div>
            <div style="display: flex; gap: 6px;">
              <el-button size="small" @click="testConn('doris')">测试</el-button>
              <el-button size="small" type="primary" :loading="switching" @click="doSwitch('doris')"
                         :disabled="stats?.current_backend==='doris'">切换到 Doris</el-button>
            </div>
          </div>
          <div style="margin-top: 12px; font-size: 12px; color: var(--text-secondary);">
            MPP 列存、向量化执行。适合多用户 / 复杂分析 / 千万亿级数据。
            <br/>📁 <span style="color: var(--color-up);">数据已持久化到 <code>doris-data/</code>，重启容器不会丢失。</span>
          </div>

          <el-form :model="cfg.doris" label-width="92px" size="small" style="margin-top: 12px;">
            <el-row :gutter="8">
              <el-col :span="14"><el-form-item label="FE Host"><el-input v-model="cfg.doris.host" placeholder="例如 192.168.1.10" /></el-form-item></el-col>
              <el-col :span="10"><el-form-item label="MySQL端口"><el-input-number v-model="cfg.doris.port" :min="1" :max="65535" controls-position="right" style="width:100%;" /></el-form-item></el-col>
            </el-row>
            <el-row :gutter="8">
              <el-col :span="14"><el-form-item label="HTTP端口"><el-input-number v-model="cfg.doris.http_port" :min="1" :max="65535" controls-position="right" style="width:100%;" /></el-form-item></el-col>
              <el-col :span="10"><el-form-item label="数据库"><el-input v-model="cfg.doris.database" /></el-form-item></el-col>
            </el-row>
            <el-row :gutter="8">
              <el-col :span="12"><el-form-item label="用户"><el-input v-model="cfg.doris.user" /></el-form-item></el-col>
              <el-col :span="12"><el-form-item label="密码"><el-input v-model="cfg.doris.password" type="password" show-password /></el-form-item></el-col>
            </el-row>
            <div style="text-align: right;">
              <el-button size="small" @click="saveCfg">保存配置</el-button>
            </div>
          </el-form>

          <el-descriptions v-if="stats?.doris && stats.doris.stocks_count !== undefined" :column="2" size="small" border style="margin-top: 12px;">
            <el-descriptions-item label="股票数">{{ stats.doris.stocks_count?.toLocaleString() }}</el-descriptions-item>
            <el-descriptions-item label="行情行数">{{ stats.doris.bars_count?.toLocaleString() }}</el-descriptions-item>
            <el-descriptions-item label="因子行数">{{ stats.doris.factors_count?.toLocaleString() }}</el-descriptions-item>
            <el-descriptions-item label="快照行数">{{ stats.doris.snapshots_count }}</el-descriptions-item>
            <el-descriptions-item label="最新行情">{{ stats.doris.latest_bar_date }}</el-descriptions-item>
            <el-descriptions-item label="最新因子">{{ stats.doris.latest_factor_date }}</el-descriptions-item>
          </el-descriptions>
          <div v-else-if="stats?.doris?.ping" style="margin-top: 10px;">
            <el-tag size="small" type="info">未连接：{{ stats.doris.ping.message }}</el-tag>
          </div>
          <div v-else-if="stats?.doris?.error" style="margin-top: 10px;">
            <el-tag size="small" type="warning">{{ stats.doris.error }}</el-tag>
          </div>
          <div v-if="testing.doris" style="margin-top: 10px; font-size: 12px;">
            <el-tag size="small" :type="testing.doris.ok ? 'success':'danger'">
              {{ testing.doris.ok ? '✓' : '✗' }} {{ testing.doris.version || testing.doris.message }}
            </el-tag>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 数据迁移 -->
    <div class="tech-card" style="margin-top: 16px; padding: 18px;">
      <div style="font-size: 14px; font-weight: 600;">📦 数据迁移：SQLite → Doris</div>
      <div style="font-size: 12px; color: var(--text-secondary); margin: 6px 0 12px;">
        把 SQLite 的 stocks / snapshots / daily_bars / daily_factors 全量同步到 Doris（StreamLoad）。
        建议先在 Doris 端创建好集群、再点这里一键搬库。
      </div>
      <el-form :model="migrateForm" label-width="120px" size="small" inline>
        <el-form-item label="起始日期">
          <el-input v-model="migrateForm.start_date" placeholder="20240101，留空=全量" style="width: 160px;" />
        </el-form-item>
        <el-form-item label="批大小">
          <el-input-number v-model="migrateForm.batch_size" :min="500" :max="50000" :step="500" controls-position="right" style="width: 160px;" />
        </el-form-item>
        <el-form-item label="自动建表">
          <el-switch v-model="migrateForm.init_schema" />
        </el-form-item>
        <el-button type="primary" :loading="migrating" @click="startMigrate">开始迁移</el-button>
      </el-form>
      <div v-if="migrateResult" style="margin-top: 14px; padding: 12px; background: var(--bg-input); border-radius: 6px;">
        <div style="font-size: 13px; font-weight: 600;">迁移结果（总耗时 {{ migrateResult.total_took_s }}s）</div>
        <el-table :data="Object.entries(migrateResult.tables).map(([k,v]) => ({ table: k, ...(v as any) }))"
                  size="small" stripe style="margin-top: 8px;">
          <el-table-column prop="table" label="表" width="180" />
          <el-table-column prop="rows" label="迁移行数" width="140" />
          <el-table-column prop="took_s" label="耗时(秒)" width="120" />
          <el-table-column prop="error" label="错误（如有）" />
        </el-table>
      </div>
    </div>
  </div>
</template>
