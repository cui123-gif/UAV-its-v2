<template>
  <div v-if="variant === 'trend' && (hasTasks || hasFindings)" class="screen-trend">
    <div class="trend-legend">
      <span v-if="hasTasks"><i class="series-swatch tasks-swatch"></i>新建任务</span>
      <span v-if="hasFindings"><i class="series-swatch findings-swatch"></i>{{ findingLabel }}</span>
    </div>
    <div class="trend-layout">
      <div class="trend-y-labels" aria-hidden="true">
        <span v-for="tick in ticks" :key="tick">{{ numberFormatter.format(tick) }}</span>
      </div>
      <div class="trend-canvas">
        <div class="trend-plot" @pointerleave="hoveredKey = null">
          <svg
            viewBox="0 0 1000 132"
            preserveAspectRatio="none"
            class="trend-geometry"
            aria-hidden="true"
          >
            <defs>
              <linearGradient :id="gradientId" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0%" stop-color="#4bdbe8" stop-opacity=".24" />
                <stop offset="100%" stop-color="#4bdbe8" stop-opacity="0" />
              </linearGradient>
            </defs>
            <line
              v-for="tick in ticks"
              :key="tick"
              x1="0"
              x2="1000"
              :y1="yPosition(tick)"
              :y2="yPosition(tick)"
              class="gridline"
              :class="{ axis: tick === 0 }"
              vector-effect="non-scaling-stroke"
            />
            <path :d="taskArea" :fill="'url(#' + gradientId + ')'" />
            <line
              v-if="activeDay"
              :x1="activeDay.x"
              :x2="activeDay.x"
              y1="0"
              y2="132"
              class="active-guide"
              vector-effect="non-scaling-stroke"
            />
            <path v-if="hasTasks" :d="taskPath" class="series-line tasks-line" vector-effect="non-scaling-stroke" />
            <path v-if="hasFindings" :d="findingPath" class="series-line findings-line" vector-effect="non-scaling-stroke" />
          </svg>
          <i
            v-for="point in isolatedPoints"
            :key="point.day.key + ':' + point.series"
            class="point-marker isolated-marker"
            :class="point.series + '-marker'"
            :style="markerPosition(point.day, yPosition(point.day[point.series]))"
          ></i>
          <template v-if="activeDay">
            <i
              v-if="activeDay.tasks !== null"
              class="point-marker tasks-marker"
              :style="markerPosition(activeDay, yPosition(activeDay.tasks))"
            ></i>
            <i
              v-if="activeDay.findings !== null"
              class="point-marker findings-marker"
              :style="markerPosition(activeDay, yPosition(activeDay.findings))"
            ></i>
            <div
              class="trend-tooltip"
              :style="{ '--tip-position': activeDay.x / 10 + '%' }"
              aria-hidden="true"
            >
              <strong>{{ activeDay.label }}</strong>
              <span v-if="hasTasks">新建任务 <b>{{ formatCount(activeDay.tasks) }}</b></span>
              <span v-if="hasFindings">{{ findingLabel }} <b>{{ formatCount(activeDay.findings) }}</b></span>
            </div>
          </template>
          <div class="trend-hit-area" @focusout="focusedKey = null">
            <button
              v-for="(day, index) in trend"
              :key="day.key"
              type="button"
              :aria-label="dayLabel(day)"
              :aria-pressed="selected === day.key"
              :tabindex="index === tabIndex ? 0 : -1"
              @pointerenter="hoveredKey = day.key"
              @focus="focus(day.key)"
              @click="select(day.key)"
              @keydown="moveFocus($event, index)"
            ></button>
          </div>
        </div>
        <div class="trend-x-labels" aria-hidden="true">
          <span
            v-for="day in labeledDays"
            :key="day.key"
            :style="{ left: day.x / 10 + '%' }"
          >{{ day.label }}</span>
        </div>
      </div>
    </div>
  </div>

  <div v-else-if="variant === 'categories' && total" class="screen-composition">
    <div class="composition-ring">
      <svg viewBox="0 0 112 112" aria-hidden="true">
        <circle cx="56" cy="56" r="43" class="ring-track" />
        <circle cx="56" cy="56" r="32" class="ring-inner" />
        <circle
          v-for="item in segments"
          :key="item.key"
          cx="56"
          cy="56"
          r="43"
          pathLength="100"
          :stroke="item.color"
          :stroke-dasharray="item.dash + ' ' + (100 - item.dash)"
          :stroke-dashoffset="-item.offset"
          :class="{ faded: activeItem && activeItem.key !== item.key }"
          class="ring-segment"
          transform="rotate(-90 56 56)"
          @pointerenter="hoveredKey = item.key"
          @pointerleave="hoveredKey = null"
          @click="select(item.key)"
        />
      </svg>
      <div class="ring-label">
        <strong>{{ numberFormatter.format(activeItem?.count ?? total) }}</strong>
        <span>{{ activeItem?.label || '病害总数' }}</span>
      </div>
    </div>
    <div class="composition-legend">
      <button
        v-for="item in segments"
        :key="item.key"
        type="button"
        :aria-pressed="selected === item.key"
        :aria-label="item.label + '，' + item.count + ' 起，占 ' + item.percent + '%'"
        :class="{ highlighted: activeItem?.key === item.key }"
        @pointerenter="hoveredKey = item.key"
        @pointerleave="hoveredKey = null"
        @focus="focus(item.key)"
        @blur="focusedKey = null"
        @click="select(item.key)"
      >
        <i class="legend-dot" :style="{ '--item-color': item.color }"></i>
        <span>{{ item.label }}</span>
        <b>{{ numberFormatter.format(item.count) }}</b>
        <small>{{ item.percent }}%</small>
      </button>
    </div>
  </div>

  <div v-else-if="variant === 'statuses' && total" class="screen-statuses">
    <div v-if="showCompletionRate" class="status-summary">
      <div><strong>{{ completionRate }}</strong><span>%</span></div>
      <span>任务完成率</span>
    </div>
    <div class="status-scale" aria-hidden="true">
      <span
        v-for="item in distribution"
        :key="item.key"
        :style="{ flexGrow: item.count, backgroundColor: item.color }"
        :title="item.label + ' ' + item.count + ' 项'"
      ></span>
    </div>
    <ul class="status-legend">
      <li v-for="item in distribution" :key="item.key">
        <i class="legend-dot" :style="{ '--item-color': item.color }"></i>
        <span>{{ item.label }}</span>
        <b>{{ numberFormatter.format(item.count) }}</b>
      </li>
    </ul>
  </div>

  <div v-else class="screen-chart-empty" role="status">
    <svg viewBox="0 0 36 26" width="36" height="26" fill="none" aria-hidden="true">
      <path d="M1 2v22h34M6 19l7-7 6 3 9-10 6 3" />
    </svg>
    <span>{{ emptyText }}</span>
  </div>
