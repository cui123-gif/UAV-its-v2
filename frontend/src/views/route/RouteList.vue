<template>
  <div class="business-page route-page">
    <header class="business-hero route-hero">
      <svg class="route-hero__map" viewBox="0 0 1200 200" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <defs>
          <linearGradient id="routeTrackGrad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stop-color="#25d9ff" stop-opacity="0" />
            <stop offset="0.5" stop-color="#25d9ff" stop-opacity="0.95" />
            <stop offset="1" stop-color="#5b8cff" stop-opacity="0" />
          </linearGradient>
          <radialGradient id="routeRadarGrad">
            <stop offset="0" stop-color="#25d9ff" stop-opacity="0.3" />
            <stop offset="1" stop-color="#25d9ff" stop-opacity="0" />
          </radialGradient>
          <linearGradient id="routeScanGrad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stop-color="#25d9ff" stop-opacity="0" />
            <stop offset="0.5" stop-color="#25d9ff" stop-opacity="0.18" />
            <stop offset="1" stop-color="#25d9ff" stop-opacity="0" />
          </linearGradient>
        </defs>

        <g class="route-hero__land" fill="rgba(19, 72, 101, 0.18)" stroke="rgba(74, 180, 219, 0.26)" stroke-width="1">
          <path d="M96 176 L180 124 L272 136 L306 190 L214 202 L120 194 Z" />
          <path d="M404 96 L500 58 L596 90 L574 150 L474 160 L400 132 Z" />
          <path d="M690 152 L784 110 L878 130 L890 184 L786 198 L704 186 Z" />
          <path d="M956 66 L1052 42 L1130 76 L1114 134 L1018 142 L950 110 Z" />
        </g>

        <g class="route-hero__roads" fill="none" stroke="rgba(84, 196, 232, 0.2)" stroke-width="1.2">
          <path d="M-20 152 C 170 120 320 176 486 142 S 762 86 942 114 S 1102 148 1220 122" />
          <path d="M-20 110 C 200 142 340 94 520 120 S 822 168 1002 134 S 1132 102 1220 120" />
          <path d="M72 -10 C 132 58 92 122 148 210" />
          <path d="M886 -10 C 926 64 966 118 1016 210" />
          <path d="M300 -10 C 356 70 330 140 372 210" />
        </g>

        <path class="route-hero__track" d="M132 158 L286 120 L418 140 L552 98 L684 126 L818 90 L972 112 L1088 76" />
        <g class="route-hero__nodes">
          <circle cx="132" cy="158" r="3.6" class="is-start" />
          <circle cx="286" cy="120" r="3" />
          <circle cx="418" cy="140" r="3" />
          <circle cx="552" cy="98" r="3" />
          <circle cx="684" cy="126" r="3" />
          <circle cx="818" cy="90" r="3" />
          <circle cx="972" cy="112" r="3" />
          <circle cx="1088" cy="76" r="3.6" class="is-end" />
        </g>

        <g class="route-hero__radar">
          <circle cx="972" cy="96" r="62" fill="url(#routeRadarGrad)" />
          <circle cx="972" cy="96" r="62" fill="none" stroke="rgba(37, 217, 255, 0.32)"
                  stroke-dasharray="4 7" class="route-hero__radar-ring" />
          <line x1="972" y1="96" x2="1034" y2="96" class="route-hero__radar-arm" />
        </g>

        <rect class="route-hero__scan" x="-140" y="0" width="140" height="200" fill="url(#routeScanGrad)" />
      </svg>
      <span class="route-hero__glow" aria-hidden="true" />
      <div>
        <span class="business-hero__eyebrow">UAV-ITS / ROUTE PLANNING</span>
        <h1>航线管理</h1>
        <p>规划飞行高度、速度与航点，形成可复用巡检航线</p>
      </div>
      <div class="business-hero__count"><strong>{{ routes.length }}</strong><span>在册航线</span></div>
    </header>

    <div class="route-layout">
      <aside class="business-panel route-side">
        <div class="route-side__head">
          <div>
            <h2>航线列表</h2>
            <p>{{ filtered.length }} 条 · 按路段筛选</p>
          </div>
          <div class="route-side__actions">
            <el-button v-if="canWrite" type="primary" size="small" :icon="Plus" @click="openForm()">新增航线</el-button>
            <el-button size="small" :icon="Refresh" circle @click="load" />
          </div>
        </div>

        <el-select v-model="roadFilter" clearable placeholder="全部路段" class="route-side__filter">
          <el-option v-for="r in roads" :key="r.id" :label="r.name" :value="r.id" />
        </el-select>
        <div class="route-side__tools">
          <el-button v-if="canWrite" type="primary" :icon="MapLocation" @click="openPlanner()">在地图上规划航线</el-button>
        </div>

        <div v-if="loadError" class="crud-error">
          航线数据加载失败 <el-button link type="primary" @click="load">重试</el-button>
        </div>

        <div v-loading="loading" class="route-list">
          <button v-for="r in filtered" :key="r.id" type="button" class="route-item"
                  :class="{ 'is-active': r.id === activeId }" @click="activeId = r.id">
            <div class="route-item__top">
              <span class="route-item__code">{{ r.code || 'NO-CODE' }}</span>
              <span class="route-item__road">{{ roadName(r.road_id) }}</span>
            </div>
            <b>{{ r.name || '未命名航线' }}</b>
            <div class="route-item__meta">
              <span>高 {{ metric(r.altitude_m, ' m') }}</span>
              <span>{{ metric(r.speed_ms, ' m/s') }}</span>
              <span>{{ metric(r.distance_km, ' km') }}</span>
              <span>{{ waypointCount(r) }} 航点</span>
            </div>
          </button>

          <div v-if="!loading && !filtered.length" class="route-side__empty">
            <b>{{ routes.length ? '当前路段暂无航线' : '暂无航线' }}</b>
            <p>{{ routes.length ? '切换路段筛选，或新增一条航线' : '新增航线后可在此查看并预览轨迹' }}</p>
            <el-button v-if="canWrite" type="primary" plain size="small" @click="openForm()">新增航线</el-button>
          </div>
        </div>
      </aside>

      <section class="route-main">
        <div v-if="activeRoute" class="business-panel route-detail">
          <div class="route-detail__head">
            <div>
              <span class="route-detail__code">{{ activeRoute.code || 'NO-CODE' }}</span>
              <h2>{{ activeRoute.name || '未命名航线' }}</h2>
              <p>{{ roadName(activeRoute.road_id) }}</p>
            </div>
            <div class="route-detail__actions">
              <el-button v-if="canWrite" size="small" :icon="MapLocation" @click="openPlanner(activeRoute)">规划航点</el-button>
              <el-button v-if="canWrite" size="small" :icon="Edit" @click="openForm(activeRoute)">编辑</el-button>
              <el-button v-if="canWrite" size="small" type="danger" plain :icon="Delete" @click="onDelete(activeRoute)">删除</el-button>
            </div>
          </div>

          <div class="route-grid">
            <div><span>航线编号</span><strong>{{ activeRoute.code || '-' }}</strong></div>
            <div><span>关联路段</span><strong>{{ roadName(activeRoute.road_id) }}</strong></div>
            <div><span>飞行高度</span><strong>{{ metric(activeRoute.altitude_m, ' m') }}</strong></div>
            <div><span>飞行速度</span><strong>{{ metric(activeRoute.speed_ms, ' m/s') }}</strong></div>
            <div><span>航程</span><strong>{{ metric(activeRoute.distance_km, ' km') }}</strong></div>
            <div><span>航点数</span><strong>{{ waypointCount(activeRoute) }}</strong></div>
            <div><span>预计耗时</span><strong>{{ metric(activeRoute.est_duration_min, ' min') }}</strong></div>
            <div><span>航点坐标</span><strong>{{ routePoints(activeRoute).length ? '已录入' : '待录入' }}</strong></div>
            <div class="is-wide"><span>备注</span><strong>{{ activeRoute.remark || '—' }}</strong></div>
          </div>
        </div>

        <div v-else class="business-panel route-detail route-detail--empty">
          <div class="business-empty">
            <span>◇</span>
            <b>暂无选中的航线</b>
            <p>请在左侧选择一条航线，或新增航线后查看参数与轨迹</p>
            <el-button v-if="canWrite" type="primary" plain @click="openForm()">新增航线</el-button>
          </div>
        </div>

        <div class="business-panel route-map-panel">
          <div class="route-map-head">
            <div>
              <h2>航线轨迹预览</h2>
              <p>底图 CartoDB Dark · 选中航线以青色实线绘制</p>
            </div>
            <div class="route-legend">
              <span><i class="is-solid"></i>选中航线</span>
              <span><i class="is-dash"></i>其他航线</span>
              <span><i class="dot is-start"></i>起点</span>
              <span><i class="dot is-end"></i>终点</span>
            </div>
          </div>
          <div class="route-map-wrap">
            <div ref="mapEl" class="route-map"></div>
            <div v-if="!mappedCount" class="route-map__mask">
              <b>暂无航线，新增后可在此预览</b>
              <p>编辑航线，按「纬度,经度」逐行录入航点即可绘制</p>
            </div>
          </div>
        </div>
      </section>
    </div>

    <el-dialog v-model="visible" :title="`${form.id ? '编辑' : '新增'}航线`" width="min(580px, 94vw)">
      <el-form :model="form" label-width="96px">
        <el-form-item label="航线编号" required>
          <el-input v-model="form.code" placeholder="如 RT-001" />
        </el-form-item>
        <el-form-item label="航线名称" required>
          <el-input v-model="form.name" placeholder="请输入航线名称" />
        </el-form-item>
        <el-form-item label="关联路段">
          <el-select v-model="form.road_id" clearable placeholder="请选择关联路段" style="width:100%">
            <el-option v-for="r in roads" :key="r.id" :label="r.name" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="飞行高度(m)">
          <el-input v-model="form.altitude_m" type="number" />
        </el-form-item>
        <el-form-item label="速度(m/s)">
          <el-input v-model="form.speed_ms" type="number" />
        </el-form-item>
        <el-form-item label="航程(km)">
          <el-input v-model="form.distance_km" type="number" />
        </el-form-item>
        <el-form-item label="航点">
          <el-input v-model="form.waypointText" type="textarea" :rows="5"
                    :placeholder="'每行一个航点，格式：纬度,经度\n例如：25.0412,102.7134'" />
          <div class="route-form__hint">
            <span v-if="parsedWaypoints.error" class="is-error">{{ parsedWaypoints.error }}</span>
            <span v-else>解析后航点数：{{ parsedWaypoints.points.length }}</span>
            <span v-if="editingCount" class="is-muted">该航线已登记 {{ editingCount }} 个航点</span>
          </div>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="plannerVisible" :title="editing?.id ? `编辑航线航点 · ${editing.code || editing.id}` : '在地图上规划航线'"
               width="min(1100px, 96vw)" top="5vh" @closed="editing = null">
      <RoutePlanner v-if="plannerVisible" :route="editing" :roads="roads" :can-write="canWrite"
                    @saved="onSaved" @canceled="plannerVisible = false" />
      <template #footer><span class="route-dialog-tip">航点、里程与预计时长保存后由服务端统一重算</span></template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Edit, MapLocation, Plus, Refresh } from '@element-plus/icons-vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { prepareCrudPayload } from '@/components/crudForm'
