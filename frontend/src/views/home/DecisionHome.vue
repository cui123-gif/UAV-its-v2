<template>
  <div class="business-page decision-home">
    <header class="business-hero decision-hero">
      <div>
        <span class="business-hero__eyebrow">MAINTENANCE / DECISION WORKFLOW</span>
        <h1>养护决策与修复闭环</h1>
        <p>从复核人员接收最终巡检结果与养护清单，完成方案审核、修复派发、完工回填和验收关闭。</p>
      </div>
      <div class="decision-hero__actions">
        <el-button type="primary" @click="goOrders('pending')">处理待审核交接</el-button>
        <el-button @click="load">刷新</el-button>
      </div>
    </header>

    <section class="decision-flow" aria-label="养护决策流程">
      <div v-for="(step, index) in steps" :key="step.title" class="decision-flow__step">
        <span>{{ String(index + 1).padStart(2, '0') }} / {{ step.owner }}</span>
        <strong>{{ step.title }}</strong>
        <small>{{ step.detail }}</small>
      </div>
    </section>

    <div v-if="error" class="crud-error">养护队列加载失败 <el-button link type="primary" @click="load">重试</el-button></div>
    <section v-loading="loading" class="business-stats decision-stats">
      <button v-for="item in counters" :key="item.label" type="button" @click="goOrders(item.status)">
        <span>{{ item.label }}</span><strong>{{ error ? '—' : item.value }}</strong><small>{{ item.hint }} ↗</small>
      </button>
    </section>

    <section class="decision-columns">
      <div class="business-panel decision-queue">
        <div class="business-panel__heading"><div><h2>待接收的复核交接</h2><p>审核最终修正结果及养护清单，确认后派发修复</p></div></div>
        <div v-if="!error && queues.pending.length" class="decision-queue__list">
          <button v-for="item in queues.pending" :key="item.id" type="button" @click="openOrder(item)">
            <span class="decision-queue__meta">{{ item.code }} · {{ item.task_code || '未关联巡检任务' }}</span>
            <strong>{{ item.detection_cls_name || item.title }}</strong>
            <small>最终结果：{{ item.review_status === 'modified' ? '已修正' : '已确认' }} · 养护清单 #{{ item.manual_id || '待补充' }}</small>
          </button>
        </div>
        <div v-else-if="!loading && !error" class="decision-empty">暂无待审核交接</div>
        <el-button link type="primary" @click="goOrders('pending')">查看全部待审核工单 →</el-button>
      </div>

      <div class="business-panel decision-queue">
        <div class="business-panel__heading"><div><h2>修复与验收</h2><p>执行人员回填实际处置；验收通过后关闭工单及巡检周期</p></div></div>
        <div v-if="!error && activeRows.length" class="decision-queue__list">
          <button v-for="item in activeRows" :key="item.id" type="button" @click="openOrder(item)">
            <span class="decision-queue__meta">{{ item.code }} · {{ statusLabel(item.status) }}</span>
            <strong>{{ item.detection_cls_name || item.title }}</strong>
            <small>{{ item.assignee_name || '待指派' }} · {{ cycleLabel(item.cycle_status) }}</small>
          </button>
        </div>
        <div v-else-if="!loading && !error" class="decision-empty">暂无修复或待验收工单</div>
        <el-button link type="primary" @click="goOrders('done')">查看待验收工单 →</el-button>
      </div>
    </section>
    <p class="decision-note">周期闭环以该巡检任务全部有效病害完成复核、递交养护清单且对应工单全部验收关闭为准。</p>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ordersApi } from '@/api/business'
import { normalizeListResponse } from '@/utils/pagination'

