<template>
  <div
    ref="viewport"
    class="screen-map"
    :class="{ 'screen-map--illustration': !hasData, 'screen-map--panning': drag }"
    :tabindex="hasData ? 0 : undefined"
    :aria-label="hasData ? '巡检坐标图，可用方向键平移' : '巡检坐标图'"
    role="region"
    @pointerdown.self="startPan"
    @pointermove.self="movePan"
    @pointerup.self="endPan"
    @pointercancel.self="endPan"
    @lostpointercapture.self="endPan"
    @keydown.self="panWithKey"
  >
    <div v-if="!hasData" class="screen-map__image" aria-hidden="true" />
    <div class="screen-map__optics" aria-hidden="true" />
    <div class="screen-map__grid" aria-hidden="true" />
    <div class="screen-map__scan" aria-hidden="true" />
    <canvas ref="canvas" class="screen-map__geometry" aria-hidden="true" />

    <div class="screen-map__layers" role="group" aria-label="地图图层">
      <button
        v-for="layer in layerList"
        :key="layer.key"
        type="button"
        :aria-label="layer.label"
        :aria-pressed="layers[layer.key]"
        @click="toggleLayer(layer.key)"
      >
        <i :class="layer.key" aria-hidden="true" />
        {{ layer.label }}
      </button>
    </div>

    <div v-if="hasData" class="screen-map__tools" role="group" aria-label="地图缩放">
      <span class="screen-map__north" aria-label="上方为北">▲<small>N</small></span>
      <button type="button" title="放大地图" aria-label="放大地图" :disabled="zoom >= 8" @click="changeZoom(2)">+</button>
      <button type="button" title="缩小地图" aria-label="缩小地图" :disabled="zoom <= 0.5" @click="changeZoom(0.5)">−</button>
      <button type="button" title="重置视图" aria-label="重置视图" @click="resetView"><i class="screen-map__fit" /></button>
    </div>

    <div v-if="!hasData || !hasVisibleData" class="screen-map__empty" role="status">
      <i class="screen-map__crosshair" aria-hidden="true" />
      <strong>{{ emptyMessage }}</strong>
      <span>{{ emptyHint }}</span>
    </div>

    <button
      v-for="marker in markers"
      :key="marker.key"
      type="button"
      class="screen-map__point"
      :class="{
        'is-active': isSelected(marker.point),
        'is-high': marker.records.some((record) => Number(record.level) >= 3),
        'is-group': marker.records.length > 1,
      }"
      :style="{ left: marker.x + 'px', top: marker.y + 'px', '--point-color': marker.color }"
      :aria-label="marker.title"
      :aria-pressed="isSelected(marker.point)"
      :title="marker.title"
      @click="emit('select', isSelected(marker.point) ? null : marker.point)"
      @mouseenter="hovered = marker.point"
      @mouseleave="hovered = null"
      @focus="hovered = marker.point"
      @blur="hovered = null"
    >
      <span v-if="marker.records.length > 1" aria-hidden="true">{{ marker.records.length }}</span>
    </button>

    <aside v-if="detailPoint" class="screen-map__detail" aria-label="检测点详情">
      <div class="screen-map__detail-head">
        <strong>{{ pointTitle(detailPoint) }}</strong>
        <button v-if="selectedPoint" type="button" aria-label="关闭点位详情" @click="closeDetails">×</button>
      </div>
      <p v-if="detailPoint.detail || detailPoint.roadName">{{ detailPoint.detail || detailPoint.roadName }}</p>
      <div class="screen-map__detail-meta">
        <span v-if="detailPoint.level">等级 {{ detailPoint.level }}</span>
        <span v-if="Number.isFinite(detailPoint.conf)">置信度 {{ Math.round(detailPoint.conf * 100) }}%</span>
      </div>
      <small>{{ formatCoordinate(detailPoint.lat, 'N', 'S') }} · {{ formatCoordinate(detailPoint.lng, 'E', 'W') }}</small>
      <div v-if="selectedPoint && detailGroup.length > 1" class="screen-map__detail-pages">
        <button type="button" aria-label="上一条同位置记录" @click="stepDetails(-1)">‹</button>
        <span>{{ detailIndex + 1 }} / {{ detailGroup.length }} 条同位置记录</span>
        <button type="button" aria-label="下一条同位置记录" @click="stepDetails(1)">›</button>
      </div>
      <RouterLink v-if="detailPoint.to && selectedPoint" :to="detailPoint.to">查看检测记录 <span aria-hidden="true">↗</span></RouterLink>
    </aside>

    <div class="screen-map__footer">
      <span>{{ hasData ? 'WGS‑84 坐标图' : '巡检影像示意' }}</span>
      <span v-if="hasData">{{ pointsWithCoordinates.length }} 个定位点</span>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch, watchPostEffect } from 'vue'
