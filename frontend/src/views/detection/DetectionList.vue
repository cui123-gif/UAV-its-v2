<template>
  <div class="business-page detection-list">
    <header class="business-hero detection-hero">
      <div class="detection-fx" aria-hidden="true">
        <span class="detection-fx__box detection-fx__box--a"><b>Ⅱ</b></span>
        <span class="detection-fx__box detection-fx__box--b"><b>Ⅲ</b></span>
        <span class="detection-fx__box detection-fx__box--c"><b>Ⅱ</b></span>
        <span class="detection-fx__beam"></span>
        <span class="detection-fx__scale"><i></i></span>
      </div>
      <div>
        <span class="business-hero__eyebrow">UAV-ITS / DETECTION RESULTS</span>
        <h1>{{ auth.role === 'decision' ? '病害台账' : '病害检测结果' }}</h1>
        <p>汇总 AI 推理输出的病害目标，按危害等级与复核状态跟踪处置入口，标注框来自模型原始坐标。</p>
      </div>
      <div class="business-hero__count"><strong>{{ sortedRows.length }}</strong><span>检出目标</span></div>
    </header>

    <div class="business-stats detection-stats">
      <div>
        <span>检出目标</span>
        <strong>{{ stats.total }}</strong>
        <small>当前筛选范围</small>
      </div>
      <div>
        <span>{{ auth.can('review:submit') ? '待提交 / 待复核' : '待复核' }}</span>
        <strong>{{ auth.can('review:submit') ? sortedRows.filter(canPublish).length + ' / ' + stats.pending : stats.pending }}</strong>
        <small>检测完成后主动交接</small>
      </div>
      <div>
        <span>高风险</span>
        <strong>{{ stats.highRisk }}</strong>
        <small>危害等级 III 及以上</small>
      </div>
      <div>
        <span>平均置信度</span>
        <strong>{{ stats.avgConf }}</strong>
        <small>模型输出置信度均值</small>
      </div>
    </div>

    <section class="business-panel">
      <div class="business-panel__heading">
        <div><h2>危害等级分布</h2><p>按检测结果的危害等级统计数量与占比</p></div>
        <span class="dist-total">合计 {{ rows.length }} 个目标</span>
      </div>

      <div v-if="levelDist.length" class="dist">
        <div class="dist-bar">
          <span v-for="d in levelDist" :key="d.key" :style="{ width: d.percent + '%', background: d.color }"
                :title="`${d.label} ${d.count} 个`"></span>
        </div>
        <div class="dist-legend">
          <div v-for="d in levelDist" :key="d.key">
            <i :style="{ background: d.color }"></i>
            <b>{{ d.label }}</b>
            <span>{{ d.count }} 个 · {{ Math.round(d.percent) }}%</span>
          </div>
        </div>
      </div>
      <p v-else class="muted dist-empty">暂无检测结果，触发推理后自动统计危害等级</p>

      <div class="business-panel__heading list-heading">
        <div><h2>检测结果列表</h2><p>点击任务模块切换查看范围，可按危害等级与复核状态筛选</p></div>
      </div>
      <div class="task-cards">
        <button type="button" class="task-card" :class="{ 'is-active': activeTask === 'all' }"
                @click="activeTask = 'all'">
          <span class="task-card__code">ALL</span>
          <b>全部检测结果</b>
          <div class="task-card__stats">
            <span>{{ allStats.total }} 个目标</span>
            <span>{{ allStats.pending }} 待复核</span>
            <span v-if="allStats.suspect">{{ allStats.suspect }} 疑似</span>
          </div>
        </button>
        <button v-for="g in taskGroups" :key="g.key" type="button" class="task-card"
                :class="{ 'is-active': activeTask === g.key, 'task-card--none': g.key === 'none' }"
                @click="activeTask = g.key">
          <span class="task-card__code">{{ g.code }}</span>
          <b>{{ g.name }}</b>
          <div class="task-card__stats">
            <span>{{ g.total }} 个目标</span>
            <span>{{ g.pending }} 待复核</span>
            <span v-if="g.suspect">{{ g.suspect }} 疑似</span>
          </div>
          <em class="task-card__level" :class="`lv-${g.maxLevel}`">{{ g.maxLevelText }}</em>
        </button>
      </div>
      <div class="toolbar business-toolbar">
        <el-select v-model="level" clearable placeholder="危害等级" style="width:140px" @change="load">
          <el-option v-for="l in levels" :key="l.level" :label="`${l.code}级 ${l.name}`" :value="l.level" />
        </el-select>
        <el-select v-model="reviewStatus" clearable placeholder="复核状态" style="width:150px" @change="load">
          <el-option label="待提交复核" value="draft" />
          <el-option label="待补充巡检" value="returned" />
          <el-option label="待复核" value="pending" />
          <el-option label="已确认" value="confirmed" />
          <el-option label="已修正" value="modified" />
          <el-option label="已驳回" value="rejected" />
          <el-option label="误报" value="false_positive" />
        </el-select>
        <el-checkbox v-model="onlySuspect">仅看疑似</el-checkbox>
        <el-select v-model="category" clearable placeholder="病害类别" aria-label="病害类别"
                   style="width:145px" @change="load">
          <el-option v-for="item in cats" :key="item.cls" :label="item.name" :value="item.cls" />
        </el-select>
        <el-select v-model="sort" aria-label="检测结果排序" style="width:150px" @change="load">
          <el-option label="危害等级优先" value="severity" />
          <el-option label="置信度从低到高" value="confidence_asc" />
          <el-option label="置信度从高到低" value="confidence_desc" />
        </el-select>
        <div class="confidence-range">
          <span>置信度范围</span>
          <el-input-number v-model="minConfidence" aria-label="最低置信度" placeholder="最低"
                           :min="0" :max="1" :step="0.01" :controls="false" @change="load" />
          <span aria-hidden="true">–</span>
          <el-input-number v-model="maxConfidence" aria-label="最高置信度" placeholder="最高"
                           :min="0" :max="1" :step="0.01" :controls="false" @change="load" />
        </div>
        <el-button :icon="Refresh" @click="load">刷新</el-button>
        <el-button v-if="auth.can('review:submit')" :disabled="!selected.length" :loading="publishing" type="primary" @click="publish({scope:'selected', detection_ids:selected.map(r=>r.id)})">提交选中结果</el-button>
        <el-button v-if="auth.can('review:submit') && (activeTask !== 'all' && activeTask !== 'none' || filters.task_id)" :loading="publishing" type="primary" @click="publishTask">提交整个巡检任务</el-button>
        <el-input v-if="auth.can('review:submit')" v-model="submissionNote" maxlength="500" placeholder="退回重提时填写补充说明" style="width:230px" />
        <el-button v-if="auth.can('detect:trigger')" type="primary" :icon="Aim"
                   @click="router.push('/images')">去触发检测</el-button>
      </div>

      <div v-if="activeTags.length" class="scope-tags" data-testid="scope-tags">
        <span class="scope-label">当前范围</span>
        <el-tag v-for="tag in activeTags" :key="tag.key" closable size="small" type="info"
                data-testid="scope-tag" @close="clearFilter(tag.key)">{{ tag.label }}</el-tag>
      </div>

      <el-table :data="sortedRows" v-loading="loading" class="business-table" @selection-change="selected = $event">
        <el-table-column v-if="auth.can('review:submit')" type="selection" :selectable="canPublish" width="48" />
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column label="缩略图" width="112">
          <template #default="{ row }">
            <div class="thumb">
              <img v-if="row.image && row.image.url" :src="row.image.url" alt="" />
              <span v-else class="thumb__empty">无图</span>
              <span v-if="hasBox(row)" class="bbox" :style="boxStyle(row.bbox)"></span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="病害类型" min-width="170">
          <template #default="{ row }">
            <div class="cell-main">
              {{ clsName(row.cls) }}
              <span v-if="row.suspect" class="suspect-pill">疑似</span>
            </div>
            <div class="cell-sub">{{ categoryText(row) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="危害等级" width="120">
          <template #default="{ row }">
            <span v-if="row.level" class="level-pill" :class="`level-${row.level}`">
              {{ levelCode(row.level) }}级 {{ levelName(row.level) }}
            </span>
            <span v-else class="level-pill level-0">未定级</span>
          </template>
        </el-table-column>
        <el-table-column label="置信度" min-width="170">
          <template #default="{ row }">
            <div class="meter">
              <div class="meter__track"><span :style="{ width: confPercent(row) + '%' }"></span></div>
              <b>{{ row.conf != null ? (Number(row.conf) * 100).toFixed(1) + '%' : '-' }}</b>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="复核状态" width="110">
          <template #default="{ row }">
            <span class="review-pill" :class="`is-${row.review_status || 'pending'}`">
              {{ resultStatus(row) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="关联任务 / 来源" min-width="210">
          <template #default="{ row }">
            <div class="source-cell" data-testid="source-cell">
              <button v-if="taskIdOf(row)" type="button" class="link-btn" data-testid="source-task"
                      @click="goTask(row)">{{ row.task_code || `任务 #${taskIdOf(row)}` }}</button>
              <span v-else class="muted">任务未知</span>
              <button v-if="videoJobIdOf(row) && auth.can('video:write')" type="button" class="link-btn is-video" data-testid="source-video"
                      @click="goVideo(row)">视频帧{{ frameLabel(row) }}</button>
              <span v-else class="source-image" data-testid="source-image">影像采集</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="检测时间" width="150">
          <template #default="{ row }">{{ formatTime(row.created_at || row.image?.shoot_time) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="210" fixed="right">
          <template #default="{ row }">
            <el-button link @click="showDetail(row)">查看</el-button>
            <el-button v-if="auth.can('assessment:write') && ['confirmed', 'modified'].includes(row.review_status)" link type="primary" @click="onAssess(row)">生成评估</el-button>
            <el-button v-if="auth.can('order:manage') && ['confirmed', 'modified'].includes(row.review_status)"
                       link type="primary" @click="router.push({ path: '/orders', query: { detection: row.id } })">建单</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <div class="business-empty">
            <span>◇</span>
            <b>{{ activeTags.length ? '当前筛选条件下暂无检测结果' : '暂无检测结果' }}</b>
            <p v-if="activeTags.length">可清除当前范围或调整筛选条件后重试。</p>
            <p v-else>检测结果只能由真实 AI 推理产生：请先在影像管理上传影像并触发检测（当前权重未部署时检测接口会返回 503 提示）。</p>
          </div>
        </template>
      </el-table>
      <div class="business-panel__footer">显示 {{ sortedRows.length }} 条检测结果 <span>标注框为模型原始输出</span></div>
    </section>

    <el-dialog v-model="visible" title="检测详情" width="min(860px, 94vw)">
      <div v-if="cur" class="detail">
        <div class="detail__media">
          <div class="detail__frame">
            <img v-if="cur.image && cur.image.url" :src="cur.image.url" alt="" />
            <span v-else class="detail__empty">无影像</span>
            <span v-if="hasBox(cur)" class="bbox" :style="boxStyle(cur.bbox)"></span>
          </div>
          <p class="muted detail__hint">标注框按归一化坐标叠加在影像上</p>
        </div>
        <dl class="detail__meta">
          <div><dt>检测编号</dt><dd>#{{ cur.id }}</dd></div>
          <div><dt>病害类型</dt><dd>{{ clsName(cur.cls) }}</dd></div>
          <div><dt>危害等级</dt><dd>{{ cur.level ? `${levelCode(cur.level)}级 ${levelName(cur.level)}` : '未定级' }}</dd></div>
          <div><dt>置信度</dt><dd>{{ cur.conf != null ? (Number(cur.conf) * 100).toFixed(1) + '%' : '-' }}</dd></div>
          <div><dt>复核状态</dt><dd>{{ resultStatus(cur) }}</dd></div>
          <div v-if="cur.return_reason"><dt>退回原因</dt><dd>{{ cur.return_reason }}</dd></div>
          <div><dt>检测时间</dt><dd>{{ formatTime(cur.created_at || cur.image?.shoot_time) }}</dd></div>
          <div><dt>影像文件</dt><dd>{{ cur.image?.filename || '-' }}</dd></div>
          <div>
            <dt>关联任务</dt>
            <dd>
              <button v-if="taskIdOf(cur)" type="button" class="link-btn" @click="goTask(cur)">
                {{ cur.task_code || `任务 #${taskIdOf(cur)}` }}
              </button>
              <span v-else>未关联</span>
            </dd>
          </div>
          <div><dt>关联航线</dt><dd>{{ routeText }}</dd></div>
          <div><dt>GPS 坐标</dt><dd data-testid="detail-gps">{{ gpsText }}</dd></div>
          <div><dt>检测来源</dt><dd>{{ sourceText }}</dd></div>
          <div v-if="cur.source_model_id"><dt>补充模型</dt><dd>{{ cur.source_model_id }}</dd></div>
          <div>
            <dt>模型台账</dt>
            <dd>{{ cur.source_model_sha256 && cur.model_version_id
              ? `版本 #${cur.model_version_id}` : (cur.source_model_sha256 ? '未登记' : '来源未验证') }}</dd>
          </div>
          <div v-if="cur.source_model_sha256"><dt>模型 SHA-256</dt><dd>{{ cur.source_model_sha256 }}</dd></div>
        </dl>
      </div>
      <template #footer>
        <el-button @click="visible = false">关闭</el-button>
        <el-button v-if="cur && videoJobIdOf(cur) && auth.can('video:write')" @click="goVideo(cur)">回到视频</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { useWorklistRefresh } from '@/utils/useWorklistRefresh'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Aim, Refresh } from '@element-plus/icons-vue'
import { assessmentsApi, detectionsApi, tasksApi, reviewsApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
import { normalizeListResponse } from '@/utils/pagination'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const rows = ref([])
const selected = ref([])
const publishing = ref(false)
const submissionNote = ref('')
const canPublish = row => ['draft', 'returned'].includes(row.submission_status)
const resultStatus = row => row.submission_status === 'draft' ? '待提交复核' : row.submission_status === 'returned' ? '待补充巡检' : reviewLabel(row.review_status)
async function publish(payload) {
  if (publishing.value) return
  publishing.value = true
  try {
    const result = await reviewsApi.submitResults({ ...payload, note: submissionNote.value })
    ElMessage.success(result.already_submitted ? '该范围已提交' : `已提交 ${result.submitted_count} 条检测结果`)
    submissionNote.value = ''
    selected.value = []
    await load()
  } finally { publishing.value = false }
}
function publishTask() {
  const scope_id = Number(activeTask.value !== 'all' && activeTask.value !== 'none' ? activeTask.value : filters.task_id)
  if (scope_id) return publish({scope:'task', scope_id})
}
const levels = ref([])
const cats = ref([])
const level = ref(route?.query?.level ? Number(route.query.level) : null)
const reviewStatus = ref(route?.query?.review_status ? String(route.query.review_status) : '')
const activeTask = ref('all')
const onlySuspect = ref(false)
const tasks = ref([])
const category = ref('')
const sort = ref('severity')
const minConfidence = ref(null)
const maxConfidence = ref(null)
const filters = reactive({
  job_id: route?.query?.job_id ? String(route.query.job_id) : '',
  task_id: route?.query?.task_id ? String(route.query.task_id) : '',
  route_id: route?.query?.route_id ? String(route.query.route_id) : '',
  road_id: route?.query?.road_id ? String(route.query.road_id) : '',
})
const focusFrame = ref(route?.query?.frame != null && route.query.frame !== '' ? Number(route.query.frame) : null)
const loading = ref(false)
const visible = ref(false)
const cur = ref(null)
let latestLoad = 0

const TAG_LABEL = { job_id: '视频检测任务', task_id: '巡检任务', route_id: '航线', road_id: '路段' }
const REVIEW_LABEL = {
  pending: '待复核', confirmed: '已确认', modified: '已修正',
  rejected: '已驳回', false_positive: '误报',
}

const clsName = (c) => (cats.value.find((x) => x.cls === c) || {}).name || c || '-'
const levelCode = (l) => (levels.value.find((x) => x.level === l) || {}).code || '-'
const levelName = (l) => (levels.value.find((x) => x.level === l) || {}).name || ''
const reviewLabel = (s) => REVIEW_LABEL[s] || s || '待复核'

const visibleRows = computed(() => {
  if (focusFrame.value == null) return rows.value
  const scoped = rows.value.filter((row) => frameIndexOf(row) === focusFrame.value)
  return scoped.length ? scoped : rows.value
})

const taskGroups = computed(() => {
  const list = onlySuspect.value ? visibleRows.value.filter((r) => r.suspect) : visibleRows.value
  const map = new Map()
  list.forEach((r) => {
    const key = r.task_id || 'none'
    if (!map.has(key)) {
      map.set(key, { key, total: 0, pending: 0, suspect: 0, maxLevel: 0 })
    }
    const g = map.get(key)
    g.total += 1
    if ((r.review_status || 'pending') === 'pending' && !canPublish(r)) g.pending += 1
    if (r.suspect) g.suspect += 1
    g.maxLevel = Math.max(g.maxLevel, Number(r.level) || 0)
  })
  return [...map.values()]
    .map((g) => {
      const t = g.key === 'none' ? null : tasks.value.find((x) => x.id === g.key)
      return {
        ...g,
        code: t ? t.code : '未关联',
        name: t ? t.name : '未关联任务',
        maxLevelText: g.maxLevel ? `最高 ${levelCode(g.maxLevel)}级` : '未定级',
      }
    })
    .sort((a, b) => {
      if (a.key === 'none') return 1
      if (b.key === 'none') return -1
      return a.key - b.key
    })
})

const allStats = computed(() => {
  const list = onlySuspect.value ? visibleRows.value.filter((r) => r.suspect) : visibleRows.value
  return {
    total: list.length,
    pending: list.filter((r) => (r.review_status || 'pending') === 'pending' && !canPublish(r)).length,
    suspect: list.filter((r) => r.suspect).length,
  }
})

const sortedRows = computed(() => {
  let list = onlySuspect.value ? visibleRows.value.filter((r) => r.suspect) : visibleRows.value
  if (activeTask.value !== 'all') {
    list = list.filter((r) => (r.task_id || 'none') === activeTask.value)
  }
  return list
})

watch(taskGroups, (list) => {
  if (activeTask.value !== 'all' && !list.some((g) => g.key === activeTask.value)) {
    activeTask.value = 'all'
  }
})

const stats = computed(() => {
  const total = sortedRows.value.length
  const confs = sortedRows.value.map((r) => Number(r.conf)).filter((v) => Number.isFinite(v))
  return {
    total,
    pending: sortedRows.value.filter((r) => (r.review_status || 'pending') === 'pending' && !canPublish(r)).length,
    highRisk: sortedRows.value.filter((r) => Number(r.level) >= 3).length,
    avgConf: confs.length ? `${((confs.reduce((a, b) => a + b, 0) / confs.length) * 100).toFixed(1)}%` : '-',
  }
})

const levelDist = computed(() => {
  const counter = new Map()
  sortedRows.value.forEach((r) => {
    const key = Number(r.level) || 0
    counter.set(key, (counter.get(key) || 0) + 1)
  })
  const total = sortedRows.value.length || 1
  return [...counter.entries()]
    .sort((a, b) => b[0] - a[0])
    .map(([key, count]) => ({
      key,
      count,
      label: key ? `${levelCode(key)}级 ${levelName(key)}`.trim() : '未定级',
      percent: Number(((count / total) * 100).toFixed(2)),
      color: levelColor(key),
    }))
})

function levelColor(value) {
  return { 4: '#ff5f78', 3: '#ff9d4d', 2: '#ffcf5c', 1: '#35d8a5' }[value] || '#5f7f96'
}

const confPercent = (row) => {
  const value = Number(row.conf)
  return Number.isFinite(value) ? Math.max(0, Math.min(100, value * 100)) : 0
}

function categoryText(row) {
  const cat = cats.value.find((x) => x.cls === row.cls)
  if (cat) return `${cat.category} 类 · ${cat.category_name}`
  return row.category ? `${row.category} 类` : '类别未标注'
}

function formatTime(value) {
  if (!value) return '-'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

const imageOf = (row) => row?.image || {}
const taskIdOf = (row) => row?.task_id ?? imageOf(row).task_id ?? null
const videoJobIdOf = (row) => row?.video_job_id ?? imageOf(row).video_job_id ?? null
const frameIndexOf = (row) => row?.frame_index ?? imageOf(row).frame_index ?? null
const timestampOf = (row) => row?.timestamp_ms ?? imageOf(row).timestamp_ms ?? null

const activeTags = computed(() => {
  const tags = Object.keys(filters)
    .filter((key) => filters[key])
    .map((key) => ({ key, label: `${TAG_LABEL[key]} #${filters[key]}` }))
  if (level.value) tags.push({ key: 'level', label: `危害等级 ${levelCode(level.value)}` })
  if (reviewStatus.value) tags.push({ key: 'review_status', label: `复核状态 ${REVIEW_LABEL[reviewStatus.value] || reviewStatus.value}` })
  if (category.value) tags.push({ key: 'cls', label: clsName(category.value) })
  if (minConfidence.value != null) tags.push({ key: 'min_conf', label: `置信度 ≥ ${minConfidence.value}` })
  if (maxConfidence.value != null) tags.push({ key: 'max_conf', label: `置信度 ≤ ${maxConfidence.value}` })
  if (focusFrame.value != null) tags.push({ key: 'frame', label: `定位视频帧 #${focusFrame.value}` })
  return tags
})

function frameLabel(row) {
  const frame = frameIndexOf(row)
  const at = timestampOf(row)
  const parts = []
  if (frame != null) parts.push(`#${frame}`)
  if (at != null) parts.push(clock(at))
  return parts.length ? ` ${parts.join(' · ')}` : ''
}
function clock(ms) {
  if (!Number.isFinite(ms)) return '时刻未知'
  const total = Math.floor(ms / 1000)
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}
const gpsText = computed(() => {
  const image = imageOf(cur.value)
  const lat = cur.value?.gps_lat ?? image.gps_lat
  const lng = cur.value?.gps_lng ?? image.gps_lng
  if (lat == null || lng == null) return '接口未返回坐标'
  return `${Number(lat).toFixed(6)}, ${Number(lng).toFixed(6)}`
})
const routeText = computed(() => {
  const item = cur.value
  if (!item) return '接口未返回'
  if (item.route?.name || item.route?.code) return `${item.route.name || item.route.code}`
  if (item.route_name) return item.route_name
  if (item.route_id) return `航线 #${item.route_id}`
  if (item.task?.route_id) return `航线 #${item.task.route_id}`
  return '接口未返回'
})
const sourceText = computed(() => {
  const job = cur.value && videoJobIdOf(cur.value)
  if (!job) return '来自影像批量检测'
  const frame = cur.value && frameIndexOf(cur.value)
  const at = cur.value && timestampOf(cur.value)
  return `来自视频检测任务 #${job}${frame != null ? ` · 帧 #${frame}` : ''}${at != null ? ` · ${clock(at)}` : ''}`
})

const hasBox = (row) => Array.isArray(row.bbox) && row.bbox.length === 4 && Number(row.bbox[2]) > 0

function boxStyle(bbox) {
  const [x, y, w, h] = bbox
  return { left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` }
}

function buildParams() {
  const p = {}
  if (level.value) p.level = level.value
  if (reviewStatus.value) p.review_status = reviewStatus.value
  if (category.value) p.cls = category.value
  if (sort.value !== 'severity') p.sort = sort.value
  if (minConfidence.value != null) p.min_conf = minConfidence.value
  if (maxConfidence.value != null) p.max_conf = maxConfidence.value
  for (const key of Object.keys(filters)) if (filters[key]) p[key] = filters[key]
  return p
}

async function load() {
  const params = buildParams()
  const currentLoad = ++latestLoad
  if (params.min_conf > params.max_conf) {
    loading.value = false
    rows.value = []
    ElMessage.warning('最低置信度不能大于最高置信度')
    return
  }
  loading.value = true
  try {
    const result = await detectionsApi.list(params)
    if (currentLoad === latestLoad) rows.value = normalizeListResponse(result).items
  } catch {
    if (currentLoad === latestLoad) rows.value = []
  } finally {
    if (currentLoad === latestLoad) loading.value = false
  }
}

function clearFilter(key) {
  if (key === 'level') level.value = null
  else if (key === 'review_status') reviewStatus.value = ''
  else if (key === 'cls') category.value = ''
  else if (key === 'min_conf') minConfidence.value = null
  else if (key === 'max_conf') maxConfidence.value = null
  else if (key === 'frame') { focusFrame.value = null; return }
  else if (key in filters) filters[key] = ''
  load()
}

function goTask(row) { const id = taskIdOf(row); if (id) router.push(`/tasks/${id}`) }
function goVideo(row) {
  const job = videoJobIdOf(row)
  const task = taskIdOf(row)
  const query = new URLSearchParams()
  if (task) query.set('task_id', String(task))
  query.set('job_id', String(job))
  router.push(`/video-inspections?${query.toString()}`)
}

function showDetail(row) { cur.value = row; visible.value = true }

async function onAssess(row) {
  await assessmentsApi.generate(row.id)
  ElMessage.success('已生成危害评估')
}

onMounted(async () => {
  load()
  const { metaApi } = await import('@/api')
  levels.value = await metaApi.levels()
  cats.value = await metaApi.categories()
  try {
    tasks.value = await tasksApi.list()
  } catch {
    tasks.value = []
  }
})
defineExpose({ load, filters, level, reviewStatus, focusFrame, clearFilter, buildParams })
useWorklistRefresh(load)
</script>

<style scoped>
.detection-stats { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.dist-total { color: #85aec3; font-size: 11px; letter-spacing: .5px; }
.dist-bar { display: flex; height: 14px; border-radius: 7px; overflow: hidden; background: #102c44; }
.dist-bar span { display: block; height: 100%; transition: width .3s ease; }
.dist-bar span + span { border-left: 1px solid #091a2b; }
.dist-legend { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 8px 18px; margin-top: 13px; }
.dist-legend > div { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: 11px; color: #8db0c4; }
.dist-legend i { flex: 0 0 auto; width: 9px; height: 9px; border-radius: 3px; }
.dist-legend b { color: #daedf7; font-weight: 600; }
.dist-legend span { margin-left: auto; color: #6d92a9; white-space: nowrap; }
.dist-empty { margin: 4px 0 18px; }
.list-heading { margin-top: 20px; }
.thumb { position: relative; display: block; width: 88px; border-radius: 5px; overflow: hidden; background: #0e2b42; }
.thumb img { display: block; width: 100%; height: auto; }
.thumb__empty { display: grid; place-items: center; width: 88px; height: 58px; color: #5f8299; font-size: 11px; border: 1px dashed #2a5570; border-radius: 5px; }
.bbox { position: absolute; border: 2px solid #ffd166; background: rgba(255, 209, 102, .12); box-sizing: border-box; pointer-events: none; }
.cell-main { color: #e5f7ff; font-weight: 600; }
.cell-sub { margin-top: 3px; color: #6d90a6; font-size: 11px; }
.level-pill { display: inline-flex; padding: 2px 9px; border-radius: 10px; font-size: 11px; line-height: 18px; white-space: nowrap; }
.level-4 { color: #ff8b9c; background: rgba(255, 95, 120, .15); }
.level-3 { color: #ffbf83; background: rgba(255, 157, 77, .15); }
.level-2 { color: #ffdd8c; background: rgba(255, 207, 92, .14); }
.level-1 { color: #6fe8c2; background: rgba(53, 216, 165, .14); }
.level-0 { color: #9fb6c6; background: rgba(127, 157, 177, .13); }
.meter { display: flex; align-items: center; gap: 10px; }
.meter__track { flex: 1; height: 6px; border-radius: 3px; overflow: hidden; background: #123049; }
.meter__track span { display: block; height: 100%; border-radius: 3px; background: linear-gradient(90deg, #2ecdf5, #4cd6a3); }
.meter b { color: #bcd9e8; font-size: 11px; font-weight: 600; white-space: nowrap; }
.review-pill { display: inline-flex; padding: 2px 9px; border-radius: 10px; font-size: 11px; line-height: 18px; white-space: nowrap; }
.review-pill.is-pending { color: #ffcf5c; background: rgba(255, 207, 92, .13); }
.review-pill.is-confirmed { color: #46e2a8; background: rgba(70, 226, 168, .13); }
.review-pill.is-modified { color: #63c8ff; background: rgba(99, 200, 255, .13); }
.review-pill.is-rejected { color: #ff8b9c; background: rgba(255, 95, 120, .14); }
.review-pill.is-false_positive { color: #9fb6c6; background: rgba(127, 157, 177, .13); }
.detail { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(220px, .8fr); gap: 18px; align-items: start; }
.detail__frame { position: relative; width: 100%; border-radius: 8px; overflow: hidden; background: #0a2135; border: 1px solid #23506b; }
.detail__frame img { display: block; width: 100%; height: auto; }
.detail__empty { display: grid; place-items: center; min-height: 210px; color: #5f8299; font-size: 12px; }
.detail__hint { margin: 8px 0 0; }
.detail__meta { display: grid; gap: 9px; margin: 0; }
.detail__meta > div { display: grid; grid-template-columns: 76px 1fr; gap: 10px; padding-bottom: 8px; border-bottom: 1px solid rgba(35, 80, 107, .5); }
.detail__meta dt { color: #789bb0; font-size: 11px; }
.detail__meta dd { margin: 0; color: #d9eef9; font-size: 12px; word-break: break-all; }
@media (max-width: 1100px) {
  .detection-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 760px) {
  .detection-stats { grid-template-columns: 1fr; }
  .detail { grid-template-columns: 1fr; }
}
.confidence-range { display: inline-flex; align-items: center; gap: 6px; }
.confidence-range .el-input-number { width: 72px; }
.scope-tags{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px}
.scope-label{font-size:10px;color:#8fb5c9}
.source-cell{display:flex;flex-direction:column;gap:4px}
.link-btn{border:0;background:transparent;color:#2bd6ff;font-size:11px;cursor:pointer;padding:0;text-align:left}
.link-btn.is-video{color:#7ff0d5}
.source-image,.source-cell .muted{color:#7c9cb0;font-size:10px}
</style>

<style scoped>
.detection-hero {
  position: relative;
  overflow: hidden;
  background:
    radial-gradient(circle at 78% 20%, rgba(255, 138, 92, .14), transparent 45%),
    linear-gradient(115deg, #0b1a26, #0e2233 55%, #081520);
}
.detection-hero > div:not(.detection-fx) { position: relative; z-index: 2; }
.detection-fx { position: absolute; inset: 0; z-index: 0; pointer-events: none; overflow: hidden; }
.detection-fx__box {
  position: absolute;
  border: 1.5px solid #ff8a5c;
  border-radius: 2px;
  opacity: 0;
  animation: detection-box 8s ease-in-out infinite;
}
.detection-fx__box b {
  position: absolute;
  top: -1px;
  left: -1px;
  padding: 0 4px;
  font-size: 9px;
  font-weight: 600;
  line-height: 12px;
  font-style: normal;
  color: #0b1a26;
  background: #ff8a5c;
  border-radius: 1px;
}
.detection-fx__box--b b { background: #ffc861; }
.detection-fx__box--a { left: 52%; top: 13%; width: 86px; height: 62px; animation-delay: 0s; }
.detection-fx__box--b { left: 63%; top: 49%; width: 70px; height: 70px; border-color: #ffc861; animation-delay: 2.6s; }
.detection-fx__box--c { left: 72%; top: 10%; width: 60px; height: 60px; animation-delay: 1.3s; }
.detection-fx__beam {
  position: absolute;
  top: -40%;
  left: -30%;
  width: 18%;
  height: 180%;
  background: linear-gradient(90deg, rgba(255, 138, 92, 0), rgba(255, 138, 92, .20), rgba(255, 138, 92, 0));
  transform: rotate(-18deg);
  animation: detection-beam 9s linear infinite;
}
.detection-fx__scale {
  position: absolute;
  left: 5%;
  bottom: 11px;
  width: 46%;
  height: 6px;
  background: repeating-linear-gradient(90deg, rgba(255, 255, 255, .18) 0 3px, transparent 3px 8px);
}
.detection-fx__scale i {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  display: block;
  background: linear-gradient(90deg, rgba(46, 230, 255, .85), rgba(255, 200, 97, .9), rgba(255, 138, 92, .9));
  animation: detection-scale 4.6s ease-in-out infinite alternate;
}
@keyframes detection-box {
  0%, 100% { opacity: 0; transform: scale(.94); }
  12%, 62% { opacity: .75; transform: scale(1); }
  78% { opacity: 0; transform: scale(1.02); }
}
@keyframes detection-beam {
  0% { transform: translate3d(-40%, 30%, 0) rotate(-18deg); opacity: 0; }
  15% { opacity: 1; }
  70% { opacity: 1; }
  100% { transform: translate3d(680%, -30%, 0) rotate(-18deg); opacity: 0; }
}
@keyframes detection-scale {
  from { width: 46%; opacity: .55; }
  to { width: 72%; opacity: 1; }
}
@media (prefers-reduced-motion: reduce) {
  .detection-fx__box,
  .detection-fx__beam,
  .detection-fx__scale i { animation: none; }
  .detection-fx__box { opacity: .55; }
  .detection-fx__beam { opacity: .35; }
  .detection-fx__scale i { width: 60%; opacity: .8; }
}
@media (max-width: 900px) {
  .detection-fx__box--b,
  .detection-fx__box--c,
  .detection-fx__beam { display: none; }
  .detection-fx__scale { width: 72%; }
}
</style>

<style scoped>
.task-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 10px; margin: 12px 0 14px; }
.task-card { position: relative; display: flex; flex-direction: column; gap: 6px; padding: 12px 14px; border: 1px solid rgba(62, 170, 234, .22); border-radius: 9px; background: linear-gradient(150deg, rgba(13, 40, 62, .92), rgba(8, 26, 44, .86)); color: #cfe8f6; text-align: left; cursor: pointer; transition: .2s ease; overflow: hidden; }
.task-card:hover { border-color: rgba(53, 214, 255, .5); transform: translateY(-2px); }
.task-card.is-active { border-color: #35d9ff; box-shadow: 0 0 0 1px rgba(53, 217, 255, .3), 0 10px 22px rgba(0, 150, 220, .18); }
.task-card.is-active::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 3px; background: linear-gradient(180deg, #35d9ff, #2a7fff); }
.task-card__code { color: #5fd2ef; font-size: 10px; letter-spacing: 1.4px; }
.task-card b { font-size: 13px; font-weight: 650; color: #e6f6ff; }
.task-card__stats { display: flex; flex-wrap: wrap; gap: 10px; color: #7fa2b8; font-size: 11px; }
.task-card__level { position: absolute; right: 12px; top: 11px; font-style: normal; font-size: 10px; padding: 1px 7px; border-radius: 9px; color: #9fb6c6; background: rgba(127, 157, 177, .13); }
.task-card__level.lv-4 { color: #ff8b9c; background: rgba(255, 95, 120, .15); }
.task-card__level.lv-3 { color: #ffbf83; background: rgba(255, 157, 77, .15); }
.task-card__level.lv-2 { color: #ffdd8c; background: rgba(255, 207, 92, .14); }
.task-card__level.lv-1 { color: #6fe8c2; background: rgba(53, 216, 165, .14); }
.task-card--none .task-card__code { color: #7b93a2; }
.suspect-pill { display: inline-block; margin-left: 6px; padding: 1px 7px; border: 1px solid rgba(255, 209, 102, .45); border-radius: 9px; color: #ffd166; font-size: 10px; line-height: 16px; vertical-align: middle; }
</style>
