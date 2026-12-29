<template>
  <section class="detection-timeline">
    <header class="tl-head">
      <span>病害时间轴</span>
      <b v-if="durationKnown" data-testid="tl-summary">{{ segments.length }} 段 · 全长 {{ clock(spanMs) }}</b>
      <b v-else-if="scalable" data-testid="tl-summary">{{ segments.length }} 段 · 视频时长未知，按最后检出时刻 {{ clock(spanMs) }} 展示</b>
      <b v-else-if="segments.length" data-testid="tl-summary">{{ segments.length }} 段 · 视频时长未知，仅列出时间段</b>
    </header>

    <div v-if="segments.length && scalable" class="tl-track" data-testid="tl-track">
      <button v-for="seg in segments" :key="`block-${seg.seq}`" type="button" data-testid="tl-block"
              class="tl-block" :style="blockStyle(seg)"
              :class="{ 'is-active': isActive(seg) }"
              :title="`${clock(seg.start_ms)}–${clock(seg.end_ms)} · ${classText(seg)}`"
              :aria-label="`定位到 ${clock(seg.start_ms)}`"
              @click="$emit('seek', seg.start_ms)">
        <span>{{ seg.detection_count ?? '-' }}</span>
      </button>
      <i v-if="activeMs != null" class="tl-playhead" data-testid="tl-playhead" :style="{ left: `${percentOf(activeMs)}%` }" />
      <div class="tl-scale"><span>00:00</span><span data-testid="tl-span">{{ clock(spanMs) }}</span></div>
    </div>

    <div v-else-if="!segments.length" class="tl-empty" data-testid="tl-empty">本段视频未检出病害</div>

    <ul v-if="segments.length" class="tl-list">
      <li v-for="seg in segments" :key="`row-${seg.seq}`" class="tl-row" :class="{ 'is-active': isActive(seg) }">
        <i class="tl-dot" :style="{ background: colorOf(seg.max_level) }" />
        <button type="button" class="tl-time" data-testid="tl-locate" @click="$emit('seek', seg.start_ms)">
          {{ clock(seg.start_ms) }}–{{ clock(seg.end_ms) }}
        </button>
        <span class="tl-classes" data-testid="tl-classes">{{ classText(seg) }}</span>
        <span class="tl-level" :style="{ color: colorOf(seg.max_level) }">{{ levelText(seg.max_level) }}</span>
        <span class="tl-review">{{ reviewText(seg.review_status) }}</span>
        <span class="tl-count">病害 {{ seg.detection_count ?? '-' }} · 工单 {{ seg.order_count ?? '-' }}</span>
        <button v-if="canWrite && seg.image_ids?.length" type="button" class="tl-frame"
                data-testid="tl-frame" @click="$emit('select-image', seg.image_ids[0])">打开帧</button>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  segments: { type: Array, default: () => [] },
  durationMs: { type: Number, default: null },
  activeMs: { type: Number, default: null },
  canWrite: { type: Boolean, default: false },
})
defineEmits(['seek', 'select-image'])

const LEVEL_COLOR = { 1: '#409eff', 2: '#e6a23c', 3: '#ff7a45', 4: '#f56c6c' }
const LEVEL_LABEL = { 1: 'Ⅰ级 轻微', 2: 'Ⅱ级 一般', 3: 'Ⅲ级 严重', 4: 'Ⅳ级 危急' }
const REVIEW_LABEL = { draft: '待提交复核', returned: '待补充巡检',
  pending: '待复核', mixed: '部分复核', confirmed: '已确认',
  modified: '已修正', rejected: '已驳回', false_positive: '误报',
}

const durationKnown = computed(() => Number.isFinite(props.durationMs) && props.durationMs > 0)
const lastMs = computed(() => props.segments.reduce(
  (max, seg) => (Number.isFinite(seg.end_ms) && seg.end_ms > max ? seg.end_ms : max), 0))
const spanMs = computed(() => (durationKnown.value ? props.durationMs : lastMs.value))
const scalable = computed(() => spanMs.value > 0 && props.segments.length > 0)

