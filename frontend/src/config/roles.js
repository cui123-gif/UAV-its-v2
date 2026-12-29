import { Cpu, DataAnalysis, DocumentChecked, Search, View } from '@element-plus/icons-vue'

export const ROLE_PRESENTATIONS = [
  { key: 'admin', username: 'demo_admin01', name: '系统管理员', icon: Cpu, accent: '#8b7cff',
    short: '系统治理', desc: '用户权限、模型版本、参数配置与审计追踪' },
  { key: 'operator', username: 'operator01', name: '巡检操作员', icon: Search, accent: '#19d3ff',
    short: '巡检采集', desc: '建任务、管理航线设备、采集影像、检测并提交复核' },
  { key: 'reviewer', username: 'reviewer01', name: '复核人员', icon: DocumentChecked, accent: '#20e3b2',
    short: '结果复核', desc: '核定最终巡检结果，编制并递交养护处置清单' },
  { key: 'decision', username: 'decision01', name: '管养决策人员', icon: DataAnalysis, accent: '#ffb454',
    short: '修复闭环', desc: '接收复核结果与清单，审核派发修复、验收并关闭周期' },
  { key: 'viewer', username: 'viewer01', name: '数据可视化中心', icon: View, accent: '#7da7d9',
    short: '动态查看', desc: '动态查看、每日工作量、可视化大屏与校园卫星地图' },
]

export const rolePresentation = (key) => ROLE_PRESENTATIONS.find((item) => item.key === key)
