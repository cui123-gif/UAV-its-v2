<template>
  <div
    ref="viewport"
    class="screen-map3d"
    :class="{ 'screen-map3d--illustration': !hasData, 'screen-map3d--panning': drag }"
    :tabindex="hasData ? 0 : undefined"
    :aria-label="hasData ? '3D 数字孪生地图，可用方向键平移' : '3D 数字孪生地图'"
    role="region"
    @pointerdown.self="startPan"
    @pointermove.self="movePan"
    @pointerup.self="endPan"
    @pointercancel.self="endPan"
    @lostpointercapture.self="endPan"
    @keydown.self="panWithKey"
  >
    <div v-if="!hasData" class="screen-map3d__image" aria-hidden="true" />

    <div v-if="hasData" class="screen-map3d__scene" :style="sceneStyle">
      <div class="screen-map3d__ground">
        <div class="screen-map3d__grid" />
        <div class="screen-map3d__fog" />
        <svg v-if="layers.roads" class="screen-map3d__roads" :viewBox="`0 0 ${projWidth} ${projHeight}`" preserveAspectRatio="none">
          <polyline v-for="(line, i) in projectedRoads" :key="'r'+i" :points="line" fill="none" stroke="var(--hud-blue, #2f8bff)" stroke-width="2" stroke-linejoin="round" />
        </svg>
        <svg v-if="layers.routes" class="screen-map3d__routes" :viewBox="`0 0 ${projWidth} ${projHeight}`" preserveAspectRatio="none">
          <polyline v-for="(line, i) in projectedRoutes" :key="'t'+i" :points="line" fill="none" stroke="var(--hud-success, #35f0d0)" stroke-width="1.5" stroke-dasharray="6 4" stroke-linejoin="round" />
        </svg>
        <div v-if="layers.buildings" class="screen-map3d__buildings">
          <div v-for="b in buildings" :key="b.id" class="screen-map3d__building" :style="b.style" />
        </div>
      </div>
    </div>

    <div v-if="hasData && layers.points" class="screen-map3d__markers" :style="markerStyle">
      <button
        v-for="marker in markers"
        :key="marker.key"
        type="button"
        class="screen-map3d__point"
        :class="{ 'is-active': isSelected(marker.point), 'is-high': marker.records.some((r) => Number(r.level) >= 3), 'is-group': marker.records.length > 1 }"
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
    </div>

    <div class="screen-map3d__layers" role="group" aria-label="地图图层">
      <button v-for="layer in layerList" :key="layer.key" type="button" :aria-label="layer.label" :aria-pressed="layers[layer.key]" @click="toggleLayer(layer.key)">
        <i :class="layer.key" aria-hidden="true" />{{ layer.label }}
      </button>
    </div>

    <div v-if="hasData" class="screen-map3d__tools" role="group" aria-label="地图缩放">
      <span class="screen-map3d__north" aria-label="上方为北">▲<small>N</small></span>
      <button type="button" title="放大地图" aria-label="放大地图" :disabled="zoom >= 8" @click="changeZoom(2)">+</button>
      <button type="button" title="缩小地图" aria-label="缩小地图" :disabled="zoom <= 0.5" @click="changeZoom(0.5)">−</button>
      <button type="button" title="重置视图" aria-label="重置视图" @click="resetView"><i class="screen-map3d__fit" /></button>
    </div>

    <div v-if="!hasData || !hasVisibleData" class="screen-map3d__empty" role="status">
      <i class="screen-map3d__crosshair" aria-hidden="true" />
      <strong>{{ emptyMessage }}</strong>
      <span>{{ emptyHint }}</span>
    </div>

    <aside v-if="detailPoint" class="screen-map3d__detail" aria-label="检测点详情">
      <div class="screen-map3d__detail-head">
        <strong>{{ pointTitle(detailPoint) }}</strong>
        <button v-if="selectedPoint" type="button" aria-label="关闭点位详情" @click="closeDetails">×</button>
      </div>
      <p v-if="detailPoint.detail || detailPoint.roadName">{{ detailPoint.detail || detailPoint.roadName }}</p>
      <div class="screen-map3d__detail-meta">
        <span v-if="detailPoint.level">等级 {{ detailPoint.level }}</span>
        <span v-if="Number.isFinite(detailPoint.conf)">置信度 {{ Math.round(detailPoint.conf * 100) }}%</span>
      </div>
      <small>{{ formatCoordinate(detailPoint.lat, 'N', 'S') }} · {{ formatCoordinate(detailPoint.lng, 'E', 'W') }}</small>
      <div v-if="selectedPoint && detailGroup.length > 1" class="screen-map3d__detail-pages">
        <button type="button" aria-label="上一条同位置记录" @click="stepDetails(-1)">‹</button>
        <span>{{ detailIndex + 1 }} / {{ detailGroup.length }} 条同位置记录</span>
        <button type="button" aria-label="下一条同位置记录" @click="stepDetails(1)">›</button>
      </div>
      <RouterLink v-if="detailPoint.to && selectedPoint" :to="detailPoint.to">查看检测记录 <span aria-hidden="true">↗</span></RouterLink>
    </aside>

    <div class="screen-map3d__footer">
      <span>{{ hasData ? '数字孪生 · CSS 3D' : '巡检影像示意' }}</span>
      <span v-if="hasData">{{ pointsWithCoordinates.length }} 个定位点</span>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch, watchPostEffect } from 'vue'
