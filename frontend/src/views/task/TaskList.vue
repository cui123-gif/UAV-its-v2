<template>
  <div class="business-page">
    <header class="business-hero task-hero">
      <svg class="task-hero__waves" viewBox="0 0 1200 200" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <linearGradient id="taskWaveA" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stop-color="#25d9ff" stop-opacity="0" />
            <stop offset="0.42" stop-color="#25d9ff" stop-opacity="0.95" />
            <stop offset="1" stop-color="#5b8cff" stop-opacity="0" />
          </linearGradient>
          <linearGradient id="taskWaveB" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stop-color="#5b8cff" stop-opacity="0" />
            <stop offset="0.5" stop-color="#66e9ff" stop-opacity="0.8" />
            <stop offset="1" stop-color="#25d9ff" stop-opacity="0" />
          </linearGradient>
        </defs>
        <path class="task-hero__wave task-hero__wave--a" d="M-20 152 C 150 82 296 206 470 142 S 760 40 960 112 S 1130 96 1220 66" />
        <path class="task-hero__wave task-hero__wave--b" d="M-20 116 C 178 190 330 58 520 116 S 800 198 990 120 S 1120 80 1220 126" />
        <path class="task-hero__wave task-hero__wave--c" d="M-20 186 C 230 108 420 214 640 158 S 930 84 1220 142" />
      </svg>
      <span class="task-hero__glow" aria-hidden="true" />
      <div>
        <span class="business-hero__eyebrow">UAV-ITS / MISSION CONTROL</span>
        <h1>巡检任务管理</h1>
        <p>规划飞行任务、追踪执行进度，形成影像采集与病害识别的完整链路。</p>
      </div>
      <div class="business-hero__count"><strong>{{ stats.total }}</strong><span>巡检任务</span></div>
    </header>

    <div class="business-stats task-stats">
      <div class="task-stat task-stat--total">
        <i class="task-stat__dot" aria-hidden="true" />
        <i class="task-stat__beam" aria-hidden="true" />
        <span>任务总数</span><strong>{{ stats.total }}</strong><small>当前筛选范围</small>
      </div>
      <div class="task-stat task-stat--running">
        <i class="task-stat__dot" aria-hidden="true" />
        <i class="task-stat__beam" aria-hidden="true" />
        <span>执行中</span><strong>{{ stats.running }}</strong><small>正在巡检</small>
      </div>
      <div class="task-stat task-stat--done">
        <i class="task-stat__dot" aria-hidden="true" />
        <i class="task-stat__beam" aria-hidden="true" />
        <span>已完成</span><strong>{{ stats.completed }}</strong><small>待归档与复核</small>
      </div>
      <div class="task-stat task-stat--warn">
        <i class="task-stat__dot" aria-hidden="true" />
        <i class="task-stat__beam" aria-hidden="true" />
        <span>异常 / 暂停</span><strong>{{ stats.attention }}</strong><small>需关注的任务</small>
      </div>
    </div>

    <section class="business-panel">
      <div class="business-panel__heading">
        <div><h2>任务列表</h2><p>按状态查看任务，并在操作列推进流程</p></div>
      </div>
      <div v-if="loadError" class="crud-error">任务加载失败 <el-button link type="primary" @click="load">重试</el-button></div>
      <div class="toolbar business-toolbar">
        <el-select v-model="status" clearable placeholder="状态筛选" style="width:140px" @change="reloadFirstPage">
          <el-option v-for="s in STATUS" :key="s.value" :label="s.label" :value="s.value" />
        </el-select>
        <el-button v-if="canWrite" type="primary" :icon="Plus" @click="openForm()">新建任务</el-button>
        <el-button :icon="Refresh" @click="load">刷新</el-button>
      </div>

      <el-table :data="rows" v-loading="loading" class="business-table task-table">
        <el-table-column label="任务" min-width="220">
          <template #default="{ row }">
            <div class="task-code">{{ row.code || '—' }}</div>
            <div class="task-name">{{ row.name || '未命名任务' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="路段 / 航线" min-width="190">
          <template #default="{ row }">
            <div class="task-ref"><span>路段</span><b>{{ roadName(row) }}</b></div>
            <div class="task-ref"><span>航线</span><b>{{ routeName(row) }}</b></div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <span class="task-status" :class="statusMeta(row.status).cls">{{ statusMeta(row.status).label }}</span>
          </template>
        </el-table-column>
        <el-table-column label="闭环" width="120">
          <template #default="{ row }">
            <span v-if="row.order_count > 0" class="task-loop" :class="row.closed_loop ? 'is-closed' : 'is-open'"
                  :title="row.closed_loop ? '关联工单均已关闭或驳回' : `仍有 ${row.open_order_count ?? 0} 张工单未闭环`">
              {{ row.closed_loop ? '已闭环' : `未闭环 ${row.open_order_count ?? 0}` }}
            </span>
            <span v-else class="task-loop is-none" title="尚未建单">无工单</span>
          </template>
        </el-table-column>
        <el-table-column label="进度" width="160">
          <template #default="{ row }">
            <div class="task-progress">
              <div class="task-progress__track"><span :style="{ width: pct(row) + '%' }"></span></div>
              <b>{{ pct(row) }}%</b>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="影像数" width="90">
          <template #default="{ row }">
            <span class="task-images">{{ row.image_count == null ? '—' : row.image_count }}<small v-if="row.image_count != null"> 张</small></span>
          </template>
        </el-table-column>
        <el-table-column label="计划执行" min-width="185">
          <template #default="{ row }">
            <div class="task-plan"><span>计划</span><b>{{ row.planned_date || '—' }}</b></div>
            <div class="task-plan"><span>实执</span><b>{{ execRange(row) }}</b></div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <div class="task-actions">
              <el-button link type="primary" @click="$router.push(`/tasks/${row.id}`)">详情</el-button>
              <template v-if="canWrite">
                <el-button v-for="a in actionsOf(row.status)" :key="a" link
                           :type="ACTION_TONE[a] || 'primary'"
                           @click="onAction(row, a)">{{ ACTION_LABEL[a] }}</el-button>
              </template>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <div class="business-empty">
            <span>◇</span>
            <b>暂无巡检任务</b>
            <p>新建任务并关联路段、航线与无人机后，即可开始执行巡检</p>
            <el-button v-if="canWrite" type="primary" plain @click="openForm()">新建任务</el-button>
          </div>
        </template>
      </el-table>
      <div class="business-panel__footer">
        显示 {{ rows.length }} 条任务 · 共 {{ total }} 条
        <span>状态由实际工作流更新</span>
        <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="total"
                       :page-sizes="PAGE_SIZE_OPTIONS" layout="sizes, prev, pager, next"
                       @current-change="load" @size-change="reloadFirstPage" />
      </div>
    </section>

    <el-dialog v-model="visible" title="新建巡检任务" :width="dialogWidth">
      <el-form :model="form" label-width="100px" :rules="formRules" ref="formRef">
        <el-form-item label="任务名称" prop="name" required><el-input v-model="form.name" placeholder="请输入任务名称" /></el-form-item>
        <el-form-item label="巡检路段" prop="road_id">
          <el-select v-model="form.road_id" clearable placeholder="选择路段" style="width:100%">
            <el-option v-for="r in roads" :key="r.id" :label="r.name" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="航线" prop="route_id">
          <el-select v-model="form.route_id" clearable placeholder="选择航线" style="width:100%">
            <el-option v-for="r in routes" :key="r.id" :label="r.name" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="无人机" prop="device_id">
          <el-select v-model="form.device_id" clearable placeholder="选择无人机" style="width:100%">
            <el-option v-for="d in devices" :key="d.id" :label="d.name" :value="d.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="计划日期" prop="planned_date"><el-date-picker v-model="form.planned_date" value-format="YYYY-MM-DD" placeholder="选择日期" style="width:100%" /></el-form-item>
        <el-form-item label="说明"><el-input v-model="form.description" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="submit">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { devicesApi, roadsApi, routesApi, tasksApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
import { DEFAULT_PAGE_SIZE, PAGE_SIZE_OPTIONS, normalizeListResponse } from '@/utils/pagination'

const auth = useAuthStore()
const STATUS = [
  { value: 'pending', label: '待执行', type: 'info' },
  { value: 'running', label: '执行中', type: 'primary' },
  { value: 'paused', label: '暂停(断点)', type: 'warning' },
  { value: 'completed', label: '已完成', type: 'success' },
  { value: 'aborted', label: '异常终止', type: 'danger' },
  { value: 'cancelled', label: '已取消', type: 'info' },
]
const ACTION_LABEL = { start: '开始', pause: '暂停', resume: '续飞', complete: '完成', abort: '终止', cancel: '取消' }
const ACTION_TONE = { start: 'success', pause: 'warning', resume: 'success', complete: 'success', abort: 'danger', cancel: 'info' }
const ALLOWED = {
  pending: ['start', 'cancel'], running: ['pause', 'complete', 'abort'],
  paused: ['resume', 'cancel'], completed: [], aborted: [], cancelled: [],
}
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(DEFAULT_PAGE_SIZE)
const loading = ref(false)
const loadError = ref(false)
const status = ref('')
const visible = ref(false)
const roads = ref([]); const routes = ref([]); const devices = ref([])
const form = reactive({ name: '', road_id: null, route_id: null, device_id: null, planned_date: '', description: '' })
const formRef = ref(null)
const formRules = {
  name: [{ required: true, message: '请填写任务名称', trigger: 'blur' }],
  road_id: [{ required: true, message: '请选择巡检路段', trigger: 'change' }],
  device_id: [{ required: true, message: '请选择无人机', trigger: 'change' }],
}
const dialogWidth = computed(() => 'min(520px, 94vw)')

const canWrite = computed(() => auth.can('task:write'))

const roadMap = computed(() => {
  const map = new Map()
  roads.value.forEach((r) => { if (r.id != null) map.set(r.id, r.name) })
  return map
})
const routeMap = computed(() => {
  const map = new Map()
  routes.value.forEach((r) => { if (r.id != null) map.set(r.id, r.name) })
  return map
})

const stats = computed(() => {
  const list = rows.value
  return {
    total: total.value,
    running: list.filter((r) => r.status === 'running').length,
    completed: list.filter((r) => r.status === 'completed').length,
    attention: list.filter((r) => r.status === 'paused' || r.status === 'aborted').length,
  }
})

const actionsOf = (s) => ALLOWED[s] || []

function statusMeta(value) {
  const found = STATUS.find((s) => s.value === value)
  return { label: found ? found.label : (value || '未知'), cls: `is-${found ? value : 'unknown'}` }
}

function roadName(row) {
  if (row.road_id == null) return '—'
  return roadMap.value.get(row.road_id) || '—'
}

function routeName(row) {
  if (row.route_id == null) return '—'
  return routeMap.value.get(row.route_id) || '—'
}

function pct(row) {
  const value = Number(row.progress_percent)
  if (!Number.isFinite(value)) return 0
  return Math.min(100, Math.max(0, Math.round(value)))
}

function shortTime(value) {
  if (!value) return ''
  const text = String(value).replace('T', ' ')
  return text.length >= 16 ? text.slice(5, 16) : text
}

function execRange(row) {
  if (!row.started_at) return '—'
  const start = shortTime(row.started_at)
  return row.ended_at ? `${start} → ${shortTime(row.ended_at)}` : `${start} 起`
}

async function load() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize.value }
    if (status.value) params.status = status.value
    const result = normalizeListResponse(await tasksApi.list(params))
    rows.value = result.items
    total.value = result.total
    if (result.paginated && result.pages > 0 && page.value > result.pages) {
      page.value = result.pages
      loading.value = false
      return load()
    }
    loadError.value = false
  } catch {
    loadError.value = true
    rows.value = []
    total.value = 0
  } finally { loading.value = false }
}

