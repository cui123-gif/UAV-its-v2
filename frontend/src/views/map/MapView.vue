<template>
  <div class="page-card map-view">
    <header class="business-hero map-hero">
      <div class="map-fx" aria-hidden="true">
        <svg viewBox="0 0 800 160">
          <path class="c1" d="M70,122 C140,58 262,50 344,78 C426,106 520,94 604,58 C664,32 744,40 786,70" />
          <path class="c2" d="M48,58 C146,110 258,122 360,96 C462,70 562,90 634,120 C702,148 762,136 792,108" />
          <path class="c3" d="M170,152 C214,100 318,78 420,92 C522,106 604,142 706,130" />
          <path class="c4" d="M0,30 C92,52 172,18 262,34 C362,52 452,18 562,26 C664,34 744,8 800,20" />
          <path class="c5" d="M226,12 C292,58 386,70 470,44 C536,22 604,14 656,42 C700,66 726,64 756,48" />
        </svg>
        <span class="pin pin-a"></span>
        <span class="pin pin-b"></span>
      </div>
      <div>
        <span class="business-hero__eyebrow">UAV-ITS / GEO BOARD</span>
        <h1>病害地图看板</h1>
        <p>基于真实影像 GPS 与路段坐标，呈现病害与路线的空间分布。</p>
      </div>
      <div class="business-hero__count"><strong>{{ points.length }}</strong><span>地图点位</span></div>
    </header>
    <div class="toolbar map-toolbar">
      <span class="map-attr">Leaflet 卫星影像 · WGS-84</span>
      <div class="map-layers">
        <span>图层</span>
        <el-checkbox v-model="layers.roads">路段</el-checkbox>
        <el-checkbox v-model="layers.routes">航线</el-checkbox>
        <el-checkbox v-model="layers.detections">病害点</el-checkbox>
      </div>
      <span v-if="focusHint" class="map-focus">{{ focusHint }}</span>
      <el-button v-if="hasFocus" size="small" @click="clearFocus">查看全部图层</el-button>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>

    <div class="map-search-bar">
      <div class="map-search-input-wrap">
        <el-input
          v-model="searchQuery"
          clearable
          placeholder="搜索地点、路段、航线或经纬度（如 25.04, 102.71）"
          @keyup.enter="runSearch"
          @clear="clearSearch"
        />
        <div v-if="searchOpen" class="map-search-results" role="listbox">
          <button
            v-for="item in searchResults"
            :key="item.id"
            type="button"
            class="map-search-item"
            @click="selectSearchResult(item)"
          >
            <span class="map-search-kind">{{ KIND_LABEL[item.kind] || '地点' }}</span>
            <span class="map-search-main">
              <strong>{{ item.label }}</strong>
              <small>{{ item.detail }}</small>
            </span>
          </button>
          <div v-if="searchNotice" class="map-search-notice">{{ searchNotice }}</div>
        </div>
      </div>
      <el-button type="primary" :loading="searching" @click="runSearch">搜索</el-button>
      <el-button v-if="searchMarker" size="small" @click="clearSearchMarker">清除定位</el-button>
    </div>

    <div v-if="loadError" class="map-error">地图数据加载失败 <el-button link type="primary" @click="load">重试</el-button></div>
    <div v-if="mapError" class="map-error" role="alert">{{ mapError }} <el-button link type="primary" @click="initMap">重试</el-button></div>
    <div ref="mapEl" v-show="!mapError" class="map-canvas" />
    <p class="map-note">
      按危害等级着色：Ⅰ蓝 / Ⅱ黄 / Ⅲ橙 / Ⅳ红；航线为绿色实线，规划入口见「航线管理」。
      影像与航线坐标以 WGS-84 保存，Leaflet 卫星底图直接使用原始坐标。
      病害点坐标取自真实影像 GPS，路段与航线几何取自台账数据，系统不生成任何模拟点位。
    </p>

    <el-empty v-if="nothingToShow" style="margin-top:12px"
              description="暂无带 GPS 坐标的病害、路段或航线数据。地图点位来自真实影像 GPS，不做任何模拟生成。" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Refresh } from '@element-plus/icons-vue'