import { RouterLink } from 'vue-router'
import { useScreenProjection, coordinateKey } from './useScreenProjection'

const props = defineProps({
  points: { type: Array, default: () => [] },
  roads: { type: Array, default: () => [] },
  routes: { type: Array, default: () => [] },
  selectedId: { type: [Number, String], default: null },
  loading: Boolean,
  error: Boolean,
  motion: { type: Boolean, default: true },
  renderer: { type: String, default: 'css3d' },
})
const emit = defineEmits(['select'])

const layerList = [
  { key: 'roads', label: '路段' },
  { key: 'routes', label: '航线' },
  { key: 'points', label: '病害点' },
  { key: 'buildings', label: '建筑' },
]
const colors = { 1: '#65a9ff', 2: '#f5d57d', 3: '#ffa96b', 4: '#ff7983' }
const layers = reactive({ roads: true, routes: true, points: true, buildings: true })
const viewport = ref(null)
const size = ref({ width: 0, height: 0 })
const hovered = ref(null)
const drag = ref(null)
const zoom = ref(1)
const offset = ref({ x: 0, y: 0 })
let observer

const { pointsWithCoordinates, geometry, extent, hasData, projection, pointGroups } = useScreenProjection(props, size, zoom, offset)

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

const projWidth = computed(() => projection.value?.width || 680)
const projHeight = computed(() => projection.value?.height || 380)

const sceneStyle = computed(() => ({ '--map3d-zoom': zoom.value }))
const markerStyle = computed(() => ({ width: projWidth.value + 'px', height: projHeight.value + 'px' }))

function projectPolyline(vertices) {
  const view = projection.value
  if (!view) return ''
  return vertices.map((p) => { const { x, y } = view.location(p); return `${x.toFixed(1)},${y.toFixed(1)}` }).join(' ')
}
const projectedRoads = computed(() => layers.roads ? geometry.value.roads.map(projectPolyline) : [])
const projectedRoutes = computed(() => layers.routes ? geometry.value.routes.map(projectPolyline) : [])

function hashSeed(a, b) {
  const s = Math.sin(a * 12.9898 + b * 78.233) * 43758.5453
  return s - Math.floor(s)
}
const buildings = computed(() => {
  const view = projection.value
  if (!view || !layers.buildings) return []
  const result = []
  let id = 0
  for (const vertices of geometry.value.roads) {
    for (let i = 0; i < vertices.length - 1; i++) {
      const a = vertices[i], b = vertices[i + 1]
      for (let t = 0.2; t < 1; t += 0.25) {
        const lng = a.lng + (b.lng - a.lng) * t
        const lat = a.lat + (b.lat - a.lat) * t
        const seed = hashSeed(lng, lat)
        const { x, y } = view.location({ lng, lat })
        const h = 20 + seed * 100
        const w = 15 + hashSeed(lat, lng) * 25
        const side = seed > 0.5 ? 1 : -1
        result.push({
          id: id++,
          style: {
            left: `${x + side * w * 0.6}px`,
            top: `${y}px`,
            width: `${w}px`,
            height: `${w}px`,
            '--bld-h': `${h}px`,
          },
        })
        if (result.length >= 150) return result
      }
    }
  }
  return result
})

