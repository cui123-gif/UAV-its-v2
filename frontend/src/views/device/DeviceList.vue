<template>
  <div class="business-page">
    <header class="business-hero device-hero">
      <div class="device-fx" aria-hidden="true">
        <svg class="device-fx__swarm" viewBox="0 0 600 140" preserveAspectRatio="xMidYMid meet">
          <path class="device-fx__links" d="M110 100 L250 54 L380 86 L512 44" />
          <g class="device-fx__node" style="--d: 0s">
            <circle class="device-fx__pulse" cx="110" cy="100" r="7" />
            <circle class="device-fx__dot" cx="110" cy="100" r="3.4" />
          </g>
          <g class="device-fx__node" style="--d: .7s">
            <circle class="device-fx__pulse" cx="250" cy="54" r="7" />
            <circle class="device-fx__dot" cx="250" cy="54" r="3.4" />
          </g>
          <g class="device-fx__node" style="--d: 1.4s">
            <circle class="device-fx__pulse" cx="380" cy="86" r="7" />
            <circle class="device-fx__dot" cx="380" cy="86" r="3.4" />
          </g>
          <g class="device-fx__node" style="--d: 2.1s">
            <circle class="device-fx__pulse" cx="512" cy="44" r="7" />
            <circle class="device-fx__dot" cx="512" cy="44" r="3.4" />
          </g>
        </svg>
      </div>
      <div>
        <span class="business-hero__eyebrow">UAV-ITS / DEVICE FLEET</span>
        <h1>无人机设备管理</h1>
        <p>维护无人机在册台账，掌握设备型号、运行状态与续航能力，为航线规划、巡检任务和机队调度提供统一依据。</p>
      </div>
      <div class="business-hero__count device-hero__count">
        <strong>{{ rows.length }}</strong>
        <span>在册设备</span>
        <div class="device-hero__readings">
          <div><b>{{ statusCounts.idle }}</b><small>空闲</small></div>
          <div><b>{{ statusCounts.maintenance }}</b><small>维护</small></div>
          <div><b>{{ avgEndurance }}</b><small>平均续航</small></div>
        </div>
      </div>
    </header>

    <section class="business-stats device-status-strip">
      <div v-for="s in STATUS_META" :key="s.value" class="device-status-strip__item" :class="`is-${s.value}`">
        <div class="device-status-strip__head">
          <span>{{ s.label }}</span>
          <b>{{ statusCounts[s.value] }}</b>
        </div>
        <div class="device-status-strip__track">
          <span :style="{ width: statusPercent(statusCounts[s.value]) }"></span>
        </div>
        <small>占比 {{ statusPercent(statusCounts[s.value]) }} · 共 {{ rows.length }} 台</small>
      </div>
    </section>

    <section class="business-panel">
      <div class="business-panel__heading">
        <div><h2>设备台账</h2><p>按运行状态筛选机队，卡片展示续航与维护信息</p></div>
        <span class="device-total">共 {{ rows.length }} 台</span>
      </div>

      <div class="device-toolbar">
        <div class="device-filters">
          <button v-for="f in filters" :key="f.value" type="button" class="device-chip"
                  :class="{ 'is-active': filter === f.value }" @click="filter = f.value">
            {{ f.label }}<b>{{ filterCount(f.value) }}</b>
          </button>
        </div>
        <div class="device-toolbar__actions">
          <el-button v-if="canWrite" type="primary" :icon="Plus" @click="openForm()">新增设备</el-button>
          <el-button :icon="Refresh" @click="load">刷新</el-button>
        </div>
      </div>

      <div v-if="loadError" class="crud-error">设备数据加载失败 <el-button link type="primary" @click="load">重试</el-button></div>

      <div v-loading="loading" class="device-grid-wrap">
        <div v-if="filteredRows.length" class="device-grid">
          <article v-for="row in filteredRows" :key="row.id" class="device-card"
                   :class="[statusClass(row.status), { 'is-overdue': isOverdue(row) }]">
            <header class="device-card__head">
              <span class="device-card__code">{{ row.code || '未编号' }}</span>
              <span class="device-pill" :class="statusClass(row.status)">{{ statusLabel(row.status) }}</span>
            </header>

            <h3 class="device-card__name">{{ row.name || '未命名设备' }}</h3>
            <p class="device-card__meta">
              <span>{{ row.model || '未填型号' }}</span>
              <i>·</i>
              <span>SN {{ row.sn || '—' }}</span>
            </p>

            <div class="device-endurance">
              <div class="device-endurance__label">
                <span>续航上限</span>
                <b>{{ enduranceText(row) }}</b>
              </div>
              <div class="device-endurance__track">
                <span :style="{ width: endurancePercent(row) }"></span>
              </div>
            </div>

            <div v-if="taskCount(row) !== null" class="device-card__row">
              <span>累计任务</span><b>{{ taskCount(row) }} 次</b>
            </div>

            <div v-if="row.last_maintain_at" class="device-card__row" :class="{ 'is-overdue': isOverdue(row) }"
                 :title="`按 ${MAINTENANCE_CYCLE_DAYS} 天维护周期计算`">
              <span>最近维护</span>
              <b>
                {{ row.last_maintain_at }}
                <em v-if="isOverdue(row)">已超期 {{ overdueDays(row) }} 天</em>
              </b>
            </div>

            <p v-if="row.remark" class="device-card__remark">{{ row.remark }}</p>

            <footer v-if="canWrite" class="device-card__actions">
              <el-button link type="primary" @click="openForm(row)">编辑</el-button>
              <el-button link type="danger" @click="onDelete(row)">删除</el-button>
            </footer>
          </article>
        </div>

        <div v-else class="business-empty">
          <span>◇</span>
          <b>{{ rows.length ? '没有符合筛选的设备' : '暂无无人机设备' }}</b>
          <p>{{ rows.length ? '请切换状态筛选后重试' : '请按实际在册机队录入设备编号、型号与续航信息' }}</p>
          <el-button v-if="!rows.length && canWrite" type="primary" plain @click="openForm()">新增设备</el-button>
        </div>
      </div>

      <div class="business-panel__footer">显示 {{ filteredRows.length }} 台设备 <span>数据仅来自当前系统</span></div>
    </section>

    <el-dialog v-model="visible" :title="`${form.id ? '编辑' : '新增'}设备`" width="min(520px, 94vw)">
      <el-form :model="form" label-width="100px">
        <el-form-item v-for="f in fields" :key="f.prop" :label="f.label" :required="f.required">
          <el-select v-if="f.type === 'select'" v-model="form[f.prop]" style="width:100%"
                     :placeholder="'请选择' + f.label">
            <el-option v-for="o in f.options" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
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
import { devicesApi } from '@/api/business'
import { prepareCrudPayload } from '@/components/crudForm'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const rows = ref([])
const loading = ref(false)
const loadError = ref(false)
const filter = ref('all')
const visible = ref(false)
const form = reactive({})

