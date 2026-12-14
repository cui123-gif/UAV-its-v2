<template>
  <div class="page-card">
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
    <div class="toolbar">
      <span class="muted">按危害等级着色：Ⅰ蓝 / Ⅱ黄 / Ⅲ橙 / Ⅳ红；底图为高德地图（GCJ-02 坐标已自动纠偏）</span>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>
    <div ref="mapEl" class="map-canvas" style="height:calc(100vh - 300px);min-height:420px;border-radius:8px;overflow:hidden" />

    <el-empty v-if="!points.length && !lines.length" style="margin-top:12px"
              description="暂无带 GPS 坐标的病害或路段数据。地图点位来自真实影像 GPS，不做任何模拟生成。" />
  </div>
</template>

<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import L from 'leaflet'
import { Refresh } from '@element-plus/icons-vue'
import { detectionsApi } from '@/api/business'
import { roadsApi } from '@/api/business'

const mapEl = ref(null)
const points = ref([])
const lines = ref([])
let map = null
let layer = null

const COLOR = { 1: '#409eff', 2: '#e6a23c', 3: '#ff7a45', 4: '#f56c6c' }

/* ---- WGS-84 → GCJ-02：数据库影像 GPS 为 WGS-84，高德底图为 GCJ-02 ---- */
const PI = Math.PI
const GCJ_A = 6378245.0
const GCJ_EE = 0.00669342162296594323

function outOfChina(lat, lng) {
  return lng < 72.004 || lng > 137.8347 || lat < 0.8293 || lat > 55.8271
}
function transformLat(x, y) {
  let ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x))
  ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0
  ret += (20.0 * Math.sin(y * PI) + 40.0 * Math.sin(y / 3.0 * PI)) * 2.0 / 3.0
  ret += (160.0 * Math.sin(y / 12.0 * PI) + 320.0 * Math.sin(y * PI / 30.0)) * 2.0 / 3.0
  return ret
}
function transformLng(x, y) {
  let ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x))
  ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0
  ret += (20.0 * Math.sin(x * PI) + 40.0 * Math.sin(x / 3.0 * PI)) * 2.0 / 3.0
  ret += (150.0 * Math.sin(x / 12.0 * PI) + 300.0 * Math.sin(x / 30.0 * PI)) * 2.0 / 3.0
  return ret
}
function wgs84ToGcj02(lat, lng) {
  if (outOfChina(lat, lng)) return [lat, lng]
  let dLat = transformLat(lng - 105.0, lat - 35.0)
  let dLng = transformLng(lng - 105.0, lat - 35.0)
  const radLat = lat / 180.0 * PI
  let magic = Math.sin(radLat)
  magic = 1 - GCJ_EE * magic * magic
  const sqrtMagic = Math.sqrt(magic)
  dLat = (dLat * 180.0) / ((GCJ_A * (1 - GCJ_EE)) / (magic * sqrtMagic) * PI)
  dLng = (dLng * 180.0) / (GCJ_A / sqrtMagic * Math.cos(radLat) * PI)
  return [lat + dLat, lng + dLng]
}
const toGcj = (lat, lng) => wgs84ToGcj02(Number(lat), Number(lng))

async function load() {
  const [dets, roads] = await Promise.all([detectionsApi.list(), roadsApi.list()])
  points.value = dets.filter((d) => d.image?.gps_lat && d.image?.gps_lng)
  lines.value = roads.filter((r) => r.geometry)
  render()
}

function render() {
  if (!map) return
  layer.clearLayers()
  for (const r of lines.value) {
    try {
      const coords = r.geometry.coordinates.map((c) => toGcj(c[1], c[0]))
      L.polyline(coords, { color: '#1a73e8', weight: 3 }).addTo(layer).bindPopup(r.name)
    } catch { /* 几何数据异常则跳过该路段 */ }
  }
  for (const d of points.value) {
    const color = COLOR[d.level] || '#409eff'
    L.circleMarker(toGcj(d.image.gps_lat, d.image.gps_lng), {
      radius: 7, color, fillColor: color, fillOpacity: 0.85,
    }).addTo(layer).bindPopup(
      `<b>${d.cls}</b><br/>等级：${d.level || '-'}<br/>置信度：${d.conf ?? '-'}<br/>
       <img src="${d.image.url}" style="width:120px;margin-top:6px;border-radius:4px" />`
    )
  }
  if (points.value.length) {
    map.fitBounds(L.latLngBounds(points.value.map((p) => toGcj(p.image.gps_lat, p.image.gps_lng))),
      { padding: [40, 40], maxZoom: 15 })
  }
}

onMounted(async () => {
  map = L.map(mapEl.value).setView(toGcj(25.04, 102.71), 11) // 默认云南（可按管养区域调整）
  L.tileLayer('https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}', {
    subdomains: '1234', maxZoom: 18, attribution: '&copy; 高德地图',
  }).addTo(map)
  layer = L.layerGroup().addTo(map)
  load()
})

onBeforeUnmount(() => { map?.remove(); map = null })
</script>

<style scoped>
.map-hero {
  margin-bottom: 14px;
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

<style scoped>
/* 高德底图：深色融合与控件配色 */
.map-canvas { position: relative; background: #06131f; }
.map-canvas :deep(.leaflet-container) { background: #06131f; }
.map-canvas :deep(.leaflet-tile-pane) { filter: brightness(.82) contrast(1.05) saturate(.88); }
.map-canvas :deep(.leaflet-control-attribution) {
  padding: 0 6px;
  font-size: 10px;
  color: #6f93a8;
  background: rgba(4, 18, 28, .74);
  border-radius: 4px;
}
.map-canvas :deep(.leaflet-control-attribution a) { color: #56a9c4; }
.map-canvas :deep(.leaflet-bar a) {
  color: #bfe6f5;
  background: #0b2436;
  border-bottom-color: #16394f;
}
.map-canvas :deep(.leaflet-bar a:hover) { background: #123a52; }
</style>