import RoutePlanner from '@/components/route/RoutePlanner.vue'
import { roadsApi, routesApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const canWrite = computed(() => auth.can('base:write'))
const currentRoute = useRoute()

const routes = ref([])
const roads = ref([])
const loading = ref(false)
const loadError = ref(false)
const saving = ref(false)
const activeId = ref(null)
const roadFilter = ref(null)
const visible = ref(false)
const plannerVisible = ref(false)
const editingCount = ref(0)
const editing = ref(null)
const form = reactive({})

const mapEl = ref(null)
let map = null
let layer = null
let mapReady = false

const roadMap = computed(() => new Map(roads.value.map((r) => [r.id, r.name])))

const filtered = computed(() => (roadFilter.value
  ? routes.value.filter((r) => r.road_id === roadFilter.value)
  : routes.value))

const activeRoute = computed(() => filtered.value.find((r) => r.id === activeId.value)
  || routes.value.find((r) => r.id === activeId.value)
  || null)

const mappedRoutes = computed(() => routes.value
  .map((r) => ({ route: r, points: routePoints(r) }))
  .filter((item) => item.points.length))

const mappedCount = computed(() => mappedRoutes.value.length)

const parsedWaypoints = computed(() => parseWaypointText(form.waypointText))

function roadName(id) {
  if (id === null || id === undefined) return '未关联路段'
  return roadMap.value.get(id) || `路段 #${id}`
}

function metric(value, unit = '') {
  return value === null || value === undefined || value === '' ? '-' : `${value}${unit}`
}

function waypointList(raw) {
  if (!raw) return []
  let list = raw
  if (typeof raw === 'string') {
    try { list = JSON.parse(raw) } catch { return [] }
  }
  return Array.isArray(list) ? list : []
}

function normalizePoints(raw) {
  return waypointList(raw).map((p) => {
    if (Array.isArray(p)) return [Number(p[0]), Number(p[1])]
    if (p && typeof p === 'object') return [Number(p.lat), Number(p.lng)]
    return [NaN, NaN]
  }).filter(([lat, lng]) => Number.isFinite(lat) && Number.isFinite(lng)
    && Math.abs(lat) <= 90 && Math.abs(lng) <= 180)
}

function routePoints(row) {
  return normalizePoints(row?.waypoints)
}

function waypointCount(row) {
  const points = routePoints(row)
  if (points.length) return points.length
  return row?.waypoint_count ?? 0
}

function parseWaypointText(text) {
  const lines = String(text || '').split(/\r?\n/)
  const points = []
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i].trim()
    if (!line) continue
    const parts = line.split(/[,，\s]+/).filter(Boolean)
    if (parts.length < 2) {
      return { points: [], error: `航点第 ${i + 1} 行格式错误，应为「纬度,经度」` }
    }
    const lat = Number(parts[0])
    const lng = Number(parts[1])
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
      return { points: [], error: `航点第 ${i + 1} 行坐标不是有效数字` }
    }
    if (lat < -90 || lat > 90) {
      return { points: [], error: `航点第 ${i + 1} 行纬度需在 -90 ~ 90 之间` }
    }
    if (lng < -180 || lng > 180) {
      return { points: [], error: `航点第 ${i + 1} 行经度需在 -180 ~ 180 之间` }
    }
    points.push({ lat, lng })
  }
  return { points, error: '' }
}