</template>

<script setup>
import { computed, ref, useId, watch } from 'vue'

const props = defineProps({
  variant: { type: String, required: true },
  data: { type: Array, default: () => [] },
  selected: { type: String, default: null },
  findingLabel: { type: String, default: '检出病害' },
  emptyText: { type: String, default: '暂无统计数据' },
  showCompletionRate: { type: Boolean, default: true },
})
const emit = defineEmits(['select'])
const hoveredKey = ref(null)
const focusedKey = ref(null)
const gradientId = 'inspection-trend-' + useId()
const numberFormatter = new Intl.NumberFormat('zh-CN')
const palette = ['#4bdbe8', '#819aff', '#b291f1', '#e0ab66', '#59d6a8', '#f38da1', '#85a2ba']
const statusColors = {
  completed: '#59d6a8',
  running: '#4bdbe8',
  pending: '#e0ab66',
  paused: '#819aff',
  aborted: '#f38da1',
  cancelled: '#7489a6',
}

function count(value) {
  if (value === null || value === undefined || value === '') return null
  const number = Number(value)
  return Number.isFinite(number) && number >= 0 ? number : null
}

function formatCount(value) {
  return value === null ? '—' : numberFormatter.format(value)
}

function focus(key) {
  focusedKey.value = key
  hoveredKey.value = null
}

