<template>
  <div class="business-page device-page">
    <header class="business-hero device-hero">
      <div class="device-hero__intro">
        <span class="business-hero__eyebrow"><span class="device-live-dot"></span> UAV-ITS / FLEET COMMAND</span>
        <h1>无人机设备管理</h1>
        <p>统一登记多厂家机型、载荷与维护信息，巡检前快速核对设备状态和出勤条件。</p>
        <div class="device-hero__labels"><span>机队台账</span><span>任务关联</span><span>维护预警</span></div>
      </div>
      <div class="business-hero__count device-hero__count">
        <span class="device-hero__count-label">FLEET OVERVIEW / 在册总数</span>
        <strong>{{ loadError ? '—' : rows.length }}</strong>
        <span>台无人机设备</span>
        <div v-if="!loadError" class="device-hero__readings">
          <div><b>{{ statusCounts.idle }}</b><small>空闲</small></div>
          <div><b>{{ statusCounts.maintenance }}</b><small>维护</small></div>
          <div><b>{{ avgEndurance }}</b><small>平均续航</small></div>
        </div>
      </div>
    </header>

    <section v-if="!loadError" class="business-stats device-status-strip">
      <div v-for="s in STATUS_META" :key="s.value" class="device-status-strip__item" :class="`is-${s.value}`">
        <div class="device-status-strip__index">{{ s.code }} <span>●</span></div>
        <div class="device-status-strip__head">
          <span>{{ s.label }}</span>
          <b>{{ statusCounts[s.value] }}</b>
        </div>
        <div class="device-status-strip__track">
          <span :style="{ width: statusPercent(statusCounts[s.value]) }"></span>
        </div>
        <small>机队占比 {{ statusPercent(statusCounts[s.value]) }}</small>
      </div>
    </section>

    <section class="business-panel device-ledger">
      <div class="business-panel__heading">
        <div><span class="device-section-kicker">EQUIPMENT REGISTER / 设备档案</span><h2>机队设备台账</h2><p>按状态或厂家查找设备，核对载荷、责任人与维护计划</p></div>
        <span v-if="!loadError" class="device-total"><i></i> 已登记 {{ rows.length }} 台</span>
      </div>

      <div class="device-toolbar">
        <div v-if="!loadError" class="device-filters">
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
      <div v-if="!loadError" class="device-search">
        <el-input v-model="keyword" clearable placeholder="搜索编号、名称、型号或序列号" aria-label="搜索设备" />
        <el-select v-model="manufacturerFilter" aria-label="筛选厂家">
          <el-option label="全部厂家" value="all" />
          <el-option v-for="name in manufacturers" :key="name" :label="name" :value="name" />
        </el-select>
      </div>

      <div v-if="loadError" class="crud-error">设备数据加载失败 <el-button link type="primary" @click="load">重试</el-button></div>

      <div v-loading="loading" class="device-grid-wrap">
        <div v-if="!loadError && filteredRows.length" class="device-grid">
          <article v-for="row in filteredRows" :key="row.id" class="device-card"
                   :class="[statusClass(row.status), { 'is-overdue': isOverdue(row) }]">
            <header class="device-card__head">
              <span class="device-card__code">UAV / {{ row.code || '未编号' }}</span>
              <span class="device-pill" :class="statusClass(row.status)">{{ statusLabel(row.status) }}</span>
            </header>

            <div class="device-card__visual" aria-hidden="true">
              <span class="device-card__visual-caption">AIRCRAFT PROFILE</span>
              <svg class="device-card__aircraft" viewBox="0 0 220 104" fill="none">
                <circle cx="110" cy="52" r="42" class="device-card__radar" />
                <circle cx="110" cy="52" r="27" class="device-card__radar" />
                <path d="M66 29L91 44M154 29L129 44M66 75L91 60M154 75L129 60" class="device-card__arm" />
                <rect x="91" y="35" width="38" height="34" rx="12" class="device-card__body" />
                <path d="M101 42h18l5 14h-28l5-14Z" class="device-card__body-detail" />
                <path d="M104 69h12l-2 8h-8l-2-8Z" class="device-card__camera" />
                <circle cx="63" cy="27" r="11" class="device-card__rotor" /><circle cx="157" cy="27" r="11" class="device-card__rotor" />
                <circle cx="63" cy="77" r="11" class="device-card__rotor" /><circle cx="157" cy="77" r="11" class="device-card__rotor" />
                <path d="M45 15h12M163 15h12M45 89h12M163 89h12" class="device-card__tick" />
              </svg>
              <span class="device-card__visual-corner">{{ row.model || 'MODEL N/A' }}</span>
            </div>

            <h3 class="device-card__name">{{ row.name || '未命名设备' }}</h3>
            <p class="device-card__meta">
              <span v-if="row.manufacturer">{{ row.manufacturer }}</span>
              <i v-if="row.manufacturer">·</i>
              <span>{{ row.model || '未填型号' }}</span>
              <i>·</i>
              <span>SN {{ row.sn || '—' }}</span>
            </p>
            <div class="device-readiness" :class="readinessClass(row)">{{ readinessLabel(row) }}</div>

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
            <div class="device-card__row"><span>任务载荷</span><b>{{ row.payload || '未登记' }}</b></div>
            <div class="device-card__row"><span>保管责任人</span><b>{{ row.keeper || '未指定' }}</b></div>
            <div v-if="row.firmware_version" class="device-card__row"><span>固件版本</span><b>{{ row.firmware_version }}</b></div>

            <div v-if="row.last_maintain_at" class="device-card__row" :class="{ 'is-overdue': isOverdue(row) }"
                 :title="`按 ${maintenanceCycle(row)} 天维护周期计算`">
              <span>最近维护</span>
              <b>
                {{ row.last_maintain_at }}
                <em v-if="isOverdue(row)">已超期 {{ overdueDays(row) }} 天</em>
                <em v-else>下次 {{ nextMaintenance(row) }}</em>
              </b>
            </div>

            <p v-if="row.remark" class="device-card__remark">{{ row.remark }}</p>

            <footer v-if="canWrite" class="device-card__actions">
              <el-button link type="primary" @click="openForm(row)">编辑</el-button>
              <el-button link type="danger" @click="onDelete(row)">删除</el-button>
            </footer>
          </article>
        </div>

        <div v-else-if="!loadError && !loading" class="business-empty">
          <span>◇</span>
          <b>{{ rows.length ? '没有符合筛选的设备' : '暂无无人机设备' }}</b>
          <p>{{ rows.length ? '请调整状态、厂家或搜索条件' : '请按实际在册机队录入设备编号、型号与续航信息' }}</p>
          <el-button v-if="!rows.length && canWrite" type="primary" plain @click="openForm()">新增设备</el-button>
        </div>
      </div>

      <div v-if="!loadError" class="business-panel__footer">显示 {{ filteredRows.length }} 台设备 <span>数据仅来自当前系统</span></div>
    </section>

    <el-dialog v-model="visible" :title="`${form.id ? '编辑' : '新增'}设备`" width="min(520px, 94vw)">
      <el-form :model="form" label-width="100px">
        <el-form-item v-for="f in fields" :key="f.prop" :label="f.label" :required="f.required">
          <el-date-picker v-if="f.type === 'date'" v-model="form[f.prop]" type="date" value-format="YYYY-MM-DD" placeholder="请选择日期" style="width:100%" />
          <el-select v-else-if="f.type === 'select'" v-model="form[f.prop]" style="width:100%"
                     :placeholder="'请选择' + f.label">
            <el-option v-for="o in f.options" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
          <el-input v-else-if="f.type !== 'date'" v-model="form[f.prop]" :type="f.type || 'text'" />
        </el-form-item>
        <p class="device-form-note">状态由人工维护及任务流转更新；页面未接入无人机实时遥测。</p>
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
const keyword = ref('')
const manufacturerFilter = ref('all')
const visible = ref(false)
const form = reactive({})