async function loadRoads() {
  try {
    roads.value = await roadsApi.list()
  } catch {
    roads.value = []
  }
}

async function load() {
  loading.value = true
  try {
    routes.value = await routesApi.list()
    loadError.value = false
  } catch {
    routes.value = []
    loadError.value = true
  } finally {
    loading.value = false
  }
  if (!routes.value.some((r) => r.id === activeId.value)) {
    activeId.value = routes.value[0]?.id ?? null
  }
  render()
}

function openForm(row) {
  if (!canWrite.value) return
  editingCount.value = row ? waypointCount(row) : 0
  Object.keys(form).forEach((key) => delete form[key])
  Object.assign(form, {
    id: row?.id,
    code: row?.code || '',
    name: row?.name || '',
    road_id: row?.road_id ?? null,
    altitude_m: row?.altitude_m ?? '',
    speed_ms: row?.speed_ms ?? '',
    distance_km: row?.distance_km ?? '',
    remark: row?.remark || '',
    est_duration_min: row?.est_duration_min ?? null,
    kml_path: row?.kml_path ?? null,
    waypointText: routePoints(row).map(([lat, lng]) => `${lat}, ${lng}`).join('\n'),
    originalWaypoints: waypointList(row?.waypoints),
  })
  visible.value = true
}

