<template>
  <div class="efficiency-gauges" :class="{ 'efficiency-gauges--static': !motion }">
    <div v-for="gauge in gauges" :key="gauge.key" class="efficiency-gauge" :class="'efficiency-gauge--' + gauge.key">
      <div
        class="efficiency-rim"
        :class="{ 'efficiency-rim--unavailable': gauge.percent === null }"
        :style="{ '--gauge-level': (gauge.percent ?? 0) + '%' }"
        :role="gauge.percent === null ? undefined : 'meter'"
        :aria-hidden="gauge.percent === null ? true : undefined"
        :aria-label="gauge.percent === null ? undefined : gauge.label"
        :aria-valuenow="gauge.percent ?? undefined"
        :aria-valuemin="gauge.percent === null ? undefined : 0"
        :aria-valuemax="gauge.percent === null ? undefined : 100"
        :aria-valuetext="gauge.percent === null ? undefined : gauge.value"
      >
        <div class="efficiency-orb" aria-hidden="true">
          <div v-if="gauge.percent > 0" class="efficiency-water" :class="{ 'efficiency-water--full': gauge.percent === 100 }" />
          <strong class="efficiency-value">{{ gauge.value }}</strong>
        </div>
      </div>
      <span class="efficiency-label">{{ gauge.label }}</span>
      <span class="efficiency-denominator">{{ gauge.caption }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  tasks: { type: Number, default: null },
  completed: { type: Number, default: null },
  orders: { type: Number, default: null },
  closed: { type: Number, default: null },
  motion: { type: Boolean, default: true },
})

const countFormatter = new Intl.NumberFormat('zh-CN')
const gauges = computed(() => [
  measure('tasks', '任务完成率', props.completed, props.tasks, '项'),
  measure('orders', '工单闭环率', props.closed, props.orders, '单'),
])

function measure(key, label, count, total, unit) {
  if (!validCount(count) || !validCount(total) || total === 0 || count > total) {
    return { key, label, percent: null, value: '—', caption: '暂无可比数据' }
  }
  const percent = Math.round(count / total * 1000) / 10
  return {
    key,
    label,
    percent,
    value: `${percent}%`,
    caption: `${countFormatter.format(count)} / ${countFormatter.format(total)} ${unit}`,
  }
}

function validCount(value) {
  return Number.isSafeInteger(value) && value >= 0
}
</script>

<style scoped>
.efficiency-gauges {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  width: 100%;
  padding: 2px 0;
}

.efficiency-gauge {
  --gauge-accent: #75c5ff;
  --gauge-deep: #2342b8;
  --gauge-fill: #347fe4;
  display: grid;
  justify-items: center;
  align-content: start;
  gap: 5px;
  min-width: 0;
  padding: 0 3px;
  text-align: center;
}

.efficiency-gauge + .efficiency-gauge { border-inline-start: 1px solid #47769943; }
.efficiency-gauge--orders {
  --gauge-accent: #76f5e5;
  --gauge-deep: #03697f;
  --gauge-fill: #07a9ad;
}

.efficiency-rim {
  display: grid;
  place-items: stretch;
  width: 73px;
  aspect-ratio: 1;
  padding: 2px;
  border-radius: 50%;
  background: conic-gradient(var(--gauge-accent) var(--gauge-level), #273f5b var(--gauge-level));
  box-shadow: 0 0 18px color-mix(in srgb, var(--gauge-accent) 16%, transparent);
}

.efficiency-rim--unavailable { box-shadow: none; }
.efficiency-orb {
  position: relative;
  isolation: isolate;
  display: grid;
  place-items: center;
  overflow: hidden;
  border: 2px solid #102139;
  border-radius: 50%;
  background: radial-gradient(circle at 50% 25%, #1e3b58, #0b1a31 68%);
  box-shadow: inset 0 0 0 1px #80b9ea42;
}

.efficiency-water {
  position: absolute;
  z-index: -1;
  inset: calc(100% - var(--gauge-level)) 0 0;
  background: linear-gradient(175deg, var(--gauge-fill) 5%, var(--gauge-deep) 82%);
  transition: inset-block-start 480ms ease-out;
}

.efficiency-water::before,
.efficiency-water::after {
  position: absolute;
  inset: -5px -28% auto;
  height: 14px;
  border-top: 1px solid var(--gauge-accent);
  border-radius: 45% 55% 0 0;
  background: var(--gauge-fill);
  transform-origin: center;
  animation: efficiency-wave 3.5s ease-in-out infinite alternate;
  content: '';
}

.efficiency-water::after {
  z-index: -1;
  opacity: .5;
  animation-delay: -.85s;
  animation-direction: alternate-reverse;
}

.efficiency-water--full::before,
.efficiency-water--full::after { display: none; }

@keyframes efficiency-wave {
  from { transform: translateX(-16%) rotate(-3deg); }
  to { transform: translateX(16%) rotate(3deg); }
}

.efficiency-value {
  color: #f5fbff;
  font-size: 16px;
  font-variant-numeric: tabular-nums;
  line-height: 1;
  text-shadow: 0 1px 4px #061326;
}

.efficiency-rim--unavailable .efficiency-value { color: #a4b9cf; }
.efficiency-label { color: #e3f0ff; font-size: 12px; line-height: 1.25; }
.efficiency-denominator { color: #a3b9d1; font-size: 10px; line-height: 1.25; }

.efficiency-gauges--static .efficiency-water { transition: none; }
.efficiency-gauges--static .efficiency-water::before,
.efficiency-gauges--static .efficiency-water::after { animation: none; }

@media (prefers-reduced-motion: reduce) {
  .efficiency-water { transition: none; }
  .efficiency-water::before, .efficiency-water::after { animation: none; }
}
</style>
