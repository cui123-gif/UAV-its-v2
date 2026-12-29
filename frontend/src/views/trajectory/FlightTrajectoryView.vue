<template>
  <main class="trajectory business-page">
    <header class="business-hero trajectory__hero">
      <div class="trajectory__intro">
        <span class="trajectory__eyebrow">READ-ONLY · FLIGHT TRAJECTORY</span>
        <h1>飞行轨迹</h1>
        <p>按巡检任务或航线查看规划航迹与病害点位，支持逐航点定位与进度回放；轨迹来自航线航点数据，只读查看。</p>
      </div>
      <div class="trajectory__hero-note">
        <strong>航线示意回放</strong>
        <span>非实时飞控遥测</span>
      </div>
    </header>

    <div v-if="baseError" class="trajectory__banner" role="alert">
      <span>巡检任务与航线列表加载失败，请检查网络后重试。</span>
      <button type="button" @click="loadBase">重新加载</button>
    </div>

    <section class="business-panel trajectory__selector" aria-label="轨迹选择">
      <div class="trajectory__modes" role="group" aria-label="轨迹来源">
        <button type="button" :aria-pressed="mode === 'tasks'" @click="setMode('tasks')">
          按巡检任务 <b>{{ eligibleTasks.length }}</b>
        </button>
        <button type="button" :aria-pressed="mode === 'routes'" @click="setMode('routes')">
          按航线 <b>{{ eligibleRoutes.length }}</b>
        </button>
      </div>
      <label class="trajectory__select">
        <span>{{ mode === 'tasks' ? '选择巡检任务' : '选择航线' }}</span>
        <select v-if="mode === 'tasks'" :value="selectedTaskId == null ? '' : String(selectedTaskId)"
          :disabled="initialLoading || !eligibleTasks.length" @change="onTaskSelect">
          <option v-if="!eligibleTasks.length" value="">
            {{ initialLoading ? '正在加载…' : tasksFailed ? '任务列表加载失败' : '暂无关联航线的巡检任务' }}
          </option>
          <option v-for="task in eligibleTasks" :key="task.id" :value="String(task.id)">
            {{ task.code }} · {{ task.name }}{{ task.route_name ? ` · ${task.route_name}` : '' }}
          </option>
        </select>
        <select v-else :value="selectedRouteId == null ? '' : String(selectedRouteId)"
          :disabled="initialLoading || !eligibleRoutes.length" @change="onRouteSelect">
          <option v-if="!eligibleRoutes.length" value="">
            {{ initialLoading ? '正在加载…' : routesFailed ? '航线列表加载失败' : '暂无已规划航点的航线' }}
          </option>
          <option v-for="route in eligibleRoutes" :key="route.id" :value="String(route.id)">
            {{ route.code }} · {{ route.name }}
          </option>
        </select>
      </label>
      <div class="trajectory__selector-meta">
        <span v-if="mode === 'tasks' && activeTask" class="trajectory__task-state" :data-state="activeTask.status">{{ taskStateText }}</span>
        <small v-if="mode === 'tasks' && tasksFailed">任务列表加载失败</small>
        <small v-if="mode === 'routes' && routesFailed">航线列表加载失败</small>
        <button type="button" :disabled="initialLoading" @click="loadBase">{{ initialLoading ? '加载中…' : '刷新列表' }}</button>
      </div>
    </section>

    <div class="trajectory__grid">
      <section class="business-panel trajectory__map-panel" aria-labelledby="trajectory-map-title">
        <header class="trajectory__panel-head">
          <div>
            <h2 id="trajectory-map-title">{{ activeName || '飞行轨迹' }}</h2>
            <p>{{ mapCaption }}</p>
          </div>
          <span class="trajectory__tag">{{ mode === 'tasks' ? '任务轨迹' : '航线轨迹' }}</span>
        </header>

        <div v-if="mode === 'tasks' && (detailError || detectionsFailed)" class="trajectory__inline-warning" role="status">
          <span v-if="detailError">任务详情加载失败，{{ activeTrack.length ? '当前显示航线库轨迹' : '暂无法读取任务航线' }}。</span>
          <span v-else>病害点位加载失败，轨迹仍可查看。</span>
          <button type="button" @click="retryDetail">重试</button>
        </div>

        <div class="trajectory__map">
          <ScreenMap v-if="showMap" ref="map" :points="mapPoints" :roads="contextRoads" :routes="contextRoutes"
            :track="activeTrack" :track-point="trackPoint" :selected-id="selectedPointId"
            :loading="mapLoading" :error="baseError" @select="selectPoint" />
          <div v-else class="trajectory__empty" role="status">
            <strong>{{ emptyTitle }}</strong>
            <span>{{ emptyHint }}</span>
          </div>
        </div>

        <div class="trajectory__playback" role="group" aria-label="轨迹回放控制">
          <button type="button" class="trajectory__play" :disabled="!activeTrack.length" @click="togglePlayback">
            {{ playing ? '暂停回放' : '开始回放' }}
          </button>
          <button type="button" :disabled="!activeTrack.length" @click="resetPlayback">重置</button>
          <input class="trajectory__slider" type="range" min="0" max="1000" step="1"
            :value="sliderValue" :disabled="!activeTrack.length" aria-label="轨迹回放进度"
            @input="onSeek" />
          <span class="trajectory__progress">{{ progressPercent }}%</span>
          <div class="trajectory__speeds" role="group" aria-label="回放速度">
            <button v-for="option in speeds" :key="option" type="button"
              :aria-pressed="speed === option" :disabled="!activeTrack.length" @click="setSpeed(option)">{{ option }}×</button>
          </div>
        </div>
      </section>

      <aside class="trajectory__side">
        <section class="business-panel trajectory__panel" aria-labelledby="trajectory-overview-title">
          <header class="trajectory__panel-head">
            <div>
              <h2 id="trajectory-overview-title">轨迹概览</h2>
              <p>{{ activeSubtitle }}</p>
            </div>
          </header>
          <dl class="trajectory__info">
            <div><dt>关联路段</dt><dd>{{ activeRoadName }}</dd></div>
            <div><dt>航点数量</dt><dd>{{ activeTrack.length ? `${activeTrack.length} 个` : '—' }}</dd></div>
            <div><dt>轨迹里程</dt><dd>{{ distanceText }}</dd></div>
            <div><dt>高度范围</dt><dd>{{ altitudeText }}</dd></div>
            <div v-if="mode === 'tasks'"><dt>任务状态</dt><dd>{{ taskStateText || '—' }}</dd></div>
            <div v-if="mode === 'tasks'"><dt>病害点位</dt><dd>{{ detectionsFailed ? '加载失败' : `${mapPoints.length} 个` }}</dd></div>
            <div v-if="mode === 'routes' || activeRoute"><dt>规划航时</dt><dd>{{ durationText }}</dd></div>
          </dl>
          <p v-if="mode === 'tasks' && activeTask?.progress_percent != null" class="trajectory__hint">
            任务上报进度：{{ activeTask.progress_percent }}%
          </p>
        </section>

        <section class="business-panel trajectory__panel" aria-labelledby="trajectory-readout-title">
          <header class="trajectory__panel-head">
            <div>
              <h2 id="trajectory-readout-title">回放位置</h2>
              <p>{{ progressPercent }}% · 回放速度 {{ speed }}×</p>
            </div>
          </header>
          <dl class="trajectory__readout">
            <div><dt>当前航点</dt><dd>{{ currentWaypointText }}</dd></div>
            <div><dt>航点动作</dt><dd>{{ currentActionText }}</dd></div>
            <div><dt>回放坐标</dt><dd>{{ currentCoordText }}</dd></div>
            <div><dt>回放高度</dt><dd>{{ currentAltText }}</dd></div>
          </dl>
          <p v-if="currentNote" class="trajectory__note">航点备注：{{ currentNote }}</p>
          <p class="trajectory__disclaimer">轨迹与高度取自航线航点规划，回放仅作示意，不代表实时飞控遥测。</p>
        </section>
      </aside>
    </div>

    <section v-if="activeTrack.length" class="business-panel trajectory__panel" aria-labelledby="trajectory-waypoints-title">
      <header class="trajectory__panel-head">
        <div>
          <h2 id="trajectory-waypoints-title">航线航点</h2>
          <p>按规划顺序排列，点击任意航点可将回放定位到该位置</p>
        </div>
        <span class="trajectory__tag">{{ activeTrack.length }} 个航点</span>
      </header>
      <ul class="trajectory__waypoints">
        <li v-for="(point, index) in activeTrack" :key="index">
          <button type="button" class="trajectory__waypoint" :class="{ 'is-active': currentWaypointIndex === index }"
            :aria-pressed="currentWaypointIndex === index" @click="seekWaypoint(index)">
            <span class="trajectory__waypoint-index">{{ index + 1 }}</span>
            <span class="trajectory__waypoint-body">
              <strong>{{ actionLabel(point.action) }}</strong>
              <small>{{ waypointMeta(point, index) }}</small>
              <em v-if="point.note" :title="point.note">{{ point.note }}</em>
            </span>
          </button>
        </li>
      </ul>
    </section>

    <footer class="trajectory__footer">
      <span>数据来源 · 巡检任务 / 航线航点与检测记录</span>
      <span>回放为规划航线示意，不含实时飞控遥测</span>
    </footer>
  </main>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { detectionsApi, roadsApi, routesApi, tasksApi } from '@/api/business'
