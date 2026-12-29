import { Aim, Cpu, DataAnalysis, Document, MapLocation, Monitor, Position, Tickets, Upload, User } from '@element-plus/icons-vue'

export const ROLE_COCKPIT = {
  admin: { eyebrow: 'SYSTEM GOVERNANCE', title: '系统运行与安全态势', icon: Cpu,
    actions: [{ label: '用户管理', path: '/system/users', icon: User }, { label: '模型版本', path: '/system/models', icon: Cpu }, { label: '审计日志', path: '/system/logs', icon: Monitor }] },
  operator: { eyebrow: 'UAV MISSION CONTROL', title: '无人机巡检作业中心', icon: Position,
    actions: [{ label: '任务调度', path: '/tasks', icon: Position }, { label: '上传影像', path: '/images', icon: Upload }, { label: '提交复核', path: '/detections', icon: Aim }] },
  reviewer: { eyebrow: 'AI REVIEW WORKSPACE', title: '智能识别复核中心', icon: Aim,
    actions: [{ label: '进入复核', path: '/review', icon: Aim }, { label: '复核记录', path: '/review-submissions', icon: Monitor }, { label: '养护处置手册', path: '/maintenance-manuals', icon: Document }] },
  decision: { eyebrow: 'MAINTENANCE DECISION', title: '养护修复与周期闭环', icon: DataAnalysis,
    actions: [{ label: '交接与处置', path: '/orders', icon: Tickets }, { label: '风险审定', path: '/assessments', icon: DataAnalysis }, { label: '闭环报告', path: '/report', icon: Document }] },
  viewer: { eyebrow: 'INSPECTION OVERVIEW', title: '交通设施巡检动态', icon: Monitor,
    actions: [{ label: '每日工作量', path: '/workload', icon: DataAnalysis }, { label: '校园卫星地图', path: '/campus-map', icon: MapLocation }, { label: '可视化大屏', path: '/screen', icon: Monitor }] },
}
