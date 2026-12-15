<template>
  <div ref="viewport" class="dashboard-stage" :class="{ 'dashboard-stage--expanded': expanded }">
    <div class="dashboard-stage__canvas" :style="canvasStyle">
      <slot />
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watchPostEffect } from 'vue'

const props = defineProps({
  expanded: Boolean,
  designWidth: { type: Number, default: 5120 },
  designHeight: { type: Number, default: 2160 },
})
const viewport = ref(null)
const scale = ref(0)

const canvasStyle = computed(() => props.expanded ? {
  width: `${props.designWidth}px`,
  height: `${props.designHeight}px`,
  '--stage-scale': scale.value,
  visibility: scale.value > 0 ? undefined : 'hidden',
} : undefined)

watchPostEffect((onCleanup) => {
  const element = viewport.value
  if (!props.expanded || !element) return

  const measure = () => {
    scale.value = Math.min(element.clientWidth / props.designWidth, element.clientHeight / props.designHeight)
  }

  measure()
  if (typeof ResizeObserver === 'function') {
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    onCleanup(() => observer.disconnect())
  } else {
    window.addEventListener('resize', measure)
    onCleanup(() => window.removeEventListener('resize', measure))
  }
})
</script>

<style scoped>
.dashboard-stage,
.dashboard-stage__canvas {
  min-width: 0;
}

.dashboard-stage--expanded {
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
  overflow: clip;
}

.dashboard-stage--expanded .dashboard-stage__canvas {
  position: absolute;
  top: 50%;
  left: 50%;
  display: grid;
  grid-template: minmax(0, 1fr) / minmax(0, 1fr);
  transform: translate(-50%, -50%) scale(var(--stage-scale));
  transform-origin: center;
}
</style>
