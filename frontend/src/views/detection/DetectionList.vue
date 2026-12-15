<template>
  <div class="business-page">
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
        <h1>病害检测结果</h1>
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
        <span>待复核</span>
        <strong>{{ stats.pending }}</strong>
        <small>等待人工确认</small>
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
          <el-option label="待复核" value="pending" />
          <el-option label="已确认" value="confirmed" />
          <el-option label="已修正" value="modified" />
          <el-option label="已驳回" value="rejected" />
          <el-option label="误报" value="false_positive" />
        </el-select>
        <el-checkbox v-model="onlySuspect">仅看疑似</el-checkbox>
        <el-button :icon="Refresh" @click="load">刷新</el-button>
        <el-button v-if="auth.can('detect:trigger')" type="primary" :icon="Aim"
                   @click="$router.push('/images')">去触发检测</el-button>
      </div>

      <el-table :data="sortedRows" v-loading="loading" class="business-table">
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
              {{ reviewLabel(row.review_status) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="检测时间" width="150">
          <template #default="{ row }">{{ formatTime(row.created_at || row.image?.shoot_time) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button link @click="showDetail(row)">查看</el-button>
            <el-button v-if="auth.can('detect:trigger')" link type="primary" @click="onAssess(row)">生成评估</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <div class="business-empty">
            <span>◇</span>
            <b>暂无检测结果</b>
            <p>检测结果只能由真实 AI 推理产生：请先在影像管理上传影像并触发检测（当前权重未部署时检测接口会返回 503 提示）。</p>
          </div>
        </template>
      </el-table>
      <div class="business-panel__footer">显示 {{ sortedRows.length }} 条检测结果 <span>按关联任务分组 · 标注框为模型原始输出</span></div>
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
          <div><dt>复核状态</dt><dd>{{ reviewLabel(cur.review_status) }}</dd></div>
          <div><dt>检测时间</dt><dd>{{ formatTime(cur.created_at || cur.image?.shoot_time) }}</dd></div>
          <div><dt>影像文件</dt><dd>{{ cur.image?.filename || '-' }}</dd></div>
          <div><dt>关联任务</dt><dd>{{ cur.task_id ? `#${cur.task_id}` : '未关联' }}</dd></div>
        </dl>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Aim, Refresh } from '@element-plus/icons-vue'
import { assessmentsApi, detectionsApi, tasksApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const rows = ref([])
const levels = ref([])
const cats = ref([])
const level = ref(null)
const reviewStatus = ref('')
const activeTask = ref('all')
const onlySuspect = ref(false)
const tasks = ref([])
const loading = ref(false)
const visible = ref(false)
const cur = ref(null)

const REVIEW_LABEL = {
  pending: '待复核', confirmed: '已确认', modified: '已修正',
  rejected: '已驳回', false_positive: '误报',
}

const clsName = (c) => (cats.value.find((x) => x.cls === c) || {}).name || c || '-'
const levelCode = (l) => (levels.value.find((x) => x.level === l) || {}).code || '-'
const levelName = (l) => (levels.value.find((x) => x.level === l) || {}).name || ''
const reviewLabel = (s) => REVIEW_LABEL[s] || s || '待复核'

const taskGroups = computed(() => {
  const list = onlySuspect.value ? rows.value.filter((r) => r.suspect) : rows.value
  const map = new Map()
  list.forEach((r) => {
    const key = r.task_id || 'none'
    if (!map.has(key)) {
      map.set(key, { key, total: 0, pending: 0, suspect: 0, maxLevel: 0 })
    }
    const g = map.get(key)
    g.total += 1
    if ((r.review_status || 'pending') === 'pending') g.pending += 1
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
  const list = onlySuspect.value ? rows.value.filter((r) => r.suspect) : rows.value
  return {
    total: list.length,
    pending: list.filter((r) => (r.review_status || 'pending') === 'pending').length,
    suspect: list.filter((r) => r.suspect).length,
  }
})

const sortedRows = computed(() => {
  let list = onlySuspect.value ? rows.value.filter((r) => r.suspect) : rows.value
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
    pending: sortedRows.value.filter((r) => (r.review_status || 'pending') === 'pending').length,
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

const hasBox = (row) => Array.isArray(row.bbox) && row.bbox.length === 4 && Number(row.bbox[2]) > 0

function boxStyle(bbox) {
  const [x, y, w, h] = bbox
  return { left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` }
}

async function load() {
  loading.value = true
  try {
    const p = {}
    if (level.value) p.level = level.value
    if (reviewStatus.value) p.review_status = reviewStatus.value
    rows.value = await detectionsApi.list(p)
  } catch {
    rows.value = []
  } finally {
    loading.value = false
  }
}

function showDetail(row) {
  cur.value = row
  visible.value = true
}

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
