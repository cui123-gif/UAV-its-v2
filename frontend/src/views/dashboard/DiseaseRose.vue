<template>
  <div v-if="sectors.length" class="disease-rose">
    <div class="rose-plot">
      <svg viewBox="0 0 148 148" aria-hidden="true">
        <circle cx="74" cy="74" r="65" class="rose-outline" />
        <circle v-for="radius in [40, 51, 62]" :key="radius" cx="74" cy="74" :r="radius" class="rose-guide" />
        <path
          v-for="item in sectors"
          :key="item.key"
          class="rose-sector"
          :class="{ 'is-active': item.key === active?.key, 'is-muted': active && item.key !== active.key }"
          :d="item.path"
          :style="{ '--rose-tone': item.color }"
          @pointerenter="hoveredKey = item.key"
          @pointerleave="hoveredKey = null"
          @click="select(item.key)"
        />
        <circle cx="74" cy="74" r="27" class="rose-center" />
      </svg>
      <div class="rose-readout" aria-hidden="true" :style="{ '--rose-tone': active?.color }">
        <strong>{{ formatNumber(active?.count ?? total) }}</strong>
        <span>{{ active?.label || '病害合计' }}</span>
      </div>
    </div>

    <div class="rose-legend" aria-label="病害类别图例" role="group">
      <button
        v-for="item in sectors"
        :key="item.key"
        type="button"
        :aria-pressed="selected === item.key"
        :aria-label="`${item.label}，${formatNumber(item.count)} 条，占 ${item.percent}%`"
        :class="{ 'is-active': item.key === active?.key }"
        :style="{ '--rose-tone': item.color }"
        @pointerenter="hoveredKey = item.key"
        @pointerleave="hoveredKey = null"
        @focus="focusedKey = item.key"
        @blur="focusedKey = null"
        @click="select(item.key)"
      >
        <i aria-hidden="true"></i>
        <span :title="item.label">{{ item.label }}</span>
        <b>{{ formatNumber(item.count) }}</b>
      </button>
    </div>
  </div>
  <div v-else class="rose-empty" role="status">
    <svg viewBox="0 0 48 48" aria-hidden="true">
      <circle cx="24" cy="24" r="18" />
      <circle cx="24" cy="24" r="11" />
      <path d="M24 4v40M4 24h40M24 24l12-12" />
    </svg>
    <span>{{ emptyText }}</span>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  data: { type: Array, default: () => [] },
  selected: { type: String, default: null },
  emptyText: { type: String, default: '暂无病害记录' },
})
const emit = defineEmits(['select'])

const palette = ['#58caff', '#456fff', '#22d6b2', '#ffa75b', '#a68bff', '#fc6d91', '#49a8dc', '#d1d973']
const formatNumber = new Intl.NumberFormat('zh-CN').format
const center = 74
const innerRadius = 29
const outerRadius = 62
const hoveredKey = ref(null)
const focusedKey = ref(null)

const categories = computed(() => props.data.filter((item) => Number.isFinite(item.count) && item.count > 0))
const total = computed(() => categories.value.reduce((sum, item) => sum + item.count, 0))
const sectors = computed(() => {
  if (!categories.value.length) return []
  const maxCount = Math.max(...categories.value.map((item) => item.count))
  const step = Math.PI * 2 / categories.value.length
  const gap = Math.min(step * 0.16, 0.045)
  return categories.value.map((item, index) => {
    const start = -Math.PI / 2 + index * step + gap / 2
    // Equal angles make visible sector area proportional to the count.
    const radius = Math.sqrt(innerRadius ** 2 + (outerRadius ** 2 - innerRadius ** 2) * item.count / maxCount)
    return {
      ...item, color: item.color || palette[index % palette.length],
      percent: Math.round(item.count / total.value * 100),
      path: sectorPath(start, start + step - gap, radius),
    }
  })
})
const active = computed(() => sectors.value.find((item) => item.key === (
  hoveredKey.value ?? focusedKey.value ?? props.selected
)))

