import { Cpu, DataAnalysis, DocumentChecked, Search, View } from '@element-plus/icons-vue'

export const ROLE_PRESENTATIONS = [
  { key: 'admin', username: 'demo_admin01', name: '系统管理员', icon: Cpu, accent: '#8b7cff',
    short: '系统治理', desc: '用户权限、模型版本、参数配置与审计追踪' },
  { key: 'operator', username: 'operator01', name: '巡检操作员', icon: Search, accent: '#19d3ff',
    short: '飞行作业', desc: '任务调度、航线设备、影像上传与 AI 检测' },
  { key: 'reviewer', username: 'reviewer01', name: '复核人员', icon: DocumentChecked, accent: '#20e3b2',
    short: '结果复核', desc: '确认、修正或驳回检测结果与危害等级' },
  { key: 'decision', username: 'decision01', name: '管养决策人员', icon: DataAnalysis, accent: '#ffb454',
    short: '处置决策', desc: '风险评估、工单审批、进度跟踪与报告导出' },
  { key: 'viewer', username: 'viewer01', name: '只读用户', icon: View, accent: '#7da7d9',
    short: '综合查看', desc: '查看全局看板、地图、检测与巡检报告' },
]

export const rolePresentation = (key) => ROLE_PRESENTATIONS.find((item) => item.key === key)
