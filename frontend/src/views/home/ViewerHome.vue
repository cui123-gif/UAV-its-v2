<template>
  <main ref="screen" class="viewer-screen" :class="{ 'viewer-screen--expanded': expanded }">
    <DashboardStage :expanded="expanded">
      <div class="viewer-content" :class="{ 'viewer-content--still': !motion }">
        <ScreenBackdrop :motion="motion" />
        <header class="viewer-banner">
          <div class="viewer-clock">
            <div><span class="viewer-banner__signal" :class="connectionTone" aria-hidden="true"><i :class="connectionTone" /></span><span>{{ connectionText }}</span></div>
            <time :datetime="now.toISOString()">{{ clockText }}</time>
          </div>
          <div class="viewer-banner__title">
            <div class="viewer-kicker"><el-icon><Compass /></el-icon> 公路交通设施巡检 <span>只读</span></div>
            <h1>无人机巡检态势大屏</h1>
          </div>
          <div class="viewer-controls">
            <button class="viewer-button" type="button" title="打开 ECharts 汇报大屏（数据快照）" @click="openReportScreen">
              <el-icon><DataAnalysis /></el-icon>汇报大屏
            </button>
            <button class="viewer-button" type="button" :aria-pressed="demoMode" @click="toggleDemo">
              <el-icon><Switch /></el-icon>{{ demoMode ? '返回业务数据' : '演示数据' }}
            </button>
            <button class="viewer-button" type="button" :aria-pressed="autoRefresh" :disabled="demoMode" @click="toggleAutoRefresh">
              <i class="viewer-auto-dot" :class="{ 'is-active': autoRefresh && !demoMode }" />{{ autoRefresh ? '自动刷新' : '刷新已暂停' }}
            </button>
            <button class="viewer-button viewer-icon-button viewer-motion-button" type="button" :aria-label="motion ? '暂停动效' : '恢复动效'"
              :title="motion ? '暂停动效' : '恢复动效'" @click="motion = !motion">
              <el-icon><component :is="motion ? VideoPause : VideoPlay" /></el-icon>
            </button>
            <button class="viewer-button viewer-icon-button" type="button" aria-label="立即刷新" title="立即刷新" :disabled="loading || demoMode" @click="refresh">
              <el-icon :class="{ 'viewer-spinning': loading && !demoMode }"><Refresh /></el-icon>
            </button>
            <button class="viewer-button viewer-icon-button viewer-fullscreen" type="button" :aria-label="expanded ? '退出全屏' : '全屏显示'" :title="expanded ? '退出全屏' : '全屏显示'" @click="toggleFullscreen">
              <el-icon><component :is="expanded ? Close : FullScreen" /></el-icon>
            </button>
          </div>
        </header>

        <div v-if="demoMode || (!loading && liveData.unavailable.length)" class="viewer-notice" :class="{ 'viewer-notice--demo': demoMode }" role="status">
          <el-icon><Warning /></el-icon>
          <span v-if="demoMode">当前显示演示数据。地图位置、巡检记录及统计均为示例。</span>
          <span v-else>{{ failedSources }}暂不可用。可用数据仍可查看。</span>
          <button v-if="!demoMode" type="button" @click="refresh">重新加载</button>
        </div>

        <section class="viewer-metrics" aria-label="累计巡检指标">
          <button v-for="metric in orbitItems" :key="metric.key" class="viewer-metric" type="button"
            :aria-pressed="stageView === 'orbit' && orbitKey === metric.key" :style="{ '--metric-accent': metric.color }"
            @click="focusOrbit(metric.key)">
            <div class="viewer-metric__top">
              <span class="viewer-metric__icon"><el-icon><component :is="metric.icon" /></el-icon></span>
              <span>{{ metric.label }}</span>
            </div>
            <div class="viewer-metric__reading">
              <strong v-if="metric.value === null" class="viewer-metric__unavailable">数据暂不可用</strong>
              <template v-else><AnimatedMetric :value="metric.value" :motion="motion" /><span>{{ metric.unit }}</span></template>
            </div>
            <div class="viewer-metric__hint">{{ metric.hint }}</div>
          </button>
        </section>

        <div class="viewer-board">
          <div class="viewer-board__center">
            <section class="viewer-panel viewer-map-panel" aria-labelledby="viewer-map-title">
              <header class="viewer-panel__header viewer-stage__header">
                <div>
                  <h2 id="viewer-map-title"><el-icon><component :is="stageView === 'map' ? MapLocation : Compass" /></el-icon>
                    {{ stageView === 'map' ? '巡检空间态势' : '巡检态势总览' }}
                  </h2>
                  <span v-if="stageView === 'map'" class="viewer-panel__caption">{{ mapCaption }}</span>
                </div>
                <div class="viewer-segmented viewer-stage__switch" role="group" aria-label="中央视图">
                  <button type="button" :aria-pressed="stageView === 'orbit'" @click="stageView = 'orbit'">
                    <el-icon><Compass /></el-icon> 态势总览
                  </button>
                  <button type="button" :aria-pressed="stageView === 'map'" @click="stageView = 'map'">
                    <el-icon><MapLocation /></el-icon> 空间地图
                  </button>
                </div>
              </header>
              <div v-if="stageView === 'map'" class="viewer-map-filters" aria-label="空间地图筛选">
                <label class="viewer-filter-select">
                  <span>检测等级</span>
                  <select v-model="levelKey" @change="applyMapFilters">
                    <option :value="null">全部等级</option>
                    <option value="high">Ⅲ、Ⅳ级</option>
                    <option v-for="level in locationLevels" :key="level.key" :value="level.key">{{ level.label }}</option>
                  </select>
                </label>
                <div v-if="activeFilters.length" class="viewer-filter-chips">
                  <button v-for="filter in activeFilters" :key="filter.key" class="viewer-filter-chip" type="button"
                    :aria-label="'取消筛选 ' + filter.label" @click="clearMapFilter(filter.key)">{{ filter.label }} <span aria-hidden="true">×</span></button>
                </div>
                <button v-if="hasMapFilter" class="viewer-link viewer-filter-reset" type="button" @click="clearMapFilters">清空筛选</button>
              </div>
              <div v-show="stageView === 'orbit'" class="viewer-stage__orbit">
                <InspectionOrbit :items="orbitItems" :selected="orbitKey" :demo="demoMode"
                  :motion="motion && stageView === 'orbit'" @select="focusOrbit" />
              </div>
              <div v-show="stageView === 'map'" class="viewer-map-panel__body">
                <ScreenMap ref="map" :points="visiblePoints" :roads="visibleRoads" :routes="visibleRoutes" :selected-id="selectedPointId"
                  :loading="loading && !liveData.generatedAt && !demoMode"
                  :error="['detections', 'roads', 'routes'].every((key) => data.unavailable.includes(key))" @select="selectPoint" />
              </div>
              <div v-if="stageView === 'orbit'" class="viewer-stage__summary" :style="{ '--module-color': orbitMetric.color }">
                <span class="viewer-stage__symbol"><el-icon><component :is="orbitMetric.icon" /></el-icon></span>
                <strong>{{ orbitMetric.label }}</strong>
                <button v-if="orbitMetric.key === 'roads' || orbitMetric.key === 'detections'" type="button"
                  class="viewer-link viewer-stage__action" @click="stageView = 'map'">查看空间分布 <el-icon><ArrowRight /></el-icon></button>
                <RouterLink v-else class="viewer-link viewer-stage__action" :to="orbitMetric.to">
                  {{ orbitMetric.linkLabel }} <el-icon><ArrowRight /></el-icon>
                </RouterLink>
              </div>
              <div v-else class="viewer-stage__summary">
                <RouterLink v-if="roadKey && !demoMode" class="viewer-link" :to="{ path: '/detections', query: { road_id: roadKey } }">
                  查看该路段检测记录 <el-icon><ArrowRight /></el-icon>
                </RouterLink>
                <RouterLink class="viewer-link viewer-stage__action" to="/map">查看完整地图 <el-icon><ArrowRight /></el-icon></RouterLink>
              </div>
            </section>

            <section class="viewer-panel viewer-trend-panel" aria-labelledby="viewer-trend-title">
              <header class="viewer-panel__header">
                <div>
                  <h2 id="viewer-trend-title"><el-icon><DataAnalysis /></el-icon>巡检趋势</h2>
                  <span class="viewer-panel__caption">任务按创建日 · 病害按影像采集日 · 选择日期筛选地图</span>
                </div>
                <div class="viewer-segmented" role="group" aria-label="趋势时间范围">
                  <button v-for="range in [3, 7]" :key="range" type="button" :aria-pressed="trendDays === range" @click="setTrendDays(range)">近{{ range }}天</button>
                </div>
              </header>
              <div class="viewer-panel__body">
                <ScreenCharts variant="trend" :data="visibleTrend" :selected="trendKey"
                  :empty-text="chartEmpty('stats', '暂无趋势数据')" :finding-label="isSampled('detections') ? '病害（样本）' : '病害'"
                  @select="selectTrendDay" />
              </div>
            </section>
          </div>
          <div class="viewer-board__left">
            <section class="viewer-panel viewer-category-panel" aria-labelledby="viewer-category-title">
              <header class="viewer-panel__header">
                <div>
                  <h2 id="viewer-category-title"><el-icon><Aim /></el-icon>病害分析</h2>
                  <span class="viewer-panel__caption">{{ analysisCaption }}</span>
                </div>
                <div class="viewer-segmented" role="group" aria-label="病害分析图表">
                  <button type="button" :aria-pressed="analysisView === 'categories'" @click="analysisView = 'categories'">构成</button>
                  <button type="button" :aria-pressed="analysisView === 'roads'" @click="analysisView = 'roads'">路段排行</button>
                </div>
              </header>
              <div class="viewer-panel__body viewer-category-panel__body">
                <DiseaseRose v-if="analysisView === 'categories'" :data="data.categories" :selected="categoryKey"
                  :empty-text="chartEmpty('detections', '暂无病害记录')" @select="selectCategory" />
                <ul v-else-if="rankedRoads.length" class="viewer-road-ranking" aria-label="路段病害记录数">
                  <li v-for="road in rankedRoads" :key="road.key">
                    <button type="button" :aria-pressed="roadKey === road.key" class="viewer-road-row" @click="selectRoad(road.key)">
                      <span class="viewer-road-row__name" :title="road.label">{{ road.label }}</span>
                      <span class="viewer-road-row__count">{{ formatNumber(road.count) }} 条</span>
                      <span class="viewer-road-row__track" aria-hidden="true"><i :style="{ width: road.count / rankedRoads[0].count * 100 + '%' }" /></span>
                      <span class="viewer-road-row__high">Ⅲ–Ⅳ级 {{ formatNumber(road.highCount) }}</span>
                    </button>
                  </li>
                </ul>
                <div v-else class="viewer-empty">{{ chartEmpty('detections', '暂无关联路段的病害记录') }}</div>
              </div>
            </section>

            <section class="viewer-panel viewer-risk-panel" aria-labelledby="viewer-risk-title">
              <header class="viewer-panel__header">
                <div>
                  <h2 id="viewer-risk-title"><el-icon><Warning /></el-icon>危害等级</h2>
                  <span class="viewer-panel__caption">按最终评估结果统计</span>
                  <span v-if="data.metrics.highRisk != null && data.risks.length" class="viewer-risk__summary">高危 {{ formatNumber(data.metrics.highRisk) }} 处</span>
                </div>
                <RouterLink class="viewer-link" to="/assessments">详情 <el-icon><ArrowRight /></el-icon></RouterLink>
              </header>
              <div v-if="data.risks.length" class="viewer-risk-list">
                <div v-for="risk in data.risks" :key="risk.key" class="viewer-risk-row" :style="{ '--risk-color': risk.color }">
                  <span>{{ risk.label }}</span>
                  <div class="viewer-risk-row__track" aria-hidden="true"><i :style="{ width: risk.count / riskMax * 100 + '%' }" /></div>
                  <strong>{{ formatNumber(risk.count) }}</strong>
                </div>
              </div>
              <div v-else class="viewer-empty">{{ chartEmpty('stats', '暂无评估数据') }}</div>
            </section>
          </div>
          <div class="viewer-board__right">
            <section class="viewer-panel viewer-efficiency-panel" aria-labelledby="viewer-efficiency-title">
              <header class="viewer-panel__header">
                <div>
                  <h2 id="viewer-efficiency-title"><el-icon><DataAnalysis /></el-icon>巡检效能</h2>
                  <span class="viewer-panel__caption">{{ isSampled('tasks') ? '任务完成率按已加载任务统计' : '任务完成与工单闭环' }}</span>
                </div>
              </header>
              <div class="viewer-panel__body">
                <InspectionEfficiency :tasks="taskCountForRate" :completed="completedTasks"
                  :orders="data.metrics.orders" :closed="data.metrics.closedOrders" :motion="motion" />
              </div>
            </section>

            <section class="viewer-panel viewer-activity-panel" aria-labelledby="viewer-activity-title">
              <header class="viewer-panel__header">
                <div><h2 id="viewer-activity-title"><el-icon><Clock /></el-icon>巡检动态</h2></div>
                <RouterLink class="viewer-link" to="/report">巡检报告 <el-icon><ArrowRight /></el-icon></RouterLink>
              </header>
              <div class="viewer-activity-panel__body">
                <div class="viewer-segmented" role="group" aria-label="动态类型">
                  <button v-for="kind in activityTypes" :key="kind.key" type="button" :aria-pressed="activityKind === kind.key" @click="activityKind = kind.key">{{ kind.label }}</button>
                </div>
                <ul v-if="visibleActivity.length" class="viewer-activity-list">
                  <li v-for="item in visibleActivity" :key="item.kind + '-' + item.id">
                    <component :is="item.point ? 'button' : item.link ? RouterLink : 'div'"
                      class="viewer-event" :type="item.point ? 'button' : undefined" :to="item.point ? undefined : item.link"
                      @click="item.point && focusActivity(item.point)">
                      <span class="viewer-event__dot" :data-kind="item.kind" />
                      <span class="viewer-event__summary">
                        <strong :title="item.title">{{ item.title }}</strong>
                        <small v-if="item.detail" :title="item.detail">{{ item.detail }}</small>
                      </span>
                      <span class="viewer-event__meta">
                        <span v-if="item.status" class="viewer-event__state" :data-state="item.statusKey">{{ item.status }}</span>
                        <time :datetime="item.time">{{ formatEventTime(item.time) }}</time>
                      </span>
                    </component>
                  </li>
                </ul>
                <div v-else class="viewer-empty">{{ loading && !demoMode ? '正在读取巡检动态' : '暂无符合条件的动态' }}</div>
              </div>
            </section>

            <section class="viewer-panel viewer-task-panel" aria-labelledby="viewer-task-title">
              <header class="viewer-panel__header">
                <div>
                  <h2 id="viewer-task-title"><el-icon><Operation /></el-icon>任务状态</h2>
                  <span class="viewer-panel__caption">{{ coverage('tasks', '巡检任务执行进度') }}</span>
                </div>
                <RouterLink class="viewer-link" to="/tasks">任务列表 <el-icon><ArrowRight /></el-icon></RouterLink>
              </header>
              <div class="viewer-panel__body">
                <ScreenCharts variant="statuses" :data="data.statuses" :show-completion-rate="true" :empty-text="chartEmpty('tasks', '暂无巡检任务')" />
              </div>
            </section>
          </div>
        </div>
        <footer class="viewer-footer">
          <span><i />{{ demoMode ? '数据来源 · 演示样本' : '数据来源 · 巡检业务系统' }}</span>
          <span v-if="!demoMode">
            {{ liveData.generatedAt ? `数据时间 · ${formatSnapshotTime(liveData.generatedAt)}` : '等待汇总数据' }} · {{ autoRefresh ? '每 30 秒自动刷新' : '自动刷新已暂停' }}
          </span>
        </footer>
      </div>
    </DashboardStage>
  </main>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import {
  Aim, ArrowRight, Clock, Close, Compass, DataAnalysis, FullScreen,
  MapLocation, Operation, Picture, Refresh, Switch, Tickets, VideoPause, VideoPlay, Warning,
} from '@element-plus/icons-vue'
import { RouterLink } from 'vue-router'
import { useLiveClock } from '@/components/cockpit/useLiveClock'
import ScreenCharts from '@/views/dashboard/ScreenCharts.vue'
import ScreenMap3D from '@/views/dashboard/ScreenMap3D.vue'
import ScreenBackdrop from '@/views/dashboard/ScreenBackdrop.vue'
import HudDecor from '@/views/dashboard/HudDecor.vue'
import AnimatedMetric from '@/views/dashboard/AnimatedMetric.vue'
import DashboardStage from '@/views/dashboard/DashboardStage.vue'
import DiseaseRose from '@/views/dashboard/DiseaseRose.vue'
import InspectionEfficiency from '@/views/dashboard/InspectionEfficiency.vue'
import InspectionOrbit from '@/views/dashboard/InspectionOrbit.vue'
import { createDemoScreenData, emptyScreenData, loadScreenData } from '@/views/dashboard/screenData'

