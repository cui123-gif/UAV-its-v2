<template>
  <section class="aerial-scene" :class="{ 'is-paused': !playing }">
    <img :src="aerialImage" alt="无人机俯拍的森林盘山公路" class="aerial-scene__image" />
    <div class="aerial-scene__shade" />
    <div class="aerial-scene__grid" />
    <div v-if="playing" class="aerial-scene__scanner" />

    <svg class="aerial-scene__route" viewBox="0 0 1000 640" preserveAspectRatio="none" aria-hidden="true">
      <path d="M165,570 C290,500 330,385 475,360 S665,305 790,112" />
      <circle cx="165" cy="570" r="7" /><circle cx="475" cy="360" r="7" /><circle cx="790" cy="112" r="7" />
    </svg>

    <button type="button" class="drone-control" aria-label="进入无人机视频识别检测"
            @click.stop="$emit('open-inspection')">
      <span class="drone-control__halo" aria-hidden="true" />
      <span class="drone-control__rotor drone-control__rotor--left" aria-hidden="true" />
      <span class="drone-control__rotor drone-control__rotor--right" aria-hidden="true" />
      <img :src="droneImage" alt="真实无人机正在道路上空执行巡检" />
      <span class="drone-control__tag"><b>UAV-07</b><small>点击进入视频识别检测</small></span>
    </button>

    <button v-if="showDetections" v-for="item in detections" :key="item.id" type="button"
            class="detection-box" :style="boxStyle(item)" @click.stop="$emit('select-detection', item)">
      <span>{{ item.label }}</span><small>{{ Math.round(item.confidence * 100) }}%</small>
    </button>

    <div class="aerial-scene__topline">
      <div><b>UAV-07</b><span class="online-dot" /> 空中作业</div>
      <span class="demo-chip">{{ sceneMode === 'demo' ? '场景演示 · 非实时飞控数据' : '实时任务' }}</span>
    </div>

    <div class="hud hud--left">
      <span>ALT 高度<strong>{{ telemetry.altitude }} m</strong></span>
      <span>SPD 速度<strong>{{ telemetry.speed }} m/s</strong></span>
    </div>
    <div class="hud hud--right">
      <span>BAT 电量<strong>{{ telemetry.battery }}%</strong></span>
      <span>HDG 航向<strong>{{ telemetry.heading }}°</strong></span>
    </div>

    <div class="reticle"><i /><i /><i /><i /><b>AI SCAN</b></div>

    <div class="scene-controls">
      <button :aria-label="playing ? '暂停巡检动画' : '播放巡检动画'"
              @click="$emit('update:playing', !playing)">
        <el-icon><VideoPause v-if="playing" /><VideoPlay v-else /></el-icon>{{ playing ? '暂停' : '播放' }}
      </button>
      <button aria-label="切换检测框图层" @click="$emit('update:showDetections', !showDetections)">
        <el-icon><View /></el-icon>{{ showDetections ? '隐藏目标' : '显示目标' }}
      </button>
    </div>
  </section>
</template>

<script setup>
import { VideoPause, VideoPlay, View } from '@element-plus/icons-vue'
import aerialImage from '@/assets/images/uav-road-aerial.jpg'
import droneImage from '@/assets/images/uav-drone-real.jpg'

defineEmits(['update:playing', 'update:showDetections', 'select-detection', 'open-inspection'])
defineProps({
  sceneMode: { type: String, default: 'demo' },
  telemetry: { type: Object, required: true },
  routePoints: { type: Array, default: () => [] },
  detections: { type: Array, default: () => [] },
  playing: { type: Boolean, default: true },
  showDetections: { type: Boolean, default: true },
})

function boxStyle(item) {
  return { left: `${item.x * 100}%`, top: `${item.y * 100}%`, width: `${item.w * 100}%`, height: `${item.h * 100}%` }
}
</script>
