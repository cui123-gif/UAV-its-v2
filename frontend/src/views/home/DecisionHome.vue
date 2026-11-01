<template>
  <div>
    <el-alert type="error" :closable="false" show-icon style="margin-bottom:14px"
              title="管养决策人员 · 养护决策视角"
              description="负责危害评估审定、养护工单审批派发、处置进度跟踪与巡检报告导出。" />
    <div class="toolbar">
      <el-button type="primary" :icon="Tickets" @click="$router.push('/orders')">工单审批与派发</el-button>
      <el-button :icon="Warning" @click="$router.push('/assessments')">危害评估审定</el-button>
      <el-button :icon="Document" @click="$router.push('/report')">导出巡检报告</el-button>
    </div>
    <HomeBoard :data="data" />
  </div>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import request from '@/api/request'
import HomeBoard from '@/components/HomeBoard.vue'
import { Document, Tickets, Warning } from '@element-plus/icons-vue'
const data = reactive({ cards: [], tables: [] })
onMounted(async () => { Object.assign(data, await request.get('/dashboard/stats')) })
</script>