import { detectionsApi, roadsApi, routesApi } from '@/api/business'
import { createImageryMap } from '@/utils/imageryMap'
import { parseCoordinateQuery, searchLocalGeo, searchRemotePlaces } from './mapSearch'

const COLOR = { 1: '#409eff', 2: '#e6a23c', 3: '#ff7a45', 4: '#f56c6c' }
const ROAD_COLOR = '#1a73e8'
const ROUTE_COLOR = '#20dfa1'
const SEARCH_COLOR = '#35d6ff'
const KIND_LABEL = { coord: '坐标', road: '路段', route: '航线', detection: '病害', place: '地点' }

const router = useRouter()
const currentRoute = useRoute()
const mapEl = ref(null)
const layers = reactive({ roads: true, routes: true, detections: true })
const points = ref([])
const lines = ref([])
const routes = ref([])
const loadError = ref(false)
const mapError = ref('')
const searchQuery = ref('')
const searchResults = ref([])
const searchOpen = ref(false)
const searching = ref(false)
const searchNotice = ref('')
const searchMarker = ref(null)

let map = null
let roadLayer = null
let routeLayer = null
let waypointLayer = null
let pointLayer = null
let searchLayer = null
let searchAbort = null
let disposed = false

const asId = (value) => {
  const id = Number(value)
  return Number.isInteger(id) && id > 0 ? id : null
}
const focusRouteId = computed(() => asId(currentRoute.query?.route))
const focusRoadId = computed(() => asId(currentRoute.query?.road))
const focusDetectionId = computed(() => asId(currentRoute.query?.detection))
const hasFocus = computed(() => focusRouteId.value !== null || focusRoadId.value !== null || focusDetectionId.value !== null)
const focusedRoute = computed(() => routes.value.find((r) => r.id === focusRouteId.value) || null)
const renderableRoutes = computed(() => routes.value.filter((r) => geometryPoints(r.geometry).length >= 2))
const nothingToShow = computed(() => !points.value.length && !lines.value.length && !renderableRoutes.value.length)
const focusHint = computed(() => {
  if (focusedRoute.value) return `已定位航线「${focusedRoute.value.name}」，其余图层已淡化`
  if (focusRoadId.value !== null) return `已定位路段，其余图层已淡化`
  if (focusDetectionId.value !== null) return `已定位病害点 ${focusDetectionId.value}`
  return ''
})

const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]
))
const fmt = (value, suffix = '') => (value === null || value === undefined ? '-' : `${value}${suffix}`)

function geometryPoints(geometry) {
  const coords = geometry?.coordinates
  if (!Array.isArray(coords)) return []
  return coords
    .filter((c) => Array.isArray(c) && c.length >= 2 && Number.isFinite(c[0]) && Number.isFinite(c[1]))
    .map(([lng, lat]) => ({ lat, lng }))
}

function routeWaypoints(route) {
  const list = Array.isArray(route?.waypoints) ? route.waypoints : []
  return list
    .filter((w) => Number.isFinite(w.lat) && Number.isFinite(w.lng))
    .slice()
    .sort((a, b) => (a.index ?? 0) - (b.index ?? 0))
    .map((w) => ({ lat: w.lat, lng: w.lng }))
}

function routeBoundsPoints(route) {
  return [...geometryPoints(route.geometry), ...routeWaypoints(route)]
}

function popupStyle(title = false) {
  return 'display:block;padding:2px 0;font-size:12px;line-height:1.7'
    + (title ? ';font-weight:700;font-size:13px' : '')
}

function routePopup(route) {
  const link = `/routes?focus=${route.id}`
  return `<div>
    <span style="${popupStyle(true)}">${esc(route.name)}</span>
    <span style="${popupStyle()}">航点数：${fmt(route.waypoint_count, ' 个')}</span>
    <span style="${popupStyle()}">里程：${fmt(route.distance_km, ' km')}</span>
    <span style="${popupStyle()}">预计时长：${fmt(route.est_duration_min, ' min')}</span>
    <span style="${popupStyle()}">关联路段：${esc(route.road_name || '-')}</span>
    <a href="${link}" style="display:inline-block;margin-top:6px;color:#1558a5">打开航线规划</a>
  </div>`
}

