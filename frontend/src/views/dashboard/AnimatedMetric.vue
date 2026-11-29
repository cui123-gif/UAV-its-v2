<template>
  <strong>
    <span aria-hidden="true">{{ formatCount(displayedValue) }}</span>
    <span class="animated-metric__target">{{ Number.isFinite(value) ? formatCount(value) : '数据暂不可用' }}</span>
  </strong>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  value: { type: Number, default: null },
  motion: { type: Boolean, default: true },
})

const duration = 720
const countFormatter = new Intl.NumberFormat('zh-CN')
const displayedValue = ref(props.value)
const reducedMotion = ref(false)
let mediaQuery
let pendingFrame = null

function formatCount(value) {
  return Number.isFinite(value) ? countFormatter.format(value) : '—'
}

function cancelFrame() {
  if (pendingFrame !== null) window.cancelAnimationFrame(pendingFrame)
  pendingFrame = null
}

function updateValue() {
  cancelFrame()

  const target = props.value
  const previous = displayedValue.value
  if (!props.motion || reducedMotion.value || !Number.isFinite(previous) || !Number.isFinite(target) || previous === target) {
    displayedValue.value = target
    return
  }

  let startTime
  function animate(time) {
    startTime ??= time
    const progress = Math.min(1, (time - startTime) / duration)
    if (progress === 1) {
      displayedValue.value = target
      pendingFrame = null
      return
    }

    const eased = 1 - (1 - progress) ** 3
    displayedValue.value = Math.round(previous + (target - previous) * eased)
    pendingFrame = window.requestAnimationFrame(animate)
  }

  pendingFrame = window.requestAnimationFrame(animate)
}

function updateMotionPreference() {
  reducedMotion.value = mediaQuery?.matches ?? false
}

watch([() => props.value, () => props.motion, reducedMotion], updateValue)

onMounted(() => {
  mediaQuery = window.matchMedia?.('(prefers-reduced-motion: reduce)')
  updateMotionPreference()
  mediaQuery?.addEventListener?.('change', updateMotionPreference)
})

onBeforeUnmount(() => {
  cancelFrame()
  mediaQuery?.removeEventListener?.('change', updateMotionPreference)
})
</script>

<style scoped>
.animated-metric__target {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