const metrics = [
  { key: 'roads', label: '在册路段', unit: '段', hint: '基础设施档案', icon: MapLocation, color: '#50ddfa' },
  { key: 'tasks', label: '巡检任务', unit: '项', hint: '累计巡检任务', icon: Operation, color: '#6eacff', to: '/tasks', linkLabel: '查看任务' },
  { key: 'images', label: '采集影像', unit: '张', hint: '累计入库影像', icon: Picture, color: '#a19aff', to: '/images', linkLabel: '查看影像' },
  { key: 'detections', label: '检出病害', unit: '处', hint: '累计检测记录', icon: Aim, color: '#ffbd73' },
  { key: 'closedOrders', label: '闭环工单', unit: '单', hint: '已完成处置', icon: Tickets, color: '#70e7b5', to: '/orders', linkLabel: '查看工单' },
  { key: 'highRisk', label: '高危病害', unit: '处', hint: 'Ⅲ+Ⅳ级汇总', icon: Warning, color: '#ff4d5e' },
]
const activityTypes = [
  { key: 'all', label: '全部' }, { key: 'detection', label: '病害' },
  { key: 'task', label: '任务' }, { key: 'order', label: '工单' },
]
const locationLevels = [
  { key: '1', label: 'Ⅰ级' }, { key: '2', label: 'Ⅱ级' },
  { key: '3', label: 'Ⅲ级' }, { key: '4', label: 'Ⅳ级' },
]
const sourceNames = { stats: '汇总统计', tasks: '任务', detections: '检测', orders: '工单', roads: '路段', routes: '航线' }
const autoRefreshInterval = 30000
const formatter = new Intl.NumberFormat('zh-CN')
const clockFormatter = new Intl.DateTimeFormat('zh-CN', {
  month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  hour12: false, timeZone: 'Asia/Shanghai',
})
const eventFormatter = new Intl.DateTimeFormat('zh-CN', {
  month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Shanghai',
})

