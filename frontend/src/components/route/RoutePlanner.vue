<template>
  <div class="planner">
    <div class="planner__stats">
      <div><span>航点数</span><strong>{{ waypoints.length }}</strong></div>
      <div><span>累计航程</span><strong>{{ distanceText }}</strong><small>km</small></div>
      <div><span>预计飞行时长</span><strong>{{ durationText }}</strong><small>min</small></div>
      <p>前端实时估算（球面距离 + 悬停时长），保存时由服务端按航点重算并回填里程、航点数与预计时长。</p>
    </div>

    <div v-if="legacyStats" class="planner__legacy">
      台账值（未规划航点）：航程 {{ legacyStats.distance }} km · 预计时长 {{ legacyStats.duration }} min · 航点 {{ legacyStats.count }} 个
    </div>

    <div class="planner__body">
      <aside class="planner__side">
        <el-form label-position="top" class="planner__form">
          <el-form-item label="航线编号" required>
            <el-input v-model="form.code" maxlength="40" placeholder="如 R-001" />
          </el-form-item>
          <el-form-item label="航线名称" required>
            <el-input v-model="form.name" maxlength="80" placeholder="如 G85 K12+300 上行巡检航线" />
          </el-form-item>
          <el-form-item label="关联路段">
            <el-select v-model="form.road_id" clearable placeholder="选择路段，可留空" style="width:100%">
              <el-option v-for="r in roads" :key="r.id" :label="r.name" :value="r.id" />
            </el-select>
            <el-checkbox v-if="syncRoadLabel" v-model="syncRoad" style="margin-top:6px">
              {{ syncRoadLabel }}
            </el-checkbox>
          </el-form-item>
          <el-form-item label="飞行高度 m">
            <el-input-number v-model="form.altitude_m" :min="0" :max="500" :step="5" placeholder="如 80" />
          </el-form-item>
          <el-form-item label="巡航速度 m/s">
            <el-input-number v-model="form.speed_ms" :min="0.5" :max="30" :step="0.5" placeholder="如 8" />
          </el-form-item>
          <el-form-item label="备注">
            <el-input v-model="form.remark" type="textarea" :rows="2" maxlength="200" placeholder="记录本航线的管养约束" />
          </el-form-item>
          <el-form-item v-if="waypoints.length" label="选择航点">
            <el-select v-model="selected" placeholder="选择要查看或编辑的航点" style="width:100%">
              <el-option v-for="(_, index) in waypoints" :key="index" :label="`${index + 1} · ${roleOf(index)}`" :value="index" />
            </el-select>
          </el-form-item>
        </el-form>

        <section v-if="active" class="planner__editor">
          <header><b>航点 {{ selected + 1 }}</b><i>{{ roleOf(selected) }} · {{ ACTION_LABEL[active.action] || active.action }}</i></header>
          <label>纬度（WGS-84）<input v-model.number="active.lat" type="number" step="0.0000001" min="-90" max="90" /></label>
          <label>经度（WGS-84）<input v-model.number="active.lng" type="number" step="0.0000001" min="-180" max="180" /></label>
          <label>相对高度 m<input v-model.number="active.alt_m" type="number" step="1" min="0" max="500" /></label>
          <label>航点动作
            <select v-model="active.action">
              <option v-for="a in ACTION_OPTIONS" :key="a.value" :value="a.value">{{ a.label }}</option>
            </select>
          </label>
          <label>悬停时长 s<input v-model.number="active.dwell_s" type="number" step="1" min="0" max="600" /></label>
          <label>说明<input v-model="active.note" type="text" maxlength="60" placeholder="如 桥面" /></label>
          <div class="planner__editor-actions">
            <button type="button" :disabled="selected === 0" @click="move(selected, -1)">上移</button>
            <button type="button" :disabled="selected === waypoints.length - 1" @click="move(selected, 1)">下移</button>
            <button type="button" class="danger" @click="removeSelected">删除该航点</button>
          </div>
        </section>
        <p v-else class="planner__side-tip">点击地图上的航点圆点即可编辑动作、悬停时长与说明。</p>
      </aside>

      <section class="planner__map">
        <div class="planner__tools">
          <template v-if="canWrite && linkedRoadPoints.length >= 2">
            <el-button size="small" data-testid="route-generate-forward" :disabled="!canGenerate"
                       @click="generateFromRoad(false)">沿路段正向生成</el-button>
            <el-button size="small" data-testid="route-generate-reverse" :disabled="!canGenerate"
                       @click="generateFromRoad(true)">沿路段反向生成</el-button>
            <span v-if="linkedRoadPoints.length > MAX_WAYPOINTS" class="planner__warn">
              路段线形超过 {{ MAX_WAYPOINTS }} 个点，可分段后生成或手工规划。
            </span>
          </template>
          <el-button size="small" :disabled="!canWrite || !waypoints.length" @click="undoLast">撤销最后一点</el-button>
          <el-button size="small" :disabled="!canWrite || !waypoints.length" @click="clearAll">清空航点</el-button>
          <el-button size="small" :disabled="!mapReady || !linkedRoadPoints.length" @click="locateRoad">以选中路段中心定位</el-button>
          <span class="planner__coord">Leaflet 卫星影像 · WGS-84，航点以 WGS-84 保存</span>
        </div>
        <div v-if="mapError" class="planner__warn" role="alert">
          {{ mapError }}
          <el-button size="small" link @click="initMap">重试</el-button>
        </div>
        <div ref="mapEl" v-show="!mapError" class="planner__canvas" />
        <p v-if="mapReady && !waypoints.length" class="planner__overlay">
          {{ canWrite ? '在地图上依次单击添加航点，拖动圆点可微调位置。系统不会生成任何示例航线。' : '当前账号为只读，仅展示已规划航点。' }}
        </p>
      </section>
    </div>

    <footer class="planner__footer">
      <span v-if="blockedReason" class="planner__warn">{{ blockedReason }}</span>
      <span v-else class="planner__ok">校验通过，保存后服务端将回填里程与时长</span>
      <el-button @click="emit('canceled')">取消</el-button>
      <el-button v-if="canDownloadKml" data-testid="route-kml" :loading="downloading" @click="downloadKml">下载 KML</el-button>
      <el-button data-testid="route-save" type="primary" :disabled="!!blockedReason" :title="blockedReason || '保存航线'"
                 :loading="saving" @click="save">保存航线
      </el-button>
    </footer>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { roadsApi, routesApi } from '@/api/business'