import ScreenMap from '@/views/dashboard/ScreenMap.vue'
import {
  actionLabel, buildTrajectoryPoints, cleanTrack, pointAlongTrack, trackMetrics,
} from './trajectoryData'

const TASK_STATUS = {
  pending: '待执行', running: '执行中', paused: '已暂停', completed: '已完成',
  aborted: '异常终止', cancelled: '已取消',
}
const speeds = [1, 2, 4]
const PLAYBACK_DURATION_MS = 16000
const TICK_MS = 50
const formatter = new Intl.NumberFormat('zh-CN')

const tasks = ref([])
const routes = ref([])
const roads = ref([])
const tasksFailed = ref(false)
const routesFailed = ref(false)
const roadsFailed = ref(false)
const initialLoading = ref(true)
const baseError = ref(false)

const mode = ref('tasks')
const selectedTaskId = ref(null)
const selectedRouteId = ref(null)
const selectedPointId = ref(null)
const taskDetail = ref(null)
const taskDetections = ref([])
const detailLoading = ref(false)
const detailError = ref(false)
const detectionsFailed = ref(false)

const map = ref(null)
const progress = ref(0)
const playing = ref(false)
const speed = ref(1)
let baseToken = 0
let detailToken = 0
let playbackTimer = null
let lastTick = 0

