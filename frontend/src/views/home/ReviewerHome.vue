<template>
  <div>
    <el-alert type="warning" :closable="false" show-icon style="margin-bottom:14px"
              title="复核人员 · 结果复核视角"
              description="负责复核 AI 检测结果与危害等级：确认、修正或驳回，所有修改留痕可追溯。" />
    <div class="toolbar">
      <el-button type="primary" :icon="Edit" @click="$router.push('/review')">进入复核工作台</el-button>
      <el-button :icon="Aim" @click="$router.push('/detections')">查看全部检测结果</el-button>
    </div>
    <HomeBoard :data="data" />
  </div>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import request from '@/api/request'
import HomeBoard from '@/components/HomeBoard.vue'
import { Aim, Edit } from '@element-plus/icons-vue'
const data = reactive({ cards: [], tables: [] })
onMounted(async () => { Object.assign(data, await request.get('/dashboard/stats')) })
</script>
