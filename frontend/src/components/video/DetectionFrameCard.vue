<template>
  <article class="frame-card">
    <div class="frame-canvas" :style="canvasStyle">
      <img :src="result.image.url" :alt="result.image.filename" />
      <button v-for="item in result.detections" :key="item.id" class="frame-detection-box"
              :style="boxStyle(item)" @click="router.push('/detections')">
        <span>{{ item.cls_name || item.cls }} · {{ Math.round((item.conf || 0) * 100) }}%</span>
      </button>
    </div>
    <div class="frame-meta"><span>帧 {{ result.frame_index }} · {{ timeText }}</span><b>{{ result.detections.length }} 处病害</b></div>
    <button data-testid="open-detections" class="frame-open" @click="router.push('/detections')">查看病害记录 →</button>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
const props = defineProps({ result: { type: Object, required: true } })
const router = useRouter()
const timeText = computed(() => `${((props.result.timestamp_ms || 0) / 1000).toFixed(1)}s`)
const canvasStyle = computed(() => {
  const { width, height } = props.result.image || {}
  return { aspectRatio: width && height ? `${width} / ${height}` : '16 / 9' }
})
function boxStyle(item) { const [x, y, w, h] = item.bbox || [0, 0, 0, 0]; return { left:`${x*100}%`,top:`${y*100}%`,width:`${w*100}%`,height:`${h*100}%` } }
</script>

<style scoped>
.frame-card{border:1px solid rgba(47,157,208,.24);border-radius:10px;background:#091a2b;overflow:hidden}.frame-canvas{position:relative;background:#02080e}.frame-canvas img{display:block;width:100%;height:100%;object-fit:contain}.frame-detection-box{position:absolute;border:2px solid #ff566a;background:rgba(255,50,75,.08);padding:0;cursor:pointer}.frame-detection-box span{position:absolute;left:-2px;top:-20px;background:#d9344a;color:#fff;font-size:9px;padding:3px 5px;white-space:nowrap}.frame-meta{display:flex;justify-content:space-between;padding:10px;color:#779bb2;font-size:10px}.frame-meta b{color:#ff8190}.frame-open{width:100%;border:0;border-top:1px solid #153550;background:#0d2841;color:#55dfff;padding:9px;cursor:pointer}
</style>
