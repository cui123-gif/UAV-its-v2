<template>
  <div class="video-page">
    <header class="video-heading">
      <div class="video-heading__fx" aria-hidden="true">
        <span class="vh-crt" />
        <span class="vh-sweep" />
        <span class="vh-rec">LIVE ANALYSIS</span>
        <span class="vh-track"><b>TARGET 0.97</b></span>
        <span class="vh-lock"><i /><i /><i /><i /></span>
        <span class="vh-rings"><i /><i /></span>
        <span class="vh-ticks" />
      </div>
      <div><span>REAL FLIGHT VIDEO ANALYSIS</span><h1>无人机视频智能检测</h1><p>上传真实飞行录像或巡检图片，支持重复检测；检测完成后由巡检人员主动提交复核。</p></div>
      <div class="video-heading__link"><i /> 原始文件私有存储 <b>MODEL PIPELINE</b></div>
    </header>
    <p class="video-model-notice">视频逐帧检测并关联目标。跟踪编号可在带框视频、关键帧和病害明细中核对。</p>

    <section v-if="auth.can('video:write')" data-testid="video-upload-zone" class="video-upload-zone">
      <div class="video-upload-zone__controls">
        <label>关联巡检任务<select v-model.number="selectedTaskId"><option :value="null">请选择任务</option><option v-for="task in tasks" :key="task.id" :value="task.id">{{ task.code }} · {{ task.name }}</option></select></label>
        <label>采样间隔<input v-model.number="sampleInterval" type="number" min="0.5" max="30" step="0.5" /><span>秒</span></label>
      </div>
      <label class="video-drop"><input type="file" accept=".mp4,.mov,.avi,.mkv,.jpg,.jpeg,.png,.tif,.tiff" @change="onFileChange" /><b>拖入或选择飞行录像 / 巡检图片</b><small>支持 MP4 / MOV / AVI / MKV / JPG / PNG / TIFF；每次上传都会生成独立检测任务</small></label>
      <div v-if="uploading" class="upload-meter"><i :style="{ width: `${uploadProgress}%` }" /><span>正在安全上传 {{ uploadProgress }}%</span></div>
    </section>

    <section class="video-workbench">
      <aside><div class="section-title"><span>检测任务流</span><button @click="load">刷新</button></div>
        <div v-if="listError" class="video-empty danger">任务加载失败，请点击刷新重试</div>
        <div v-if="loading" class="video-empty">正在读取任务…</div>
        <div v-else-if="!listError && !jobs.length" class="video-empty">暂无视频检测任务</div>
        <VideoJobCard v-for="job in jobs" :key="job.id" :job="job" :can-retry="auth.can('video:write')" @select="selectJob" @retry="retryJob" />
      </aside>
      <main>
        <div v-if="detail" class="job-context" data-testid="job-context">
          <button type="button" class="ctx-link" data-testid="ctx-task" :disabled="!linkedTaskId" @click="gotoTask">关联任务 {{ taskText }}</button>
          <span class="ctx-item">路段 <b data-testid="ctx-road">{{ roadText }}</b></span>
          <button type="button" class="ctx-link" data-testid="ctx-route" :disabled="!detailRoute" @click="gotoRoute">航线 {{ routeText }}</button>
          <span class="ctx-item">时长 / 帧率 <b data-testid="ctx-media">{{ mediaText }}</b></span>
          <span class="ctx-item">耗时 <b data-testid="ctx-timing">{{ timingText }}</b></span>
        </div>

        <div v-if="detail && (detail.annotated_video_url || detail.segments?.length)" class="annotated-video">
          <div class="section-title"><span>带框检测视频</span><button v-if="videoUrl" @click="downloadVideo">下载 MP4</button></div>
          <DetectionTimeline :segments="detail.segments || []" :duration-ms="videoDurationMs"
                             :active-ms="activeMs" :can-write="auth.can('video:write')"
                             @seek="seekTo" @select-image="openFrameImage" />
          <video v-if="videoUrl" ref="videoEl" :src="videoUrl" controls playsinline preload="metadata"
                 @loadedmetadata="onVideoMetadata" />
          <div v-else-if="detail.annotated_video_url" class="video-empty">正在加载检测视频…</div>
          <div v-else class="video-empty">带框检测视频尚未生成，完成后时间段可直接定位</div>
        </div>

        <section v-if="detail" class="result-dest">
          <div v-if="auth.can('review:submit') && detail.status === 'completed'" class="toolbar">
            <el-button type="primary" :loading="publishing" @click="publishVideo">提交本次视频巡检结果</el-button>
            <el-input v-model="submissionNote" placeholder="退回重提时填写补充说明" maxlength="500" />
          </div>
          <div class="section-title"><span>结果去向</span><b data-testid="dest-scope">{{ detail.filename }}</b></div>
          <ul>
            <li><button v-if="auth.can('review:write')" type="button" data-testid="dest-review" @click="router.push('/review')">复核进度</button><span data-testid="dest-review-value">{{ reviewProgressText }}</span></li>
            <li><button type="button" data-testid="dest-orders" @click="router.push(orderDestination)">已生成工单</button><span data-testid="dest-orders-value">{{ orderCountText }}</span></li>
            <li><button type="button" data-testid="dest-detections" @click="router.push(`/detections?job_id=${detail.id}`)">检出病害</button><span data-testid="dest-detections-value">{{ detectionCountText }}</span></li>
          </ul>
        </section>

        <div class="section-title"><span>病害关键帧 / 图片</span><b v-if="detail">{{ detail.positive_frames ?? '-' }} 帧 / {{ detail.detection_count ?? '-' }} 处</b></div>
        <div v-if="detailError" class="video-empty danger">结果加载失败，请重新选择任务</div>
        <div v-else-if="!detail" class="video-empty">从左侧选择检测任务查看结果</div>
        <div v-else-if="detail.status === 'completed' && !detail.results?.length" class="video-empty">本次检测未检出病害</div>
        <div v-else-if="detail.status !== 'completed' && !detail.results?.length" class="video-empty">任务处理中，已完成的阳性结果会实时显示</div>
        <div v-else class="frame-grid">
          <DetectionFrameCard v-for="item in detail.results" :key="item.image.id" :result="item"
                              :job-id="detail.id"                               :can-assess="auth.can('assessment:write')" :can-order="auth.can('order:manage')"
                              @seek="seekTo" @assess="generateAssessment" @create-order="createOrder" />
        </div>
      </main>
    </section>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { assessmentsApi, ordersApi, tasksApi, videoInspectionsApi, reviewsApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
import VideoJobCard from '@/components/video/VideoJobCard.vue'
import DetectionFrameCard from '@/components/video/DetectionFrameCard.vue'
import DetectionTimeline from '@/components/video/DetectionTimeline.vue'

const auth = useAuthStore(); const route = useRoute(); const router = useRouter()
const tasks = ref([]); const jobs = ref([]); const detail = ref(null)
const publishing = ref(false)
const submissionNote = ref('')
async function publishVideo() {
  if (publishing.value || detail.value?.status !== 'completed') return
  publishing.value = true
  try {
    const result = await reviewsApi.submitResults({scope:'video', scope_id:detail.value.id, note:submissionNote.value})
    ElMessage.success(result.already_submitted ? '本次结果已提交' : '巡检结果已提交复核')
    submissionNote.value = ''
    await reloadDetail()
  } finally { publishing.value = false }
}
const selectedTaskId = ref(null); const sampleInterval = ref(2); const loading = ref(false); const detailError = ref(false); const listError = ref(false)
const uploading = ref(false); const uploadProgress = ref(0); let poller; let disposed = false
const videoUrl = ref(null)
const videoEl = ref(null); const activeMs = ref(null); const videoDurationMs = ref(null)
const taskFilter = ref(Number(route?.query?.task_id) || null)
const allowed = new Set(['mp4','mov','avi','mkv','jpg','jpeg','png','tif','tiff'])
const REVIEW_LABEL = { pending: '待复核', confirmed: '已确认', modified: '已修正', rejected: '已驳回', false_positive: '误报' }

async function load() {
  loading.value = true
  try { jobs.value = await videoInspectionsApi.list(taskFilter.value ? { task_id: taskFilter.value } : undefined); listError.value = false }
  catch { listError.value = true }
  finally { loading.value = false }
}
async function selectJob(job) { detailError.value = false; activeMs.value = null; try { detail.value = await videoInspectionsApi.get(job.id) } catch { detailError.value = true } }
async function refreshActive() { for (const job of jobs.value.filter((item) => ['queued','processing','retrying'].includes(item.status))) { try { const fresh = await videoInspectionsApi.get(job.id); Object.assign(job, fresh); if (detail.value?.id === job.id) detail.value = fresh } catch { detailError.value = true } } }
async function reloadDetail() { if (!detail.value?.id) return; try { detail.value = await videoInspectionsApi.get(detail.value.id) } catch { detailError.value = true } }
async function retryJob(job) { const fresh = await videoInspectionsApi.retry(job.id); Object.assign(job, fresh); detail.value = fresh }
function downloadVideo() { const link = document.createElement('a'); link.href = videoUrl.value; link.download = `inspection-${detail.value.id}.mp4`; link.click() }

/* ---- 视频定位：时间段/关键帧 -> video.currentTime ---- */
function clock(ms) {
  if (!Number.isFinite(ms) || ms < 0) return '未知'
  const total = Math.floor(ms / 1000)
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}
function seekTo(ms) {
  if (typeof ms !== 'number' || !Number.isFinite(ms)) return
  activeMs.value = ms
  const video = videoEl.value
  if (!video) return
  try { video.currentTime = ms / 1000 } catch { /* 元数据尚未就绪 */ }
  try { const played = video.play?.(); if (played && typeof played.catch === 'function') played.catch(() => {}) } catch { /* 浏览器可能拦截自动播放 */ }
}
function openFrameImage(imageId) {
  const hit = (detail.value?.results || []).find((item) => item.image?.id === imageId)
  if (hit) seekTo(hit.timestamp_ms)
}
function onTimeUpdate(event) { activeMs.value = Math.round((event.target?.currentTime || 0) * 1000) }
/* 时长取自带框视频自身的元数据：后端逐帧写出，故与原始视频等长 */
function onVideoMetadata(event) {
  const seconds = Number(event?.target?.duration)
  videoDurationMs.value = Number.isFinite(seconds) && seconds > 0 ? Math.round(seconds * 1000) : null
}
const fpsText = computed(() => {
  const seconds = videoDurationMs.value ? videoDurationMs.value / 1000 : null
  const frames = detail.value?.total_frames
  if (!seconds || !Number.isFinite(frames) || frames <= 0) return '帧率未知'
  return `${Math.round(frames / seconds * 10) / 10} fps`
})
let boundVideo = null
function unbindVideo() { boundVideo?.removeEventListener('timeupdate', onTimeUpdate); boundVideo = null }
function bindVideo() {
  if (boundVideo === videoEl.value) return
  unbindVideo()
  boundVideo = videoEl.value
  boundVideo?.addEventListener('timeupdate', onTimeUpdate)
}
watch(videoEl, bindVideo)

/* ---- 上下文栏：全部取接口的真实字段 ---- */
const detailTask = computed(() => detail.value?.task || null)
const linkedTaskId = computed(() => detailTask.value?.id ?? detail.value?.task_id ?? null)
const taskText = computed(() => {
  const parts = [detail.value?.task_code || detailTask.value?.code, detail.value?.task_name || detailTask.value?.name].filter(Boolean)
  return parts.length ? parts.join(' · ') : '未关联任务'
})
const roadText = computed(() => detail.value?.road?.name || '未关联路段')
const detailRoute = computed(() => detail.value?.route || null)
const routeText = computed(() => {
  const item = detailRoute.value
  if (!item) return '未关联航线'
  return `${item.name || item.code || '未命名航线'}（${item.waypoint_count ?? '未知'} 航点）`
})
const mediaText = computed(() => `${clock(videoDurationMs.value)} / ${fpsText.value}`)
const timingText = computed(() => {
  const item = detail.value || {}
  const parts = []
  if (item.elapsed_seconds != null) parts.push(`已用 ${Math.round(item.elapsed_seconds)} 秒`)
  if (item.eta_seconds != null) parts.push(`预计剩余 ${Math.ceil(item.eta_seconds)} 秒`)
  return parts.length ? parts.join(' · ') : '处理中，暂无预估'
})
function gotoTask() { if (linkedTaskId.value) router.push(`/tasks/${linkedTaskId.value}`) }
function gotoRoute() { if (detailRoute.value?.id) router.push(`/routes?selected=${detailRoute.value.id}`) }

/* ---- 结果去向：只用接口返回值，缺失即标注未知 ---- */
const reviewProgressText = computed(() => {
  const summary = detail.value?.review_summary
  if (!summary) return '后端未返回复核统计'
  return [ ...(summary.draft ? [`待提交 ${summary.draft}`] : []), ...(summary.returned ? [`待补充 ${summary.returned}`] : []), ...Object.keys(REVIEW_LABEL).map((key) => `${REVIEW_LABEL[key]} ${summary[key] ?? '-'}`)].join(' · ')
})
const orderCountText = computed(() => (detail.value?.order_count == null ? '后端未返回工单数' : `${detail.value.order_count} 单`))
const detectionCountText = computed(() => (detail.value?.detection_count == null ? '后端未返回检出数' : `${detail.value.detection_count} 处`))
const firstDetectionId = computed(() => (detail.value?.results || []).map((item) => item.detections?.[0]?.id).find((id) => id != null) ?? null)
const orderDestination = computed(() => {
  const id = firstDetectionId.value
  return id != null ? `/orders?detection_id=${id}` : '/orders'
})

/* ---- 帧级处置：评估与工单 ---- */
const priorityOf = (level) => (level >= 4 ? 'urgent' : level === 3 ? 'high' : 'normal')
async function generateAssessment(detection) {
  try { await assessmentsApi.generate(detection.id); ElMessage.success('已生成危害评估') } catch { /* 错误由请求拦截器提示 */ }
  await reloadDetail()
}
async function createOrder(detection) {
  const code = detail.value?.task_code || detailTask.value?.code
  const title = [detection.cls_name || detection.cls || '路面病害', code && `任务 ${code}`].filter(Boolean).join(' · ')
  try {
    await ordersApi.create({ title, detection_id: detection.id, priority: priorityOf(detection.level),
      assignee_unit: null, deadline: null, est_cost: null })
    ElMessage.success('已创建养护工单')
  } catch { /* 错误由请求拦截器提示 */ }
  await reloadDetail()
}

watch(() => detail.value?.annotated_video_url, async (url, _previous, onCleanup) => {
  if (videoUrl.value) URL.revokeObjectURL(videoUrl.value)
  videoUrl.value = null
  videoDurationMs.value = null
  if (!url) return
  let cancelled = false
  onCleanup(() => { cancelled = true })
  try {
    const blob = await videoInspectionsApi.annotatedVideo(detail.value.id)
    if (cancelled || disposed) return
    videoUrl.value = URL.createObjectURL(blob)
  } catch { /* request interceptor shows the error */ }
})
async function uploadSelectedFile(file) {
  if (!selectedTaskId.value) return ElMessage.warning('请先选择关联巡检任务')
  const ext = file.name.split('.').pop()?.toLowerCase(); if (!allowed.has(ext)) return ElMessage.error('仅支持 MP4 / MOV / AVI / MKV / JPG / PNG / TIFF')
  if (file.size > 1024 * 1024 * 1024) return ElMessage.error('文件超过 1024MB 上限')
  const form = new FormData(); form.append('file', file); form.append('task_id', String(selectedTaskId.value)); form.append('sample_interval_seconds', String(sampleInterval.value))
  uploading.value = true; uploadProgress.value = 0
  try { const job = await videoInspectionsApi.upload(form, (event) => { if (event.total) uploadProgress.value = Math.round(event.loaded / event.total * 100) }); jobs.value.unshift(job); detail.value = job; ElMessage.success('文件已入队，后台开始检测') }
  finally { uploading.value = false }
}
function onFileChange(event) { const file = event.target.files?.[0]; if (file) uploadSelectedFile(file).catch(() => {}); event.target.value = '' }

async function preselectFromQuery() {
  const jobId = Number(route?.query?.job_id) || null
  if (jobId) { await selectJob(jobs.value.find((item) => item.id === jobId) || { id: jobId }); return }
  if (!taskFilter.value) return
  const job = jobs.value.find((item) => (item.task_id ?? item.task?.id) === taskFilter.value)
  if (job) await selectJob(job)
}

onMounted(async () => {
  selectedTaskId.value = taskFilter.value
  try { tasks.value = await tasksApi.list() } catch { tasks.value = [] }
  if (disposed) return
  await load()
  if (disposed) return
  await preselectFromQuery()
  if (disposed) return
  poller = window.setInterval(refreshActive, 2000)
})
onBeforeUnmount(() => {
  disposed = true; window.clearInterval(poller); unbindVideo()
  if (videoUrl.value) URL.revokeObjectURL(videoUrl.value)
})
defineExpose({ uploadSelectedFile, selectedTaskId, seekTo, selectJob })
</script>

<style scoped>
.video-page{min-height:100%;color:#dceefa}.video-heading{display:flex;justify-content:space-between;gap:20px;align-items:flex-end;padding:18px 22px;margin-bottom:14px;border:1px solid rgba(46,156,213,.22);background:linear-gradient(120deg,rgba(9,39,65,.9),rgba(5,18,32,.8));clip-path:polygon(0 0,98% 0,100% 24%,100% 100%,2% 100%,0 76%)}.video-heading span{color:#29d9ff;font-size:10px;letter-spacing:3px}.video-heading h1{font-size:24px;margin:7px 0}.video-heading p{margin:0;color:#7899ae;font-size:11px}.video-heading__link{font-size:10px;color:#7d9db1}.video-heading__link i{display:inline-block;width:7px;height:7px;border-radius:50%;background:#20dfa1;box-shadow:0 0 9px #20dfa1}.video-heading__link b{display:block;color:#25d8ff;margin-top:7px}.video-upload-zone{display:grid;grid-template-columns:300px 1fr;gap:15px;padding:15px;margin-bottom:14px;border:1px solid #174160;background:rgba(6,26,45,.82);border-radius:10px}.video-upload-zone__controls{display:grid;gap:10px}.video-upload-zone label{font-size:10px;color:#7194aa}.video-upload-zone select,.video-upload-zone input[type=number]{width:100%;margin-top:5px;padding:9px;border:1px solid #1a4a6e;background:#081b2d;color:#d9efff;border-radius:5px}.video-drop{display:grid;place-items:center;align-content:center;border:1px dashed #247aa7;border-radius:8px;min-height:105px;cursor:pointer;background:rgba(20,94,130,.08)}.video-drop input{display:none}.video-drop b{color:#43ddff}.video-drop small{margin-top:7px}.upload-meter{grid-column:1/-1;position:relative;height:22px;background:#071a2b;border-radius:5px;overflow:hidden}.upload-meter i{display:block;height:100%;background:linear-gradient(90deg,#1e91e8,#24dfcb)}.upload-meter span{position:absolute;inset:0;display:grid;place-items:center;font-size:9px}.video-workbench{display:grid;grid-template-columns:minmax(280px,34%) 1fr;gap:14px}.video-workbench>aside,.video-workbench>main{min-height:480px;padding:14px;border:1px solid rgba(46,145,195,.2);background:rgba(5,20,35,.8);border-radius:10px}.video-workbench>aside{display:flex;flex-direction:column;gap:10px}.section-title{display:flex;justify-content:space-between;align-items:center;color:#9fc5d9;font-size:11px;padding-bottom:10px;border-bottom:1px solid #17364e}.section-title button{background:transparent;border:0;color:#2bd6ff;cursor:pointer}.video-empty{min-height:180px;display:grid;place-items:center;color:#628198;font-size:11px}.video-empty.danger{color:#ff7688}.frame-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px}@media(max-width:900px){.video-upload-zone,.video-workbench{grid-template-columns:1fr}.frame-grid{grid-template-columns:1fr}.video-heading{align-items:flex-start;flex-direction:column}}
.video-model-notice{margin:-3px 0 14px;padding:10px 14px;border:1px solid #75623a;border-radius:7px;background:#3b321b66;color:#e6c98d;font-size:11px;line-height:1.6}
.annotated-video{margin-bottom:18px}.annotated-video video{display:block;width:100%;max-height:480px;margin:12px 0;background:#000;border-radius:7px}
.job-context{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;padding:11px 14px;margin-bottom:12px;border:1px solid rgba(46,156,213,.2);border-radius:8px;background:rgba(8,28,48,.72);font-size:10px;color:#7d9db1}
.job-context .ctx-item b{color:#cfeaf8;font-weight:600}
.job-context .ctx-link{border:0;background:transparent;color:#2bd6ff;font-size:10px;cursor:pointer;padding:0}
.job-context .ctx-link:disabled{color:#4d6a7f;cursor:not-allowed}
.result-dest{margin-bottom:16px}
.result-dest ul{list-style:none;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:12px 0 0;padding:0}
.result-dest li{border:1px solid rgba(46,145,195,.18);border-radius:8px;background:rgba(9,32,54,.7);padding:10px 12px;display:flex;flex-direction:column;gap:6px}
.result-dest li button{border:0;background:transparent;color:#2bd6ff;font-size:10px;text-align:left;padding:0;cursor:pointer}
.result-dest li span{color:#cfeaf8;font-size:11px}
@media(max-width:1100px){.result-dest ul{grid-template-columns:1fr}}
</style>

<style scoped>
/* ---- 视频监控：扫描 / 识别 / 锁定 ---- */
.video-heading {
  position: relative;
  overflow: hidden;
  background:
    radial-gradient(circle at 62% 48%, rgba(20, 120, 150, .22), transparent 46%),
    radial-gradient(circle at 90% -10%, rgba(37, 217, 255, .16), transparent 48%),
    linear-gradient(120deg, #05192a 0%, #071f33 46%, #04101b 100%);
}
.video-heading > div:not(.video-heading__fx) { position: relative; z-index: 2; }
.video-heading__fx {
  position: absolute;
  inset: 0;
  z-index: 0;
  overflow: hidden;
  pointer-events: none;
}
.video-heading::after {
  content: '';
  position: absolute;
  left: 5%;
  right: 4%;
  bottom: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(37, 217, 255, .5), transparent);
}

/* 监控画面 CRT 横纹 */
.vh-crt {
  position: absolute;
  inset: -20% 0;
  background: repeating-linear-gradient(180deg,
    rgba(120, 230, 255, .06) 0 1px,
    transparent 1px 4px);
  animation: vh-crt 6s linear infinite;
}
@keyframes vh-crt { to { transform: translateY(8px); } }

/* 竖向扫描光柱（带拖尾） */
.vh-sweep {
  position: absolute;
  top: -12%;
  bottom: -12%;
  width: 18%;
  background: linear-gradient(90deg,
    transparent,
    rgba(37, 217, 255, .04) 52%,
    rgba(120, 240, 255, .26) 88%,
    rgba(160, 248, 255, .85) 99%,
    transparent);
  filter: blur(1.2px);
  animation: vh-sweep 6.8s cubic-bezier(.45, .05, .55, .95) infinite;
}
@keyframes vh-sweep {
  0% { transform: translateX(-130%); opacity: 0; }
  8% { opacity: .9; }
  92% { opacity: .9; }
  100% { transform: translateX(680%); opacity: 0; }
}

/* 录制指示灯 */
.vh-rec {
  position: absolute;
  left: 39%;
  top: 13%;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 8px;
  letter-spacing: 1.8px;
  color: rgba(255, 138, 149, .8);
  white-space: nowrap;
}
.vh-rec::before {
  content: '';
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #ff5f6d;
  box-shadow: 0 0 9px #ff5f6d;
  animation: vh-rec 1.4s ease-in-out infinite;
}
@keyframes vh-rec {
  0%, 100% { opacity: 1; box-shadow: 0 0 9px #ff5f6d; }
  50% { opacity: .25; box-shadow: 0 0 2px #ff5f6d; }
}

/* 移动目标追踪框（识别中） */
.vh-track {
  position: absolute;
  width: 80px;
  height: 46px;
  border: 1.5px solid rgba(53, 240, 208, .9);
  box-shadow: 0 0 14px rgba(53, 240, 208, .28), inset 0 0 10px rgba(53, 240, 208, .1);
  animation: vh-track 11s ease-in-out infinite;
}
.vh-track::before,
.vh-track::after {
  content: '';
  position: absolute;
  background: rgba(53, 240, 208, .5);
}
.vh-track::before { left: 50%; top: 0; bottom: 0; width: 1px; }
.vh-track::after { top: 50%; left: 0; right: 0; height: 1px; }
.vh-track b {
  position: absolute;
  left: -1px;
  bottom: 100%;
  margin-bottom: 4px;
  padding: 1px 5px;
  font-size: 8px;
  font-weight: 500;
  letter-spacing: .6px;
  color: #04221d;
  background: #35f0d0;
  white-space: nowrap;
}
@keyframes vh-track {
  0%, 8% { left: 42%; top: 40%; }
  18%, 24% { left: 49%; top: 28%; }
  34%, 40% { left: 45%; top: 50%; }
  50%, 56% { left: 53%; top: 33%; }
  66%, 72% { left: 48%; top: 46%; }
  82%, 100% { left: 54%; top: 38%; }
}

/* 已锁定目标（红色角标） */
.vh-lock {
  position: absolute;
  left: 61%;
  top: 34%;
  width: 58px;
  height: 36px;
  animation: vh-lock 5.2s ease-in-out infinite;
}
.vh-lock i {
  position: absolute;
  width: 10px;
  height: 10px;
  border: 2px solid #ff5f6d;
  filter: drop-shadow(0 0 5px rgba(255, 95, 109, .85));
}
.vh-lock i:nth-child(1) { left: -1px; top: -1px; border-right: 0; border-bottom: 0; }
.vh-lock i:nth-child(2) { right: -1px; top: -1px; border-left: 0; border-bottom: 0; }
.vh-lock i:nth-child(3) { left: -1px; bottom: -1px; border-right: 0; border-top: 0; }
.vh-lock i:nth-child(4) { right: -1px; bottom: -1px; border-left: 0; border-top: 0; }
@keyframes vh-lock {
  0%, 28% { opacity: 0; transform: scale(1.4); }
  40%, 76% { opacity: 1; transform: scale(1); }
  88%, 100% { opacity: 0; transform: scale(1.12); }
}

/* 锁定脉冲环 */
.vh-rings {
  position: absolute;
  left: 61%;
  top: 34%;
  width: 58px;
  height: 36px;
}
.vh-rings i {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 26px;
  height: 26px;
  margin: -13px 0 0 -13px;
  border: 1px solid rgba(255, 95, 109, .55);
  border-radius: 50%;
  animation: vh-ring 3.6s ease-out infinite;
}
.vh-rings i:last-child { animation-delay: 1.8s; }
@keyframes vh-ring {
  0% { transform: scale(.45); opacity: 0; }
  22% { opacity: .6; }
  100% { transform: scale(4.6); opacity: 0; }
}

/* 底部 HUD 刻度 */
.vh-ticks {
  position: absolute;
  right: 13%;
  bottom: 9%;
  width: 104px;
  height: 5px;
  background: repeating-linear-gradient(90deg, rgba(76, 224, 255, .8) 0 1px, transparent 1px 8px);
  animation: vh-ticks 3.2s ease-in-out infinite;
}
@keyframes vh-ticks {
  0%, 100% { opacity: .22; }
  50% { opacity: .8; }
}

@media (max-width: 1080px) {
  .vh-rec,
  .vh-rings,
  .vh-ticks { display: none; }
  .vh-lock { left: 64%; }
}
@media (max-width: 860px) {
  .vh-track,
  .vh-lock { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .vh-crt,
  .vh-sweep,
  .vh-rec::before,
  .vh-track,
  .vh-lock,
  .vh-rings i,
  .vh-ticks { animation: none; }
}
</style>
