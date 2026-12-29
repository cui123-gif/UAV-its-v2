<template>
  <main class="system-page">
    <SystemPageHeader index="01" title="用户与权限" description="维护五类岗位账号与访问身份。停用账号将立即吊销会话，角色变更会影响其可访问功能。" :badge="`已登记 ${total} 人`">
      <template #actions><el-button type="primary" :icon="Plus" @click="openForm()">新增用户</el-button></template>
    </SystemPageHeader>
  <div class="page-card">
    <div class="toolbar">
      <el-input v-model="keyword" clearable placeholder="搜索用户名或姓名" style="width:220px" @change="reloadFirstPage" />
      <el-select v-model="role" clearable placeholder="角色筛选" style="width:150px" @change="reloadFirstPage">
        <el-option v-for="r in roles" :key="r.code" :label="r.name" :value="r.code" />
      </el-select>
      <el-select v-model="status" clearable placeholder="账号状态" style="width:130px" @change="reloadFirstPage">
        <el-option label="正常" value="active" /><el-option label="已停用" value="disabled" />
      </el-select>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
      <span class="muted">仅系统管理员可管理用户；停用账号会立即吊销其会话</span>
    </div>

    <el-table :data="rows" v-loading="loading" size="small" border>
      <el-table-column prop="username" label="用户名" width="130" />
      <el-table-column prop="real_name" label="姓名" width="110" />
      <el-table-column label="角色" width="140">
        <template #default="{ row }">
          <el-tag :type="row.role === 'admin' ? 'danger' : 'primary'">
            {{ roleName(row.role) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="org" label="单位" width="150" />
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-switch v-model="row.status" active-value="active" inactive-value="disabled"
                     @change="(v) => onStatus(row, v)" />
        </template>
      </el-table-column>
      <el-table-column prop="last_login_at" label="最近登录" width="160" />
      <el-table-column label="操作" width="190" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openForm(row)">编辑</el-button>
          <el-button link @click="onReset(row)">重置密码</el-button>
          <el-button link type="danger" @click="onDelete(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty><div class="muted" style="padding:16px 0">暂无用户</div></template>
    </el-table>
    <div class="list-pager">
      <span class="muted">共 {{ total }} 个用户</span>
      <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="total"
                     :page-sizes="PAGE_SIZE_OPTIONS" layout="sizes, prev, pager, next"
                     @current-change="load" @size-change="reloadFirstPage" />
    </div>

    <el-dialog v-model="visible" :title="form.id ? '编辑用户' : '新增用户'" width="460px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="用户名" required>
          <el-input v-model="form.username" :disabled="!!form.id" />
        </el-form-item>
        <el-form-item label="密码" v-if="!form.id" required>
          <el-input v-model="form.password" type="password" show-password placeholder="至少8位，含字母与数字" />
        </el-form-item>
        <el-form-item label="姓名"><el-input v-model="form.real_name" /></el-form-item>
        <el-form-item label="角色" required>
          <el-select v-model="form.role" style="width:100%">
            <el-option v-for="r in roles" :key="r.code" :label="`${r.name}｜${r.desc}`" :value="r.code" />
          </el-select>
        </el-form-item>
        <el-form-item label="单位"><el-input v-model="form.org" /></el-form-item>
        <el-form-item label="手机号"><el-input v-model="form.phone" /></el-form-item>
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
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { usersApi } from '@/api'
import { metaApi } from '@/api'
import { DEFAULT_PAGE_SIZE, PAGE_SIZE_OPTIONS, normalizeListResponse } from '@/utils/pagination'
import SystemPageHeader from '@/components/system/SystemPageHeader.vue'

const rows = ref([])
const roles = ref([])
const role = ref('')
const keyword = ref('')
const status = ref('')
const total = ref(0)
const page = ref(1)
const pageSize = ref(DEFAULT_PAGE_SIZE)
const loading = ref(false)
const visible = ref(false)
const form = reactive({ id: null, username: '', password: '', real_name: '', role: 'operator', org: '', phone: '' })

const roleName = (r) => (roles.value.find((x) => x.code === r) || {}).name || r

async function load() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize.value }
    if (role.value) params.role = role.value
    if (keyword.value.trim()) params.keyword = keyword.value.trim()
    if (status.value) params.status = status.value
    const result = normalizeListResponse(await usersApi.list(params))
    rows.value = result.items
    total.value = result.total
    if (result.paginated && result.pages > 0 && page.value > result.pages) {
      page.value = result.pages
      loading.value = false
      return load()
    }
  } finally { loading.value = false }
}

function reloadFirstPage() {
  page.value = 1
  load()
}

function openForm(row) {
  Object.keys(form).forEach((k) => delete form[k])
  Object.assign(form, { role: 'operator' }, row || {})
  form.password = ''
  visible.value = true
}

async function submit() {
  if (!form.username) return ElMessage.warning('请填写用户名')
  if (!form.id && (!form.password || form.password.length < 8)) return ElMessage.warning('密码至少 8 位')
  if (form.id) await usersApi.update(form.id, { real_name: form.real_name, role: form.role, org: form.org, phone: form.phone })
  else await usersApi.create(form)
  ElMessage.success('已保存')
  visible.value = false
  load()
}

async function onStatus(row, v) {
  await usersApi.update(row.id, { status: v })
  ElMessage.success(v === 'disabled' ? '账号已停用并吊销会话' : '账号已启用')
  load()
}

async function onReset(row) {
  const { value } = await ElMessageBox.prompt(`为 ${row.username} 设置新密码（≥8位，含字母数字）`,
    '重置密码', { inputPattern: /^(?=.*[A-Za-z])(?=.*\d).{8,}$/, inputErrorMessage: '至少8位且含字母与数字' }
  ).catch(() => ({ value: null }))
  if (!value) return
  await usersApi.resetPassword(row.id, value)
  ElMessage.success('密码已重置，用户下次登录需修改密码')
}

async function onDelete(row) {
  await ElMessageBox.confirm(`确认删除用户「${row.username}」？该操作不可恢复`, '二次确认', { type: 'warning' })
    .then(async () => { await usersApi.remove(row.id); ElMessage.success('已删除'); load() })
    .catch(() => {})
}

onMounted(async () => { roles.value = await metaApi.roles(); load() })
</script>

<style scoped>
.list-pager { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; }
</style>
