<template>
  <div class="hud-decor" :class="[`hud-decor--${variant}`, { 'hud-decor--still': !motion }]" aria-hidden="true">
    <svg v-if="variant === 'flowline'" class="hud-decor__svg" viewBox="0 0 100 4" preserveAspectRatio="none">
      <line x1="0" y1="2" x2="100" y2="2" :stroke="color" stroke-width="0.5" stroke-dasharray="6 4" />
    </svg>
    <div v-else-if="variant === 'particles'" class="hud-decor__particles">
      <i v-for="n in 6" :key="n" :style="{ animationDelay: `${n * 0.4}s` }" />
    </div>
    <div v-else-if="variant === 'scan'" class="hud-decor__scan" />
    <div v-else-if="variant === 'ticks'" class="hud-decor__ticks" />
    <template v-else-if="variant === 'corner'">
      <i class="hud-decor__corner-tl" />
      <i class="hud-decor__corner-br" />
    </template>
  </div>
</template>

<script setup>
defineProps({
  variant: { type: String, default: 'flowline', validator: (v) => ['flowline', 'particles', 'scan', 'ticks', 'corner'].includes(v) },
  color: { type: String, default: 'var(--hud-cyan, #5ce5fe)' },
  motion: { type: Boolean, default: true },
})
</script>

<style scoped>
.hud-decor {
  position: absolute;
  pointer-events: none;
  z-index: 1;
}

.hud-decor__svg {
  width: 100%;
  height: 100%;
  overflow: visible;
}

.hud-decor--flowline .hud-decor__svg line {
  animation: hud-flowline 3s linear infinite;
}

.hud-decor__particles {
  width: 100%;
  height: 100%;
}

.hud-decor__particles i {
  position: absolute;
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: var(--hud-cyan, #5ce5fe);
  box-shadow: 0 0 4px var(--hud-cyan, #5ce5fe);
  animation: hud-particle 3s ease-in-out infinite;
}

.hud-decor__particles i:nth-child(1) { top: 10%; left: 15%; }
.hud-decor__particles i:nth-child(2) { top: 30%; left: 45%; }
.hud-decor__particles i:nth-child(3) { top: 50%; left: 75%; }
.hud-decor__particles i:nth-child(4) { top: 70%; left: 25%; }
.hud-decor__particles i:nth-child(5) { top: 85%; left: 60%; }
.hud-decor__particles i:nth-child(6) { top: 20%; left: 85%; }

.hud-decor__scan {
  width: 100%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(92, 229, 254, 0.12), transparent);
  animation: hud-scan 8s linear infinite;
}

.hud-decor__ticks {
  width: 100%;
  height: 100%;
  background: repeating-linear-gradient(90deg, var(--hud-cyan, #5ce5fe) 0 1px, transparent 1px 8px);
  opacity: 0.3;
  mask-image: linear-gradient(90deg, transparent, #000 30%, #000 70%, transparent);
  -webkit-mask-image: linear-gradient(90deg, transparent, #000 30%, #000 70%, transparent);
}

.hud-decor__corner-tl,
.hud-decor__corner-br {
  position: absolute;
  width: 12px;
  height: 12px;
}

.hud-decor__corner-tl {
  top: 0;
  left: 0;
  border-top: 1px solid var(--hud-cyan, #5ce5fe);
  border-left: 1px solid var(--hud-cyan, #5ce5fe);
}

.hud-decor__corner-br {
  bottom: 0;
  right: 0;
  border-bottom: 1px solid var(--hud-cyan, #5ce5fe);
  border-right: 1px solid var(--hud-cyan, #5ce5fe);
}

.hud-decor--still .hud-decor__svg line,
.hud-decor--still .hud-decor__particles i,
.hud-decor--still .hud-decor__scan { animation: none; }

@keyframes hud-flowline {
  from { stroke-dashoffset: 0; }
  to { stroke-dashoffset: -20; }
}

@keyframes hud-particle {
  0%, 100% { opacity: 0; }
  50% { opacity: 1; }
}

@keyframes hud-scan {
  from { transform: translateX(-100%); }
  to { transform: translateX(100%); }
}

@media (prefers-reduced-motion: reduce) {
  .hud-decor__svg line,
  .hud-decor__particles i,
  .hud-decor__scan { animation: none; }
}
</style>