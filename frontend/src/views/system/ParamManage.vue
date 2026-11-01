<template>
  <div class="page-card">
    <div class="toolbar">
      <span class="muted">关键阈值与业务参数集中配置，修改无需改代码，修改记录进审计日志</span>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>
    <el-table :data="rows" size="small" border>
      <el-table-column prop="param_key" label="参数键" width="200" />
      <el-table-column prop="description" label="说明" />
      <el-table-column label="当前值" width="200">
        <template #default="{ row }">
          <el-input v-model="row.param_value" size="small" style="width:120px" />
          <el-button link type="primary" style="margin-left:6px" @click="onSave(row)">保存</el-button>
        </template>
      </el-table-column>
      <el-table-column prop="updated_at" label="更新时间" width="160" />
    </el-table>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { systemApi } from '@/api/business'

const rows = ref([])
async function load() { rows.value = await systemApi.params() }
async function onSave(row) {
  await systemApi.setParam(row.param_key, row.param_value)
  ElMessage.success('已更新')
  load()
}
onMounted(load)
</script>