function listItems(payload) {
  if (Array.isArray(payload)) return payload
  return Array.isArray(payload?.items) ? payload.items : []
}

function trackSource(route) {
  if (Array.isArray(route?.waypoints) && route.waypoints.length) return route.waypoints
  if (Array.isArray(route?.geometry?.coordinates)) return route.geometry.coordinates
  return []
}

const eligibleTasks = computed(() => tasks.value.filter((task) => task?.route_id != null))
const eligibleRoutes = computed(() => routes.value.filter((route) => cleanTrack(trackSource(route)).length >= 2))
const selectedTask = computed(() => tasks.value.find((task) => task.id === selectedTaskId.value) || null)
const selectedRoute = computed(() => routes.value.find((route) => route.id === selectedRouteId.value) || null)
const activeTask = computed(() => mode.value === 'tasks' ? (taskDetail.value || selectedTask.value) : null)
const activeRoute = computed(() => {
  if (mode.value === 'routes') return selectedRoute.value
  const detailRoute = taskDetail.value?.route
  if (detailRoute && cleanTrack(trackSource(detailRoute)).length >= 2) return detailRoute
  const task = taskDetail.value || selectedTask.value
  if (task?.route_id != null) {
    const listed = routes.value.find((route) => route.id === task.route_id)
    if (listed) return listed
  }
  return detailRoute || null
})
const activeTrack = computed(() => cleanTrack(trackSource(activeRoute.value)))
const metrics = computed(() => trackMetrics(activeTrack.value))
const trackPoint = computed(() => activeTrack.value.length
  ? pointAlongTrack(activeTrack.value, progress.value, metrics.value)
  : null)
const mapPoints = computed(() => mode.value === 'tasks'
  ? buildTrajectoryPoints(taskDetail.value, taskDetections.value)
  : [])
const activeRoad = computed(() => {
  const roadId = activeRoute.value?.road_id ?? activeTask.value?.road_id ?? null
  const listed = roadId != null ? roads.value.find((road) => String(road.id) === String(roadId)) : null
  return listed || activeTask.value?.road || null
})
const activeRoadId = computed(() => activeRoute.value?.road_id ?? activeTask.value?.road_id ?? activeRoad.value?.id ?? null)
const activeRoadName = computed(() => activeRoad.value?.name || activeTask.value?.road_name
  || (activeRoadId.value != null ? `路段 #${activeRoadId.value}` : '未关联路段'))
