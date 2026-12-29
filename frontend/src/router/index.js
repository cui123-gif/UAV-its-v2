import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { tokenStore } from '@/api'

const routes = [
  { path: '/login', name: 'login', component: () => import('@/views/login/LoginView.vue'), meta: { public: true } },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    redirect: '/home',
    children: [
      { path: 'home', name: 'home', component: () => import('@/views/home/HomeRouter.vue') },
      { path: 'workload', name: 'viewer-workload', component: () => import('@/views/home/ViewerWorkload.vue'), meta: { roles: ['viewer'] } },
      { path: 'screen', name: 'screen', component: () => import('@/views/home/ReportScreen.vue'), meta: { roles: ['viewer'] } },
      { path: 'tasks', name: 'tasks', component: () => import('@/views/task/TaskList.vue'), meta: { roles: ['operator'] } },
      { path: 'tasks/:id', name: 'task-detail', component: () => import('@/views/task/TaskDetail.vue'), meta: { roles: ['operator'] } },
      { path: 'routes', name: 'routes', component: () => import('@/views/route/RouteList.vue'), meta: { roles: ['operator'] } },
      { path: 'devices', name: 'devices', component: () => import('@/views/device/DeviceList.vue'), meta: { roles: ['operator'] } },
      { path: 'roads', name: 'roads', component: () => import('@/views/road/RoadList.vue'), meta: { roles: ['operator'] } },
      { path: 'images', name: 'images', component: () => import('@/views/image/ImageList.vue'), meta: { roles: ['operator'] } },
      { path: 'video-inspections', name: 'video-inspections', component: () => import('@/views/video/VideoInspectionView.vue'), meta: { roles: ['operator'] } },
      { path: 'detections', name: 'detections', component: () => import('@/views/detection/DetectionList.vue'), meta: { roles: ['operator'] } },
      { path: 'review', name: 'review', component: () => import('@/views/review/ReviewWorkbench.vue'), meta: { roles: ['reviewer'] } },
      { path: 'review-submissions', name: 'review-submissions', component: () => import('@/views/review/ReviewSubmissions.vue'), meta: { roles: ['operator', 'reviewer'] } },
      { path: 'maintenance-manuals', name: 'maintenance-manuals', component: () => import('@/views/review/MaintenanceManuals.vue'), meta: { roles: ['reviewer'] } },
      { path: 'assessments', name: 'assessments', component: () => import('@/views/assessment/AssessmentList.vue'), meta: { roles: ['decision'] } },
      { path: 'orders', name: 'orders', component: () => import('@/views/order/OrderList.vue'), meta: { roles: ['decision'] } },
      { path: 'campus-map', name: 'campus-map', component: () => import('@/views/sandbox/SandboxView.vue'), meta: { roles: ['viewer'] } },
      { path: 'sandbox', redirect: '/campus-map', meta: { roles: ['viewer'] } },
      { path: 'sandbox-laoshan', name: 'sandbox-laoshan', redirect: '/campus-map', meta: { roles: ['viewer'] } },
      { path: 'report', name: 'report', component: () => import('@/views/report/ReportView.vue'), meta: { roles: ['decision'] } },
      { path: 'system/users', name: 'system-users', component: () => import('@/views/system/UserManage.vue'), meta: { roles: ['admin'] } },
      { path: 'system/models', name: 'system-models', component: () => import('@/views/system/ModelManage.vue'), meta: { roles: ['admin'] } },
      { path: 'system/params', name: 'system-params', component: () => import('@/views/system/ParamManage.vue'), meta: { roles: ['admin'] } },
      { path: 'system/logs', name: 'system-logs', component: () => import('@/views/system/AuditLog.vue'), meta: { roles: ['admin'] } },
    ],
  },
  { path: '/403', name: '403', component: () => import('@/views/error/Forbidden.vue') },
  { path: '/:pathMatch(.*)*', redirect: '/home' },
]

const router = createRouter({ history: createWebHistory(), routes })

export async function authorizeRoute(to, auth) {
  if (to.meta.public) return true
  if (!tokenStore.get()) return { name: 'login' }
  try {
    await auth.loadMe()
  } catch {
    tokenStore.clear()
    auth.user = null
    auth.perms = []
    return { name: 'login' }
  }
  if (to.meta.roles && !to.meta.roles.includes(auth.role)) return { name: '403' }
  return true
}

router.beforeEach((to) => authorizeRoute(to, useAuthStore()))

export default router
