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
      <div><span>REAL FLIGHT VIDEO ANALYSIS</span><h1>无人机视频智能检测</h1><p>上传真实飞行录像，后端异步抽帧并调用已部署病害模型；仅阳性关键帧进入系统。</p></div>
      <div class="video-heading__link"><i /> 原始视频私有存储 <b>MODEL PIPELINE</b></div>
    </header>
    <p class="video-model-notice">当前为开源道路病害初版模型，适用于功能联调；车载视角训练，对高空无人机画面可能漏检。所有检测结果须人工复核。</p>

    <section v-if="auth.can('video:write')" data-testid="video-upload-zone" class="video-upload-zone">
      <div class="video-upload-zone__controls">
        <label>关联巡检任务<select v-model.number="selectedTaskId"><option :value="null">请选择任务</option><option v-for="task in tasks" :key="task.id" :value="task.id">{{ task.code }} · {{ task.name }}</option></select></label>
        <label>采样间隔<input v-model.number="sampleInterval" type="number" min="0.5" max="30" step="0.5" /><span>秒</span></label>
      </div>
      <label class="video-drop"><input type="file" accept=".mp4,.mov,.avi,.mkv" @change="onFileChange" /><b>拖入或选择真实飞行录像</b><small>支持 MP4 / MOV / AVI / MKV，上传后可离开页面，后台继续检测</small></label>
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
        <div class="section-title"><span>病害关键帧</span><b v-if="detail">{{ detail.positive_frames || 0 }} 帧 / {{ detail.detection_count || 0 }} 处</b></div>
        <div v-if="detailError" class="video-empty danger">结果加载失败，请重新选择任务</div>
        <div v-else-if="!detail" class="video-empty">从左侧选择检测任务查看结果</div>
        <div v-else-if="detail.status === 'completed' && !detail.results?.length" class="video-empty">本次采样未检出病害</div>
        <div v-else-if="detail.status !== 'completed' && !detail.results?.length" class="video-empty">任务处理中，已完成的阳性帧会实时显示</div>
        <div v-else class="frame-grid"><DetectionFrameCard v-for="item in detail.results" :key="item.image.id" :result="item" /></div>
      </main>
    </section>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { tasksApi, videoInspectionsApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
import VideoJobCard from '@/components/video/VideoJobCard.vue'
import DetectionFrameCard from '@/components/video/DetectionFrameCard.vue'

const auth = useAuthStore(); const tasks = ref([]); const jobs = ref([]); const detail = ref(null)
const selectedTaskId = ref(null); const sampleInterval = ref(2); const loading = ref(false); const detailError = ref(false); const listError = ref(false)
const uploading = ref(false); const uploadProgress = ref(0); let poller; let disposed = false
const allowed = new Set(['mp4','mov','avi','mkv'])

async function load() { loading.value = true; try { jobs.value = await videoInspectionsApi.list(); listError.value = false } catch { listError.value = true } finally { loading.value = false } }
async function selectJob(job) { detailError.value = false; try { detail.value = await videoInspectionsApi.get(job.id) } catch { detailError.value = true } }
async function refreshActive() { for (const job of jobs.value.filter((item) => ['queued','processing'].includes(item.status))) { try { const fresh = await videoInspectionsApi.get(job.id); Object.assign(job, fresh); if (detail.value?.id === job.id) detail.value = fresh } catch { detailError.value = true } } }
async function retryJob(job) { const fresh = await videoInspectionsApi.retry(job.id); Object.assign(job, fresh); detail.value = fresh }
async function uploadSelectedFile(file) {
  if (!selectedTaskId.value) return ElMessage.warning('请先选择关联巡检任务')
  const ext = file.name.split('.').pop()?.toLowerCase(); if (!allowed.has(ext)) return ElMessage.error('仅支持 MP4 / MOV / AVI / MKV')
  if (file.size > 1024 * 1024 * 1024) return ElMessage.error('视频超过 1024MB 上限')
  const form = new FormData(); form.append('file', file); form.append('task_id', String(selectedTaskId.value)); form.append('sample_interval_seconds', String(sampleInterval.value))
  uploading.value = true; uploadProgress.value = 0
  try { const job = await videoInspectionsApi.upload(form, (event) => { if (event.total) uploadProgress.value = Math.round(event.loaded / event.total * 100) }); jobs.value.unshift(job); detail.value = job; ElMessage.success('视频已入队，后台开始检测') }
  finally { uploading.value = false }
}
function onFileChange(event) { const file = event.target.files?.[0]; if (file) uploadSelectedFile(file).catch(() => {}); event.target.value = '' }

onMounted(async () => {
  try { tasks.value = await tasksApi.list() } catch { tasks.value = [] }
  if (disposed) return
  await load()
  if (!disposed) poller = window.setInterval(refreshActive, 2000)
})
onBeforeUnmount(() => { disposed = true; window.clearInterval(poller) })
defineExpose({ uploadSelectedFile, selectedTaskId })
</script>

<style scoped>
.video-page{min-height:100%;color:#dceefa}.video-heading{display:flex;justify-content:space-between;gap:20px;align-items:flex-end;padding:18px 22px;margin-bottom:14px;border:1px solid rgba(46,156,213,.22);background:linear-gradient(120deg,rgba(9,39,65,.9),rgba(5,18,32,.8));clip-path:polygon(0 0,98% 0,100% 24%,100% 100%,2% 100%,0 76%)}.video-heading span{color:#29d9ff;font-size:10px;letter-spacing:3px}.video-heading h1{font-size:24px;margin:7px 0}.video-heading p{margin:0;color:#7899ae;font-size:11px}.video-heading__link{font-size:10px;color:#7d9db1}.video-heading__link i{display:inline-block;width:7px;height:7px;border-radius:50%;background:#20dfa1;box-shadow:0 0 9px #20dfa1}.video-heading__link b{display:block;color:#25d8ff;margin-top:7px}.video-upload-zone{display:grid;grid-template-columns:300px 1fr;gap:15px;padding:15px;margin-bottom:14px;border:1px solid #174160;background:rgba(6,26,45,.82);border-radius:10px}.video-upload-zone__controls{display:grid;gap:10px}.video-upload-zone label{font-size:10px;color:#7194aa}.video-upload-zone select,.video-upload-zone input[type=number]{width:100%;margin-top:5px;padding:9px;border:1px solid #1a4a6e;background:#081b2d;color:#d9efff;border-radius:5px}.video-drop{display:grid;place-items:center;align-content:center;border:1px dashed #247aa7;border-radius:8px;min-height:105px;cursor:pointer;background:rgba(20,94,130,.08)}.video-drop input{display:none}.video-drop b{color:#43ddff}.video-drop small{margin-top:7px}.upload-meter{grid-column:1/-1;position:relative;height:22px;background:#071a2b;border-radius:5px;overflow:hidden}.upload-meter i{display:block;height:100%;background:linear-gradient(90deg,#1e91e8,#24dfcb)}.upload-meter span{position:absolute;inset:0;display:grid;place-items:center;font-size:9px}.video-workbench{display:grid;grid-template-columns:minmax(280px,34%) 1fr;gap:14px}.video-workbench>aside,.video-workbench>main{min-height:480px;padding:14px;border:1px solid rgba(46,145,195,.2);background:rgba(5,20,35,.8);border-radius:10px}.video-workbench>aside{display:flex;flex-direction:column;gap:10px}.section-title{display:flex;justify-content:space-between;align-items:center;color:#9fc5d9;font-size:11px;padding-bottom:10px;border-bottom:1px solid #17364e}.section-title button{background:transparent;border:0;color:#2bd6ff;cursor:pointer}.video-empty{min-height:180px;display:grid;place-items:center;color:#628198;font-size:11px}.video-empty.danger{color:#ff7688}.frame-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px}@media(max-width:900px){.video-upload-zone,.video-workbench{grid-template-columns:1fr}.frame-grid{grid-template-columns:1fr}.video-heading{align-items:flex-start;flex-direction:column}}
.video-model-notice{margin:-3px 0 14px;padding:10px 14px;border:1px solid #75623a;border-radius:7px;background:#3b321b66;color:#e6c98d;font-size:11px;line-height:1.6}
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
