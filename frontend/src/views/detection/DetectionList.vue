<template>
  <div class="page-card">
    <div class="toolbar">
      <el-select v-model="level" clearable placeholder="危害等级" style="width:130px" @change="load">
        <el-option v-for="l in levels" :key="l.level" :label="`${l.code}级 ${l.name}`" :value="l.level" />
      </el-select>
      <el-select v-model="reviewStatus" clearable placeholder="复核状态" style="width:140px" @change="load">
        <el-option label="待复核" value="pending" />
        <el-option label="已确认" value="confirmed" />
        <el-option label="已修正" value="modified" />
        <el-option label="已驳回" value="rejected" />
        <el-option label="误报" value="false_positive" />
      </el-select>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <el-button v-if="auth.can('detect:trigger')" type="primary" :icon="Aim"
                 @click="$router.push('/images')">去触发检测</el-button>
    </div>

    <el-table :data="rows" v-loading="loading" size="small" border>
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column label="影像" width="90">
        <template #default="{ row }">
          <img v-if="row.image" :src="row.image.url" style="width:64px;height:44px;object-fit:cover;border-radius:4px" />
        </template>
      </el-table-column>
      <el-table-column prop="cls" label="类别" width="120">
        <template #default="{ row }">{{ clsName(row.cls) }}</template>
      </el-table-column>
      <el-table-column prop="conf" label="置信度" width="90"
                       :formatter="(r) => (r.conf != null ? r.conf.toFixed(3) : '-')" />
      <el-table-column label="等级" width="90">
        <template #default="{ row }">
          <el-tag :type="row.level >= 3 ? 'danger' : row.level === 2 ? 'warning' : 'info'" v-if="row.level">
            {{ levelCode(row.level) }}
          </el-tag><span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column prop="review_status" label="复核状态" width="100" />
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button link @click="showDetail(row)">查看</el-button>
          <el-button v-if="auth.can('detect:trigger')" link type="primary"
                     @click="onAssess(row)">生成评估</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <div class="muted" style="padding:16px 0">
          暂无检测结果。检测结果只能由真实 AI 推理产生：请先在影像管理上传影像并触发检测
          （当前权重未部署时检测接口会返回 503 提示）。
        </div>
      </template>
    </el-table>

    <el-dialog v-model="visible" title="检测详情" width="620px">
      <div v-if="cur" style="position:relative">
        <img v-if="cur.image" :src="cur.image.url" style="width:100%;border-radius:6px" />
        <div v-if="cur.bbox" :style="boxStyle(cur)" class="bbox" />
      </div>
      <el-descriptions :column="2" size="small" border style="margin-top:12px">
        <el-descriptions-item label="类别">{{ clsName(cur?.cls) }}</el-descriptions-item>
        <el-descriptions-item label="置信度">{{ cur?.conf }}</el-descriptions-item>
        <el-descriptions-item label="危害等级">{{ levelCode(cur?.level) }}</el-descriptions-item>
        <el-descriptions-item label="复核状态">{{ cur?.review_status }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Aim, Refresh } from '@element-plus/icons-vue'
import { assessmentsApi, detectionsApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const rows = ref([])
const levels = ref([])
const cats = ref([])
const level = ref(null)
const reviewStatus = ref('')
const loading = ref(false)
const visible = ref(false)
const cur = ref(null)

const clsName = (c) => (cats.value.find((x) => x.cls === c) || {}).name || c
const levelCode = (l) => (levels.value.find((x) => x.level === l) || {}).code || '-'

function boxStyle(row) {
  const [x, y, w, h] = row.bbox
  return { left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` }
}

async function load() {
  loading.value = true
  try {
    const p = {}
    if (level.value) p.level = level.value
    if (reviewStatus.value) p.review_status = reviewStatus.value
    rows.value = await detectionsApi.list(p)
  } finally { loading.value = false }
}

function showDetail(row) { cur.value = row; visible.value = true }

async function onAssess(row) {
  await assessmentsApi.generate(row.id)
  ElMessage.success('已生成危害评估')
}

onMounted(async () => {
  load()
  const { metaApi } = await import('@/api')
  levels.value = await metaApi.levels()
  cats.value = await metaApi.categories()
})
</script>

<style scoped>
.bbox { position: absolute; border: 2px solid #f56c6c; background: rgba(245,108,108,.12); }
</style>
