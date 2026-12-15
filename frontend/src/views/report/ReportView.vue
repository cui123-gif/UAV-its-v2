<template>
  <div class="page-card">
    <div class="toolbar">
      <el-date-picker v-model="range" type="daterange" value-format="YYYY-MM-DD"
                      start-placeholder="开始日期" end-placeholder="结束日期" @change="load" />
      <el-button type="primary" :icon="Search" @click="load">统计</el-button>
      <el-button v-if="auth.can('report:export')" :icon="Download" @click="onExport">导出 xlsx</el-button>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <el-button-group size="small">
        <el-button @click="setQuickRange('week')">本周</el-button>
        <el-button @click="setQuickRange('month')">本月</el-button>
        <el-button @click="setQuickRange('quarter')">本季</el-button>
      </el-button-group>
      <span class="muted">报告数据全部来自数据库真实聚合，无数据时不会填充任何示例值</span>
    </div>

    <div v-if="loading" class="report-loading">
      <el-skeleton :rows="6" animated />
    </div>
    <div v-else-if="loadError" class="crud-error">
      <span>报告数据加载失败，请</span>
      <el-button link type="primary" @click="load">重试</el-button>
    </div>
    <template v-else>
    <div class="stat-grid" v-if="summary">
      <div class="stat-card"><div class="label">巡检任务数</div><div class="value">{{ summary.task_count }}</div></div>
      <div class="stat-card ok"><div class="label">影像总数</div>
        <div class="value">{{ summary.rows.reduce((s, r) => s + r.image_count, 0) }}</div></div>
      <div class="stat-card warn"><div class="label">检出病害</div>
        <div class="value">{{ summary.total_detections }}</div></div>
      <div class="stat-card danger"><div class="label">Ⅲ/Ⅳ 级</div>
        <div class="value">{{ summary.rows.reduce((s, r) => s + (r.levels[3] || 0) + (r.levels[4] || 0), 0) }}</div></div>
    </div>

    <el-table :data="summary?.rows || []" size="small" border style="margin-top:14px">
      <el-table-column label="任务编号" width="150">
        <template #default="{ row }">{{ row.task.code }}</template>
      </el-table-column>
      <el-table-column label="任务名称"><template #default="{ row }">{{ row.task.name }}</template></el-table-column>
      <el-table-column label="状态" width="100"><template #default="{ row }">{{ row.task.status }}</template></el-table-column>
      <el-table-column prop="image_count" label="影像数" width="80" />
      <el-table-column prop="detection_count" label="检出病害" width="90" />
      <el-table-column label="Ⅰ级" width="60"><template #default="{ row }">{{ row.levels[1] || 0 }}</template></el-table-column>
      <el-table-column label="Ⅱ级" width="60"><template #default="{ row }">{{ row.levels[2] || 0 }}</template></el-table-column>
      <el-table-column label="Ⅲ级" width="60"><template #default="{ row }">{{ row.levels[3] || 0 }}</template></el-table-column>
      <el-table-column label="Ⅳ级" width="60"><template #default="{ row }">{{ row.levels[4] || 0 }}</template></el-table-column>
      <el-table-column prop="order_count" label="工单数" width="80" />
      <el-table-column prop="closed_count" label="已闭环" width="80" />
      <template #empty><div class="muted" style="padding:16px 0">请选择时间范围后点击统计</div></template>
    </el-table>
    </template>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Download, Refresh, Search } from '@element-plus/icons-vue'
import { reportApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const range = ref([])
const summary = ref(null)
const loading = ref(false)
const loadError = ref(false)
const auth = useAuthStore()

async function load() {
  loading.value = true
  loadError.value = false
  try {
    const p = {}
    if (range.value?.length === 2) { p.start = range.value[0]; p.end = range.value[1] }
    summary.value = await reportApi.summary(p)
  } catch {
    loadError.value = true
  } finally {
    loading.value = false
  }
}

function setQuickRange(type) {
  const now = new Date()
  const end = now.toISOString().slice(0, 10)
  let start
  if (type === 'week') {
    const d = new Date(now)
    d.setDate(d.getDate() - d.getDay() + 1)
    start = d.toISOString().slice(0, 10)
  } else if (type === 'month') {
    start = new Date(now.getFullYear(), now.getMonth(), 1).toISOString().slice(0, 10)
  } else {
    start = new Date(now.getFullYear(), Math.floor(now.getMonth() / 3) * 3, 1).toISOString().slice(0, 10)
  }
  range.value = [start, end]
  load()
}

async function onExport() {
  const p = {}
  if (range.value?.length === 2) { p.start = range.value[0]; p.end = range.value[1] }
  if (!summary.value?.rows?.length) return ElMessage.warning('当前范围内没有可导出的数据')
  try {
    const blob = await reportApi.export(p)
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `巡检报告_${new Date().toISOString().slice(0, 10)}.xlsx`
    anchor.click()
    URL.revokeObjectURL(url)
  } catch { /* 请求层展示错误 */ }
}

onMounted(() => {
  setQuickRange('month')
})
</script>

<style scoped>
.report-loading { padding: 20px 0; }
</style>
