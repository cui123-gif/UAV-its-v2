<template>
  <main class="viewer-home business-page">
    <header class="business-hero viewer-home__hero">
      <div class="viewer-home__intro">
        <span class="viewer-home__eyebrow">DATA VISUALIZATION · LIVE INSPECTION</span>
        <h1>巡检数据可视化中心</h1>
        <p>实时汇总巡检任务、影像采集、病害检出与工单进展；只读视角不提供修改操作。</p>
        <nav class="viewer-home__links" aria-label="只读查看入口">
          <RouterLink to="/workload">每日工作量 <span aria-hidden="true">→</span></RouterLink>
          <RouterLink to="/screen">可视化大屏 <span aria-hidden="true">→</span></RouterLink>
          <RouterLink to="/campus-map">校园卫星地图 <span aria-hidden="true">→</span></RouterLink>
        </nav>
      </div>
      <div class="viewer-home__status">
        <span class="viewer-home__signal" :class="statusTone"><i aria-hidden="true" />{{ connectionText }}</span>
        <strong>{{ clockText }}</strong>
        <small>数据更新 {{ updatedText }}</small>
        <div class="viewer-home__actions">
          <button type="button" :aria-pressed="autoRefresh" @click="toggleAutoRefresh">
            <el-icon><component :is="autoRefresh ? VideoPause : VideoPlay" /></el-icon>
            {{ autoRefresh ? '自动刷新中' : '自动刷新已暂停' }}
          </button>
          <button type="button" :disabled="loading" @click="refresh">
            <el-icon :class="{ 'is-spinning': loading }"><Refresh /></el-icon>
            {{ loading ? '加载中' : '立即刷新' }}
          </button>
        </div>
      </div>
    </header>

    <div v-if="!loading && data.unavailable.length" class="viewer-home__notice" role="status">
      <el-icon><Warning /></el-icon>
      <span>{{ failedSources }}暂不可用，其余数据仍可查看。</span>
      <button type="button" @click="refresh">重新加载</button>
    </div>

    <section aria-labelledby="viewer-today-title">
      <div class="viewer-home__section-head">
        <div>
          <h2 id="viewer-today-title">今日工作量</h2>
          <p>{{ todayLabel }} · 按真实发生时间统计，未产生记录的工作项为 0</p>
        </div>
        <RouterLink class="viewer-home__more" to="/workload">查看每日明细 <span aria-hidden="true">→</span></RouterLink>
      </div>
      <div class="viewer-home__today">
        <article v-for="series in workloadSeries" :key="series.key" class="viewer-home__today-card" :style="{ '--tone': series.color }">
          <span class="viewer-home__today-label">{{ series.label }}</span>
          <strong>{{ todayRow ? formatNumber(todayRow[series.key]) : '—' }}</strong>
          <small>{{ series.unit }} · 近 {{ recentWorkload.length || 7 }} 日 {{ formatNumber(weekTotals[series.key]) }}</small>
        </article>
      </div>
    </section>

    <section class="viewer-home__cumulative" aria-label="累计巡检指标">
      <div v-for="metric in cumulativeMetrics" :key="metric.key">
        <span>{{ metric.label }}</span>
        <strong>{{ metric.value === null ? '—' : formatNumber(metric.value) }}</strong>
        <small>{{ metric.unit }} · {{ metric.hint }}</small>
      </div>
    </section>

    <div class="viewer-home__grid">
      <section class="business-panel viewer-home__panel viewer-home__chart-panel" aria-labelledby="viewer-workload-chart-title">
        <header class="viewer-home__panel-head">
          <div>
            <h2 id="viewer-workload-chart-title">近 7 日工作量</h2>
            <p>完成任务、上传影像、检出病害与新建工单按日汇总</p>
          </div>
          <RouterLink class="viewer-home__link" to="/workload">全部周期 <span aria-hidden="true">→</span></RouterLink>
        </header>
        <div v-if="recentWorkload.length" class="viewer-home__chart">
          <div class="viewer-home__chart-bars" role="img" :aria-label="chartLabel">
            <div v-for="row in recentWorkload" :key="row.date" class="viewer-home__chart-col">
              <span class="viewer-home__chart-total">{{ row.total }}</span>
              <div class="viewer-home__chart-stack" :title="dayTitle(row)">
                <i v-for="series in workloadSeries" :key="series.key" :style="segmentStyle(row, series)" />
              </div>
              <small>{{ row.label }}</small>
            </div>
          </div>
          <ul class="viewer-home__legend">
            <li v-for="series in workloadSeries" :key="series.key">
              <i :style="{ background: series.color }" aria-hidden="true" />
              <span>{{ series.label }}</span>
              <b>{{ formatNumber(weekTotals[series.key]) }}</b>
              <small>{{ series.unit }}</small>
            </li>
          </ul>
        </div>
        <div v-else class="viewer-home__empty">{{ emptyText('stats', '暂无每日工作量数据') }}</div>
      </section>

      <section class="business-panel viewer-home__panel viewer-home__map-panel" aria-labelledby="viewer-map-title">
        <header class="viewer-home__panel-head">
          <div>
            <h2 id="viewer-map-title">病害定位分布</h2>
            <p>{{ mapCaption }}</p>
          </div>
          <span class="viewer-home__tag">只读</span>
        </header>
        <div class="viewer-home__map">
          <ScreenMap ref="map" :points="mapPoints" :roads="data.roads" :routes="data.routes"
            :selected-id="selectedPointId" :loading="loading && !data.generatedAt"
            :error="['detections', 'roads', 'routes'].every((key) => data.unavailable.includes(key))"
            @select="selectPoint" />
        </div>
      </section>

      <section class="business-panel viewer-home__panel viewer-home__activity-panel" aria-labelledby="viewer-activity-title">
        <header class="viewer-home__panel-head">
          <div>
            <h2 id="viewer-activity-title">巡检动态</h2>
            <p>按时间倒序展示任务完成、病害检出与工单创建动态</p>
          </div>
          <div class="viewer-home__segmented" role="group" aria-label="动态类型">
            <button v-for="kind in activityTypes" :key="kind.key" type="button"
              :aria-pressed="activityKind === kind.key" @click="activityKind = kind.key">{{ kind.label }}</button>
          </div>
        </header>
        <ul v-if="visibleActivity.length" class="viewer-home__events">
          <li v-for="item in visibleActivity" :key="item.kind + '-' + item.id">
            <component :is="item.point ? 'button' : 'div'" class="viewer-home__event"
              :class="{ 'is-clickable': item.point }" :type="item.point ? 'button' : undefined"
              @click="item.point && focusActivity(item.point)">
              <span class="viewer-home__event-dot" :data-kind="item.kind" aria-hidden="true" />
              <span class="viewer-home__event-summary">
                <strong :title="item.title">{{ item.title }}</strong>
                <small v-if="item.detail" :title="item.detail">{{ item.detail }}</small>
              </span>
              <span class="viewer-home__event-meta">
                <span v-if="item.status" class="viewer-home__event-state" :data-state="item.statusKey">{{ item.status }}</span>
                <time :datetime="item.time">{{ formatEventTime(item.time) }}</time>
              </span>
            </component>
          </li>
        </ul>
        <div v-else class="viewer-home__empty">{{ emptyText('', loading ? '正在读取巡检动态' : '暂无符合条件的动态') }}</div>
      </section>

      <section class="business-panel viewer-home__panel viewer-home__status-panel" aria-labelledby="viewer-task-title">
        <header class="viewer-home__panel-head">
          <div>
            <h2 id="viewer-task-title">任务状态</h2>
            <p>{{ taskCaption }}</p>
          </div>
        </header>
        <ul v-if="data.statuses.length" class="viewer-home__statuses">
          <li v-for="item in data.statuses" :key="item.key">
            <div class="viewer-home__status-row">
              <span>{{ item.label }}</span>
              <strong>{{ formatNumber(item.count) }}</strong>
            </div>
            <div class="viewer-home__status-track" aria-hidden="true">
              <i :style="{ width: (item.count / statusMax) * 100 + '%' }" :data-status="item.key" />
            </div>
          </li>
        </ul>
        <div v-else class="viewer-home__empty">{{ emptyText('tasks', '暂无巡检任务') }}</div>
      </section>
    </div>

    <footer class="viewer-home__footer">
      <span>数据来源 · 巡检业务系统真实记录</span>
      <span>数据时间 {{ updatedText }} · {{ autoRefresh ? '每 30 秒自动刷新' : '自动刷新已暂停' }}</span>
    </footer>
  </main>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { Refresh, VideoPause, VideoPlay, Warning } from '@element-plus/icons-vue'
