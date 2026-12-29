<template>
  <div class="layout" :class="{
    'layout--collapsed': collapsed && !isViewerScreen, 'layout--mobile-open': mobileOpen,
    'layout--viewer-screen': isViewerScreen, 'layout--viewer-nav-open': viewerNavOpen,
  }">
    <button v-if="mobileOpen" class="mobile-mask" aria-label="关闭导航" @click="mobileOpen = false" />
    <aside class="aside">
      <div class="logo">
        <div class="mark">UAV</div>
        <div>巡检系统<small>UAV-ITS v2.0</small></div>
      </div>
      <el-menu class="menu" :default-active="activePath" :collapse="collapsed && !mobileOpen" background-color="#12233d"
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
        <div class="header-leading">
          <button class="shell-icon" :aria-label="navButtonLabel" :title="navButtonLabel"
            :aria-expanded="isViewerScreen ? viewerNavOpen || mobileOpen : undefined" @click="toggleMenu">
            <el-icon><component :is="isViewerScreen && !viewerNavOpen && !mobileOpen ? Expand : Fold" /></el-icon>
            <span v-if="isViewerScreen" class="viewer-nav-label">目录</span>
          </button>
          <div class="header-context"><span>{{ roleTitle }}</span><el-breadcrumb separator="/"><el-breadcrumb-item to="/home">工作台</el-breadcrumb-item><el-breadcrumb-item v-if="currentTitle !== homeTitle">{{ currentTitle }}</el-breadcrumb-item></el-breadcrumb></div>
        </div>
        <el-input v-model="search" class="shell-search" placeholder="搜索菜单与功能" clearable @focus="searchOpen = true" />
        <div v-if="searchOpen" class="shell-search-results">
          <button v-for="item in searchResults" :key="item.path" @click="goTo(item.path)">{{ item.title }} <span>↗</span></button>
          <p v-if="!searchResults.length">没有可访问的功能</p>
          <button class="shell-search-close" @click="searchOpen = false">关闭搜索</button>
        </div>
        <div class="user-box">
          <button class="ai-header-button" aria-label="打开小路 AI 助手" @click="openAssistant"><span class="ai-status-dot" :class="{ online: aiConfigured }" />小路 AI <small>{{ aiConfigured ? '已配置' : '未配置' }}</small></button>
          <el-badge :value="todoCount" :hidden="!todoCount" :max="99">
            <el-button :icon="Bell" circle size="small" @click="loadTodos(true)" title="我的待办" />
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

      <nav v-if="!isViewerScreen" class="shell-tabs" aria-label="访问页签">
        <button v-for="tab in tabs" :key="tab.path" :class="{ active: route.path === tab.path }" @click="goTo(tab.path)">{{ tab.title }}<span v-if="tab.path !== '/home'" aria-label="关闭页签" @click.stop="closeTab(tab.path)">×</span></button>
      </nav>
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
import { computed, h, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown, Bell, Expand, Fold, Key, SwitchButton, User } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { menuOfRole } from '@/menu'
import request from '@/api/request'
import { authApi } from '@/api'
import AiAssistant from '@/components/assistant/AiAssistant.vue'
import { aiApi } from '@/api/business'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const ROLE_COLOR = {
  admin: '#7a5af8', operator: '#1a73e8', reviewer: '#0ea5a5',
  decision: '#d98a1f', viewer: '#9099a8',
}
const HOME_TITLE = {
  admin: '系统管理视角', operator: '巡检作业视角', reviewer: '结果复核视角',
  decision: '养护决策视角', viewer: '动态查看视角',
}