const baseFields = [
  { prop: 'code', label: '航线编号', required: true },
  { prop: 'name', label: '航线名称', required: true },
  { prop: 'road_id', label: '关联路段' },
  { prop: 'altitude_m', label: '飞行高度(m)', type: 'number' },
  { prop: 'speed_ms', label: '速度(m/s)', type: 'number' },
  { prop: 'distance_km', label: '航程(km)', type: 'number' },
]

async function submit() {
  const result = prepareCrudPayload(form, baseFields)
  if (result.error) return ElMessage.warning(result.error)
  const parsed = parsedWaypoints.value
  if (parsed.error) return ElMessage.warning(`航点解析失败：${parsed.error}`)

  const originalPoints = normalizePoints(form.originalWaypoints)
  const waypointsUnchanged = form.id && originalPoints.length === parsed.points.length
    && originalPoints.every(([lat, lng], index) => lat === parsed.points[index].lat && lng === parsed.points[index].lng)
  const waypoints = waypointsUnchanged
    ? form.originalWaypoints.map((point) => (Array.isArray(point)
      ? { lat: Number(point[0]), lng: Number(point[1]) }
      : point))
    : parsed.points
  const payload = { ...result.data }
  payload.waypoints = waypoints
  payload.waypoint_count = waypoints.length
  if (form.id) {
    payload.est_duration_min = form.est_duration_min ?? null
    payload.kml_path = form.kml_path ?? null
    payload.remark = form.remark || null
  } else {
    payload.remark = form.remark || null
  }

  saving.value = true
  try {
    const saved = form.id
      ? await routesApi.update(form.id, payload)
      : await routesApi.create(payload)
    const merged = {
      ...saved,
      waypoints: saved.waypoints !== undefined ? saved.waypoints : waypoints,
      waypoint_count: saved.waypoint_count ?? waypoints.length,
    }
    const index = routes.value.findIndex((r) => r.id === merged.id)
    if (index >= 0) routes.value.splice(index, 1, merged)
    else routes.value.push(merged)
    activeId.value = merged.id
    visible.value = false
    ElMessage.success('保存成功')
    await nextTick()
    map?.invalidateSize()
  } catch { /* 请求层已提示错误 */ } finally {
    saving.value = false
  }
}

