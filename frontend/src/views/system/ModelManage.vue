<template>
  <main class="system-page">
    <SystemPageHeader index="02" title="模型版本" description="核对运行中模型与登记指纹，只能确认发布与实际加载权重一致的版本。" :badge="health ? (health.model_loaded ? '推理模型已加载' : '推理模型未加载') : '正在检查模型'">
      <template #actions><el-button type="primary" :icon="Plus" @click="visible = true">登记模型版本</el-button></template>
    </SystemPageHeader>
  <div class="page-card">
    <el-alert :type="health?.model_loaded && health?.model_status !== 'degraded' ? 'success' : 'warning'" :closable="false" show-icon
              style="margin-bottom:14px"
              :title="health?.model_loaded
                ? (health?.model_status === 'degraded' ? '主模型在线，补充模型加载异常' : 'AI 推理服务在线，模型已加载')
                : 'AI 推理服务未加载模型'"
              :description="health?.model_loaded
                ? `权重：${health.model?.path}`
                : `检测接口将返回 503：${health?.load_error || health?.error || '未知原因'}。`" />

    <div v-if="health?.model_loaded" class="model-coverage">
      <p><strong>运行中主模型 SHA-256</strong> <code>{{ runtimeDigest || '未提供' }}</code></p>
      <p><strong>已加载模型声明类别</strong> {{ classNames(health.classes) }}</p>
      <p v-if="health.extra_models?.length">
        <strong>已加载补充模型</strong>
        {{ health.extra_models.map((item) => `${item.id}（${classNames(item.classes)}）`).join('、') }}
      </p>
      <p v-if="Object.keys(health.extra_model_errors || {}).length" class="model-error">
        <strong>补充模型加载失败</strong>
        {{ Object.entries(health.extra_model_errors).map(([id, reason]) => `${id}：${reason}`).join('；') }}
      </p>
      <p v-if="health.missing_design_classes?.length">
        <strong>尚缺训练覆盖</strong> {{ classNames(health.missing_design_classes) }}
      </p>
    </div>

    <div class="toolbar">
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <span class="muted">部署主模型并重启 AI 服务后，确认指纹匹配的发布记录</span>
    </div>

    <el-table :data="rows" size="small" border>
      <el-table-column prop="name" label="模型名称" width="160" />
      <el-table-column prop="version" label="版本" width="100" />
      <el-table-column prop="file_path" label="权重路径" />
      <el-table-column prop="artifact_sha256" label="权重 SHA-256" min-width="160" show-overflow-tooltip />
      <el-table-column prop="input_size" label="输入尺寸" width="90" />
      <el-table-column label="台账状态" width="100">
        <template #default="{ row }">
          <el-tag v-if="!row.artifact_sha256" type="info">历史登记</el-tag>
          <el-tag v-else-if="row.is_active && isRunning(row)" type="success">已发布</el-tag>
          <el-tag v-else-if="row.is_active" type="warning">运行不匹配</el-tag>
          <el-tag v-else type="info">已登记</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="120">
        <template #default="{ row }">
          <el-button link type="primary" :disabled="row.is_active || !isRunning(row) || publishing"
                     @click="onActivate(row)">确认发布</el-button>
        </template>
      </el-table-column>
      <template #empty><div class="muted" style="padding:16px 0">尚未登记模型版本</div></template>
    </el-table>

    <el-dialog v-model="visible" title="登记模型版本" width="460px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="名称" required><el-input v-model="form.name" placeholder="如 YOLOv8n-巡检病害" /></el-form-item>
        <el-form-item label="版本" required><el-input v-model="form.version" placeholder="如 v1.0.0" /></el-form-item>
        <el-form-item label="权重路径"><el-input v-model="form.file_path" placeholder="weights/uav_its.onnx" /></el-form-item>
        <el-form-item label="SHA-256" required>
          <el-input v-model.trim="form.artifact_sha256" placeholder="64 位权重校验值" />
          <el-button v-if="runtimeDigest" link type="primary" @click="form.artifact_sha256 = runtimeDigest">
            使用当前主模型指纹
          </el-button>
        </el-form-item>
        <el-form-item label="输入尺寸"><el-input v-model="form.input_size" type="number" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="form.remark" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
  </main>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { systemApi } from '@/api/business'
import { metaApi } from '@/api'
import SystemPageHeader from '@/components/system/SystemPageHeader.vue'

const rows = ref([])
const health = ref(null)
const categories = ref([])
const visible = ref(false)
const publishing = ref(false)
const runtimeDigest = computed(() => health.value?.model_loaded ? health.value.model?.sha256 : null)
const isRunning = (row) => !!runtimeDigest.value && row.artifact_sha256 === runtimeDigest.value
const form = reactive({ name: '', version: '', file_path: 'weights/uav_its.onnx', artifact_sha256: '', input_size: 640, remark: '' })

async function load() {
  const [modelRows, modelHealth, categoryRows] = await Promise.all([
    systemApi.models(), systemApi.modelHealth(), metaApi.categories(),
  ])
  rows.value = modelRows
  health.value = modelHealth
  categories.value = categoryRows
}

function classNames(classes) {
  return (classes || []).map((name) => categories.value.find((item) => item.cls === name)?.name || name).join('、')
}
async function submit() {
  if (!form.name || !form.version) return ElMessage.warning('请填写名称与版本')
  if (!/^[0-9a-f]{64}$/i.test(form.artifact_sha256)) return ElMessage.warning('请填写有效的 SHA-256')
  await systemApi.createModel(form)
  ElMessage.success('已登记')
  visible.value = false
  load()
}
async function onActivate(row) {
  publishing.value = true
  try {
    await systemApi.activateModel(row.id)
    ElMessage.success(`已确认发布 ${row.name} ${row.version}`)
  } finally {
    try {
      await load()
    } finally {
      publishing.value = false
    }
  }
}
onMounted(load)
</script>

<style scoped>
.model-coverage { margin-bottom: 14px; font-size: 13px; }
.model-coverage { display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px; }
.model-coverage p { min-width:0;margin:0;padding:12px 14px;border:1px solid #2b556d;border-radius:8px;background:#102d43;line-height:1.6;overflow-wrap:anywhere; }
.model-coverage strong { margin-right: 8px; }
.model-error { color: var(--el-color-danger); }
@media(max-width:760px){.model-coverage{grid-template-columns:1fr}}
</style>