const contextRoads = computed(() => (
  activeRoad.value && Array.isArray(activeRoad.value.geometry?.coordinates) ? [activeRoad.value] : []
))
const contextRoutes = computed(() => {
  const route = activeRoute.value
  return route && Array.isArray(route.geometry?.coordinates) && route.geometry.coordinates.length >= 2 ? [route] : []
})
const activeName = computed(() => {
  if (mode.value === 'routes') {
    const route = selectedRoute.value || activeRoute.value
    return route ? `${route.code ? `${route.code} · ` : ''}${route.name || '未命名航线'}` : ''
  }
  const task = activeTask.value
  return task ? `${task.code ? `${task.code} · ` : ''}${task.name || '未命名任务'}` : ''
})
const activeSubtitle = computed(() => {
  if (mode.value !== 'tasks') return activeRoadName.value
  const routeName = activeRoute.value?.name || activeTask.value?.route_name
  return routeName ? `${routeName} · ${activeRoadName.value}` : activeRoadName.value
})
const taskStateText = computed(() => {
  const status = activeTask.value?.status
  return TASK_STATUS[status] || status || ''
})
const distanceText = computed(() => activeTrack.value.length >= 2 ? `${metrics.value.distanceKm.toFixed(2)} km` : '—')
const altitudeText = computed(() => {
  const { minAlt, maxAlt } = metrics.value
  if (minAlt == null || maxAlt == null) return '—'
  return Math.abs(maxAlt - minAlt) < 0.05 ? `${minAlt.toFixed(1)} m` : `${minAlt.toFixed(1)} ~ ${maxAlt.toFixed(1)} m`
})
const durationText = computed(() => {
  const minutes = activeRoute.value?.est_duration_min
  return minutes != null && Number.isFinite(Number(minutes)) ? `${formatter.format(Number(minutes))} 分钟` : '—'
})
const currentWaypointIndex = computed(() => trackPoint.value?.waypointIndex ?? -1)
const currentWaypoint = computed(() => activeTrack.value[currentWaypointIndex.value] || null)
const currentWaypointText = computed(() => activeTrack.value.length && trackPoint.value
  ? `${currentWaypointIndex.value + 1} / ${activeTrack.value.length}`
  : '—')
const currentActionText = computed(() => currentWaypoint.value ? actionLabel(currentWaypoint.value.action) : '—')
const currentCoordText = computed(() => {
  if (!trackPoint.value) return '—'
  const { lat, lng } = trackPoint.value
  return `${formatCoordinate(lat, 'N', 'S')}, ${formatCoordinate(lng, 'E', 'W')}`
})
const currentAltText = computed(() => {
  const altitude = trackPoint.value?.alt_m
  return Number.isFinite(altitude) ? `${altitude.toFixed(1)} m` : '—'
})
const currentNote = computed(() => currentWaypoint.value?.note || '')
const progressPercent = computed(() => Math.round(progress.value * 100))
const sliderValue = computed(() => Math.round(progress.value * 1000))
const mapLoading = computed(() => initialLoading.value || (mode.value === 'tasks' && detailLoading.value && !activeTrack.value.length))
const showMap = computed(() => (
  activeTrack.value.length > 0 || mapPoints.value.length > 0
  || contextRoads.value.length > 0 || contextRoutes.value.length > 0
))
const mapCaption = computed(() => {
  if (initialLoading.value) return '正在加载轨迹数据'
  if (mode.value === 'tasks' && detailLoading.value && !activeTrack.value.length) return '正在加载任务详情'
  if (!activeTrack.value.length) {
    return mapPoints.value.length ? `病害定位点 ${mapPoints.value.length} 个 · 暂无可回放轨迹` : activeRoadName.value
  }
  const parts = [`轨迹 ${activeTrack.value.length} 个航点`, activeRoadName.value]
  if (mode.value === 'tasks' && mapPoints.value.length) parts.push(`病害点 ${mapPoints.value.length} 个`)
  return parts.join(' · ')
})
const emptyTitle = computed(() => {
  if (initialLoading.value) return '正在加载巡检任务与航线'
  if (mode.value === 'tasks' && detailLoading.value) return '正在加载任务详情与轨迹'
  if (mode.value === 'tasks' && detailError.value) return '任务详情加载失败'
  if (mode.value === 'tasks' && !eligibleTasks.value.length) {
    return tasksFailed.value ? '任务列表加载失败' : '暂无关联航线的巡检任务'
  }
  if (mode.value === 'routes' && !eligibleRoutes.value.length) {
    return routesFailed.value ? '航线列表加载失败' : '暂无已规划航点的航线'
  }
  return '当前选择暂无轨迹数据'
})
const emptyHint = computed(() => {
  if (initialLoading.value) return '正在读取任务、航线与路段数据'
  if (mode.value === 'tasks' && detailLoading.value) return '正在读取任务关联航线与检测点位'
  if (mode.value === 'tasks' && detailError.value) return '可点击上方提示中的重试重新加载'
  if (mode.value === 'tasks') return '请选择已关联航线的巡检任务，或切换到按航线查看'
  return '请选择包含至少 2 个有效航点的航线，或切换到按巡检任务查看'
})
const selectionKey = computed(() => mode.value === 'tasks'
  ? `task:${selectedTaskId.value ?? ''}`
  : `route:${selectedRouteId.value ?? ''}`)

function formatCoordinate(value, positive, negative) {
  return `${Math.abs(value).toFixed(5)}°${value < 0 ? negative : positive}`
}