import { RouterLink } from 'vue-router'
import { useLiveClock } from '@/components/cockpit/useLiveClock'
import ScreenMap from '@/views/dashboard/ScreenMap.vue'
import { emptyScreenData, loadScreenData } from '@/views/dashboard/screenData'
import { sumWorkloadRows, WORKLOAD_SERIES } from '@/utils/workload'

const workloadSeries = WORKLOAD_SERIES
const activityTypes = [
  { key: 'all', label: '全部' }, { key: 'detection', label: '病害' },
  { key: 'task', label: '任务' }, { key: 'order', label: '工单' },
]
const metricDefinitions = [
  { key: 'roads', label: '在册路段', unit: '段', hint: '基础台账' },
  { key: 'routes', label: '巡检航线', unit: '条', hint: '航线库' },
  { key: 'tasks', label: '巡检任务', unit: '项', hint: '累计任务' },
  { key: 'images', label: '采集影像', unit: '张', hint: '累计入库' },
  { key: 'detections', label: '检出病害', unit: '处', hint: '累计检出' },
  { key: 'closedOrders', label: '闭环工单', unit: '单', hint: '处置完成' },
]
const sourceNames = { stats: '汇总统计', tasks: '任务', detections: '检测', orders: '工单', roads: '路段', routes: '航线' }
const autoRefreshInterval = 30000
const formatter = new Intl.NumberFormat('zh-CN')
const clockFormatter = new Intl.DateTimeFormat('zh-CN', {
  month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  hour12: false, timeZone: 'Asia/Shanghai',
})
const eventFormatter = new Intl.DateTimeFormat('zh-CN', {
  month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Shanghai',
})

