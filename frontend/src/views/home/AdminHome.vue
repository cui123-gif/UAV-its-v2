<template>
  <main class="system-workspace" v-loading="loading">
    <section class="system-overview-hero">
      <div class="system-overview-hero__copy">
        <div class="system-kicker">CONTROL CENTER <span>/ 系统治理</span></div>
        <h1>管理员工作台</h1>
        <p>集中管理账号权限、AI 模型、运行参数与操作留痕。先处理异常，再核对配置和审计记录。</p>
        <div class="system-overview-hero__actions">
          <el-button type="primary" :icon="User" @click="router.push('/system/users')">管理账号</el-button>
          <el-button :icon="Refresh" :loading="loading" @click="load">刷新数据</el-button>
        </div>
      </div>
      <div class="system-overview-hero__status">
        <span class="system-overview-hero__pulse" :class="{ 'is-warning': issueCount > 0 }" />
        <small>当前治理状态</small>
        <strong>{{ issueCount ? `${issueCount} 项需关注` : '运行平稳' }}</strong>
        <span>来自待办与系统统计</span>
      </div>
    </section>

    <el-alert v-if="error" class="system-load-error" type="error" :closable="false" :title="error">
      <template #default><el-button link type="primary" @click="load">重试</el-button></template>
    </el-alert>

    <section class="system-metric-grid" aria-label="系统概况">
      <article v-for="(card, index) in cards" :key="card.label" class="system-metric" :class="`system-metric--${card.type || 'default'}`">
        <div class="system-metric__top"><span>{{ String(index + 1).padStart(2, '0') }} / {{ card.label }}</span><i /></div>
        <strong>{{ card.value }}</strong>
        <small>{{ card.hint }}</small>
      </article>
    </section>

    <div class="system-overview-grid">
      <section class="system-surface">
        <div class="system-surface__heading"><div><span class="system-kicker">PRIORITY / 待处理</span><h2>关注事项</h2><p>按账号、审计与推理服务状态排查</p></div><span class="system-count">{{ issues.length }} 项</span></div>
        <div v-if="issues.length" class="system-issue-list">
          <button v-for="item in issues" :key="item.type" class="system-issue" @click="router.push(item.link)">
            <span class="system-issue__icon">!</span>
            <span><strong>{{ item.title }}</strong><small>{{ item.hint || '进入对应模块查看详情' }}</small></span>
            <b>{{ item.count }}</b><span class="system-arrow">↗</span>
          </button>
        </div>
        <div v-else class="system-clear"><span>✓</span><strong>暂无待处理事项</strong><p>账号状态、失败操作和 AI 模型状态暂无异常提示</p></div>
      </section>

      <section class="system-surface">
        <div class="system-surface__heading"><div><span class="system-kicker">ACCESS / 权限结构</span><h2>角色分布</h2><p>按系统登记账号统计</p></div><el-button link type="primary" @click="router.push('/system/users')">用户管理 ↗</el-button></div>
        <div v-if="roles.length" class="system-role-list">
          <div v-for="(item, index) in roles" :key="item.role" class="system-role-row">
            <span class="system-role-row__name"><i :style="{ background: roleColors[index % roleColors.length] }" />{{ item.role }}</span>
            <span class="system-role-row__track"><i :style="{ width: `${Math.max(4, (item.count / roleTotal) * 100)}%`, background: roleColors[index % roleColors.length] }" /></span>
            <strong>{{ item.count }}</strong>
          </div>
        </div>
        <div v-else class="system-clear system-clear--compact">暂无角色统计</div>
      </section>
    </div>

    <section class="system-surface">
      <div class="system-surface__heading"><div><span class="system-kicker">MODULES / 管理入口</span><h2>系统管理</h2><p>按配置、发布和追溯的顺序完成日常治理</p></div></div>
      <div class="system-module-grid">
        <button v-for="module in modules" :key="module.path" class="system-module" @click="router.push(module.path)">
          <span class="system-module__icon"><el-icon><component :is="module.icon" /></el-icon></span>
          <span><strong>{{ module.title }}</strong><small>{{ module.description }}</small></span>
          <span class="system-arrow">↗</span>
        </button>
      </div>
    </section>
  </main>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Cpu, Document, Refresh, Setting, User } from '@element-plus/icons-vue'
import { dashboardApi } from '@/api/business'

const router = useRouter()
const loading = ref(false)
const error = ref('')
const cards = ref([])
const issues = ref([])
const roles = ref([])
const issueCount = computed(() => issues.value.length)
const roleTotal = computed(() => Math.max(1, roles.value.reduce((sum, row) => sum + Number(row.count || 0), 0)))
const roleColors = ['#58dcef', '#56b6ff', '#9a86f6', '#f1be70', '#68d8a9']
const modules = [
  { title: '用户与权限', description: '账号状态、角色分配与密码重置', path: '/system/users', icon: User },
  { title: '模型版本', description: '运行指纹、版本登记与发布确认', path: '/system/models', icon: Cpu },
  { title: '运行参数', description: '查看生效来源并调整阈值', path: '/system/params', icon: Setting },
  { title: '审计日志', description: '追溯操作、失败事件与权限拒绝', path: '/system/logs', icon: Document },
]

async function load() {
  loading.value = true
  error.value = ''
  const [statsResult, todosResult] = await Promise.allSettled([dashboardApi.stats(), dashboardApi.todos()])
  if (statsResult.status === 'fulfilled') {
    cards.value = statsResult.value.cards || []
    roles.value = statsResult.value.tables?.find((table) => table.title === '角色分布')?.rows || []
  } else error.value = '系统统计加载失败，请重试'
  if (todosResult.status === 'fulfilled') issues.value = todosResult.value.items || todosResult.value || []
  else error.value = error.value || '关注事项加载失败，请重试'
  loading.value = false
}
onMounted(load)
</script>
