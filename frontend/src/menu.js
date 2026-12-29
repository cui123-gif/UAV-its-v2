import {
  DataAnalysis, MapLocation, Document, Setting, Grid,
  Operation, Position, Van, Picture, Aim, Edit, Tickets, FolderOpened,
  Histogram, Warning, User, Cpu, Tools, Film,
} from '@element-plus/icons-vue'

/** 角色 -> 菜单权限。与后端 ROLE_PERMS 保持一致（前端隐藏按钮只是体验，后端才是防线）。 */
export const MENU = [
  {
    key: 'home', title: '专属工作台', viewerTitle: '动态查看', icon: Grid, path: '/home',
    roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'],
  },
  {
    key: 'workload', title: '每日工作量', icon: Histogram, path: '/workload',
    roles: ['viewer'],
  },
  {
    key: 'screen', title: '可视化大屏', icon: DataAnalysis, path: '/screen',
    roles: ['viewer'],
  },
  {
    key: 'campus-map', title: '校园卫星地图', icon: MapLocation, path: '/campus-map',
    roles: ['viewer'],
  },
  {
    key: 'inspection',
    title: '巡检管理',
    icon: Operation,
    roles: ['operator'],
    children: [
      {
        key: 'task', title: '任务管理', icon: Operation, path: '/tasks',
        roles: ['operator'],
      },
      {
        key: 'route', title: '航线管理', icon: Position, path: '/routes',
        roles: ['operator'],
      },
      {
        key: 'device', title: '设备管理', icon: Van, path: '/devices',
        roles: ['operator'],
      },
      {
        key: 'road', title: '路段管理', icon: MapLocation, path: '/roads',
        roles: ['operator'],
      },
      {
        key: 'image', title: '影像管理', icon: Picture, path: '/images',
        roles: ['operator'],
      },
    ],
  },
  {
    key: 'video', title: '视频智能检测', icon: Film, path: '/video-inspections',
    roles: ['operator'],
  },
  {
    key: 'detect', title: '检测结果', roleTitles: { decision: '病害台账' }, icon: Aim, path: '/detections',
    roles: ['operator'],
  },
  {
    key: 'review', title: '复核工作台', icon: Edit, path: '/review',
    roles: ['reviewer'],
  },
  {
    key: 'submissions', title: '提交记录', roleTitles: { reviewer: '复核记录' }, icon: Document, path: '/review-submissions',
    roles: ['operator', 'reviewer'],
  },
  {
    key: 'manuals', title: '养护处置手册', icon: Document, path: '/maintenance-manuals',
    roles: ['reviewer'],
  },
  {
    key: 'assess', title: '危害评估', icon: Warning, path: '/assessments',
    roles: ['decision'],
  },
  {
    key: 'order', title: '工单管理', icon: Tickets, path: '/orders',
    roles: ['decision'],
  },
  {
    key: 'report', title: '报告中心', icon: Document, path: '/report',
    roles: ['decision'],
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
      .map((i) => {
        const mapped = i.children ? { ...i, children: pick(i.children) } : i
        return role === 'viewer' && mapped.viewerTitle ? { ...mapped, title: mapped.viewerTitle } :
          mapped.roleTitles?.[role] ? { ...mapped, title: mapped.roleTitles[role] } : mapped
      })
      .filter((i) => !i.children || i.children.length)
  return pick(MENU)
}

export { Histogram, DataAnalysis }