const map = ref(null)
const liveData = shallowRef(emptyScreenData())
const data = computed(() => liveData.value)
const loading = ref(true)
const autoRefresh = ref(true)
const activityKind = ref('all')
const selectedPointId = ref(null)
const now = useLiveClock()
let poller
let pending = false
let disposed = false
let requestedAt = 0

const clockText = computed(() => clockFormatter.format(now.value))
const todayKey = computed(() => localDate(now.value))
const recentWorkload = computed(() => data.value.workload.slice(-7))
const weekTotals = computed(() => sumWorkloadRows(recentWorkload.value))
const todayRow = computed(() => {
  const rows = data.value.workload
  return rows.find((row) => row.date === todayKey.value) || rows.at(-1) || null
})
const todayLabel = computed(() => {
  if (!todayRow.value) return '今日'
  return todayRow.value.date === todayKey.value ? '今日' : `最近统计日 ${todayRow.value.date}`
})
const maxWorkload = computed(() => Math.max(1, ...recentWorkload.value.map((row) => row.total)))
const chartLabel = computed(() => `近 ${recentWorkload.value.length} 日工作量堆叠柱状图，单日最高 ${maxWorkload.value} 项记录`)
const cumulativeMetrics = computed(() => metricDefinitions.map((metric) => {
  const value = data.value.metrics[metric.key]
  return { ...metric, value: Number.isFinite(value) ? value : null }
}))
const failedSources = computed(() => data.value.unavailable.map((key) => sourceNames[key] || key).join('、'))
const updatedText = computed(() => data.value.generatedAt ? formatSnapshotTime(data.value.generatedAt) : (loading.value ? '同步中' : '等待汇总数据'))
const connectionText = computed(() => {
  if (loading.value && !data.value.generatedAt) return '正在同步'
  if (data.value.unavailable.length) return '部分数据暂不可用'
  return '实时数据已连接'
})
const statusTone = computed(() => {
  if (data.value.unavailable.length) return 'is-warning'
  return data.value.generatedAt ? 'is-online' : ''
})
const activityPointIds = computed(() => new Set(data.value.points.map((point) => point.id)))
const visibleActivity = computed(() => data.value.activity
  .filter((item) => activityKind.value === 'all' || item.kind === activityKind.value)
  .slice(0, 9)
  .map((item) => ({ ...item, point: item.kind === 'detection' && activityPointIds.value.has(item.pointId) ? { id: item.pointId } : null })))