async function onDelete(row) {
  try {
    await ElMessageBox.confirm(`确认删除航线「${row.name || row.code}」？`, '二次确认', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await routesApi.remove(row.id)
    ElMessage.success('已删除')
    routes.value = routes.value.filter((r) => r.id !== row.id)
    if (activeId.value === row.id) activeId.value = filtered.value[0]?.id ?? null
  } catch { /* 请求层已提示错误 */ }
}

function render() {
  if (!mapReady || !layer) return
  layer.clearLayers()

  const ordered = [...routes.value].sort((a, b) => {
    if (a.id === activeId.value) return 1
    if (b.id === activeId.value) return -1
    return 0
  })

  for (const route of ordered) {
    const points = routePoints(route)
    if (!points.length) continue
    const isActive = route.id === activeId.value
    L.polyline(points, {
      color: isActive ? '#25d9ff' : '#5b8cff',
      weight: isActive ? 3 : 2,
      opacity: isActive ? 0.95 : 0.55,
      dashArray: isActive ? null : '6 6',
      lineCap: 'round',
    }).addTo(layer).bindTooltip(route.name || route.code || '航线', { sticky: true })

    const start = points[0]
    const end = points[points.length - 1]
    points.slice(1, -1).forEach((point) => {
      L.circleMarker(point, {
        radius: isActive ? 3.5 : 3,
        color: '#9fe9ff',
        weight: 1,
        fillColor: '#0f3b52',
        fillOpacity: 0.9,
      }).addTo(layer)
    })
    L.circleMarker(start, {
      radius: isActive ? 6 : 4.5,
      color: '#3ddc97',
      weight: 2,
      fillColor: '#3ddc97',
      fillOpacity: 0.95,
    }).addTo(layer).bindTooltip('起点')
    L.circleMarker(end, {
      radius: isActive ? 6 : 4.5,
      color: '#ff6b81',
      weight: 2,
      fillColor: '#ff6b81',
      fillOpacity: 0.95,
    }).addTo(layer).bindTooltip('终点')
  }

  const activePoints = activeRoute.value ? routePoints(activeRoute.value) : []
  const target = activePoints.length
    ? activePoints
    : mappedRoutes.value.flatMap((item) => item.points)
  if (target.length) {
    map.fitBounds(L.latLngBounds(target), { padding: [34, 34], maxZoom: 14 })
  }
}

watch([routes, activeId], () => render(), { deep: true })

watch(roadFilter, () => {
  const list = filtered.value
  if (!list.some((r) => r.id === activeId.value)) {
    activeId.value = list[0]?.id ?? null
  }
})

watch(() => currentRoute.query?.selected, (value) => {
  const selected = Number(value)
  if (Number.isInteger(selected) && routes.value.some((item) => item.id === selected)) {
    roadFilter.value = null
    activeId.value = selected
  }
})

onMounted(async () => {
  map = L.map(mapEl.value, { zoomControl: true }).setView([25.04, 102.71], 11)
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 19,
    attribution: '&copy; Esri, Maxar, Earthstar Geographics',
  }).addTo(map)
  layer = L.layerGroup().addTo(map)
  mapReady = true

  await Promise.all([loadRoads(), load()])
  const selected = Number(currentRoute.query?.selected)
  if (Number.isInteger(selected) && routes.value.some((item) => item.id === selected)) activeId.value = selected
  await nextTick()
  map?.invalidateSize()

  const focus = Number(currentRoute.query?.focus)
  if (Number.isInteger(focus) && focus > 0) await openPlanner({ id: focus })
})

onBeforeUnmount(() => {
  map?.remove()
  map = null
  layer = null
  mapReady = false
})

async function openPlanner(row) {
  editing.value = row || null
  plannerVisible.value = true
  if (!row?.id) return
  activeId.value = row.id
  try {
    editing.value = await routesApi.get(row.id)
  } catch { /* 保留列表行数据，错误提示由请求拦截器给出 */ }
}

async function onSaved(saved) {
  const savedId = saved?.id ?? editing.value?.id
  plannerVisible.value = false
  editing.value = null
  await load()
  if (savedId !== null && savedId !== undefined) activeId.value = savedId
}

</script>

<style scoped>
.route-page { --route-cyan: #25d9ff; }

.route-hero {
  min-height: 170px;
  border-color: #265a75;
  background:
    radial-gradient(circle at 76% 20%, rgba(37, 217, 255, 0.18), transparent 46%),
    linear-gradient(118deg, #071c2d 0%, #0a2a41 52%, #05141f 100%);
}
.route-hero::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(37, 217, 255, 0.07) 1px, transparent 1px),
    linear-gradient(90deg, rgba(37, 217, 255, 0.07) 1px, transparent 1px);
  background-size: 44px 44px;
  -webkit-mask-image: linear-gradient(to right, rgba(0, 0, 0, 0.9), transparent 82%);
  mask-image: linear-gradient(to right, rgba(0, 0, 0, 0.9), transparent 82%);
  animation: route-grid-pan 22s linear infinite;
  pointer-events: none;
}
.route-hero::after { opacity: .28; }
.route-hero h1 { font-size: 27px; }
.route-hero > div { position: relative; z-index: 2; }

