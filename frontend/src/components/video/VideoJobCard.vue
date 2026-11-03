<template>
  <article class="video-job-card" :class="`is-${job.status}`" role="button" tabindex="0"
           :aria-label="`查看视频检测任务 ${job.filename}`" @click="$emit('select', job)"
           @keydown.enter.prevent="$emit('select', job)" @keydown.space.prevent="$emit('select', job)">
    <div class="video-job-card__head">
      <span><i />{{ statusText }}</span><time>#{{ job.id }}</time>
    </div>
    <h3>{{ job.filename }}</h3>
    <div class="video-job-card__progress"><i :style="{ width: `${job.progress_percent || 0}%` }" /></div>
    <div class="video-job-card__stats">
      <span>进度 <b>{{ job.progress_percent || 0 }}%</b></span>
      <span>采样 <b>{{ job.sampled_frames || 0 }}</b></span>
      <span>阳性帧 <b>{{ job.positive_frames || 0 }}</b></span>
      <span>病害 <b>{{ job.detection_count || 0 }}</b></span>
    </div>
    <p v-if="job.error_message">{{ job.error_message }}</p>
    <button v-if="job.status === 'failed' && canRetry" type="button" @click.stop="$emit('retry', job)">重新检测</button>
  </article>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({ job: { type: Object, required: true }, canRetry: Boolean })
defineEmits(['select', 'retry'])
const statusText = computed(() => ({ queued: '排队中', processing: 'AI 检测中', completed: '已完成', failed: '检测失败' }[props.job.status] || props.job.status))
</script>

<style scoped>
.video-job-card{padding:15px;border:1px solid rgba(50,147,199,.24);background:linear-gradient(145deg,rgba(12,38,62,.94),rgba(7,22,39,.94));border-radius:10px;cursor:pointer;transition:.2s;color:#d9edfa}.video-job-card:hover{transform:translateY(-2px);border-color:#25cfff}.video-job-card__head,.video-job-card__stats{display:flex;justify-content:space-between;gap:8px}.video-job-card__head{font-size:10px;color:#7ea4bc}.video-job-card__head i{display:inline-block;width:7px;height:7px;background:#20df9b;border-radius:50%;margin-right:6px;box-shadow:0 0 8px currentColor}.video-job-card h3{font-size:13px;margin:11px 0;overflow:hidden;text-overflow:ellipsis}.video-job-card__progress{height:4px;background:#102d46;border-radius:4px;overflow:hidden}.video-job-card__progress i{display:block;height:100%;background:linear-gradient(90deg,#20d8ff,#398cff)}.video-job-card__stats{margin-top:12px;font-size:9px;color:#7293a8}.video-job-card__stats b{display:block;color:#d9efff;font-size:13px;margin-top:2px}.video-job-card p{color:#ff8292;font-size:10px}.video-job-card button{float:right;border:1px solid #f07885;background:rgba(230,70,90,.12);color:#ff9ca8;border-radius:5px;padding:5px 9px;cursor:pointer}
</style>
