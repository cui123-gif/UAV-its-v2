<template>
  <div class="business-page image-page">
    <header class="business-hero image-hero">
      <div class="image-hero__fx" aria-hidden="true">
        <span class="image-hero__grid" />
        <span class="image-hero__scan" />
        <span class="image-hero__stream"><i v-for="n in 10" :key="n" :style="{ '--n': n }" /></span>
        <span class="image-hero__frame"><i /><i /><i /><i /></span>
      </div>
      <div>
        <span class="business-hero__eyebrow">UAV-ITS / IMAGE VAULT</span>
        <h1>影像管理</h1>
        <p>巡检影像的接入、检测与追溯，支撑病害识别全链路。</p>
      </div>
      <div class="business-hero__count"><strong>{{ stats.total }}</strong><span>影像总量</span></div>
    </header>

    <div class="image-stats">
      <div class="image-stat image-stat--total">
        <span>影像总量</span><strong>{{ stats.total }}</strong><small>当前筛选范围</small>
      </div>
      <div class="image-stat image-stat--pending">
        <span>待检测</span><strong>{{ stats.pending }}</strong><small>尚未发起 AI 检测</small>
      </div>
      <div class="image-stat image-stat--running">
        <span>检测中</span><strong>{{ stats.running }}</strong><small>推理任务进行中</small>
      </div>
      <div class="image-stat image-stat--done">
        <span>已检测</span><strong>{{ stats.detected }}</strong><small>可查看检测结果</small>
      </div>
      <div class="image-stat image-stat--failed">
        <span>检测失败</span><strong>{{ stats.failed }}</strong><small>需重新发起检测</small>
      </div>
      <div class="image-stat image-stat--size">
        <span>存储占用</span><strong>{{ stats.sizeText }}</strong><small>{{ stats.withGps }} 张含 GPS</small>
      </div>
    </div>

    <div class="business-panel image-panel">
      <div class="image-toolbar">
        <el-input v-model="keyword" clearable placeholder="搜索文件名" :prefix-icon="Search" style="width:170px" />
        <el-select v-model="taskId" clearable placeholder="关联任务" style="width:200px">
          <el-option v-for="t in tasks" :key="t.id" :label="`${t.code} ${t.name}`" :value="t.id" />
        </el-select>
        <el-select v-model="detectStatus" clearable placeholder="检测状态" style="width:132px">
          <el-option label="未检测" value="undetected" />
          <el-option label="检测中" value="detecting" />
          <el-option label="已检测" value="detected" />
          <el-option label="失败" value="failed" />
        </el-select>
        <el-select v-model="formatFilter" clearable placeholder="格式" style="width:108px">
          <el-option v-for="f in formats" :key="f" :label="f" :value="f" />
        </el-select>
        <el-select v-model="gpsFilter" clearable placeholder="GPS" style="width:112px">
          <el-option label="含 GPS" value="with" />
          <el-option label="无 GPS" value="without" />
        </el-select>
        <el-date-picker v-model="dateRange" type="daterange" value-format="YYYY-MM-DD"
                        range-separator="~" start-placeholder="拍摄起" end-placeholder="拍摄止"
                        style="width:236px" />
        <label v-if="canDetect" class="muted">
          <span>单张检测置信度阈值</span>
          <el-input-number v-model="confidence" aria-label="单张检测置信度阈值"
                           placeholder="由模型设定" :controls="false"
                           :min="0.01" :max="1" :step="0.01" :precision="2" style="width:115px;margin-left:6px" />
        </label>
        <el-button :icon="Refresh" circle title="刷新" @click="load" />
        <div class="image-toolbar__right">
          <el-button-group>
            <el-button :type="viewMode === 'grid' ? 'primary' : ''" @click="viewMode = 'grid'">网格</el-button>
            <el-button :type="viewMode === 'table' ? 'primary' : ''" @click="viewMode = 'table'">列表</el-button>
          </el-button-group>
          <el-button v-if="canWrite" type="primary" :icon="UploadFilled" @click="openDrawer">导入影像</el-button>
        </div>
      </div>

      <p class="image-hint">单文件上限 50MB · JPEG / TIFF / MP4 · SHA-256 自动去重 · 筛选范围：{{ rows.length }} 张</p>

      <div class="image-meter">
        <span class="image-meter__bar">
          <i class="is-pending" :style="{ width: ratio('undetected') }" />
          <i class="is-running" :style="{ width: ratio('detecting') }" />
          <i class="is-done" :style="{ width: ratio('detected') }" />
          <i class="is-failed" :style="{ width: ratio('failed') }" />
        </span>
        <span class="image-meter__legend">
          <span><i class="is-pending" />待检测 {{ stats.pending }}</span>
          <span><i class="is-running" />检测中 {{ stats.running }}</span>
          <span><i class="is-done" />已检测 {{ stats.detected }}</span>
          <span><i class="is-failed" />失败 {{ stats.failed }}</span>
        </span>
      </div>

      <el-table v-if="viewMode === 'table'" :data="rows" v-loading="loading" size="small" border>
        <el-table-column label="缩略图" width="90">
          <template #default="{ row }">
            <img v-if="row.format !== 'MP4'" :src="row.url" style="width:64px;height:44px;object-fit:cover;border-radius:4px" />
            <el-tag v-else size="small">视频</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="filename" label="文件名" />
        <el-table-column prop="format" label="格式" width="70" />
        <el-table-column label="大小" width="90" :formatter="(r) => sizeText(r.size_bytes)" />
        <el-table-column prop="shoot_time" label="拍摄时间" width="150" />
        <el-table-column label="GPS" width="170">
          <template #default="{ row }">
            {{ row.gps_lat && row.gps_lng ? `${row.gps_lat}, ${row.gps_lng}` : '—' }}
          </template>
        </el-table-column>
        <el-table-column label="检测状态" width="100">
          <template #default="{ row }">
            <span class="image-state" :class="`is-${row.detect_status}`">{{ stateText(row.detect_status) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button v-if="canDetect && row.format !== 'MP4'" link type="primary"
                       :disabled="row.detect_status === 'detecting' || detecting.has(row.id)"
                       @click="onDetect(row)">检测</el-button>
            <el-button v-if="canWrite && row.detect_status === 'detected'" :loading="publishing === row.id" link type="primary" @click="publishImage(row)">提交复核</el-button>
              <el-button v-if="canWrite" link type="danger" @click="onDelete(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <div class="image-empty">
            <p>暂无影像</p>
            <p class="muted">按「选择任务 → 导入影像 → 发起检测」三步完成首次影像接入</p>
            <el-button v-if="canWrite" type="primary" size="small" @click="openDrawer">导入影像</el-button>
          </div>
        </template>
      </el-table>

      <div v-else v-loading="loading" class="image-grid-wrap">
        <div v-if="rows.length" class="image-grid">
          <article v-for="row in rows" :key="row.id" class="image-card" :class="`is-${row.detect_status}`">
            <div class="image-card__thumb" @click="openPreview(row)">
              <img v-if="row.format !== 'MP4'" :src="row.url" :alt="row.filename" loading="lazy" />
              <span v-else class="image-card__video">MP4</span>
              <span class="image-card__state">{{ stateText(row.detect_status) }}</span>
              <span v-if="row.gps_lat && row.gps_lng" class="image-card__gps">GPS</span>
            </div>
            <div class="image-card__meta">
              <b :title="row.filename">{{ row.filename }}</b>
              <small>{{ row.format }} · {{ sizeText(row.size_bytes) }}</small>
              <small>{{ row.shoot_time || '拍摄时间未补录' }}</small>
              <div class="image-card__actions">
                <button v-if="canDetect && row.format !== 'MP4'" type="button"
                        :disabled="row.detect_status === 'detecting' || detecting.has(row.id)"
                        @click="onDetect(row)">检测</button>
                <button v-if="canWrite" type="button" class="is-danger" @click="onDelete(row)">删除</button>
              </div>
            </div>
          </article>
        </div>
        <div v-else class="image-empty">
          <p>暂无影像</p>
          <p class="muted">按「选择任务 → 导入影像 → 发起检测」三步完成首次影像接入</p>
          <el-button v-if="canWrite" type="primary" size="small" @click="openDrawer">导入影像</el-button>
        </div>
      </div>
    </div>

    <el-drawer v-model="drawer" class="image-drawer" title="导入巡检影像" size="480px"
               :close-on-click-modal="false" @closed="onDrawerClosed">
      <div class="drawer-body">
        <section class="drawer-step">
          <h3><b>1</b> 选择关联任务</h3>
          <el-select v-model="uploadTaskId" placeholder="请选择影像所属的巡检任务" style="width:100%" filterable>
            <el-option v-for="t in tasks" :key="t.id" :label="`${t.code} · ${t.name}`" :value="t.id" />
          </el-select>
          <p v-if="!uploadTaskId" class="drawer-hint">未选择任务时无法上传，影像需归属到任务才能进入检测链路。</p>
        </section>

        <section class="drawer-step">
          <h3><b>2</b> 添加影像</h3>
          <el-upload drag multiple :auto-upload="false" :show-file-list="false" :on-change="enqueue"
                     :disabled="!uploadTaskId || uploading" accept=".jpg,.jpeg,.tif,.tiff,.mp4">
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">拖拽影像到此处，或<em>点击选择文件</em></div>
          </el-upload>
        </section>

        <section v-if="queue.length" class="drawer-step">
          <h3>
            <b>3</b> 上传队列
            <span class="drawer-count">{{ queue.length }} 个文件</span>
          </h3>
          <ul class="queue">
            <li v-for="item in queue" :key="item.uid" :class="`is-${item.status}`">
              <div class="queue__main">
                <b>{{ item.name }}</b>
                <small>{{ sizeText(item.size) }}<template v-if="item.message"> · {{ item.message }}</template></small>
                <el-progress v-if="item.status === 'uploading'" :percentage="item.progress"
                             :stroke-width="3" :show-text="false" />
              </div>
              <span class="queue__state">{{ queueStateText(item.status) }}</span>
              <button v-if="item.status === 'error'" type="button" class="queue__retry"
                      @click="item.status = 'pending'">重试</button>
            </li>
          </ul>
        </section>

        <label v-if="canDetect" class="drawer-auto">
          <el-checkbox v-model="autoDetect" />上传完成后立即发起 AI 检测
        </label>
      </div>

      <template #footer>
        <div class="drawer-footer">
          <span class="muted">{{ pendingCount }} 个待上传 · {{ pendingSizeText }}</span>
          <div class="drawer-footer__actions">
            <el-button :disabled="!queue.length || uploading" @click="clearQueue">清空</el-button>
            <el-button type="primary" :loading="uploading" :disabled="!canUpload" @click="startUpload">
              开始上传
            </el-button>
          </div>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Search, UploadFilled } from '@element-plus/icons-vue'
import { detectionsApi, imagesApi, tasksApi, reviewsApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const publishing = ref(null)
async function publishImage(row) {
  if (publishing.value != null) return
  publishing.value = row.id
  try {
    const result = await reviewsApi.submitResults({scope:'image', scope_id:row.id})
    ElMessage.success(result.already_submitted ? '已提交复核' : '巡检结果已提交复核')
  } finally { publishing.value = null }
}
const canWrite = computed(() => auth.can('image:write'))
const canDetect = computed(() => auth.can('detect:trigger'))

const allRows = ref([])
const tasks = ref([])
const taskId = ref(null)
const detectStatus = ref('')
const keyword = ref('')
const formatFilter = ref('')
const gpsFilter = ref('')
const dateRange = ref([])
const loading = ref(false)
const confidence = ref(null)
const detecting = ref(new Set())
const viewMode = ref('grid')

const formats = computed(() => (
  [...new Set(allRows.value.map((r) => r.format).filter(Boolean))].sort()
))
const hasGps = (row) => Boolean(row.gps_lat && row.gps_lng)
const shootDate = (row) => (row.shoot_time || '').slice(0, 10)

const rows = computed(() => allRows.value.filter((r) => {
  if (taskId.value && r.task_id !== taskId.value) return false
  if (detectStatus.value && r.detect_status !== detectStatus.value) return false
  if (formatFilter.value && r.format !== formatFilter.value) return false
  if (gpsFilter.value === 'with' && !hasGps(r)) return false
  if (gpsFilter.value === 'without' && hasGps(r)) return false
  if (keyword.value && !(r.filename || '').toLowerCase().includes(keyword.value.toLowerCase())) return false
  if (dateRange.value?.length === 2) {
    const date = shootDate(r)
    if (!date || date < dateRange.value[0] || date > dateRange.value[1]) return false
  }
  return true
}))

const STATUS_TEXT = {
  undetected: '未检测', detecting: '检测中', detected: '已检测', failed: '失败',
}
const QUEUE_TEXT = {
  pending: '待上传', uploading: '上传中', done: '已完成', duplicate: '重复跳过', error: '失败',
}
const stateText = (status) => STATUS_TEXT[status] || status || '—'
const queueStateText = (status) => QUEUE_TEXT[status] || status

function formatSize(bytes) {
  const value = Number(bytes) || 0
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(0)} KB`
  if (value < 1024 * 1024 * 1024) return `${(value / 1024 / 1024).toFixed(1)} MB`
  return `${(value / 1024 / 1024 / 1024).toFixed(2)} GB`
}
const sizeText = formatSize

function openPreview(row) {
  if (row.url) window.open(row.url, '_blank', 'noopener')
}

const stats = computed(() => {
  const list = rows.value
  const count = (status) => list.filter((r) => r.detect_status === status).length
  const bytes = list.reduce((sum, r) => sum + (Number(r.size_bytes) || 0), 0)
  return {
    total: list.length,
    pending: count('undetected'),
    running: count('detecting'),
    detected: count('detected'),
    failed: count('failed'),
    sizeText: formatSize(bytes),
    withGps: list.filter((r) => r.gps_lat && r.gps_lng).length,
  }
})

function ratio(status) {
  if (!stats.value.total) return '0%'
  const value = rows.value.filter((r) => r.detect_status === status).length
  return `${((value / stats.value.total) * 100).toFixed(2)}%`
}

async function load() {
  loading.value = true
  try {
    allRows.value = await imagesApi.list()
  } catch {
    allRows.value = []
  } finally { loading.value = false }
}

/* ---------------- 上传抽屉 ---------------- */
const drawer = ref(false)
const queue = ref([])
const uploadTaskId = ref(null)
const uploading = ref(false)
const autoDetect = ref(true)
let seq = 0

const pendingItems = computed(() => queue.value.filter((i) => i.status === 'pending' || i.status === 'error'))
const pendingCount = computed(() => pendingItems.value.length)
const pendingSizeText = computed(() => formatSize(pendingItems.value.reduce((sum, i) => sum + i.size, 0)))
const canUpload = computed(() => Boolean(uploadTaskId.value) && pendingCount.value > 0 && !uploading.value)

function openDrawer() {
  if (taskId.value) uploadTaskId.value = taskId.value
  drawer.value = true
}

function enqueue(file) {
  if (!uploadTaskId.value) return ElMessage.warning('请先选择关联任务')
  if (file.size > 50 * 1024 * 1024) return ElMessage.error(`「${file.name}」超过 50MB 上限`)
  const existed = queue.value.some((i) => i.name === file.name && i.size === file.size
    && ['pending', 'uploading', 'done'].includes(i.status))
  if (existed) return ElMessage.warning(`「${file.name}」已在队列中`)
  queue.value.push({
    uid: ++seq, name: file.name, size: file.size, raw: file.raw,
    status: 'pending', progress: 0, message: '',
  })
}

function clearQueue() {
  queue.value = queue.value.filter((i) => i.status === 'uploading')
}

function onDrawerClosed() {
  queue.value = queue.value.filter((i) => i.status === 'error')
}

async function startUpload() {
  if (!uploadTaskId.value) return ElMessage.warning('请先选择关联任务')
  const targets = pendingItems.value
  if (!targets.length) return
  uploading.value = true
  const uploadedIds = []

  for (const item of targets) {
    item.status = 'uploading'
    item.progress = 0
    item.message = ''
    try {
      const fd = new FormData()
      fd.append('file', item.raw)
      fd.append('task_id', String(uploadTaskId.value))
      const res = await imagesApi.upload(fd, (percent) => { item.progress = percent })
      item.status = 'done'
      item.progress = 100
      if (res?.id) uploadedIds.push(res.id)
    } catch (err) {
      const status = err?.response?.status
      if (status === 409) {
        item.status = 'duplicate'
        item.message = '重复影像，已跳过'
      } else {
        item.status = 'error'
        item.message = err?.response?.data?.detail || '上传失败'
      }
    }
  }

  uploading.value = false
  await load()
  if (uploadedIds.length) ElMessage.success(`成功上传 ${uploadedIds.length} 张影像`)

  if (autoDetect.value && uploadedIds.length && canDetect.value) {
    let started = 0
    for (const id of uploadedIds) {
      try { await detectionsApi.detectImage(id); started += 1 } catch { /* 单张失败不阻断 */ }
    }
    if (started) {
      ElMessage.success(`已发起 ${started} 张影像的检测`)
      await load()
    }
  }
}

/* ---------------- 行操作 ---------------- */
async function onDetect(row) {
  if (detecting.value.has(row.id)) return
  detecting.value.add(row.id)
  try {
    const params = confidence.value == null ? undefined : { conf: confidence.value }
    const res = await detectionsApi.detectImage(row.id, params)
    ElMessage.success(`检出 ${res.detections?.length || 0} 个目标`)
  } catch { /* 服务端错误由拦截器提示 */ } finally {
    try {
      await load()
    } finally {
      detecting.value.delete(row.id)
    }
  }
}

async function onDelete(row) {
  await ElMessageBox.confirm(`确认删除影像「${row.filename}」？`, '二次确认', { type: 'warning' })
    .then(async () => { await imagesApi.remove(row.id); ElMessage.success('已删除'); load() })
    .catch(() => {})
}

onMounted(async () => {
  load()
  tasks.value = await tasksApi.list()
})
</script>

<style scoped>
.image-page { --tone: #25d9ff; }

.image-hero {
  position: relative;
  min-height: 132px;
  overflow: hidden;
  background:
    radial-gradient(circle at 86% 10%, rgba(37, 217, 255, .22), transparent 44%),
    radial-gradient(circle at 8% 130%, rgba(43, 122, 255, .18), transparent 56%),
    linear-gradient(118deg, #061827 0%, #0a2a41 52%, #04121c 100%);
}
.image-hero::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(37, 217, 255, .55), transparent);
}
.image-hero > .image-hero__fx {
  position: absolute;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  overflow: hidden;
}
.image-hero > div:not(.image-hero__fx) {
  position: relative;
  z-index: 2;
}
.image-hero h1 { font-size: 26px; text-shadow: 0 0 26px rgba(37, 217, 255, .28); }

/* 双层网格缓慢漂移 */
.image-hero__grid {
  position: absolute;
  inset: -25% -10%;
  background-image:
    linear-gradient(rgba(37, 217, 255, .085) 1px, transparent 1px),
    linear-gradient(90deg, rgba(37, 217, 255, .085) 1px, transparent 1px);
  background-size: 44px 44px;
  -webkit-mask-image: linear-gradient(to right, #000 0%, rgba(0, 0, 0, .65) 58%, transparent 88%);
  mask-image: linear-gradient(to right, #000 0%, rgba(0, 0, 0, .65) 58%, transparent 88%);
  animation: image-grid-drift 20s linear infinite;
}
.image-hero__grid::after {
  content: '';
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(96, 208, 255, .13) 1px, transparent 1px),
    linear-gradient(90deg, rgba(96, 208, 255, .13) 1px, transparent 1px);
  background-size: 132px 132px;
  animation: image-grid-drift 30s linear infinite reverse;
}
@keyframes image-grid-drift {
  from { transform: translate3d(0, 0, 0); }
  to { transform: translate3d(44px, 44px, 0); }
}

/* 影像扫描光带 */
.image-hero__scan {
  position: absolute;
  top: -10%;
  bottom: -10%;
  width: 30%;
  background: linear-gradient(90deg,
    transparent,
    rgba(37, 217, 255, .10) 42%,
    rgba(140, 244, 255, .30) 50%,
    rgba(37, 217, 255, .10) 58%,
    transparent);
  filter: blur(7px);
  animation: image-scan 7.5s ease-in-out infinite;
}
@keyframes image-scan {
  0% { transform: translateX(-130%); opacity: 0; }
  10% { opacity: .9; }
  86% { opacity: .9; }
  100% { transform: translateX(360%); opacity: 0; }
}

/* 数据流竖条 */
.image-hero__stream {
  position: absolute;
  left: 42%;
  top: 16%;
  bottom: 16%;
  display: flex;
  gap: 7px;
  opacity: .55;
}
.image-hero__stream i {
  width: 2px;
  height: 100%;
  border-radius: 2px;
  background: linear-gradient(180deg, transparent, rgba(74, 224, 255, .85), transparent);
  transform-origin: top center;
  animation: image-stream 2.8s ease-in-out infinite;
  animation-delay: calc(var(--n) * .17s);
}
@keyframes image-stream {
  0%, 100% { transform: scaleY(.22); opacity: .2; }
  50% { transform: scaleY(1); opacity: .95; }
}

/* 取景框角标 */
.image-hero__frame {
  position: absolute;
  left: 54%;
  top: 50%;
  width: 124px;
  height: 78px;
  transform: translate(-50%, -50%);
  border: 1px dashed rgba(37, 217, 255, .22);
  animation: image-frame 4s ease-in-out infinite;
}
.image-hero__frame i {
  position: absolute;
  width: 13px;
  height: 13px;
  border: 2px solid #4ce8ff;
  filter: drop-shadow(0 0 5px rgba(37, 217, 255, .7));
}
.image-hero__frame i:nth-child(1) { left: -1px; top: -1px; border-right: 0; border-bottom: 0; }
.image-hero__frame i:nth-child(2) { right: -1px; top: -1px; border-left: 0; border-bottom: 0; }
.image-hero__frame i:nth-child(3) { left: -1px; bottom: -1px; border-right: 0; border-top: 0; }
.image-hero__frame i:nth-child(4) { right: -1px; bottom: -1px; border-left: 0; border-top: 0; }
@keyframes image-frame {
  0%, 100% { opacity: .45; box-shadow: inset 0 0 16px rgba(37, 217, 255, .06); }
  50% { opacity: .95; box-shadow: inset 0 0 26px rgba(37, 217, 255, .16); }
}

@media (max-width: 1100px) {
  .image-hero__frame { display: none; }
  .image-hero__stream { left: 52%; }
}
@media (max-width: 820px) {
  .image-hero__stream { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .image-hero__grid,
  .image-hero__grid::after,
  .image-hero__scan,
  .image-hero__stream i,
  .image-hero__frame { animation: none; }
}

.image-stats {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 10px;
  margin: 12px 0;
}
.image-stat {
  position: relative;
  overflow: hidden;
  padding: 12px 14px;
  border: 1px solid #1e4057;
  border-radius: 10px;
  background: linear-gradient(140deg, #0b2439, #091c2e);
  transition: transform .28s ease, border-color .28s ease, box-shadow .28s ease;
}
.image-stat::before {
  content: '';
  position: absolute;
  left: 0;
  top: 18%;
  bottom: 18%;
  width: 2px;
  border-radius: 2px;
  background: linear-gradient(180deg, transparent, var(--tone), transparent);
  box-shadow: 0 0 10px var(--tone);
  opacity: .7;
  animation: image-edge 3.8s ease-in-out infinite;
}
.image-stat span { font-size: 11px; color: #7796b1; }
.image-stat strong {
  display: block;
  margin-top: 5px;
  font-size: 21px;
  font-weight: 700;
  color: #e6f7ff;
  font-variant-numeric: tabular-nums;
}
.image-stat small { display: block; margin-top: 4px; font-size: 10px; color: #58748c; }
.image-stat:hover { transform: translateY(-2px); border-color: var(--tone); box-shadow: 0 10px 22px rgba(3, 18, 30, .5); }
.image-stat--total { --tone: #25d9ff; }
.image-stat--pending { --tone: #ffbe5c; }
.image-stat--running { --tone: #3f9dff; }
.image-stat--done { --tone: #2ee6b0; }
.image-stat--failed { --tone: #ff6b81; }
.image-stat--size { --tone: #8f7dff; }

.image-panel { padding: 14px 16px 16px; }
.image-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.image-toolbar__right { margin-left: auto; display: flex; align-items: center; gap: 8px; }
.image-hint { margin: -4px 0 12px; font-size: 11px; color: #6f8ba2; }

.image-grid-wrap { min-height: 200px; }
.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(196px, 1fr));
  gap: 12px;
}
.image-card {
  overflow: hidden;
  border: 1px solid #1e4057;
  border-radius: 10px;
  background: linear-gradient(160deg, #0b2439, #091c2e);
  transition: transform .26s ease, border-color .26s ease, box-shadow .26s ease;
}
.image-card:hover {
  transform: translateY(-3px);
  border-color: #2e7fa3;
  box-shadow: 0 12px 26px rgba(3, 18, 30, .55);
}
.image-card__thumb {
  position: relative;
  aspect-ratio: 4 / 3;
  background: #06131f;
  cursor: zoom-in;
}
.image-card__thumb img { display: block; width: 100%; height: 100%; object-fit: cover; }
.image-card__video {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  font-size: 12px;
  letter-spacing: 2px;
  color: #5f93ad;
  background: repeating-linear-gradient(45deg, #0a1e2f, #0a1e2f 8px, #0c2436 8px, #0c2436 16px);
}
.image-card__state {
  position: absolute;
  top: 8px;
  left: 8px;
  padding: 2px 7px;
  border-radius: 9px;
  font-size: 10px;
  color: #a9c6d8;
  background: rgba(4, 20, 32, .8);
  border: 1px solid rgba(120, 160, 190, .35);
}
.image-card.is-undetected .image-card__state { color: #ffd08a; border-color: rgba(255, 190, 92, .5); }
.image-card.is-detecting .image-card__state { color: #8ec4ff; border-color: rgba(63, 157, 255, .5); }
.image-card.is-detected .image-card__state { color: #7af0c8; border-color: rgba(46, 230, 176, .5); }
.image-card.is-failed .image-card__state { color: #ff9fae; border-color: rgba(255, 107, 129, .5); }
.image-card__gps {
  position: absolute;
  top: 8px;
  right: 8px;
  padding: 2px 6px;
  border-radius: 9px;
  font-size: 10px;
  color: #9fe8ff;
  background: rgba(6, 32, 48, .8);
  border: 1px solid rgba(37, 217, 255, .4);
}
.image-card__meta { padding: 9px 10px 10px; }
.image-card__meta b {
  display: block;
  font-size: 12px;
  font-weight: 500;
  color: #dff2ff;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.image-card__meta small { display: block; margin-top: 4px; font-size: 10px; color: #6f8ba2; }
.image-card__actions { display: flex; gap: 8px; margin-top: 8px; }
.image-card__actions button {
  padding: 3px 9px;
  border: 1px solid rgba(37, 217, 255, .35);
  border-radius: 5px;
  background: rgba(37, 217, 255, .08);
  color: #9fe8ff;
  font-size: 10px;
}
.image-card__actions button.is-danger {
  border-color: rgba(255, 107, 129, .35);
  background: rgba(255, 107, 129, .08);
  color: #ffb3bd;
}

.image-meter {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.image-meter__bar {
  display: flex;
  flex: 1;
  min-width: 220px;
  height: 7px;
  border-radius: 4px;
  overflow: hidden;
  background: #0a1f31;
}
.image-meter__bar i { display: block; height: 100%; transition: width .4s ease; }
.image-meter__bar .is-pending { background: #ffbe5c; }
.image-meter__bar .is-running { background: #3f9dff; }
.image-meter__bar .is-done { background: #2ee6b0; }
.image-meter__bar .is-failed { background: #ff6b81; }
.image-meter__legend { display: flex; gap: 12px; font-size: 11px; color: #7c9bb2; flex-wrap: wrap; }
.image-meter__legend > span { display: inline-flex; align-items: center; gap: 5px; }
.image-meter__legend i { display: inline-block; width: 7px; height: 7px; border-radius: 2px; }
.image-meter__legend .is-pending { background: #ffbe5c; }
.image-meter__legend .is-running { background: #3f9dff; }
.image-meter__legend .is-done { background: #2ee6b0; }
.image-meter__legend .is-failed { background: #ff6b81; }

.image-state {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 11px;
  border: 1px solid rgba(120, 160, 190, .35);
  color: #9db8cb;
}
.image-state.is-undetected { border-color: rgba(255, 190, 92, .45); color: #ffd08a; background: rgba(255, 190, 92, .08); }
.image-state.is-detecting { border-color: rgba(63, 157, 255, .45); color: #8ec4ff; background: rgba(63, 157, 255, .08); }
.image-state.is-detected { border-color: rgba(46, 230, 176, .45); color: #7af0c8; background: rgba(46, 230, 176, .08); }
.image-state.is-failed { border-color: rgba(255, 107, 129, .45); color: #ff9fae; background: rgba(255, 107, 129, .08); }

.image-empty { padding: 24px 0; text-align: center; }
.image-empty p { margin: 0 0 6px; color: #c7e0ee; font-size: 13px; }
.image-empty p.muted { color: #6f8ba2; font-size: 12px; margin-bottom: 12px; }

.drawer-body { display: flex; flex-direction: column; gap: 18px; }
.drawer-step h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 9px;
  font-size: 13px;
  font-weight: 600;
  color: #dff2ff;
}
.drawer-step h3 b {
  display: grid;
  place-items: center;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  font-size: 11px;
  color: #04131f;
  background: linear-gradient(135deg, #4be6ff, #2b8cff);
}
.drawer-count { margin-left: auto; font-size: 11px; font-weight: 400; color: #6f8ba2; }
.drawer-hint { margin: 8px 0 0; font-size: 11px; color: #ffbe5c; }
.drawer-auto { display: flex; align-items: center; font-size: 12px; color: #a9c6d8; }

.queue { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 7px; max-height: 260px; overflow-y: auto; }
.queue li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border: 1px solid #1e4057;
  border-radius: 7px;
  background: #0a2033;
}
.queue__main { flex: 1; min-width: 0; }
.queue__main b { display: block; font-size: 12px; color: #d9edf8; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.queue__main small { display: block; margin-top: 3px; font-size: 10px; color: #6f8ba2; }
.queue__main :deep(.el-progress) { margin-top: 6px; }
.queue__state { flex: 0 0 auto; font-size: 11px; color: #7c9bb2; }
.queue li.is-done .queue__state { color: #7af0c8; }
.queue li.is-duplicate .queue__state { color: #ffbe5c; }
.queue li.is-error .queue__state { color: #ff9fae; }
.queue__retry {
  border: 1px solid rgba(37, 217, 255, .4);
  border-radius: 5px;
  background: rgba(37, 217, 255, .08);
  color: #9fe8ff;
  font-size: 10px;
  padding: 3px 7px;
}
.drawer-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.drawer-footer__actions { display: flex; gap: 8px; }

@keyframes image-edge {
  0%, 100% { opacity: .4; }
  50% { opacity: 1; }
}

@media (max-width: 1280px) {
  .image-stats { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 720px) {
  .image-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .image-toolbar__right { margin-left: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .image-stat::before { animation: none; }
}
</style>

<style>
.el-drawer.image-drawer {
  background: #071a2b;
  border-left: 1px solid rgba(62, 170, 234, .22);
  color: #dff2ff;
}
.el-drawer.image-drawer .el-drawer__header {
  margin-bottom: 0;
  padding: 16px 20px;
  color: #e8f8ff;
  border-bottom: 1px solid rgba(62, 170, 234, .18);
}
.el-drawer.image-drawer .el-drawer__body { padding: 18px 20px; }
.el-drawer.image-drawer .el-drawer__footer {
  padding: 12px 20px;
  border-top: 1px solid rgba(62, 170, 234, .18);
}
.el-drawer.image-drawer .el-upload-dragger {
  background: #0a2033;
  border: 1px dashed rgba(62, 170, 234, .35);
  border-radius: 8px;
  padding: 26px 12px;
}
.el-drawer.image-drawer .el-upload-dragger:hover { border-color: #25d9ff; }
.el-drawer.image-drawer .el-upload__text { color: #a9c6d8; font-size: 12px; }
.el-drawer.image-drawer .el-upload__text em { color: #25d9ff; font-style: normal; }
.el-drawer.image-drawer .el-icon--upload { color: #3aa8cc; font-size: 38px; margin-bottom: 8px; }
</style>
