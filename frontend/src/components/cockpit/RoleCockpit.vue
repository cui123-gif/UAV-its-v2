<template>
  <div class="cockpit-page">
    <div class="cockpit-heading">
      <div>
        <span>{{ config.eyebrow }}</span>
        <h1>{{ config.title }}</h1>
        <p>{{ stats.role_desc || '基于真实巡检业务数据的角色工作台' }}</p>
      </div>
      <div class="cockpit-heading__status">
        <span><i :class="healthState" />{{ healthText }}</span>
        <b>{{ clockText }}</b>
      </div>
    </div>

    <div class="quick-actions">
      <button v-for="action in config.actions" :key="action.path" @click="$router.push(action.path)">
        <el-icon><component :is="action.icon" /></el-icon><span>{{ action.label }}</span><b>↗</b>
      </button>
    </div>

    <div class="cockpit-metrics">
      <button v-if="statsError" class="cockpit-error cockpit-error--wide" @click="load">统计数据加载失败，点击重试</button>
      <MetricCard v-for="(item, index) in stats.cards.slice(0, 6)" :key="item.label"
                  :label="item.label" :value="item.value" :hint="item.hint"
                  :tone="item.type" :icon="metricIcons[index % metricIcons.length]" />
      <div v-if="!loading && !statsError && !stats.cards.length" class="cockpit-empty cockpit-empty--wide">暂无业务统计，录入真实任务后将在这里显示</div>
    </div>

    <div class="cockpit-grid">
      <div class="cockpit-column cockpit-column--left">
        <TechPanel title="巡检任务态势">
          <TrendChart :labels="trend.labels" :series="trend.values" />
        </TechPanel>
        <TechPanel :title="stats.tables[0]?.title || '业务数据'" compact>
          <div v-if="stats.tables[0]?.rows?.length" class="mini-table">
            <div v-for="row in stats.tables[0].rows.slice(0, 6)" :key="row.id || JSON.stringify(row)">
              <b>{{ row.name || row.title || row.code || row.role || `记录 ${row.id}` }}</b>
              <span>{{ row.status || row.count || row.progress || row.level || '-' }}</span>
            </div>
          </div>
          <div v-else class="cockpit-empty">{{ stats.tables[0]?.empty_text || '暂无业务数据' }}</div>
        </TechPanel>
      </div>

      <div class="cockpit-center">
        <AerialInspectionScene v-model:playing="playing" v-model:show-detections="showDetections"
          scene-mode="demo" :telemetry="telemetry" :route-points="routePoints" :detections="demoDetections"
          @select-detection="selected = $event" @open-inspection="$router.push(chain[0].path)" />
        <div class="scene-caption">
          <span>场景演示（非实时图传）</span><span>航线进度 {{ routeProgress }}%</span>
          <b v-if="selected">目标：{{ selected.label }} · 置信度 {{ Math.round(selected.confidence * 100) }}%</b>
        </div>
        <div class="cockpit-chain" aria-label="智能巡检处理链">
          <template v-for="(step, i) in chain" :key="step.path">
            <i v-if="i">→</i>
            <button type="button" @click="$router.push(step.path)"><b>{{ step.label }}</b><span>{{ step.description }}</span></button>
          </template>
        </div>
      </div>

      <div class="cockpit-column cockpit-column--right">
        <TechPanel title="我的实时待办">
          <button v-if="todosError" class="cockpit-error" @click="load">待办加载失败，点击重试</button>
          <div v-if="todos.length" class="todo-stream">
            <button v-for="item in todos.slice(0, 6)" :key="item.type + item.title" @click="$router.push(item.link || '/home')">
              <i :class="item.type?.includes('urgent') || item.type?.includes('overdue') ? 'danger' : ''" />
              <span><b>{{ item.title }}</b><small>{{ item.hint || '点击进入业务页面' }}</small></span><strong>{{ item.count || 1 }}</strong>
            </button>
          </div>
          <div v-else-if="!todosError" class="cockpit-empty">当前没有待办事项</div>
        </TechPanel>
        <TechPanel title="风险等级分布">
          <button v-if="statsError" class="cockpit-error" @click="load">风险数据暂不可用</button>
          <div v-else class="risk-rings">
            <div v-for="(item, index) in riskItems" :key="item.label" :class="`risk-${index + 1}`">
              <b>{{ item.value }}</b><span>{{ item.label }}</span>
            </div>
          </div>
          <p v-if="!statsError" class="data-note">数据源：当前数据库真实记录 · {{ generatedText }}</p>
        </TechPanel>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { DataLine, Film, Picture, Tickets, Warning } from '@element-plus/icons-vue'