const isSelected = (point) => props.selectedId != null && String(point.id) === String(props.selectedId)
const pointTitle = (point) => point.title || '检测点'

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
const detailPoint = computed(() => selectedPoint.value || (layers.points ? pointsWithCoordinates.value.find((p) => hovered.value?.id === p.id) : undefined))
const detailGroup = computed(() => detailPoint.value ? pointGroups.value.get(coordinateKey(detailPoint.value)) : [])
const detailIndex = computed(() => detailGroup.value.findIndex((p) => p.id === detailPoint.value?.id))
const formatCoordinate = (value, positive, negative) => `${Math.abs(value).toFixed(5)}°${value < 0 ? negative : positive}`

function updateSize() {
  if (viewport.value) size.value = { width: viewport.value.clientWidth, height: viewport.value.clientHeight }
}
function changeZoom(multiple) {
  const next = Math.min(8, Math.max(0.5, zoom.value * multiple))
  const ratio = next / zoom.value
  offset.value = { x: offset.value.x * ratio, y: offset.value.y * ratio }
  zoom.value = next
}
function resetView() { zoom.value = 1; offset.value = { x: 0, y: 0 } }
function startPan(event) {
  if (!hasData.value || event.button !== 0) return
  const map = event.currentTarget
  const bounds = map.getBoundingClientRect()
  drag.value = { id: event.pointerId, originX: event.clientX, originY: event.clientY, ...offset.value, scale: bounds.width && map.offsetWidth ? map.offsetWidth / bounds.width : 1 }
  map.setPointerCapture(event.pointerId)
}
function movePan(event) {
  const start = drag.value
  if (!start || start.id !== event.pointerId) return
  offset.value = { x: start.x + (event.clientX - start.originX) * start.scale, y: start.y + (event.clientY - start.originY) * start.scale }
}
function endPan(event) { if (drag.value?.id === event.pointerId) drag.value = null }
function panWithKey(event) {
  if (!hasData.value) return
  const delta = { ArrowLeft: [32, 0], ArrowRight: [-32, 0], ArrowUp: [0, 32], ArrowDown: [0, -32] }[event.key]
  if (!delta) return
  event.preventDefault()
  offset.value = { x: offset.value.x + delta[0], y: offset.value.y + delta[1] }
}
function closeDetails() { hovered.value = null; emit('select', null) }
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
  const point = pointsWithCoordinates.value.find((r) => String(r.id) === String(id))
  const view = projection.value
  if (id == null || !point || !view) return
  layers.points = true
  const { x, y } = view.location(point)
  if (x < 30 || y < 40 || x > view.width - 50 || y > view.height - 45) {
    offset.value = { x: offset.value.x + view.width / 2 - x, y: offset.value.y + view.height / 2 - y }
  }
}

onMounted(() => {
  updateSize()
  if (typeof ResizeObserver !== 'undefined') { observer = new ResizeObserver(updateSize); observer.observe(viewport.value) }
  window.addEventListener('resize', updateSize)
})
onBeforeUnmount(() => { observer?.disconnect(); window.removeEventListener('resize', updateSize) })
watch(hasData, resetView)
watch(() => props.selectedId, focusPoint, { flush: 'post' })
defineExpose({ focusPoint, resetView })
</script>

