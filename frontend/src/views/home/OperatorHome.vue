<template>
  <div>
    <el-alert type="success" :closable="false" show-icon style="margin-bottom:14px"
              title="巡检操作员 · 巡检作业视角"
              description="负责任务创建与调度、航线与设备管理、影像采集上传、触发 AI 检测。这里是今日作业队列。" />
    <div class="toolbar">
      <el-button type="primary" :icon="Plus" @click="$router.push('/tasks')">新建巡检任务</el-button>
      <el-button :icon="Upload" @click="$router.push('/images')">上传影像</el-button>
      <el-button :icon="Position" @click="$router.push('/routes')">航线管理</el-button>
      <el-button :icon="Van" @click="$router.push('/devices')">设备状态</el-button>
    </div>
    <HomeBoard :data="data" />
  </div>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import request from '@/api/request'
import HomeBoard from '@/components/HomeBoard.vue'
import { Plus, Position, Upload, Van } from '@element-plus/icons-vue'
const data = reactive({ cards: [], tables: [] })
onMounted(async () => { Object.assign(data, await request.get('/dashboard/stats')) })
</script>
