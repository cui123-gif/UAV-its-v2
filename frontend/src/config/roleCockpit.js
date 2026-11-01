import { Aim, Cpu, DataAnalysis, Document, MapLocation, Monitor, Position, Tickets, Upload, User } from '@element-plus/icons-vue'

export const ROLE_COCKPIT = {
  admin: { eyebrow: 'SYSTEM GOVERNANCE', title: '系统运行与安全态势', icon: Cpu,
    actions: [{ label: '用户管理', path: '/system/users', icon: User }, { label: '模型版本', path: '/system/models', icon: Cpu }, { label: '审计日志', path: '/system/logs', icon: Monitor }] },
  operator: { eyebrow: 'UAV MISSION CONTROL', title: '无人机巡检作业中心', icon: Position,
    actions: [{ label: '任务调度', path: '/tasks', icon: Position }, { label: '上传影像', path: '/images', icon: Upload }, { label: '航线管理', path: '/routes', icon: MapLocation }] },
  reviewer: { eyebrow: 'AI REVIEW WORKSPACE', title: '智能识别复核中心', icon: Aim,
    actions: [{ label: '进入复核', path: '/review', icon: Aim }, { label: '检测结果', path: '/detections', icon: Monitor }] },
  decision: { eyebrow: 'MAINTENANCE DECISION', title: '风险评估与养护决策', icon: DataAnalysis,
    actions: [{ label: '工单审批', path: '/orders', icon: Tickets }, { label: '危害评估', path: '/assessments', icon: DataAnalysis }, { label: '巡检报告', path: '/report', icon: Document }] },
  viewer: { eyebrow: 'INSPECTION OVERVIEW', title: '交通设施巡检态势', icon: Monitor,
    actions: [{ label: 'GIS 地图', path: '/map', icon: MapLocation }, { label: '巡检报告', path: '/report', icon: Document }] },
}