function clock(ms) {
  if (!Number.isFinite(ms) || ms < 0) return '时长未知'
  const total = Math.floor(ms / 1000)
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}
function percentOf(ms) {
  if (!scalable.value) return 0
  const ratio = Math.max(0, Math.min(100, (ms / spanMs.value) * 100))
  return Math.round(ratio * 100) / 100
}
function blockStyle(seg) {
  const span = Number.isFinite(seg.end_ms) && Number.isFinite(seg.start_ms) ? seg.end_ms - seg.start_ms : 0
  return {
    left: `${percentOf(seg.start_ms)}%`,
    width: `${Math.max(1.2, Math.round((span / spanMs.value) * 10000) / 100)}%`,
    background: colorOf(seg.max_level),
  }
}
function colorOf(level) { return LEVEL_COLOR[level] || '#2f6f96' }
function levelText(level) { return LEVEL_LABEL[level] || '等级未知' }
function reviewText(status) { return status ? (REVIEW_LABEL[status] || status) : '复核状态未知' }
function classText(seg) {
  const classes = seg.classes || []
  if (!classes.length) return '无类别信息'
  return classes.map((item) => `${item.cls_name || item.cls || '未知类别'} ×${item.count ?? '-'}`).join('、')
}
function isActive(seg) {
  return props.activeMs != null && props.activeMs >= seg.start_ms && props.activeMs < seg.end_ms
}
</script>

<style scoped>
.detection-timeline{margin:12px 0;padding:12px 14px;border:1px solid rgba(46,156,213,.2);border-radius:9px;background:rgba(7,24,41,.72)}
.tl-head{display:flex;justify-content:space-between;align-items:center;font-size:11px;color:#9fc5d9;padding-bottom:9px;border-bottom:1px solid #17364e}
.tl-head b{color:#2bd6ff;font-weight:600}
.tl-track{position:relative;height:38px;margin:16px 0 20px;background:#07182a;border:1px solid #16405f;border-radius:6px}
.tl-block{position:absolute;top:5px;bottom:14px;min-width:6px;padding:0;border:0;border-radius:3px;cursor:pointer;opacity:.86;transition:.15s}
.tl-block:hover,.tl-block.is-active{opacity:1;box-shadow:0 0 10px rgba(41,217,255,.5)}
.tl-block span{position:absolute;left:50%;transform:translateX(-50%);top:-13px;font-size:9px;color:#8fb6cc}
.tl-playhead{position:absolute;top:0;bottom:0;width:1px;background:#29d9ff;box-shadow:0 0 8px #29d9ff;pointer-events:none}
.tl-scale{position:absolute;left:8px;right:8px;bottom:1px;display:flex;justify-content:space-between;font-size:9px;color:#5b7f96}
.tl-empty{min-height:56px;display:grid;place-items:center;color:#628198;font-size:11px}
.tl-list{list-style:none;margin:10px 0 0;padding:0;display:flex;flex-direction:column;gap:6px;max-height:168px;overflow-y:auto}
.tl-row{display:flex;align-items:center;gap:10px;font-size:10px;color:#7899ae;background:rgba(12,38,62,.6);border:1px solid rgba(46,145,195,.16);border-radius:7px;padding:7px 10px}
.tl-row.is-active{border-color:#25d8ff;background:rgba(19,63,96,.7)}
.tl-dot{width:8px;height:8px;border-radius:50%;flex:none}
.tl-time{background:transparent;border:0;color:#2bd6ff;cursor:pointer;padding:0;font-size:11px;white-space:nowrap}
.tl-classes{flex:1;color:#c3ddec;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tl-level{font-weight:600;white-space:nowrap}
.tl-count{color:#7899ae;white-space:nowrap}
.tl-row button.tl-frame{border:1px solid rgba(46,156,213,.4);background:rgba(20,80,120,.25);color:#9fe6ff;border-radius:5px;padding:3px 8px;font-size:10px;cursor:pointer;white-space:nowrap}
@media(max-width:900px){.tl-count{display:none}}
</style>