const mapPoints = computed(() => data.value.points.map((point) => ({
  id: point.id, title: point.title, lat: point.lat, lng: point.lng,
  level: point.level, conf: point.conf, detail: point.detail, roadName: point.roadName,
})))
const mapCaption = computed(() => {
  if (data.value.unavailable.includes('detections')) return '检测数据暂不可用'
  if (loading.value && !data.value.generatedAt) return '正在加载空间数据'
  const parts = [`${formatNumber(mapPoints.value.length)} 个定位点`]
  if (isSampled('detections')) parts.push(`检测样本 ${formatNumber(data.value.sampled.detections)} / ${formatNumber(data.value.totals.detections)}`)
  if (data.value.unavailable.includes('roads')) parts.push('路段数据暂不可用')
  if (data.value.unavailable.includes('routes')) parts.push('航线数据暂不可用')
  return parts.join(' · ')
})
const statusMax = computed(() => Math.max(1, ...data.value.statuses.map((item) => item.count)))
const taskCaption = computed(() => {
  if (data.value.unavailable.includes('tasks')) return '数据暂不可用'
  if (loading.value && !data.value.generatedAt) return '正在加载任务数据'
  if (isSampled('tasks')) return `基于已加载 ${formatNumber(data.value.sampled.tasks)} / ${formatNumber(data.value.totals.tasks)} 项任务`
  return `共 ${formatNumber(data.value.totals.tasks ?? 0)} 项任务`
})

