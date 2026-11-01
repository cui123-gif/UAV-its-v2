<template>
  <div class="login-page">
    <div class="login-box">
      <div class="brand">
        <div class="mark">UAV</div>
        <div>
          <h1>无人机巡检交通设施巡检系统</h1>
          <p>UAV Inspection System for Traffic Facilities · v2.0</p>
        </div>
      </div>

      <el-form :model="form" :rules="rules" ref="formRef" size="large" @keyup.enter="onLogin">
        <el-form-item prop="username">
          <el-input v-model="form.username" placeholder="用户名" :prefix-icon="User" />
        </el-form-item>
        <el-form-item prop="password">
          <el-input v-model="form.password" type="password" show-password
                    placeholder="密码" :prefix-icon="Lock" />
        </el-form-item>
        <el-button type="primary" style="width:100%" :loading="loading" @click="onLogin">
          登录系统
        </el-button>
      </el-form>

      <div class="tip">
        <el-alert type="info" :closable="false" show-icon
                  title="真实账号登录：初始管理员 admin / Admin@uav123，首次登录强制修改密码。不同角色登录后进入各自专属工作台。" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const formRef = ref()
const loading = ref(false)
const form = reactive({ username: '', password: '' })
const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

onMounted(() => {
  if (auth.isLogin) router.replace('/home')
})

async function onLogin() {
  await formRef.value.validate(async (ok) => {
    if (!ok) return
    loading.value = true
    try {
      const user = await auth.login(form.username, form.password)
      ElMessage.success(`欢迎，${user.real_name || user.username}`)
      if (user.must_change_password) {
        ElMessage.warning('首次登录，请尽快修改密码')
        router.replace('/home')
      } else {
        router.replace('/home')
      }
    } catch (e) {
      /* 错误提示由 request 拦截器统一处理 */
    } finally {
      loading.value = false
    }
  })
}
</script>

<style scoped>
.login-page {
  height: 100%;
  display: grid;
  place-items: center;
  background: radial-gradient(ellipse at 50% 0%, #1d4e7d 0%, #0d1c2e 60%, #08131f 100%);
}
.login-box {
  width: 420px;
  background: #fff;
  border-radius: 12px;
  padding: 30px 30px 24px;
  box-shadow: 0 18px 50px rgba(0, 0, 0, .35);
}
.brand { display: flex; gap: 12px; align-items: center; margin-bottom: 22px; }
.mark {
  width: 44px; height: 44px; border-radius: 10px; color: #fff; font-weight: 700;
  display: grid; place-items: center; font-size: 13px;
  background: linear-gradient(135deg, #1a73e8, #21c1e8);
}
.brand h1 { font-size: 16px; margin: 0; }
.brand p { font-size: 11px; color: #93a0af; margin: 4px 0 0; }
.tip { margin-top: 16px; }
</style>
