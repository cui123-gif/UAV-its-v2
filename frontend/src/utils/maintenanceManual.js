export const MANUAL_SECTIONS = [
  ['summary', '问题与处置目标'],
  ['preparation', '现场复查与准备'],
  ['repair_plan', '候选处置路线及步骤'],
  ['safety', '安全风险及审核要求'],
  ['acceptance', '质量验收与复查'],
  ['records', '处置记录及证据要求'],
  ['limitations', '待核实事项'],
]
export const MANUAL_STATUS = {
  missing: '待编制', draft: '待人工审阅', pending: '已递交 / 待审批',
  approved: '已审批', dispatched: '已派发', processing: '修护中',
  done: '已完工 / 待验收', closed: '已验收闭环', rejected: '已退回',
}
export function downloadManual(manual) {
  const data = manual.detection || {}
  const location = manual.location || manual.snapshot?.location || { road_name: data.road_name, task_name: data.task_name, gps_lat: data.image?.gps_lat, gps_lng: data.image?.gps_lng }
  const state = MANUAL_STATUS[manual.status] || manual.status || '已递交'
  const text = ['# 养护处置手册', '',
    `手册 #${manual.id} · 病害 #${manual.detection_id} · ${state}`,
    `病害：${data.cls_name || manual.snapshot?.cls || '-'}；复核等级：${manual.snapshot?.level ?? '-'}`,
    `病害发生路段：${location.road_name || '未记录 · 待核实'}；编号：${location.road_code || '未记录'}；区域：${location.region || '未记录'}`,
    `巡检任务：${location.task_code || ''} ${location.task_name || '未记录'}`,
    `路段起止桩号（非病害桩号）：${location.start_stake || '未记录'} ～ ${location.end_stake || '未记录'}`,
    `影像采集坐标（纬度、经度）：${location.gps_lat ?? '未记录'}, ${location.gps_lng ?? '未记录'}；航点：${location.waypoint_index ?? '未记录'}`,
    '影像采集位置不等于病害精确位置，须现场核验。',
    ...(!manual.location || location.verification_required ? ['定位记录不完整或为历史手册，须补充核实。'] : []),
    `模型：${manual.model || '-'}；版本：${manual.revision}`,
    `工单：${manual.order_code || '未递交'}`,
    '',
    manual.disclaimer || 'AI 生成建议仅供方案编制参考，须经现场核验和专业人员审核后执行。',
    ...MANUAL_SECTIONS.flatMap(([key,label]) => ['', `## ${label}`, manual.content?.[key] || '未填写']),
  ].join('\n')
  const url = URL.createObjectURL(new Blob([text], {type:'text/markdown;charset=utf-8'}))
  const link = document.createElement('a')
  link.href = url; link.download = `maintenance-manual-${manual.id}.md`; link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