const screen = ref(null)
const map = ref(null)
const expanded = ref(false)
const liveData = shallowRef(emptyScreenData())
const demoData = shallowRef(null)
const data = computed(() => demoData.value || liveData.value)
const demoMode = computed(() => demoData.value !== null)
const loading = ref(true)
const autoRefresh = ref(true)
const motion = ref(true)
const stageView = ref('orbit')
const orbitKey = ref('roads')
const analysisView = ref('categories')
const categoryKey = ref(null)
const roadKey = ref(null)
const levelKey = ref(null)
const selectedPointId = ref(null)
const activityKind = ref('all')
const trendDays = ref(7)
const trendKey = ref(null)
const mapFilters = { category: categoryKey, road: roadKey, level: levelKey, day: trendKey }
const now = useLiveClock()
let poller
let pending = false
let disposed = false
let requestedAt = 0
let previousActivityKind = null

const clockText = computed(() => clockFormatter.format(now.value))
const orbitItems = computed(() => metrics.map((metric) => ({ ...metric, value: data.value.metrics[metric.key] })))
const orbitMetric = computed(() => orbitItems.value.find((metric) => metric.key === orbitKey.value) || orbitItems.value[0])
const failedSources = computed(() => liveData.value.unavailable.map((key) => sourceNames[key] || key).join('、'))
const connectionTone = computed(() => {
  if (demoMode.value) return 'is-demo'
  if (liveData.value.unavailable.length) return 'is-warning'
  return liveData.value.generatedAt ? 'is-online' : ''
})
const connectionText = computed(() => {
  if (demoMode.value) return '演示模式'
  if (loading.value) return '正在同步'
  if (liveData.value.unavailable.length) return '数据同步异常'
  return '业务数据'
})
const visibleTrend = computed(() => data.value.trend.slice(-trendDays.value))
const rankedRoads = computed(() => data.value.roadRanking.slice(0, 6))
const analysisCaption = computed(() => coverage('detections', analysisView.value === 'roads' ? '按关联路段的病害记录排序' : '选择类别筛选空间地图'))
const completedTasks = computed(() => data.value.statuses.find((item) => item.key === 'completed')?.count ?? null)
const taskCountForRate = computed(() => data.value.statuses.length ? data.value.sampled.tasks : null)
const hasMapFilter = computed(() => Object.values(mapFilters).some((filter) => filter.value !== null))
watch(hasMapFilter, (active) => {
  if (active) {
    previousActivityKind = activityKind.value
    activityKind.value = 'detection'
  } else {
    if (activityKind.value === 'detection' && previousActivityKind) activityKind.value = previousActivityKind
    previousActivityKind = null
  }
})
const activeFilters = computed(() => [
  { key: 'category', label: data.value.categories.find((item) => item.key === categoryKey.value)?.label },
  { key: 'road', label: data.value.roadRanking.find((item) => item.key === roadKey.value)?.label },
  { key: 'level', label: levelKey.value === 'high' ? 'Ⅲ、Ⅳ级' : locationLevels.find((item) => item.key === levelKey.value)?.label },
  { key: 'day', label: trendKey.value?.slice(5) },
].filter((filter) => filter.label))
const pointsById = computed(() => new Map(data.value.points.map((point) => [point.id, point])))
const visibleActivity = computed(() => data.value.activity
  .filter((item) => activityKind.value === 'all' || item.kind === activityKind.value)
  .filter((item) => item.kind !== 'detection' || matchesMapFilters(item))
  .slice(0, 7)
  .map((item) => ({ ...item, point: pointsById.value.get(item.pointId), link: demoMode.value ? undefined : item.to || undefined })))
