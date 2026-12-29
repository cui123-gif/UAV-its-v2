<template>
  <div class="business-page">
    <header class="business-hero road-hero">
      <div class="road-fx" aria-hidden="true">
        <svg class="road-fx__map" viewBox="0 0 1200 160" preserveAspectRatio="xMidYMid slice">
          <path class="road-fx__edge" d="M-40 132 C 200 120 340 48 560 76 S 900 138 1240 40" />
          <path class="road-fx__edge road-fx__edge--2" d="M-40 148 C 200 136 340 64 560 92 S 900 154 1240 56" />
          <path class="road-fx__center" d="M-40 140 C 200 128 340 56 560 84 S 900 146 1240 48" />
          <circle class="road-fx__pile" cx="300" cy="80" r="2.6" />
          <circle class="road-fx__pile" cx="640" cy="98" r="2.6" style="animation-delay: .9s" />
          <circle class="road-fx__pile" cx="980" cy="86" r="2.6" style="animation-delay: 1.8s" />
        </svg>
      </div>
      <div>
        <span class="business-hero__eyebrow">UAV-ITS / ROAD ASSET</span>
        <h1>路段管理</h1>
        <p>维护道路基础台账，统一技术等级、桩号与里程口径，为航线规划、巡检任务和风险定位提供统一参照。</p>
      </div>
      <div class="business-hero__count"><strong>{{ rows.length }}</strong><span>在册路段</span></div>
    </header>

    <div class="business-stats road-stats">
      <div>
        <span>路段总数</span>
        <strong>{{ stats.total }}</strong>
        <small>当前台账记录</small>
      </div>
      <div>
        <span>总里程(km)</span>
        <strong>{{ stats.totalLength }}</strong>
        <small>按路段里程合计</small>
      </div>
      <div>
        <span>平均技术等级</span>
        <strong>{{ stats.avgClass }}</strong>
        <small>等级序号均值 1 高速 - 4 县道</small>
      </div>
      <div>
        <span>覆盖行政区数</span>
        <strong>{{ stats.regions }}</strong>
        <small>按所属区域去重</small>
      </div>
    </div>

    <section class="business-panel">
      <div class="business-panel__heading">
        <div><h2>技术等级分布</h2><p>按路段技术等级统计占比，辅助掌握路网结构</p></div>
        <span class="dist-total">合计 {{ rows.length }} 段</span>
      </div>

      <div v-if="classDist.length" class="dist">
        <div class="dist-bar">
          <span v-for="d in classDist" :key="d.label" :style="{ width: d.percent + '%', background: d.color }"
                :title="`${d.label} ${d.count} 段`"></span>
        </div>
        <div class="dist-legend">
          <div v-for="d in classDist" :key="d.label">
            <i :style="{ background: d.color }"></i>
            <b>{{ d.label }}</b>
            <span>{{ d.count }} 段 · {{ Math.round(d.percent) }}%</span>
          </div>
        </div>
      </div>
      <p v-else class="muted dist-empty">暂无技术等级数据，录入路段后将自动统计</p>

      <div class="business-panel__heading list-heading">
        <div><h2>路段台账</h2><p>按名称、编号或行政区检索路段基础信息</p></div>
      </div>
      <div class="toolbar business-toolbar">
        <el-input v-model="keyword" placeholder="搜索路段名称、编号或行政区" clearable class="business-search" />
        <el-button v-if="canWrite" type="primary" :icon="Plus" @click="openForm()">新增路段</el-button>
        <el-button :icon="Refresh" @click="load">刷新</el-button>
      </div>

      <div v-if="loadError" class="crud-error">路段数据加载失败 <el-button link type="primary" @click="load">重试</el-button></div>

      <el-table :data="displayRows" v-loading="loading" class="business-table">
        <el-table-column label="路段名称" min-width="220">
          <template #default="{ row }">
            <div class="cell-main">{{ row.name || '未命名路段' }}</div>
            <div class="cell-sub">编号 {{ row.code || '-' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="行政区" width="140">
          <template #default="{ row }">{{ row.region || '未标注' }}</template>
        </el-table-column>
        <el-table-column label="技术等级" width="110">
          <template #default="{ row }">
            <span class="grade-tag" :class="gradeClass(row.road_class)">{{ row.road_class || '未定级' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="里程" min-width="190">
          <template #default="{ row }">
            <div class="meter">
              <div class="meter__track"><span :style="{ width: lengthPercent(row) }"></span></div>
              <b>{{ lengthText(row) }}</b>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="线形点数" width="100">
          <template #default="{ row }">{{ row.geometry_points == null ? '—' : row.geometry_points }}</template>
        </el-table-column>
        <el-table-column label="桩号区间" width="190">
          <template #default="{ row }">
            <span class="stake">{{ row.start_stake || '—' }} ~ {{ row.end_stake || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <span class="status-pill" :class="row.status === 'disabled' ? 'is-off' : 'is-on'">
              {{ statusLabel(row.status) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column v-if="canWrite" label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openForm(row)">编辑</el-button>
            <el-button link type="danger" @click="onDelete(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <div class="business-empty">
            <span>◇</span>
            <b>{{ keyword ? '没有匹配的路段' : '暂无路段台账' }}</b>
            <p>{{ keyword ? '请调整搜索条件后重试' : '请按管养单位提供的路段台账录入真实数据' }}</p>
            <el-button v-if="!keyword && canWrite" type="primary" plain @click="openForm()">新增路段</el-button>
          </div>
        </template>
      </el-table>
      <div class="business-panel__footer">显示 {{ displayRows.length }} 条路段 <span>数据仅来自当前系统</span></div>
    </section>

    <el-dialog v-model="visible" :title="`${form.id ? '编辑' : '新增'}路段`" width="min(520px, 94vw)">
      <el-form :model="form" label-width="100px">
        <el-form-item v-for="f in fields" :key="f.prop" :label="f.label" :required="f.required">
          <el-select v-if="f.type === 'select'" v-model="form[f.prop]" style="width:100%"
                     :placeholder="'请选择' + f.label">
            <el-option v-for="o in f.options" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
          <el-input v-else-if="f.type === 'json'" v-model="form[f.prop]" type="textarea" :rows="4"
                    :placeholder="f.placeholder || '请输入 JSON'" />
          <el-input v-else v-model="form[f.prop]" :type="f.type || 'text'" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { roadsApi } from '@/api/business'
import { prepareCrudPayload } from '@/components/crudForm'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const rows = ref([])
const loading = ref(false)
const loadError = ref(false)
const keyword = ref('')
const visible = ref(false)
const form = reactive({})

const canWrite = computed(() => auth.can('base:write'))

const fields = [
  { prop: 'code', label: '路段编号', required: true },
  { prop: 'name', label: '路段名称', required: true },
  { prop: 'road_class', label: '技术等级', type: 'select', options: [
    { value: '高速', label: '高速' }, { value: '国道', label: '国道' },
    { value: '省道', label: '省道' }, { value: '县道', label: '县道' }] },
  { prop: 'start_stake', label: '起点桩号' },
  { prop: 'end_stake', label: '终点桩号' },
  { prop: 'length_km', label: '里程(km)', type: 'number' },
  { prop: 'geometry', label: '路段线形', type: 'json',
    placeholder: '粘贴 GeoJSON LineString，坐标顺序为 [经度, 纬度]（WGS-84）' },
  { prop: 'region', label: '所属区域' },
  { prop: 'status', label: '状态', type: 'select', options: [
    { value: 'in_use', label: '在用' }, { value: 'disabled', label: '停用' }] },
]

const CLASS_RANK = { 高速: 1, 一级: 1, 国道: 2, 二级: 2, 省道: 3, 三级: 3, 县道: 4, 四级: 4 }
const CLASS_COLORS = ['#2ed3f7', '#5b8cff', '#a06bff', '#ffb054', '#ff6b81', '#3ddc97', '#7f9db1']

const stats = computed(() => {
  const graded = rows.value.filter((r) => CLASS_RANK[r.road_class])
  const avg = graded.length
    ? graded.reduce((sum, r) => sum + CLASS_RANK[r.road_class], 0) / graded.length
    : null
  const regions = new Set(rows.value.map((r) => r.region).filter(Boolean))
  return {
    total: rows.value.length,
    totalLength: rows.value.reduce((sum, r) => sum + (Number(r.length_km) || 0), 0).toFixed(1),
    avgClass: avg == null ? '-' : avg.toFixed(1),
    regions: regions.size,
  }
})

const classDist = computed(() => {
  const counter = new Map()
  rows.value.forEach((r) => {
    const label = r.road_class || '未定级'
    counter.set(label, (counter.get(label) || 0) + 1)
  })
  const total = rows.value.length || 1
  return [...counter.entries()]
    .sort((a, b) => (CLASS_RANK[a[0]] || 99) - (CLASS_RANK[b[0]] || 99) || b[1] - a[1])
    .map(([label, count], index) => ({
      label,
      count,
      percent: Number(((count / total) * 100).toFixed(2)),
      color: CLASS_COLORS[index % CLASS_COLORS.length],
    }))
})

const displayRows = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return rows.value
  return rows.value.filter((row) => [row.name, row.code, row.region, row.road_class]
    .some((value) => String(value || '').toLowerCase().includes(kw)))
})

const maxLength = computed(() => Math.max(0, ...rows.value.map((r) => Number(r.length_km) || 0)))

function lengthPercent(row) {
  const value = Number(row.length_km) || 0
  if (!value || !maxLength.value) return '0%'
  return `${Math.max(4, Math.round((value / maxLength.value) * 100))}%`
}

function lengthText(row) {
  return row.length_km == null ? '-' : `${Number(row.length_km).toFixed(1)} km`
}

function gradeClass(value) {
  if (value === '高速' || value === '一级') return 'is-fast'
  if (value === '国道' || value === '二级') return 'is-national'
  if (value === '省道' || value === '三级') return 'is-provincial'
  if (value === '县道' || value === '四级') return 'is-county'
  return 'is-other'
}

function statusLabel(value) {
  if (value === 'in_use') return '在用'
  if (value === 'disabled') return '停用'
  return value || '未知'
}

async function load() {
  loading.value = true
  try {
    rows.value = await roadsApi.list()
    loadError.value = false
  } catch {
    rows.value = []
    loadError.value = true
  } finally {
    loading.value = false
  }
}

function openForm(row) {
  Object.keys(form).forEach((key) => delete form[key])
  Object.assign(form, row || {})
  visible.value = true
}

async function submit() {
  const result = prepareCrudPayload(form, fields)
  if (result.error) return ElMessage.warning(result.error)
  try {
    if (form.id) await roadsApi.update(form.id, result.data)
    else await roadsApi.create(result.data)
    ElMessage.success('保存成功')
    visible.value = false
    await load()
  } catch { /* 请求层已提示错误 */ }
}

async function onDelete(row) {
  await ElMessageBox.confirm(`确认删除「${row.name || row.code || row.id}」？`, '二次确认',
    { type: 'warning' }).then(async () => {
    try {
      await roadsApi.remove(row.id)
      ElMessage.success('已删除')
      load()
    } catch { /* 请求层已提示错误 */ }
  }).catch(() => {})
}

onMounted(load)
</script>

<style scoped>
.road-stats { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.dist-total { color: #85aec3; font-size: 11px; letter-spacing: .5px; }
.dist-bar { display: flex; height: 14px; border-radius: 7px; overflow: hidden; background: #102c44; }
.dist-bar span { display: block; height: 100%; transition: width .3s ease; }
.dist-bar span + span { border-left: 1px solid #091a2b; }
.dist-legend { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 8px 18px; margin-top: 13px; }
.dist-legend > div { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: 11px; color: #8db0c4; }
.dist-legend i { flex: 0 0 auto; width: 9px; height: 9px; border-radius: 3px; }
.dist-legend b { color: #daedf7; font-weight: 600; }
.dist-legend span { margin-left: auto; color: #6d92a9; white-space: nowrap; }
.dist-empty { margin: 4px 0 18px; }
.list-heading { margin-top: 20px; }
.cell-main { color: #e5f7ff; font-weight: 600; }
.cell-sub { margin-top: 3px; color: #6d90a6; font-size: 11px; }
.grade-tag { display: inline-flex; align-items: center; padding: 2px 9px; border: 1px solid transparent; border-radius: 10px; font-size: 11px; line-height: 18px; white-space: nowrap; }
.grade-tag.is-fast { color: #63e6ff; background: rgba(46, 211, 247, .12); border-color: rgba(46, 211, 247, .38); }
.grade-tag.is-national { color: #8cb4ff; background: rgba(91, 140, 255, .13); border-color: rgba(91, 140, 255, .38); }
.grade-tag.is-provincial { color: #c4a4ff; background: rgba(160, 107, 255, .13); border-color: rgba(160, 107, 255, .38); }
.grade-tag.is-county { color: #ffc57c; background: rgba(255, 176, 84, .12); border-color: rgba(255, 176, 84, .36); }
.grade-tag.is-other { color: #9fb6c6; background: rgba(127, 157, 177, .12); border-color: rgba(127, 157, 177, .3); }
.meter { display: flex; align-items: center; gap: 10px; }
.meter__track { flex: 1; height: 6px; border-radius: 3px; overflow: hidden; background: #123049; }
.meter__track span { display: block; height: 100%; border-radius: 3px; background: linear-gradient(90deg, #2ecdf5, #5b8cff); }
.meter b { color: #bcd9e8; font-size: 11px; font-weight: 600; white-space: nowrap; }
.stake { color: #a9c9da; font-size: 12px; font-variant-numeric: tabular-nums; }
.status-pill { display: inline-flex; align-items: center; padding: 2px 10px; border-radius: 10px; font-size: 11px; line-height: 18px; }
.status-pill.is-on { color: #46e2a8; background: rgba(70, 226, 168, .12); }
.status-pill.is-off { color: #9db3c2; background: rgba(157, 179, 194, .14); }
@media (max-width: 1100px) {
  .road-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 600px) {
  .road-stats { grid-template-columns: 1fr; }
}
</style>

<style scoped>
/* ---- 路段：蜿蜒公路流线 + 里程桩 ---- */
.road-hero {
  position: relative;
  overflow: hidden;
  min-height: 148px;
  background:
    radial-gradient(circle at 78% 82%, rgba(46, 230, 176, .12), transparent 46%),
    radial-gradient(circle at 12% 10%, rgba(37, 217, 255, .12), transparent 50%),
    linear-gradient(118deg, #041a1f 0%, #06292f 54%, #03131a 100%);
}
.road-hero::after {
  content: '';
  position: absolute;
  left: 4%;
  right: 3%;
  bottom: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(46, 230, 176, .4), transparent);
}
.road-hero > div:not(.road-fx) { position: relative; z-index: 2; }
.road-fx {
  position: absolute;
  inset: 0;
  z-index: 0;
  overflow: hidden;
  pointer-events: none;
}
.road-fx__map {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: .75;
}
.road-fx__edge {
  fill: none;
  stroke: rgba(96, 220, 245, .5);
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-dasharray: 7 6;
  animation: road-flow 10s linear infinite;
}
.road-fx__edge--2 {
  stroke: rgba(96, 220, 245, .26);
  animation-duration: 14s;
  animation-direction: reverse;
}
.road-fx__center {
  fill: none;
  stroke: rgba(178, 250, 255, .8);
  stroke-width: 1;
  stroke-dasharray: 15 13;
  animation: road-flow 5s linear infinite;
}
@keyframes road-flow { to { stroke-dashoffset: -120; } }
.road-fx__pile {
  fill: #6ff3cf;
  filter: drop-shadow(0 0 5px rgba(46, 230, 176, .8));
  animation: road-pile 2.8s ease-in-out infinite;
}
@keyframes road-pile {
  0%, 100% { opacity: .3; }
  50% { opacity: 1; }
}
@media (max-width: 1000px) {
  .road-fx__map { opacity: .45; }
}
@media (prefers-reduced-motion: reduce) {
  .road-fx__edge,
  .road-fx__center,
  .road-fx__pile { animation: none; }
}
</style>