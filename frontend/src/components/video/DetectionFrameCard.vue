<template>
  <article class="frame-card">
    <div class="frame-canvas" role="button" tabindex="0" data-testid="frame-canvas"
         :aria-label="`定位到 ${timeText}`" :style="canvasStyle"
         @click="emitSeek" @keydown.enter.prevent="emitSeek">
      <img :src="result.image.url" :alt="result.image.filename" />
      <span v-for="item in result.detections" :key="`box-${item.id}`" class="frame-detection-box"
            :style="boxStyle(item)">
        <em>{{ labelOf(item) }}</em>
      </span>
    </div>
    <div class="frame-meta"><span>帧 {{ result.frame_index ?? '未知' }} · {{ timeText }}</span><b>{{ result.detections?.length ?? '-' }} 处病害</b></div>
    <ul class="frame-list">
      <li v-for="item in result.detections" :key="`row-${item.id}`">
        <span class="fl-name">{{ nameOf(item) }}</span>
        <span class="fl-conf">{{ item.conf == null ? '置信度未知' : `${Math.round(item.conf * 100)}%` }}</span>
        <span class="fl-level" :style="{ color: levelColor(item.level) }">{{ levelText(item.level) }}</span>
        <span class="fl-review" :class="`rs-${item.review_status || 'unknown'}`">{{ reviewText(['draft', 'returned'].includes(item.submission_status) ? item.submission_status : item.review_status) }}</span>
        <button v-if="canAssess" type="button" data-testid="frame-assess" @click.stop="$emit('assess', item)">生成评估</button>
        <button v-if="canOrder" type="button" data-testid="frame-order" @click.stop="$emit('create-order', item)">创建工单</button>
      </li>
      <li v-if="!result.detections?.length" class="fl-empty">该帧无检出记录</li>
    </ul>
    <button data-testid="open-detections" class="frame-open" @click="openDetections">查看病害记录 →</button>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
const props = defineProps({
  result: { type: Object, required: true },
  jobId: { type: [Number, String], default: null },
  canAssess: { type: Boolean, default: false },
  canOrder: { type: Boolean, default: false },
})
const emit = defineEmits(['seek', 'assess', 'create-order'])
const router = useRouter()

const LEVEL_COLOR = { 1: '#409eff', 2: '#e6a23c', 3: '#ff7a45', 4: '#f56c6c' }
const LEVEL_LABEL = { 1: 'Ⅰ级', 2: 'Ⅱ级', 3: 'Ⅲ级', 4: 'Ⅳ级' }
const REVIEW_LABEL = { draft: '待提交复核', returned: '待补充巡检',
  pending: '待复核', confirmed: '已确认', modified: '已修正',
  rejected: '已驳回', false_positive: '误报',
}

const timeText = computed(() => (props.result.timestamp_ms == null
  ? '时刻未知' : `${(props.result.timestamp_ms / 1000).toFixed(1)}s`))
const canvasStyle = computed(() => {
  const { width, height } = props.result.image || {}
  return { aspectRatio: width && height ? `${width} / ${height}` : '16 / 9' }
})
const nameOf = (item) => {
  const name = item.cls_name || item.cls || '未知类别'
  return item.track_id == null ? name : `${name} · 轨迹 #${item.track_id}`
}
const labelOf = (item) => [nameOf(item),
  item.conf == null ? '置信度未知' : `${Math.round(item.conf * 100)}%`].join(' · ')
const levelColor = (level) => LEVEL_COLOR[level] || '#5f8298'
const levelText = (level) => LEVEL_LABEL[level] || '等级未知'
const reviewText = (status) => (status ? (REVIEW_LABEL[status] || status) : '复核状态未知')
function emitSeek() { if (props.result.timestamp_ms != null) emit('seek', props.result.timestamp_ms) }
function openDetections() {
  if (props.jobId == null) return router.push('/detections')
  const query = new URLSearchParams({ job_id: String(props.jobId) })
  if (props.result.frame_index != null) query.set('frame', String(props.result.frame_index))
  return router.push(`/detections?${query.toString()}`)
}
function boxStyle(item) { const [x, y, w, h] = item.bbox || [0, 0, 0, 0]; return { left:`${x*100}%`,top:`${y*100}%`,width:`${w*100}%`,height:`${h*100}%` } }
</script>

<style scoped>
.frame-card{border:1px solid rgba(47,157,208,.24);border-radius:10px;background:#091a2b;overflow:hidden}.frame-canvas{position:relative;background:#02080e;cursor:pointer}.frame-canvas img{display:block;width:100%;height:100%;object-fit:contain}.frame-detection-box{position:absolute;border:2px solid #ff566a;background:rgba(255,50,75,.08)}.frame-detection-box em{position:absolute;left:-2px;top:-20px;background:#d9344a;color:#fff;font-size:9px;padding:3px 5px;white-space:nowrap;font-style:normal}.frame-meta{display:flex;justify-content:space-between;padding:10px;color:#779bb2;font-size:10px}.frame-meta b{color:#ff8190}
.frame-list{list-style:none;margin:0;padding:0 10px 8px;display:flex;flex-direction:column;gap:5px;max-height:118px;overflow-y:auto}.frame-list li{display:flex;align-items:center;gap:8px;font-size:10px;color:#7d9fb4;border-top:1px solid #12314a;padding-top:6px}.fl-name{color:#c9e6f5;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.fl-level{font-weight:600}.fl-review{white-space:nowrap}.rs-pending{color:#e6c98d}.rs-confirmed{color:#39e0a2}.rs-modified{color:#2bd6ff}.rs-rejected,.rs-false_positive{color:#ff8292}.fl-empty{color:#5f7f95}.frame-list button{border:1px solid rgba(46,156,213,.42);background:rgba(20,80,120,.24);color:#9fe6ff;border-radius:5px;padding:3px 7px;font-size:9px;cursor:pointer;white-space:nowrap}
.frame-open{width:100%;border:0;border-top:1px solid #153550;background:#0d2841;color:#55dfff;padding:9px;cursor:pointer}
</style>
