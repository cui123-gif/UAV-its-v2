<template>
  <div class="page-card">
    <div class="toolbar">
      <span class="muted">按危害等级着色：Ⅰ蓝 / Ⅱ黄 / Ⅲ橙 / Ⅳ红；底图为 OpenStreetMap（无需密钥）</span>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>
    <div ref="mapEl" style="height:calc(100vh - 220px);min-height:420px;border-radius:8px;overflow:hidden" />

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
      const coords = r.geometry.coordinates.map((c) => [c[1], c[0]])
      L.polyline(coords, { color: '#1a73e8', weight: 3 }).addTo(layer).bindPopup(r.name)
    } catch { /* 几何数据异常则跳过该路段 */ }
  }
  for (const d of points.value) {
    const color = COLOR[d.level] || '#409eff'
    L.circleMarker([d.image.gps_lat, d.image.gps_lng], {
      radius: 7, color, fillColor: color, fillOpacity: 0.85,
    }).addTo(layer).bindPopup(
      `<b>${d.cls}</b><br/>等级：${d.level || '-'}<br/>置信度：${d.conf ?? '-'}<br/>
       <img src="${d.image.url}" style="width:120px;margin-top:6px;border-radius:4px" />`
    )
  }
  if (points.value.length) {
    map.fitBounds(L.latLngBounds(points.value.map((p) => [p.image.gps_lat, p.image.gps_lng])),
      { padding: [40, 40], maxZoom: 15 })
  }
}

onMounted(async () => {
  map = L.map(mapEl.value).setView([25.04, 102.71], 11) // 默认云南（可按管养区域调整）
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19, attribution: '&copy; OpenStreetMap',
  }).addTo(map)
  layer = L.layerGroup().addTo(map)
  load()
})

onBeforeUnmount(() => { map?.remove(); map = null })
</script>