const menus = computed(() => menuOfRole(auth.role))
const isViewerScreen = computed(() => route.name === 'screen' && auth.role === 'viewer')
const roleColor = computed(() => ROLE_COLOR[auth.role] || '#1a73e8')
const roleTitle = computed(() => HOME_TITLE[auth.role] || '工作台')
const mustChange = computed(() => auth.user?.must_change_password === true)
const activePath = computed(() => route.path)
const todoCount = ref(0)
const pwdVisible = ref(false)
const pwd = ref({ old: '', next: '' })
const collapsed = ref(false)
const mobileOpen = ref(false)
const viewerNavOpen = ref(false)
const navButtonLabel = computed(() => {
  if (!isViewerScreen.value) return '切换导航'
  return viewerNavOpen.value || mobileOpen.value ? '隐藏目录' : '显示目录'
})
const search = ref('')
const searchOpen = ref(false)
const aiConfigured = ref(false)
const tabs = ref([])
const flatMenus = computed(() => menus.value.flatMap((item) => item.children || [item]))
const homeTitle = computed(() => flatMenus.value.find((item) => item.path === '/home')?.title || '专属工作台')
const currentTitle = computed(() => flatMenus.value.find((item) => route.path === item.path || route.path.startsWith(`${item.path}/`))?.title || route.meta.title || '工作台')
const searchResults = computed(() => flatMenus.value.filter((item) => !search.value || item.title.includes(search.value.trim())).slice(0, 8))
function goTo(path) { searchOpen.value = false; mobileOpen.value = false; router.push(path) }
function toggleMenu() {
  if (window.innerWidth <= 760) mobileOpen.value = !mobileOpen.value
  else if (isViewerScreen.value) viewerNavOpen.value = !viewerNavOpen.value
  else collapsed.value = !collapsed.value
}
function openAssistant() { window.dispatchEvent(new CustomEvent('uavits:assistant-open')) }
function closeTab(path) {
  tabs.value = tabs.value.filter((tab) => tab.path !== path)
  if (route.path === path) router.push(tabs.value.at(-1)?.path || '/home')
}
watch(() => route.path, (path) => {
  const title = flatMenus.value.find((item) => path === item.path || path.startsWith(`${item.path}/`))?.title || '详情'
  if (!tabs.value.some((tab) => tab.path === path)) tabs.value.push({ path, title })
  mobileOpen.value = false
  viewerNavOpen.value = false
}, { immediate: true })

async function loadTodos(show = false) {
  try {
    const data = await request.get('/dashboard/todos')
    // Urgent reviews are already included in review_pending.
    todoCount.value = (data.items || []).reduce((sum, item) =>
      item.type === 'review_urgent' ? sum : sum + (item.count || 1), 0)
    if (!show) return
    if (todoCount.value) {
      const links = (data.items || []).map(item => h('button', {
        type: 'button',
        style: 'display:block;width:100%;text-align:left;padding:10px;cursor:pointer;color:#1677c8;background:transparent;border:0',
        onClick: () => {
          ElMessageBox.close()
          if (route.path === item.link) window.dispatchEvent(new Event('refresh-worklist'))
          else router.push(item.link)
        },
      }, `${item.title}（${item.count || 1}） →`))
      ElMessageBox.alert(h('div', links), '我的待办').catch(() => {})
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
  aiApi.status().then((state) => { aiConfigured.value = state.llm?.configured === true }).catch(() => {})
  if (mustChange.value) pwdVisible.value = true
  refreshTodos()
  if (['operator', 'reviewer', 'decision'].includes(auth.role)) {
    timer = setInterval(refreshTodos, 15000)
    window.addEventListener('focus', refreshTodos)
  }
})
let timer
function refreshTodos() {
  if (!document.hidden && !mustChange.value && auth.user) loadTodos()
}
onUnmounted(() => {
  clearInterval(timer)
  window.removeEventListener('focus', refreshTodos)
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
.layout--viewer-screen .content { padding: 0; overflow: hidden; }
.layout--viewer-screen .header { height: 48px; padding-inline: 16px; }
.layout--viewer-screen .header-context { display: none; }
.layout--viewer-screen .shell-icon { display: flex; gap: 6px; width: auto; height: 29px; padding-inline: 7px; }
.layout--viewer-screen .ai-header-button { padding-block: 5px; }
.viewer-nav-label { color: #a8c3dc; font-size: 12px; }
@media (min-width: 761px) {
  .layout--viewer-screen:not(.layout--viewer-nav-open) .aside { display: none; }
}
@media (max-width: 760px) {
  .layout--viewer-screen:not(.layout--mobile-open) .aside { visibility: hidden; }
  .layout--viewer-screen .shell-search { display: none; }
  .viewer-nav-label { display: none; }
}
</style>
