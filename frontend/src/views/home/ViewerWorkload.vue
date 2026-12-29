<template>
  <main class="viewer-workload business-page">
    <header class="business-hero viewer-workload__hero">
      <div class="viewer-workload__intro">
        <span class="viewer-workload__eyebrow">READ-ONLY · DAILY WORKLOAD</span>
        <h1>每日工作量</h1>
        <p>按真实发生时间统计每日完成任务、上传影像、检出病害与新建工单；缺失日期补 0，不做任何估算。</p>
      </div>
      <div class="viewer-workload__controls">
        <div class="viewer-workload__ranges" role="group" aria-label="统计周期">
          <button v-for="option in rangeOptions" :key="option.days" type="button"
            :aria-pressed="range === option.days" @click="setRange(option.days)">{{ option.label }}</button>
        </div>
        <button class="viewer-workload__refresh" type="button" :disabled="loading" @click="load">
          {{ loading ? '加载中…' : '刷新数据' }}
        </button>
        <small>数据更新 {{ updatedText }}</small>
      </div>
    </header>

    <div v-if="error" class="viewer-workload__error" role="alert">
      <span>每日工作量加载失败，请稍后重试。</span>
      <button type="button" @click="load">重试</button>
    </div>

    <section class="viewer-workload__stats" aria-label="统计周期汇总">
      <article v-for="item in series" :key="item.key" class="viewer-workload__stat" :style="{ '--tone': item.color }">
        <span>{{ item.label }}</span>
        <strong>{{ loading && !rows.length ? '—' : formatNumber(totals[item.key]) }}</strong>
        <small>{{ item.unit }} · 今日 {{ todayRow ? formatNumber(todayRow[item.key]) : '—' }}</small>
      </article>
    </section>

    <section class="business-panel viewer-workload__panel" aria-labelledby="workload-trend-title">
      <header class="viewer-workload__panel-head">
        <div>
          <h2 id="workload-trend-title">{{ rangeLabel }}工作量趋势</h2>
          <p>{{ periodText }}</p>
        </div>
        <ul class="viewer-workload__legend" aria-label="图例">
          <li v-for="item in series" :key="item.key">
            <i :style="{ background: item.color }" aria-hidden="true" />{{ item.label }}
          </li>
        </ul>
      </header>
      <div v-if="rows.length" class="viewer-workload__chart-scroll">
        <div class="viewer-workload__chart" :style="{ minWidth: chartMinWidth }" role="img" :aria-label="chartLabel">
          <div v-for="row in rows" :key="row.date" class="viewer-workload__col" :title="dayTitle(row)">
            <span class="viewer-workload__col-total">{{ row.total || '' }}</span>
            <div class="viewer-workload__stack">
              <i v-for="item in series" :key="item.key" :style="segmentStyle(row, item)" />
            </div>
            <small>{{ row.label }}</small>
          </div>
        </div>
      </div>
      <div v-else class="viewer-workload__empty">
        {{ loading ? '正在加载每日工作量…' : '当前统计周期暂无每日工作量数据' }}
      </div>
    </section>

    <section class="business-panel viewer-workload__panel" aria-labelledby="workload-table-title">
      <header class="viewer-workload__panel-head">
        <div>
          <h2 id="workload-table-title">每日工作量明细</h2>
          <p>按日期倒序展示；今日未发生的工作项记为 0</p>
        </div>
      </header>
      <div v-if="tableRows.length" class="viewer-workload__table-wrap">
        <table class="viewer-workload__table">
          <thead>
            <tr>
              <th scope="col">日期</th>
              <th v-for="item in series" :key="item.key" scope="col" class="is-number">{{ item.label }}（{{ item.unit }}）</th>
              <th scope="col" class="is-number">合计</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in tableRows" :key="row.date">
              <th scope="row">
                <strong>{{ row.date }}</strong>
                <small>{{ weekdayLabel(row.date) }}</small>
              </th>
              <td v-for="item in series" :key="item.key" class="is-number">{{ formatNumber(row[item.key]) }}</td>
              <td class="is-number viewer-workload__total-cell">{{ formatNumber(row.total) }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">周期合计</th>
              <td v-for="item in series" :key="item.key" class="is-number">{{ formatNumber(totals[item.key]) }}</td>
              <td class="is-number viewer-workload__total-cell">{{ formatNumber(totals.total) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <div v-else class="viewer-workload__empty">
        {{ loading ? '正在加载每日工作量…' : '暂无每日工作量明细' }}
      </div>
    </section>

    <footer class="viewer-workload__footer">
      <span>数据来源 · 巡检业务系统真实记录</span>
      <span>完成任务按任务结束时间、影像/检测/工单按创建时间统计</span>
    </footer>
  </main>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { dashboardApi } from '@/api/business'
import { normalizeWorkloadRows, sumWorkloadRows, WORKLOAD_SERIES } from '@/utils/workload'

const series = WORKLOAD_SERIES
const rangeOptions = [
  { days: 7, label: '近 7 天' },
  { days: 14, label: '近 14 天' },
  { days: 30, label: '近 30 天' },
]
const formatter = new Intl.NumberFormat('zh-CN')
const weekdayFormatter = new Intl.DateTimeFormat('zh-CN', { weekday: 'short' })

const range = ref(14)
const rows = ref([])
const loading = ref(true)
const error = ref(false)
const generatedAt = ref('')
let requestId = 0

const rangeLabel = computed(() => rangeOptions.find((option) => option.days === range.value)?.label || `近 ${range.value} 天`)
const totals = computed(() => sumWorkloadRows(rows.value))
const maxTotal = computed(() => Math.max(1, ...rows.value.map((row) => row.total)))
const tableRows = computed(() => [...rows.value].reverse())
const todayRow = computed(() => {
  const day = String(generatedAt.value).slice(0, 10) || localDate(new Date())
  return rows.value.find((row) => row.date === day) || null
})
const updatedText = computed(() => {
  if (generatedAt.value) return String(generatedAt.value).replace('T', ' ').slice(0, 19)
  return loading.value ? '同步中' : '等待汇总数据'
})
const periodText = computed(() => {
  if (!rows.value.length) return `${rangeLabel.value} · 按日汇总`
  const first = rows.value[0].date
  const last = rows.value[rows.value.length - 1].date
  return `${first} 至 ${last} · 共 ${rows.value.length} 天`
})
const chartMinWidth = computed(() => {
  const perDay = rows.value.length <= 10 ? 62 : 30
  return `${Math.max(540, rows.value.length * perDay)}px`
})
const chartLabel = computed(() => `${rangeLabel.value}每日工作量堆叠柱状图，单日最高 ${maxTotal.value} 项记录`)

function localDate(date) {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

function formatNumber(value) {
  return Number.isFinite(value) ? formatter.format(value) : '—'
}

function weekdayLabel(value) {
  const date = new Date(`${value}T00:00:00`)
  return Number.isNaN(date.getTime()) ? '' : weekdayFormatter.format(date)
}

function dayTitle(row) {
  return `${row.date} · ${series.map((item) => `${item.label} ${row[item.key]}${item.unit}`).join(' / ')}`
}

function segmentStyle(row, item) {
  const value = row[item.key] || 0
  return {
    background: item.color,
    height: `${(value / maxTotal.value) * 100}%`,
    minHeight: value > 0 ? '2px' : 0,
  }
}

function setRange(days) {
  if (range.value === days) return
  range.value = days
  rows.value = []
  generatedAt.value = ''
  load()
}

async function load() {
  const token = ++requestId
  loading.value = true
  error.value = false
  try {
    const payload = await dashboardApi.stats({ days: range.value })
    if (token !== requestId) return
    rows.value = normalizeWorkloadRows(payload?.daily_workload)
    generatedAt.value = typeof payload?.generated_at === 'string' ? payload.generated_at : ''
  } catch {
    if (token !== requestId) return
    rows.value = []
    generatedAt.value = ''
    error.value = true
  } finally {
    if (token === requestId) loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.viewer-workload { gap: 15px; }
.viewer-workload__hero { align-items: flex-start; }
.viewer-workload__intro { position: relative; z-index: 1; min-width: 0; }
.viewer-workload__eyebrow { color: #5ce5fe; font-size: 10px; letter-spacing: 2px; }
.viewer-workload__hero h1 { margin: 9px 0 7px; font-size: 27px; line-height: 1.25; color: #f0fbff; }
.viewer-workload__hero p { margin: 0; max-width: 660px; color: #93b5c8; font-size: 13px; line-height: 1.7; }
.viewer-workload__controls { position: relative; z-index: 1; display: grid; justify-items: end; gap: 8px; }
.viewer-workload__ranges { display: inline-flex; gap: 3px; padding: 3px; border: 1px solid #2a5f7b; border-radius: 8px; background: #081c2d; }
.viewer-workload__ranges button { border: 0; border-radius: 5px; padding: 6px 11px; background: transparent; color: #8aa9bd; font-size: 11px; }
.viewer-workload__ranges button[aria-pressed='true'] { background: #16405c; color: #effcff; }
.viewer-workload__refresh {
  min-height: 32px; padding: 0 13px; border: 1px solid #2c6784; border-radius: 7px;
  background: #0a2a41; color: #bfe6f3; font-size: 11px;
}
.viewer-workload__refresh:hover:not(:disabled) { border-color: #4bd9f3; color: #f0fcff; }
.viewer-workload__refresh:disabled { opacity: .6; cursor: default; }
.viewer-workload__controls small { color: #6f93aa; font-size: 11px; }
.viewer-workload__error {
  display: flex; align-items: center; gap: 10px; padding: 10px 14px;
  border: 1px solid #8e3f4d; border-radius: 9px; background: #35131d; color: #ffadb9; font-size: 12px;
}
.viewer-workload__error button { margin-left: auto; border: 1px solid #b35667; border-radius: 5px; background: #4b1c28; color: #ffd7dd; padding: 4px 10px; font-size: 11px; }
.viewer-workload__stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.viewer-workload__stat {
  position: relative; display: grid; gap: 5px; padding: 15px 17px; overflow: hidden;
  border: 1px solid #224763; border-radius: 11px; background: linear-gradient(140deg, #102c45, #0a2035);
}
.viewer-workload__stat::after { content: ''; position: absolute; inset: auto 0 0; height: 2px; background: var(--tone); opacity: .78; }
.viewer-workload__stat span { color: #9bbdd0; font-size: 12px; }
.viewer-workload__stat strong { color: #f1fcff; font-size: 27px; line-height: 1.15; font-variant-numeric: tabular-nums; }
.viewer-workload__stat small { color: #62869e; font-size: 10px; }
.viewer-workload__panel { padding: 18px; }
.viewer-workload__panel-head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 14px;
  margin-bottom: 15px; padding-bottom: 12px; border-bottom: 1px solid #1e425b;
}
.viewer-workload__panel-head h2 { margin: 0 0 4px; font-size: 15px; color: #e8f8ff; }
.viewer-workload__panel-head p { margin: 0; color: #7196ad; font-size: 11px; }
.viewer-workload__legend { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 10px; margin: 0; padding: 0; list-style: none; }
.viewer-workload__legend li { display: inline-flex; align-items: center; gap: 5px; color: #9dbfd2; font-size: 11px; white-space: nowrap; }
.viewer-workload__legend i { width: 8px; height: 8px; border-radius: 2px; }
.viewer-workload__chart-scroll { overflow-x: auto; padding: 4px 2px 2px; scrollbar-width: thin; }
.viewer-workload__chart {
  display: flex; align-items: flex-end; gap: 6px; height: 278px; padding: 6px 4px 0;
}
.viewer-workload__col {
  display: flex; flex: 1; flex-direction: column; align-items: center; justify-content: flex-end;
  gap: 5px; min-width: 0; height: 100%;
}
.viewer-workload__col-total { height: 14px; color: #a9c9da; font-size: 10px; font-variant-numeric: tabular-nums; }
.viewer-workload__stack {
  display: flex; flex-direction: column-reverse; justify-content: flex-start; align-items: stretch;
  width: min(34px, 76%); height: 216px; overflow: hidden;
  border: 1px solid #1f4a66; border-bottom-color: #2a6685; border-radius: 5px 5px 0 0; background: #0a2238;
}
.viewer-workload__stack i { display: block; width: 100%; flex: 0 0 auto; }
.viewer-workload__col small { color: #7092a8; font-size: 10px; white-space: nowrap; }
.viewer-workload__empty {
  display: grid; place-items: center; min-height: 220px; padding: 20px;
  color: #6589a0; font-size: 12px; text-align: center;
}
.viewer-workload__table-wrap { overflow-x: auto; border: 1px solid #224760; border-radius: 9px; }
.viewer-workload__table { width: 100%; border-collapse: collapse; min-width: 640px; color: #c9e0eb; font-size: 12px; }
.viewer-workload__table th, .viewer-workload__table td { padding: 11px 14px; border-bottom: 1px solid #1d3f58; text-align: left; }
.viewer-workload__table thead th { background: #14334c; color: #93b9cd; font-weight: 650; font-size: 11px; }
.viewer-workload__table tbody th { font-weight: 500; }
.viewer-workload__table tbody th strong { display: block; color: #dff4fd; font-variant-numeric: tabular-nums; font-weight: 600; }
.viewer-workload__table tbody th small { display: block; margin-top: 2px; color: #64869d; font-size: 10px; }
.viewer-workload__table tbody tr:hover { background: #113650; }
.viewer-workload__table .is-number { text-align: right; font-variant-numeric: tabular-nums; }
.viewer-workload__total-cell { color: #f1fbff; font-weight: 700; }
.viewer-workload__table tfoot th, .viewer-workload__table tfoot td {
  border-top: 1px solid #2b5a77; border-bottom: 0; background: #0f2c44; color: #e5f6ff; font-weight: 700;
}
.viewer-workload__footer { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; padding: 3px 2px 6px; color: #5d7f96; font-size: 10px; }
@media (max-width: 820px) {
  .viewer-workload__hero { flex-direction: column; }
  .viewer-workload__controls { justify-items: start; }
  .viewer-workload__stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .viewer-workload__panel-head { flex-direction: column; }
  .viewer-workload__legend { justify-content: flex-start; }
}
</style>