const detectionPoint = ({ image }) => ({ lat: image.gps_lat, lng: image.gps_lng })
const detectionPopup = (item) => `<b>${esc(item.cls_name || item.cls)}</b><br/>等级：${esc(item.level || '-')}<br/>
  置信度：${esc(item.conf ?? '-')}<br/><img src="${esc(item.image.url)}" alt="" style="width:120px;margin-top:6px;border-radius:4px" />`
const searchPopup = (marker) => `<div>
  <span style="${popupStyle(true)}">${esc(marker.label)}</span>
  <span style="${popupStyle()}">${esc(marker.detail)}</span>
  <span style="${popupStyle()}">坐标：${marker.point.lat.toFixed(5)}, ${marker.point.lng.toFixed(5)}</span>
</div>`

function applyFocus() {
  const route = focusedRoute.value
  if (route) {
    map.fit(routeBoundsPoints(route), 16)
  } else if (focusRoadId.value !== null) {
    const road = lines.value.find((r) => r.id === focusRoadId.value)
    map.fit(geometryPoints(road?.geometry), 15)
  } else if (focusDetectionId.value !== null) {
    const detection = points.value.find((item) => item.id === focusDetectionId.value)
    if (detection) {
      map.fit([detectionPoint(detection)], 15)
      if (layers.detections) map.openPopup(detectionPoint(detection), detectionPopup(detection))
    }
  } else if (searchMarker.value) {
    map.fit([searchMarker.value.point], 15)
  } else {
    map.fit(points.value.map(detectionPoint), 15)
  }
}

function render() {
  if (!map) return
  map.closePopup()
  const dim = Boolean(focusedRoute.value || focusRoadId.value !== null)
  roadLayer.set(layers.roads ? lines.value.map((road) => {
    const faded = dim && road.id !== focusRoadId.value
    return { points: geometryPoints(road.geometry), color: faded ? 'rgba(26,115,232,.22)' : ROAD_COLOR,
      width: faded ? 2 : 3, popup: esc(road.name) }
  }).filter((line) => line.points.length >= 2) : [])
  routeLayer.set(layers.routes ? renderableRoutes.value.map((route) => {
    const active = route.id === focusRouteId.value
    return { points: geometryPoints(route.geometry), width: active ? 4 : 3, popup: routePopup(route),
      color: dim && !active ? 'rgba(32,223,161,.3)' : ROUTE_COLOR }
  }) : [])
  waypointLayer.set(layers.routes ? routeWaypoints(focusedRoute.value).map((point, index) => ({
    point, color: ROUTE_COLOR, label: String(index + 1), size: 16,
  })) : [])
  pointLayer.set(layers.detections ? points.value.map((item) => ({
    point: detectionPoint(item), color: COLOR[item.level] || '#409eff', size: dim ? 8 : 14,
    opacity: dim ? 0.45 : 1, popup: detectionPopup(item), title: item.cls_name || item.cls,
  })) : [])
  searchLayer?.set(searchMarker.value ? [{
    point: searchMarker.value.point,
    color: SEARCH_COLOR,
    size: 18,
    selected: true,
    label: '⌖',
    title: searchMarker.value.label,
    popup: searchPopup(searchMarker.value),
  }] : [])
  applyFocus()
}

async function load() {
  try {
    const [dets, roads, list] = await Promise.all([
      detectionsApi.list(), roadsApi.list(), routesApi.list(),
    ])
    points.value = dets.filter((d) => Number.isFinite(d.image?.gps_lat) && Number.isFinite(d.image?.gps_lng))
    lines.value = roads.filter((r) => r.geometry)
    routes.value = Array.isArray(list) ? list : []
    loadError.value = false
  } catch {
    loadError.value = true
  } finally {
    render()
  }
}

