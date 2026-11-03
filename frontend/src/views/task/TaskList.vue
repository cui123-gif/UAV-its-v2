<template>
  <div class="business-page">
    <header class="business-hero"><div><span class="business-hero__eyebrow">UAV-ITS / MISSION CONTROL</span><h1>巡检任务管理</h1><p>规划飞行任务、追踪执行进度，形成影像采集与病害识别的完整链路。</p></div><div class="business-hero__count"><strong>{{ rows.length }}</strong><span>巡检任务</span></div></header>
    <div class="business-stats"><div><span>任务总数</span><strong>{{ rows.length }}</strong><small>当前筛选范围</small></div><div><span>执行中</span><strong>{{ rows.filter((r) => r.status === 'running').length }}</strong><small>正在巡检</small></div><div><span>已完成</span><strong>{{ rows.filter((r) => r.status === 'completed').length }}</strong><small>待归档与复核</small></div></div>
    <section class="business-panel">
    <div class="business-panel__heading"><div><h2>任务列表</h2><p>按状态查看任务，并在操作列推进流程</p></div></div>
    <div v-if="loadError" class="crud-error">任务加载失败 <el-button link type="primary" @click="load">重试</el-button></div>
    <div class="toolbar business-toolbar">
      <el-select v-model="status" clearable placeholder="状态筛选" style="width:140px" @change="load">
        <el-option v-for="s in STATUS" :key="s.value" :label="s.label" :value="s.value" />
      </el-select>
      <el-button v-if="auth.can('task:write')" type="primary" :icon="Plus" @click="openForm()">新建任务</el-button>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>

    <el-table :data="rows" v-loading="loading" class="business-table">
      <el-table-column prop="code" label="任务编号" width="140" />
      <el-table-column prop="name" label="任务名称" />
      <el-table-column prop="status" label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="STATUS.find((s) => s.value === row.status)?.type">
            {{ STATUS.find((s) => s.value === row.status)?.label || row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="progress_percent" label="进度" width="110">
        <template #default="{ row }"><el-progress :percentage="row.progress_percent || 0" /></template>
      </el-table-column>
      <el-table-column prop="image_count" label="影像数" width="80" />
      <el-table-column prop="planned_date" label="计划日期" width="110" />
      <el-table-column label="操作" width="260" fixed="right">
        <template #default="{ row }">
          <el-button link @click="$router.push(`/tasks/${row.id}`)">详情</el-button>
          <template v-if="auth.can('task:write')">
            <el-button v-for="a in actionsOf(row.status)" :key="a" link type="primary"
                       @click="onAction(row, a)">{{ ACTION_LABEL[a] }}</el-button>
          </template>
        </template>
      </el-table-column>
      <template #empty><div class="business-empty"><span>◇</span><b>暂无巡检任务</b><p>创建任务后即可关联路段、航线与无人机</p><el-button v-if="auth.can('task:write')" type="primary" plain @click="openForm()">新建任务</el-button></div></template>
    </el-table>
    <div class="business-panel__footer">显示 {{ rows.length }} 条任务 <span>状态由实际工作流更新</span></div>
    </section>

    <el-dialog v-model="visible" title="新建巡检任务" width="520px">
      <el-form :model="form" label-width="100px">
        <el-form-item label="任务名称" required><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="巡检路段">
          <el-select v-model="form.road_id" clearable style="width:100%">
            <el-option v-for="r in roads" :key="r.id" :label="r.name" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="航线">
          <el-select v-model="form.route_id" clearable style="width:100%">
            <el-option v-for="r in routes" :key="r.id" :label="r.name" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="无人机">
          <el-select v-model="form.device_id" clearable style="width:100%">
            <el-option v-for="d in devices" :key="d.id" :label="d.name" :value="d.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="计划日期"><el-date-picker v-model="form.planned_date" value-format="YYYY-MM-DD" /></el-form-item>
        <el-form-item label="说明"><el-input v-model="form.description" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="submit">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox, ElInput } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { devicesApi, roadsApi, routesApi, tasksApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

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
const ALLOWED = {
  pending: ['start', 'cancel'], running: ['pause', 'complete', 'abort'],
  paused: ['resume', 'cancel'], completed: [], aborted: [], cancelled: [],
}
const rows = ref([])
const loading = ref(false)
const loadError = ref(false)
const status = ref('')
const visible = ref(false)
const roads = ref([]); const routes = ref([]); const devices = ref([])
const form = reactive({ name: '', road_id: null, route_id: null, device_id: null, planned_date: '', description: '' })

const actionsOf = (s) => ALLOWED[s] || []

async function load() {
  loading.value = true
  try { rows.value = await tasksApi.list(status.value ? { status: status.value } : undefined); loadError.value = false }
  catch { loadError.value = true; rows.value = [] }
  finally { loading.value = false }
}

function openForm() {
  Object.assign(form, { name: '', road_id: null, route_id: null, device_id: null, planned_date: '', description: '' })
  visible.value = true
}

async function submit() {
  if (!form.name.trim()) return ElMessage.warning('请填写任务名称')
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
      { inputValue: String(row.progress_percent || 0), inputPattern: /^\d+$/, inputErrorMessage: '请输入数字' }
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
  roads.value = results[0].status === 'fulfilled' ? results[0].value : []
  routes.value = results[1].status === 'fulfilled' ? results[1].value : []
  devices.value = results[2].status === 'fulfilled' ? results[2].value : []
})
</script>
