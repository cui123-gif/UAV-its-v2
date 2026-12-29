<template>
  <div class="business-page">
    <header class="business-hero">
      <div><h1>养护处置手册</h1><p>以人工复核确认的病害为依据，生成、审阅和递交可追溯的养护处置方案。</p></div>
      <el-button :loading="loading" @click="load">刷新列表</el-button>
    </header>
    <section class="business-panel">
      <div class="toolbar">
        <el-select v-model="taskId" filterable clearable placeholder="全部巡检任务" style="width:250px" @change="reset">
          <el-option v-for="task in tasks" :key="task.id" :value="task.id" :label="task.code + ' · ' + task.name" />
        </el-select>
        <el-tag v-if="detectionId" closable @close="clearDetection">病害 #{{ detectionId }}</el-tag>
        <span v-if="!loadError" class="muted">共 {{ total }} 条已确认病害</span>
      </div>
      <el-alert v-if="loadError" :title="loadError" type="error" show-icon :closable="false" />
      <el-table v-else :data="rows" v-loading="loading">
        <el-table-column prop="id" label="病害编号" width="100" />
        <el-table-column prop="cls_name" label="病害类型" min-width="140" />
        <el-table-column prop="level" label="复核等级" width="100" />
        <el-table-column prop="task_name" label="巡检任务" min-width="180" />
        <el-table-column prop="road_name" label="路段" min-width="160" />
        <el-table-column label="处置方案" min-width="160">
          <template #default="{row}"><el-tag :type="row.manual_status === 'closed' ? 'success' : row.manual_status === 'rejected' ? 'danger' : 'info'">
            {{ row.manual_stale ? '结果变化 · 待重新编制' : MANUAL_STATUS[row.manual_status] || row.manual_status }}
          </el-tag></template>
        </el-table-column>
        <el-table-column label="操作" width="230">
          <template #default="{row}">
            <el-button v-if="row.manual_status === 'missing' || row.manual_status === 'rejected' || row.manual_stale"
              type="primary" link :loading="generating === row.id" :disabled="generating !== null" @click="generate(row)">
              {{ row.manual_status === 'missing' ? 'AI 生成手册' : '重新编制' }}
            </el-button>
            <el-button v-if="row.manual_id" link @click="open(row.manual_id)">查看 / 审阅</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination v-if="!loadError && total > 20" v-model:current-page="page" :page-size="20" :total="total" layout="prev,pager,next" @current-change="load" />
    </section>
    <el-dialog v-model="visible" title="养护处置手册" width="min(900px,96vw)" :close-on-click-modal="!busy">
      <ManualDocument v-if="current" :manual="current" :content="content" :editable="!current.order_id && !busy" @edit="edit" />
      <template #footer>
        <el-checkbox v-if="current && !current.order_id" v-model="confirmed" :disabled="busy">我已核对复核结果、审阅手册，并知悉需专业审核</el-checkbox>
        <el-button v-if="current" @click="download">下载手册</el-button>
        <el-button v-if="current && !current.order_id" :loading="busy" @click="save">保存草稿</el-button>
        <el-button v-if="current && !current.order_id" type="primary" :loading="busy" :disabled="!confirmed" @click="submit">保存并递交养护人员</el-button>
        <el-button @click="visible = false" :disabled="busy">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>
<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { maintenanceApi, tasksApi } from '@/api/business'
import { formatRequestError } from '@/api/request'
import { normalizeListResponse } from '@/utils/pagination'
import { MANUAL_STATUS, downloadManual } from '@/utils/maintenanceManual'
import ManualDocument from '@/components/ManualDocument.vue'
const route=useRoute(), router=useRouter()
const taskId=ref(null), detectionId=ref(Number(route.query.detection_id)||null), tasks=ref([])
const rows=ref([]), page=ref(1), total=ref(0), loading=ref(false), generating=ref(null)
const loadError=ref('')
const current=ref(null), content=ref({}), visible=ref(false), busy=ref(false), confirmed=ref(false)
let requestVersion=0
async function load(){
  const version=++requestVersion
  loading.value=true
  loadError.value=''
  try{
    const r=normalizeListResponse(await maintenanceApi.candidates({task_id:taskId.value||undefined,detection_id:detectionId.value||undefined,page:page.value,page_size:20}))
    if(version===requestVersion){rows.value=r.items;total.value=r.total}
  } catch(err) {if(version===requestVersion) loadError.value=formatRequestError(err)}
  finally {if(version===requestVersion) loading.value=false}
}
function reset(){page.value=1;return load()}
function clearDetection(){detectionId.value=null;router.replace({query:{}});reset()}
async function open(id){
  const result=await maintenanceApi.get(id)
  current.value=result;content.value={...result.content};confirmed.value=false;visible.value=true
}
async function generate(row){
  if(generating.value!==null) return
  generating.value=row.id
  try{const result=await maintenanceApi.generate({detection_id:row.id});await open(result.id);await load()}finally{generating.value=null}
}
function edit(key,value){content.value[key]=value;confirmed.value=false}
async function persist(){
  const updated=await maintenanceApi.save(current.value.id,{revision:current.value.revision,content:content.value})
  current.value={...current.value,...updated}
}
async function save(){
  if(busy.value)return
  busy.value=true
  try{await persist();ElMessage.success('草稿已保存')}finally{busy.value=false}
}
async function submit(){
  if(busy.value||!confirmed.value)return
  busy.value=true
  try{
    await persist()
    const result=await maintenanceApi.submit(current.value.id,{revision:current.value.revision,confirmed:true})
    await open(result.id);ElMessage.success('已递交至养护工单，等待专业人员审批');await load()
  }finally{busy.value=false}
}
function download(){downloadManual({...current.value,content:content.value})}
onMounted(()=>{load();tasksApi.list().then(r=>{tasks.value=normalizeListResponse(r).items}).catch(()=>{})})
</script>
