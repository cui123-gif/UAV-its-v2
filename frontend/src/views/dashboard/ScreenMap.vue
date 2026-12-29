<template>
  <div
    ref="viewport"
    class="screen-map"
    :class="{ 'screen-map--illustration': !hasData }"
    :tabindex="hasData ? 0 : undefined"
    :aria-label="hasData ? '巡检坐标图，可用方向键平移' : '巡检坐标图'"
    role="region"
  >
    <div ref="mapElement" class="screen-map__leaflet" aria-hidden="true" />
    <div v-if="!hasData" class="screen-map__image" aria-hidden="true" />
    <div class="screen-map__optics" aria-hidden="true" />
    <div class="screen-map__grid" aria-hidden="true" />
    <div class="screen-map__scan" aria-hidden="true" />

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
      <button type="button" title="放大地图" aria-label="放大地图" @click="changeZoom(1)">+</button>
      <button type="button" title="缩小地图" aria-label="缩小地图" @click="changeZoom(-1)">−</button>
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

    <div
      v-if="trackMarker"
      class="screen-map__track-point"
      :style="{ left: trackMarker.x + 'px', top: trackMarker.y + 'px' }"
      role="img"
      aria-label="轨迹当前位置"
    >
      <span />
    </div>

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
      <span v-if="hasData">{{ pointsWithCoordinates.length }} 个定位点<template v-if="hasTrackData"> · 轨迹 {{ trackCoordinates.length }} 航点</template></span>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch, watchPostEffect } from 'vue'
import { RouterLink } from 'vue-router'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const props = defineProps({
  points: { type: Array, default: () => [] },
  roads: { type: Array, default: () => [] },
  routes: { type: Array, default: () => [] },
  track: { type: Array, default: () => [] },
  trackPoint: { type: Object, default: null },
  selectedId: { type: [Number, String], default: null },
  loading: Boolean,
  error: Boolean,
})
const emit = defineEmits(['select'])

const layerList = computed(() => {
  const list = []
  if (geometry.value.roads.length) list.push({ key: 'roads', label: '路段', color: '#48aaff', dash: [] })
  if (geometry.value.routes.length) list.push({ key: 'routes', label: '航线', color: '#4de5cc', dash: [6, 5] })
  if (hasTrackData.value) list.push({ key: 'track', label: '轨迹', color: '#ffd166', dash: [] })
  if (pointsWithCoordinates.value.length) list.push({ key: 'points', label: '病害点' })
  return list
})
const colors = { 1: '#65a9ff', 2: '#f5d57d', 3: '#ffa96b', 4: '#ff7983' }
const layers = reactive({ roads: true, routes: true, track: true, points: true })
const viewport = ref(null)
const mapElement = ref(null)
const hovered = ref(null)
const viewRevision = ref(0)
let map
let roadLayer
let routeLayer
let trackLayer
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
const trackCoordinates = computed(() => (Array.isArray(props.track) ? props.track : [])
  .map((item) => Array.isArray(item) ? { lng: item[0], lat: item[1] } : item)
  .filter(isCoordinate))
const trackGeometry = computed(() => trackCoordinates.value.length >= 2 ? trackCoordinates.value : [])
const trackPointCoordinate = computed(() => isCoordinate(props.trackPoint) ? props.trackPoint : null)
const hasTrackData = computed(() => trackCoordinates.value.length > 0)
const geometry = computed(() => ({
  roads: props.roads.map(linePoints).filter((vertices) => vertices.length),
  routes: props.routes.map(linePoints).filter((vertices) => vertices.length),
}))

const extent = computed(() => {
  const all = [
    ...pointsWithCoordinates.value,
    ...geometry.value.roads.flat(),
    ...geometry.value.routes.flat(),
    ...trackCoordinates.value,
    ...(trackPointCoordinate.value ? [trackPointCoordinate.value] : []),
  ]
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
  || (layers.track && hasTrackData.value)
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

function location(point) {
  void viewRevision.value
  const p = map?.latLngToContainerPoint([point.lat, point.lng])
  return { x: p?.x ?? 0, y: p?.y ?? 0 }
}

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
  if (!layers.points) return []
  return [...pointGroups.value.entries()].map(([key, records]) => {
    const point = records.find(isSelected) || records[0]
    const title = records.length === 1 ? pointTitle(point) : `${pointTitle(point)}等 ${records.length} 个同位置检测点`
    return { key, records, point, title, ...location(point), color: colors[point.level] || '#6fe2d4' }
  })
})
const selectedPoint = computed(() => layers.points ? pointsWithCoordinates.value.find(isSelected) : undefined)
const trackMarker = computed(() => {
  const point = trackPointCoordinate.value
  if (!point || !layers.track) return null
  return location(point)
})
const detailPoint = computed(() => selectedPoint.value || (layers.points
  ? pointsWithCoordinates.value.find((point) => hovered.value?.id === point.id)
  : undefined))
