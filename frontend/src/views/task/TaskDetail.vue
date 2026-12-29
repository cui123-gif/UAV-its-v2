<template>
  <div class="task-detail">
    <div v-if="loading" class="detail-loading">
      <el-skeleton :rows="8" animated />
    </div>
    <div v-else-if="loadError" class="detail-error">
      <el-result icon="error" title="任务加载失败" sub-title="请检查网络或任务是否存在">
        <template #extra>
          <el-button type="primary" @click="load">重新加载</el-button>
          <el-button @click="router.push('/tasks')">返回列表</el-button>
        </template>
      </el-result>
    </div>
    <template v-else-if="task">
    <el-page-header @back="router.push('/tasks')" style="margin-bottom:14px">
      <template #content>
        <span style="font-weight:650">{{ task.name }}</span>
        <el-tag style="margin-left:10px">{{ task.code }}</el-tag>
      </template>
    </el-page-header>

    <el-descriptions :column="3" border size="small" style="margin-bottom:14px">
      <el-descriptions-item label="状态">
        <el-tag :type="statusType(task.status)" size="small">{{ taskStatusLabel(task.status) }}</el-tag>
      </el-descriptions-item>
      <el-descriptions-item label="进度">{{ task.progress_percent || 0 }}%</el-descriptions-item>
      <el-descriptions-item label="断点航点">
        {{ task.checkpoint_waypoint ?? '无（未中断）' }}
      </el-descriptions-item>
      <el-descriptions-item label="开始时间">{{ task.started_at || '-' }}</el-descriptions-item>
      <el-descriptions-item label="结束时间">{{ task.ended_at || '-' }}</el-descriptions-item>
      <el-descriptions-item label="影像数">{{ task.image_count || 0 }}</el-descriptions-item>
      <el-descriptions-item label="执行设备">{{ task.device?.name || '-' }}</el-descriptions-item>
      <el-descriptions-item label="操作人员">{{ task.operator_name || '-' }}</el-descriptions-item>
      <el-descriptions-item label="巡检周期">
        <el-tag v-if="task.stats?.cycle_status" data-testid="task-loop"
                :type="task.stats?.closed_loop ? 'success' : 'warning'" size="small">
          {{ cycleLabel(task.stats.cycle_status) }}
        </el-tag>
        <span v-else>待核实</span>
      </el-descriptions-item>
      <el-descriptions-item label="异常原因">{{ task.abort_reason || '-' }}</el-descriptions-item>
      <el-descriptions-item label="取消原因">{{ task.cancel_reason || '-' }}</el-descriptions-item>
      <el-descriptions-item label="说明" :span="3">{{ task.description || '-' }}</el-descriptions-item>
    </el-descriptions>

    <section class="stat-row" data-testid="task-stats">
      <span>影像 <b>{{ stat('image_count') }}</b></span>
      <span>检测目标 <b>{{ stat('detection_count') }}</b></span>
      <span>待复核 <b>{{ stat('pending_review') }}</b></span>
      <span>已确认 <b>{{ stat('confirmed') }}</b></span>
      <span>评估 <b>{{ stat('assessment_count') }}</b></span>
      <span>工单 <b>{{ stat('order_count') }}</b></span>
      <span>未闭环工单 <b>{{ stat('open_order_count') }}</b></span>
      <span class="stat-levels">等级分布
        <b v-for="l in [1, 2, 3, 4]" :key="l" :style="{ color: LEVEL_COLOR[l] }">{{ LEVEL_LABEL[l] }} {{ levelStat(l) }}</b>
      </span>
    </section>

    <div class="link-grid">
      <section class="link-card" data-testid="route-card">
        <header><span>关联航线</span><em v-if="!task.route">未关联</em></header>
        <dl v-if="task.route">
          <div><dt>名称</dt><dd>{{ task.route.name || task.route.code || '-' }}</dd></div>
          <div><dt>航点数</dt><dd>{{ task.route.waypoint_count ?? '-' }}</dd></div>
          <div><dt>里程</dt><dd>{{ task.route.distance_km ?? '-' }} km</dd></div>
          <div><dt>预计时长</dt><dd>{{ task.route.est_duration_min ?? '-' }} 分钟</dd></div>
          <div><dt>巡航高度</dt><dd>{{ task.route.altitude_m ?? '-' }} m</dd></div>
          <div><dt>巡航速度</dt><dd>{{ task.route.speed_ms ?? '-' }} m/s</dd></div>
        </dl>
        <p v-else class="muted">任务未绑定航线，无法回溯飞行轨迹与视频分段。</p>
        <footer>
          <el-button size="small" data-testid="map-route" :disabled="!task.route" @click="gotoRoute">在地图上查看</el-button>
          <el-button size="small" data-testid="edit-route" @click="router.push('/routes')">编辑航线</el-button>
        </footer>
      </section>

      <section class="link-card" data-testid="road-card">
        <header><span>关联路段</span><em v-if="!task.road">未关联</em></header>
        <dl v-if="task.road">
          <div><dt>名称</dt><dd>{{ task.road.name || task.road.code || '-' }}</dd></div>
          <div><dt>编号</dt><dd>{{ task.road.code || '-' }}</dd></div>
          <div><dt>等级</dt><dd>{{ task.road.road_class || '-' }}</dd></div>
          <div><dt>起点桩号</dt><dd>{{ task.road.start_stake || '-' }}</dd></div>
          <div><dt>终点桩号</dt><dd>{{ task.road.end_stake || '-' }}</dd></div>
          <div><dt>长度</dt><dd>{{ task.road.length_km ?? '-' }} km</dd></div>
          <div><dt>行政区</dt><dd>{{ task.road.region || '-' }}</dd></div>
        </dl>
        <p v-else class="muted">任务未绑定路段。</p>
        <footer>
          <el-button size="small" @click="router.push('/roads')">查看路段台账</el-button>
        </footer>
      </section>
    </div>

    <section class="link-card" data-testid="video-jobs">
      <header>
        <span>视频检测任务（{{ task.video_jobs?.length ?? '-' }}）</span>
        <el-button v-if="auth.can('video:write')" size="small" data-testid="video-upload"
                   @click="router.push(`/video-inspections?task_id=${task.id}`)">上传视频</el-button>
      </header>
      <el-table :data="task.video_jobs || []" size="small" border @row-click="gotoVideoJob">
        <el-table-column label="文件" min-width="170">
          <template #default="{ row }">{{ row.filename }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">{{ statusLabel(row.status) }}</template>
        </el-table-column>
        <el-table-column label="进度" width="90">
          <template #default="{ row }">{{ row.progress_percent ?? '-' }}%</template>
        </el-table-column>
        <el-table-column label="采样帧" width="80">
          <template #default="{ row }">{{ row.sampled_frames ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="阳性帧" width="80">
          <template #default="{ row }">{{ row.positive_frames ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="病害" width="80">
          <template #default="{ row }">{{ row.detection_count ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="带框视频" width="90">
          <template #default="{ row }">{{ row.has_annotated_video ? '已生成' : '无' }}</template>
        </el-table-column>
        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">{{ row.created_at || '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="110" fixed="right">
          <template #default="{ row }">
            <el-button v-if="auth.can('video:write')" link type="primary" data-testid="job-open" @click.stop="gotoVideoJob(row)">查看结果</el-button>
          </template>
        </el-table-column>
        <template #empty><div class="muted" style="padding:14px 0">该任务暂无视频检测任务</div></template>
      </el-table>
    </section>

    <el-card shadow="never">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span style="font-weight:650">任务影像（{{ task.images?.length || 0 }}）</span>
          <div>
            <el-button v-if="auth.can('image:write')" :icon="Upload" data-testid="image-upload"
                       @click="router.push('/images')">上传影像</el-button>
            <el-button v-if="auth.can('review:submit')" type="primary" :loading="publishing" @click="publishTask">提交本次巡检复核</el-button>
            <el-button v-if="auth.can('detect:trigger')" type="primary" :icon="Aim"
                       :loading="detecting" @click="onDetect">批量检测</el-button>
          </div>
        </div>
      </template>
      <el-table :data="task.images || []" size="small">
        <el-table-column prop="filename" label="文件名" />
        <el-table-column prop="format" label="格式" width="80" />
        <el-table-column prop="size_bytes" label="大小" width="100"
                         :formatter="(r) => (r.size_bytes / 1024).toFixed(0) + ' KB'" />
        <el-table-column prop="shoot_time" label="拍摄时间" width="160" />
        <el-table-column prop="detect_status" label="检测状态" width="110" />
        <el-table-column label="病害记录" width="120">
          <template #default="{ row }">
            <el-button v-if="auth.role !== 'reviewer'" link type="primary" @click="router.push(`/detections?task_id=${task.id}`)">查看</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <div class="muted" style="padding:14px 0">
            该任务暂无影像
            <el-button v-if="auth.can('image:write')" link type="primary" style="margin-left:8px"
                       @click="router.push('/images')">去上传</el-button>
          </div>
        </template>
      </el-table>
    </el-card>
    </template>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Aim, Upload } from '@element-plus/icons-vue'
