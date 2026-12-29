<template>
  <div>
    <el-alert type="warning" :closable="false" show-icon style="margin-bottom:14px"
              title="复核人员 · 结果复核视角"
              description="接收操作员提交的检测结果，核定或修正病害与等级，再编制并递交最终养护处置清单。" />
    <div class="toolbar">
      <el-button type="primary" :icon="Edit" @click="$router.push('/review')">进入复核工作台</el-button>
      <el-button :icon="Aim" @click="$router.push('/review-submissions')">查看复核记录</el-button>
      <el-button @click="$router.push('/maintenance-manuals')">编制养护清单</el-button>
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
