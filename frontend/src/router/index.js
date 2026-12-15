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
      { path: 'tasks', name: 'tasks', component: () => import('@/views/task/TaskList.vue'), meta: { roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'] } },
      { path: 'tasks/:id', name: 'task-detail', component: () => import('@/views/task/TaskDetail.vue'), meta: { roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'] } },
      { path: 'routes', name: 'routes', component: () => import('@/views/route/RouteList.vue'), meta: { roles: ['admin', 'operator'] } },
      { path: 'devices', name: 'devices', component: () => import('@/views/device/DeviceList.vue'), meta: { roles: ['admin', 'operator'] } },
      { path: 'roads', name: 'roads', component: () => import('@/views/road/RoadList.vue'), meta: { roles: ['admin', 'operator', 'decision'] } },
      { path: 'images', name: 'images', component: () => import('@/views/image/ImageList.vue'), meta: { roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'] } },
      { path: 'video-inspections', name: 'video-inspections', component: () => import('@/views/video/VideoInspectionView.vue'), meta: { roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'] } },
      { path: 'detections', name: 'detections', component: () => import('@/views/detection/DetectionList.vue'), meta: { roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'] } },
      { path: 'review', name: 'review', component: () => import('@/views/review/ReviewWorkbench.vue'), meta: { roles: ['reviewer'] } },
      { path: 'assessments', name: 'assessments', component: () => import('@/views/assessment/AssessmentList.vue'), meta: { roles: ['admin', 'reviewer', 'decision', 'viewer'] } },
      { path: 'orders', name: 'orders', component: () => import('@/views/order/OrderList.vue'), meta: { roles: ['admin', 'operator', 'decision', 'viewer'] } },
      { path: 'map', name: 'map', component: () => import('@/views/map/MapView.vue'), meta: { roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'] } },
      { path: 'sandbox', name: 'sandbox', component: () => import('@/views/sandbox/SandboxView.vue'), meta: { roles: ['viewer'] } },
      { path: 'sandbox-laoshan', name: 'sandbox-laoshan', component: () => import('@/views/sandbox/SandboxLaoshanView.vue'), meta: { roles: ['viewer'] } },
      { path: 'report', name: 'report', component: () => import('@/views/report/ReportView.vue'), meta: { roles: ['admin', 'operator', 'reviewer', 'decision', 'viewer'] } },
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