function select(key) {
  emit('select', props.selected === key ? null : key)
}

watch(() => props.variant, () => {
  hoveredKey.value = null
  focusedKey.value = null
})

const trend = computed(() => props.data.map((day, index, days) => ({
  ...day,
  tasks: count(day.tasks),
  findings: count(day.findings),
  x: (index + .5) / days.length * 1000,
})))

const hasTasks = computed(() => trend.value.some(day => day.tasks !== null))
const hasFindings = computed(() => trend.value.some(day => day.findings !== null))
const highest = computed(() => Math.max(1, ...trend.value.map(day => Math.max(day.tasks ?? 0, day.findings ?? 0))))
const step = computed(() => {
  const roughStep = highest.value / 4
  const magnitude = 10 ** Math.floor(Math.log10(roughStep))
  const normalized = roughStep / magnitude
  const niceStep = [1, 2, 5, 10].find(value => value >= normalized) ?? 10
  return Math.max(1, niceStep * magnitude)
})
const ticks = computed(() => [4, 3, 2, 1, 0].map(index => index * step.value))
const labeledDays = computed(() => {
  if (trend.value.length <= 7) return trend.value
  const last = trend.value.length - 1
  return [0, 1, 2, 3, 4, 5].map(index => trend.value[Math.round(index * last / 5)])
})

function yPosition(value) {
  return 132 - value / ticks.value[0] * 128
}

function linePath(series) {
  return trend.value.map((day, index, days) => {
    if (day[series] === null) return ''
    const command = days[index - 1]?.[series] == null ? 'M' : 'L'
    return command + day.x + ' ' + yPosition(day[series])
  }).join(' ')
}

const taskPath = computed(() => linePath('tasks'))
const findingPath = computed(() => linePath('findings'))
const taskArea = computed(() => {
  if (trend.value.length < 2 || trend.value.some(day => day.tasks === null)) return ''
  return taskPath.value + ' L' + trend.value.at(-1).x + ' 132 L' + trend.value[0].x + ' 132 Z'
})
const isolatedPoints = computed(() => trend.value.flatMap((day, index, days) =>
  ['tasks', 'findings']
    .filter(series => day[series] !== null && days[index - 1]?.[series] == null && days[index + 1]?.[series] == null)
    .map(series => ({ day, series })),
))
const activeDay = computed(() => {
  const key = hoveredKey.value ?? focusedKey.value ?? props.selected
  return trend.value.find(day => day.key === key)
})
const tabIndex = computed(() => Math.max(0, trend.value.findIndex(day =>
  day.key === (focusedKey.value ?? props.selected),
)))

function markerPosition(day, y) {
  return { left: day.x / 10 + '%', top: y / 132 * 100 + '%' }
}

function dayLabel(day) {
  const parts = [day.label]
  if (hasTasks.value) parts.push('新建任务 ' + (day.tasks ?? '暂无数据'))
  if (hasFindings.value) parts.push(props.findingLabel + ' ' + (day.findings ?? '暂无数据'))
  return parts.join('，')
}

function moveFocus(event, index) {
  const last = trend.value.length - 1
  const destinations = {
    ArrowLeft: Math.max(0, index - 1),
    ArrowRight: Math.min(last, index + 1),
    Home: 0,
    End: last,
  }
  const destination = destinations[event.key]
  if (destination === undefined) return
  event.preventDefault()
  event.currentTarget.parentElement.children[destination]?.focus()
}

const distribution = computed(() => props.data
  .map((item, index) => ({
    ...item,
    count: count(item.count) ?? 0,
    color: item.color || (props.variant === 'statuses' ? statusColors[item.key] : null)
      || palette[index % palette.length],
  }))
  .filter(item => item.count > 0))
