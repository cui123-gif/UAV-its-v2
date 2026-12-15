import {
  DataAnalysis, OfficeBuilding, MapLocation, Document, Setting, Grid,
  Operation, Position, Van, Picture, Aim, Edit, Tickets, FolderOpened,
  Histogram, Warning, User, Cpu, Tools, Film,
} from '@element-plus/icons-vue'

/** 角色 -> 菜单权限。与后端 ROLE_PERMS 保持一致（前端隐藏按钮只是体验，后端才是防线）。 */
export const MENU = [
  {
    key: 'home', title: '专属工作台', icon: Grid, path: '/home',
    roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'],
  },
  {
    key: 'task', title: '任务管理', icon: Operation, path: '/tasks',
    roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'],
  },
  {
    key: 'route', title: '航线管理', icon: Position, path: '/routes',
    roles: ['admin', 'operator'],
  },
  {
    key: 'device', title: '设备管理', icon: Van, path: '/devices',
    roles: ['admin', 'operator'],
  },
  {
    key: 'road', title: '路段管理', icon: MapLocation, path: '/roads',
    roles: ['admin', 'operator', 'decision'],
  },
  {
    key: 'image', title: '影像管理', icon: Picture, path: '/images',
    roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'],
  },
  {
    key: 'video', title: '视频智能检测', icon: Film, path: '/video-inspections',
    roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'],
  },
  {
    key: 'detect', title: '检测结果', icon: Aim, path: '/detections',
    roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'],
  },
  {
    key: 'review', title: '复核工作台', icon: Edit, path: '/review',
    roles: ['reviewer'],
  },
  {
    key: 'assess', title: '危害评估', icon: Warning, path: '/assessments',
    roles: ['admin', 'reviewer', 'decision', 'viewer'],
  },
  {
    key: 'order', title: '工单管理', icon: Tickets, path: '/orders',
    roles: ['admin', 'operator', 'decision', 'viewer'],
  },
  {
    key: 'map', title: '地图看板', icon: OfficeBuilding, path: '/map',
    roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'],
  },
  {
    key: 'sandbox', title: '沙盘查看', icon: MapLocation, path: '/sandbox',
    roles: ['viewer'],
  },
  {
    key: 'sandbox-laoshan', title: '崂山校区沙盘', icon: MapLocation, path: '/sandbox-laoshan',
    roles: ['viewer'],
  },
  {
    key: 'report', title: '报告中心', icon: Document, path: '/report',
    roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'],
  },
  {
    key: 'system', title: '系统管理', icon: Setting,
    roles: ['admin'],
    children: [
      { key: 'users', title: '用户管理', icon: User, path: '/system/users', roles: ['admin'] },
      { key: 'models', title: '模型版本', icon: Cpu, path: '/system/models', roles: ['admin'] },
      { key: 'params', title: '系统参数', icon: Tools, path: '/system/params', roles: ['admin'] },
      { key: 'logs', title: '操作日志', icon: FolderOpened, path: '/system/logs', roles: ['admin'] },
    ],
  },
]

export function menuOfRole(role) {
  const pick = (items) =>
    items
      .filter((i) => i.roles.includes(role))
      .map((i) => (i.children ? { ...i, children: pick(i.children) } : i))
      .filter((i) => !i.children || i.children.length)
  return pick(MENU)
}

export { Histogram, DataAnalysis }
