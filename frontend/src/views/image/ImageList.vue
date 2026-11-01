<template>
  <div class="page-card">
    <div class="toolbar">
      <el-select v-model="taskId" clearable placeholder="关联任务" style="width:200px">
        <el-option v-for="t in tasks" :key="t.id" :label="`${t.code} ${t.name}`" :value="t.id" />
      </el-select>
      <el-select v-model="detectStatus" clearable placeholder="检测状态" style="width:140px" @change="load">
        <el-option label="未检测" value="undetected" />
        <el-option label="检测中" value="detecting" />
        <el-option label="已检测" value="detected" />
        <el-option label="失败" value="failed" />
      </el-select>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <span class="muted">单文件上限 50MB，支持 JPEG / TIFF / MP4，重复文件按 SHA-256 自动去重</span>
    </div>

    <el-upload v-if="auth.can('image:write')" drag :auto-upload="false" multiple
               :show-file-list="false" :on-change="onPick" accept=".jpg,.jpeg,.tif,.tiff,.mp4"
               style="margin-bottom:14px">
      <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
      <div class="el-upload__text">拖拽影像到此处，或<em>点击选择文件</em></div>
      <template #tip>
        <div class="el-upload__tip muted">上传前请确认已选择关联任务；GPS 与拍摄时间可从 EXIF 扩展解析（当前版本需手工补录）</div>
      </template>
    </el-upload>

    <el-table :data="rows" v-loading="loading" size="small" border>
      <el-table-column label="缩略图" width="90">
        <template #default="{ row }">
          <img v-if="row.format !== 'MP4'" :src="row.url" style="width:64px;height:44px;object-fit:cover;border-radius:4px" />
          <el-tag v-else size="small">视频</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="filename" label="文件名" />
      <el-table-column prop="format" label="格式" width="70" />
      <el-table-column prop="size_bytes" label="大小" width="90"
                       :formatter="(r) => (r.size_bytes / 1024).toFixed(0) + ' KB'" />
      <el-table-column prop="shoot_time" label="拍摄时间" width="150" />
      <el-table-column label="GPS" width="170">
        <template #default="{ row }">
          {{ row.gps_lat && row.gps_lng ? `${row.gps_lat}, ${row.gps_lng}` : '-' }}
        </template>
      </el-table-column>
      <el-table-column prop="detect_status" label="检测状态" width="100" />
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button v-if="auth.can('detect:trigger')" link type="primary"
                     @click="onDetect(row)">检测</el-button>
          <el-button v-if="auth.can('image:write')" link type="danger" @click="onDelete(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty><div class="muted" style="padding:16px 0">暂无影像，请通过上方上传区域导入真实巡检影像</div></template>
    </el-table>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, UploadFilled } from '@element-plus/icons-vue'
import { detectionsApi, imagesApi, tasksApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const rows = ref([])
const tasks = ref([])
const taskId = ref(null)
const detectStatus = ref('')
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    rows.value = await imagesApi.list(detectStatus.value ? { detect_status: detectStatus.value } : undefined)
  } finally { loading.value = false }
}

async function onPick(file) {
  if (file.size > 50 * 1024 * 1024) return ElMessage.error(`「${file.name}」超过 50MB 上限`)
  const fd = new FormData()
  fd.append('file', file.raw)
  try {
    await imagesApi.upload(fd, taskId.value)
    ElMessage.success(`已上传 ${file.name}`)
    load()
  } catch { /* 统一提示 */ }
}

async function onDetect(row) {
  try {
    const res = await detectionsApi.detectImage(row.id)
    ElMessage.success(`检出 ${res.detections?.length || 0} 个目标`)
    load()
  } catch { /* 503 提示由拦截器处理 */ }
}

async function onDelete(row) {
  await ElMessageBox.confirm(`确认删除影像「${row.filename}」？`, '二次确认', { type: 'warning' })
    .then(async () => { await imagesApi.remove(row.id); ElMessage.success('已删除'); load() })
    .catch(() => {})
}

onMounted(async () => { load(); tasks.value = await tasksApi.list() })
</script>