const visiblePoints = computed(() => data.value.points.filter(matchesMapFilters))
const visibleRoads = computed(() => roadKey.value ? data.value.roads.filter((road) => String(road.id) === roadKey.value) : data.value.roads)
const visibleRoutes = computed(() => roadKey.value ? data.value.routes.filter((route) => String(route.road_id) === roadKey.value) : data.value.routes)
const selectedPoint = computed(() => visiblePoints.value.find((point) => point.id === selectedPointId.value))
const riskMax = computed(() => Math.max(1, ...data.value.risks.map((item) => item.count)))
const mapCaption = computed(() => {
  if (data.value.unavailable.includes('detections')) return '检测数据暂不可用'
  if (loading.value && !liveData.value.generatedAt && !demoMode.value) return '正在加载空间数据'
  return [
    `${formatNumber(visiblePoints.value.length)} 个定位点`,
    ['detections', 'roads', 'routes'].some(isSampled) ? '部分记录' : '',
  ].filter(Boolean).join(' · ')
})

function openReportScreen() {
  window.open('/viewer-screen.html', '_blank', 'noopener,noreferrer')
}

function formatNumber(value) {
  return Number.isFinite(value) ? formatter.format(value) : '—'
}

function formatSnapshotTime(value) {
  return String(value).replace('T', ' ').slice(0, 19)
}

