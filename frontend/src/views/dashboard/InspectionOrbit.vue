<template>
  <div class="inspection-orbit" :class="{ 'is-animated': playing }" role="region" aria-label="巡检指标环绕总览">
    <div class="orbit-grid" aria-hidden="true"></div>
    <div class="orbit-platform" aria-hidden="true">
      <i></i><i></i><i></i>
    </div>
    <div class="orbit-track orbit-track--outer" aria-hidden="true"></div>
    <div class="orbit-track orbit-track--inner" aria-hidden="true"></div>
    <div class="orbit-core" aria-hidden="true">
      <canvas ref="wireframe" class="orbit-wireframe" width="480" height="480"></canvas>
      <i class="orbit-scan"></i>
    </div>

    <div class="orbit-readout" :style="{ '--focus-color': activeItem?.color || '#64e6ff' }" aria-live="polite" aria-atomic="true">
      <span>{{ activeItem?.label || '巡检指标' }}</span>
      <strong>{{ formattedValue }}</strong>
      <small v-if="activeItem?.unit && Number.isFinite(activeItem.value)">{{ activeItem.unit }}</small>
    </div>

    <button v-for="node in nodes" :key="node.item.key" class="orbit-node" type="button"
      :style="node.style" :aria-label="'聚焦' + node.item.label"
      :aria-pressed="activeItem?.key === node.item.key" :data-depth="node.front ? 'front' : 'back'"
      @click="select(node.item.key)" @mouseenter="hovered = node.item.key" @mouseleave="hovered = null"
      @focus="focused = node.item.key" @blur="focused = null">
      <span class="orbit-node__icon" aria-hidden="true">
        <component :is="node.item.icon" v-if="node.item.icon" />
        <i v-else></i>
      </span>
      <span class="orbit-node__label">{{ node.item.label }}</span>
    </button>

    <div class="orbit-footnote">
      <span><i></i>{{ demo ? '演示指标' : '业务统计' }}</span>
      <span v-if="reduceMotion">已减少动态效果</span>
      <span v-else-if="!motion">动效已暂停</span>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  items: { type: Array, default: () => [] },
  selected: { type: String, default: null },
  demo: Boolean,
  motion: { type: Boolean, default: true },
})
const emit = defineEmits(['select'])

const fullTurn = Math.PI * 2
const numberFormatter = new Intl.NumberFormat('zh-CN')
const wireframe = ref(null)
const hovered = ref(null)
const focused = ref(null)
const reduceMotion = ref(false)
const hidden = ref(false)
const activeItem = computed(() => props.items.find((item) => item.key === props.selected) || props.items[0])
const formattedValue = computed(() => Number.isFinite(activeItem.value?.value)
  ? numberFormatter.format(activeItem.value.value)
  : '—')
const playing = computed(() => props.motion && !reduceMotion.value && !hidden.value)

const rotation = ref(frontAngle(activeItem.value?.key))
let mediaQuery
let frame
let lastFrameTime = null
let transition = null
let hold = 1600

const nodes = computed(() => props.items.map((item, index) => {
  const angle = rotation.value + index * fullTurn / props.items.length
  const horizontal = Math.cos(angle)
  const vertical = Math.sin(angle)
  const depth = (vertical + 1) / 2
  return {
    item,
    front: vertical > 0.96,
    style: {
      left: (50 + horizontal * 37) + '%',
      top: (47 + vertical * 24 - horizontal * 4) + '%',
      zIndex: 6 + Math.round(depth * 20),
      '--node-scale': 0.76 + depth * 0.32,
      '--node-brightness': 0.76 + depth * 0.24,
      '--node-color': item.color || '#64dfff',
    },
  }
}))

function frontAngle(key) {
  const index = props.items.findIndex((item) => item.key === key)
  return Math.PI / 2 - Math.max(index, 0) * fullTurn / Math.max(props.items.length, 1)
}

function focusItem(key) {
  const delta = frontAngle(key) - rotation.value
  const turn = Math.atan2(Math.sin(delta), Math.cos(delta))
  const end = rotation.value + turn
  hold = 2400
  if (playing.value && Math.abs(turn) > 0.001) {
    transition = { start: rotation.value, end, elapsed: 0 }
  } else {
    rotation.value = end
    transition = null
  }
}

function select(key) {
  focusItem(key)
  emit('select', key)
}

function animate(time) {
  const delta = lastFrameTime === null ? 0 : Math.min(time - lastFrameTime, 50)
  lastFrameTime = time

  if (transition) {
    transition.elapsed += delta
    const progress = Math.min(transition.elapsed / 420, 1)
    const eased = 1 - (1 - progress) ** 3
    rotation.value = transition.start + (transition.end - transition.start) * eased
    if (progress === 1) transition = null
  } else if (hold > 0) {
    hold -= delta
  } else if (!hovered.value && !focused.value) {
    rotation.value = (rotation.value + delta * fullTurn / 33000) % fullTurn
  }

  frame = window.requestAnimationFrame(animate)
}

function syncAnimation() {
  if (frame !== undefined) window.cancelAnimationFrame(frame)
  frame = undefined
  lastFrameTime = null
  if (playing.value) frame = window.requestAnimationFrame(animate)
}