function reloadFirstPage() {
  page.value = 1
  load()
}

function openForm() {
  Object.assign(form, { name: '', road_id: null, route_id: null, device_id: null, planned_date: '', description: '' })
  visible.value = true
}

async function submit() {
  if (!formRef.value) return
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  try {
    await tasksApi.create({ ...form, name: form.name.trim() })
    ElMessage.success('任务已创建')
    visible.value = false
    await load()
  } catch { /* 请求层展示具体错误，保留表单供修改 */ }
}

async function onAction(row, action) {
  let reason, checkpoint_waypoint, progress_percent
  if (action === 'abort' || action === 'cancel') {
    const { value } = await ElMessageBox.prompt(
      action === 'abort' ? '请填写异常终止原因' : '请填写取消原因', '二次确认',
      { inputPattern: /\S+/, inputErrorMessage: '原因不能为空' }).catch(() => ({ value: null }))
    if (!value) return
    reason = value
  }
  if (action === 'pause') {
    const { value } = await ElMessageBox.prompt('记录断点航点序号（用于断点续飞）', '暂停',
      { inputValue: String(row.checkpoint_waypoint ?? 0), inputPattern: /^\d+$/, inputErrorMessage: '请输入数字' }
    ).catch(() => ({ value: null }))
    if (value === null) return
    checkpoint_waypoint = Number(value)
    progress_percent = row.progress_percent
  }
  try {
    await tasksApi.transition(row.id, { action, reason, checkpoint_waypoint, progress_percent })
    ElMessage.success(`已执行：${ACTION_LABEL[action]}`)
    load()
  } catch { /* 统一提示 */ }
}