import { detectionsApi, tasksApi, reviewsApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const task = ref(null)
const detecting = ref(false)
const publishing = ref(false)
async function publishTask() {
  if(publishing.value) return
  publishing.value = true
  try {
    const result = await reviewsApi.submitResults({scope:'task', scope_id:task.value.id})
    ElMessage.success(result.already_submitted ? '本次结果已提交' : '巡检成果已提交复核')
    await load()
  } finally { publishing.value = false }
}
const loading = ref(false)
const loadError = ref(false)

const LEVEL_COLOR = { 1: '#409eff', 2: '#e6a23c', 3: '#ff7a45', 4: '#f56c6c' }
const LEVEL_LABEL = { 1: 'Ⅰ级', 2: 'Ⅱ级', 3: 'Ⅲ级', 4: 'Ⅳ级' }
const VIDEO_STATUS = { queued: '排队中', processing: 'AI 检测中', retrying: '重新排队', completed: '已完成', failed: '检测失败' }
const TASK_STATUS = { pending: '待执行', running: '执行中', paused: '暂停(断点)', completed: '已完成', aborted: '异常终止', cancelled: '已取消' }
const TASK_STATUS_TYPE = { pending: 'info', running: 'primary', paused: 'warning', completed: 'success', aborted: 'danger', cancelled: 'info' }

const stat = (key) => (task.value?.stats?.[key] ?? '-')
const levelStat = (level) => (task.value?.stats?.level_counts?.[String(level)] ?? '-')
const statusLabel = (status) => VIDEO_STATUS[status] || status || '-'
const taskStatusLabel = (status) => TASK_STATUS[status] || status || '-'
const cycleLabel = (status) => ({ inspection: '巡检未完成', review: '待最终复核', handoff: '待养护清单', repair: '修复未闭环', closed: '周期已闭环' })[status] || '待核实'
const statusType = (status) => TASK_STATUS_TYPE[status] || 'info'

async function load() {
  loading.value = true
  loadError.value = false
  try {
    task.value = await tasksApi.get(route.params.id)
  } catch {
    loadError.value = true
    task.value = null
  } finally {
    loading.value = false
  }
}

function gotoRoute() { if (task.value?.route?.id) router.push(`/routes?selected=${task.value.route.id}`) }
function gotoVideoJob(row) {
  if (!auth.can('video:write')) return
  const jobId = typeof row === 'object' ? row.id : row
  router.push(`/video-inspections?task_id=${task.value.id}${jobId ? `&job_id=${jobId}` : ''}`)
}

async function onDetect() {
  detecting.value = true
  try {
    const res = await detectionsApi.detectTask(task.value.id)
    if (res.failed) ElMessage.warning(`完成 ${res.success} 张，失败 ${res.failed} 张`)
    else ElMessage.success(`检测完成：${res.success} 张影像，检出 ${res.detections} 个目标`)
    load()
  } catch { /* 503 等由拦截器提示 */ } finally { detecting.value = false }
}

onMounted(load)
defineExpose({ load, task, gotoVideoJob })
</script>

<style scoped>
.task-detail{color:#dceefa}
.stat-row{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;padding:11px 14px;margin-bottom:14px;border:1px solid rgba(46,156,213,.2);border-radius:9px;background:linear-gradient(120deg,rgba(9,39,65,.72),rgba(5,18,32,.6));font-size:10px;color:#7d9db1}
.stat-row b{display:inline-block;margin-left:5px;color:#29d9ff;font-size:14px;font-weight:650}
.stat-levels{margin-left:auto;display:flex;gap:12px;align-items:center}
.stat-levels b{font-size:11px}
.link-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin-bottom:14px}
.link-card{padding:13px 15px;margin-bottom:14px;border:1px solid rgba(46,145,195,.22);border-radius:10px;background:rgba(8,26,45,.74)}
.link-card header{display:flex;justify-content:space-between;align-items:center;font-size:11px;color:#9fc5d9;padding-bottom:9px;border-bottom:1px solid #17364e}
.link-card header em{color:#2bd6ff;font-style:normal;font-size:10px}
.link-card dl{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 14px;margin:11px 0 0}
.link-card dl div{display:flex;justify-content:space-between;gap:8px;font-size:10px}
.link-card dt{color:#6f92a8}
.link-card dd{margin:0;color:#d3ecf8;text-align:right}
.link-card p{margin:11px 0 0;font-size:10px}
.link-card footer{display:flex;gap:9px;margin-top:12px}
.muted{color:#628198;font-size:11px}
@media(max-width:1100px){.link-grid{grid-template-columns:1fr}}
</style>
