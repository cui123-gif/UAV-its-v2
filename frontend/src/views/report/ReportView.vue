<template>
  <div class="page-card">
    <header class="business-hero report-hero">
      <div class="report-fx" aria-hidden="true">
        <div class="bars">
          <span style="--h:22%;--i:0"></span>
          <span style="--h:34%;--i:1"></span>
          <span style="--h:28%;--i:2"></span>
          <span style="--h:46%;--i:3"></span>
          <span style="--h:62%;--i:4"></span>
          <span style="--h:80%;--i:5"></span>
        </div>
        <svg class="report-spark" viewBox="0 0 260 80">
          <polyline points="4,66 52,54 100,60 148,42 204,26 256,12" />
        </svg>
        <i class="doc doc-a"></i>
        <i class="doc doc-b"></i>
        <i class="stream"></i>
      </div>
      <div>
        <span class="business-hero__eyebrow">UAV-ITS / REPORT CENTER</span>
        <h1>巡检报告中心</h1>
        <p>按时间范围聚合任务、影像与病害数据，输出可导出的巡检报告。</p>
      </div>
      <div class="business-hero__count"><strong>{{ summary?.rows?.length || 0 }}</strong><span>统计任务</span></div>
    </header>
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
.report-hero {
  margin-bottom: 14px;
  border-color: rgba(106, 168, 255, .2);
  background:
    radial-gradient(circle at 82% 18%, rgba(106, 168, 255, .16), transparent 48%),
    linear-gradient(125deg, #0a1730, #0d1f3d 55%, #070f1f);
}
.report-hero::after { content: none; }
.report-hero > div:not(.report-fx) { position: relative; z-index: 2; }
.report-hero .business-hero__count {
  z-index: 2;
  border-color: rgba(106, 168, 255, .3);
  background: rgba(10, 23, 48, .68);
}
.report-hero .business-hero__count strong { color: #6aa8ff; }
.report-hero h1 { letter-spacing: .5px; }

.report-fx { position: absolute; inset: 0; z-index: 0; pointer-events: none; overflow: hidden; }

.report-fx .bars {
  position: absolute;
  right: 185px;
  bottom: 16px;
  height: 92px;
  display: flex;
  align-items: flex-end;
  gap: 7px;
}
.report-fx .bars span {
  position: relative;
  display: block;
  width: 6px;
  height: var(--h);
  border-radius: 1px;
  background: rgba(90, 150, 255, .25);
  overflow: hidden;
}
.report-fx .bars span::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 8%;
  background: linear-gradient(to top, rgba(106, 168, 255, .9), rgba(106, 168, 255, .06));
  animation: report-bar 5s ease-in-out infinite;
  animation-delay: calc(.2s + var(--i) * .2s);
}

.report-fx .report-spark {
  position: absolute;
  right: 205px;
  top: 12px;
  width: 190px;
  height: 58px;
  opacity: .55;
}
.report-fx .report-spark polyline {
  fill: none;
  stroke: #6aa8ff;
  stroke-width: 1.5;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-dasharray: 320;
  stroke-dashoffset: 320;
  animation: report-draw 7s ease-in-out infinite;
}

.report-fx .doc {
  position: absolute;
  width: 54px;
  height: 68px;
  border: 1px solid rgba(110, 168, 255, .25);
  border-radius: 4px;
  background: rgba(106, 168, 255, .025);
}
.report-fx .doc-a { right: 40%; top: 18px; transform: rotate(-6deg); animation: report-doc-a 6s ease-in-out infinite; }
.report-fx .doc-b { right: 32%; top: 42px; transform: rotate(5deg); animation: report-doc-b 5.2s ease-in-out infinite; animation-delay: -1.4s; }

.report-fx .stream {
  position: absolute;
  left: 24%;
  bottom: 16px;
  width: 30%;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(106, 168, 255, .5), transparent);
  opacity: .45;
  animation: report-stream 12s ease-in-out infinite alternate;
}

@keyframes report-bar {
  0%, 100% { height: 8%; }
  55% { height: var(--h); }
}
@keyframes report-draw {
  0% { stroke-dashoffset: 320; opacity: .2; }
  65%, 100% { stroke-dashoffset: 0; opacity: 1; }
}
@keyframes report-doc-a {
  0%, 100% { transform: rotate(-6deg) translateY(0); }
  50% { transform: rotate(-6deg) translateY(-3px); }
}
@keyframes report-doc-b {
  0%, 100% { transform: rotate(5deg) translateY(0); }
  50% { transform: rotate(5deg) translateY(-3px); }
}
@keyframes report-stream {
  0% { transform: translateX(-26px); }
  100% { transform: translateX(26px); }
}

@media (prefers-reduced-motion: reduce) {
  .report-fx .bars span::after,
  .report-fx .report-spark polyline,
  .report-fx .doc,
  .report-fx .stream { animation: none; }
}
@media (max-width: 900px) {
  .report-fx .bars, .report-fx .report-spark, .report-fx .doc { display: none; }
}
</style>