import { RouterLink } from 'vue-router'

const props = defineProps({
  points: { type: Array, default: () => [] },
  roads: { type: Array, default: () => [] },
  routes: { type: Array, default: () => [] },
  selectedId: { type: [Number, String], default: null },
  loading: Boolean,
  error: Boolean,
})
const emit = defineEmits(['select'])

const layerList = [
  { key: 'roads', label: '路段', color: '#48aaff', dash: [] },
  { key: 'routes', label: '航线', color: '#4de5cc', dash: [6, 5] },
  { key: 'points', label: '病害点' },
]
const colors = { 1: '#65a9ff', 2: '#f5d57d', 3: '#ffa96b', 4: '#ff7983' }
const layers = reactive({ roads: true, routes: true, points: true })
const viewport = ref(null)
const canvas = ref(null)
const size = ref({ width: 0, height: 0 })
const hovered = ref(null)
const drag = ref(null)
const zoom = ref(1)
const offset = ref({ x: 0, y: 0 })
let observer

function isCoordinate(point) {
  const { lat, lng } = point ?? {}
  return Number.isFinite(lat) && Math.abs(lat) <= 90 && Number.isFinite(lng) && Math.abs(lng) <= 180
}

function linePoints(line) {
  const source = line.points || line.geometry?.coordinates
  if (!Array.isArray(source)) return []
  const vertices = source.map((item) => Array.isArray(item) ? { lng: item[0], lat: item[1] } : item)
  return vertices.length >= 2 && vertices.every(isCoordinate) ? vertices : []
}

const pointsWithCoordinates = computed(() => props.points.filter(isCoordinate))
const geometry = computed(() => ({
  roads: props.roads.map(linePoints).filter((vertices) => vertices.length),
  routes: props.routes.map(linePoints).filter((vertices) => vertices.length),
}))

const extent = computed(() => {
  const all = [...pointsWithCoordinates.value, ...geometry.value.roads.flat(), ...geometry.value.routes.flat()]
  if (!all.length) return null
  let minLat = 90
  let maxLat = -90
  let minLng = 180
  let maxLng = -180
  for (const { lat, lng } of all) {
    minLat = Math.min(minLat, lat)
    maxLat = Math.max(maxLat, lat)
    minLng = Math.min(minLng, lng)
    maxLng = Math.max(maxLng, lng)
  }
  return { minLat, maxLat, minLng, maxLng }
})
const hasData = computed(() => Boolean(extent.value))
const hasVisibleData = computed(() => (
  (layers.points && pointsWithCoordinates.value.length > 0)
  || (layers.roads && geometry.value.roads.length > 0)
  || (layers.routes && geometry.value.routes.length > 0)
))
const emptyMessage = computed(() => {
  if (props.loading) return '正在加载空间数据'
  if (props.error && !hasData.value) return '暂无法加载空间数据'
  return hasData.value ? '当前图层暂无可显示数据' : '暂无可定位的数据'
})
const emptyHint = computed(() => {
  if (props.loading) return '正在读取巡检台账与检测记录'
  if (props.error && !hasData.value) return '刷新大屏后可重试'
  return hasData.value ? '切换上方图层查看可用数据' : '录入路段、航线坐标或采集带 GPS 的影像后可在此查看'
})