<style scoped>
.screen-map3d {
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
.screen-map3d--panning { cursor: grabbing; user-select: none; }
.screen-map3d--illustration { cursor: default; }
.screen-map3d__image {
  position: absolute; inset: 0; pointer-events: none;
  background: radial-gradient(ellipse at 52% 48%, #06315a33 5%, #071830b0 56%, #061124 95%),
    linear-gradient(180deg, #061124 1%, #0b1a2790 28%, #08141c40 56%, #061124 100%),
    url('@/assets/road-hero-mountain-v2.jpg') 53% 58% / cover;
}
.screen-map3d__scene {
  position: absolute; inset: 0;
  perspective: 1200px;
  pointer-events: none;
}
.screen-map3d__ground {
  position: absolute; top: 50%; left: 50%;
  width: 100%; height: 100%;
  transform: translate(-50%, -50%) rotateX(60deg) scale(var(--map3d-zoom, 1));
  transform-style: preserve-3d;
}
.screen-map3d__grid {
  position: absolute; inset: 0;
  background-image: linear-gradient(90deg, rgba(92,229,254,0.06) 1px, transparent 1px), linear-gradient(rgba(92,229,254,0.06) 1px, transparent 1px);
  background-size: 40px 40px;
  mask-image: radial-gradient(ellipse at center, #000 20%, transparent 70%);
  -webkit-mask-image: radial-gradient(ellipse at center, #000 20%, transparent 70%);
}
.screen-map3d__fog {
  position: absolute; inset: 0;
  background: radial-gradient(ellipse at center, transparent 30%, rgba(3,8,15,0.85) 90%);
}
.screen-map3d__roads, .screen-map3d__routes {
  position: absolute; inset: 0; width: 100%; height: 100%;
  filter: drop-shadow(0 0 4px currentColor);
}
.screen-map3d__roads polyline { filter: drop-shadow(0 0 6px rgba(47,139,255,0.6)); }
.screen-map3d__routes polyline { filter: drop-shadow(0 0 4px rgba(53,240,208,0.5)); }
.screen-map3d__buildings { position: absolute; inset: 0; }
.screen-map3d__building {
  position: absolute;
  width: 20px; height: 20px;
  transform: translateZ(var(--bld-h, 40px));
  background: rgba(47, 139, 255, 0.18);
  backdrop-filter: blur(2px);
  border: 1px solid rgba(92, 229, 254, 0.3);
  box-shadow: 0 0 8px rgba(47, 139, 255, 0.2);
  clip-path: polygon(10% 0, 100% 0, 100% 90%, 90% 100%, 0 100%, 0 10%);
}
.screen-map3d__markers {
  position: absolute; top: 50%; left: 50%;
  transform: translate(-50%, -50%);
  pointer-events: none;
}
.screen-map3d__point {
  position: absolute; z-index: 1;
  display: grid; place-items: center;
  width: 26px; height: 26px; padding: 0; border: 0; border-radius: 50%;
  background: none; cursor: pointer; transform: translate(-50%, -50%);
  pointer-events: auto;
}
.screen-map3d__point::before, .screen-map3d__point::after { content: ''; grid-area: 1 / 1; border-radius: 50%; }
.screen-map3d__point::before { width: 8px; height: 8px; border: 1px solid #08141f; background: var(--point-color); box-shadow: 0 0 12px var(--point-color); }
.screen-map3d__point::after { width: 16px; height: 16px; border: 1px solid var(--point-color); opacity: .46; }
.screen-map3d__point.is-high::after { animation: point-pulse-3d 2.8s ease-out infinite; }
.screen-map3d__point.is-active, .screen-map3d__point:hover { z-index: 2; background: #061827a9; box-shadow: 0 0 0 1px var(--point-color); }
.screen-map3d__point.is-active::after { opacity: .9; animation: none; }
.screen-map3d__point.is-group::before { width: 20px; height: 20px; background: #081b2b; border-color: var(--point-color); }
.screen-map3d__point.is-group::after { width: 24px; height: 24px; }
.screen-map3d__point span { grid-area: 1 / 1; z-index: 1; color: var(--point-color); font: 700 10px/1 ui-monospace, monospace; }
.screen-map3d button { font: inherit; color: inherit; }
.screen-map3d button:focus-visible, .screen-map3d:focus-visible { outline: 2px solid #8be7fa; outline-offset: -2px; }
.screen-map3d__layers { position: absolute; z-index: 2; top: 14px; left: 14px; display: flex; gap: 5px; }
.screen-map3d__layers button, .screen-map3d__tools button {
  display: inline-flex; justify-content: center; align-items: center;
  border: 1px solid #7eacd544; background: #0b1d2bea; border-radius: 5px; cursor: pointer;
  transition: background .18s, border-color .18s, color .18s;
}
.screen-map3d__layers button { min-height: 30px; gap: 6px; padding: 0 9px; font-size: 11px; white-space: nowrap; }
.screen-map3d__layers button[aria-pressed='false'] { color: #90a6bb; background: #0c1723df; }
.screen-map3d__layers button:hover, .screen-map3d__tools button:not(:disabled):hover { background: #142c3f; border-color: #6cbbd998; }
.screen-map3d__layers i { display: block; width: 11px; border-top: 2px solid #48aaff; }
.screen-map3d__layers i.routes { border-top: 2px dashed #4de5cc; }
.screen-map3d__layers i.points { width: 6px; height: 6px; border: 0; border-radius: 50%; background: #ffa96b; }
.screen-map3d__layers i.buildings { width: 10px; height: 10px; border: 1px solid #48aaff; border-radius: 1px; }
.screen-map3d__tools { position: absolute; z-index: 2; top: 14px; right: 14px; display: grid; justify-items: center; gap: 4px; }
.screen-map3d__tools button { width: 30px; height: 30px; font: 400 16px/1 system-ui, sans-serif; }
.screen-map3d__tools button:disabled { opacity: .45; cursor: default; }
.screen-map3d__north { display: grid; place-items: center; gap: 1px; margin-bottom: 5px; font: 11px/1 monospace; color: #89d7f5; }
.screen-map3d__north small { color: #b6cde0; font-size: 9px; }
.screen-map3d__fit { width: 11px; height: 11px; background: linear-gradient(currentColor 0 0) center / 4px 1px no-repeat, linear-gradient(currentColor 0 0) center / 1px 4px no-repeat; border: 1px solid currentColor; border-radius: 50%; }
.screen-map3d__empty { position: absolute; inset: auto 44px 50px 14px; display: grid; justify-items: start; gap: 7px; pointer-events: none; }
.screen-map3d__empty strong { font-size: 15px; font-weight: 600; text-shadow: 0 1px 6px #08111b; }
.screen-map3d__empty span { font-size: 12px; color: #bbcede; text-shadow: 0 1px 6px #08111b; }
.screen-map3d__crosshair { width: 18px; height: 18px; margin-bottom: 2px; border: 1px solid #79cfe991; background: linear-gradient(#79cfe9 0 0) center / 8px 1px no-repeat, linear-gradient(#79cfe9 0 0) center / 1px 8px no-repeat; border-radius: 50%; }
.screen-map3d__detail { position: absolute; z-index: 3; left: 14px; bottom: 36px; display: grid; gap: 5px; min-width: min(205px, 70%); max-width: calc(100% - 56px); padding: 10px 11px; overflow-wrap: anywhere; border: 1px solid #7eacd566; border-radius: 6px; background: #0b1b29f5; box-shadow: 0 4px 22px #070f1c6b; font-size: 12px; }
.screen-map3d__detail-head { display: flex; align-items: center; justify-content: space-between; gap: 14px; }
.screen-map3d__detail-head button, .screen-map3d__detail-pages button { width: 24px; height: 24px; padding: 0; border: 0; border-radius: 4px; background: #142d42; cursor: pointer; }
.screen-map3d__detail p { margin: 0; color: #b9cde1; }
.screen-map3d__detail-meta { display: flex; gap: 8px; color: #f4b277; }
.screen-map3d__detail-meta:empty { display: none; }
.screen-map3d__detail small { color: #a7bdd2; font: 10px/1.4 ui-monospace, monospace; }
.screen-map3d__detail-pages { display: flex; align-items: center; gap: 6px; color: #b9cde1; }
.screen-map3d__detail a { color: #89d9f3; justify-self: start; }
.screen-map3d__footer { position: absolute; inset: auto 14px 11px; display: flex; justify-content: space-between; gap: 6px; color: #92adc4; font-size: 10px; pointer-events: none; }
@keyframes point-pulse-3d { 0% { transform: scale(.8); opacity: .7; } 75%, 100% { transform: scale(1.55); opacity: 0; } }
@media (prefers-reduced-motion: reduce) { .screen-map3d button, .screen-map3d__point.is-high::after { animation: none; transition: none; } }
@container (max-width: 600px) {
  .screen-map3d { min-height: 320px; }
  .screen-map3d__layers, .screen-map3d__tools { top: 10px; }
  .screen-map3d__layers, .screen-map3d__detail { left: 10px; }
  .screen-map3d__tools { right: 10px; }
}
</style>