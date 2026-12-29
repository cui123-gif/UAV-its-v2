<template>
  <div class="page-card">
    <div class="toolbar">
      <span class="muted">待复核 {{ total }} 条，按危害等级降序</span>
      <el-select v-model="taskId" clearable filterable :disabled="submitting"
                 placeholder="按巡检任务筛选" style="width:250px" @change="load(1)">
        <el-option v-for="task in tasks" :key="task.id" :value="task.id" :label="task.code + ' · ' + task.name" />
      </el-select>
      <el-button v-if="lastAccepted" type="primary" @click="$router.push({path: '/maintenance-manuals', query:{detection_id:lastAccepted}})">为已确认病害编制手册</el-button>
      <el-button :icon="Refresh" :loading="loading" :disabled="submitting" @click="load()">刷新队列</el-button>
    </div>

    <el-empty v-if="!queue.length && !loading" :description="loadFailed ? '复核队列加载失败，请刷新重试' : '当前没有待复核结果'" />

    <el-row v-if="cur" :gutter="14" v-loading="loading">
      <el-col :span="14">
        <div style="position:relative">
          <img v-if="cur?.image" :src="cur.image.url" style="width:100%;display:block;border-radius:6px" />
          <div v-if="cur?.image && cur.bbox?.[2] > 0 && cur.bbox?.[3] > 0" class="bbox" :style="boxStyle(cur.bbox)" />
        </div>
        <el-descriptions :column="2" size="small" border style="margin-top:12px">
          <el-descriptions-item label="检测ID">{{ cur?.id }}</el-descriptions-item>
          <el-descriptions-item label="AI 类别">{{ clsName(cur?.cls) }}</el-descriptions-item>
          <el-descriptions-item label="置信度">{{ cur?.conf }} <el-tag v-if="cur?.suspect" type="warning">低置信疑似</el-tag></el-descriptions-item>
          <el-descriptions-item label="初判等级">{{ levelCode(cur?.level) }}</el-descriptions-item>
          <el-descriptions-item v-if="cur.task_name" label="巡检任务">{{ cur.task_name }}</el-descriptions-item>
          <el-descriptions-item v-if="cur.road_name" label="路段">{{ cur.road_name }}</el-descriptions-item>
          <el-descriptions-item v-if="cur.video_job_id" label="视频来源">
            <el-button link type="primary" :loading="evidenceLoading" @click="viewEvidence">
              {{ cur.video_filename || '查看源视频' }}<template v-if="cur.frame_index != null"> · 帧 {{ cur.frame_index }}</template>
            </el-button>
          </el-descriptions-item>
        </el-descriptions>
      </el-col>

      <el-col :span="10">
        <div class="section-title">复核结论</div>
        <el-form label-width="90px" :disabled="submitting || loading">
          <el-form-item label="动作">
            <el-radio-group v-model="form.action">
              <el-radio value="confirm">确认</el-radio>
              <el-radio value="modify">修正</el-radio>
              <el-radio value="return">退回补充</el-radio>
              <el-radio value="reject">驳回归档</el-radio>
              <el-radio value="false_positive">误报</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="类别" v-if="form.action === 'modify'">
            <el-select v-model="form.cls" style="width:100%">
              <el-option v-for="c in cats" :key="c.cls" :label="c.name" :value="c.cls" />
            </el-select>
          </el-form-item>
          <el-form-item label="等级" v-if="form.action === 'modify'">
            <el-select v-model="form.level" style="width:100%">
              <el-option v-for="l in levels" :key="l.level" :label="`${l.code}级 ${l.name}`" :value="l.level" />
            </el-select>
          </el-form-item>
          <el-form-item label="复核意见" :required="requiresComment">
            <el-input v-model="form.comment" type="textarea" :rows="3" maxlength="500" show-word-limit
                      placeholder="修正/驳回/退回必须填写意见，记录将留痕可追溯" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="submitting" @click="submit">提交复核</el-button>
            <el-button @click="next">跳过下一条</el-button>
          </el-form-item>
        </el-form>

        <div class="section-title" style="margin-top:18px">待复核队列</div>
        <el-table :data="queue" :current-row-key="cur.id" row-key="id" size="small"
                  highlight-current-row @current-change="onSelect">
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column label="类别" width="100">
            <template #default="{ row }">{{ clsName(row.cls) }}</template>
          </el-table-column>
          <el-table-column label="等级" width="80">
            <template #default="{ row }">
              <el-tag size="small" :type="row.level >= 3 ? 'danger' : 'info'">{{ levelCode(row.level) }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
        <el-pagination v-if="total > pageSize" :current-page="page" :page-size="pageSize" :total="total"
                       :disabled="submitting || loading" layout="prev, pager, next" @current-change="load" />
      </el-col>
    </el-row>
    <el-dialog v-model="evidenceOpen" title="源视频检测证据" width="min(900px,95vw)" @closed="releaseEvidence">
      <video v-if="evidenceUrl" :src="evidenceUrl" controls style="width:100%" @loadedmetadata="seekEvidence" />
    </el-dialog>
  </div>
</template>

<script setup>
import { useWorklistRefresh } from '@/utils/useWorklistRefresh'
import { DEFAULT_PAGE_SIZE, normalizeListResponse } from '@/utils/pagination'
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { reviewsApi, tasksApi, videoInspectionsApi } from '@/api/business'
import { metaApi } from '@/api'

const lastAccepted = ref(null)
const taskId = ref(null)
const tasks = ref([])
const queue = ref([])
const page = ref(1)
const pageSize = DEFAULT_PAGE_SIZE
const total = ref(0)
const loading = ref(false)
const loadFailed = ref(false)
const submitting = ref(false)
let latestRequest = 0
let displayedTaskId = null
const cur = ref(null)
const cats = ref([])
const levels = ref([])
const evidenceOpen = ref(false)
const evidenceUrl = ref('')
const evidenceLoading = ref(false)
let evidenceTime = 0
function releaseEvidence() { if (evidenceUrl.value) URL.revokeObjectURL(evidenceUrl.value); evidenceUrl.value = '' }
async function viewEvidence() {
  const row = cur.value
  if (!row?.video_job_id || evidenceLoading.value) return
  evidenceLoading.value = true
  try {
    const blob = await videoInspectionsApi.annotatedVideo(row.video_job_id)
    releaseEvidence()
    evidenceTime = Number(row.timestamp_ms || 0) / 1000
    evidenceUrl.value = URL.createObjectURL(blob)
    evidenceOpen.value = true
  } finally { evidenceLoading.value = false }
}
function seekEvidence(event) { event.target.currentTime = Math.min(evidenceTime, event.target.duration || evidenceTime) }
onBeforeUnmount(releaseEvidence)
const form = reactive({ action: 'confirm', cls: '', level: null, comment: '' })
const requiresComment = computed(() => ['modify', 'reject', 'return'].includes(form.action))

const clsName = (c) => (cats.value.find((x) => x.cls === c) || {}).name || c
const levelCode = (l) => (levels.value.find((x) => x.level === l) || {}).code || '-'
const boxStyle = (b) => ({ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`,
  width: `${b[2] * 100}%`, height: `${b[3] * 100}%` })

async function load(targetPage = page.value, preferredId = null) {
  const version = ++latestRequest
  const params = { page: targetPage, page_size: pageSize, task_id: taskId.value || undefined }
  if (displayedTaskId !== taskId.value) {
    displayedTaskId = taskId.value
    queue.value = []
    total.value = 0
    page.value = 1
    select(null)
  }
  loading.value = true
  loadFailed.value = false
  try {
    let result = normalizeListResponse(await reviewsApi.queue(params))
    if (version !== latestRequest) return
    if (targetPage > Math.max(1, result.pages)) {
      result = normalizeListResponse(await reviewsApi.queue({ ...params, page: Math.max(1, result.pages) }))
      if (version !== latestRequest) return
    }
    queue.value = result.items
    page.value = result.page
    total.value = result.total
    const selected = result.items.find(row => row.id === (preferredId ?? cur.value?.id))
    select(selected || result.items[0] || null)
  } catch {
    if (version === latestRequest) loadFailed.value = true
  } finally {
    if (version === latestRequest) loading.value = false
  }
}

function select(row) {
  const previousId = cur.value?.id
  cur.value = row
  if (previousId !== row?.id) {
    Object.assign(form, { action: 'confirm', cls: row?.cls || '', level: row?.level ?? null, comment: '' })
  }
}

function onSelect(row) {
  if (row && !loading.value && !submitting.value) select(row)
}

function next() {
  const i = queue.value.findIndex((q) => q.id === cur.value?.id)
  const nxt = queue.value[i + 1]
  if (nxt) select(nxt)
  else if (page.value * pageSize < total.value) load(page.value + 1)
  else ElMessage.info('已是最后一条')
}

async function submit() {
  if (!cur.value || submitting.value || loading.value) return
  const comment = form.comment.trim()
  if (requiresComment.value && !comment) return ElMessage.warning('请填写复核意见')
  const payload = { detection_id: cur.value.id, action: form.action, comment }
  if (form.action === 'modify') { payload.cls = form.cls; payload.level = form.level }
  const index = queue.value.findIndex(row => row.id === cur.value.id)
  const nextId = queue.value[index + 1]?.id ?? queue.value[index - 1]?.id
  submitting.value = true
  try {
    await reviewsApi.submit(payload)
    if (['confirm', 'modify'].includes(payload.action)) lastAccepted.value = payload.detection_id
    queue.value = queue.value.filter(row => row.id !== payload.detection_id)
    total.value = Math.max(0, total.value - 1)
    select(queue.value.find(row => row.id === nextId) || queue.value[0] || null)
    ElMessage.success('复核已提交并留痕')
    await load(page.value, nextId)
  } catch (error) {
    if (error.response?.status === 409) await load()
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  tasksApi.list().then(rows => { tasks.value = Array.isArray(rows) ? rows : rows.items || [] }).catch(() => {})
  cats.value = await metaApi.categories()
  levels.value = await metaApi.levels()
  load()
})
useWorklistRefresh(load)
</script>

<style scoped>
.bbox { position: absolute; box-sizing: border-box; pointer-events: none; border: 2px solid #f56c6c; background: rgba(245,108,108,.12); }
</style>
