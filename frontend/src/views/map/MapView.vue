<template>
  <div class="page-card map-view">
    <div class="toolbar map-toolbar">
      <span class="map-attr">腾讯地图 · GCJ-02</span>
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

    <div v-if="loadError" class="map-error">地图数据加载失败 <el-button link type="primary" @click="load">重试</el-button></div>
    <div v-if="mapError" class="map-error" role="alert">{{ mapError }} <el-button v-if="canRetryMap" link type="primary" @click="initMap">重试</el-button></div>
    <div ref="mapEl" v-show="!mapError" class="map-canvas" />
    <p class="map-note">
      按危害等级着色：Ⅰ蓝 / Ⅱ黄 / Ⅲ橙 / Ⅳ红；航线为绿色实线，规划入口见「航线管理」。
      影像与航线坐标以 WGS-84 保存，在腾讯地图上按 GCJ-02 显示。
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
import { createTencentMap } from '@/utils/tencentMap'

const COLOR = { 1: '#409eff', 2: '#e6a23c', 3: '#ff7a45', 4: '#f56c6c' }
const ROAD_COLOR = '#1a73e8'
const ROUTE_COLOR = '#20dfa1'

const router = useRouter()
const currentRoute = useRoute()
const mapEl = ref(null)
const layers = reactive({ roads: true, routes: true, detections: true })
const points = ref([])
const lines = ref([])
const routes = ref([])
const loadError = ref(false)
const mapError = ref('')
const canRetryMap = Boolean(import.meta.env.VITE_TENCENT_MAP_KEY?.trim())

let map = null
let roadLayer = null
let routeLayer = null
let waypointLayer = null
let pointLayer = null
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
    const instance = await createTencentMap(mapEl.value, { zoom: 11 })
    if (disposed) { instance.destroy(); return }
    map = instance
    roadLayer = map.makeLineLayer({ zIndex: 1 })
    routeLayer = map.makeLineLayer({ zIndex: 2 })
    waypointLayer = map.makePointLayer()
    pointLayer = map.makePointLayer()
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

onMounted(() => {
  initMap()
  load()
})

onBeforeUnmount(() => {
  disposed = true
  map?.destroy()
  map = null
})

watch([focusRouteId, focusRoadId, focusDetectionId], render)
watch(layers, render, { deep: true })

defineExpose({ load, render, layers, points, lines, routes })
</script>

<style scoped>
.map-view{display:grid;gap:10px}
.map-toolbar{align-items:center;margin-bottom:0}
.map-layers{display:flex;align-items:center;gap:8px;padding:0 12px;border-left:1px solid rgba(46,156,213,.22);border-right:1px solid rgba(46,156,213,.22)}
.map-layers span{font-size:10px;color:#7194aa;letter-spacing:1px}
.map-focus{font-size:11px;color:#5fe0b8}
.map-attr{color:#a3c2d3;font-size:12px}
.map-canvas{height:calc(100vh - 220px);min-height:420px;border:1px solid #24546f;border-radius:8px;overflow:hidden;background:#08192a}
.map-note{margin:0;font-size:11px;color:#628198;line-height:1.7}
.map-error{padding:8px 12px;border:1px solid #8a3b46;border-radius:7px;background:#3a162066;color:#ffb3bd;font-size:11px}
@media(max-width:900px){.map-toolbar{align-items:stretch}}
</style>
