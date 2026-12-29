<template>
  <main class="login-screen">
    <section class="login-visual">
      <img :src="aerialImage" alt="无人机俯拍森林盘山公路" />
      <div class="login-visual__overlay" /><div class="login-visual__grid" />
      <div class="login-brand"><div class="login-brand__mark">U</div><div><b>UAV-ITS</b><small>无人机交通设施智能巡检平台</small></div></div>
      <div class="login-hero">
        <span>INTELLIGENT AERIAL INSPECTION</span>
        <h1>从空中发现风险<br/><em>让每一次巡检可追溯</em></h1>
        <p>融合无人机影像、AI 智能识别、人工复核、风险评估与养护闭环的交通设施巡检平台</p>
        <div class="hero-features"><span>01 航线规划</span><span>02 智能检测</span><span>03 风险研判</span><span>04 闭环处置</span></div>
      </div>
      <div class="login-visual__scan" aria-hidden="true" />
      <div class="flight-readout"><strong>场景演示 · 非实时飞控数据</strong><span>ALT <b>86 M</b></span><span>SPD <b>12.4 M/S</b></span><span>GPS <b>RTK FIX</b></span><span>LINK <b>98%</b></span></div>
    </section>
    <section class="login-console"><div class="login-console__inner">
      <header><span>ENTERPRISE SECURE ACCESS</span><h2>企业安全接入</h2><p>选择岗位账号后输入独立密码，支持多终端并行会话</p></header>
      <div class="role-login-grid" aria-label="企业角色账号选择">
        <article v-for="role in ROLE_PRESENTATIONS" :key="role.key" class="role-login-card" :style="{ '--role-accent': role.accent }">
          <span class="role-login-card__icon"><el-icon><component :is="role.icon" /></el-icon></span>
          <span><b>{{ role.name }}</b><small>{{ role.username }} · {{ role.short }}</small></span>
          <button class="role-login-card__use" type="button" @click="onSelectRole(role)">使用此账号</button>
          <em>{{ role.desc }}</em>
          <button v-if="auth.demoLoginEnabled" class="role-login-card__demo" type="button"
                  :disabled="!!demoLoading" @click="onDemoLogin(role)">
            <i v-if="demoLoading === role.key" class="role-spinner" />
            <span v-else>一键演示 →</span>
          </button>
        </article>
      </div>
      <div v-if="!auth.demoLoginEnabled" class="demo-disabled"><el-icon><Lock /></el-icon><span>生产安全模式：请使用岗位账号和独立密码登录</span></div>
      <div class="login-divider"><span>正式账号登录</span></div>
      <el-form ref="formRef" :model="form" :rules="rules" size="large" @keyup.enter="onLogin">
        <el-form-item prop="username"><el-input v-model="form.username" placeholder="用户名" :prefix-icon="User" /></el-form-item>
        <el-form-item prop="password"><el-input ref="passwordRef" v-model="form.password" type="password" show-password placeholder="密码" :prefix-icon="Lock" /></el-form-item>
        <el-button class="login-submit" :loading="loading" @click="onLogin">安全登录 <span>→</span></el-button>
      </el-form>
      <footer><span><i /> API 服务安全连接</span><b>UAV-ITS v2.0</b></footer>
    </div></section>
  </main>
</template>

<script setup>
import { nextTick, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Lock, User } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { ROLE_PRESENTATIONS } from '@/config/roles'
import aerialImage from '@/assets/images/uav-road-aerial.jpg'
const router = useRouter(); const auth = useAuthStore(); const formRef = ref(); const passwordRef = ref(); const loading = ref(false); const demoLoading = ref('')
const form = reactive({ username: '', password: '' })
const rules = { username: [{ required: true, message: '请输入用户名', trigger: 'blur' }], password: [{ required: true, message: '请输入密码', trigger: 'blur' }] }
async function enter(user) { ElMessage.success(`欢迎，${user.real_name || user.username}`); await router.replace('/home') }
async function onSelectRole(role) { form.username = role.username; form.password = ''; await nextTick(); passwordRef.value?.focus?.() }
async function onDemoLogin(role) { demoLoading.value = role.key; try { await enter(await auth.demoLogin(role.key)) } finally { demoLoading.value = '' } }
async function onLogin() { await formRef.value.validate(async (ok) => { if (!ok) return; loading.value = true; try { await enter(await auth.login(form.username, form.password)) } finally { loading.value = false } }) }
onMounted(async () => { if (auth.isLogin) return router.replace('/home'); await auth.loadCapabilities() })
</script>