import { pathDistanceKm } from '@/utils/coords'
import { createImageryMap } from '@/utils/imageryMap'

const props = defineProps({
  route: { type: Object, default: null },
  roads: { type: Array, default: () => [] },
  canWrite: { type: Boolean, default: false },
})
const emit = defineEmits(['saved', 'canceled'])

const ACTION_OPTIONS = [
  { value: 'transit', label: '过渡' },
  { value: 'photo', label: '拍照' },
  { value: 'video', label: '录像' },
  { value: 'hover', label: '悬停' },
  { value: 'home', label: '返航' },
]
const ACTION_LABEL = Object.fromEntries(ACTION_OPTIONS.map((a) => [a.value, a.label]))
const MAX_WAYPOINTS = 500

const mapEl = ref(null)
const mapReady = ref(false)
const mapError = ref('')
const waypoints = ref([])
const selected = ref(null)
const saving = ref(false)
const downloading = ref(false)
const form = reactive({ code: '', name: '', road_id: null, altitude_m: null, speed_ms: null, remark: '' })
const syncRoad = ref(true)

let map = null
let routeLayer = null
let guideLayer = null
let markerLayer = null
let disposed = false
let dragging = false

const round7 = (n) => Math.round(n * 1e7) / 1e7
const numOrNull = (v) => (v === '' || v === null || v === undefined || !Number.isFinite(Number(v)) ? null : Number(v))
const validCoordinate = ({ lat, lng }) => Number.isFinite(lat) && Math.abs(lat) <= 90
  && Number.isFinite(lng) && Math.abs(lng) <= 180
const roleOf = (i) => {
  if (i === 0) return '起飞点'
  if (i === waypoints.value.length - 1) return waypoints.value[i].action === 'home' ? '返航点' : '终点'
  return `航点 ${i + 1}`
}

const linkedRoad = computed(() => props.roads.find((r) => r.id === form.road_id) || null)
const syncRoadLabel = computed(() => {
  if (!props.canWrite || waypoints.value.length < 2) return ''
  if (!form.road_id) return '同步在「路段管理」生成对应路段（含地图坐标）'
  if (linkedRoad.value && !linkedRoad.value.geometry) return '将航线坐标回填到所选路段'
  return ''
})
const linkedRoadPoints = computed(() => {
  const geometry = linkedRoad.value?.geometry
  const coords = geometry?.type === 'LineString' ? geometry.coordinates : null
  if (!Array.isArray(coords)) return []
  return coords
    .filter((c) => Array.isArray(c) && c.length >= 2 && Number.isFinite(c[0]) && Number.isFinite(c[1]))
    .map(([lng, lat]) => ({ lat: round7(lat), lng: round7(lng) }))
    .filter((point, i, all) => i === 0 || point.lat !== all[i - 1].lat || point.lng !== all[i - 1].lng)
})
const canGenerate = computed(() => props.canWrite && waypoints.value.length === 0
  && linkedRoadPoints.value.length >= 2 && linkedRoadPoints.value.length <= MAX_WAYPOINTS)
