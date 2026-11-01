<template>
  <div>
    <el-alert type="primary" :closable="false" show-icon style="margin-bottom:14px"
              title="系统管理员 · 系统管理视角"
              description="负责用户与权限、模型版本、系统参数与审计日志。这里是系统健康与异常监控入口。" />
    <div class="toolbar">
      <el-button type="primary" :icon="User" @click="$router.push('/system/users')">用户管理</el-button>
      <el-button :icon="Cpu" @click="$router.push('/system/models')">模型版本</el-button>
      <el-button :icon="Tools" @click="$router.push('/system/params')">系统参数</el-button>
      <el-button :icon="FolderOpened" @click="$router.push('/system/logs')">操作日志</el-button>
    </div>
    <HomeBoard :data="data" />
  </div>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import request from '@/api/request'
import HomeBoard from '@/components/HomeBoard.vue'
import { Cpu, FolderOpened, Tools, User } from '@element-plus/icons-vue'
const data = reactive({ cards: [], tables: [] })
onMounted(async () => { Object.assign(data, await request.get('/dashboard/stats')) })
</script>