const projection = computed(() => {
  if (!extent.value) return null
  const { minLat, maxLat, minLng, maxLng } = extent.value
  const width = size.value.width || 680
  const height = size.value.height || 380
  const lat = (minLat + maxLat) / 2
  const lng = (minLng + maxLng) / 2
  const correction = Math.max(0.01, Math.cos(lat * Math.PI / 180))
  const scale = Math.min(
    (width * 0.72) / Math.max((maxLng - minLng) * correction, 0.003),
    (height * 0.62) / Math.max(maxLat - minLat, 0.003),
  ) * zoom.value

  return {
    width,
    height,
    location: (point) => ({
      x: width / 2 + offset.value.x + (point.lng - lng) * correction * scale,
      y: height / 2 + offset.value.y - (point.lat - lat) * scale,
    }),
  }
})

const isSelected = (point) => props.selectedId != null && String(point.id) === String(props.selectedId)
const pointTitle = (point) => point.title || '检测点'
const coordinateKey = ({ lat, lng }) => `${lat},${lng}`
const pointGroups = computed(() => {
  const groups = new Map()
  for (const point of pointsWithCoordinates.value) {
    const key = coordinateKey(point)
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key).push(point)
  }
  return groups
})
const markers = computed(() => {
  const view = projection.value
  if (!layers.points || !view) return []
  return [...pointGroups.value.entries()].map(([key, records]) => {
    const point = records.find(isSelected) || records[0]
    const title = records.length === 1 ? pointTitle(point) : `${pointTitle(point)}等 ${records.length} 个同位置检测点`
    return { key, records, point, title, ...view.location(point), color: colors[point.level] || '#6fe2d4' }
  }).filter(({ x, y }) => x >= 0 && x <= view.width && y >= 0 && y <= view.height)
})
const selectedPoint = computed(() => layers.points ? pointsWithCoordinates.value.find(isSelected) : undefined)
const detailPoint = computed(() => selectedPoint.value || (layers.points
  ? pointsWithCoordinates.value.find((point) => hovered.value?.id === point.id)
  : undefined))
const detailGroup = computed(() => detailPoint.value ? pointGroups.value.get(coordinateKey(detailPoint.value)) : [])
const detailIndex = computed(() => detailGroup.value.findIndex((point) => point.id === detailPoint.value?.id))
const formatCoordinate = (value, positive, negative) => `${Math.abs(value).toFixed(5)}°${value < 0 ? negative : positive}`

function updateSize() {
  if (viewport.value) {
    size.value = { width: viewport.value.clientWidth, height: viewport.value.clientHeight }
  }
}

function changeZoom(multiple) {
  const next = Math.min(8, Math.max(0.5, zoom.value * multiple))
  const ratio = next / zoom.value
  offset.value = { x: offset.value.x * ratio, y: offset.value.y * ratio }
  zoom.value = next
}

function resetView() {
  zoom.value = 1
  offset.value = { x: 0, y: 0 }
}

function startPan(event) {
  if (!hasData.value || event.button !== 0) return
  const map = event.currentTarget
  const bounds = map.getBoundingClientRect()
  drag.value = {
    id: event.pointerId, originX: event.clientX, originY: event.clientY, ...offset.value,
    scale: bounds.width && map.offsetWidth ? map.offsetWidth / bounds.width : 1,
  }
  map.setPointerCapture(event.pointerId)
}

function movePan(event) {
  const start = drag.value
  if (!start || start.id !== event.pointerId) return
  offset.value = {
    x: start.x + (event.clientX - start.originX) * start.scale,
    y: start.y + (event.clientY - start.originY) * start.scale,
  }
}

function endPan(event) {
  if (drag.value?.id === event.pointerId) drag.value = null
}