const canWrite = computed(() => auth.can('base:write'))

const STATUS_META = [
  { value: 'idle', label: '空闲', code: '01 / READY' },
  { value: 'flying', label: '飞行中', code: '02 / ACTIVE' },
  { value: 'maintenance', label: '维护中', code: '03 / SERVICE' },
  { value: 'retired', label: '已退役', code: '04 / RETIRED' },
]

const fields = [
  { prop: 'code', label: '设备编号', required: true },
  { prop: 'name', label: '设备名称', required: true },
  { prop: 'model', label: '型号' },
  { prop: 'manufacturer', label: '厂家' },
  { prop: 'sn', label: '序列号' },
  { prop: 'payload', label: '任务载荷' },
  { prop: 'firmware_version', label: '固件版本' },
  { prop: 'keeper', label: '保管责任人' },
  { prop: 'status', label: '状态', type: 'select', options: STATUS_META },
  { prop: 'max_endurance_min', label: '续航(分钟)', type: 'number' },
  { prop: 'last_maintain_at', label: '最近维护', type: 'date' },
  { prop: 'maintenance_cycle_days', label: '维护周期(天)', type: 'number' },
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
const manufacturers = computed(() => [...new Set(rows.value.map((row) => row.manufacturer).filter(Boolean))].sort())

const filters = computed(() => {
  const list = [{ value: 'all', label: '全部' }, ...STATUS_META]
  if (hasMaintainInfo.value) list.push({ value: 'overdue', label: '维护超期' })
  return list
})

const filteredRows = computed(() => {
  const query = keyword.value.trim().toLocaleLowerCase()
  return rows.value.filter((row) => {
    if (filter.value === 'overdue' ? !isOverdue(row) : filter.value !== 'all' && row.status !== filter.value) return false
    if (manufacturerFilter.value !== 'all' && row.manufacturer !== manufacturerFilter.value) return false
    return !query || [row.code, row.name, row.model, row.sn].some((value) => String(value || '').toLocaleLowerCase().includes(query))
  })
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
  return Math.max(0, elapsed - maintenanceCycle(row))
}

function maintenanceCycle(row) {
  return Number(row.maintenance_cycle_days) > 0 ? Number(row.maintenance_cycle_days) : MAINTENANCE_CYCLE_DAYS
}

function nextMaintenance(row) {
  const maintainedAt = parseDate(row.last_maintain_at)
  return maintainedAt === null ? '—' : new Date(maintainedAt + maintenanceCycle(row) * DAY_MS).toISOString().slice(0, 10)
}

function readinessClass(row) {
  return row.status === 'idle' && row.last_maintain_at && !isOverdue(row) ? 'is-ready' : 'is-attention'
}

function readinessLabel(row) {
  if (row.status === 'retired') return '已退役 · 不可安排任务'
  if (row.status === 'maintenance') return '维护中 · 暂不可出勤'
  if (row.status === 'flying') return '执行中 · 请核对当前任务'
  if (isOverdue(row)) return '维护超期 · 出勤前需检查'
  return row.last_maintain_at ? '空闲 · 维护周期内' : '空闲 · 维护记录待补充'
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
  if (result.data.maintenance_cycle_days !== null && result.data.maintenance_cycle_days !== undefined && result.data.maintenance_cycle_days < 1) return ElMessage.warning('维护周期至少为 1 天')
  if (result.data.max_endurance_min !== null && result.data.max_endurance_min !== undefined && result.data.max_endurance_min < 1) return ElMessage.warning('续航至少为 1 分钟')
  if (result.data.last_maintain_at && parseDate(result.data.last_maintain_at) > Date.now()) return ElMessage.warning('最近维护日期不能晚于今天')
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
.device-search { display: flex; gap: 10px; margin: -5px 0 17px; }
.device-search .el-input { max-width: 340px; }
.device-search .el-select { width: 170px; }
.device-readiness { padding: 6px 9px; border-radius: 6px; font-size: 11px; }
.device-readiness.is-ready { background: rgba(70, 226, 168, .1); color: #70e8b8; }
.device-readiness.is-attention { background: rgba(255, 176, 84, .1); color: #ffc57c; }
.device-form-note { margin: 0 0 4px 100px; color: #829db0; font-size: 12px; line-height: 1.5; }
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
@media (max-width: 600px) {
  .device-search { flex-wrap: wrap; }
  .device-search .el-input, .device-search .el-select { width: 100%; max-width: none; }
  .device-form-note { margin-left: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .device-fx__links,
  .device-fx__pulse,
  .device-fx__dot { animation: none; }
}

/* 指挥中心视觉层：所有指标仍来自设备台账 */
.device-page { gap: 14px; }
.device-page .device-hero {
  min-height: 246px;
  padding: 30px 34px;
  border: 1px solid #397c9b;
  border-radius: 12px;
  background:
    linear-gradient(90deg, rgba(3, 17, 32, .96) 0%, rgba(4, 25, 43, .89) 36%, rgba(5, 29, 47, .22) 72%, rgba(3, 19, 32, .38) 100%),
    url('@/assets/device-hero-drone-v2.jpg') center 47% / cover no-repeat;
  box-shadow: inset 0 1px rgba(127, 226, 255, .28), 0 18px 34px rgba(1, 12, 24, .24);
}
.device-page .device-hero::before {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent 0 49%, rgba(83, 202, 239, .13) 49.1%, transparent 49.2%),
              repeating-linear-gradient(0deg, transparent 0 24px, rgba(109, 207, 237, .035) 25px);
  pointer-events: none;
}
.device-page .device-hero::after {
  left: 0; right: 0; height: 3px;
  background: linear-gradient(90deg, #29c6f3 0 18%, transparent 18% 75%, #38d5eb 75% 100%);
  box-shadow: 0 0 16px rgba(45, 200, 246, .6);
}
.device-page .device-hero__intro { max-width: 570px; }
.device-page .business-hero__eyebrow {
  display: inline-flex; align-items: center; gap: 9px;
  color: #78e9fb; font-size: 11px; font-weight: 700; letter-spacing: 2.1px;
}
.device-live-dot { width: 7px; height: 7px; border-radius: 50%; background: #55dfff; box-shadow: 0 0 0 4px rgba(85, 223, 255, .13), 0 0 13px #55dfff; }
.device-page .business-hero h1 { margin: 18px 0 9px; font-size: clamp(28px, 3vw, 40px); font-weight: 750; letter-spacing: 2px; text-shadow: 0 2px 20px rgba(3, 12, 25, .7); }
.device-page .business-hero p { max-width: 480px; color: #b1d0df; font-size: 13px; }
.device-hero__labels { display: flex; gap: 8px; margin-top: 20px; }
.device-hero__labels span { padding: 5px 11px; border: 1px solid rgba(82, 192, 230, .35); border-radius: 3px; background: rgba(7, 42, 64, .62); color: #a7e4f6; font-size: 11px; letter-spacing: 1px; }
.device-page .device-hero__count { min-width: 214px; padding: 16px 18px; border: 1px solid rgba(96, 203, 239, .48); border-radius: 6px; background: rgba(3, 24, 42, .79); box-shadow: inset 0 1px rgba(157, 233, 255, .13), 0 12px 28px rgba(0, 12, 23, .42); backdrop-filter: blur(6px); }
.device-hero__count-label { display: block; color: #79bcd3 !important; font-size: 10px !important; font-weight: 700; letter-spacing: 1.4px; }
.device-page .device-hero__count strong { margin: 5px 0 -3px; color: #fff; font-size: 48px; line-height: 1.15; font-variant-numeric: tabular-nums; text-shadow: 0 0 25px rgba(60, 216, 251, .54); }
.device-page .device-hero__count > span:not(.device-hero__count-label) { color: #a9d6e5; }
.device-page .device-hero__readings { border-top-color: rgba(94, 184, 216, .36); }

.device-page .device-status-strip { gap: 12px; }
.device-page .device-status-strip__item {
  min-height: 132px; padding: 17px 18px 15px;
  border: 1px solid #245b78; border-radius: 6px;
  background: radial-gradient(circle at 100% 0, rgba(44, 185, 224, .13), transparent 44%), linear-gradient(135deg, #0b304a, #071d32);
  box-shadow: inset 0 1px rgba(124, 220, 248, .1), 0 8px 20px rgba(1, 11, 25, .18);
}
.device-page .device-status-strip__item::before { content: ''; position: absolute; top: 0; left: 0; width: 41px; height: 2px; background: #49d9f6; box-shadow: 0 0 11px rgba(73, 217, 246, .75); }
.device-page .device-status-strip__item.is-maintenance::before { background: #f8b765; box-shadow: 0 0 11px rgba(248, 183, 101, .65); }
.device-page .device-status-strip__item.is-retired::before { background: #8da8bd; box-shadow: none; }
.device-status-strip__index { display: flex; justify-content: space-between; margin-bottom: 5px; color: #649bb5; font-size: 10px; font-weight: 700; letter-spacing: 1px; }
.device-status-strip__index span { color: #4acfe6; font-size: 7px; text-shadow: 0 0 9px currentColor; }
.device-page .device-status-strip__item.is-maintenance .device-status-strip__index span { color: #f8b765; }
.device-page .device-status-strip__item.is-retired .device-status-strip__index span { color: #839bad; }
.device-page .device-status-strip__head span { color: #a9c9d9; font-size: 12px; }
.device-page .device-status-strip__head b { color: #f4fcff; font-size: 32px; line-height: 1; font-variant-numeric: tabular-nums; }
.device-page .device-status-strip__track { height: 4px; margin: 14px 0 9px; }
.device-page .device-status-strip__item small { color: #8db2c6; font-size: 11px; }

.device-page .device-ledger { position: relative; padding: 23px; border: 1px solid #2c617e; border-radius: 7px; background: linear-gradient(155deg, #0a2941, #071c30 70%); box-shadow: inset 0 1px rgba(130, 224, 248, .1), 0 18px 36px rgba(0, 9, 23, .2); }
.device-page .device-ledger::before, .device-page .device-ledger::after { content: ''; position: absolute; width: 20px; height: 20px; pointer-events: none; }
.device-page .device-ledger::before { top: -1px; left: -1px; border-top: 2px solid #64dcf6; border-left: 2px solid #64dcf6; }
.device-page .device-ledger::after { bottom: -1px; right: -1px; border-bottom: 2px solid #64dcf6; border-right: 2px solid #64dcf6; }
.device-page .business-panel__heading { margin-bottom: 20px; padding-bottom: 18px; border-bottom-color: #285571; }
.device-section-kicker { display: block; margin-bottom: 7px; color: #5cd9f3; font-size: 10px; font-weight: 700; letter-spacing: 1.5px; }
.device-page .business-panel__heading h2 { margin-bottom: 5px; color: #f3fbff; font-size: 20px; letter-spacing: .5px; }
.device-page .business-panel__heading p { color: #87acc2; font-size: 12px; }
.device-page .device-total { display: flex; align-items: center; gap: 8px; padding: 7px 11px; border: 1px solid #28536d; border-radius: 3px; background: #0a3049; color: #b5dfed; font-size: 11px; white-space: nowrap; }
.device-total i { width: 6px; height: 6px; border-radius: 50%; background: #51d6eb; box-shadow: 0 0 10px #51d6eb; }
.device-page .device-toolbar { margin-bottom: 14px; }
.device-page .device-chip { border-radius: 4px; background: #0b2b43; }
.device-page .device-chip.is-active { box-shadow: inset 0 -2px #47cee9, 0 0 12px rgba(55, 183, 222, .13); }
.device-page .device-search { margin: 0 0 20px; }
.device-page .device-search :deep(.el-input__wrapper), .device-page .device-search :deep(.el-select__wrapper) { min-height: 37px; border-radius: 4px; background: #081f33; box-shadow: inset 0 0 0 1px #2b5b76; }

.device-page .device-grid { grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 16px; }
.device-page .device-card { gap: 9px; padding: 15px 16px 13px; border: 1px solid #2b5b76; border-radius: 6px; background: linear-gradient(145deg, #10324b, #092137 78%); box-shadow: inset 0 1px rgba(128, 218, 247, .1), 0 8px 20px rgba(0, 10, 24, .14); }
.device-page .device-card::before { content: ''; position: absolute; top: 0; left: 0; width: 28%; height: 2px; background: #45d0f3; box-shadow: 0 0 10px rgba(69, 208, 243, .6); }
.device-page .device-card.is-maintenance::before { background: #e8af71; box-shadow: none; }
.device-page .device-card.is-retired::before { background: #88a2b2; box-shadow: none; }
.device-page .device-card.is-overdue::before { background: #ff8da2; box-shadow: none; }
.device-page .device-card:hover { transform: translateY(-3px); border-color: #58b7d7; box-shadow: 0 16px 30px rgba(0, 13, 28, .34), inset 0 1px rgba(128, 218, 247, .14); }
.device-page .device-card__code { color: #86b4c9; font-size: 10px; font-weight: 700; letter-spacing: 1.1px; }
.device-card__visual { position: relative; display: grid; place-items: center; height: 108px; margin: 2px 0 3px; overflow: hidden; border: 1px solid #255470; border-radius: 4px; background: radial-gradient(circle at 50% 50%, rgba(50, 187, 224, .14), transparent 45%), repeating-linear-gradient(0deg, transparent 0 20px, rgba(111, 200, 231, .045) 21px), repeating-linear-gradient(90deg, transparent 0 20px, rgba(111, 200, 231, .045) 21px), #09273d; }
.device-card__visual::before, .device-card__visual::after { content: ''; position: absolute; width: 12px; height: 12px; border-color: #57cee9; opacity: .8; }
.device-card__visual::before { top: 5px; left: 5px; border-top: 1px solid; border-left: 1px solid; }
.device-card__visual::after { right: 5px; bottom: 5px; border-right: 1px solid; border-bottom: 1px solid; }
.device-card__visual-caption, .device-card__visual-corner { position: absolute; z-index: 1; color: #5c9cb9; font-size: 9px; font-weight: 700; letter-spacing: 1px; }
.device-card__visual-caption { top: 8px; right: 9px; }
.device-card__visual-corner { bottom: 8px; left: 10px; max-width: 54%; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.device-card__aircraft { width: 210px; height: 100px; filter: drop-shadow(0 0 8px rgba(59, 210, 249, .4)); }
.device-card__radar { stroke: rgba(79, 190, 224, .25); stroke-width: 1; stroke-dasharray: 3 5; }
.device-card__arm { stroke: #70d9ef; stroke-width: 9; stroke-linecap: round; }
.device-card__body { fill: #0b3d56; stroke: #a0eeff; stroke-width: 2; }
.device-card__body-detail { fill: rgba(91, 212, 242, .27); stroke: #6ad4ee; }
.device-card__camera { fill: #36badf; stroke: #b7f5ff; }
.device-card__rotor { fill: rgba(15, 73, 98, .7); stroke: #75dced; stroke-width: 2; }
.device-card__tick { stroke: #5db7d3; stroke-width: 1.5; }
.device-page .device-card__name { font-size: 17px; letter-spacing: .3px; }
.device-page .device-card__meta { margin: -2px 0 1px; color: #94b8ca; font-size: 11px; }
.device-page .device-readiness { border-left: 2px solid currentColor; border-radius: 2px; font-size: 11px; }
.device-page .device-endurance { padding: 10px 11px; border: 1px solid #234b65; border-radius: 3px; background: rgba(3, 24, 41, .42); }
.device-page .device-card__row { padding-top: 8px; border-top-color: #28506a; color: #92b3c6; font-size: 11px; }
.device-page .device-card__row b { color: #d0e7f0; font-size: 11px; }
.device-page .device-card__actions { border-top-color: #2a5069; }
.device-page .device-card__actions :deep(.el-button) { font-weight: 700; }

@media (max-width: 1050px) {
  .device-page .device-hero { background-position: 62% center; }
  .device-page .device-hero__count { min-width: 184px; }
}
@media (max-width: 760px) {
  .device-page .device-hero { min-height: 220px; padding: 24px; background-position: 62% center; }
  .device-page .device-status-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .device-page .device-ledger { padding: 16px; }
}
@media (max-width: 520px) {
  .device-page .device-hero { background-position: 69% center; }
  .device-page .device-hero__labels { flex-wrap: wrap; }
  .device-page .device-status-strip { gap: 8px; }
  .device-page .device-status-strip__item { min-height: 116px; padding: 13px; }
  .device-page .device-status-strip__head b { font-size: 26px; }
  .device-page .business-panel__heading { align-items: flex-start; gap: 9px; }
  .device-page .device-total { display: none; }
  .device-page .device-grid { grid-template-columns: 1fr; }
}
</style>
