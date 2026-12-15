<template>
  <div class="screen-backdrop" :class="{ 'screen-backdrop--still': !motion }" aria-hidden="true">
    <div class="screen-backdrop__gradient" />
    <div class="screen-backdrop__grid" />
    <div class="screen-backdrop__scan" />
    <div class="screen-backdrop__noise" />
    <div class="screen-backdrop__vignette" />
  </div>
</template>

<script setup>
defineProps({ motion: { type: Boolean, default: true } })
</script>

<style scoped>
.screen-backdrop {
  position: absolute;
  inset: 0;
  pointer-events: none;
  z-index: 0;
  overflow: hidden;
}

.screen-backdrop > div {
  position: absolute;
  inset: 0;
}

.screen-backdrop__gradient {
  background: radial-gradient(ellipse at 50% 0%, var(--hud-bg-light, #061225), var(--hud-bg-deep, #03080f) 75%);
}

.screen-backdrop__grid {
  background-image:
    linear-gradient(90deg, rgba(92, 229, 254, 0.04) 1px, transparent 1px),
    linear-gradient(rgba(92, 229, 254, 0.04) 1px, transparent 1px);
  background-size: 32px 32px;
  mask-image: radial-gradient(ellipse at center, #000 30%, transparent 75%);
  -webkit-mask-image: radial-gradient(ellipse at center, #000 30%, transparent 75%);
}

.screen-backdrop__scan {
  background: linear-gradient(180deg, transparent 43%, rgba(92, 229, 254, 0.06) 49%, rgba(143, 216, 255, 0.09) 50%, transparent 51%);
  background-size: 100% 275%;
  animation: screen-backdrop-scan 11s linear infinite;
}

.screen-backdrop__noise {
  opacity: 0.04;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='200' height='200'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
}

.screen-backdrop__vignette {
  background: radial-gradient(ellipse at center, transparent 60%, var(--hud-bg-deep, #03080f) 100%);
}

.screen-backdrop--still .screen-backdrop__scan { animation: none; }

@keyframes screen-backdrop-scan {
  from { background-position: 0 100%; }
  to { background-position: 0 0; }
}

@media (prefers-reduced-motion: reduce) {
  .screen-backdrop__scan { animation: none; }
}
</style>