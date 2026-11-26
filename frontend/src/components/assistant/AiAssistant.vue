<template>
  <div class="ai-assistant">
    <div class="ai-pet" :class="{ 'ai-pet--drag': dragging }" role="button" tabindex="0"
         aria-label="打开小路 AI 助手" :style="{ left: pos.x + 'px', top: pos.y + 'px' }"
         @pointerdown.prevent="onPointerDown" @keydown.enter.prevent="toggle" @keydown.space.prevent="toggle">
      <svg class="ai-pet__body" viewBox="0 0 120 120" aria-hidden="true">
        <defs>
          <linearGradient id="pet-head" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stop-color="#1a6f9c" />
            <stop offset="0.55" stop-color="#0d4a72" />
            <stop offset="1" stop-color="#082f4d" />
          </linearGradient>
          <linearGradient id="pet-face" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color="#06263c" />
            <stop offset="1" stop-color="#04182a" />
          </linearGradient>
        </defs>

        <ellipse class="ai-pet__shadow" cx="60" cy="108" rx="24" ry="4.4" />

        <line class="ai-pet__antenna" x1="60" y1="20" x2="60" y2="9" />
        <circle class="ai-pet__signal" cx="60" cy="7.4" r="4.6" />

        <rect class="ai-pet__head" x="17" y="19" width="86" height="76" rx="27" />
        <circle class="ai-pet__ear" cx="19" cy="53" r="6.4" />
        <circle class="ai-pet__ear" cx="101" cy="53" r="6.4" />

        <rect class="ai-pet__face" x="25" y="30" width="70" height="54" rx="21" />

        <g transform="translate(45 55)">
          <g class="ai-pet__eye">
            <ellipse class="ai-pet__eyeball" rx="11.6" ry="12.4" />
            <g class="ai-pet__pupils" :transform="`translate(${pupil.x} ${pupil.y})`">
              <circle class="ai-pet__pupil" r="5.8" />
              <circle class="ai-pet__glint" cx="-2.1" cy="-2.2" r="1.9" />
            </g>
          </g>
        </g>
        <g transform="translate(75 55)">
          <g class="ai-pet__eye">
            <ellipse class="ai-pet__eyeball" rx="11.6" ry="12.4" />
            <g class="ai-pet__pupils" :transform="`translate(${pupil.x} ${pupil.y})`">
              <circle class="ai-pet__pupil" r="5.8" />
              <circle class="ai-pet__glint" cx="-2.1" cy="-2.2" r="1.9" />
            </g>
          </g>
        </g>

        <ellipse class="ai-pet__blush" cx="34" cy="73" rx="6.2" ry="3.6" />
        <ellipse class="ai-pet__blush" cx="86" cy="73" rx="6.2" ry="3.6" />
        <path class="ai-pet__mouth" d="M53 76 q7 6.5 14 0" />

        <rect class="ai-pet__foot" x="39" y="96" width="15" height="9" rx="4.5" />
        <rect class="ai-pet__foot" x="66" y="96" width="15" height="9" rx="4.5" />
      </svg>
      <span class="ai-pet__label">小路</span>
    </div>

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
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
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

// ---- 桌宠：拖动、位置记忆、眼睛跟随 ----
const PET_SIZE = 108
const PET_STORAGE = 'uavits_ai_pet_pos'
const pos = reactive({ x: 0, y: 0 })
const pupil = ref({ x: 0, y: 0 })
const dragging = ref(false)
let dragMoved = false
let startX = 0, startY = 0, originX = 0, originY = 0
let pupilRaf = 0
let pupilEvent = null

function clampPos(x, y) {
  const maxX = Math.max(0, window.innerWidth - PET_SIZE)
  const maxY = Math.max(0, window.innerHeight - PET_SIZE)
  return {
    x: Math.min(Math.max(0, x), maxX),
    y: Math.min(Math.max(0, y), maxY),
  }
}
function loadPos() {
  const fallback = clampPos(window.innerWidth - PET_SIZE - 26, window.innerHeight - PET_SIZE - 30)
  try {
    const saved = JSON.parse(localStorage.getItem(PET_STORAGE) || 'null')
    if (saved && Number.isFinite(saved.x) && Number.isFinite(saved.y)) {
      const next = clampPos(saved.x, saved.y)
      pos.x = next.x; pos.y = next.y
      return
    }
  } catch { /* 忽略损坏的本地缓存 */ }
  pos.x = fallback.x; pos.y = fallback.y
}
function onPointerDown(event) {
  if (event.button !== undefined && event.button !== 0) return
  dragging.value = true
  dragMoved = false
  startX = event.clientX; startY = event.clientY
  originX = pos.x; originY = pos.y
  window.addEventListener('pointermove', onPointerMove)
  window.addEventListener('pointerup', onPointerUp)
}
function onPointerMove(event) {
  if (!dragging.value) return
  const dx = event.clientX - startX
  const dy = event.clientY - startY
  if (!dragMoved && Math.hypot(dx, dy) < 5) return
  dragMoved = true
  const next = clampPos(originX + dx, originY + dy)
  pos.x = next.x; pos.y = next.y
}
function onPointerUp() {
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  const wasClick = dragging.value && !dragMoved
  if (dragMoved) localStorage.setItem(PET_STORAGE, JSON.stringify({ x: pos.x, y: pos.y }))
  dragging.value = false
  if (wasClick) toggle()
}
function updatePupil() {
  pupilRaf = 0
  if (!pupilEvent) return
  const dx = pupilEvent.clientX - (pos.x + PET_SIZE / 2)
  const dy = pupilEvent.clientY - (pos.y + PET_SIZE * 0.46)
  const distance = Math.hypot(dx, dy)
  const reach = Math.min(3.4, distance / 45)
  pupil.value = distance > 1
    ? { x: Number(((dx / distance) * reach).toFixed(2)), y: Number(((dy / distance) * reach).toFixed(2)) }
    : { x: 0, y: 0 }
}
function onMouseMove(event) {
  pupilEvent = event
  if (!pupilRaf) pupilRaf = requestAnimationFrame(updatePupil)
}
function onResize() {
  const next = clampPos(pos.x, pos.y)
  pos.x = next.x; pos.y = next.y
}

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
onMounted(() => {
  loadPos()
  window.addEventListener('uavits:assistant-open', openFromEvent)
  window.addEventListener('mousemove', onMouseMove, { passive: true })
  window.addEventListener('resize', onResize)
})
onBeforeUnmount(() => {
  window.removeEventListener('uavits:assistant-open', openFromEvent)
  window.removeEventListener('mousemove', onMouseMove)
  window.removeEventListener('resize', onResize)
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  if (pupilRaf) cancelAnimationFrame(pupilRaf)
})
</script>