function waypointMeta(point, index) {
  const parts = []
  parts.push(Number.isFinite(point.alt_m) ? `高度 ${point.alt_m.toFixed(1)} m` : '高度未设')
  const fraction = metrics.value.fractions[index]
  if (activeTrack.value.length >= 2 && Number.isFinite(fraction)) {
    parts.push(`里程 ${(fraction * metrics.value.distanceKm).toFixed(2)} km`)
  }
  if (Number.isFinite(point.dwell_s) && point.dwell_s > 0) parts.push(`悬停 ${point.dwell_s} s`)
  return parts.join(' · ')
}

async function loadBase() {
  const token = ++baseToken
  initialLoading.value = true
  baseError.value = false
  tasksFailed.value = false
  routesFailed.value = false
  roadsFailed.value = false
  const [taskRes, routeRes, roadRes] = await Promise.allSettled([
    tasksApi.list({ page: 1, page_size: 100 }),
    routesApi.list({ page: 1, page_size: 100 }),
    roadsApi.list({ page: 1, page_size: 100 }),
  ])
  if (token !== baseToken) return
  if (taskRes.status === 'fulfilled') tasks.value = listItems(taskRes.value)
  else { tasks.value = []; tasksFailed.value = true }
  if (routeRes.status === 'fulfilled') routes.value = listItems(routeRes.value)
  else { routes.value = []; routesFailed.value = true }
  if (roadRes.status === 'fulfilled') roads.value = listItems(roadRes.value)
  else { roads.value = []; roadsFailed.value = true }
  initialLoading.value = false
  if (tasksFailed.value && routesFailed.value) {
    baseError.value = true
    detailToken++
    detailLoading.value = false
    detailError.value = false
    detectionsFailed.value = false
    selectedTaskId.value = null
    selectedRouteId.value = null
    taskDetail.value = null
    taskDetections.value = []
    stopTimer()
    playing.value = false
    return
  }
  const currentTaskEligible = mode.value === 'tasks' && selectedTaskId.value != null
    && eligibleTasks.value.some((task) => task.id === selectedTaskId.value)
  const currentRouteEligible = mode.value === 'routes' && selectedRouteId.value != null
    && eligibleRoutes.value.some((route) => route.id === selectedRouteId.value)
  if (currentTaskEligible) {
    loadTaskDetail(selectedTaskId.value)
    return
  }
  if (currentRouteEligible) {
    resetPlayback()
    return
  }
  if (eligibleTasks.value.length) {
    mode.value = 'tasks'
    selectedTaskId.value = eligibleTasks.value[0].id
    selectedRouteId.value = null
    if (taskDetail.value?.id !== selectedTaskId.value) {
      taskDetail.value = null
      taskDetections.value = []
    }
    loadTaskDetail(selectedTaskId.value)
  } else if (eligibleRoutes.value.length) {
    mode.value = 'routes'
    selectedRouteId.value = eligibleRoutes.value[0].id
    selectedTaskId.value = null
    taskDetail.value = null
    taskDetections.value = []
  } else {
    selectedTaskId.value = null
    selectedRouteId.value = null
    taskDetail.value = null
    taskDetections.value = []
    stopTimer()
    playing.value = false
  }
}

async function loadTaskDetail(id) {
  if (id == null) return
  const token = ++detailToken
  detailLoading.value = true
  detailError.value = false
  detectionsFailed.value = false
  try {
    const [taskRes, detRes] = await Promise.allSettled([
      tasksApi.get(id),
      detectionsApi.list({ task_id: id, page: 1, page_size: 100 }),
    ])
    if (token !== detailToken) return
    if (taskRes.status === 'fulfilled') taskDetail.value = taskRes.value
    else { taskDetail.value = null; detailError.value = true }
    if (detRes.status === 'fulfilled') {
      taskDetections.value = listItems(detRes.value)
      detectionsFailed.value = false
    } else {
      taskDetections.value = []
      detectionsFailed.value = true
    }
    if (!mapPoints.value.some((point) => point.id === selectedPointId.value)) selectedPointId.value = null
  } finally {
    if (token === detailToken) detailLoading.value = false
  }
}

function retryDetail() {
  if (selectedTaskId.value != null) loadTaskDetail(selectedTaskId.value)
}

function setMode(next) {
  if (mode.value === next) return
  mode.value = next
  selectedPointId.value = null
  if (next === 'tasks') {
    if (selectedTaskId.value == null || !eligibleTasks.value.some((task) => task.id === selectedTaskId.value)) {
      selectedTaskId.value = eligibleTasks.value[0]?.id ?? null
    }
    if (selectedTaskId.value != null && taskDetail.value?.id !== selectedTaskId.value) {
      taskDetail.value = null
      taskDetections.value = []
      loadTaskDetail(selectedTaskId.value)
    }
  } else {
    detailToken++
    detailLoading.value = false
    if (selectedRouteId.value == null || !eligibleRoutes.value.some((route) => route.id === selectedRouteId.value)) {
      selectedRouteId.value = eligibleRoutes.value[0]?.id ?? null
    }
  }
}

