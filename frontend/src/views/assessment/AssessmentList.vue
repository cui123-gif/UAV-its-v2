<template>
  <div class="business-page">
    <header class="business-hero assessment-hero">
      <div class="assessment-fx" aria-hidden="true">
        <svg class="assessment-fx__gauge" viewBox="0 0 220 120">
          <defs>
            <linearGradient id="assessment-risk-arc" x1="0" y1="1" x2="1" y2="0">
              <stop offset="0%" stop-color="#35e6a4" />
              <stop offset="55%" stop-color="#ffc861" />
              <stop offset="100%" stop-color="#ff6b6b" />
            </linearGradient>
          </defs>
          <path d="M10 110 A100 100 0 0 1 210 110" fill="none" stroke="#2b4e63" stroke-width="1.2" />
          <path d="M35 110 A75 75 0 0 1 185 110" fill="none" stroke="#2b4e63" stroke-width="1.2" />
          <path d="M60 110 A50 50 0 0 1 160 110" fill="none" stroke="#2b4e63" stroke-width="1.2" />
          <path class="assessment-fx__risk" d="M22 110 A88 88 0 0 1 154 33.8" fill="none"
                stroke="url(#assessment-risk-arc)" stroke-width="3" stroke-linecap="round"
                stroke-dasharray="184 184" />
          <line class="assessment-fx__needle" x1="110" y1="110" x2="110" y2="40"
                stroke="#ffd9a0" stroke-width="1.8" stroke-linecap="round" />
          <circle cx="110" cy="110" r="3" fill="#ffc861" />
        </svg>
        <span class="assessment-fx__strip"></span>
      </div>
      <div>
        <span class="business-hero__eyebrow">UAV-ITS / RISK ASSESSMENT</span>
        <h1>危害评估</h1>
        <p>评估结论由规则引擎与养护知识库生成，决策人员可人工修正并留痕，为工单派发提供定级依据。</p>
      </div>
      <div class="business-hero__count"><strong>{{ rows.length }}</strong><span>评估单</span></div>
    </header>

    <div class="business-stats assessment-stats">
      <div>
        <span>评估总数</span>
        <strong>{{ stats.total }}</strong>
        <small>当前筛选范围</small>
      </div>
      <div>
        <span>高风险</span>
        <strong>{{ stats.highRisk }}</strong>
        <small>危害等级 III 及以上</small>
      </div>
      <div>
        <span>平均风险指数</span>
        <strong>{{ stats.avgRisk }}</strong>
        <small>按评估记录均值</small>
      </div>
      <div>
        <span>待调整</span>
        <strong>{{ stats.pending }}</strong>
        <small>仍为 AI 自动结论</small>
      </div>
    </div>

    <section class="business-panel">
      <div class="business-panel__heading">
        <div><h2>评估记录</h2><p>查看定级、风险指数与成因建议，必要时人工修正</p></div>
      </div>
      <div class="toolbar business-toolbar">
        <el-select v-model="level" clearable placeholder="危害等级" style="width:150px" @change="load">
          <el-option v-for="l in levels" :key="l.level" :label="`${l.code}级 ${l.name}`" :value="l.level" />
        </el-select>
        <el-button :icon="Refresh" @click="load">刷新</el-button>
        <span class="muted">评估结论由规则引擎 + 养护知识库生成，决策人员可人工修正（留痕）</span>
      </div>

      <div v-if="loadError" class="crud-error">评估数据加载失败 <el-button link type="primary" @click="load">重试</el-button></div>

      <el-table :data="rows" v-loading="loading" class="business-table">
        <el-table-column label="关联病害" min-width="180">
          <template #default="{ row }">
            <div class="cell-main">{{ row.detection_id ? `检测目标 #${row.detection_id}` : '未关联检测' }}</div>
            <div class="cell-sub">评估编号 #{{ row.id }}</div>
          </template>
        </el-table-column>
        <el-table-column label="风险指数" min-width="210">
          <template #default="{ row }">
            <div class="meter">
              <div class="meter__track">
                <span :style="{ width: riskPercent(row.risk_index) + '%' }"></span>
              </div>
              <b>{{ row.risk_index != null ? Number(row.risk_index).toFixed(1) : '-' }}</b>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="风险等级" width="120">
          <template #default="{ row }">
            <span v-if="row.level" class="level-pill" :class="`level-${row.level}`">
              {{ levelCode(row.level) }}级 {{ levelName(row.level) }}
            </span>
            <span v-else class="level-pill level-0">未定级</span>
          </template>
        </el-table-column>
        <el-table-column label="评估来源" width="120">
          <template #default="{ row }">
            <span class="source-tag" :class="row.source === 'manual' ? 'is-manual' : 'is-auto'">
              {{ row.source === 'manual' ? '人工调整' : 'AI 生成' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="评估时间" width="150">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button link @click="showDetail(row)">详情</el-button>
            <el-button v-if="auth.can('assessment:write')" link type="primary" @click="openAdjust(row)">人工修正</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <div class="business-empty">
            <span>◇</span>
            <b>暂无评估记录</b>
            <p>在检测结果中生成危害评估后，评估单会在此按风险等级排列</p>
          </div>
        </template>
      </el-table>
      <div class="business-panel__footer">显示 {{ rows.length }} 条评估 <span>人工修正会保留操作留痕</span></div>
    </section>

    <el-dialog v-model="detailVisible" title="评估详情" width="min(760px, 94vw)">
      <div v-if="cur" class="detail">
        <dl class="detail__meta">
          <div><dt>评估编号</dt><dd>#{{ cur.id }}</dd></div>
          <div><dt>关联检测</dt><dd>{{ cur.detection_id ? `#${cur.detection_id}` : '未关联' }}</dd></div>
          <div><dt>风险等级</dt><dd>{{ cur.level ? `${levelCode(cur.level)}级 ${levelName(cur.level)}` : '未定级' }}</dd></div>
          <div><dt>风险指数</dt><dd>{{ cur.risk_index != null ? Number(cur.risk_index).toFixed(1) : '-' }}</dd></div>
          <div><dt>评估来源</dt><dd>{{ cur.source === 'manual' ? '人工调整' : 'AI 生成' }}</dd></div>
          <div><dt>评估时间</dt><dd>{{ formatTime(cur.created_at) }}</dd></div>
          <div><dt>估算单价</dt><dd>{{ costText(cur.est_cost) }}</dd></div>
        </dl>

        <div v-if="hasDimensions(cur)" class="dims">
          <h3>维度评分</h3>
          <div v-for="d in DIMENSIONS" :key="d.key" class="dim">
            <span class="dim__label">{{ d.label }}</span>
            <div class="dim__track">
              <span :style="{ width: dimPercent(cur, d.key) + '%' }"></span>
            </div>
            <b>{{ dimText(cur, d.key) }}</b>
          </div>
        </div>

        <div class="detail__text">
          <h3>成因分析</h3>
          <p>{{ cur.cause_analysis || '暂无成因分析' }}</p>
        </div>
        <div class="detail__text">
          <h3>处置建议</h3>
          <p>{{ cur.suggestion || '暂无处置建议' }}</p>
        </div>
      </div>
    </el-dialog>

    <el-dialog v-model="adjustVisible" title="人工修正评估" width="min(520px, 94vw)">
      <el-form :model="adjustForm" label-width="96px">
        <el-form-item label="风险等级" required>
          <el-select v-model="adjustForm.level" style="width:100%" placeholder="请选择危害等级">
            <el-option v-for="l in levels" :key="l.level" :label="`${l.code}级 ${l.name}`" :value="l.level" />
          </el-select>
        </el-form-item>
        <el-form-item label="处置建议">
          <el-input v-model="adjustForm.suggestion" type="textarea" :rows="4" />
        </el-form-item>
        <el-form-item label="估算单价">
          <el-input v-model="adjustForm.est_cost" type="number" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="adjustVisible = false">取消</el-button>
        <el-button type="primary" @click="submitAdjust">保存修正</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { metaApi } from '@/api'
import { assessmentsApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const rows = ref([])
const levels = ref([])
const level = ref(null)
const loading = ref(false)
const loadError = ref(false)
const detailVisible = ref(false)
const adjustVisible = ref(false)
const cur = ref(null)
const adjustForm = reactive({ id: null, level: null, suggestion: '', est_cost: null })

const DIMENSIONS = [
  { key: 'severity', label: '严重度' },
  { key: 'extent', label: '影响范围' },
  { key: 'development', label: '发展性' },
  { key: 'urgency', label: '紧迫性' },
]

const levelCode = (l) => (levels.value.find((x) => x.level === l) || {}).code || '-'
const levelName = (l) => (levels.value.find((x) => x.level === l) || {}).name || ''

const stats = computed(() => {
  const total = rows.value.length
  const risks = rows.value.map((r) => Number(r.risk_index)).filter((v) => Number.isFinite(v))
  return {
    total,
    highRisk: rows.value.filter((r) => Number(r.level) >= 3).length,
    avgRisk: risks.length ? (risks.reduce((a, b) => a + b, 0) / risks.length).toFixed(1) : '-',
    pending: rows.value.filter((r) => r.source !== 'manual').length,
  }
})

function riskPercent(value) {
  const num = Number(value)
  if (!Number.isFinite(num) || num <= 0) return 0
  return Math.max(0, Math.min(100, num <= 10 ? num * 10 : num))
}

function costText(value) {
  const num = Number(value)
  return Number.isFinite(num) ? `¥ ${num.toFixed(2)}` : '-'
}

const hasDimensions = (row) => row && row.dimensions && DIMENSIONS.some((d) => Number.isFinite(Number(row.dimensions[d.key])))

function dimValue(row, key) {
  const value = row && row.dimensions ? Number(row.dimensions[key]) : NaN
  return Number.isFinite(value) ? value : null
}

const dimPercent = (row, key) => {
  const value = dimValue(row, key)
  return value == null ? 0 : Math.max(0, Math.min(100, (value / 5) * 100))
}

const dimText = (row, key) => {
  const value = dimValue(row, key)
  return value == null ? '-' : `${value} / 5`
}

function formatTime(value) {
  if (!value) return '-'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

async function load() {
  loading.value = true
  try {
    rows.value = await assessmentsApi.list(level.value ? { level: level.value } : undefined)
    loadError.value = false
  } catch {
    rows.value = []
    loadError.value = true
  } finally {
    loading.value = false
  }
}

function showDetail(row) {
  cur.value = row
  detailVisible.value = true
}

function openAdjust(row) {
  adjustForm.id = row.id
  adjustForm.level = row.level
  adjustForm.suggestion = row.suggestion || ''
  adjustForm.est_cost = row.est_cost
  adjustVisible.value = true
}

async function submitAdjust() {
  if (!adjustForm.level) return ElMessage.warning('请选择风险等级')
  try {
    await assessmentsApi.adjust(adjustForm.id, {
      level: adjustForm.level,
      suggestion: adjustForm.suggestion,
      est_cost: adjustForm.est_cost === '' || adjustForm.est_cost == null ? null : Number(adjustForm.est_cost),
    })
    ElMessage.success('评估已修正并留痕')
    adjustVisible.value = false
    load()
  } catch { /* 请求层已提示错误 */ }
}

onMounted(async () => {
  levels.value = await metaApi.levels()
  load()
})
</script>

<style scoped>
.assessment-stats { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.cell-main { color: #e5f7ff; font-weight: 600; }
.cell-sub { margin-top: 3px; color: #6d90a6; font-size: 11px; }
.meter { display: flex; align-items: center; gap: 10px; }
.meter__track { flex: 1; height: 6px; border-radius: 3px; overflow: hidden; background: #123049; }
.meter__track span { display: block; height: 100%; border-radius: 3px; background: linear-gradient(90deg, #35d8a5, #ffcf5c 55%, #ff5f78); }
.meter b { color: #bcd9e8; font-size: 11px; font-weight: 600; white-space: nowrap; }
.level-pill { display: inline-flex; padding: 2px 9px; border-radius: 10px; font-size: 11px; line-height: 18px; white-space: nowrap; }
.level-4 { color: #ff8b9c; background: rgba(255, 95, 120, .15); }
.level-3 { color: #ffbf83; background: rgba(255, 157, 77, .15); }
.level-2 { color: #ffdd8c; background: rgba(255, 207, 92, .14); }
.level-1 { color: #6fe8c2; background: rgba(53, 216, 165, .14); }
.level-0 { color: #9fb6c6; background: rgba(127, 157, 177, .13); }
.source-tag { display: inline-flex; padding: 2px 9px; border-radius: 10px; font-size: 11px; line-height: 18px; white-space: nowrap; }
.source-tag.is-auto { color: #63e6ff; background: rgba(46, 211, 247, .12); }
.source-tag.is-manual { color: #ffc57c; background: rgba(255, 176, 84, .13); }
.detail { display: grid; gap: 16px; }
.detail__meta { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 9px 20px; margin: 0; }
.detail__meta > div { display: grid; grid-template-columns: 72px 1fr; gap: 10px; padding-bottom: 8px; border-bottom: 1px solid rgba(35, 80, 107, .5); }
.detail__meta dt { color: #789bb0; font-size: 11px; }
.detail__meta dd { margin: 0; color: #d9eef9; font-size: 12px; word-break: break-all; }
.dims { padding: 14px 16px; border: 1px solid #21445f; border-radius: 9px; background: rgba(9, 30, 47, .6); }
.dims h3, .detail__text h3 { margin: 0 0 10px; font-size: 12px; color: #9dc4d8; letter-spacing: .5px; }
.dim { display: grid; grid-template-columns: 70px 1fr 56px; gap: 12px; align-items: center; margin-bottom: 9px; }
.dim:last-child { margin-bottom: 0; }
.dim__label { color: #8fb1c5; font-size: 11px; }
.dim__track { height: 7px; border-radius: 4px; overflow: hidden; background: #123049; }
.dim__track span { display: block; height: 100%; border-radius: 4px; background: linear-gradient(90deg, #2ecdf5, #5b8cff); }
.dim b { color: #d3eaf5; font-size: 11px; font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }
.detail__text { padding: 13px 16px; border: 1px solid #21445f; border-radius: 9px; background: rgba(9, 30, 47, .6); }
.detail__text p { margin: 0; color: #bcd7e5; font-size: 12px; line-height: 1.7; white-space: pre-wrap; }
@media (max-width: 1100px) {
  .assessment-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 760px) {
  .assessment-stats { grid-template-columns: 1fr; }
  .dim { grid-template-columns: 60px 1fr 48px; gap: 8px; }
}
</style>

<style scoped>
.assessment-hero {
  position: relative;
  overflow: hidden;
  background:
    radial-gradient(circle at 74% 28%, rgba(53, 230, 164, .10), transparent 48%),
    linear-gradient(120deg, #081a22, #0b2230 58%, #071620);
}
.assessment-hero > div:not(.assessment-fx) { position: relative; z-index: 2; }
.assessment-fx { position: absolute; inset: 0; z-index: 0; pointer-events: none; overflow: hidden; }
.assessment-fx__gauge {
  position: absolute;
  left: 48%;
  top: 50%;
  width: 220px;
  transform: translateY(-50%);
  opacity: .55;
  overflow: visible;
}
.assessment-fx__risk { animation: assessment-arc 5.2s ease-in-out infinite; }
.assessment-fx__needle {
  transform-box: view-box;
  transform-origin: 110px 110px;
  animation: assessment-needle 6s ease-in-out infinite;
}
.assessment-fx__strip {
  position: absolute;
  left: 0;
  bottom: 9px;
  width: 42%;
  height: 3px;
  border-radius: 2px;
  background: linear-gradient(90deg, #35e6a4, #ffc861 52%, #ff6b6b);
  opacity: 0;
  animation: assessment-strip 8s linear infinite;
}
@keyframes assessment-arc {
  0% { stroke-dashoffset: 184; }
  62%, 100% { stroke-dashoffset: 0; }
}
@keyframes assessment-needle {
  0%, 100% { transform: rotate(-40deg); }
  50% { transform: rotate(40deg); }
}
@keyframes assessment-strip {
  0% { transform: translateX(-100%); opacity: 0; }
  12% { opacity: .75; }
  88% { opacity: .75; }
  100% { transform: translateX(250%); opacity: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .assessment-fx__risk,
  .assessment-fx__needle,
  .assessment-fx__strip { animation: none; }
  .assessment-fx__risk { stroke-dashoffset: 0; }
  .assessment-fx__needle { transform: rotate(0deg); }
  .assessment-fx__strip { opacity: .6; transform: none; }
}
@media (max-width: 900px) {
  .assessment-fx__gauge,
  .assessment-fx__strip { display: none; }
}
</style>