const canWrite = computed(() => auth.can('base:write'))

const STATUS_META = [
  { value: 'idle', label: '空闲' },
  { value: 'flying', label: '飞行中' },
  { value: 'maintenance', label: '维护中' },
  { value: 'retired', label: '已退役' },
]

const fields = [
  { prop: 'code', label: '设备编号', required: true },
  { prop: 'name', label: '设备名称', required: true },
  { prop: 'model', label: '型号' },
  { prop: 'sn', label: '序列号' },
  { prop: 'status', label: '状态', type: 'select', options: STATUS_META },
  { prop: 'max_endurance_min', label: '续航(分钟)', type: 'number' },
  { prop: 'remark', label: '备注', type: 'textarea' },
]

const MAINTENANCE_CYCLE_DAYS = 90
const DAY_MS = 24 * 60 * 60 * 1000

const statusCounts = computed(() => {
  const counts = { idle: 0, flying: 0, maintenance: 0, retired: 0 }
  rows.value.forEach((row) => {
    if (counts[row.status] !== undefined) counts[row.status] += 1
  })
  return counts
})

const avgEndurance = computed(() => {
  const values = rows.value
    .map((row) => Number(row.max_endurance_min))
    .filter((value) => Number.isFinite(value) && value > 0)
  if (!values.length) return '—'
  return `${Math.round(values.reduce((sum, value) => sum + value, 0) / values.length)} min`
})

const maxEndurance = computed(() => Math.max(0, ...rows.value.map((row) => Number(row.max_endurance_min) || 0)))

const hasMaintainInfo = computed(() => rows.value.some((row) => row.last_maintain_at))

const filters = computed(() => {
  const list = [{ value: 'all', label: '全部' }, ...STATUS_META]
  if (hasMaintainInfo.value) list.push({ value: 'overdue', label: '维护超期' })
  return list
})

