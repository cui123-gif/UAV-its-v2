<template>
  <div class="page-card">
    <div class="toolbar">
      <el-select v-model="level" clearable placeholder="危害等级" style="width:140px" @change="load">
        <el-option v-for="l in levels" :key="l.level" :label="`${l.code}级 ${l.name}`" :value="l.level" />
      </el-select>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <span class="muted">评估结论由规则引擎 + 养护知识库生成，决策人员可人工修正（留痕）</span>
    </div>

    <el-table :data="rows" v-loading="loading" size="small" border>
      <el-table-column prop="id" label="评估ID" width="80" />
      <el-table-column prop="detection_id" label="检测ID" width="80" />
      <el-table-column label="等级" width="90">
        <template #default="{ row }">
          <el-tag :type="row.level >= 3 ? 'danger' : row.level === 2 ? 'warning' : 'info'">
            {{ levelCode(row.level) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="risk_index" label="风险指数" width="90" />
      <el-table-column prop="cause_analysis" label="成因分析" show-overflow-tooltip />
      <el-table-column prop="suggestion" label="处置建议" show-overflow-tooltip />
      <el-table-column prop="est_cost" label="估算单价" width="100" />
      <el-table-column prop="source" label="来源" width="80" />
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link @click="showDetail(row)">详情</el-button>
          <el-button v-if="auth.can('assessment:write')" link type="primary"
                     @click="openAdjust(row)">人工修正</el-button>
        </template>
      </el-table-column>
      <template #empty><div class="muted" style="padding:16px 0">暂无评估记录</div></template>
    </el-table>

    <el-dialog v-model="detailVisible" title="评估详情" width="640px">
      <el-descriptions :column="1" border size="small" v-if="cur">
        <el-descriptions-item label="危害等级">{{ levelCode(cur.level) }}</el-descriptions-item>
        <el-descriptions-item label="风险指数">{{ cur.risk_index }}</el-descriptions-item>
        <el-descriptions-item label="维度评分">
          {{ JSON.stringify(cur.dimensions) }}
        </el-descriptions-item>
        <el-descriptions-item label="成因分析">{{ cur.cause_analysis }}</el-descriptions-item>
        <el-descriptions-item label="处置建议">{{ cur.suggestion }}</el-descriptions-item>
        <el-descriptions-item label="估算费用">{{ cur.est_cost }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>

    <el-dialog v-model="adjustVisible" title="人工修正评估（决策人员）" width="520px">
      <el-form :model="adjustForm" label-width="90px">
        <el-form-item label="危害等级">
          <el-select v-model="adjustForm.level" style="width:100%">
            <el-option v-for="l in levels" :key="l.level" :label="`${l.code}级 ${l.name}`" :value="l.level" />
          </el-select>
        </el-form-item>
        <el-form-item label="处置建议"><el-input v-model="adjustForm.suggestion" type="textarea" :rows="3" /></el-form-item>
        <el-form-item label="估算费用"><el-input v-model="adjustForm.est_cost" type="number" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="adjustVisible = false">取消</el-button>
        <el-button type="primary" @click="submitAdjust">提交修正</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { assessmentsApi } from '@/api/business'
import { metaApi } from '@/api'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const rows = ref([])
const levels = ref([])
const level = ref(null)
const loading = ref(false)
const cur = ref(null)
const detailVisible = ref(false)
const adjustVisible = ref(false)
const adjustForm = reactive({ id: null, level: null, suggestion: '', est_cost: null })

const levelCode = (l) => (levels.value.find((x) => x.level === l) || {}).code || '-'

async function load() {
  loading.value = true
  try { rows.value = await assessmentsApi.list(level.value ? { level: level.value } : undefined) }
  finally { loading.value = false }
}
function showDetail(row) { cur.value = row; detailVisible.value = true }
function openAdjust(row) {
  adjustForm.id = row.id; adjustForm.level = row.level
  adjustForm.suggestion = row.suggestion || ''; adjustForm.est_cost = row.est_cost
  adjustVisible.value = true
}
async function submitAdjust() {
  await assessmentsApi.adjust(adjustForm.id, {
    level: adjustForm.level, suggestion: adjustForm.suggestion, est_cost: adjustForm.est_cost,
  })
  ElMessage.success('评估已修正并留痕')
  adjustVisible.value = false
  load()
}
onMounted(async () => { levels.value = await metaApi.levels(); load() })
</script>
