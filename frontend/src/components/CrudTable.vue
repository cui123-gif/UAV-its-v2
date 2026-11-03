<template>
  <div class="page-card">
    <div class="toolbar">
      <el-input v-model="keyword" placeholder="关键字" clearable style="width:180px"
                v-if="searchable" />
      <slot name="filters" />
      <el-button v-if="canWrite" type="primary" :icon="Plus" @click="openForm()">新增</el-button>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>

    <div v-if="loadError" class="crud-error">数据加载失败 <el-button link type="primary" @click="load">重试</el-button></div>
    <el-table :data="displayRows" v-loading="loading" size="small" border>
      <el-table-column v-for="c in columns" :key="c.prop" :prop="c.prop" :label="c.label"
                       :width="c.width" :formatter="c.formatter" />
      <slot name="cols" />
      <el-table-column v-if="canWrite" label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openForm(row)">编辑</el-button>
          <el-button link type="danger" @click="onDelete(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty><div class="muted" style="padding:16px 0">{{ emptyText }}</div></template>
    </el-table>

    <el-dialog v-model="visible" :title="form.id ? '编辑' : '新增'" width="480px">
      <el-form :model="form" label-width="100px">
        <el-form-item v-for="f in fields" :key="f.prop" :label="f.label" :required="f.required">
          <el-select v-if="f.type === 'select'" v-model="form[f.prop]" style="width:100%"
                     :placeholder="'请选择' + f.label">
            <el-option v-for="o in f.options" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
          <el-input v-else-if="f.type === 'textarea'" v-model="form[f.prop]" type="textarea" />
          <el-input v-else v-model="form[f.prop]" :type="f.type || 'text'" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { prepareCrudPayload } from './crudForm'

const props = defineProps({
  api: { type: Object, required: true },
  columns: { type: Array, default: () => [] },
  fields: { type: Array, default: () => [] },
  canWrite: { type: Boolean, default: false },
  searchable: { type: Boolean, default: false },
  filters: { type: Object, default: () => ({}) },
  emptyText: { type: String, default: '暂无数据，请通过"新增"录入真实业务数据' },
})
const emit = defineEmits(['loaded'])

const rows = ref([])
const loading = ref(false)
const visible = ref(false)
const keyword = ref('')
const form = reactive({})
const loadError = ref(false)
const displayRows = computed(() => keyword.value.trim() ? rows.value.filter((row) =>
  Object.values(row).some((value) => String(value ?? '').toLowerCase().includes(keyword.value.trim().toLowerCase()))) : rows.value)

async function load() {
  loading.value = true
  try {
    rows.value = await props.api.list(Object.keys(props.filters).length ? props.filters : undefined)
    loadError.value = false
    emit('loaded', rows.value)
  } catch {
    loadError.value = true
    rows.value = []
  } finally {
    loading.value = false
  }
}

function openForm(row) {
  Object.keys(form).forEach((k) => delete form[k])
  Object.assign(form, row || {})
  visible.value = true
}

async function submit() {
  const result = prepareCrudPayload(form, props.fields)
  if (result.error) return ElMessage.warning(result.error)
  try {
    if (form.id) await props.api.update(form.id, result.data)
    else await props.api.create(result.data)
    ElMessage.success('保存成功')
    visible.value = false
    await load()
  } catch { /* 统一提示 */ }
}

async function onDelete(row) {
  await ElMessageBox.confirm(`确认删除「${row.name || row.code || row.title || row.id}」？`,
    '二次确认', { type: 'warning' }).then(async () => {
    await props.api.remove(row.id)
    ElMessage.success('已删除')
    load()
  }).catch(() => {})
}

onMounted(load)
watch(() => props.filters, load, { deep: true })
defineExpose({ load })
</script>