const filteredRows = computed(() => {
  if (filter.value === 'all') return rows.value
  if (filter.value === 'overdue') return rows.value.filter(isOverdue)
  return rows.value.filter((row) => row.status === filter.value)
})

function statusPercent(count) {
  if (!rows.value.length) return '0%'
  return `${Math.round((count / rows.value.length) * 100)}%`
}

function filterCount(value) {
  if (value === 'all') return rows.value.length
  if (value === 'overdue') return rows.value.filter(isOverdue).length
  return rows.value.filter((row) => row.status === value).length
}

function statusClass(value) {
  return STATUS_META.some((s) => s.value === value) ? `is-${value}` : 'is-unknown'
}

function statusLabel(value) {
  return (STATUS_META.find((s) => s.value === value) || {}).label || value || '未知'
}

function enduranceText(row) {
  const value = Number(row.max_endurance_min)
  return Number.isFinite(value) && value > 0 ? `${value} min` : '未录入'
}

function endurancePercent(row) {
  const value = Number(row.max_endurance_min) || 0
  if (!value || !maxEndurance.value) return '0%'
  return `${Math.max(6, Math.round((value / maxEndurance.value) * 100))}%`
}

function taskCount(row) {
  const value = row.task_count ?? row.total_tasks ?? row.task_total
  if (value === undefined || value === null || value === '') return null
  const count = Number(value)
  return Number.isFinite(count) ? count : null
}

function parseDate(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(value || ''))
  if (!match) return null
  return Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
}

function overdueDays(row) {
  const maintainedAt = parseDate(row.last_maintain_at)
  if (maintainedAt === null) return 0
  const now = new Date()
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  const elapsed = Math.floor((today - maintainedAt) / DAY_MS)
  return Math.max(0, elapsed - MAINTENANCE_CYCLE_DAYS)
}

function isOverdue(row) {
  return Boolean(row.last_maintain_at) && overdueDays(row) > 0
}

