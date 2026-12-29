<template>
  <div v-if="manual" class="manual-document">
    <el-alert type="warning" :closable="false" show-icon
      :title="manual.disclaimer || 'AI 方案为辅助草稿，须经现场核验和专业审核后执行。'" />
    <div class="manual-meta">
      <div><span>手册编号</span><b>#{{ manual.id }} · V{{ manual.revision }}</b></div>
      <div><span>病害</span><b>{{ manual.detection?.cls_name || manual.snapshot?.cls }} #{{ manual.detection_id }}</b></div>
      <div><span>复核等级</span><b>{{ manual.snapshot?.level ?? '未定级' }}</b></div>
      <div><span>病害发生路段</span><b>{{ location.road_name || '未记录 · 待核实' }}</b></div>
      <div><span>路段编号 / 区域</span><b>{{ location.road_code || '未记录' }} / {{ location.region || '未记录' }}</b></div>
      <div><span>所属巡检任务</span><b>{{ location.task_code || '' }} {{ location.task_name || '未记录' }}</b></div>
      <div><span>路段起止桩号（非病害桩号）</span><b>{{ location.start_stake || '未记录' }} ～ {{ location.end_stake || '未记录' }}</b></div>
      <div><span>影像采集坐标（纬度、经度）</span><b>{{ location.gps_lat ?? '未记录' }}, {{ location.gps_lng ?? '未记录' }}</b></div>
      <div><span>采集航点</span><b>{{ location.waypoint_index ?? '未记录' }}</b></div>
      <div><span>模型</span><b>{{ manual.model }}</b></div>
      <div><span>工单</span><b>{{ manual.order_code || '未递交' }}</b></div>
    </div>
    <el-alert v-if="!manual.location || location.verification_required" type="warning" :closable="false"
      title="定位信息不完整或为历史手册，请核对实际病害位置后再开展养护。" />
    <div v-if="manual.detection?.image?.url" class="manual-evidence">
      <el-image :src="manual.detection.image.url" :preview-src-list="[manual.detection.image.url]" fit="contain" />
      <p>复核影像 · {{ manual.detection.image.filename }}<br>
        影像位置仅为采集位置，病害准确位置须现场确认。</p>
    </div>
    <section v-for="[key, label] in MANUAL_SECTIONS" :key="key" class="manual-section">
      <h3>{{ label }}</h3>
      <el-input v-if="editable" :model-value="content[key]" type="textarea" :autosize="{minRows:3,maxRows:8}"
        :maxlength="limits[key]" show-word-limit @update:model-value="$emit('edit', key, $event)" />
      <p v-else>{{ content[key] || '未填写' }}</p>
    </section>
    <div v-if="manual.order" class="manual-section">
      <h3>养护执行进度</h3>
      <p>{{ MANUAL_STATUS[manual.status] || manual.status }} · {{ manual.order.assignee_unit || '尚未派发' }} · {{ manual.order.assignee_name || '未指派人员' }}
        · 截止 {{ manual.order.deadline || '未设置' }}</p>
      <el-timeline v-if="manual.events?.length">
        <el-timeline-item v-for="event in manual.events" :key="event.id" :timestamp="event.created_at">
          {{ event.actor_name }}：{{ event.note || event.event }}
        </el-timeline-item>
      </el-timeline>
    </div>
  </div>
</template>
<script setup>
import { computed } from 'vue'
import { MANUAL_SECTIONS, MANUAL_STATUS } from '@/utils/maintenanceManual'
const props = defineProps({ manual: Object, content: {type:Object,default:()=>({})}, editable:Boolean })
defineEmits(['edit'])
const location = computed(() => props.manual?.location || props.manual?.snapshot?.location || { road_name: props.manual?.detection?.road_name, task_name: props.manual?.detection?.task_name, gps_lat: props.manual?.detection?.image?.gps_lat, gps_lng: props.manual?.detection?.image?.gps_lng })
const limits = {summary:2000,preparation:3000,repair_plan:4000,safety:3000,acceptance:3000,records:2000,limitations:2000}
</script>
<style scoped>
.manual-meta{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:18px 0}
.manual-meta div{display:flex;flex-direction:column;gap:4px;padding:10px;border:1px solid var(--el-border-color);border-radius:6px}
.manual-meta span{font-size:12px;color:var(--el-text-color-secondary)}
.manual-meta b{overflow-wrap:anywhere}
.manual-evidence{display:flex;align-items:center;gap:16px;margin-bottom:16px}
.manual-evidence .el-image{width:180px;height:110px;background:#152538}
.manual-section{margin:16px 0}
.manual-section h3{font-size:15px;margin:0 0 8px}
.manual-section p{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.7;margin:0}
</style>
