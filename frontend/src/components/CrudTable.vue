<template>
  <div class="business-page">
    <header class="business-hero">
      <div><span class="business-hero__eyebrow">UAV-ITS / ASSET WORKSPACE</span><h1>{{ title }}</h1><p>{{ description }}</p></div>
      <div class="business-hero__count"><strong>{{ rows.length }}</strong><span>在册记录</span></div>
    </header>
    <div class="business-stats">
      <div><span>台账总量</span><strong>{{ rows.length }}</strong><small>来自实时业务数据</small></div>
      <div><span>当前显示</span><strong>{{ displayRows.length }}</strong><small>符合当前筛选条件</small></div>
      <div><span>工作状态</span><strong>{{ loadError ? '异常' : loading ? '同步中' : '已同步' }}</strong><small>{{ loadError ? '请重试加载' : '数据与服务器保持一致' }}</small></div>
    </div>
    <section class="business-panel">
    <div class="business-panel__heading"><div><h2>{{ title }}台账</h2><p>查看、筛选和维护{{ title }}信息</p></div></div>
    <div class="toolbar business-toolbar">
      <el-input v-model="keyword" placeholder="搜索编号、名称或其他字段" clearable class="business-search" />
      <slot name="filters" />
      <el-button v-if="canWrite" type="primary" :icon="Plus" @click="openForm()">新增{{ title }}</el-button>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>

    <div v-if="loadError" class="crud-error">数据加载失败 <el-button link type="primary" @click="load">重试</el-button></div>
    <el-table :data="displayRows" v-loading="loading" size="default" class="business-table">
      <el-table-column v-for="c in columns" :key="c.prop" :prop="c.prop" :label="c.label"
                       :width="c.width" :formatter="c.formatter" />
      <slot name="cols" />
      <el-table-column v-if="canWrite" label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openForm(row)">编辑</el-button>
          <el-button link type="danger" @click="onDelete(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty><div class="business-empty"><span>◇</span><b>{{ keyword ? '没有匹配的记录' : '暂无记录' }}</b><p>{{ keyword ? '请调整搜索条件后重试' : emptyText }}</p><el-button v-if="!keyword && canWrite" type="primary" plain @click="openForm()">新增{{ title }}</el-button></div></template>
    </el-table>
    <div class="business-panel__footer">显示 {{ displayRows.length }} 条记录 <span>数据仅来自当前系统</span></div>
    </section>

    <el-dialog v-model="visible" :title="`${form.id ? '编辑' : '新增'}${title}`" width="min(520px, 94vw)">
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
  title: { type: String, default: '业务数据' },
  description: { type: String, default: '统一管理真实业务记录，支持检索、维护与追踪。' },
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
