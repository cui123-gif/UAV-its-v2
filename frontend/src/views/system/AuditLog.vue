<template>
  <main class="system-page">
    <SystemPageHeader index="04" title="操作审计" description="按动作和处理结果追溯系统操作，定位失败事件与权限拒绝记录。" :badge="`匹配 ${total} 条记录`" />
  <div class="page-card">
    <div class="toolbar">
      <el-input v-model="action" placeholder="按动作过滤，如 login / task:start" clearable
                style="width:220px" @change="reloadFirstPage" />
      <el-select v-model="result" clearable placeholder="结果" style="width:120px" @change="reloadFirstPage">
        <el-option label="成功" value="success" />
        <el-option label="失败" value="failure" />
        <el-option label="权限拒绝" value="denied" />
      </el-select>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <span class="muted">操作留痕，保留期由参数 log_retention_months（默认 6 个月）控制</span>
    </div>
    <el-table :data="rows" v-loading="loading" size="small" border>
      <el-table-column prop="created_at" label="时间" width="160" />
      <el-table-column prop="username" label="操作人" width="120" />
      <el-table-column prop="action" label="动作" width="160" />
      <el-table-column prop="target" label="对象" width="160" />
      <el-table-column prop="ip" label="IP" width="130" />
      <el-table-column label="结果" width="80">
        <template #default="{ row }">
          <el-tag :type="row.result === 'success' ? 'success' : row.result === 'denied' ? 'warning' : 'danger'" size="small">{{ resultLabel(row.result) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="详情" min-width="220" show-overflow-tooltip>
        <template #default="{ row }">{{ row.detail ? JSON.stringify(row.detail) : '—' }}</template>
      </el-table-column>
      <template #empty><div class="muted" style="padding:16px 0">暂无日志</div></template>
    </el-table>
    <div class="list-pager">
      <span class="muted">共 {{ total }} 条日志</span>
      <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="total"
                     :page-sizes="PAGE_SIZE_OPTIONS" layout="sizes, prev, pager, next"
                     @current-change="load" @size-change="reloadFirstPage" />
    </div>
  </div>
  </main>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import { systemApi } from '@/api/business'
import { DEFAULT_PAGE_SIZE, PAGE_SIZE_OPTIONS, normalizeListResponse } from '@/utils/pagination'
import SystemPageHeader from '@/components/system/SystemPageHeader.vue'

const rows = ref([])
const action = ref('')
const result = ref('')
const total = ref(0)
const page = ref(1)
const pageSize = ref(DEFAULT_PAGE_SIZE)
const loading = ref(false)
const resultLabel = (value) => ({ success: '成功', failure: '失败', denied: '权限拒绝' })[value] || value

async function load() {
  loading.value = true
  try {
    const p = { page: page.value, page_size: pageSize.value }
    if (action.value) p.action = action.value
    if (result.value) p.result = result.value
    const data = normalizeListResponse(await systemApi.logs(p))
    rows.value = data.items
    total.value = data.total
    if (data.paginated && data.pages > 0 && page.value > data.pages) {
      page.value = data.pages
      loading.value = false
      return load()
    }
  } finally { loading.value = false }
}

function reloadFirstPage() {
  page.value = 1
  load()
}
onMounted(load)
</script>

<style scoped>
.list-pager { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; }
</style>
