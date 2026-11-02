<template>
  <div class="ai-assistant">
    <button type="button" class="ai-assistant__fab" aria-label="打开小路 AI 助手" @click="toggle">
      <span class="ai-assistant__glyph">路</span><i /><small>AI</small>
    </button>

    <section v-if="open" class="ai-assistant__panel" aria-label="小路 AI 助手面板">
      <header>
        <div class="ai-assistant__brand"><span>路</span><div><b>小路</b><small>企业智能巡检助手</small></div></div>
        <div class="ai-assistant__actions">
          <button type="button" aria-label="清空对话" @click="clear">⌫</button>
          <button type="button" aria-label="最小化小路" @click="open = false">—</button>
          <button type="button" aria-label="关闭小路" @click="open = false">×</button>
        </div>
      </header>

      <div class="ai-assistant__status">
        <span :class="{ online: configured }"><i />{{ statusText }}</span>
        <span :class="{ online: statusInfo?.vision?.status === 'online' }"><i />{{ visionText }}</span>
      </div>

      <div class="ai-assistant__messages" aria-live="polite">
        <div v-if="!history.length" class="ai-assistant__welcome">
          <b>你好，我是小路 👋</b>
          <p>我可以解读病害、梳理处置建议，并基于系统中的真实巡检任务生成研判报告。</p>
          <em>AI 输出仅供辅助决策，最终结论需人工复核。</em>
        </div>
        <article v-for="(message, index) in history" :key="message.ts + '-' + index"
                 class="ai-message" :class="`ai-message--${message.role}`">
          <span class="ai-message__avatar">{{ message.role === 'user' ? '我' : '路' }}</span>
          <div>
            <div v-if="message.role === 'assistant'" class="ai-message__content" v-html="markdown(message.content)" />
            <div v-else class="ai-message__content">{{ message.content }}</div>
            <div v-if="message.report" class="ai-message__report-actions">
              <button type="button" @click="copyReport(message.content)">复制报告</button>
              <button type="button" @click="downloadReport(message.content)">下载报告</button>
            </div>
          </div>
        </article>
        <div v-if="loading" class="ai-assistant__typing"><i /><i /><i /><span>小路正在分析真实业务数据</span></div>
        <div v-if="error" class="ai-assistant__error">{{ error }}</div>
      </div>

      <div class="ai-assistant__suggestions">
        <button type="button" @click="ask('解释系统中Ⅰ至Ⅳ级病害的区别和处置要求')">病害分级</button>
        <button type="button" @click="ask('如何安排当前病害的人工复核和处置优先级？')">处置建议</button>
        <button v-if="canReport" type="button" data-action="report" :disabled="!configured || !selectedTaskId || loading" @click="generateReport">生成真实任务报告</button>
      </div>

      <div v-if="canReport && tasks.length" class="ai-assistant__task">
        <label for="ai-task">报告任务</label>
        <select id="ai-task" v-model.number="selectedTaskId">
          <option v-for="task in tasks" :key="task.id" :value="task.id">{{ task.code }} · {{ task.name }}</option>
        </select>
      </div>

      <footer>
        <div class="ai-assistant__input">
          <textarea v-model="input" rows="2" maxlength="4000" :disabled="!configured || loading"
                    :placeholder="configured ? '向小路提问，Enter 发送，Shift+Enter 换行' : '企业大模型未配置，请联系系统管理员'"
                    @keydown.enter.exact.prevent="send" />
          <button type="button" aria-label="发送消息" :disabled="!configured || loading || !input.trim()" @click="send">➤</button>
        </div>
        <small>AI 生成内容仅供辅助决策 · 不在浏览器保存任何模型密钥</small>
      </footer>
    </section>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import DOMPurify from 'dompurify'
import { marked } from 'marked'
import { aiApi, tasksApi } from '@/api/business'
import { useAiHistory } from './useAiHistory'

const props = defineProps({
  userId: { type: [Number, String], required: true },
  canReport: { type: Boolean, default: false },
})
const open = ref(false)
const loading = ref(false)
const error = ref('')
const input = ref('')
const statusInfo = ref(null)
const tasks = ref([])
const selectedTaskId = ref(null)
const { history, add, clear } = useAiHistory(props.userId)

const configured = computed(() => statusInfo.value?.llm?.configured === true)
const statusText = computed(() => {
  if (!statusInfo.value) return '正在检查企业大模型'
  if (!configured.value) return '企业大模型未配置'
  return `${statusInfo.value.llm.model || '企业大模型'} 已连接`
})
const visionText = computed(() => statusInfo.value?.vision?.status === 'online' ? '视觉模型在线' : '视觉模型离线')

function markdown(content) {
  return DOMPurify.sanitize(marked.parse(content || '', { breaks: true }))
}
async function loadState() {
  error.value = ''
  try {
    statusInfo.value = await aiApi.status()
    if (props.canReport) {
      tasks.value = await tasksApi.list({})
      if (!selectedTaskId.value && tasks.value.length) selectedTaskId.value = tasks.value[0].id
    }
  } catch (exc) {
    error.value = exc.response?.data?.detail || 'AI 服务状态加载失败'
  }
}
async function toggle() {
  open.value = !open.value
  if (open.value) await loadState()
}
function ask(text) { input.value = text; send() }
async function send() {
  const content = input.value.trim()
  if (!content || !configured.value || loading.value) return
  add({ role: 'user', content })
  input.value = ''; loading.value = true; error.value = ''
  try {
    const messages = boundedMessages(history.value)
    const result = await aiApi.chat({ messages })
    add({ role: 'assistant', content: result.reply })
  } catch (exc) {
    error.value = exc.response?.data?.detail || '小路暂时无法响应，请稍后重试'
  } finally { loading.value = false }
}
function boundedMessages(source) {
  const selected = []
  let remaining = 12000
  for (let index = source.length - 1; index >= 0 && selected.length < 12 && remaining > 0; index -= 1) {
    const item = source[index]
    if (!['user', 'assistant'].includes(item.role)) continue
    const content = String(item.content || '').slice(0, Math.min(4000, remaining))
    if (!content) continue
    selected.unshift({ role: item.role, content })
    remaining -= content.length
  }
  return selected
}
async function generateReport() {
  if (!props.canReport || !selectedTaskId.value || loading.value) return
  add({ role: 'user', content: `为任务 #${selectedTaskId.value} 生成结构化巡检研判报告` })
  loading.value = true; error.value = ''
  try {
    const result = await aiApi.report({ task_id: selectedTaskId.value, instruction: '生成结构化巡检研判报告' })
    add({ role: 'assistant', content: result.reply, report: true })
  } catch (exc) {
    error.value = exc.response?.data?.detail || '报告生成失败，请稍后重试'
  } finally { loading.value = false }
}
function copyReport(content) { navigator.clipboard?.writeText(content) }
function downloadReport(content) {
  const url = URL.createObjectURL(new Blob([content], { type: 'text/markdown;charset=utf-8' }))
  const anchor = document.createElement('a')
  anchor.href = url; anchor.download = `无人机巡检研判报告-${Date.now()}.md`; anchor.click()
  URL.revokeObjectURL(url)
}
function openFromEvent() { open.value = true; loadState() }
onMounted(() => window.addEventListener('uavits:assistant-open', openFromEvent))
onBeforeUnmount(() => window.removeEventListener('uavits:assistant-open', openFromEvent))
</script>
