<template>
  <div class="layout">
    <aside class="aside">
      <div class="logo">
        <div class="mark">UAV</div>
        <div>巡检系统<small>UAV-ITS v2.0</small></div>
      </div>
      <el-menu class="menu" :default-active="activePath" background-color="#12233d"
               text-color="#c9d6e4" active-text-color="#79d4ff" router unique-opened>
        <template v-for="item in menus" :key="item.key">
          <el-sub-menu v-if="item.children" :index="item.key">
            <template #title>
              <el-icon><component :is="item.icon" /></el-icon><span>{{ item.title }}</span>
            </template>
            <el-menu-item v-for="c in item.children" :key="c.key" :index="c.path">
              <el-icon><component :is="c.icon" /></el-icon><span>{{ c.title }}</span>
            </el-menu-item>
          </el-sub-menu>
          <el-menu-item v-else :index="item.path">
            <el-icon><component :is="item.icon" /></el-icon><span>{{ item.title }}</span>
          </el-menu-item>
        </template>
      </el-menu>
    </aside>

    <div class="main">
      <header class="header">
        <div class="title">{{ roleTitle }} · {{ auth.roleName }}</div>
        <div class="user-box">
          <el-badge :value="todoCount" :hidden="!todoCount" :max="99">
            <el-button :icon="Bell" circle size="small" @click="loadTodos" title="我的待办" />
          </el-badge>
          <span class="role-badge" :style="{ background: roleColor }">{{ auth.roleName }}</span>
          <span>{{ auth.user?.real_name || auth.user?.username }}</span>
          <el-dropdown trigger="click" @command="onCommand">
            <span class="dropdown-link">
              <el-avatar :size="30" :style="{ background: roleColor }">
                {{ (auth.user?.real_name || auth.user?.username || 'U').slice(0, 1) }}
              </el-avatar>
              <el-icon><ArrowDown /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="profile">
                  <el-icon><User /></el-icon>个人资料（{{ auth.role }}）
                </el-dropdown-item>
                <el-dropdown-item command="password">
                  <el-icon><Key /></el-icon>修改密码
                </el-dropdown-item>
                <el-dropdown-item command="logout" divided>
                  <el-icon><SwitchButton /></el-icon>退出登录
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <div class="content"><router-view /></div>
    </div>

    <AiAssistant v-if="auth.isLogin && auth.user?.id" :user-id="auth.user.id" :can-report="auth.can('ai:report')" />

    <el-dialog v-model="pwdVisible" :title="mustChange ? '首次登录 · 必须修改密码' : '修改密码'" width="380px"
               :show-close="!mustChange" :close-on-click-modal="!mustChange"
               :close-on-press-escape="!mustChange" :before-close="beforePwdClose">
      <el-form :model="pwd" label-width="80px">
        <el-form-item label="原密码"><el-input v-model="pwd.old" type="password" show-password /></el-form-item>
        <el-form-item label="新密码"><el-input v-model="pwd.next" type="password" show-password /></el-form-item>
      </el-form>
      <template #footer>
        <el-button v-if="!mustChange" @click="pwdVisible = false">取消</el-button>
        <el-button v-else @click="onCommand('logout')">退出登录</el-button>
        <el-button type="primary" @click="submitPwd">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown, Bell, Key, SwitchButton, User } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { menuOfRole } from '@/menu'
import request from '@/api/request'
import { authApi } from '@/api'
import AiAssistant from '@/components/assistant/AiAssistant.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const ROLE_COLOR = {
  admin: '#7a5af8', operator: '#1a73e8', reviewer: '#0ea5a5',
  decision: '#d98a1f', viewer: '#9099a8',
}
const HOME_TITLE = {
  admin: '系统管理视角', operator: '巡检作业视角', reviewer: '结果复核视角',
  decision: '养护决策视角', viewer: '公开查看视角',
}

const menus = computed(() => menuOfRole(auth.role))
const roleColor = computed(() => ROLE_COLOR[auth.role] || '#1a73e8')
const roleTitle = computed(() => HOME_TITLE[auth.role] || '工作台')
const mustChange = computed(() => auth.user?.must_change_password === true)
const activePath = computed(() => route.path)
const todoCount = ref(0)
const pwdVisible = ref(false)
const pwd = ref({ old: '', next: '' })

async function loadTodos() {
  try {
    const data = await request.get('/dashboard/todos')
    todoCount.value = (data.items || []).reduce((s, i) => s + (i.count || 1), 0)
    if (todoCount.value) {
      const lines = (data.items || []).map((i) => `${i.title}：${i.count || 1}`).join('<br/>')
      ElMessageBox.alert(lines, '我的待办', { dangerouslyUseHTMLString: true, confirmButtonText: '知道了' }).catch(() => {})
    } else {
      ElMessage.success('当前没有待办事项')
    }
  } catch { /* 统一提示 */ }
}

function onCommand(cmd) {
  if (cmd === 'logout') {
    ElMessageBox.confirm('确认退出登录？', '提示', { type: 'warning' }).then(() => {
      auth.logout()
      router.replace('/login')
    }).catch(() => {})
  } else if (cmd === 'password') {
    pwdVisible.value = true
  } else if (cmd === 'profile') {
    ElMessageBox.alert(
      `用户名：${auth.user?.username}<br/>角色：${auth.roleName}（${auth.role}）<br/>权限点：${auth.perms.join('、') || '只读'}`,
      '个人资料', { dangerouslyUseHTMLString: true }
    ).catch(() => {})
  }
}

async function submitPwd() {
  if (!pwd.value.old || !pwd.value.next) return ElMessage.warning('请填写完整')
  if (pwd.value.next.length < 8) return ElMessage.warning('新密码至少 8 位且含字母数字')
  try {
    await authApi.changePassword({ old_password: pwd.value.old, new_password: pwd.value.next })
    await auth.loadMe()
    ElMessage.success('密码已修改')
    pwdVisible.value = false
    pwd.value = { old: '', next: '' }
  } catch { /* 统一提示 */ }
}

function beforePwdClose(done) {
  if (!mustChange.value) done()
}

onMounted(() => {
  if (mustChange.value) pwdVisible.value = true
  request.get('/dashboard/todos').then((d) => {
    todoCount.value = (d.items || []).reduce((s, i) => s + (i.count || 1), 0)
  }).catch(() => {})
})
</script>

<style scoped>
.mark {
  width: 30px; height: 30px; border-radius: 8px; font-size: 11px; color: #fff;
  display: grid; place-items: center; background: linear-gradient(135deg, #1a73e8, #21c1e8);
}
.logo small { display: block; font-size: 10px; color: #7f96ae; font-weight: 400; }
.dropdown-link { display: flex; align-items: center; gap: 6px; cursor: pointer; outline: none; }
.menu { border-right: none; }
</style>