async function load() {
  loading.value = true
  try {
    rows.value = await devicesApi.list()
    loadError.value = false
    if (filter.value === 'overdue' && !hasMaintainInfo.value) filter.value = 'all'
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
  if (!row) form.status = 'idle'
  visible.value = true
}

async function submit() {
  const result = prepareCrudPayload(form, fields)
  if (result.error) return ElMessage.warning(result.error)
  try {
    if (form.id) await devicesApi.update(form.id, result.data)
    else await devicesApi.create(result.data)
    ElMessage.success('保存成功')
    visible.value = false
    await load()
  } catch { /* 请求层已提示错误 */ }
}

async function onDelete(row) {
  await ElMessageBox.confirm(`确认删除「${row.name || row.code || row.id}」？`, '二次确认',
    { type: 'warning' }).then(async () => {
    try {
      await devicesApi.remove(row.id)
      ElMessage.success('已删除')
      load()
    } catch { /* 请求层已提示错误 */ }
  }).catch(() => {})
}

onMounted(load)
</script>

<style scoped>
.device-hero__count { min-width: 168px; }
.device-hero__readings { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; margin-top: 10px; padding-top: 9px; border-top: 1px solid #2b6480; }
.device-hero__readings > div { min-width: 0; text-align: center; }
.device-hero__readings b { display: block; color: #d9f6ff; font-size: 13px; font-weight: 700; white-space: nowrap; }
.device-hero__readings small { display: block; margin-top: 2px; color: #7ba7bb; font-size: 10px; white-space: nowrap; }

.device-status-strip { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.device-status-strip__item { position: relative; overflow: hidden; }
.device-status-strip__head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.device-status-strip__head span { color: #8fb3c6; font-size: 11px; }
.device-status-strip__head b { color: #eaf9ff; font-size: 23px; }
.device-status-strip__track { height: 6px; margin: 10px 0 8px; border-radius: 3px; overflow: hidden; background: #0c273d; }
.device-status-strip__track span { display: block; height: 100%; border-radius: 3px; transition: width .35s ease; }
.device-status-strip__item small { display: block; color: #587f98; font-size: 10px; }
.device-status-strip__item.is-idle .device-status-strip__track span { background: linear-gradient(90deg, #2ecdf5, #46e2a8); }
.device-status-strip__item.is-flying .device-status-strip__track span { background: linear-gradient(90deg, #5b8cff, #63e6ff); }
.device-status-strip__item.is-maintenance .device-status-strip__track span { background: linear-gradient(90deg, #ff9d4d, #ffb054); }
.device-status-strip__item.is-retired .device-status-strip__track span { background: linear-gradient(90deg, #6f8a9c, #9db3c2); }

.device-total { color: #85aec3; font-size: 11px; letter-spacing: .5px; }
.device-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 16px; }
.device-filters { display: flex; flex-wrap: wrap; gap: 8px; }
.device-chip { display: inline-flex; align-items: center; gap: 6px; padding: 5px 12px; border: 1px solid #28536f; border-radius: 14px; background: #103049; color: #9dbfd1; font-size: 12px; line-height: 18px; cursor: pointer; transition: border-color .2s ease, color .2s ease, background .2s ease; }
.device-chip b { color: #6f96ab; font-size: 11px; font-weight: 600; font-variant-numeric: tabular-nums; }
.device-chip:hover { border-color: #3a7d9b; color: #d6edf7; }
.device-chip.is-active { border-color: #3ec6e6; background: rgba(62, 198, 230, .14); color: #dffaff; box-shadow: 0 0 0 1px rgba(62, 198, 230, .28) inset; }
.device-chip.is-active b { color: #63e6ff; }

.device-grid-wrap { min-height: 180px; }
.device-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; }
.device-card { position: relative; display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px 17px 13px; border: 1px solid #22475f; border-radius: 11px; background: linear-gradient(155deg, #102b42, #0a1f33 78%); overflow: hidden; transition: transform .22s ease, border-color .22s ease, box-shadow .22s ease; }
.device-card:hover { transform: translateY(-2px); border-color: #32748f; box-shadow: 0 14px 28px rgba(0, 0, 0, .28); }
.device-card__head { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.device-card__code { color: #7fb9cf; font-size: 11px; letter-spacing: .6px; font-variant-numeric: tabular-nums; }
.device-card__name { margin: 0; color: #e8f9ff; font-size: 15px; font-weight: 700; line-height: 1.35; word-break: break-all; }
.device-card__meta { display: flex; align-items: center; gap: 6px; margin: -4px 0 0; color: #7296ab; font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.device-card__meta i { color: #3f6479; font-style: normal; }
.device-endurance__label { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 6px; }
.device-endurance__label span { color: #7c9fb3; font-size: 11px; }
.device-endurance__label b { color: #cfeaf7; font-size: 12px; font-weight: 600; font-variant-numeric: tabular-nums; }
.device-endurance__track { height: 5px; border-radius: 3px; overflow: hidden; background: #0b2539; }
.device-endurance__track span { display: block; height: 100%; border-radius: 3px; background: linear-gradient(90deg, #2ecdf5, #5b8cff); transition: width .35s ease; }
.device-card__row { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; padding-top: 8px; border-top: 1px dashed #1e4157; color: #7c9fb3; font-size: 11px; }
.device-card__row b { color: #bcd9e8; font-size: 11px; font-weight: 600; text-align: right; }
.device-card__row em { margin-left: 5px; padding: 1px 6px; border-radius: 8px; background: rgba(255, 107, 129, .14); color: #ff8f9f; font-style: normal; font-size: 10px; white-space: nowrap; }
.device-card__row.is-overdue b { color: #ff9aa8; }
.device-card__remark { margin: 0; padding: 7px 9px; border-radius: 7px; background: #0b2437; color: #7e9fb2; font-size: 11px; line-height: 1.55; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.device-card__actions { display: flex; justify-content: flex-end; gap: 4px; margin-top: auto; padding-top: 8px; border-top: 1px solid #1c3c52; }

.device-pill { display: inline-flex; align-items: center; padding: 2px 10px; border-radius: 10px; font-size: 11px; line-height: 18px; white-space: nowrap; }
.device-pill.is-idle { color: #46e2a8; background: rgba(70, 226, 168, .13); border: 1px solid rgba(70, 226, 168, .32); }
.device-pill.is-flying { color: #63e6ff; background: rgba(76, 201, 240, .14); border: 1px solid rgba(76, 201, 240, .36); }
.device-pill.is-maintenance { color: #ffc57c; background: rgba(255, 176, 84, .13); border: 1px solid rgba(255, 176, 84, .34); }
.device-pill.is-retired { color: #9db3c2; background: rgba(157, 179, 194, .13); border: 1px solid rgba(157, 179, 194, .28); }
.device-pill.is-unknown { color: #9db3c2; background: rgba(157, 179, 194, .12); border: 1px solid rgba(157, 179, 194, .26); }

.device-card.is-idle { box-shadow: 0 0 0 1px rgba(70, 226, 168, .06) inset; }
.device-card.is-flying { border-color: rgba(76, 201, 240, .42); animation: device-breathe 3.4s ease-in-out infinite; }
.device-card.is-maintenance { border-color: rgba(255, 176, 84, .34); }
.device-card.is-retired { opacity: .84; }
.device-card.is-overdue { border-color: rgba(255, 107, 129, .42); }

.device-card.is-flying::after { content: ''; position: absolute; top: 0; bottom: 0; left: 0; width: 60%; background: linear-gradient(105deg, transparent 20%, rgba(76, 201, 240, .16) 46%, rgba(99, 230, 255, .3) 50%, rgba(76, 201, 240, .16) 54%, transparent 80%); transform: translateX(-160%); animation: device-sweep 2.8s linear infinite; pointer-events: none; }

@keyframes device-sweep {
  from { transform: translateX(-160%); }
  to { transform: translateX(320%); }
}

@keyframes device-breathe {
  0%, 100% { box-shadow: 0 0 0 1px rgba(76, 201, 240, .12) inset, 0 0 14px rgba(76, 201, 240, .06); }
  50% { box-shadow: 0 0 0 1px rgba(76, 201, 240, .3) inset, 0 0 22px rgba(76, 201, 240, .16); }
}

@media (prefers-reduced-motion: reduce) {
  .device-card.is-flying { animation: none; }
  .device-card.is-flying::after { animation: none; opacity: .5; transform: translateX(0); }
}

@media (max-width: 1100px) {
  .device-status-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 760px) {
  .device-hero__count { display: none; }
  .device-status-strip { grid-template-columns: 1fr; }
  .device-toolbar__actions { width: 100%; }
  .device-grid { grid-template-columns: 1fr; }
}
</style>

<style scoped>
/* ---- 设备机队：编队链路 + 信号脉冲 ---- */
.device-hero {
  position: relative;
  overflow: hidden;
  min-height: 148px;
  background:
    radial-gradient(circle at 74% 16%, rgba(53, 214, 255, .16), transparent 46%),
    radial-gradient(circle at 10% 130%, rgba(43, 122, 255, .14), transparent 55%),
    linear-gradient(118deg, #061c2b 0%, #082a3d 54%, #04131e 100%);
}
.device-hero::after {
  content: '';
  position: absolute;
  left: 4%;
  right: 3%;
  bottom: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(53, 214, 255, .45), transparent);
}
.device-hero > div:not(.device-fx) { position: relative; z-index: 2; }
.device-fx {
  position: absolute;
  inset: 0;
  z-index: 0;
  overflow: hidden;
  pointer-events: none;
}
.device-fx__swarm {
  position: absolute;
  right: 2%;
  top: 0;
  width: 48%;
  height: 100%;
  opacity: .85;
}
.device-fx__links {
  fill: none;
  stroke: rgba(53, 214, 255, .32);
  stroke-width: 1;
  stroke-dasharray: 5 6;
  animation: device-link 7s linear infinite;
}
@keyframes device-link { to { stroke-dashoffset: -44; } }
.device-fx__pulse {
  fill: none;
  stroke: rgba(53, 214, 255, .75);
  stroke-width: 1;
  transform-box: fill-box;
  transform-origin: center;
  animation: device-pulse 3.8s ease-out infinite;
  animation-delay: var(--d, 0s);
}
@keyframes device-pulse {
  0% { transform: scale(.55); opacity: .95; }
  100% { transform: scale(3.6); opacity: 0; }
}
.device-fx__dot {
  fill: #6ff0ff;
  filter: drop-shadow(0 0 5px rgba(53, 214, 255, .85));
  animation: device-dot 2.4s ease-in-out infinite;
}
@keyframes device-dot {
  0%, 100% { opacity: .6; }
  50% { opacity: 1; }
}
@media (max-width: 1000px) {
  .device-fx__swarm { width: 60%; right: -6%; opacity: .5; }
}
@media (prefers-reduced-motion: reduce) {
  .device-fx__links,
  .device-fx__pulse,
  .device-fx__dot { animation: none; }
}
</style>