function selectTask(id) {
  if (id == null) return
  if (mode.value === 'tasks' && selectedTaskId.value === id && taskDetail.value?.id === id && !detailError.value) return
  const changed = selectedTaskId.value !== id || taskDetail.value?.id !== id
  mode.value = 'tasks'
  selectedTaskId.value = id
  selectedPointId.value = null
  if (changed) {
    detailToken++
    detailLoading.value = false
    detailError.value = false
    detectionsFailed.value = false
    taskDetail.value = null
    taskDetections.value = []
  }
  loadTaskDetail(id)
}

function selectRoute(id) {
  if (id == null) return
  if (mode.value === 'routes' && selectedRouteId.value === id) return
  mode.value = 'routes'
  selectedRouteId.value = id
  selectedPointId.value = null
}

function onTaskSelect(event) {
  const id = Number(event.target.value)
  if (Number.isFinite(id)) selectTask(id)
}

function onRouteSelect(event) {
  const id = Number(event.target.value)
  if (Number.isFinite(id)) selectRoute(id)
}

function selectPoint(point) {
  selectedPointId.value = point?.id ?? null
}

function stopTimer() {
  if (playbackTimer != null) {
    window.clearInterval(playbackTimer)
    playbackTimer = null
  }
}

function tickPlayback() {
  const now = Date.now()
  const elapsed = Math.max(0, now - lastTick)
  lastTick = now
  const duration = PLAYBACK_DURATION_MS / speed.value
  progress.value = Math.min(1, progress.value + elapsed / duration)
  if (progress.value >= 1) {
    progress.value = 1
    stopTimer()
    playing.value = false
  }
}

function startPlayback() {
  if (!activeTrack.value.length) return
  stopTimer()
  if (progress.value >= 1) progress.value = 0
  playing.value = true
  lastTick = Date.now()
  playbackTimer = window.setInterval(tickPlayback, TICK_MS)
}

function pausePlayback() {
  playing.value = false
  stopTimer()
}

function togglePlayback() {
  if (playing.value) pausePlayback()
  else startPlayback()
}

function resetPlayback() {
  pausePlayback()
  progress.value = 0
}

function setSpeed(value) {
  if (!speeds.includes(value)) return
  speed.value = value
  if (playing.value) lastTick = Date.now()
}

function seekProgress(raw) {
  const value = Math.min(1, Math.max(0, Number(raw) / 1000))
  if (!Number.isFinite(value)) return
  progress.value = value
  if (value >= 1) pausePlayback()
}

function onSeek(event) {
  seekProgress(event.target.value)
}

function seekWaypoint(index) {
  pausePlayback()
  const fraction = metrics.value.fractions[index]
  progress.value = Number.isFinite(fraction) ? fraction : 0
}

watch(selectionKey, () => {
  resetPlayback()
  selectedPointId.value = null
  nextTick(() => map.value?.resetView())
})

watch(activeTrack, () => {
  nextTick(() => map.value?.resetView())
})

onMounted(loadBase)

onBeforeUnmount(() => {
  baseToken++
  detailToken++
  stopTimer()
})
</script>

