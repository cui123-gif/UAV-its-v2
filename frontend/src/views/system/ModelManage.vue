<template>
  <div class="page-card">
    <el-alert :type="health?.model_loaded ? 'success' : 'warning'" :closable="false" show-icon
              style="margin-bottom:14px"
              :title="health?.model_loaded ? 'AI 推理服务在线，模型已加载' : 'AI 推理服务未加载模型'"
              :description="health?.model_loaded
                ? `权重：${health.model?.path}`
                : `检测接口将返回 503：${health?.load_error || '未知原因'}。请训练并导出 ONNX 权重放到 weights/ 目录。`" />

    <div class="toolbar">
      <el-button type="primary" :icon="Plus" @click="visible = true">登记模型版本</el-button>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <span class="muted">类别顺序必须与训练导出时的输出索引一致，否则检测结果会错位</span>
    </div>

    <el-table :data="rows" size="small" border>
      <el-table-column prop="name" label="模型名称" width="160" />
      <el-table-column prop="version" label="版本" width="100" />
      <el-table-column prop="file_path" label="权重路径" />
      <el-table-column prop="input_size" label="输入尺寸" width="90" />
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag v-if="row.is_active" type="success">已激活</el-tag><el-tag v-else type="info">未激活</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="120">
        <template #default="{ row }">
          <el-button link type="primary" :disabled="!!row.is_active" @click="onActivate(row)">激活</el-button>
        </template>
      </el-table-column>
      <template #empty><div class="muted" style="padding:16px 0">尚未登记模型版本</div></template>
    </el-table>

    <el-dialog v-model="visible" title="登记模型版本" width="460px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="名称" required><el-input v-model="form.name" placeholder="如 YOLOv8n-巡检病害" /></el-form-item>
        <el-form-item label="版本" required><el-input v-model="form.version" placeholder="如 v1.0.0" /></el-form-item>
        <el-form-item label="权重路径"><el-input v-model="form.file_path" placeholder="weights/uav_its.onnx" /></el-form-item>
        <el-form-item label="输入尺寸"><el-input v-model="form.input_size" type="number" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="form.remark" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { systemApi } from '@/api/business'

const rows = ref([])
const health = ref(null)
const visible = ref(false)
const form = reactive({ name: '', version: '', file_path: 'weights/uav_its.onnx', input_size: 640, remark: '' })

async function load() {
  rows.value = await systemApi.models()
  health.value = await systemApi.modelHealth()
}
async function submit() {
  if (!form.name || !form.version) return ElMessage.warning('请填写名称与版本')
  await systemApi.createModel(form)
  ElMessage.success('已登记')
  visible.value = false
  load()
}
async function onActivate(row) {
  await systemApi.activateModel(row.id)
  ElMessage.success(`已激活 ${row.name}`)
  load()
}
onMounted(load)
</script>