function formatEventTime(value) {
  if (!value) return '—'
  const text = String(value)
  if (!/(Z|[+-]\d{2}:?\d{2})$/.test(text)) return formatSnapshotTime(text).slice(5, 16).replace('-', '/')
  const parsed = new Date(text)
  return Number.isNaN(parsed.getTime()) ? '—' : eventFormatter.format(parsed)
}

function isSampled(key) {
  const total = data.value.totals[key]
  return Number.isFinite(total) && data.value.sampled[key] < total
}

function coverage(key, hint) {
  if (data.value.unavailable.includes(key)) return '数据暂不可用'
  if (isSampled(key)) return `样本 ${formatNumber(data.value.sampled[key])} / ${formatNumber(data.value.totals[key])} 条`
  return hint
}

function chartEmpty(source, message) {
  if (data.value.unavailable.includes(source)) return '数据暂不可用'
  return loading.value && !demoMode.value ? '正在加载' : message
}

function selectPoint(point) {
  selectedPointId.value = point?.id ?? null
}

function selectCategory(key) {
  categoryKey.value = key
  applyMapFilters()
}

function selectRoad(key) {
  roadKey.value = roadKey.value === key ? null : key
  map.value?.resetView()
  applyMapFilters()
}

function selectTrendDay(key) {
  trendKey.value = key
  applyMapFilters()
}