const detailGroup = computed(() => detailPoint.value ? pointGroups.value.get(coordinateKey(detailPoint.value)) : [])
const detailIndex = computed(() => detailGroup.value.findIndex((point) => point.id === detailPoint.value?.id))
const formatCoordinate = (value, positive, negative) => `${Math.abs(value).toFixed(5)}°${value < 0 ? negative : positive}`

function changeZoom(delta) { map?.setZoom(map.getZoom() + delta) }

function resetView() {
  if (!map) return
  const e = extent.value
  if (e) map.fitBounds([[e.minLat, e.minLng], [e.maxLat, e.maxLng]], { padding: [32, 32], maxZoom: 16 })
  else map.setView([25.04, 102.71], 11)
  viewRevision.value++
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
  if (id == null || !point || !map) return
  layers.points = true
  map.panTo([point.lat, point.lng])
  viewRevision.value++
}

function drawGeometry() {
  if (!map) return
  for (const group of [roadLayer, routeLayer, trackLayer]) group.clearLayers()
  const addLines = (group, lines, style) => {
    for (const line of lines) L.polyline(line.map(({ lat, lng }) => [lat, lng]), style).addTo(group)
  }
  if (layers.roads) addLines(roadLayer, geometry.value.roads, { color: '#48aaff', weight: 3 })
  if (layers.routes) addLines(routeLayer, geometry.value.routes, { color: '#4de5cc', weight: 3, dashArray: '6 5' })
  if (layers.track && trackGeometry.value.length >= 2) {
    addLines(trackLayer, [trackGeometry.value], { color: '#ffd166', weight: 4 })
    for (const point of trackGeometry.value) L.circleMarker([point.lat, point.lng], { radius: 3, color: '#ffe6a6' }).addTo(trackLayer)
  }
}

onMounted(() => {
  map = L.map(mapElement.value, { zoomControl: false, attributionControl: true }).setView([25.04, 102.71], 11)
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 19, attribution: '&copy; Esri, Maxar, Earthstar Geographics',
  }).addTo(map)
  roadLayer = L.layerGroup().addTo(map)
  routeLayer = L.layerGroup().addTo(map)
  trackLayer = L.layerGroup().addTo(map)
  map.on('move zoom resize', () => { viewRevision.value++ })
  resetView()
  drawGeometry()
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => { map?.invalidateSize(); viewRevision.value++ })
    observer.observe(viewport.value)
  }
})

onBeforeUnmount(() => {
  observer?.disconnect()
  map?.remove()
  map = null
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
  touch-action: auto;
}
.screen-map--illustration { cursor: default; }
.screen-map__leaflet { position: absolute; inset: 0; z-index: 0; }
.screen-map__leaflet :deep(.leaflet-container) { background: #0b2139; }
.screen-map__leaflet :deep(.leaflet-control-attribution) { font-size: 9px; }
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
.screen-map__layers i.track { border-top: 2px solid #ffd166; }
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
.screen-map__track-point {
  position: absolute;
  z-index: 2;
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border: 1px solid #ffd166;
  border-radius: 50%;
  background: #ffd16633;
  box-shadow: 0 0 14px #ffd166;
  transform: translate(-50%, -50%);
  pointer-events: none;
}
.screen-map__track-point::before {
  content: '';
  position: absolute;
  inset: -8px;
  border: 1px solid #ffd16688;
  border-radius: 50%;
  animation: track-pulse 1.9s ease-out infinite;
}
.screen-map__track-point span { width: 7px; height: 7px; border-radius: 50%; background: #fff4d2; box-shadow: 0 0 8px #ffd166; }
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
@keyframes track-pulse {
  0% { transform: scale(.65); opacity: .85; }
  80%, 100% { transform: scale(1.35); opacity: 0; }
}
@keyframes map-scan {
  from { background-position: 0 100%; }
  to { background-position: 0 0; }
}
@media (prefers-reduced-motion: reduce) {
  .screen-map button, .screen-map__point.is-high::after, .screen-map__track-point::before, .screen-map__scan { animation: none; transition: none; }
}
@container (max-width: 600px) {
  .screen-map { min-height: 320px; }
  .screen-map__layers, .screen-map__tools { top: 10px; }
  .screen-map__layers, .screen-map__detail { left: 10px; }
  .screen-map__tools { right: 10px; }
}
</style>