async function initMap() {
  mapError.value = ''
  try {
    const instance = createImageryMap(mapEl.value, { zoom: 11, center: { lat: 25.04, lng: 102.71 } })
    if (disposed) { instance.destroy(); return }
    map = instance
    roadLayer = map.makeLineLayer({ zIndex: 1 })
    routeLayer = map.makeLineLayer({ zIndex: 2 })
    waypointLayer = map.makePointLayer()
    pointLayer = map.makePointLayer()
    searchLayer = map.makePointLayer()
    render()
  } catch (error) {
    map?.destroy()
    map = null
    if (!disposed) mapError.value = error.message
  }
}

function clearFocus() {
  router.replace({ query: {} })
}

async function runSearch() {
  const query = searchQuery.value.trim()
  searchAbort?.abort()
  if (!query) {
    searchResults.value = []
    searchNotice.value = ''
    searchOpen.value = false
    return
  }

  const local = searchLocalGeo({
    query,
    roads: lines.value,
    routes: routes.value,
    detections: points.value,
  })
  searchResults.value = local
  searchNotice.value = ''
  searchOpen.value = true

  if (parseCoordinateQuery(query) && local.length === 1) {
    selectSearchResult(local[0])
    return
  }

  const controller = new AbortController()
  searchAbort = controller
  searching.value = true
  try {
    const remote = await searchRemotePlaces(query, { signal: controller.signal })
    if (controller.signal.aborted) return
    const merged = [...local, ...remote]
    searchResults.value = merged
    if (!merged.length) {
      searchNotice.value = '未找到匹配地点，可尝试更具体的地名或输入经纬度（如 25.04, 102.71）'
    }
  } catch (err) {
    if (err?.name === 'AbortError') return
    if (!local.length) {
      searchNotice.value = '在线地点搜索暂不可用，可搜索本地路段/航线或输入经纬度'
    }
  } finally {
    if (searchAbort === controller) {
      searching.value = false
    }
  }
}

function selectSearchResult(item) {
  searchOpen.value = false
  searchNotice.value = ''
  if (item.kind === 'road') {
    searchMarker.value = null
    router.replace({ query: { road: item.roadId } })
  } else if (item.kind === 'route') {
    searchMarker.value = null
    router.replace({ query: { route: item.routeId } })
  } else if (item.kind === 'detection') {
    searchMarker.value = null
    router.replace({ query: { detection: item.detectionId } })
  } else if (item.point) {
    if (hasFocus.value) router.replace({ query: {} })
    searchMarker.value = { point: item.point, label: item.label, detail: item.detail }
    render()
    map?.openPopup(item.point, searchPopup(searchMarker.value))
  }
}

function clearSearchMarker() {
  searchMarker.value = null
  render()
}

function clearSearch() {
  searchAbort?.abort()
  searching.value = false
  searchQuery.value = ''
  searchResults.value = []
  searchNotice.value = ''
  searchOpen.value = false
  if (searchMarker.value) {
    searchMarker.value = null
    render()
  }
}

onMounted(() => {
  initMap()
  load()
})

onBeforeUnmount(() => {
  disposed = true
  searchAbort?.abort()
  map?.destroy()
  map = null
})

watch([focusRouteId, focusRoadId, focusDetectionId], render)
watch(layers, render, { deep: true })

defineExpose({ load, render, layers, points, lines, routes, runSearch, selectSearchResult, clearSearch })
</script>