const distanceKm = computed(() => pathDistanceKm(waypoints.value))
const distanceText = computed(() => (waypoints.value.length >= 2 ? distanceKm.value.toFixed(2) : '-'))
const durationMin = computed(() => {
  if (!waypoints.value.length) return null
  const dwell = waypoints.value.reduce((sum, w) => sum + (numOrNull(w.dwell_s) || 0), 0)
  const speed = numOrNull(form.speed_ms)
  if (!speed || speed <= 0) return dwell > 0 ? Math.max(1, Math.ceil(dwell / 60)) : null
  return Math.max(1, Math.ceil((distanceKm.value * 1000) / speed / 60 + dwell / 60))
})
const durationText = computed(() => (durationMin.value === null ? '-' : String(durationMin.value)))
const legacyStats = computed(() => {
  const r = props.route
  if (!r?.id || waypoints.value.length) return null
  if (r.distance_km == null && r.est_duration_min == null && r.waypoint_count == null) return null
  return {
    distance: r.distance_km ?? '-', duration: r.est_duration_min ?? '-', count: r.waypoint_count ?? '-',
  }
})
const active = computed(() => (selected.value === null ? null : waypoints.value[selected.value] ?? null))
const blockedReason = computed(() => {
  if (!props.canWrite) return '当前账号为只读，无法保存航线'
  if (!String(form.code || '').trim()) return '请填写航线编号'
  if (!String(form.name || '').trim()) return '请填写航线名称'
  if (waypoints.value.length < 2) return '至少需要 2 个航点才能保存'
  if (waypoints.value.length > MAX_WAYPOINTS) return `航点数不能超过 ${MAX_WAYPOINTS}`
  if (!waypoints.value.every(validCoordinate)) return '请检查航点经纬度'
  return ''
})
const canDownloadKml = computed(() => !!props.route?.id && waypoints.value.length >= 2)

function seed(source = props.route) {
  form.code = source?.code ?? ''
  form.name = source?.name ?? ''
  form.road_id = source?.road_id ?? null
  form.altitude_m = source?.altitude_m ?? null
  form.speed_ms = source?.speed_ms ?? null
  form.remark = source?.remark ?? ''
  waypoints.value = (Array.isArray(source?.waypoints) ? source.waypoints : []).map((w) => ({
    lat: w.lat, lng: w.lng, alt_m: w.alt_m ?? null, action: w.action || 'transit',
    dwell_s: w.dwell_s ?? 0, note: w.note ?? null,
  }))
  selected.value = null
}

function drawPath() {
  const points = waypoints.value
  routeLayer?.set(points.length >= 2 && points.every(validCoordinate)
    ? [{ points, color: '#20dfa1', width: 3 }] : [])
}

function redraw() {
  if (!markerLayer || dragging) return
  drawPath()
  markerLayer.set(waypoints.value.flatMap((point, index) => {
    if (!validCoordinate(point)) return []
    const color = index === 0 ? '#20dfa1' : index === waypoints.value.length - 1 ? '#ff7a45' : '#29d9ff'
    return [{
      point, color, title: roleOf(index), label: String(index + 1), size: 24, selected: index === selected.value,
      onClick: () => { selected.value = index },
      onMove: props.canWrite ? (position) => onDrag(index, position) : undefined,
      onMoveEnd: onDragEnd,
    }]
  }))
}

function addWaypoint(point) {
  if (!props.canWrite || waypoints.value.length >= MAX_WAYPOINTS || !validCoordinate(point)) return
  waypoints.value.push({
    lat: round7(point.lat), lng: round7(point.lng), alt_m: numOrNull(form.altitude_m),
    action: 'transit', dwell_s: 0, note: null,
  })
}

function generateFromRoad(reverse) {
  if (!canGenerate.value) return
  const points = linkedRoadPoints.value.slice()
  if (reverse) points.reverse()
  const altitude = numOrNull(form.altitude_m)
  waypoints.value = points.map((point) => ({
    ...point, alt_m: altitude, action: 'transit', dwell_s: 0, note: null,
  }))
  fitDisplay(waypoints.value)
}

function onDrag(index, point) {
  const wp = waypoints.value[index]
  if (!wp || !validCoordinate(point)) return
  dragging = true
  wp.lat = round7(point.lat)
  wp.lng = round7(point.lng)
  drawPath()
}

function onDragEnd() {
  dragging = false
  redraw()
}