function matchesMapFilters(item) {
  const level = Number(item.level)
  const matchesLevel = levelKey.value === 'high' ? level === 3 || level === 4 : !levelKey.value || String(level) === levelKey.value
  return matchesLevel
    && (!categoryKey.value || item.category === categoryKey.value)
    && (!roadKey.value || item.roadId === roadKey.value)
    && (!trendKey.value || item.time?.slice(0, 10) === trendKey.value)
}

function applyMapFilters() {
  if (hasMapFilter.value) revealMap()
  if (!selectedPoint.value) selectPoint(null)
}

function clearMapFilter(key) {
  mapFilters[key].value = null
  if (key === 'road') map.value?.resetView()
  applyMapFilters()
}

function clearMapFilters() {
  if (roadKey.value) map.value?.resetView()
  Object.values(mapFilters).forEach((filter) => { filter.value = null })
}

function focusOrbit(key) {
  orbitKey.value = key
  stageView.value = 'orbit'
}

async function revealMap() {
  stageView.value = 'map'
  await nextTick()
  if (!expanded.value) screen.value?.querySelector('.viewer-map-panel')?.scrollIntoView?.({ block: 'nearest' })
}

async function focusActivity(point) {
  selectPoint(point)
  await revealMap()
  map.value?.focusPoint(point.id)
}