function updateMotionPreference() {
  reduceMotion.value = Boolean(mediaQuery?.matches)
}

function updateVisibility() {
  hidden.value = document.hidden
}

function drawWireframe() {
  const context = wireframe.value?.getContext('2d')
  if (!context) return
  const center = wireframe.value.width / 2
  const radius = center - 16
  const tilt = Math.PI / 10
  const sampleSteps = 72
  const gridLines = []

  function project(latitude, longitude) {
    const x = Math.cos(latitude) * Math.sin(longitude)
    const y = Math.sin(latitude)
    const z = Math.cos(latitude) * Math.cos(longitude)
    return {
      x: center + x * radius,
      y: center - (y * Math.cos(tilt) - z * Math.sin(tilt)) * radius,
      front: y * Math.sin(tilt) + z * Math.cos(tilt) >= 0,
    }
  }

  for (let index = -3; index <= 3; index++) {
    gridLines.push(Array.from({ length: sampleSteps + 1 }, (_, step) =>
      project(index * Math.PI / 8, step * fullTurn / sampleSteps)))
  }
  for (let index = 0; index < 16; index++) {
    gridLines.push(Array.from({ length: sampleSteps + 1 }, (_, step) =>
      project(Math.PI * (step / sampleSteps - 0.5), index * fullTurn / 16)))
  }

  for (const front of [false, true]) {
    context.strokeStyle = front ? '#69dfff85' : '#4478d245'
    context.lineWidth = front ? 1.05 : 0.7
    context.beginPath()
    for (const line of gridLines) {
      let connected = false
      for (const point of line) {
        if (point.front !== front) {
          connected = false
        } else if (connected) {
          context.lineTo(point.x, point.y)
        } else {
          context.moveTo(point.x, point.y)
          connected = true
        }
      }
    }
    context.stroke()
  }
}

watch([() => activeItem.value?.key, () => props.items.length], ([key]) => focusItem(key))
watch(playing, syncAnimation)

onMounted(() => {
  mediaQuery = window.matchMedia?.('(prefers-reduced-motion: reduce)')
  updateMotionPreference()
  updateVisibility()
  drawWireframe()
  syncAnimation()
  mediaQuery?.addEventListener?.('change', updateMotionPreference)
  document.addEventListener('visibilitychange', updateVisibility)
})

onBeforeUnmount(() => {
  if (frame !== undefined) window.cancelAnimationFrame(frame)
  mediaQuery?.removeEventListener?.('change', updateMotionPreference)
  document.removeEventListener('visibilitychange', updateVisibility)
})
</script>

