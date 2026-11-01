<template>
  <div v-if="task">
    <el-page-header @back="$router.push('/tasks')" style="margin-bottom:14px">
      <template #content>
        <span style="font-weight:650">{{ task.name }}</span>
        <el-tag style="margin-left:10px">{{ task.code }}</el-tag>
      </template>
    </el-page-header>

    <el-descriptions :column="3" border size="small" style="margin-bottom:14px">
      <el-descriptions-item label="状态">{{ task.status }}</el-descriptions-item>
      <el-descriptions-item label="进度">{{ task.progress_percent || 0 }}%</el-descriptions-item>
      <el-descriptions-item label="断点航点">
        {{ task.checkpoint_waypoint ?? '无（未中断）' }}
      </el-descriptions-item>
      <el-descriptions-item label="开始时间">{{ task.started_at || '-' }}</el-descriptions-item>
      <el-descriptions-item label="结束时间">{{ task.ended_at || '-' }}</el-descriptions-item>
      <el-descriptions-item label="影像数">{{ task.image_count || 0 }}</el-descriptions-item>
      <el-descriptions-item label="异常原因">{{ task.abort_reason || '-' }}</el-descriptions-item>
      <el-descriptions-item label="取消原因">{{ task.cancel_reason || '-' }}</el-descriptions-item>
      <el-descriptions-item label="说明">{{ task.description || '-' }}</el-descriptions-item>
    </el-descriptions>

    <el-card shadow="never">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span style="font-weight:650">任务影像（{{ task.images?.length || 0 }}）</span>
          <div>
            <el-button v-if="auth.can('image:write')" :icon="Upload"
                       @click="$router.push('/images')">上传影像</el-button>
            <el-button v-if="auth.can('detect:trigger')" type="primary" :icon="Aim"
                       :loading="detecting" @click="onDetect">批量检测</el-button>
          </div>
        </div>
      </template>
      <el-table :data="task.images || []" size="small">
        <el-table-column prop="filename" label="文件名" />
        <el-table-column prop="format" label="格式" width="80" />
        <el-table-column prop="size_bytes" label="大小" width="100"
                         :formatter="(r) => (r.size_bytes / 1024).toFixed(0) + ' KB'" />
        <el-table-column prop="shoot_time" label="拍摄时间" width="160" />
        <el-table-column prop="detect_status" label="检测状态" width="110" />
        <template #empty><div class="muted" style="padding:14px 0">该任务暂无影像</div></template>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Aim, Upload } from '@element-plus/icons-vue'
import { detectionsApi, tasksApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const auth = useAuthStore()
const task = ref(null)
const detecting = ref(false)

async function load() { task.value = await tasksApi.get(route.params.id) }

async function onDetect() {
  detecting.value = true
  try {
    const res = await detectionsApi.detectTask(task.value.id)
    if (res.failed) ElMessage.warning(`完成 ${res.success} 张，失败 ${res.failed} 张`)
    else ElMessage.success(`检测完成：${res.success} 张影像，检出 ${res.detections} 个目标`)
    load()
  } catch { /* 503 等由拦截器提示 */ } finally { detecting.value = false }
}

onMounted(load)
</script>