function undoLast() {
  if (!props.canWrite) return
  waypoints.value.pop()
  if (selected.value !== null && selected.value >= waypoints.value.length) selected.value = null
}

function clearAll() {
  if (!props.canWrite) return
  waypoints.value = []
  selected.value = null
}

function removeSelected() {
  if (!props.canWrite || selected.value === null) return
  waypoints.value.splice(selected.value, 1)
  selected.value = null
}

function move(index, delta) {
  const target = index + delta
  if (!props.canWrite || index === null || target < 0 || target >= waypoints.value.length) return
  const list = waypoints.value.slice()
  const tmp = list[index]
  list[index] = list[target]
  list[target] = tmp
  waypoints.value = list
  selected.value = target
}

function drawGuide() {
  const points = linkedRoadPoints.value
  guideLayer?.set(points.length >= 2 ? [{ points, color: '#8fa7bd', width: 2, dashArray: [6, 6] }] : [])
}

function fitDisplay(points, maxZoom = 16) {
  map?.fit(points.filter(validCoordinate), maxZoom)
}

function locateRoad() {
  const points = linkedRoadPoints.value
  if (!points.length) return ElMessage.warning('请先选择带有几何数据的路段')
  drawGuide()
  fitDisplay(points)
}

function payload() {
  return {
    code: String(form.code).trim(),
    name: String(form.name).trim(),
    road_id: form.road_id ?? null,
    altitude_m: numOrNull(form.altitude_m),
    speed_ms: numOrNull(form.speed_ms),
    remark: String(form.remark || '').trim() || null,
    waypoints: waypoints.value.map((w) => ({
      lat: round7(w.lat),
      lng: round7(w.lng),
      alt_m: numOrNull(w.alt_m),
      action: w.action || 'transit',
      dwell_s: numOrNull(w.dwell_s) ?? 0,
      note: String(w.note || '').trim() || null,
    })),
  }
}

async function ensureSyncedRoad(body) {
  if (!syncRoad.value || !syncRoadLabel.value) return null
  const geometry = {
    type: 'LineString',
    coordinates: waypoints.value.map((w) => [round7(w.lng), round7(w.lat)]),
  }
  if (!body.road_id) {
    const baseCode = `RD-${body.code}`.slice(0, 40)
    const exists = props.roads.some((r) => r.code === baseCode)
    const code = exists ? `${baseCode.slice(0, 35)}-${Date.now().toString().slice(-4)}` : baseCode
    const createdRoad = await roadsApi.create({
      code,
      name: body.name,
      length_km: distanceKm.value || null,
      geometry,
      status: 'in_use',
    })
    body.road_id = createdRoad.id
    return 'created'
  }
  if (linkedRoad.value && !linkedRoad.value.geometry) {
    const r = linkedRoad.value
    await roadsApi.update(r.id, {
      code: r.code,
      name: r.name,
      road_class: r.road_class ?? null,
      start_stake: r.start_stake ?? null,
      end_stake: r.end_stake ?? null,
      length_km: r.length_km ?? (distanceKm.value || null),
      geometry,
      region: r.region ?? null,
      status: r.status || 'in_use',
    })
    return 'updated'
  }
  return null
}

async function save() {
  if (blockedReason.value) return ElMessage.warning(blockedReason.value)
  saving.value = true
  try {
    const body = payload()
    const syncState = await ensureSyncedRoad(body)
    const saved = props.route?.id
      ? await routesApi.update(props.route.id, body)
      : await routesApi.create(body)
    if (syncState === 'created') ElMessage.success('航线已保存，并已同步生成对应路段记录')
    else if (syncState === 'updated') ElMessage.success('航线已保存，并已回填所选路段坐标')
    else ElMessage.success('航线已保存，里程与时长由服务端回填')
    emit('saved', saved)
  } catch { /* 服务端校验提示由请求拦截器统一给出 */ } finally { saving.value = false }
}