function panWithKey(event) {
  if (!hasData.value) return
  const delta = { ArrowLeft: [32, 0], ArrowRight: [-32, 0], ArrowUp: [0, 32], ArrowDown: [0, -32] }[event.key]
  if (!delta) return
  event.preventDefault()
  offset.value = { x: offset.value.x + delta[0], y: offset.value.y + delta[1] }
}

function closeDetails() {
  hovered.value = null
  emit('select', null)
}

function toggleLayer(key) {
  const shouldClear = key === 'points' && selectedPoint.value
  layers[key] = !layers[key]
  if (shouldClear) closeDetails()
}

function stepDetails(direction) {
  const group = detailGroup.value
  const index = (detailIndex.value + direction + group.length) % group.length
  emit('select', group[index])
}

function focusPoint(id) {
  const point = pointsWithCoordinates.value.find((record) => String(record.id) === String(id))
  const view = projection.value
  if (id == null || !point || !view) return
  layers.points = true
  const { x, y } = view.location(point)
  if (x < 30 || y < 40 || x > view.width - 50 || y > view.height - 45) {
    offset.value = { x: offset.value.x + view.width / 2 - x, y: offset.value.y + view.height / 2 - y }
  }
}

function drawGeometry() {
  const target = canvas.value
  const { width, height } = size.value
  const view = projection.value
  if (!target || !width || !height) return

  const ratio = Math.min(window.devicePixelRatio || 1, 2)
  if (target.width !== Math.round(width * ratio) || target.height !== Math.round(height * ratio)) {
    target.width = Math.round(width * ratio)
    target.height = Math.round(height * ratio)
  }
  const ctx = target.getContext('2d')
  if (!ctx) return
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
  ctx.clearRect(0, 0, width, height)
  if (!view) return

  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'
  for (const layer of layerList.slice(0, 2)) {
    if (!layers[layer.key]) continue
    ctx.strokeStyle = layer.color
    ctx.shadowColor = layer.color
    ctx.shadowBlur = 10
    ctx.lineWidth = 2.5
    ctx.setLineDash(layer.dash)
    for (const vertices of geometry.value[layer.key]) {
      ctx.beginPath()
      vertices.forEach((point, index) => {
        const { x, y } = view.location(point)
        if (index === 0) ctx.moveTo(x, y)
        else ctx.lineTo(x, y)
      })
      ctx.stroke()
    }
  }
}

onMounted(() => {
  updateSize()
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(updateSize)
    observer.observe(viewport.value)
  }
  window.addEventListener('resize', updateSize)
})

onBeforeUnmount(() => {
  observer?.disconnect()
  window.removeEventListener('resize', updateSize)
})

watchPostEffect(drawGeometry)
watch(hasData, resetView)
watch(() => props.selectedId, focusPoint, { flush: 'post' })

defineExpose({ focusPoint, resetView })
</script>