const router = useRouter()
const loading = ref(false)
const error = ref(false)
const queues = reactive({ pending: [], approved: [], dispatched: [], processing: [], done: [], closed: [] })
const totals = reactive({ pending: 0, approved: 0, dispatched: 0, processing: 0, done: 0, closed: 0 })
const statuses = Object.keys(totals)
const steps = [
  { owner: '复核人员', title: '最终结果 + 养护清单', detail: '核定病害并递交交接材料' },
  { owner: '决策人员', title: '审核并派发', detail: '审阅修正结果、清单和现场条件' },
  { owner: '修复执行', title: '处置与完工回填', detail: '记录实际修复过程和结果' },
  { owner: '决策人员', title: '验收与关闭', detail: '不合格退回整改，合格关闭周期' },
]
const counters = computed(() => [
  { label: '待审核交接', value: totals.pending, status: 'pending', hint: '复核已递交' },
  { label: '修复进行中', value: totals.approved + totals.dispatched + totals.processing, status: '', hint: '待派发 / 已派发 / 处理中' },
  { label: '待验收关闭', value: totals.done, status: 'done', hint: '修复已回填' },
  { label: '已关闭工单', value: totals.closed, status: 'closed', hint: '查看周期闭环状态' },
])
const activeRows = computed(() => [...queues.done, ...queues.processing, ...queues.dispatched, ...queues.approved]
  .sort((a, b) => b.id - a.id).slice(0, 6))
const statusLabel = (status) => ({ approved: '待派发', dispatched: '已派发', processing: '修复中', done: '待验收' })[status] || status
const cycleLabel = (status) => ({ inspection: '巡检未完成', review: '待最终复核', handoff: '待清单交接', repair: '修复未闭环', closed: '周期已闭环' })[status] || '周期待核实'

async function load() {
  loading.value = true
  try {
    const results = await Promise.all(statuses.map((status) => ordersApi.list({ status, manual_only: true, page: 1, page_size: 6 })))
    statuses.forEach((status, index) => {
      const result = normalizeListResponse(results[index])
      queues[status] = result.items
      totals[status] = result.total
    })
    error.value = false
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}

function goOrders(status) { router.push({ path: '/orders', query: status ? { status } : {} }) }
function openOrder(item) { router.push({ path: '/orders', query: { detection_id: item.detection_id } }) }

onMounted(load)
</script>

<style scoped>
.decision-hero { min-height: 185px; background: radial-gradient(circle at 78% 20%, rgba(255, 174, 88, .18), transparent 38%), linear-gradient(125deg, #173047, #091c30 72%); }
.decision-hero__actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.decision-flow { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.decision-flow__step { position: relative; display: grid; gap: 7px; min-width: 0; padding: 17px; border: 1px solid #2d536b; border-radius: 8px; background: #0c283e; }
.decision-flow__step:not(:last-child)::after { content: '›'; position: absolute; right: -9px; top: 41%; z-index: 2; color: #ffbd7a; font-size: 22px; }
.decision-flow__step span { color: #ffbf83; font-size: 10px; letter-spacing: 1px; }
.decision-flow__step strong { color: #ecf7fb; font-size: 14px; }
.decision-flow__step small { color: #86a9bc; font-size: 11px; line-height: 1.5; }
.decision-stats { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.decision-stats button { min-height: 100px; padding: 15px 19px; border: 1px solid #2b536e; border-radius: 9px; background: linear-gradient(135deg, #102e46, #0a2035); text-align: left; cursor: pointer; }
.decision-stats button:hover, .decision-queue__list button:hover { border-color: #e6a766; }
.decision-stats span, .decision-stats small { display: block; color: #9dbdcf; font-size: 11px; }
.decision-stats strong { display: block; margin: 5px 0; color: #f9dfc5; font-size: 28px; }
.decision-columns { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.decision-queue { display: flex; flex-direction: column; gap: 11px; }
.decision-queue__list { display: grid; gap: 9px; }
.decision-queue__list button { display: grid; gap: 5px; width: 100%; padding: 11px 12px; border: 1px solid #2b536e; border-radius: 6px; background: #0b2a41; text-align: left; cursor: pointer; }
.decision-queue__list strong { color: #e8f7fd; font-size: 13px; }
.decision-queue__list small, .decision-queue__meta { color: #8eafc1; font-size: 11px; }
.decision-empty { padding: 25px 12px; color: #8eafc1; text-align: center; font-size: 12px; }
.decision-queue > .el-button { align-self: flex-start; margin-top: auto; }
.decision-note { margin: 0; color: #7f9eb2; font-size: 11px; line-height: 1.6; }
@media (max-width: 950px) { .decision-flow, .decision-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } .decision-columns { grid-template-columns: 1fr; } .decision-flow__step::after { display: none; } }
@media (max-width: 600px) { .decision-hero__actions { width: 100%; } .decision-flow, .decision-stats { grid-template-columns: 1fr; } }
</style>