<style scoped>
.map-view{display:grid;gap:10px}
.map-toolbar{align-items:center;margin-bottom:0}
.map-search-bar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.map-search-input-wrap{position:relative;flex:1;min-width:240px;max-width:520px}
.map-search-results{position:absolute;left:0;right:0;top:calc(100% + 6px);z-index:1200;max-height:280px;overflow-y:auto;padding:4px;border:1px solid rgba(53,214,255,.35);border-radius:8px;background:#071b28;box-shadow:0 12px 28px rgba(0,0,0,.45)}
.map-search-item{display:flex;align-items:center;gap:10px;width:100%;padding:8px 10px;border:0;border-radius:6px;background:transparent;color:#e6f4ff;text-align:left;cursor:pointer}
.map-search-item:hover{background:rgba(53,214,255,.12)}
.map-search-kind{flex-shrink:0;padding:2px 6px;border-radius:4px;background:rgba(53,214,255,.16);color:#35d6ff;font-size:11px}
.map-search-main{display:grid;gap:2px;min-width:0}
.map-search-main strong{font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.map-search-main small{font-size:11px;color:#8cb0c7;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.map-search-notice{padding:8px 10px;font-size:12px;color:#9fc0d4}
.map-layers{display:flex;align-items:center;gap:8px;padding:0 12px;border-left:1px solid rgba(46,156,213,.22);border-right:1px solid rgba(46,156,213,.22)}
.map-layers span{font-size:10px;color:#7194aa;letter-spacing:1px}
.map-focus{font-size:11px;color:#5fe0b8}
.map-attr{color:#a3c2d3;font-size:12px}
.map-canvas{height:calc(100vh - 420px);min-height:420px;border:1px solid #24546f;border-radius:8px;overflow:hidden;background:#08192a}
.map-note{margin:0;font-size:11px;color:#628198;line-height:1.7}
.map-error{padding:8px 12px;border:1px solid #8a3b46;border-radius:7px;background:#3a162066;color:#ffb3bd;font-size:11px}
@media(max-width:900px){.map-toolbar{align-items:stretch}}

.map-hero {
  border-color: rgba(53, 214, 255, .22);
  background:
    radial-gradient(circle at 70% 30%, rgba(53, 214, 255, .12), transparent 50%),
    linear-gradient(120deg, #061b26, #082634 55%, #04121c);
}
.map-hero::after { content: none; }
.map-hero > div:not(.map-fx) { position: relative; z-index: 2; }
.map-hero .business-hero__count {
  z-index: 2;
  border-color: rgba(53, 214, 255, .3);
  background: rgba(6, 31, 45, .68);
}
.map-hero .business-hero__count strong { color: #35d6ff; }
.map-hero h1 { letter-spacing: .5px; }

.map-fx { position: absolute; inset: 0; z-index: 0; pointer-events: none; overflow: hidden; }
.map-fx svg { position: absolute; right: 0; top: 0; width: 60%; height: 100%; opacity: .45; }
.map-fx path {
  fill: none;
  stroke: rgba(70, 200, 235, .35);
  stroke-width: 1;
  animation: map-contour 10s ease-in-out infinite;
}
.map-fx .c2 { animation-duration: 12s; animation-delay: -1.5s; }
.map-fx .c3 { animation-duration: 14s; animation-delay: -3s; }
.map-fx .c4 { animation-duration: 8s; animation-delay: -4.5s; }
.map-fx .c5 { animation-duration: 11s; animation-delay: -6s; }

.map-fx .pin {
  position: absolute;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #35d6ff;
  box-shadow: 0 0 9px rgba(53, 214, 255, .85);
  transform: translate(-50%, -50%);
}
.map-fx .pin-a { left: 46%; top: 38%; }
.map-fx .pin-b { left: 58%; top: 62%; }
.map-fx .pin::before {
  content: '';
  position: absolute;
  left: 50%;
  top: 50%;
  width: 16px;
  height: 16px;
  margin: -8px 0 0 -8px;
  border: 1px solid rgba(53, 214, 255, .6);
  border-radius: 50%;
  animation: map-pin 3.6s ease-out infinite;
}
.map-fx .pin-b::before { animation-delay: 1.8s; }

@keyframes map-contour {
  0%, 100% { transform: translateY(-4px); opacity: .6; }
  50% { transform: translateY(4px); opacity: 1; }
}
@keyframes map-pin {
  0% { transform: scale(.5); opacity: .85; }
  100% { transform: scale(2.3); opacity: 0; }
}

@media (prefers-reduced-motion: reduce) {
  .map-fx path, .map-fx .pin::before { animation: none; }
}
@media (max-width: 900px) {
  .map-fx svg, .map-fx .pin { display: none; }
}
</style>
