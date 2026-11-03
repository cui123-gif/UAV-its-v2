<template>
  <div class="page-card">
    <div class="toolbar">
      <el-date-picker v-model="range" type="daterange" value-format="YYYY-MM-DD"
                      start-placeholder="开始日期" end-placeholder="结束日期" @change="load" />
      <el-button type="primary" :icon="Search" @click="load">统计</el-button>
      <el-button v-if="auth.can('report:export')" :icon="Download" @click="onExport">导出 xlsx</el-button>
      <span class="muted">报告数据全部来自数据库真实聚合，无数据时不会填充任何示例值</span>
    </div>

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
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Download, Search } from '@element-plus/icons-vue'
import { reportApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const range = ref([])
const summary = ref(null)
const auth = useAuthStore()

async function load() {
  const p = {}
  if (range.value?.length === 2) { p.start = range.value[0]; p.end = range.value[1] }
  summary.value = await reportApi.summary(p)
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

onMounted(load)
</script>