function localDate(date) {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

function formatNumber(value) {
  return Number.isFinite(value) ? formatter.format(value) : '—'
}

function formatSnapshotTime(value) {
  return String(value).replace('T', ' ').slice(0, 19)
}

function formatEventTime(value) {
  if (!value) return '—'
  const text = String(value)
  if (!/(Z|[+-]\d{2}:?\d{2})$/.test(text)) return formatSnapshotTime(text).slice(5, 16).replace('-', '/')
  const parsed = new Date(text)
  return Number.isNaN(parsed.getTime()) ? '—' : eventFormatter.format(parsed)
}

function dayTitle(row) {
  return `${row.date} · ${workloadSeries.map((series) => `${series.label} ${row[series.key]}${series.unit}`).join(' / ')}`
}

function segmentStyle(row, series) {
  const value = row[series.key] || 0
  return {
    background: series.color,
    height: `${row.total ? (value / maxWorkload.value) * 100 : 0}%`,
    minHeight: value > 0 ? '3px' : 0,
  }
}

function emptyText(source, message) {
  if (source && data.value.unavailable.includes(source)) return '数据暂不可用'
  return message
}

function isSampled(key) {
  const total = data.value.totals[key]
  return Number.isFinite(total) && data.value.sampled[key] < total
}

function selectPoint(point) {
  selectedPointId.value = point?.id ?? null
}

async function focusActivity(point) {
  selectPoint(point)
  await nextTick()
  map.value?.focusPoint(point.id)
}

function toggleAutoRefresh() {
  autoRefresh.value = !autoRefresh.value
  scheduleRefresh()
}

async function refresh() {
  if (pending || disposed) return
  pending = true
  loading.value = true
  requestedAt = Date.now()
  try {
    const snapshot = await loadScreenData()
    if (disposed) return
    liveData.value = snapshot
    if (!mapPoints.value.some((point) => point.id === selectedPointId.value)) selectedPointId.value = null
  } catch {
    if (!disposed) liveData.value = { ...emptyScreenData(), unavailable: Object.keys(sourceNames) }
  } finally {
    pending = false
    if (!disposed) loading.value = false
    scheduleRefresh()
  }
}

function scheduleRefresh() {
  window.clearTimeout(poller)
  if (autoRefresh.value && !pending && !disposed && !document.hidden) {
    poller = window.setTimeout(refresh, Math.max(0, autoRefreshInterval - (Date.now() - requestedAt)))
  }
}

onMounted(() => {
  refresh()
  document.addEventListener('visibilitychange', scheduleRefresh)
})

onBeforeUnmount(() => {
  disposed = true
  window.clearTimeout(poller)
  document.removeEventListener('visibilitychange', scheduleRefresh)
})
</script>

<style scoped>
.viewer-home { gap: 15px; }
.viewer-home__hero { align-items: flex-start; }
.viewer-home__intro { position: relative; z-index: 1; min-width: 0; }
.viewer-home__eyebrow { color: #5ce5fe; font-size: 10px; letter-spacing: 2px; }
.viewer-home__hero h1 { margin: 9px 0 7px; font-size: 27px; line-height: 1.25; color: #f0fbff; }
.viewer-home__hero p { margin: 0; max-width: 640px; color: #93b5c8; font-size: 13px; line-height: 1.7; }
.viewer-home__links { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
.viewer-home__links a {
  display: inline-flex; align-items: center; gap: 7px; padding: 7px 12px;
  border: 1px solid #2b6482; border-radius: 7px; background: #0a2a40c9;
  color: #b7e3f2; font-size: 12px; text-decoration: none; transition: .18s ease;
}
.viewer-home__links a span { color: #5ce5fe; }
.viewer-home__links a:hover { border-color: #43d5f1; color: #effcff; transform: translateY(-1px); background: #0f3852; }
.viewer-home__status {
  position: relative; z-index: 1; display: grid; gap: 7px; justify-items: end;
  min-width: 205px; text-align: right;
}
.viewer-home__signal { display: inline-flex; align-items: center; gap: 7px; color: #9bbccf; font-size: 11px; }
.viewer-home__signal i { width: 7px; height: 7px; border-radius: 50%; background: #647b8d; }
.viewer-home__signal.is-online i { background: #2ee3a3; box-shadow: 0 0 9px #2ee3a3; }
.viewer-home__signal.is-warning i { background: #ffc56d; box-shadow: 0 0 9px #ffc56d; }
.viewer-home__status strong { color: #dff6ff; font: 15px ui-monospace, 'SFMono-Regular', Consolas, monospace; letter-spacing: .03em; }
.viewer-home__status small { color: #6f93aa; font-size: 11px; }
.viewer-home__actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 7px; margin-top: 2px; }
.viewer-home__actions button {
  display: inline-flex; align-items: center; gap: 6px; min-height: 32px; padding: 0 10px;
  border: 1px solid #2c6784; border-radius: 7px; background: #0a2a41; color: #bfe6f3; font-size: 11px;
}
.viewer-home__actions button:hover:not(:disabled) { border-color: #4bd9f3; color: #f0fcff; }
.viewer-home__actions button:disabled { opacity: .6; cursor: default; }
.viewer-home__actions .is-spinning { animation: viewer-home-spin 1.1s linear infinite; }
.viewer-home__notice {
  display: flex; align-items: center; gap: 9px; padding: 10px 14px;
  border: 1px solid #6b542d; border-radius: 9px; background: #241e17; color: #ffd590; font-size: 12px;
}
.viewer-home__notice button { margin-left: auto; border: 0; background: none; color: inherit; text-decoration: underline; font-size: 12px; }
.viewer-home__section-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 14px; margin-bottom: 10px; }
.viewer-home__section-head h2 { margin: 0 0 4px; font-size: 16px; color: #e8f8ff; }
.viewer-home__section-head p { margin: 0; color: #6f94ab; font-size: 11px; }
.viewer-home__more { color: #6adff7; font-size: 12px; text-decoration: none; white-space: nowrap; }
.viewer-home__more:hover { color: #d9fbff; }
.viewer-home__today { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.viewer-home__today-card {
  position: relative; display: grid; gap: 5px; padding: 15px 17px; overflow: hidden;
  border: 1px solid #224763; border-radius: 11px;
  background: linear-gradient(140deg, #102c45, #0a2035);
}
.viewer-home__today-card::after { content: ''; position: absolute; inset: auto 0 0; height: 2px; background: var(--tone); opacity: .78; }
.viewer-home__today-label { color: #9bbdd0; font-size: 12px; }
.viewer-home__today-card strong { color: #f1fcff; font-size: 27px; line-height: 1.15; font-variant-numeric: tabular-nums; }
.viewer-home__today-card small { color: #62869e; font-size: 10px; }
.viewer-home__cumulative {
  display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 10px;
}
.viewer-home__cumulative > div {
  display: grid; gap: 4px; padding: 12px 14px; border: 1px solid #1e415a; border-radius: 9px;
  background: #0b2338cc;
}
.viewer-home__cumulative span { color: #85a8bd; font-size: 11px; }
.viewer-home__cumulative strong { color: #e9f9ff; font-size: 21px; line-height: 1.2; font-variant-numeric: tabular-nums; }
.viewer-home__cumulative small { color: #577b93; font-size: 10px; }
.viewer-home__grid { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 14px; align-items: stretch; }
.viewer-home__panel { display: flex; flex-direction: column; min-width: 0; padding: 18px; }
.viewer-home__chart-panel, .viewer-home__map-panel { grid-column: span 6; min-height: 462px; }
.viewer-home__activity-panel, .viewer-home__status-panel { grid-column: span 6; min-height: 392px; }
.viewer-home__panel-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 13px; padding-bottom: 12px; border-bottom: 1px solid #1e425b; }
.viewer-home__panel-head h2 { margin: 0 0 4px; font-size: 15px; color: #e8f8ff; }
.viewer-home__panel-head p { margin: 0; color: #7196ad; font-size: 11px; line-height: 1.5; }
.viewer-home__link { color: #6adff7; font-size: 11px; text-decoration: none; white-space: nowrap; }
.viewer-home__link:hover { color: #d9fbff; }
.viewer-home__tag { padding: 3px 8px; border: 1px solid #2a6884; border-radius: 99px; color: #7bdff6; font-size: 10px; }
.viewer-home__chart { display: flex; flex: 1; flex-direction: column; gap: 15px; min-height: 0; }
.viewer-home__chart-bars { display: flex; flex: 1; align-items: flex-end; justify-content: space-around; gap: 8px; min-height: 230px; padding: 8px 4px 0; }
.viewer-home__chart-col { display: flex; flex: 1; flex-direction: column; align-items: center; gap: 6px; min-width: 0; height: 100%; justify-content: flex-end; }
.viewer-home__chart-total { color: #a9c9da; font-size: 10px; font-variant-numeric: tabular-nums; }
.viewer-home__chart-stack {
  display: flex; flex-direction: column-reverse; justify-content: flex-start; align-items: stretch;
  width: min(38px, 75%); height: 190px; overflow: hidden;
  border: 1px solid #1f4a66; border-bottom: 0; border-radius: 5px 5px 0 0; background: #0a2238;
}
.viewer-home__chart-stack i { display: block; width: 100%; flex: 0 0 auto; }
.viewer-home__chart-col small { color: #7092a8; font-size: 10px; white-space: nowrap; }
.viewer-home__legend { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px; margin: 0; padding: 0; list-style: none; }
.viewer-home__legend li {
  display: grid; grid-template-columns: 8px 1fr auto; align-items: center; column-gap: 6px;
  padding: 7px 9px; border: 1px solid #1c3f58; border-radius: 7px; background: #0a2135; font-size: 10px;
}
.viewer-home__legend i { width: 8px; height: 8px; border-radius: 2px; }
.viewer-home__legend span { color: #8db0c4; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.viewer-home__legend b { color: #dff6ff; font-size: 12px; font-variant-numeric: tabular-nums; }
.viewer-home__legend small { grid-column: 2 / -1; color: #54768e; font-size: 9px; }
.viewer-home__map { display: flex; flex: 1; min-height: 360px; overflow: hidden; border: 1px solid #1f4863; border-radius: 9px; }
.viewer-home__map > :deep(.screen-map) { min-height: 360px; }
.viewer-home__segmented { display: inline-flex; gap: 3px; padding: 3px; border: 1px solid #21465f; border-radius: 7px; background: #081c2d; }
.viewer-home__segmented button { border: 0; border-radius: 5px; padding: 5px 9px; background: transparent; color: #7f9fb5; font-size: 11px; }
.viewer-home__segmented button[aria-pressed='true'] { background: #16405c; color: #effcff; }
.viewer-home__events { display: grid; gap: 2px; margin: 0; padding: 0; overflow-y: auto; list-style: none; max-height: 292px; scrollbar-width: thin; }
.viewer-home__events li { min-width: 0; }
.viewer-home__event {
  display: grid; grid-template-columns: 8px minmax(0, 1fr) auto; align-items: center; gap: 9px;
  width: 100%; min-height: 46px; padding: 7px 6px; border: 0; border-bottom: 1px solid #17364d;
  border-radius: 5px; background: transparent; color: inherit; text-align: left; font: inherit;
}
.viewer-home__event.is-clickable { cursor: pointer; }
.viewer-home__event.is-clickable:hover { background: #113852; }
.viewer-home__event-dot { width: 7px; height: 7px; border-radius: 50%; background: #5ce5fe; }
.viewer-home__event-dot[data-kind='task'] { background: #7b9bff; }
.viewer-home__event-dot[data-kind='order'] { background: #6ee7b5; }
.viewer-home__event-dot[data-kind='detection'] { background: #ffb55f; }
.viewer-home__event-summary { display: grid; gap: 2px; min-width: 0; }
.viewer-home__event-summary strong { color: #d9f0fb; font-size: 12px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.viewer-home__event-summary small { color: #6f92a9; font-size: 10px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.viewer-home__event-meta { display: grid; justify-items: end; gap: 3px; }
.viewer-home__event-state { padding: 2px 6px; border-radius: 99px; background: #12344d; color: #8fd5eb; font-size: 9px; white-space: nowrap; }
.viewer-home__event-state[data-state='completed'], .viewer-home__event-state[data-state='closed'] { background: #0f3a34; color: #74e5bd; }
.viewer-home__event-state[data-state='running'], .viewer-home__event-state[data-state='processing'] { background: #123c58; color: #74d9ff; }
.viewer-home__event-state[data-state='paused'], .viewer-home__event-state[data-state='pending'] { background: #3c3318; color: #ffd086; }
.viewer-home__event-state[data-state='aborted'], .viewer-home__event-state[data-state='rejected'] { background: #402128; color: #ff9cac; }
.viewer-home__event-meta time { color: #5f8299; font: 10px ui-monospace, 'SFMono-Regular', Consolas, monospace; white-space: nowrap; }
.viewer-home__statuses { display: grid; gap: 12px; margin: 0; padding: 2px 0 0; list-style: none; overflow-y: auto; }
.viewer-home__status-row { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 5px; }
.viewer-home__status-row span { color: #9bbdcf; font-size: 12px; }
.viewer-home__status-row strong { color: #e7f8ff; font-size: 16px; font-variant-numeric: tabular-nums; }
.viewer-home__status-track { height: 7px; overflow: hidden; border-radius: 99px; background: #0a2238; }
.viewer-home__status-track i { display: block; height: 100%; min-width: 3px; border-radius: inherit; background: linear-gradient(90deg, #2fc8ee, #5ce5fe); }
.viewer-home__status-track i[data-status='completed'] { background: linear-gradient(90deg, #1cae96, #6ee7b5); }
.viewer-home__status-track i[data-status='running'] { background: linear-gradient(90deg, #398cff, #7b9bff); }
.viewer-home__status-track i[data-status='paused'], .viewer-home__status-track i[data-status='pending'] { background: linear-gradient(90deg, #b7832e, #ffcf7c); }
.viewer-home__status-track i[data-status='aborted'], .viewer-home__status-track i[data-status='cancelled'] { background: linear-gradient(90deg, #b84c5c, #ff8a99); }
.viewer-home__empty { display: grid; flex: 1; place-items: center; min-height: 160px; padding: 20px; color: #6589a0; font-size: 12px; text-align: center; }
.viewer-home__footer { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; padding: 3px 2px 6px; color: #5d7f96; font-size: 10px; }
@keyframes viewer-home-spin { to { transform: rotate(360deg); } }
@media (max-width: 1180px) {
  .viewer-home__chart-panel, .viewer-home__map-panel, .viewer-home__activity-panel, .viewer-home__status-panel { grid-column: span 12; }
  .viewer-home__cumulative { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 820px) {
  .viewer-home__hero { flex-direction: column; }
  .viewer-home__status { justify-items: start; text-align: left; }
  .viewer-home__actions { justify-content: flex-start; }
  .viewer-home__today { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .viewer-home__legend { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (prefers-reduced-motion: reduce) {
  .viewer-home__actions .is-spinning { animation: none; }
  .viewer-home__links a { transition: none; }
}
</style>
