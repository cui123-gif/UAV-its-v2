<template>
  <div class="business-page">
    <header class="business-hero order-hero">
      <div class="order-fx" aria-hidden="true">
        <svg class="order-fx__pipe" viewBox="0 0 600 120" preserveAspectRatio="xMidYMid meet">
          <path class="order-fx__line" d="M20 90 L140 55 L260 80 L380 40 L520 62"
                fill="none" stroke="#4cf3c4" stroke-width="1.4" stroke-dasharray="7 9" />
          <circle class="order-fx__node order-fx__node--1" cx="20" cy="90" r="3.4" />
          <circle class="order-fx__node order-fx__node--2" cx="140" cy="55" r="3.4" />
          <circle class="order-fx__node order-fx__node--3" cx="260" cy="80" r="3.4" />
          <circle class="order-fx__node order-fx__node--4" cx="380" cy="40" r="3.4" />
          <circle class="order-fx__node order-fx__node--5" cx="520" cy="62" r="3.4" />
          <circle class="order-fx__dot" r="3" fill="#4cf3c4">
            <animateMotion dur="7s" repeatCount="indefinite"
                           path="M20 90 L140 55 L260 80 L380 40 L520 62" />
          </circle>
        </svg>
        <span class="order-fx__ticks"></span>
      </div>
      <div>
        <span class="business-hero__eyebrow">UAV-ITS / MAINTENANCE ORDER</span>
        <h1>养护修复与闭环</h1>
        <p>接收复核人员递交的最终巡检结果与养护清单，依次审核、派发修复、回填完工并验收关闭。</p>
      </div>
      <div class="business-hero__count"><strong>{{ total }}</strong><span>工单</span></div>
    </header>

    <div class="business-stats order-stats">
      <div>
        <span>工单总数</span>
        <strong>{{ stats.total }}</strong>
        <small>当前筛选工单</small>
      </div>
      <div>
        <span>进行中</span>
        <strong>{{ stats.active }}</strong>
        <small>当前页已派发与处理中</small>
      </div>
      <div>
        <span>已完成</span>
        <strong>{{ stats.finished }}</strong>
        <small>当前页已完工与已关闭</small>
      </div>
      <div>
        <span>超期</span>
        <strong class="danger-text">{{ stats.overdue }}</strong>
        <small>当前页已过截止时间且未完工</small>
      </div>
    </div>

    <section class="business-panel">
      <div class="business-panel__heading">
        <div><h2>流转阶段</h2><p>按工单状态顺序展示当前页数量，点击阶段筛选，再次点击取消筛选</p></div>
        <span class="dist-total">{{ status ? `当前筛选：${statusLabel(status)}` : '当前未筛选' }}</span>
      </div>

      <div class="stage-flow">
        <button v-for="s in STAGES" :key="s" type="button" class="stage"
                :class="{ 'is-active': status === s }" @click="toggleStage(s)">
          <span>{{ statusLabel(s) }}</span>
          <strong>{{ stageCount(s) }}</strong>
        </button>
      </div>

      <div class="business-panel__heading list-heading">
        <div><h2>复核交接与修复工单</h2><p>复核人员递交养护清单后自动生成待审核工单；每项修复完成并验收后才能闭环</p></div>
      </div>
      <div class="toolbar business-toolbar">
        <el-tag v-if="detectionFilter" closable @close="clearDetectionFilter">关联病害 #{{ detectionFilter }}</el-tag>
        <el-select v-model="status" clearable placeholder="状态" style="width:140px" @change="reloadFirstPage">
          <el-option v-for="s in STAGES" :key="s" :label="statusLabel(s)" :value="s" />
        </el-select>
        <el-checkbox v-model="overdue" @change="reloadFirstPage">仅看超期</el-checkbox>
        <el-checkbox v-if="auth.role === 'decision'" v-model="mine" @change="reloadFirstPage">我的修复任务</el-checkbox>
        <el-checkbox v-if="auth.role === 'decision'" v-model="includeLegacy" @change="reloadFirstPage">包含历史未关联清单工单</el-checkbox>
        <el-button :icon="Refresh" @click="load">刷新</el-button>
      </div>

      <div v-if="loadError" class="crud-error">工单数据加载失败 <el-button link type="primary" @click="load">重试</el-button></div>

      <el-table :data="displayRows" v-loading="loading" class="business-table">
        <el-table-column label="工单编号" min-width="170">
          <template #default="{ row }">
            <div class="cell-main">{{ row.code || '-' }}</div>
            <div class="cell-sub">创建 {{ formatTime(row.created_at) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="关联病害/路段" min-width="190">
          <template #default="{ row }">
            <div class="cell-main">{{ row.title || '未命名工单' }}</div>
            <div class="cell-sub">
              {{ row.detection_cls_name || (row.detection_id ? `病害 #${row.detection_id}` : '未关联病害') }}
              <span v-if="row.task_code"> · 巡检 {{ row.task_code }}</span>
              <span v-if="row.assignee_unit"> · {{ row.assignee_unit }}</span>
              <span v-if="row.assignee_name"> · {{ row.assignee_name }}</span>
            </div>
            <div v-if="row.manual_id" class="cell-sub">复核结果：{{ row.review_status === 'modified' ? '已修正' : '已确认' }} · 养护清单 #{{ row.manual_id }}</div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="108">
          <template #default="{ row }">
            <span class="status-pill" :class="`is-${row.status || 'pending'}`">{{ statusLabel(row.status) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="巡检周期" width="115">
          <template #default="{ row }"><span class="cycle-label" :class="{ 'is-closed': row.cycle_status === 'closed' }">{{ cycleLabel(row.cycle_status) }}</span></template>
        </el-table-column>
        <el-table-column label="进度" min-width="160">
          <template #default="{ row }">
            <div class="meter">
              <div class="meter__track"><span :style="{ width: progressPercent(row) + '%' }"></span></div>
              <b>{{ progressPercent(row) }}%</b>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="优先级" width="100">
          <template #default="{ row }">
            <span class="priority-tag" :class="`is-${row.priority || 'normal'}`">{{ priorityLabel(row.priority) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="截止时间" width="140">
          <template #default="{ row }">
            <span class="deadline" :class="{ 'is-overdue': isOverdue(row) }">{{ row.deadline || '未设置' }}</span>
            <div v-if="isOverdue(row)" class="overdue-hint">已超期</div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="{ row }">
            <el-button link @click="showTimeline(row)">时间线</el-button>
            <el-button v-if="row.manual_id" link type="primary" @click="showManual(row)">处置手册</el-button>
            <template v-for="a in nextActions(row.status, row)" :key="a">
              <el-button v-if="canAct(a, row)" link type="primary" @click="onAction(row, a)">{{ ACTION_LABEL[a] }}</el-button>
            </template>
          </template>
        </el-table-column>
        <template #empty>
          <div class="business-empty">
            <span>◇</span>
            <b>暂无工单</b>
            <p>复核人员递交最终结果及养护清单后，将在这里生成待审核工单</p>
          </div>
        </template>
      </el-table>
      <div class="business-panel__footer">显示 {{ displayRows.length }} 条工单 <span>超期按截止日期与当前时间比较</span></div>
      <div class="list-pager">
        <span class="muted">共 {{ total }} 张工单</span>
        <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="total"
                       :page-sizes="PAGE_SIZE_OPTIONS" layout="sizes, prev, pager, next"
                       @current-change="load" @size-change="reloadFirstPage" />
      </div>
    </section>

    <el-dialog v-model="manualVisible" title="已递交的养护处置手册" width="min(900px,96vw)">
      <ManualDocument v-if="manual" :manual="manual" :content="manual.content" />
      <template #footer>
        <el-button v-if="manual" @click="downloadManual(manual)">下载手册</el-button>
        <el-button v-if="manual?.status === 'pending' && auth.can('order:manage')" :loading="approveBusy" type="primary" @click="approveManual">确认专业审核并通过</el-button>
        <el-button @click="manualVisible=false">关闭</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="dispatchVisible" title="派发养护执行任务" width="min(500px,94vw)">
      <el-form label-width="100px">
        <el-form-item label="养护执行人" required>
          <el-select v-model="dispatch.assignee_id" filterable style="width:100%">
            <el-option v-for="person in assignees" :key="person.id" :value="person.id" :label="person.name + (person.org ? ' · ' + person.org : '')" />
          </el-select>
        </el-form-item>
        <el-form-item label="养护单位" required><el-input v-model="dispatch.assignee_unit" maxlength="100"/></el-form-item>
        <el-form-item label="完工期限" required><el-date-picker v-model="dispatch.deadline" type="date" value-format="YYYY-MM-DD" style="width:100%"/></el-form-item>
      </el-form>
      <template #footer><el-button @click="dispatchVisible=false">取消</el-button>
        <el-button type="primary" :loading="dispatchBusy" @click="submitDispatch">确认派发</el-button></template>
    </el-dialog>
    <el-dialog v-model="timelineVisible" title="工单时间线" width="min(560px, 94vw)">
      <div v-if="timelineRow" class="timeline-head">
        <b>{{ timelineRow.code }}</b>
        <span>{{ timelineRow.title }}</span>
      </div>
      <el-timeline v-if="events.length">
        <el-timeline-item v-for="e in events" :key="e.id" :timestamp="formatTime(e.created_at)">
          <div class="timeline-title">
            {{ eventLabel(e.event) }}<span v-if="e.actor_name"> · {{ e.actor_name }}</span>
          </div>
          <p v-if="e.note" class="muted timeline-note">{{ e.note }}</p>
        </el-timeline-item>
      </el-timeline>
      <el-empty v-else description="无时间线记录" />
    </el-dialog>
  </div>
</template>

<script setup>
import { useWorklistRefresh } from '@/utils/useWorklistRefresh'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { ordersApi, maintenanceApi } from '@/api/business'
import ManualDocument from '@/components/ManualDocument.vue'
import { downloadManual } from '@/utils/maintenanceManual'
import { useAuthStore } from '@/stores/auth'
import { DEFAULT_PAGE_SIZE, PAGE_SIZE_OPTIONS, normalizeListResponse } from '@/utils/pagination'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const detectionFilter = computed(() => {
  const id = Number(route.query.detection_id)
  return Number.isSafeInteger(id) && id > 0 ? id : null
})
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(DEFAULT_PAGE_SIZE)
const loading = ref(false)
const loadError = ref(false)
const status = ref(['pending', 'approved', 'dispatched', 'processing', 'done', 'closed', 'rejected'].includes(route.query.status) ? route.query.status : '')
const overdue = ref(false)
const mine = ref(route.query.mine === '1')
const includeLegacy = ref(false)
const manualVisible = ref(false), manual = ref(null), approveBusy = ref(false)
const dispatchVisible = ref(false), dispatchBusy = ref(false), assignees = ref([]), dispatchRow = ref(null)
const dispatch = reactive({assignee_id:null,assignee_unit:'',deadline:''})
async function showManual(row){
  manual.value=await maintenanceApi.get(row.manual_id);manualVisible.value=true
}
async function approveManual(){
  if(approveBusy.value||!manual.value)return
  const current=manual.value
  approveBusy.value=true
  try{
    const result=await ElMessageBox.prompt('请填写现场核验及专业方案审核意见','确认养护手册审核',{inputPattern:/\S/,inputErrorMessage:'请填写审核说明'})
    await ordersApi.action(current.order_id,{action:'approved',manual_revision:current.revision,note:result.value.trim()})
    ElMessage.success('养护方案审核通过');manualVisible.value=false;await load()
  }catch{/* 请求层展示错误，取消审核不改变状态 */}finally{approveBusy.value=false}
}
async function openDispatch(row){
  assignees.value=await maintenanceApi.assignees()
  dispatchRow.value=row
  Object.assign(dispatch,{assignee_id:row.assignee_id||null,assignee_unit:row.assignee_unit||'',deadline:row.deadline||''})
  dispatchVisible.value=true
}
async function submitDispatch(){
  if(dispatchBusy.value)return
  if(!dispatch.assignee_id||!dispatch.assignee_unit.trim()||!dispatch.deadline)return ElMessage.warning('请选择执行人员并填写养护单位及期限')
  dispatchBusy.value=true
  try{
    await ordersApi.action(dispatchRow.value.id,{action:'dispatched',...dispatch})
    ElMessage.success('已派发至养护执行人员');dispatchVisible.value=false;await load()
  }finally{dispatchBusy.value=false}
}
const timelineVisible = ref(false)
const timelineRow = ref(null)
const events = ref([])
let latestRequest = 0

const STATUS_FLOW = {
  pending: ['approved', 'rejected'],
  approved: ['dispatched', 'rejected'],
  dispatched: ['processing'],
  processing: ['done'],
  done: ['closed'],
  closed: [],
  rejected: [],
}
const STATUS_META = {
  pending: { label: '待审批' },
  approved: { label: '已审批' },
  dispatched: { label: '已派发' },
  processing: { label: '处理中' },
  done: { label: '已完工' },
  closed: { label: '已关闭' },
  rejected: { label: '已驳回' },
}
const STAGES = ['pending', 'approved', 'dispatched', 'processing', 'done', 'closed']
const PROGRESS = { pending: 10, approved: 30, dispatched: 50, processing: 70, done: 90, closed: 100, rejected: 0 }
const ACTION_LABEL = {
  approved: '审批通过', rejected: '驳回', dispatched: '派发',
  processing: '开始处理', done: '完工', closed: '验收关闭', rework: '验收退回',
}
const PRIORITIES = [
  { value: 'urgent', label: '紧急' },
  { value: 'high', label: '高' },
  { value: 'normal', label: '普通' },
  { value: 'low', label: '低' },
]
const EVENT_LABEL = { created: '创建工单', manual_submitted: '递交养护手册', ...ACTION_LABEL }

const statusLabel = (s) => (STATUS_META[s] || {}).label || s || '未知'
const priorityLabel = (p) => (PRIORITIES.find((x) => x.value === p) || {}).label || p || '普通'
const eventLabel = (e) => EVENT_LABEL[e] || e || '状态更新'
const cycleLabel = (value) => ({ inspection: '巡检未完成', review: '待最终复核', handoff: '待养护清单', repair: '修复未闭环', closed: '周期已闭环' })[value] || '待核实'
const nextActions = (s, row) => [...(STATUS_FLOW[s] || []), ...(s === 'done' && row?.manual_id ? ['rework'] : [])]

function canAct(action, row) {
  if (['approved', 'rejected', 'dispatched', 'closed', 'rework'].includes(action)) return auth.can('order:manage')
  if (['processing', 'done'].includes(action)) return auth.can('order:progress') && (!row?.manual_id || row.assignee_id === auth.user?.id)
  return false
}

const todayStr = computed(() => {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
})

function isOverdue(row) {
  if (!row.deadline || ['done', 'closed', 'rejected'].includes(row.status)) return false
  return String(row.deadline).slice(0, 10) < todayStr.value
}

const stats = computed(() => ({
  total: total.value,
  active: rows.value.filter((r) => ['dispatched', 'processing'].includes(r.status)).length,
  finished: rows.value.filter((r) => ['done', 'closed'].includes(r.status)).length,
  overdue: rows.value.filter((r) => isOverdue(r)).length,
}))

const displayRows = computed(() => rows.value.filter((row) => {
  if (status.value && row.status !== status.value) return false
  if (overdue.value && !isOverdue(row)) return false
  return true
}))

const stageCount = (s) => rows.value.filter((r) => r.status === s).length

const progressPercent = (row) => PROGRESS[row.status] ?? 0

function toggleStage(s) {
  status.value = status.value === s ? '' : s
  reloadFirstPage()
}

function formatTime(value) {
  if (!value) return '-'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

async function load() {
  const version = ++latestRequest
  loading.value = true
  try {
    const p = { page: page.value, page_size: pageSize.value }
    if (status.value) p.status = status.value
    if (overdue.value) p.overdue = true
    if (mine.value) p.mine = true
    if (auth.role === 'decision' && !includeLegacy.value) p.manual_only = true
    if (detectionFilter.value) p.detection_id = detectionFilter.value
    const result = normalizeListResponse(await ordersApi.list(p))
    if (version !== latestRequest) return
    rows.value = result.items
    total.value = result.total
    if (result.paginated && result.pages > 0 && page.value > result.pages) {
      page.value = result.pages
      await load()
      return
    }
    loadError.value = false
  } catch {
    if (version !== latestRequest) return
    rows.value = []
    total.value = 0
    loadError.value = true
  } finally {
    if (version === latestRequest) loading.value = false
  }
}

function reloadFirstPage() {
  page.value = 1
  load()
}

function clearDetectionFilter() {
  const query = { ...route.query }
  delete query.detection_id
  router.replace({ query })
}

async function showTimeline(row) {
  timelineRow.value = row
  events.value = []
  timelineVisible.value = true
  try {
    const data = await ordersApi.get(row.id)
    events.value = data.events || []
  } catch {
    events.value = []
  }
}

async function onAction(row, action) {
  try {
    if(row.manual_id && action === 'approved') { await showManual(row); return }
    if(row.manual_id && action === 'dispatched') { await openDispatch(row); return }
    let note = ACTION_LABEL[action]
    if (action === 'done' || action === 'rejected' || action === 'rework' || (row.manual_id && ['approved','closed'].includes(action))) {
      const messages = {done:'填写实际处置结果及修护证据记录', rejected:'填写驳回原因', approved:'填写现场核验及专业方案审核意见', closed:'填写验收结论及复查记录', rework:'填写验收不通过原因及整改要求'}
      const result = await ElMessageBox.prompt(messages[action], note,
        { inputPattern: /\S/, inputErrorMessage: '请填写说明' })
      note = result.value.trim()
    }
    await ordersApi.action(row.id, { action, note })
    ElMessage.success(`已执行：${ACTION_LABEL[action]}`)
  } catch { /* 409 等冲突由请求层提示 */ }
  load()
}

onMounted(load)
watch(detectionFilter, reloadFirstPage)
watch(() => route.query.status, (value) => {
  status.value = STAGES.includes(value) ? value : ''
  reloadFirstPage()
})
useWorklistRefresh(load)
</script>

<style scoped>
.order-stats { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.danger-text { color: #ff7b8e !important; }
.dist-total { color: #85aec3; font-size: 11px; letter-spacing: .5px; }
.stage-flow { display: flex; gap: 10px; margin-bottom: 20px; }
.stage { position: relative; flex: 1; display: flex; flex-direction: column; gap: 5px; align-items: flex-start; padding: 11px 13px; border: 1px solid #21445f; border-radius: 9px; background: linear-gradient(140deg, #102b43, #0a2035); color: #9ebfd1; text-align: left; transition: .2s ease; }
.stage:not(:last-child):after { content: '›'; position: absolute; right: -10px; top: 50%; transform: translateY(-50%); color: #3f6d89; font-size: 15px; }
.stage:hover { border-color: #2f89ac; color: #dcf4ff; }
.stage.is-active { border-color: #34d8ff; background: linear-gradient(140deg, #124763, #0b2c46); box-shadow: inset 0 0 0 1px rgba(52, 216, 255, .25), 0 8px 20px rgba(0, 170, 220, .12); color: #e6f9ff; }
.stage span { font-size: 11px; }
.stage strong { font-size: 20px; color: #ecf9ff; font-variant-numeric: tabular-nums; }
.list-heading { margin-top: 4px; }
.cell-main { color: #e5f7ff; font-weight: 600; }
.cell-sub { margin-top: 3px; color: #6d90a6; font-size: 11px; }
.cycle-label { color: #ffca88; font-size: 11px; }
.cycle-label.is-closed { color: #46e2a8; }
.status-pill { display: inline-flex; padding: 2px 9px; border-radius: 10px; font-size: 11px; line-height: 18px; white-space: nowrap; }
.status-pill.is-pending { color: #ffcf5c; background: rgba(255, 207, 92, .13); }
.status-pill.is-approved { color: #63c8ff; background: rgba(99, 200, 255, .13); }
.status-pill.is-dispatched { color: #8cb4ff; background: rgba(91, 140, 255, .13); }
.status-pill.is-processing { color: #ffbf83; background: rgba(255, 157, 77, .15); }
.status-pill.is-done { color: #46e2a8; background: rgba(70, 226, 168, .13); }
.status-pill.is-closed { color: #9fb6c6; background: rgba(127, 157, 177, .13); }
.status-pill.is-rejected { color: #ff8b9c; background: rgba(255, 95, 120, .14); }
.meter { display: flex; align-items: center; gap: 10px; }
.meter__track { flex: 1; height: 6px; border-radius: 3px; overflow: hidden; background: #123049; }
.meter__track span { display: block; height: 100%; border-radius: 3px; background: linear-gradient(90deg, #2ecdf5, #4cd6a3); }
.meter b { color: #bcd9e8; font-size: 11px; font-weight: 600; white-space: nowrap; }
.priority-tag { display: inline-flex; padding: 2px 9px; border-radius: 10px; font-size: 11px; line-height: 18px; white-space: nowrap; }
.priority-tag.is-urgent { color: #ff8b9c; background: rgba(255, 95, 120, .15); }
.priority-tag.is-high { color: #ffbf83; background: rgba(255, 157, 77, .15); }
.priority-tag.is-normal { color: #8cb4ff; background: rgba(91, 140, 255, .13); }
.priority-tag.is-low { color: #9fb6c6; background: rgba(127, 157, 177, .13); }
.deadline { color: #b6d0df; font-size: 12px; font-variant-numeric: tabular-nums; }
.deadline.is-overdue { color: #ff7b8e; font-weight: 600; }
.overdue-hint { margin-top: 3px; color: #ff7b8e; font-size: 10px; }
.timeline-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 14px; padding-bottom: 10px; border-bottom: 1px solid #21445f; }
.timeline-head b { color: #e5f7ff; font-size: 13px; }
.timeline-head span { color: #7c9cb0; font-size: 12px; }
.timeline-title { color: #d7eef9; font-size: 12px; }
.timeline-note { margin: 4px 0 0; }
.list-pager { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; }
@media (max-width: 1100px) {
  .order-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stage-flow { flex-wrap: wrap; }
  .stage { flex: 1 1 30%; min-width: 120px; }
  .stage:not(:last-child):after { display: none; }
}
@media (max-width: 760px) {
  .order-stats { grid-template-columns: 1fr; }
  .stage { flex: 1 1 45%; }
}
</style>

<style scoped>
.order-hero {
  position: relative;
  overflow: hidden;
  background:
    radial-gradient(circle at 68% 34%, rgba(76, 243, 196, .10), transparent 50%),
    linear-gradient(118deg, #071a1c, #0a2428 56%, #061517);
}
.order-hero > div:not(.order-fx) { position: relative; z-index: 2; }
.order-fx { position: absolute; inset: 0; z-index: 0; pointer-events: none; overflow: hidden; }
.order-fx__pipe {
  position: absolute;
  left: 40%;
  top: 50%;
  width: 52%;
  transform: translateY(-50%);
  opacity: .5;
  overflow: visible;
}
.order-fx__line {
  animation: order-flow 3.5s linear infinite;
}
.order-fx__node {
  fill: #4cf3c4;
  opacity: .25;
  transform-box: fill-box;
  transform-origin: center;
  animation: order-node 4s ease-in-out infinite;
}
.order-fx__node--2 { animation-delay: .5s; }
.order-fx__node--3 { animation-delay: 1s; }
.order-fx__node--4 { animation-delay: 1.5s; }
.order-fx__node--5 { animation-delay: 2s; }
.order-fx__dot { filter: drop-shadow(0 0 3px rgba(76, 243, 196, .8)); }
.order-fx__ticks {
  position: absolute;
  left: 5%;
  bottom: 10px;
  width: 36%;
  height: 1px;
  background: repeating-linear-gradient(90deg, rgba(76, 243, 196, .55) 0 1px, transparent 1px 7px);
  animation: order-ticks 4.2s ease-in-out infinite;
}
@keyframes order-flow {
  from { stroke-dashoffset: 0; }
  to { stroke-dashoffset: -64; }
}
@keyframes order-node {
  0%, 100% { opacity: .25; transform: scale(.8); }
  18%, 55% { opacity: 1; transform: scale(1.7); }
  76% { opacity: .35; transform: scale(1); }
}
@keyframes order-ticks {
  0%, 100% { opacity: .25; }
  50% { opacity: .9; }
}
@media (prefers-reduced-motion: reduce) {
  .order-fx__line,
  .order-fx__node,
  .order-fx__ticks { animation: none; }
  .order-fx__node { opacity: .85; transform: none; }
  .order-fx__dot { display: none; }
}
@media (max-width: 900px) {
  .order-fx__pipe { display: none; }
  .order-fx__ticks { width: 62%; }
}
</style>