<style scoped>
.inspection-orbit {
  position: relative;
  isolation: isolate;
  container-type: size;
  min-height: clamp(330px, 55cqw, 410px);
  min-width: 0;
  overflow: hidden;
  border: 1px solid #254975;
  border-radius: 8px;
  background:
    radial-gradient(ellipse at 50% 50%, #2162c44a, transparent 65%),
    radial-gradient(ellipse at 50% 105%, #094c8468, transparent 47%),
    linear-gradient(155deg, #071428 20%, #071e38 66%, #06182c);
}
.orbit-grid, .orbit-platform, .orbit-track, .orbit-core, .orbit-readout { position: absolute; pointer-events: none; }
.orbit-grid {
  inset: 0;
  opacity: .58;
  background:
    radial-gradient(circle, #66baf966 0 1px, transparent 1.5px) 0 0 / 32px 32px,
    linear-gradient(90deg, #61adf417 1px, transparent 1px) 0 0 / 32px 32px,
    linear-gradient(#61adf417 1px, transparent 1px) 0 0 / 32px 32px;
  mask-image: radial-gradient(ellipse at 50% 47%, #000 5%, #000a 44%, transparent 86%);
}
.orbit-platform {
  left: 10%;
  right: 10%;
  top: 69%;
  bottom: 8%;
  display: grid;
  place-items: center;
  background: radial-gradient(ellipse at 50% 56%, #2594ff58, transparent 54%);
}
.orbit-platform i {
  position: absolute;
  top: 17%;
  width: 92%;
  height: 70%;
  border: 1px solid #258cff75;
  border-radius: 50%;
  box-shadow: 0 0 10px #286dff2c;
}
.orbit-platform i:nth-child(2) { width: 76%; top: 24%; height: 57%; border-color: #70cbff50; border-style: dashed; }
.orbit-platform i:nth-child(3) { width: 49%; top: 29%; height: 45%; border-color: #64e6ff93; box-shadow: 0 0 18px #2d95ff65; }
.orbit-track {
  top: 25%;
  left: 12%;
  width: 76%;
  height: 45%;
  border: 1px solid #66caff68;
  border-radius: 50%;
  transform: rotate(-8deg);
  box-shadow: 0 0 13px #19a3f755, inset 0 0 9px #547fff33;
}
.orbit-track--inner {
  top: 29%;
  left: 9%;
  width: 82%;
  height: 40%;
  border-color: #6293ff73;
  border-style: dashed;
  transform: rotate(12deg);
  box-shadow: none;
}
.orbit-core {
  top: 45%;
  left: 50%;
  width: min(clamp(150px, 40cqw, 350px), 83cqh);
  aspect-ratio: 1;
  transform: translate(-50%, -50%);
  z-index: 3;
  overflow: hidden;
  border: 1px solid #4cc3ffaf;
  border-radius: 50%;
  background:
    radial-gradient(ellipse at 38% 28%, #328aff41, transparent 66%),
    radial-gradient(circle at 49% 55%, #051329 16%, #0b2446 50%, #145eaa 78%, #4ed6ff 96%);
  box-shadow: 0 0 15px #3cbaff85, 0 0 60px #226dfb62, inset 0 0 29px #22b9ff6b;
}
.orbit-wireframe { position: absolute; inset: 0; width: 100%; height: 100%; transform: rotate(-19deg) scale(1.035); }
.orbit-scan {
  position: absolute;
  inset: 0;
  background: linear-gradient(0deg, transparent 36%, #51d9ff26 49%, #61dbff58 50%, transparent 51%);
  transform: translateY(-110%);
}
.is-animated .orbit-scan { animation: orbit-scan 8s linear infinite; }
.orbit-readout {
  top: 45%;
  left: 50%;
  transform: translate(-50%, -50%);
  z-index: 5;
  display: grid;
  justify-items: center;
  max-width: 37%;
  min-width: 105px;
  padding: 10px 4cqw;
  color: #eaf8ff;
  background: radial-gradient(ellipse, #081a36 24%, #081a36dc 48%, transparent 76%);
  text-align: center;
}
.orbit-readout span { color: #bce8fb; letter-spacing: .12em; font-size: clamp(10px, 2.3cqw, 17px); white-space: nowrap; }
.orbit-readout strong {
  color: var(--focus-color);
  font-size: clamp(30px, 6.8cqw, 66px);
  line-height: 1.05;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
  text-shadow: 0 0 19px color-mix(in srgb, var(--focus-color) 48%, transparent);
}
.orbit-readout small { margin-top: 2px; color: #9ec3e5; font-size: 11px; }
.orbit-node {
  position: absolute;
  display: grid;
  place-items: center;
  gap: 5px;
  width: clamp(56px, 12cqw, 100px);
  min-height: 58px;
  padding: 6px 5px;
  transform: translate(-50%, -50%) scale(var(--node-scale));
  border: 1px solid color-mix(in srgb, var(--node-color) 53%, #153059);
  border-radius: 13px;
  background: radial-gradient(ellipse at 50% 2%, #1f4c78, #071a31 77%);
  box-shadow: inset 0 0 16px color-mix(in srgb, var(--node-color) 17%, transparent), 0 6px 16px #020c2099;
  color: #e8f5ff;
  filter: brightness(var(--node-brightness));
  cursor: pointer;
  transition: border-color .2s, background .2s, box-shadow .2s;
}
.orbit-node[aria-pressed="true"], .orbit-node:hover, .orbit-node:focus-visible {
  border-color: var(--node-color);
  box-shadow: inset 0 0 22px color-mix(in srgb, var(--node-color) 41%, transparent), 0 0 19px color-mix(in srgb, var(--node-color) 55%, transparent);
  filter: none;
}
.orbit-node[aria-pressed="true"]::after {
  position: absolute;
  left: 24%;
  right: 24%;
  bottom: -4px;
  height: 1px;
  content: '';
  background: var(--node-color);
  box-shadow: 0 0 8px var(--node-color);
}
.orbit-node:focus-visible { outline: 2px solid #c5f5ff; outline-offset: 3px; }
.orbit-node__icon {
  display: grid;
  place-items: center;
  width: clamp(24px, 4.6cqw, 33px);
  height: clamp(24px, 4.6cqw, 33px);
  border: 1px solid color-mix(in srgb, var(--node-color) 48%, transparent);
  border-radius: 50%;
  color: var(--node-color);
  background: color-mix(in srgb, var(--node-color) 12%, #102b48);
}
.orbit-node__icon :deep(svg) { width: 60%; height: 60%; }
.orbit-node__icon i { width: 8px; height: 8px; border: 1px solid currentColor; transform: rotate(45deg); }
.orbit-node__label { font-size: clamp(10px, 1.7cqw, 13px); font-weight: 650; white-space: nowrap; }
.orbit-footnote {
  position: absolute;
  right: 12px;
  bottom: 10px;
  left: 12px;
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 6px;
  color: #9bb9d4;
  font-size: 10px;
}
.orbit-footnote i { display: inline-block; width: 5px; height: 5px; margin-right: 5px; border-radius: 50%; background: #55d0ef; }
@keyframes orbit-scan {
  0%, 7% { transform: translateY(-110%); }
  82%, 100% { transform: translateY(110%); }
}
@container (max-width: 480px) {
  .orbit-node { border-radius: 9px; min-height: 49px; padding-block: 4px; }
  .orbit-readout { max-width: 39%; }
}
@media (prefers-reduced-motion: reduce) {
  .orbit-node { transition: none; }
}
</style>
