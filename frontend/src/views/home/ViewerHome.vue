<template>
  <div>
    <el-alert type="info" :closable="false" show-icon style="margin-bottom:14px"
              title="只读用户 · 公开查看视角"
              description="仅可查看统计看板、地图与巡检报告，系统不提供任何写入入口。" />
    <div class="toolbar">
      <el-button :icon="Document" @click="$router.push('/report')">查看巡检报告</el-button>
      <el-button :icon="OfficeBuilding" @click="$router.push('/map')">地图看板</el-button>
    </div>
    <HomeBoard :data="data" />
  </div>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import request from '@/api/request'
import HomeBoard from '@/components/HomeBoard.vue'
import { Document, OfficeBuilding } from '@element-plus/icons-vue'
const data = reactive({ cards: [], tables: [] })
onMounted(async () => { Object.assign(data, await request.get('/dashboard/stats')) })
</script>
