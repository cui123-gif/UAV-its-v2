<template>
  <div class="page-card">
    <div class="toolbar">
      <el-select v-model="status" clearable placeholder="状态" style="width:130px" @change="load">
        <el-option v-for="s in STATUS" :key="s" :label="s" :value="s" />
      </el-select>
      <el-checkbox v-model="overdue" @change="load">仅看超期</el-checkbox>
      <el-button v-if="auth.can('order:manage')" type="primary" :icon="Plus" @click="openCreate">新建工单</el-button>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>

    <el-table :data="rows" v-loading="loading" size="small" border>
      <el-table-column prop="code" label="工单号" width="140" />
      <el-table-column prop="title" label="标题" />
      <el-table-column prop="priority" label="优先级" width="90">
        <template #default="{ row }">
          <el-tag :type="row.priority === 'urgent' ? 'danger' : row.priority === 'high' ? 'warning' : 'info'">
            {{ row.priority }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="status" label="状态" width="110" />
      <el-table-column prop="assignee_unit" label="处置单位" width="130" />
      <el-table-column prop="deadline" label="期限" width="110" />
      <el-table-column label="操作" width="200" fixed="right">
        <template #default="{ row }">
          <el-button link @click="showTimeline(row)">时间线</el-button>
          <el-button v-for="a in nextActions(row.status)" :key="a" link type="primary"
                     @click="onAction(row, a)" v-if="canAct(a)">{{ ACTION_LABEL[a] }}</el-button>
        </template>
      </el-table-column>
      <template #empty><div class="muted" style="padding:16px 0">暂无工单</div></template>
    </el-table>

    <el-dialog v-model="timelineVisible" title="工单时间线" width="560px">
      <el-timeline v-if="detail?.events?.length">
        <el-timeline-item v-for="e in detail.events" :key="e.id"
                          :timestamp="e.created_at" :type="e.event === 'created' ? 'primary' : 'success'">
          {{ EVENT_LABEL[e.event] || e.event }} · {{ e.actor_name || '系统'
          }}<span v-if="e.note"> · {{ e.note }}</span>
        </el-timeline-item>
      </el-timeline>
      <el-empty v-else description="无时间线记录" />
    </el-dialog>

    <el-dialog v-model="createVisible" title="新建养护工单" width="480px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="标题" required><el-input v-model="form.title" /></el-form-item>
        <el-form-item label="关联检测ID">
          <el-input v-model="form.detection_id" type="number" placeholder="可留空" />
        </el-form-item>
        <el-form-item label="优先级">
          <el-select v-model="form.priority" style="width:100%">
            <el-option v-for="p in ['urgent', 'high', 'normal', 'low']" :key="p" :label="p" :value="p" />
          </el-select>
        </el-form-item>
        <el-form-item label="处置单位"><el-input v-model="form.assignee_unit" /></el-form-item>
        <el-form-item label="期限"><el-date-picker v-model="form.deadline" value-format="YYYY-MM-DD" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" @click="submitCreate">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { ordersApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const STATUS = ['pending', 'approved', 'dispatched', 'processing', 'done', 'closed', 'rejected']
const FLOW = {
  pending: ['approved', 'rejected'], approved: ['dispatched', 'rejected'],
  dispatched: ['processing'], processing: ['done'], done: ['closed'],
  closed: [], rejected: [],
}
const ACTION_LABEL = { approved: '审批', rejected: '驳回', dispatched: '派发',
  processing: '开始处理', done: '完工', closed: '关闭' }
const EVENT_LABEL = { created: '创建', approved: '审批通过', rejected: '驳回',
  dispatched: '已派发', processing: '处理中', done: '完工', closed: '关闭', comment: '备注' }

const rows = ref([])
const loading = ref(false)
const status = ref('')
const overdue = ref(false)
const detail = ref(null)
const timelineVisible = ref(false)
const createVisible = ref(false)
const form = reactive({ title: '', detection_id: null, priority: 'normal', assignee_unit: '', deadline: '' })

const nextActions = (s) => FLOW[s] || []
const canAct = (a) => (['approved', 'rejected', 'dispatched', 'closed'].includes(a)
  ? auth.can('order:manage') : auth.can('order:manage') || auth.can('order:progress'))

async function load() {
  loading.value = true
  try {
    const p = {}
    if (status.value) p.status = status.value
    if (overdue.value) p.overdue = true
    rows.value = await ordersApi.list(p)
  } finally { loading.value = false }
}
function openCreate() { createVisible.value = true }
async function submitCreate() {
  if (!form.title) return ElMessage.warning('请填写标题')
  await ordersApi.create({ ...form, detection_id: form.detection_id || null })
  ElMessage.success('工单已创建，待审批')
  createVisible.value = false
  load()
}
async function showTimeline(row) { detail.value = await ordersApi.get(row.id); timelineVisible.value = true }
async function onAction(row, action) {
  await ordersApi.action(row.id, { action, note: ACTION_LABEL[action] })
  ElMessage.success(`已执行：${ACTION_LABEL[action]}`)
  load()
}
onMounted(load)
</script>
