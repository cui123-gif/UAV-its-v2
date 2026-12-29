<template>
  <div class="business-page">
    <header class="business-hero">
      <div><h1>{{ reviewer ? '复核记录' : '巡检提交记录' }}</h1>
        <p>查看每次交接的范围、提交时间及复核进度。零病害记录也须人工核实。</p></div>
      <el-button :loading="loading" @click="load">刷新</el-button>
    </header>
    <section class="business-panel">
      <el-alert v-if="loadError" :title="loadError" type="error" show-icon :closable="false" />
      <el-table v-else :data="rows" v-loading="loading">
        <el-table-column type="expand">
          <template #default="{ row }">
            <div style="padding:16px">
              <p v-if="row.note">补充说明：{{ row.note }}</p>
              <el-table v-if="row.results?.length" :data="row.results">
                <el-table-column prop="id" label="检测编号" width="110" />
                <el-table-column label="状态"><template #default="{row:d}">{{ status(d) }}</template></el-table-column>
                <el-table-column prop="return_reason" label="退回原因" />
              </el-table>
              <p v-else>本范围 AI 未检出病害。请检查证据后再确认。</p>
              <el-button v-for="id in row.evidence_refs?.video_ids || []" :key="id" link @click="viewVideo(id)">查看视频证据 #{{ id }}</el-button>
              <div><el-image v-for="image in row.images || []" :key="image.id" :src="image.url" :preview-src-list="[image.url]" style="width:180px;margin:5px" /></div>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="id" label="批次编号" width="110" />
        <el-table-column label="提交范围"><template #default="{row}">{{ ({ task:'巡检任务', video:'视频', image:'影像', selected:'选中结果' })[row.scope] }} {{ row.scope_id || '' }}</template></el-table-column>
        <el-table-column prop="submitted_at" label="提交时间" min-width="180" />
        <el-table-column prop="submitted_by" label="提交人员 ID" width="120" />
        <el-table-column label="病害数" width="90"><template #default="{row}">{{ row.detection_ids.length }}</template></el-table-column>
        <el-table-column label="流转进度"><template #default="{row}">{{ batchStatus(row) }}</template></el-table-column>
        <el-table-column v-if="reviewer" label="操作" width="160"><template #default="{row}">
          <el-button v-if="!row.detection_ids.length && !row.empty_reviewed_at" type="primary" link :loading="working === row.id" @click="confirmEmpty(row)">确认无病害</el-button>
          <el-button v-if="row.results?.some(d => !d.superseded && d.review_status === 'pending' && d.submission_status === 'submitted')" link @click="$router.push('/review')">进入复核</el-button>
        </template></el-table-column>
      </el-table>
      <el-pagination v-if="!loadError && total > 20" v-model:current-page="page" :page-size="20" :total="total" layout="prev,pager,next" @current-change="load" />
    </section>
    <section v-if="reviewer" class="business-panel" style="margin-top:16px">
      <div class="business-panel__heading"><h2>人工复核操作记录</h2></div>
      <el-alert v-if="historyError" :title="historyError" type="error" show-icon :closable="false" />
      <el-table v-else :data="history">
        <el-table-column prop="detection_id" label="检测编号" />
        <el-table-column label="操作"><template #default="{row}">{{ ({confirm:'确认',modify:'修正',return:'退回',reject:'驳回',false_positive:'误报'})[row.action] || row.action }}</template></el-table-column>
        <el-table-column prop="comment" label="审核意见" min-width="180" />
        <el-table-column prop="reviewer_id" label="复核人员 ID" />
        <el-table-column prop="created_at" label="复核时间" min-width="160" />
      </el-table>
      <el-pagination v-if="!historyError && historyTotal > 20" v-model:current-page="historyPage" :page-size="20" :total="historyTotal" layout="prev,pager,next" @current-change="loadHistory" />
    </section>
    <el-dialog v-model="videoOpen" title="视频检测证据" @closed="releaseVideo">
      <video v-if="videoUrl" :src="videoUrl" controls style="width:100%" />
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { reviewsApi, videoInspectionsApi } from '@/api/business'
import { formatRequestError } from '@/api/request'
import { useAuthStore } from '@/stores/auth'
import { normalizeListResponse } from '@/utils/pagination'
const auth = useAuthStore()
const reviewer = computed(() => auth.role === 'reviewer')
const rows = ref([]), total = ref(0), page = ref(1), loading = ref(false), working = ref(null)
const videoUrl = ref(''), videoOpen = ref(false)
const history = ref([]), historyTotal = ref(0), historyPage = ref(1)
const loadError = ref(''), historyError = ref('')
async function loadHistory() {
  if (!reviewer.value) return
  historyError.value = ''
  try {
    const result = normalizeListResponse(await reviewsApi.list({page: historyPage.value, page_size:20}))
    history.value = result.items; historyTotal.value = result.total
  } catch (err) { historyError.value = formatRequestError(err) }
}
async function load() {
  if (loading.value) return
  loading.value = true
  loadError.value = ''
  try { const r = normalizeListResponse(await reviewsApi.submissions({page:page.value,page_size:20})); rows.value=r.items; total.value=r.total }
  catch (err) { loadError.value = formatRequestError(err) }
  try { await loadHistory() } finally { loading.value=false }
}
function status(d) {
  if(d.superseded) return '已重新提交'
  if(d.submission_status === 'returned') return '待补充巡检'
  return ({pending:'待复核',confirmed:'已确认',modified:'已修正',rejected:'已驳回',false_positive:'误报'})[d.review_status] || d.review_status
}
function batchStatus(row) {
  if(!row.detection_ids.length) return row.empty_reviewed_at ? '无病害已核实' : '无病害待核实'
  const pending = row.results.filter(d=>!d.superseded && d.review_status==='pending' && d.submission_status==='submitted').length
  const returned = row.results.filter(d=>!d.superseded && d.submission_status==='returned').length
  return pending || returned ? `${pending} 待复核 / ${returned} 待补充` : '已处理'
}
async function confirmEmpty(row) {
  if(working.value) return
  try { await ElMessageBox.confirm('请确认已经查看对应证据，且未发现需要处置的病害。','确认无病害') } catch { return }
  working.value=row.id
  try { await reviewsApi.confirmEmpty(row.id); ElMessage.success('无病害结论已确认'); await load() } finally { working.value=null }
}
function releaseVideo(){ if(videoUrl.value) URL.revokeObjectURL(videoUrl.value); videoUrl.value='' }
async function viewVideo(id){ const blob=await videoInspectionsApi.annotatedVideo(id); releaseVideo(); videoUrl.value=URL.createObjectURL(blob); videoOpen.value=true }
onMounted(load)
onBeforeUnmount(releaseVideo)
</script>