<style scoped>
.screen-map {
  position: relative;
  flex: 1;
  min-height: 410px;
  overflow: hidden;
  isolation: isolate;
  color: #d3e6f6;
  background: radial-gradient(ellipse at 50% 49%, #163d66 0%, #0c2341 42%, #07162b 72%, #061124 100%);
  touch-action: pan-y;
  cursor: grab;
}
.screen-map--panning { cursor: grabbing; user-select: none; }
.screen-map--illustration { cursor: default; }
.screen-map__image, .screen-map__optics, .screen-map__grid, .screen-map__scan, .screen-map__geometry {
  position: absolute;
  inset: 0;
  pointer-events: none;
}
.screen-map__image {
  background:
    radial-gradient(ellipse at 52% 48%, #06315a33 5%, #071830b0 56%, #061124 95%),
    linear-gradient(180deg, #061124 1%, #0b1a2790 28%, #08141c40 56%, #061124 100%),
    url('@/assets/road-hero-mountain-v2.jpg') 53% 58% / cover;
}
.screen-map__optics::before, .screen-map__optics::after {
  position: absolute;
  top: 49%;
  left: 50%;
  content: '';
  border-radius: 50%;
}
.screen-map__optics::before {
  width: min(75%, 460px);
  height: 77%;
  transform: translate(-50%, -50%);
  border: 1px solid #5ec8ff35;
  background: radial-gradient(ellipse, #177bc924 0%, #078dec10 49%, transparent 72%);
  box-shadow: 0 0 32px #1c83d025, inset 0 0 30px #198ae117;
}
.screen-map__optics::after {
  width: min(92%, 610px);
  height: 66%;
  transform: translate(-50%, -48%) rotate(-14deg);
  border: 1px solid #56a3eb2e;
  box-shadow: 0 0 18px #2b7ed523, 0 0 0 18px #0e63a008;
}
.screen-map__grid {
  background-image:
    linear-gradient(90deg, #81c5ff20 1px, transparent 1px),
    linear-gradient(#81c5ff20 1px, transparent 1px);
  background-position: center;
  background-size: 32px 32px;
  mask-image: radial-gradient(ellipse at center, #000 20%, #000c 54%, #0002 100%);
}
.screen-map__scan {
  background: linear-gradient(180deg, transparent 43%, #4bafff18 49%, #8fd8ff24 50%, transparent 51%);
  background-size: 100% 275%;
  mask-image: linear-gradient(90deg, transparent 6%, #000 35%, #000 65%, transparent 94%);
  animation: map-scan 11s linear infinite;
}
.screen-map__geometry { width: 100%; height: 100%; }
.screen-map button { font: inherit; color: inherit; }
.screen-map button:focus-visible, .screen-map:focus-visible { outline: 2px solid #8be7fa; outline-offset: -2px; }
.screen-map__layers { position: absolute; z-index: 2; top: 14px; left: 14px; display: flex; gap: 5px; }
.screen-map__layers button, .screen-map__tools button {
  display: inline-flex;
  justify-content: center;
  align-items: center;
  border: 1px solid #7eacd544;
  background: #0b1d2bea;
  border-radius: 5px;
  cursor: pointer;
  transition: background .18s, border-color .18s, color .18s;
}
.screen-map__layers button { min-height: 30px; gap: 6px; padding: 0 9px; font-size: 11px; white-space: nowrap; }
.screen-map__layers button[aria-pressed='false'] { color: #90a6bb; background: #0c1723df; }
.screen-map__layers button[aria-pressed='false'] i { filter: saturate(.5); opacity: .5; }
.screen-map__layers button:hover, .screen-map__tools button:not(:disabled):hover {
  background: #142c3f;
  border-color: #6cbbd998;
}
.screen-map__layers i { display: block; width: 11px; border-top: 2px solid #48aaff; }
.screen-map__layers i.routes { border-top: 2px dashed #4de5cc; }
.screen-map__layers i.points { width: 6px; height: 6px; border: 0; border-radius: 50%; background: #ffa96b; }
.screen-map__tools {
  position: absolute;
  z-index: 2;
  top: 14px;
  right: 14px;
  display: grid;
  justify-items: center;
  gap: 4px;
}
.screen-map__tools button { width: 30px; height: 30px; font: 400 16px/1 system-ui, sans-serif; }
.screen-map__tools button:disabled { opacity: .45; cursor: default; }
.screen-map__north { display: grid; place-items: center; gap: 1px; margin-bottom: 5px; font: 11px/1 monospace; color: #89d7f5; }
.screen-map__north small { color: #b6cde0; font-size: 9px; }
.screen-map__fit {
  width: 11px;
  height: 11px;
  background:
    linear-gradient(currentColor 0 0) center / 4px 1px no-repeat,
    linear-gradient(currentColor 0 0) center / 1px 4px no-repeat;
  border: 1px solid currentColor;
  border-radius: 50%;
}
.screen-map__empty {
  position: absolute;
  inset: auto 44px 50px 14px;
  display: grid;
  justify-items: start;
  gap: 7px;
  pointer-events: none;
}
.screen-map__empty strong { font-size: 15px; font-weight: 600; text-shadow: 0 1px 6px #08111b; }
.screen-map__empty span { font-size: 12px; color: #bbcede; text-shadow: 0 1px 6px #08111b; }
.screen-map__crosshair {
  width: 18px;
  height: 18px;
  margin-bottom: 2px;
  border: 1px solid #79cfe991;
  background:
    linear-gradient(#79cfe9 0 0) center / 8px 1px no-repeat,
    linear-gradient(#79cfe9 0 0) center / 1px 8px no-repeat;
  border-radius: 50%;
}
.screen-map__point {
  position: absolute;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: none;
  cursor: pointer;
  transform: translate(-50%, -50%);
}
.screen-map__point::before, .screen-map__point::after {
  content: '';
  grid-area: 1 / 1;
  border-radius: 50%;
}
.screen-map__point::before {
  width: 8px;
  height: 8px;
  border: 1px solid #08141f;
  background: var(--point-color);
  box-shadow: 0 0 12px var(--point-color);
}
.screen-map__point::after { width: 16px; height: 16px; border: 1px solid var(--point-color); opacity: .46; }
.screen-map__point.is-high::after { animation: point-pulse 2.8s ease-out infinite; }
.screen-map__point.is-active, .screen-map__point:hover { z-index: 2; background: #061827a9; box-shadow: 0 0 0 1px var(--point-color); }
.screen-map__point.is-active::after { opacity: .9; animation: none; }
.screen-map__point.is-group::before { width: 20px; height: 20px; background: #081b2b; border-color: var(--point-color); }
.screen-map__point.is-group::after { width: 24px; height: 24px; }
.screen-map__point span { grid-area: 1 / 1; z-index: 1; color: var(--point-color); font: 700 10px/1 ui-monospace, monospace; }
.screen-map__detail {
  position: absolute;
  z-index: 3;
  left: 14px;
  bottom: 36px;
  display: grid;
  gap: 5px;
  min-width: min(205px, 70%);
  max-width: calc(100% - 56px);
  padding: 10px 11px;
  overflow-wrap: anywhere;
  border: 1px solid #7eacd566;
  border-radius: 6px;
  background: #0b1b29f5;
  box-shadow: 0 4px 22px #070f1c6b;
  font-size: 12px;
}
.screen-map__detail-head { display: flex; align-items: center; justify-content: space-between; gap: 14px; }
.screen-map__detail-head button, .screen-map__detail-pages button {
  width: 24px;
  height: 24px;
  padding: 0;
  border: 0;
  border-radius: 4px;
  background: #142d42;
  cursor: pointer;
}
.screen-map__detail p { margin: 0; color: #b9cde1; }
.screen-map__detail-meta { display: flex; gap: 8px; color: #f4b277; }
.screen-map__detail-meta:empty { display: none; }
.screen-map__detail small { color: #a7bdd2; font: 10px/1.4 ui-monospace, monospace; }
.screen-map__detail-pages { display: flex; align-items: center; gap: 6px; color: #b9cde1; }
.screen-map__detail a { color: #89d9f3; justify-self: start; }
.screen-map__footer {
  position: absolute;
  inset: auto 14px 11px;
  display: flex;
  justify-content: space-between;
  gap: 6px;
  color: #92adc4;
  font-size: 10px;
  pointer-events: none;
}
@keyframes point-pulse {
  0% { transform: scale(.8); opacity: .7; }
  75%, 100% { transform: scale(1.55); opacity: 0; }
}
@keyframes map-scan {
  from { background-position: 0 100%; }
  to { background-position: 0 0; }
}
@media (prefers-reduced-motion: reduce) {
  .screen-map button, .screen-map__point.is-high::after, .screen-map__scan { animation: none; transition: none; }
}
@container (max-width: 600px) {
  .screen-map { min-height: 320px; }
  .screen-map__layers, .screen-map__tools { top: 10px; }
  .screen-map__layers, .screen-map__detail { left: 10px; }
  .screen-map__tools { right: 10px; }
}
</style>
