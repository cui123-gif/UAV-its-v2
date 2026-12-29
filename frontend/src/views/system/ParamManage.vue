<template>
  <main class="system-page">
    <SystemPageHeader index="03" title="运行参数" description="查看参数的实际生效值和来源，按允许范围调整阈值。保存后新的请求立即读取更新值。" :badge="`运行参数 ${rows.length} 项`" />
  <div class="page-card">
    <el-alert type="info" :closable="false" show-icon style="margin-bottom:14px"
              title="参数按请求实时读取，保存后无需重启服务"
              description="推理阈值、上传上限、建单复核门槛在每次请求时取当前值；审计日志保留期在应用启动与手动清理时执行。" />

    <div class="toolbar">
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <el-button :icon="Delete" :loading="purging" @click="onPurge">按保留期清理日志</el-button>
      <span class="muted">仅列出真正接入运行逻辑的参数，区间外的值后端会直接拒绝</span>
    </div>

    <el-table :data="rows" size="small" border>
      <el-table-column label="参数键" width="200">
        <template #default="{ row }">
          <div class="param-key">{{ row.param_key }}</div>
          <el-tag size="small" :type="row.consumers ? 'primary' : 'info'" effect="plain">
            {{ row.consumers || '未接入' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="说明与生效范围" min-width="280">
        <template #default="{ row }">
          <div>{{ row.description }}</div>
          <div class="effect">{{ row.effect || '仅登记，不参与运行决策' }}</div>
        </template>
      </el-table-column>
      <el-table-column label="取值范围" width="150">
        <template #default="{ row }">
          <span v-if="row.consumers">{{ rangeText(row) }}</span>
          <span v-else class="muted">—</span>
        </template>
      </el-table-column>
      <el-table-column label="编辑" width="210">
        <template #default="{ row }">
          <template v-if="row.consumers">
            <el-input-number v-model="drafts[row.param_key]" size="small" style="width:118px"
                             :min="row.min" :max="row.max" :step="row.step"
                             :precision="row.type === 'int' ? 0 : 2" controls-position="right" />
            <el-button link type="primary" style="margin-left:6px"
                       :disabled="!changed(row)" :loading="saving === row.param_key"
                       @click="onSave(row)">保存</el-button>
          </template>
          <span v-else class="muted">只读</span>
        </template>
      </el-table-column>
      <el-table-column label="当前生效值" width="150">
        <template #default="{ row }">
          <div class="effective">{{ row.effective_value }}{{ row.unit }}</div>
          <el-tag size="small" :type="sourceType(row.value_source)" effect="plain">
            {{ row.value_source }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="updated_at" label="更新时间" width="150" />
      <template #empty><div class="muted" style="padding:16px 0">尚未初始化系统参数</div></template>
    </el-table>
  </div>
  </main>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Refresh } from '@element-plus/icons-vue'
import { systemApi } from '@/api/business'
import SystemPageHeader from '@/components/system/SystemPageHeader.vue'

const rows = ref([])
const drafts = reactive({})
const saving = ref('')
const purging = ref(false)

function rangeText(row) {
  const unit = row.unit || ''
  return `${row.min}${unit} ~ ${row.max}${unit}，步长 ${row.step}${unit}`
}

function sourceType(source) {
  if (source === '系统参数') return 'success'
  if (source.startsWith('环境变量')) return 'warning'
  return 'info'
}

function changed(row) {
  const next = drafts[row.param_key]
  return next !== null && next !== undefined && String(next) !== String(row.param_value)
}

async function load() {
  rows.value = await systemApi.params()
  rows.value.forEach((row) => {
    if (row.consumers) drafts[row.param_key] = Number(row.param_value ?? row.effective_value)
  })
}

async function onSave(row) {
  saving.value = row.param_key
  try {
    await systemApi.setParam(row.param_key, String(drafts[row.param_key]))
    ElMessage.success(`${row.param_key} 已生效`)
    await load()
  } finally {
    saving.value = ''
  }
}

async function onPurge() {
  try {
    await ElMessageBox.confirm(
      '将按 log_retention_months 删除超期审计日志，删除后不可恢复。', '清理审计日志',
      { type: 'warning', confirmButtonText: '清理', cancelButtonText: '取消' })
  } catch {
    return
  }
  purging.value = true
  try {
    const result = await systemApi.purgeLogs()
    ElMessage.success(`已删除 ${result.deleted} 条（保留 ${result.months} 个月，早于 ${result.cutoff}）`)
    await load()
  } finally {
    purging.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.param-key { font-family: var(--el-font-family-mono, monospace); margin-bottom: 4px; }
.effect { color: var(--el-text-color-secondary); font-size: 12px; margin-top: 2px; }
.effective { font-weight: 600; margin-bottom: 4px; }
</style>