.route-hero__map {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
.route-hero__land path {
  animation: route-land-breathe 9s ease-in-out infinite;
}
.route-hero__land path:nth-child(2) { animation-delay: -2.2s; }
.route-hero__land path:nth-child(3) { animation-delay: -4.4s; }
.route-hero__land path:nth-child(4) { animation-delay: -6.6s; }
.route-hero__roads path {
  stroke-dasharray: 7 9;
  animation: route-road-flow 14s linear infinite;
}
.route-hero__track {
  fill: none;
  stroke: url(#routeTrackGrad);
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-dasharray: 26 16;
  animation: route-track-flow 4.2s linear infinite;
}
.route-hero__nodes circle {
  fill: #25d9ff;
  opacity: .78;
  animation: route-node-pulse 3.2s ease-in-out infinite;
}
.route-hero__nodes circle:nth-child(2) { animation-delay: -0.4s; }
.route-hero__nodes circle:nth-child(3) { animation-delay: -0.8s; }
.route-hero__nodes circle:nth-child(4) { animation-delay: -1.2s; }
.route-hero__nodes circle:nth-child(5) { animation-delay: -1.6s; }
.route-hero__nodes circle:nth-child(6) { animation-delay: -2s; }
.route-hero__nodes circle:nth-child(7) { animation-delay: -2.4s; }
.route-hero__nodes circle.is-start { fill: #3ddc97; }
.route-hero__nodes circle.is-end { fill: #ff6b81; }
.route-hero__radar-ring { animation: route-radar-spin 16s linear infinite; transform-box: fill-box; transform-origin: center; }
.route-hero__radar-arm {
  stroke: rgba(37, 217, 255, 0.75);
  stroke-width: 1.6;
  transform-box: fill-box;
  transform-origin: 0 50%;
  animation: route-radar-sweep 5.2s linear infinite;
}
.route-hero__scan {
  animation: route-scan-sweep 7.5s linear infinite;
}
.route-hero__glow {
  position: absolute;
  top: -150px;
  right: -40px;
  width: 400px;
  height: 400px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(37, 217, 255, 0.24), rgba(37, 217, 255, 0) 62%);
  animation: route-glow-drift 12s ease-in-out infinite alternate;
  pointer-events: none;
}
.route-hero .business-hero__count {
  animation: route-count-glow 3.6s ease-in-out infinite;
}
@keyframes route-grid-pan {
  from { background-position: 0 0, 0 0; }
  to { background-position: 44px 0, 0 44px; }
}
@keyframes route-land-breathe {
  0%, 100% { opacity: .45; }
  50% { opacity: 1; }
}
@keyframes route-road-flow {
  from { stroke-dashoffset: 0; }
  to { stroke-dashoffset: -160; }
}
@keyframes route-track-flow {
  from { stroke-dashoffset: 0; }
  to { stroke-dashoffset: -84; }
}
@keyframes route-node-pulse {
  0%, 100% { opacity: .45; }
  50% { opacity: 1; }
}
@keyframes route-radar-spin {
  to { transform: rotate(360deg); }
}
@keyframes route-radar-sweep {
  to { transform: rotate(360deg); }
}
@keyframes route-scan-sweep {
  0% { transform: translateX(0); }
  100% { transform: translateX(1420px); }
}
@keyframes route-glow-drift {
  from { transform: translate3d(0, 0, 0) scale(.94); opacity: .5; }
  to { transform: translate3d(-42px, 22px, 0) scale(1.06); opacity: .9; }
}
@keyframes route-count-glow {
  0%, 100% { border-color: #32728b; box-shadow: 0 0 0 0 rgba(37, 217, 255, 0); }
  50% { border-color: #4bb6d6; box-shadow: 0 0 20px rgba(37, 217, 255, 0.22); }
}

.route-layout {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
  min-width: 0;
}

.route-side {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
}
.route-side__head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.route-side__head h2 { margin: 0 0 4px; font-size: 15px; color: #e5f6ff; }
.route-side__head p { margin: 0; font-size: 11px; color: #7197ae; }
.route-side__actions { display: flex; align-items: center; gap: 6px; flex: 0 0 auto; }
.route-side__filter { width: 100%; }
.route-side__tools { display: flex; gap: 8px; }
.route-side__tools .el-button { flex: 1; margin: 0; }

.route-list { display: flex; flex-direction: column; gap: 8px; max-height: 540px; overflow-y: auto; padding-right: 3px; min-height: 80px; }
.route-item {
  display: grid;
  gap: 4px;
  width: 100%;
  padding: 11px 12px;
  border: 1px solid #1f4057;
  border-radius: 9px;
  background: #0a2033;
  color: #c7e0ec;
  text-align: left;
  cursor: pointer;
  position: relative;
  overflow: hidden;
  transition: border-color .18s ease, background .18s ease, box-shadow .18s ease, transform .18s ease;
}
.route-item:hover { border-color: #2f7392; background: #0e2b42; transform: translateX(2px); }
.route-item.is-active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 14%;
  bottom: 14%;
  width: 2px;
  border-radius: 2px;
  background: linear-gradient(180deg, transparent, #25d9ff, transparent);
  box-shadow: 0 0 10px rgba(37, 217, 255, .8);
  animation: route-card-edge 3.6s ease-in-out infinite;
}
.route-item.is-active {
  border-color: var(--route-cyan);
  background: linear-gradient(120deg, rgba(37, 217, 255, .16), rgba(11, 36, 54, .92));
  box-shadow: inset 0 0 0 1px rgba(37, 217, 255, .28), 0 0 18px rgba(37, 217, 255, .12);
}
.route-item__top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
.route-item__code { font-size: 10px; letter-spacing: .6px; color: #5fd8f2; }
.route-item.is-active .route-item__code { color: var(--route-cyan); font-weight: 700; }
.route-item__road { font-size: 10px; color: #7fa4b8; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.route-item b { font-size: 13px; font-weight: 600; color: #e8f8ff; }
.route-item__meta { display: flex; flex-wrap: wrap; gap: 3px 10px; font-size: 10px; color: #6f94a9; }
.route-item.is-active .route-item__meta { color: #9cc4d8; }

.route-side__empty {
  display: grid;
  justify-items: center;
  gap: 7px;
  padding: 26px 12px;
  border: 1px dashed #29536c;
  border-radius: 9px;
  background: #09202f;
  text-align: center;
}
.route-side__empty b { font-size: 13px; color: #cfe6f2; }
.route-side__empty p { margin: 0 0 2px; font-size: 11px; line-height: 1.6; color: #6f94a9; }

.route-main { display: grid; gap: 16px; min-width: 0; }
.route-detail { padding: 18px 20px; }
.route-detail--empty { padding: 8px; }
.route-detail__head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 14px;
  padding-bottom: 14px;
  border-bottom: 1px solid #20445d;
}
.route-detail__code { font-size: 10px; letter-spacing: 1.2px; color: #4ce1f4; }
.route-detail__head h2 { margin: 6px 0 4px; font-size: 18px; color: #effbff; }
.route-detail__head p { margin: 0; font-size: 11px; color: #7fa4b8; }
.route-detail__actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; flex: 0 0 auto; }
.route-detail__actions .el-button { margin: 0; }

.route-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-top: 14px; }
.route-grid > div {
  position: relative;
  overflow: hidden;
  padding: 10px 12px;
  border: 1px solid #1e4057;
  border-radius: 8px;
  background: linear-gradient(140deg, #0b2439, #091c2e);
  min-width: 0;
  transition: transform .28s ease, border-color .28s ease, box-shadow .28s ease;
  animation: route-card-in .55s ease both;
}
.route-grid > div:nth-child(2) { animation-delay: .05s; }
.route-grid > div:nth-child(3) { animation-delay: .1s; }
.route-grid > div:nth-child(4) { animation-delay: .15s; }
.route-grid > div:nth-child(5) { animation-delay: .2s; }
.route-grid > div:nth-child(6) { animation-delay: .25s; }
.route-grid > div:nth-child(7) { animation-delay: .3s; }
.route-grid > div:nth-child(8) { animation-delay: .35s; }
.route-grid > div:nth-child(9) { animation-delay: .4s; }
.route-grid > div::before {
  content: '';
  position: absolute;
  top: -55%;
  left: -55%;
  width: 34%;
  height: 210%;
  background: linear-gradient(92deg, transparent, rgba(120, 225, 255, .14), transparent);
  transform: rotate(12deg);
  pointer-events: none;
  animation: route-card-beam 6.4s ease-in-out infinite;
}
.route-grid > div:nth-child(2n)::before { animation-delay: 1.6s; }
.route-grid > div:nth-child(3n)::before { animation-delay: 3.1s; }
.route-grid > div::after {
  content: '';
  position: absolute;
  left: 0;
  top: 20%;
  bottom: 20%;
  width: 2px;
  background: linear-gradient(180deg, transparent, rgba(37, 217, 255, .9), transparent);
  box-shadow: 0 0 9px rgba(37, 217, 255, .7);
  opacity: .55;
  pointer-events: none;
  animation: route-card-edge 4s ease-in-out infinite;
}
.route-grid > div:hover {
  transform: translateY(-2px);
  border-color: #2e7fa3;
  box-shadow: 0 10px 22px rgba(3, 18, 30, .5), inset 0 0 20px rgba(37, 217, 255, .08);
}
.route-grid > div.is-wide { grid-column: span 3; }
.route-grid span { position: relative; display: block; font-size: 10px; color: #7197ae; }
.route-grid strong { position: relative; display: block; margin-top: 5px; font-size: 13px; font-weight: 600; color: #e2f5ff; word-break: break-word; }
@keyframes route-card-in {
  from { opacity: 0; }
  to { opacity: 1; }
}
@keyframes route-card-beam {
  0% { left: -55%; }
  55%, 100% { left: 120%; }
}
@keyframes route-card-edge {
  0%, 100% { opacity: .35; }
  50% { opacity: 1; }
}

.route-map-panel { padding: 16px 18px 18px; }
.route-map-head { display: flex; justify-content: space-between; align-items: center; gap: 14px; margin-bottom: 10px; flex-wrap: wrap; }
.route-map-head h2 { margin: 0 0 3px; font-size: 15px; color: #e5f6ff; }
.route-map-head p { margin: 0; font-size: 11px; color: #7197ae; }

.route-legend { display: flex; flex-wrap: wrap; gap: 12px; font-size: 10px; color: #8fb2c4; }
.route-legend span { display: inline-flex; align-items: center; gap: 5px; }
.route-legend i { display: inline-block; width: 18px; height: 0; border-top: 2px solid transparent; }
.route-legend i.is-solid { border-color: var(--route-cyan); }
.route-legend i.is-dash { border-color: #5b8cff; border-top-style: dashed; }
.route-legend i.dot { width: 8px; height: 8px; border: 0; border-radius: 50%; }
.route-legend i.is-start { background: #3ddc97; }
.route-legend i.is-end { background: #ff6b81; }

.route-map-wrap { position: relative; border: 1px solid #1f4159; border-radius: 10px; overflow: hidden; }
.route-map { width: 100%; height: 420px; background: #07131f; }
.route-map__mask {
  position: absolute;
  inset: 0;
  z-index: 450;
  display: grid;
  align-content: center;
  justify-items: center;
  gap: 6px;
  padding: 20px;
  background: rgba(6, 20, 33, .55);
  text-align: center;
  pointer-events: none;
}
.route-map__mask b { font-size: 14px; color: #d7eef9; }
.route-map__mask p { margin: 0; font-size: 11px; color: #7fa4b8; }

.route-form__hint { display: flex; flex-wrap: wrap; gap: 4px 12px; margin-top: 6px; font-size: 11px; color: #6f94a9; }
.route-form__hint .is-error { color: #ff8b9a; }
.route-form__hint .is-muted { color: #5f8499; }

.route-page :deep(.leaflet-tooltip) {
  border: 1px solid #2a5d79;
  background: #0b2437;
  color: #d9f2fc;
  box-shadow: 0 6px 18px #0006;
  font-size: 11px;
}
.route-page :deep(.leaflet-tooltip-top::before) { border-top-color: #2a5d79; }
.route-page :deep(.leaflet-control-zoom a) {
  background: #0d2a42;
  border-color: #2a536d;
  color: #cfeaf6;
}
.route-page :deep(.leaflet-control-zoom a:hover) { background: #164058; }
.route-page :deep(.leaflet-control-attribution) {
  background: rgba(7, 24, 38, .8);
  color: #6d92a9;
  font-size: 9px;
}
.route-page :deep(.leaflet-control-attribution a) { color: #56a9c4; }
.route-page :deep(.leaflet-container) { background: #06131f; font-family: inherit; }
.route-page :deep(.leaflet-tile-pane) {
  filter: saturate(1.04) brightness(0.97);
}

@media (prefers-reduced-motion: reduce) {
  .route-hero::before,
  .route-hero__land path,
  .route-hero__roads path,
  .route-hero__track,
  .route-hero__nodes circle,
  .route-hero__radar-ring,
  .route-hero__radar-arm,
  .route-hero__scan,
  .route-hero__glow,
  .route-hero .business-hero__count,
  .route-grid > div,
  .route-grid > div::before,
  .route-grid > div::after,
  .route-item.is-active::before { animation: none; }
}

@media (max-width: 1100px) {
  .route-layout { grid-template-columns: 1fr; }
  .route-list { max-height: 320px; }
  .route-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .route-grid > div.is-wide { grid-column: span 2; }
}
@media (max-width: 620px) {
  .route-detail__head { flex-direction: column; }
  .route-grid { grid-template-columns: 1fr; }
  .route-grid > div.is-wide { grid-column: span 1; }
  .route-map { height: 340px; }
}
.route-dialog-tip{float:left;color:#7194aa;font-size:11px;line-height:32px}
</style>
