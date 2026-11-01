<template>
  <div class="page-card">
    <div class="toolbar">
      <el-input v-model="action" placeholder="按动作过滤，如 login / task:start" clearable
                style="width:220px" @change="load" />
      <el-select v-model="result" clearable placeholder="结果" style="width:120px" @change="load">
        <el-option label="成功" value="success" />
        <el-option label="失败" value="failure" />
      </el-select>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <span class="muted">操作留痕，保留期由参数 log_retention_months（默认 6 个月）控制</span>
    </div>
    <el-table :data="rows" size="small" border>
      <el-table-column prop="created_at" label="时间" width="160" />
      <el-table-column prop="username" label="操作人" width="120" />
      <el-table-column prop="action" label="动作" width="160" />
      <el-table-column prop="target" label="对象" width="160" />
      <el-table-column prop="ip" label="IP" width="130" />
      <el-table-column label="结果" width="80">
        <template #default="{ row }">
          <el-tag :type="row.result === 'success' ? 'success' : 'danger'" size="small">{{ row.result }}</el-tag>
        </template>
      </el-table-column>
      <template #empty><div class="muted" style="padding:16px 0">暂无日志</div></template>
    </el-table>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import { systemApi } from '@/api/business'

const rows = ref([])
const action = ref('')
const result = ref('')
async function load() {
  const p = {}
  if (action.value) p.action = action.value
  if (result.value) p.result = result.value
  rows.value = await systemApi.logs(p)
}
onMounted(load)
</script>