onMounted(async () => {
  await load()
  const results = await Promise.allSettled([roadsApi.list(), routesApi.list(), devicesApi.list()])
  roads.value = results[0].status === 'fulfilled' ? normalizeListResponse(results[0].value).items : []
  routes.value = results[1].status === 'fulfilled' ? normalizeListResponse(results[1].value).items : []
  devices.value = results[2].status === 'fulfilled' ? normalizeListResponse(results[2].value).items : []
})
</script>

<style scoped>
/* ---------- Hero：动态曲线科技背景 ---------- */
.task-hero {
  background:
    radial-gradient(circle at 86% 10%, rgba(37, 217, 255, 0.2), transparent 44%),
    linear-gradient(118deg, #0a2237 0%, #0b2b44 46%, #07192b 100%);
}
.task-hero::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(37, 217, 255, 0.07) 1px, transparent 1px),
    linear-gradient(90deg, rgba(37, 217, 255, 0.07) 1px, transparent 1px);
  background-size: 48px 48px;
  -webkit-mask-image: linear-gradient(to right, rgba(0, 0, 0, 0.8), transparent 76%);
  mask-image: linear-gradient(to right, rgba(0, 0, 0, 0.8), transparent 76%);
  animation: task-grid-drift 20s linear infinite;
  pointer-events: none;
}
.task-hero::after { border-color: rgba(49, 122, 153, 0.18); }
.task-hero__waves {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
.task-hero__wave {
  fill: none;
  stroke-width: 1.5;
  stroke-linecap: round;
  stroke-dasharray: 280 1900;
  animation: task-wave-flow 10s linear infinite;
}
.task-hero__wave--a { stroke: url(#taskWaveA); animation-duration: 9s; }
.task-hero__wave--b { stroke: url(#taskWaveB); animation-duration: 13s; animation-delay: -4s; opacity: 0.8; }
.task-hero__wave--c { stroke: url(#taskWaveA); animation-duration: 16s; animation-delay: -8s; opacity: 0.45; }
.task-hero__glow {
  position: absolute;
  top: -160px;
  right: -50px;
  width: 420px;
  height: 420px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(37, 217, 255, 0.28), rgba(37, 217, 255, 0) 62%);
  filter: blur(2px);
  animation: task-glow-drift 11s ease-in-out infinite alternate;
  pointer-events: none;
}
.task-hero > div { position: relative; z-index: 2; }
@keyframes task-wave-flow {
  from { stroke-dashoffset: 2180; }
  to { stroke-dashoffset: 0; }
}
@keyframes task-grid-drift {
  from { background-position: 0 0, 0 0; }
  to { background-position: 48px 0, 0 48px; }
}
@keyframes task-glow-drift {
  from { transform: translate3d(0, 0, 0) scale(0.92); opacity: 0.55; }
  to { transform: translate3d(-48px, 26px, 0) scale(1.08); opacity: 0.95; }
}

/* ---------- 指标气泡：流光 / 呼吸 / 悬停 ---------- */
.task-stats { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.task-stats > .task-stat {
  position: relative;
  overflow: hidden;
  border-radius: 12px;
  transition: transform 0.3s ease, border-color 0.3s ease, box-shadow 0.3s ease;
}
.task-stat::before {
  content: '';
  position: absolute;
  inset: 0;
  background: radial-gradient(circle at 100% 0, var(--tone-glow), transparent 64%);
  pointer-events: none;
}
.task-stat::after {
  content: '';
  position: absolute;
  left: 0;
  top: 16%;
  bottom: 16%;
  width: 2px;
  border-radius: 2px;
  background: linear-gradient(180deg, transparent, var(--tone), transparent);
  box-shadow: 0 0 12px var(--tone);
  animation: task-edge-breathe 3.6s ease-in-out infinite;
}
.task-stat--total { --tone: #25d9ff; --tone-glow: rgba(37, 217, 255, 0.18); }
.task-stat--running { --tone: #3f9dff; --tone-glow: rgba(63, 157, 255, 0.18); }
.task-stat--done { --tone: #2ee6b0; --tone-glow: rgba(46, 230, 176, 0.16); }
.task-stat--warn { --tone: #ffbe5c; --tone-glow: rgba(255, 190, 92, 0.16); }

.task-stat__dot {
  position: absolute;
  top: 15px;
  right: 15px;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--tone);
  box-shadow: 0 0 8px var(--tone);
}
.task-stat__dot::after {
  content: '';
  position: absolute;
  inset: -5px;
  border: 1px solid var(--tone);
  border-radius: 50%;
  opacity: 0;
  animation: task-dot-ping 2.8s ease-out infinite;
}
.task-stat__beam {
  position: absolute;
  top: -60%;
  left: -45%;
  width: 32%;
  height: 220%;
  background: linear-gradient(92deg, transparent, rgba(160, 240, 255, 0.26), transparent);
  transform: rotate(12deg);
  animation: task-beam-sweep 5.4s ease-in-out infinite;
  pointer-events: none;
}
.task-stat:nth-child(2) .task-stat__beam { animation-delay: 1.3s; }
.task-stat:nth-child(3) .task-stat__beam { animation-delay: 2.6s; }
.task-stat:nth-child(4) .task-stat__beam { animation-delay: 3.9s; }
.task-stat strong { position: relative; animation: task-value-in 0.8s cubic-bezier(0.22, 1, 0.36, 1) both; }
.task-stat:nth-child(2) strong { animation-delay: 0.08s; }
.task-stat:nth-child(3) strong { animation-delay: 0.16s; }
.task-stat:nth-child(4) strong { animation-delay: 0.24s; }
.task-stat:hover {
  transform: translateY(-3px);
  border-color: var(--tone);
  box-shadow: 0 12px 28px rgba(3, 20, 34, 0.55), inset 0 0 26px var(--tone-glow);
}
@keyframes task-edge-breathe {
  0%, 100% { opacity: 0.45; }
  50% { opacity: 1; }
}
@keyframes task-dot-ping {
  0% { opacity: 0.75; transform: scale(0.6); }
  70%, 100% { opacity: 0; transform: scale(1.9); }
}
@keyframes task-beam-sweep {
  0% { left: -45%; }
  55%, 100% { left: 118%; }
}
@keyframes task-value-in {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: none; }
}

.task-table :deep(td.el-table__cell) { height: auto; padding: 10px 0; }

.task-code { color: #6d92a9; font-size: 11px; letter-spacing: .4px; font-variant-numeric: tabular-nums; }
.task-name { margin-top: 3px; color: #e5f7ff; font-size: 13px; font-weight: 600; }

.task-ref { display: flex; align-items: baseline; gap: 7px; min-width: 0; font-size: 12px; line-height: 1.65; }
.task-ref span { flex: 0 0 auto; color: #5f859c; font-size: 10px; }
.task-ref b { min-width: 0; overflow: hidden; color: #b9d6e5; font-weight: 500; text-overflow: ellipsis; white-space: nowrap; }

.task-status { display: inline-flex; align-items: center; padding: 2px 10px; border: 1px solid transparent; border-radius: 10px; font-size: 11px; line-height: 18px; white-space: nowrap; }
.task-status.is-pending { color: #9db3c2; background: rgba(157, 179, 194, .14); border-color: rgba(157, 179, 194, .28); }
.task-status.is-running { color: #4de0f5; background: rgba(46, 211, 247, .12); border-color: rgba(46, 211, 247, .38); }
.task-status.is-paused { color: #ffc57c; background: rgba(255, 176, 84, .12); border-color: rgba(255, 176, 84, .36); }
.task-status.is-completed { color: #46e2a8; background: rgba(70, 226, 168, .12); border-color: rgba(70, 226, 168, .32); }
.task-status.is-aborted { color: #ff8f9f; background: rgba(255, 107, 129, .13); border-color: rgba(255, 107, 129, .36); }
.task-status.is-cancelled { color: #8aa6b8; background: rgba(127, 157, 177, .12); border-color: rgba(127, 157, 177, .26); }
.task-status.is-unknown { color: #9db3c2; background: rgba(157, 179, 194, .12); border-color: rgba(157, 179, 194, .24); }
.task-loop { display: inline-flex; align-items: center; padding: 2px 10px; border: 1px solid transparent; border-radius: 10px; font-size: 11px; line-height: 18px; white-space: nowrap; }
.task-loop.is-closed { color: #46e2a8; background: rgba(70, 226, 168, .12); border-color: rgba(70, 226, 168, .32); }
.task-loop.is-open { color: #ffc57c; background: rgba(255, 176, 84, .12); border-color: rgba(255, 176, 84, .36); }
.task-loop.is-none { color: #8aa6b8; background: rgba(127, 157, 177, .12); border-color: rgba(127, 157, 177, .26); }

.task-progress { display: flex; align-items: center; gap: 9px; }
.task-progress__track { flex: 1; height: 5px; border-radius: 3px; overflow: hidden; background: #123049; }
.task-progress__track span { display: block; height: 100%; border-radius: 3px; background: linear-gradient(90deg, #2ecdf5, #5b8cff); transition: width .3s ease; }
.task-progress b { min-width: 34px; color: #bcd9e8; font-size: 11px; font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }

.task-images { color: #c4e0ed; font-size: 12px; font-variant-numeric: tabular-nums; }
.task-images small { color: #6d90a6; font-size: 10px; }

.task-plan { display: flex; align-items: baseline; gap: 7px; font-size: 12px; line-height: 1.65; }
.task-plan span { flex: 0 0 auto; color: #5f859c; font-size: 10px; }
.task-plan b { color: #a9c9da; font-weight: 500; font-variant-numeric: tabular-nums; white-space: nowrap; }
.task-plan:first-child b { color: #cfe7f3; }

.task-actions { display: flex; flex-wrap: wrap; gap: 2px 6px; }

@media (prefers-reduced-motion: reduce) {
  .task-hero::before,
  .task-hero__wave,
  .task-hero__glow,
  .task-stat::after,
  .task-stat__dot::after,
  .task-stat__beam,
  .task-stat strong { animation: none; }
}

@media (max-width: 1100px) {
  .task-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 600px) {
  .task-stats { grid-template-columns: 1fr; }
}
</style>
