<template>
  <div class="page-card">
    <div class="toolbar">
      <el-tag type="warning" effect="dark">复核工作台 · 仅复核人员可见</el-tag>
      <span class="muted">待复核 {{ queue.length }} 条，按危害等级降序</span>
      <el-button :icon="Refresh" @click="load">刷新队列</el-button>
    </div>

    <el-empty v-if="!queue.length" description="当前没有待复核结果" />

    <el-row v-else :gutter="14">
      <el-col :span="14">
        <div style="position:relative">
          <img v-if="cur?.image" :src="cur.image.url" style="width:100%;border-radius:6px" />
          <div v-if="cur?.bbox" class="bbox" :style="boxStyle(cur.bbox)" />
        </div>
        <el-descriptions :column="2" size="small" border style="margin-top:12px">
          <el-descriptions-item label="检测ID">{{ cur?.id }}</el-descriptions-item>
          <el-descriptions-item label="AI 类别">{{ clsName(cur?.cls) }}</el-descriptions-item>
          <el-descriptions-item label="置信度">{{ cur?.conf }}</el-descriptions-item>
          <el-descriptions-item label="初判等级">{{ levelCode(cur?.level) }}</el-descriptions-item>
        </el-descriptions>
      </el-col>

      <el-col :span="10">
        <div class="section-title">复核结论</div>
        <el-form label-width="90px">
          <el-form-item label="动作">
            <el-radio-group v-model="form.action">
              <el-radio value="confirm">确认</el-radio>
              <el-radio value="modify">修正</el-radio>
              <el-radio value="reject">驳回</el-radio>
              <el-radio value="false_positive">误报</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="类别" v-if="form.action === 'modify'">
            <el-select v-model="form.cls" style="width:100%">
              <el-option v-for="c in cats" :key="c.cls" :label="c.name" :value="c.cls" />
            </el-select>
          </el-form-item>
          <el-form-item label="等级" v-if="form.action === 'modify'">
            <el-select v-model="form.level" style="width:100%">
              <el-option v-for="l in levels" :key="l.level" :label="`${l.code}级 ${l.name}`" :value="l.level" />
            </el-select>
          </el-form-item>
          <el-form-item label="复核意见" required>
            <el-input v-model="form.comment" type="textarea" :rows="3"
                      placeholder="修正/驳回必须填写意见，记录将留痕可追溯" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" @click="submit">提交复核</el-button>
            <el-button @click="next">跳过下一条</el-button>
          </el-form-item>
        </el-form>

        <div class="section-title" style="margin-top:18px">队列（{{ queue.length }}）</div>
        <el-table :data="queue" size="small" highlight-current-row @current-change="onSelect">
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column label="类别" width="100">
            <template #default="{ row }">{{ clsName(row.cls) }}</template>
          </el-table-column>
          <el-table-column label="等级" width="80">
            <template #default="{ row }">
              <el-tag size="small" :type="row.level >= 3 ? 'danger' : 'info'">{{ levelCode(row.level) }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { reviewsApi } from '@/api/business'
import { metaApi } from '@/api'

const queue = ref([])
const cur = ref(null)
const cats = ref([])
const levels = ref([])
const form = reactive({ action: 'confirm', cls: '', level: null, comment: '' })

const clsName = (c) => (cats.value.find((x) => x.cls === c) || {}).name || c
const levelCode = (l) => (levels.value.find((x) => x.level === l) || {}).code || '-'
const boxStyle = (b) => ({ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`,
  width: `${b[2] * 100}%`, height: `${b[3] * 100}%` })

async function load() {
  queue.value = await reviewsApi.queue()
  cur.value = queue.value[0] || null
  if (cur.value) { form.cls = cur.value.cls; form.level = cur.value.level; form.comment = '' }
}

function onSelect(row) {
  cur.value = row
  if (row) { form.cls = row.cls; form.level = row.level; form.comment = '' }
}

function next() {
  const i = queue.value.findIndex((q) => q.id === cur.value?.id)
  const nxt = queue.value[i + 1]
  if (nxt) onSelect(nxt)
  else { ElMessage.info('已是最后一条'); load() }
}

async function submit() {
  if (!cur.value) return
  if (form.action === 'modify' && !form.comment) return ElMessage.warning('修正必须填写复核意见')
  const payload = { detection_id: cur.value.id, action: form.action, comment: form.comment }
  if (form.action === 'modify') { payload.cls = form.cls; payload.level = form.level }
  await reviewsApi.submit(payload)
  ElMessage.success('复核已提交并留痕')
  load()
}

onMounted(async () => {
  cats.value = await metaApi.categories()
  levels.value = await metaApi.levels()
  load()
})
</script>

<style scoped>
.bbox { position: absolute; border: 2px solid #f56c6c; background: rgba(245,108,108,.12); }
</style>