import request from '@/api/request'
import { ROLE_COCKPIT } from '@/config/roleCockpit'
import MetricCard from './MetricCard.vue'
import TechPanel from './TechPanel.vue'
import TrendChart from './TrendChart.vue'
import AerialInspectionScene from './AerialInspectionScene.vue'
import { useLiveClock } from './useLiveClock'

const props = defineProps({ role: { type: String, required: true } })
const config = computed(() => ROLE_COCKPIT[props.role] || ROLE_COCKPIT.viewer)
const chain = computed(() => {
  const step = (path, label, description) => ({ path, label, description })
  if (props.role === 'reviewer') return [
    step('/review','接收与复核','确认或修正病害'),
    step('/review-submissions','复核记录','退回与交接追踪'),
    step('/maintenance-manuals','递交养护清单','生成、审阅与递交')]
  if (props.role === 'admin') return [
    step('/system/models','模型管理','模型版本'),
    step('/system/users','权限管理','岗位与权限'),
    step('/system/logs','审计记录','业务操作留痕')]
  return [step('/tasks','巡检任务','任务与采集'),
    step('/video-inspections','智能检测','视频与关键帧'),
    step('/detections','提交复核','检查与移交'),
    step('/review-submissions','提交记录','跟踪进度')]
})
const stats = reactive({ cards: [], tables: [], trends: [], distributions: [], role_desc: '', generated_at: '' })
const todos = ref([]); const loading = ref(true); const health = ref('checking')
const statsError = ref(false); const todosError = ref(false)
const playing = ref(true); const showDetections = ref(true); const selected = ref(null)
const now = useLiveClock(); let poller
const metricIcons = [DataLine, Film, Picture, Warning, Tickets]
const telemetry = { altitude: 86, speed: 12.4, battery: 78, heading: 126 }
const routePoints = [{ x: .12, y: .82 }, { x: .48, y: .54 }, { x: .74, y: .18 }]
const demoDetections = [
  { id: 1, x: .27, y: .54, w: .16, h: .10, label: '路面损坏', confidence: .91 },
  { id: 2, x: .57, y: .34, w: .13, h: .09, label: '疑似落石', confidence: .86 },
  { id: 3, x: .68, y: .62, w: .14, h: .11, label: '边坡异常', confidence: .79 },
]
const clockText = computed(() => new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'medium', hour12: false }).format(now.value))
const healthState = computed(() => health.value === 'online' ? 'online' : health.value === 'offline' ? 'offline' : '')
const healthText = computed(() => health.value === 'online' ? '系统在线' : health.value === 'offline' ? '状态未知' : '正在检查')
const generatedText = computed(() => stats.generated_at ? `更新于 ${stats.generated_at}` : '等待数据')
const trend = computed(() => stats.trends[0] || { labels: [], values: [] })
const routeProgress = computed(() => {
  const cards = stats.cards || []
  const progressCard = cards.find((c) => typeof c.value === 'number' && c.label?.includes('进度'))
  if (progressCard) return Math.round(progressCard.value)
  const tables = stats.tables || []
  for (const t of tables) {
    if (t.rows && t.rows.length) {
      const done = t.rows.filter((r) => r.status === 'completed').length
      if (t.rows.length) return Math.round((done / t.rows.length) * 100)
    }
  }
  return 0
})
const riskItems = computed(() => {
  const dist = stats.distributions.find((item) => item.key === 'risk_levels')?.items || []
  return dist.length ? dist : ['Ⅰ级', 'Ⅱ级', 'Ⅲ级', 'Ⅳ级'].map((label) => ({ label, value: 0 }))
})

async function load() {
  loading.value = true
  const [statResult, todoResult, healthResult] = await Promise.allSettled([
    request.get('/dashboard/stats'), request.get('/dashboard/todos'), request.get('/health'),
  ])
  statsError.value = statResult.status === 'rejected'
  todosError.value = todoResult.status === 'rejected'
  if (statResult.status === 'fulfilled') Object.assign(stats, { trends: [], distributions: [], ...statResult.value })
  if (todoResult.status === 'fulfilled') todos.value = todoResult.value.items || []
  health.value = healthResult.status === 'fulfilled' && healthResult.value.ok ? 'online' : 'offline'
  loading.value = false
}
function onVisibility() { if (!document.hidden) load() }
function openAssistant() { window.dispatchEvent(new CustomEvent('uavits:assistant-open')) }
onMounted(() => { load(); poller = window.setInterval(() => { if (!document.hidden) load() }, 60000); document.addEventListener('visibilitychange', onVisibility) })
onBeforeUnmount(() => { window.clearInterval(poller); document.removeEventListener('visibilitychange', onVisibility) })
</script>
