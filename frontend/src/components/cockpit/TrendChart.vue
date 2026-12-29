<template><div ref="el" class="trend-chart"><div v-if="!series?.length" class="cockpit-empty">暂无趋势数据</div></div></template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
echarts.use([LineChart, GridComponent, TooltipComponent, CanvasRenderer])
const props = defineProps({ labels: { type: Array, default: () => [] }, series: { type: Array, default: () => [] } })
const el = ref(); let chart; let observer
function render() {
  if (!props.series?.length || !el.value) return
  chart ||= echarts.init(el.value)
  chart.setOption({
    backgroundColor: 'transparent', grid: { left: 36, right: 12, top: 12, bottom: 28 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: props.labels, axisLine: { lineStyle: { color: '#274a70' } }, axisLabel: { color: '#718eaa' } },
    yAxis: { type: 'value', splitLine: { lineStyle: { color: 'rgba(60,110,150,.16)' } }, axisLabel: { color: '#718eaa' } },
    series: [{ type: 'line', smooth: true, symbol: 'none', data: props.series,
      lineStyle: { color: '#24d9ff', width: 2 }, areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(36,217,255,.35)' }, { offset: 1, color: 'rgba(36,217,255,0)' }]) } }],
  })
}
onMounted(async () => { await nextTick(); render(); observer = new ResizeObserver(() => chart?.resize()); if (el.value) observer.observe(el.value) })
watch(() => [props.labels, props.series], render, { deep: true })
onBeforeUnmount(() => { observer?.disconnect(); chart?.dispose() })
</script>
