<template>
  <div class="video-page">
    <header class="video-heading">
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
