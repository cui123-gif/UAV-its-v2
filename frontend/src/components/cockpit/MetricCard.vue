<template>
  <article class="metric-card" :class="tone">
    <div class="metric-card__icon"><el-icon><component :is="icon || DataLine" /></el-icon></div>
    <div><span>{{ label }}</span><strong>{{ value }}</strong><small>{{ hint || '实时数据库统计' }}</small></div>
  </article>
</template>

<script setup>
import { DataLine } from '@element-plus/icons-vue'
defineProps({ label: String, value: [String, Number], hint: String, tone: String, icon: Object })
</script>