function point(angle, radius) {
  const x = center + Math.cos(angle) * radius
  const y = center + Math.sin(angle) * radius
  return `${x.toFixed(2)} ${y.toFixed(2)}`
}

function sectorPath(start, end, radius) {
  const longArc = end - start > Math.PI ? 1 : 0
  return [
    `M${point(start, radius)}`,
    `A${radius} ${radius} 0 ${longArc} 1 ${point(end, radius)}`,
    `L${point(end, innerRadius)}`,
    `A${innerRadius} ${innerRadius} 0 ${longArc} 0 ${point(start, innerRadius)}Z`,
  ].join(' ')
}

function select(key) {
  emit('select', props.selected === key ? null : key)
}
</script>

<style scoped>
.disease-rose {
  display: grid;
  grid-template-columns: minmax(86px, .92fr) minmax(0, 1.08fr);
  align-items: center;
  gap: 8px;
  min-height: 158px;
}

.rose-plot {
  position: relative;
  width: 100%;
  max-width: 174px;
  margin-inline: auto;
  background: radial-gradient(circle, #142c4d77 25%, transparent 70%);
  container-type: inline-size;
}

.rose-plot svg { display: block; width: 100%; height: auto; overflow: visible; }
.rose-outline, .rose-guide { fill: none; stroke: #4a76a0; stroke-width: .7; }
.rose-outline { stroke-opacity: .54; }
.rose-guide { stroke-opacity: .48; stroke-dasharray: 1.3 3.8; }
.rose-center { fill: #091b2e; stroke: #345776; stroke-width: .9; }
.rose-sector {
  fill: color-mix(in srgb, var(--rose-tone) 73%, #102f52);
  stroke: var(--rose-tone);
  stroke-width: .8;
  cursor: pointer;
  transition: opacity .16s ease, fill .16s ease, filter .16s ease;
}
.rose-sector.is-muted { opacity: .32; }
.rose-sector.is-active { fill: var(--rose-tone); filter: drop-shadow(0 0 4px color-mix(in srgb, var(--rose-tone) 60%, transparent)); }

.rose-readout {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  pointer-events: none;
}
.rose-readout strong, .rose-readout span {
  max-width: 35%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.rose-readout strong { color: var(--rose-tone, #edfaff); font-size: clamp(12px, 14cqw, 21px); font-variant-numeric: tabular-nums; }
.rose-readout span { color: #a9c5de; font-size: clamp(7px, 7cqw, 9px); }

.rose-legend {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  max-height: 166px;
  overflow-y: auto;
  padding: 1px 3px;
  scrollbar-width: thin;
  scrollbar-color: #3d6589 transparent;
}
.rose-legend button {
  display: grid;
  grid-template-columns: 6px minmax(0, 1fr) auto;
  align-items: center;
  gap: 7px;
  min-height: 23px;
  padding: 2px 5px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: #b8d1e8;
  font: inherit;
  font-size: 11px;
  text-align: left;
  cursor: pointer;
}
.rose-legend button.is-active, .rose-legend button[aria-pressed='true'] {
  border-color: color-mix(in srgb, var(--rose-tone) 44%, transparent);
  background: color-mix(in srgb, var(--rose-tone) 13%, transparent);
}
.rose-legend button:focus-visible { outline: 1px solid var(--rose-tone); outline-offset: -1px; }
.rose-legend i { width: 6px; height: 6px; border-radius: 2px; background: var(--rose-tone); }
.rose-legend span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rose-legend b { color: #e4f1ff; font-size: 11px; font-variant-numeric: tabular-nums; }

.rose-empty { display: grid; justify-items: center; align-content: center; gap: 9px; min-height: 158px; color: #98b3cd; font-size: 12px; }
.rose-empty svg { width: 34px; fill: none; stroke: #5985ab; }

@media (prefers-reduced-motion: reduce) {
  .rose-sector { transition: none; }
}
</style>