function setTrendDays(days) {
  trendDays.value = days
  if (!visibleTrend.value.some((item) => item.key === trendKey.value)) trendKey.value = null
}

function toggleDemo() {
  demoData.value = demoMode.value ? null : createDemoScreenData()
  clearMapFilters()
  selectPoint(null)
  activityKind.value = 'all'
  scheduleRefresh()
}

async function refresh() {
  if (pending || disposed || demoMode.value) return
  pending = true
  loading.value = true
  requestedAt = Date.now()
  try {
    const snapshot = await loadScreenData()
    if (disposed) return
    liveData.value = snapshot
    if (!demoMode.value) {
      if (!snapshot.unavailable.includes('detections')) {
        if (!snapshot.categories.some((item) => item.key === categoryKey.value)) categoryKey.value = null
        if (!snapshot.roadRanking.some((item) => item.key === roadKey.value)) roadKey.value = null
      }
      if (!visibleTrend.value.some((item) => item.key === trendKey.value)) trendKey.value = null
      if (!selectedPoint.value) selectPoint(null)
    }
  } catch {
    if (!disposed) liveData.value = { ...emptyScreenData(), unavailable: Object.keys(sourceNames) }
  } finally {
    pending = false
    if (!disposed) loading.value = false
    scheduleRefresh()
  }
}

function scheduleRefresh() {
  window.clearTimeout(poller)
  if (autoRefresh.value && !pending && !disposed && !demoMode.value && !document.hidden) {
    poller = window.setTimeout(refresh, Math.max(0, autoRefreshInterval - (Date.now() - requestedAt)))
  }
}

function toggleAutoRefresh() {
  autoRefresh.value = !autoRefresh.value
  scheduleRefresh()
}

function syncFullscreen() {
  expanded.value = document.fullscreenElement === screen.value
}

async function toggleFullscreen() {
  if (expanded.value) {
    if (document.fullscreenElement === screen.value) await document.exitFullscreen()
    expanded.value = false
    return
  }
  try {
    await screen.value?.requestFullscreen?.()
  } catch {
    // The expanded view also works when the browser blocks native fullscreen.
  }
  expanded.value = true
}

function closeExpandedView(event) {
  if (event.key === 'Escape' && !document.fullscreenElement) expanded.value = false
}

onMounted(() => {
  refresh()
  document.addEventListener('visibilitychange', scheduleRefresh)
  document.addEventListener('fullscreenchange', syncFullscreen)
  document.addEventListener('keydown', closeExpandedView)
})

onBeforeUnmount(() => {
  disposed = true
  window.clearTimeout(poller)
  document.removeEventListener('visibilitychange', scheduleRefresh)
  document.removeEventListener('fullscreenchange', syncFullscreen)
  document.removeEventListener('keydown', closeExpandedView)
})
</script>

<style src="../dashboard/screenTokens.css"></style>
<style scoped src="../dashboard/viewerScreen.css"></style>