async function downloadKml() {
  if (!props.route?.id) return
  downloading.value = true
  try {
    const blob = await routesApi.kml(props.route.id)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${String(form.code || `route-${props.route.id}`).replace(/[\\/:*?"<>|\s]+/g, '_')}.kml`
    link.click()
    URL.revokeObjectURL(url)
  } catch { /* 请求拦截器已提示 */ } finally { downloading.value = false }
}

async function initMap() {
  mapError.value = ''
  try {
    const instance = createImageryMap(mapEl.value, { zoom: 12, center: { lat: 25.04, lng: 102.71 }, onClick: addWaypoint })
    if (disposed) { instance.destroy(); return }
    map = instance
    guideLayer = map.makeLineLayer({ interactive: false, zIndex: 1 })
    routeLayer = map.makeLineLayer({ interactive: false, zIndex: 2 })
    markerLayer = map.makePointLayer()
    drawGuide()
    redraw()
    fitDisplay(waypoints.value.length ? waypoints.value : linkedRoadPoints.value)
    mapReady.value = true
  } catch (error) {
    map?.destroy()
    map = null
    guideLayer = routeLayer = markerLayer = null
    if (!disposed) mapError.value = error.message
  }
}

onMounted(initMap)

onBeforeUnmount(() => {
  disposed = true
  map?.destroy()
  map = null
})

watch([waypoints, selected], redraw, { deep: true })
watch(linkedRoadPoints, drawGuide)
watch(() => props.route, (next) => {
  seed(next)
  drawGuide()
  redraw()
  if (waypoints.value.length) fitDisplay(waypoints.value)
})

seed()
defineExpose({ form, waypoints, selected, distanceKm, durationMin, addWaypoint, save, payload })
</script>

<style scoped>
.planner{display:grid;gap:12px;color:#dceefa}
.planner__stats{display:flex;align-items:center;gap:22px;flex-wrap:wrap;padding:11px 15px;border:1px solid rgba(46,156,213,.22);border-radius:9px;background:linear-gradient(140deg,rgba(16,43,66,.92),rgba(9,26,44,.86))}
.planner__stats div{display:flex;align-items:baseline;gap:6px}
.planner__stats span{font-size:10px;color:#7194aa;letter-spacing:.5px}
.planner__stats strong{font-size:19px;color:#e9f9ff}
.planner__stats small{font-size:10px;color:#58748c}
.planner__stats p{margin:0;flex:1;min-width:220px;font-size:10px;color:#628198;line-height:1.6}
.planner__legacy{padding:9px 13px;border:1px solid #75623a;border-radius:7px;background:#3b321b66;color:#e6c98d;font-size:11px}
.planner__body{display:grid;grid-template-columns:minmax(250px,290px) 1fr;gap:12px}
.planner__side{display:grid;gap:10px;align-content:start;padding:12px;border:1px solid rgba(46,145,195,.2);border-radius:10px;background:rgba(5,20,35,.82);max-height:560px;overflow:auto}
.planner__form :deep(.el-form-item){margin-bottom:9px}
.planner__form :deep(.el-form-item__label){padding-bottom:2px;font-size:11px;color:#7fa4b9}
.planner__editor{display:grid;gap:7px;padding:10px;border:1px solid #1d4a6b;border-radius:8px;background:rgba(9,32,53,.9)}
.planner__editor header{display:flex;justify-content:space-between;align-items:center;padding-bottom:7px;border-bottom:1px solid #17364e;font-size:11px;color:#9fc5d9}
.planner__editor header b{color:#29d9ff}
.planner__editor header i{font-style:normal;color:#7194aa}
.planner__editor label{display:grid;gap:4px;font-size:10px;color:#7194aa}
.planner__editor input,.planner__editor select{padding:7px;border:1px solid #1a4a6e;border-radius:5px;background:#081b2d;color:#d9efff;font-size:12px}
.planner__editor-actions{display:flex;gap:6px;flex-wrap:wrap}
.planner__editor-actions button{flex:1;min-width:76px;padding:6px 8px;border:1px solid #245f85;border-radius:5px;background:#0f2f4a;color:#c5e4f1;font-size:11px;cursor:pointer}
.planner__editor-actions button:disabled{opacity:.4;cursor:not-allowed}
.planner__editor-actions .danger{border-color:#8a3b46;background:#3a1620;color:#ffb3bd}
.planner__side-tip{margin:0;padding:9px 11px;border:1px dashed #1d4a6b;border-radius:7px;color:#628198;font-size:11px;line-height:1.7}
.planner__map{display:grid;gap:8px;align-content:start;min-width:0}
.planner__tools{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.planner__coord{font-size:10px;color:#628198}
.planner__canvas{height:470px;min-height:280px;max-height:70vh;resize:vertical;overflow:hidden;border:1px solid #24546f;border-radius:9px;background:#08192a}
.planner__overlay{margin:0;font-size:11px;color:#7fa4b9}
.planner__footer{display:flex;align-items:center;justify-content:flex-end;gap:10px;flex-wrap:wrap;padding-top:10px;border-top:1px solid #17364e}
.planner__warn{margin-right:auto;font-size:11px;color:#ffb3bd}
.planner__ok{margin-right:auto;font-size:11px;color:#5fe0b8}
@media(max-width:900px){.planner__body{grid-template-columns:1fr}}
</style>