<style scoped>
.trajectory { gap: 15px; }
.trajectory__hero { align-items: flex-start; }
.trajectory__intro { position: relative; z-index: 1; min-width: 0; }
.trajectory__eyebrow { color: #5ce5fe; font-size: 10px; letter-spacing: 2px; }
.trajectory__hero h1 { margin: 9px 0 7px; font-size: 27px; line-height: 1.25; color: #f0fbff; }
.trajectory__hero p { margin: 0; max-width: 680px; color: #93b5c8; font-size: 13px; line-height: 1.7; }
.trajectory__hero-note {
  position: relative; z-index: 1; display: grid; gap: 4px; min-width: 150px; padding: 11px 14px;
  border: 1px solid #79602f; border-radius: 10px; background: #2b2312c9; text-align: right;
}
.trajectory__hero-note strong { color: #ffd98f; font-size: 12px; }
.trajectory__hero-note span { color: #b99d67; font-size: 10px; }
.trajectory__banner, .trajectory__inline-warning {
  display: flex; align-items: center; gap: 10px; padding: 10px 14px;
  border: 1px solid #8e3f4d; border-radius: 9px; background: #35131d; color: #ffadb9; font-size: 12px;
}
.trajectory__inline-warning { margin-bottom: 12px; border-color: #6b542d; background: #241e17; color: #ffd590; }
.trajectory__banner button, .trajectory__inline-warning button {
  margin-left: auto; border: 1px solid currentColor; border-radius: 5px; background: transparent;
  color: inherit; padding: 4px 10px; font-size: 11px;
}
.trajectory__selector { display: flex; flex-wrap: wrap; align-items: center; gap: 14px; padding: 14px 18px; }
.trajectory__modes { display: inline-flex; gap: 3px; padding: 3px; border: 1px solid #21465f; border-radius: 8px; background: #081c2d; }
.trajectory__modes button {
  display: inline-flex; align-items: center; gap: 6px; border: 0; border-radius: 5px;
  padding: 6px 11px; background: transparent; color: #8aa9bd; font-size: 12px;
}
.trajectory__modes button[aria-pressed='true'] { background: #16405c; color: #effcff; }
.trajectory__modes b { color: #5ce5fe; font-size: 11px; font-variant-numeric: tabular-nums; }
.trajectory__select { display: flex; flex: 1; align-items: center; gap: 9px; min-width: 240px; }
.trajectory__select span { color: #89aabd; font-size: 11px; white-space: nowrap; }
.trajectory__select select {
  flex: 1; min-width: 0; min-height: 34px; padding: 0 10px; border: 1px solid #2a536d;
  border-radius: 7px; background: #0d2a42; color: #d8edf6; font-size: 12px; outline: none;
}
.trajectory__select select:focus { border-color: #4bd9f3; }
.trajectory__select select:disabled { opacity: .6; }
.trajectory__selector-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 9px; margin-left: auto; }
.trajectory__selector-meta small { color: #c7966a; font-size: 10px; }
.trajectory__selector-meta > button {
  min-height: 32px; padding: 0 12px; border: 1px solid #2c6784; border-radius: 7px;
  background: #0a2a41; color: #bfe6f3; font-size: 11px;
}
.trajectory__selector-meta > button:hover:not(:disabled) { border-color: #4bd9f3; color: #f0fcff; }
.trajectory__selector-meta > button:disabled { opacity: .6; cursor: default; }
.trajectory__task-state { padding: 3px 8px; border-radius: 99px; background: #12344d; color: #8fd5eb; font-size: 10px; white-space: nowrap; }
.trajectory__task-state[data-state='completed'] { background: #0f3a34; color: #74e5bd; }
.trajectory__task-state[data-state='running'] { background: #123c58; color: #74d9ff; }
.trajectory__task-state[data-state='paused'], .trajectory__task-state[data-state='pending'] { background: #3c3318; color: #ffd086; }
.trajectory__task-state[data-state='aborted'], .trajectory__task-state[data-state='cancelled'] { background: #402128; color: #ff9cac; }
.trajectory__grid { display: grid; grid-template-columns: minmax(0, 1fr) 330px; gap: 14px; align-items: start; }
.trajectory__map-panel { min-width: 0; padding: 18px; }
.trajectory__panel { min-width: 0; padding: 18px; }
.trajectory__side { display: grid; gap: 14px; min-width: 0; }
.trajectory__panel-head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 12px;
  margin-bottom: 13px; padding-bottom: 12px; border-bottom: 1px solid #1e425b;
}
.trajectory__panel-head h2 { margin: 0 0 4px; font-size: 15px; color: #e8f8ff; overflow-wrap: anywhere; }
.trajectory__panel-head p { margin: 0; color: #7196ad; font-size: 11px; line-height: 1.5; overflow-wrap: anywhere; }
.trajectory__tag { padding: 3px 8px; border: 1px solid #2a6884; border-radius: 99px; color: #7bdff6; font-size: 10px; white-space: nowrap; }
.trajectory__map { display: flex; height: 470px; overflow: hidden; border: 1px solid #1f4863; border-radius: 9px; }
.trajectory__map > :deep(.screen-map) { min-height: 0; }
.trajectory__empty {
  display: grid; flex: 1; place-items: center; align-content: center; gap: 7px; padding: 24px;
  background: radial-gradient(ellipse at 50% 45%, #123354, #0a2036 55%, #07182a); color: #7398ae;
  font-size: 12px; text-align: center;
}
.trajectory__empty strong { color: #b6d5e5; font-size: 14px; }
.trajectory__empty span { max-width: 420px; line-height: 1.6; }
.trajectory__playback {
  display: flex; flex-wrap: wrap; align-items: center; gap: 9px; margin-top: 13px; padding: 11px 12px;
  border: 1px solid #1f4863; border-radius: 9px; background: #0a2135;
}
.trajectory__playback button {
  min-height: 32px; padding: 0 12px; border: 1px solid #2c6784; border-radius: 7px;
  background: #0d2c44; color: #bfe6f3; font-size: 11px; white-space: nowrap;
}
.trajectory__playback button:disabled { opacity: .45; cursor: default; }
.trajectory__playback button:hover:not(:disabled) { border-color: #4bd9f3; color: #f0fcff; }
.trajectory__playback .trajectory__play { border-color: #3998bb; background: linear-gradient(120deg, #14526e, #0c3550); color: #f0fcff; }
.trajectory__slider {
  flex: 1; min-width: 140px; height: 4px; accent-color: #ffd166; cursor: pointer;
}
.trajectory__slider:disabled { opacity: .45; cursor: default; }
.trajectory__progress { min-width: 38px; color: #ffe2a1; font: 11px ui-monospace, Consolas, monospace; text-align: right; }
.trajectory__speeds { display: inline-flex; gap: 3px; padding: 2px; border: 1px solid #21465f; border-radius: 6px; background: #081c2d; }
.trajectory__playback .trajectory__speeds button { min-height: 26px; padding: 0 8px; border: 0; border-radius: 4px; background: transparent; color: #89aabd; font-size: 10px; }
.trajectory__playback .trajectory__speeds button[aria-pressed='true'] { background: #16405c; color: #effcff; }
.trajectory__info, .trajectory__readout { display: grid; gap: 0; margin: 0; }
.trajectory__info > div, .trajectory__readout > div {
  display: flex; justify-content: space-between; gap: 12px; padding: 8px 2px; border-bottom: 1px solid #17364d;
}
.trajectory__info > div:last-child, .trajectory__readout > div:last-child { border-bottom: 0; }
.trajectory__info dt, .trajectory__readout dt { color: #7c9fb5; font-size: 11px; white-space: nowrap; }
.trajectory__info dd, .trajectory__readout dd {
  margin: 0; color: #e1f5fd; font-size: 12px; font-weight: 600; text-align: right; overflow-wrap: anywhere;
}
.trajectory__readout dd { font-variant-numeric: tabular-nums; }
.trajectory__hint { margin: 10px 0 0; color: #7196ad; font-size: 10px; }
.trajectory__note { margin: 11px 0 0; padding: 8px 10px; border: 1px solid #22455f; border-radius: 6px; background: #0a2135; color: #a7c6d8; font-size: 11px; line-height: 1.6; overflow-wrap: anywhere; }
.trajectory__disclaimer { margin: 12px 0 0; padding-top: 10px; border-top: 1px dashed #2b4d65; color: #7d9bae; font-size: 10px; line-height: 1.6; }
.trajectory__waypoints { display: flex; gap: 9px; margin: 0; padding: 1px 1px 6px; overflow-x: auto; list-style: none; scrollbar-width: thin; }
.trajectory__waypoints li { flex: 0 0 auto; }
.trajectory__waypoint {
  display: flex; align-items: flex-start; gap: 8px; width: 190px; min-height: 68px; padding: 9px 10px;
  border: 1px solid #21465f; border-radius: 8px; background: #0a2135; color: inherit; text-align: left; font: inherit;
}
.trajectory__waypoint:hover { border-color: #4a8ba8; background: #0e2c44; }
.trajectory__waypoint.is-active { border-color: #ffd166; background: #2a2416; box-shadow: 0 0 0 1px #ffd16633; }
.trajectory__waypoint-index {
  display: grid; flex: 0 0 24px; place-items: center; width: 24px; height: 24px; border-radius: 50%;
  background: #12344d; color: #8fd5eb; font: 700 10px/1 ui-monospace, Consolas, monospace;
}
.trajectory__waypoint.is-active .trajectory__waypoint-index { background: #ffd166; color: #2a1f08; }
.trajectory__waypoint-body { display: grid; gap: 3px; min-width: 0; }
.trajectory__waypoint-body strong { color: #dff4fd; font-size: 12px; }
.trajectory__waypoint-body small { color: #7597ad; font-size: 10px; line-height: 1.45; }
.trajectory__waypoint-body em { color: #b8a374; font-size: 10px; font-style: normal; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.trajectory__footer { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; padding: 3px 2px 6px; color: #5d7f96; font-size: 10px; }
@media (max-width: 1180px) {
  .trajectory__grid { grid-template-columns: minmax(0, 1fr); }
  .trajectory__side { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 760px) {
  .trajectory__hero { flex-direction: column; }
  .trajectory__hero-note { justify-items: start; text-align: left; }
  .trajectory__side { grid-template-columns: minmax(0, 1fr); }
  .trajectory__selector-meta { margin-left: 0; }
  .trajectory__select { min-width: 100%; flex-wrap: wrap; }
  .trajectory__map { height: 380px; }
}
</style>