const total = computed(() => distribution.value.reduce((sum, item) => sum + item.count, 0))
const segments = computed(() => {
  let offset = 0
  return distribution.value.map(item => {
    const share = item.count / total.value * 100
    const gap = share === 100 ? 0 : Math.min(1.5, share * .28)
    const segment = { ...item, percent: Math.round(share), dash: share - gap, offset }
    offset += share
    return segment
  })
})
const completionRate = computed(() => {
  const completed = distribution.value.find(item => item.key === 'completed')?.count ?? 0
  return Math.round(completed / total.value * 100)
})
const activeItem = computed(() => {
  const key = hoveredKey.value ?? focusedKey.value ?? props.selected
  return segments.value.find(item => item.key === key)
})
</script>

<style scoped>
.screen-trend,
.screen-composition,
.screen-statuses,
.screen-chart-empty {
  color: var(--screen-text, #dce9f7);
  font-variant-numeric: tabular-nums;
}

.trend-legend {
  display: flex;
  gap: 17px;
  margin: 0 0 12px;
  color: var(--screen-muted, #9fb2c8);
  font-size: 11px;
}

.trend-legend > span {
  display: flex;
  gap: 6px;
  align-items: center;
}

.series-swatch {
  width: 13px;
  height: 2px;
  border-radius: 2px;
}

.tasks-swatch { background: #4bdbe8; }
.findings-swatch { background: #a99bff; }

.trend-layout {
  display: grid;
  grid-template-columns: minmax(21px, max-content) minmax(0, 1fr);
  gap: 10px;
}

.trend-plot,
.trend-y-labels {
  height: clamp(108px, 14vh, 152px);
}

.trend-y-labels {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  transform: translateY(-4px);
  color: var(--screen-muted, #8396af);
  font-size: 10px;
  line-height: 11px;
  text-align: right;
}

.trend-plot {
  position: relative;
}

.trend-geometry {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  overflow: visible;
}

.gridline {
  stroke: #273a4e;
  stroke-width: 1;
  stroke-dasharray: 3 4;
}

.gridline.axis { stroke-dasharray: none; }

.series-line {
  fill: none;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.tasks-line { stroke: #4bdbe8; }
.findings-line { stroke: #a99bff; }

.active-guide {
  stroke: #6496aa;
  stroke-width: 1;
  stroke-dasharray: 4 4;
}

.point-marker {
  position: absolute;
  z-index: 1;
  width: 8px;
  height: 8px;
  border: 2px solid currentColor;
  border-radius: 50%;
  background: #0b1728;
  transform: translate(-50%, -50%);
  pointer-events: none;
}

.tasks-marker { color: #4bdbe8; }
.findings-marker { color: #a99bff; }
.isolated-marker {
  width: 5px;
  height: 5px;
  border: 0;
  background: currentColor;
}

.trend-hit-area {
  position: absolute;
  inset: 0;
  display: flex;
}

.trend-hit-area button {
  flex: 1 1 0;
  min-width: 0;
  padding: 0;
  border: 0;
  background: transparent;
  cursor: pointer;
}

.trend-hit-area button:focus-visible {
  outline: 1px solid #4bdbe8;
  outline-offset: -1px;
}

.trend-tooltip {
  position: absolute;
  z-index: 2;
  top: 5px;
  left: clamp(65px, var(--tip-position), calc(100% - 65px));
  display: grid;
  gap: 4px;
  width: 119px;
  padding: 7px 9px;
  border: 1px solid #34556b;
  border-radius: 6px;
  background: #101f30;
  box-shadow: 0 4px 15px #060e1c80;
  transform: translateX(-50%);
  pointer-events: none;
  font-size: 10px;
}

.trend-tooltip strong { color: #dce9f7; }

.trend-tooltip span {
  display: flex;
  justify-content: space-between;
  gap: 4px;
  color: #a8bed2;
}

.trend-tooltip b { color: #dce9f7; }

.trend-x-labels {
  position: relative;
  height: 16px;
  margin-top: 7px;
  color: var(--screen-muted, #8396af);
  font-size: 10px;
}

.trend-x-labels span {
  position: absolute;
  white-space: nowrap;
  transform: translateX(-50%);
}

.screen-composition {
  display: grid;
  grid-template-columns: minmax(70px, 108px) minmax(0, 1fr);
  gap: clamp(7px, 1vw, 15px);
  align-items: center;
}

.composition-ring {
  position: relative;
  width: 100%;
  aspect-ratio: 1;
}

.composition-ring svg {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
}

.ring-track,
.ring-inner,
.ring-segment { fill: none; }

.ring-track {
  stroke: #23364e;
  stroke-width: 10;
}

.ring-inner {
  stroke: #2b4059;
  stroke-width: 1;
  stroke-dasharray: 2 3;
}

.ring-segment {
  stroke-width: 10;
  cursor: pointer;
  transition: opacity .16s ease, stroke-width .16s ease;
}

.ring-segment:hover { stroke-width: 13; }
.ring-segment.faded { opacity: .24; }

.ring-label {
  position: absolute;
  inset: 20% 14%;
  display: grid;
  gap: 4px;
  align-content: center;
  justify-items: center;
  pointer-events: none;
  text-align: center;
}

.ring-label strong {
  color: #e5f1ff;
  font-size: clamp(16px, 1.6vw, 23px);
  font-weight: 700;
  line-height: 1;
}

.ring-label span {
  width: 100%;
  overflow: hidden;
  color: var(--screen-muted, #9fb2c8);
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.composition-legend {
  display: grid;
  gap: 2px;
  max-height: 155px;
  overflow: auto;
  scrollbar-color: #395a75 transparent;
  scrollbar-width: thin;
}

.composition-legend button {
  display: grid;
  grid-template-columns: 7px minmax(0, 1fr) auto 32px;
  align-items: center;
  gap: 6px;
  min-height: 24px;
  padding: 0 4px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
  font: inherit;
  font-size: 11px;
}

.composition-legend button.highlighted,
.composition-legend button:focus-visible {
  border-color: #34566b;
  background: #11283a;
}

.composition-legend button:focus-visible {
  outline: 1px solid #4bdbe8;
  outline-offset: -1px;
}

.composition-legend button span,
.status-legend li span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.composition-legend button b,
.status-legend b {
  color: #e5f1ff;
  font-weight: 600;
}

.composition-legend button small {
  color: var(--screen-muted, #9fb2c8);
  font-size: 10px;
  text-align: right;
}

.legend-dot {
  width: 6px;
  height: 6px;
  border-radius: 2px;
  background: var(--item-color);
}

.status-summary {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px;
}

.status-summary div {
  color: #79e4c2;
  font-size: 16px;
}

.status-summary strong {
  margin-right: 2px;
  font-size: clamp(22px, 2.2vw, 34px);
  font-weight: 700;
  line-height: 1;
}

.status-summary > span {
  color: var(--screen-muted, #9fb2c8);
  font-size: 11px;
}

.status-scale {
  display: flex;
  gap: 2px;
  height: 8px;
  margin: 11px 0 13px;
  overflow: hidden;
  border-radius: 4px;
  background: #203146;
}

.status-scale span {
  flex-basis: 0;
  min-width: 2px;
}

.status-legend {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 14px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.status-legend li {
  display: grid;
  grid-template-columns: 6px minmax(0, 1fr) auto;
  align-items: center;
  gap: 7px;
  color: var(--screen-muted, #9fb2c8);
  font-size: 11px;
}

.screen-chart-empty {
  display: grid;
  min-height: 106px;
  gap: 10px;
  align-content: center;
  justify-items: center;
  color: var(--screen-muted, #9fb2c8);
  font-size: 11px;
}

.screen-chart-empty svg {
  stroke: #5a738c;
  stroke-width: 1.2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

@media (prefers-reduced-motion: reduce) {
  .ring-segment { transition: none; }
}
</style>
