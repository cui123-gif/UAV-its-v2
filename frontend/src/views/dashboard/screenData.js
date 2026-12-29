import {
  dashboardApi, detectionsApi, ordersApi, roadsApi, routesApi, tasksApi,
} from '@/api/business'
import { normalizeWorkloadRows } from '@/utils/workload'

const PAGE = { page: 1, page_size: 100 }
const TASK_STATUS = {
  pending: '待执行', running: '执行中', paused: '已暂停', completed: '已完成',
  aborted: '异常终止', cancelled: '已取消',
}
const ORDER_STATUS = {
  pending: '待审批', approved: '已审批', dispatched: '已派发', processing: '处理中',
  done: '已完工', closed: '已闭环', rejected: '已驳回',
}
const RISK_LEVELS = [
  { key: '1', code: 'I', label: 'Ⅰ级', color: '#32d7c4' },
  { key: '2', code: 'II', label: 'Ⅱ级', color: '#5fa4ff' },
  { key: '3', code: 'III', label: 'Ⅲ级', color: '#ffb55f' },
  { key: '4', code: 'IV', label: 'Ⅳ级', color: '#ff6c82' },
]
const METRIC_LABELS = {
  roads: '在册路段', images: '累计影像', detections: '检出病害', closedOrders: '已闭环工单',
}

export function emptyScreenData() {
  return {
    mode: 'live', generatedAt: null, unavailable: [],
    metrics: { roads: null, images: null, detections: null, closedOrders: null,
      tasks: null, orders: null, routes: null, highRisk: null },
    totals: { roads: null, routes: null, tasks: null, detections: null, orders: null },
    sampled: { roads: 0, routes: 0, tasks: 0, detections: 0, orders: 0 },
    trend: [], categories: [], statuses: [], risks: [], roadRanking: [],
    activity: [], points: [], roads: [], routes: [], workload: [],
  }
}

function number(value) {
  if (typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function timestamp(value) {
  return typeof value === 'string' ? value.trim().replace(' ', 'T') : ''
}

function localDate(date) {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

function listResult(payload) {
  if (Array.isArray(payload)) return { items: payload, total: payload.length }
  return { items: payload?.items ?? [], total: number(payload?.total) }
}

function validFeed(key, payload) {
  if (key === 'stats') return Array.isArray(payload?.cards)
  return Array.isArray(payload) || Array.isArray(payload?.items)
}

function detectionData(row) {
  const key = row.cls || 'unknown'
  const title = row.cls_name || row.cls || '未分类病害'
  const level = number(row.level)
  const label = RISK_LEVELS.find((risk) => Number(risk.key) === level)?.label
  const conf = number(row.conf)
  const roadId = row.road_id == null ? null : String(row.road_id).trim() || null
  const roadName = typeof row.road_name === 'string' ? row.road_name.trim() || null : null
  const query = new URLSearchParams()
  if (row.video_job_id != null) {
    query.set('job_id', row.video_job_id)
    if (row.frame_index != null) query.set('frame', row.frame_index)
  } else if (row.task_id != null) {
    query.set('task_id', row.task_id)
  }
  if (label) query.set('level', level)
  const filter = query.toString()
  return {
    id: row.id, title, level, conf: conf !== null && conf >= 0 && conf <= 1 ? conf : null,
    category: key, group: row.category || null, time: timestamp(row.image?.shoot_time),
    lat: number(row.image?.gps_lat), lng: number(row.image?.gps_lng),
    detail: roadName || row.task_name || '未关联路段',
    roadId, roadName, taskId: row.task_id || null,
    status: label || '未分级', statusKey: label ? `level-${level}` : 'unrated',
    to: filter ? `/detections?${filter}` : '/detections',
  }
}

function categoryCounts(detections) {
  const counts = new Map()
  for (const { category: key, title: label, group } of detections) {
    if (!counts.has(key)) counts.set(key, { key, label, group, count: 0 })
    counts.get(key).count++
  }
  return [...counts.values()].sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, 'zh-CN'))
}

function roadCounts(detections) {
  const counts = new Map()
  for (const { roadId: key, roadName: label, level } of detections) {
    if (!key || !label) continue
    if (!counts.has(key)) counts.set(key, { key, label, count: 0, highCount: 0 })
    const road = counts.get(key)
    road.count++
    if (level === 3 || level === 4) road.highCount++
  }
  return [...counts.values()].sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, 'zh-CN'))
}

function statusCounts(tasks) {
  const counts = Object.fromEntries(Object.keys(TASK_STATUS).map((key) => [key, 0]))
  for (const task of tasks) {
    if (typeof counts[task.status] === 'number') counts[task.status]++
  }
  return Object.entries(TASK_STATUS).map(([key, label]) => ({ key, label, count: counts[key] }))
}

function trendData(stats, detections, detectionsAvailable) {
  const series = stats?.trends?.find((item) => item.key === 'inspection_tasks')
  const date = stats?.generated_at?.slice(0, 10) || localDate(new Date())
  const end = date.slice(5)
  const year = Number(date.slice(0, 4))
  const counts = new Map()
  for (const finding of detections) {
    if (!finding.time) continue
    const key = finding.time.slice(0, 10)
    counts.set(key, (counts.get(key) || 0) + 1)
  }
  return (series?.labels ?? []).map((label, index) => {
    const key = `${label > end ? year - 1 : year}-${label}`
    return { key, label, tasks: number(series.values?.[index]),
      findings: detectionsAvailable ? counts.get(key) ?? 0 : null }
  })
}

function riskData(stats) {
  const items = stats?.distributions?.find((item) => item.key === 'risk_levels')?.items
  if (!items) return []
  return RISK_LEVELS.map(({ key, code, label, color }) => ({
    key, label, color,
    count: number(items.find((item) => item.label === `${code}级` || item.label === label)?.value) ?? 0,
  }))
}

function detectionActivity(row) {
  return {
    id: `detection-${row.id}`, kind: 'detection', title: row.title,
    time: row.time, detail: `影像采集 · ${row.detail}`, status: row.status,
    statusKey: row.statusKey, level: row.level, category: row.category, roadId: row.roadId,
    pointId: row.id, to: row.to,
  }
}

function activityData(tasks, detections, orders, stats) {
  const completed = stats?.tables?.find((table) => table.title === '最近完成的巡检任务')?.rows ?? []
  const taskById = new Map(completed.map((row) => [row.id, { ...row, status: 'completed' }]))
  tasks.forEach((row) => taskById.set(row.id, row))
  return [
    ...[...taskById.values()].map((row) => ({
      id: `task-${row.id}`, kind: 'task', title: row.name,
      time: timestamp(row.ended_at || row.started_at),
      detail: row.road_name || row.code || '巡检任务', status: TASK_STATUS[row.status] || '巡检任务',
      statusKey: row.status, to: `/tasks/${row.id}`,
    })),
    ...detections.map(detectionActivity),
    ...orders.map((row) => ({
      id: `order-${row.id}`, kind: 'order', title: row.title,
      time: timestamp(row.created_at), detail: row.code ? `工单创建 · ${row.code}` : '工单创建',
      status: ORDER_STATUS[row.status] || '养护工单', statusKey: row.status, to: '/orders',
    })),
  ].filter((row) => Number.isFinite(Date.parse(row.time)))
    .sort((a, b) => Date.parse(b.time) - Date.parse(a.time))
}

export async function loadScreenData() {
  const feeds = {
    stats: dashboardApi.stats(), tasks: tasksApi.list(PAGE), detections: detectionsApi.list(PAGE),
    orders: ordersApi.list(PAGE), roads: roadsApi.list(PAGE), routes: routesApi.list(PAGE),
  }
  const settled = await Promise.allSettled(Object.values(feeds))
  const payloads = {}
  const data = emptyScreenData()
  Object.keys(feeds).forEach((key, index) => {
    const result = settled[index]
    if (result.status === 'fulfilled' && validFeed(key, result.value)) payloads[key] = result.value
    else data.unavailable.push(key)
  })

  const { stats } = payloads
  const lists = Object.fromEntries(Object.keys(data.totals).map((key) => [key, listResult(payloads[key])]))
  for (const [key, list] of Object.entries(lists)) {
    data.totals[key] = list.total
    data.sampled[key] = list.items.length
  }
  for (const [key, label] of Object.entries(METRIC_LABELS)) {
    data.metrics[key] = number(stats?.cards?.find((card) => card.label === label)?.value) ?? data.totals[key] ?? null
  }
  Object.assign(data.metrics, { tasks: data.totals.tasks, orders: data.totals.orders, routes: data.totals.routes })

  const detections = lists.detections.items.map(detectionData)
  data.generatedAt = timestamp(stats?.generated_at) || null
  data.risks = riskData(stats)
  if (data.risks.length) data.metrics.highRisk = data.risks.slice(2).reduce((sum, row) => sum + row.count, 0)
  data.trend = trendData(stats, detections, Boolean(payloads.detections))
  data.workload = normalizeWorkloadRows(stats?.daily_workload)
  data.categories = categoryCounts(detections)
  data.roadRanking = roadCounts(detections)
  data.statuses = payloads.tasks ? statusCounts(lists.tasks.items) : []
  data.activity = activityData(lists.tasks.items, detections, lists.orders.items, stats)
  data.points = detections.filter(({ lat, lng }) => lat !== null && lng !== null && Math.abs(lat) <= 90 && Math.abs(lng) <= 180)
  data.roads = lists.roads.items
  data.routes = lists.routes.items
  return data
}

function demoLine(id, name, coordinates) {
  return { id, name, geometry: { type: 'LineString', coordinates } }
}

export function createDemoScreenData(now = new Date()) {
  const dateAtOffset = (offset) => localDate(new Date(now.getFullYear(), now.getMonth(), now.getDate() + offset))
  const today = dateAtOffset(0)
  const categories = [
    { key: 'pothole', label: '坑槽', group: 'B', count: 38 },
    { key: 'longitudinal_crack', label: '纵向裂缝', group: 'B', count: 29 },
    { key: 'water', label: '积水', group: 'B', count: 19 },
    { key: 'slope_disease', label: '边坡病害', group: 'C', count: 16 },
    { key: 'rock', label: '落石', group: 'A', count: 12 },
    { key: 'retaining_wall_damage', label: '挡墙破损', group: 'C', count: 7 },
  ]
  const roads = [
    demoLine(1, 'G318 山区示范段', [[103.83, 30.61], [103.91, 30.64], [103.96, 30.62], [104.01, 30.66], [104.10, 30.70], [104.17, 30.74]]),
    demoLine(2, 'S106 示范段', [[103.98, 30.54], [104.01, 30.60], [104.01, 30.66], [104.06, 30.74], [104.09, 30.79]]),
    demoLine(3, 'G4202 环线示范段', [[103.91, 30.75], [103.95, 30.70], [103.96, 30.62], [104.02, 30.57], [104.12, 30.59], [104.18, 30.66]]),
  ]
  const routes = [
    { ...demoLine(1, '西侧巡检航线', [[103.86, 30.611], [103.91, 30.625], [103.96, 30.606], [104.02, 30.651], [104.10, 30.687]]), road_id: 1 },
    { ...demoLine(2, '南侧巡检航线', [[104.000, 30.552], [104.024, 30.605], [104.024, 30.657], [104.075, 30.732]]), road_id: 2 },
  ]
  const sites = [
    { lng: 103.91, lat: 30.64, road: 0, level: 3, confidence: 0.94, day: 0, clock: '08:37:00' },
    { lng: 103.96, lat: 30.62, road: 0, level: 2, confidence: 0.87, day: -1, clock: '07:11:00' },
    { lng: 104.10, lat: 30.70, road: 0, level: 3, confidence: 0.91, day: 0, clock: '08:04:00' },
    { lng: 104.06, lat: 30.74, road: 1, level: 2, confidence: 0.83, day: -1, clock: '07:22:00' },
    { lng: 104.17, lat: 30.74, road: 0, level: 4, confidence: 0.97, day: 0, clock: '07:58:00' },
    { lng: 104.02, lat: 30.57, road: 2, level: 1, confidence: 0.79, day: -2, clock: '09:32:00' },
    { lng: 104.01, lat: 30.60, road: 1, level: 3, confidence: 0.93, day: -1, clock: '08:30:00' },
    { lng: 103.95, lat: 30.70, road: 2, level: 1, confidence: 0.88, day: -3, clock: '09:02:00' },
  ]
  const points = sites.map(({ lng, lat, road, level, confidence, day, clock }, index) => {
    const { key, label, group } = categories[index % categories.length]
    const point = detectionData({ id: index + 1, level, conf: confidence, cls: key,
      cls_name: label, category: group, road_id: roads[road].id, road_name: roads[road].name,
      image: { gps_lat: lat, gps_lng: lng, shoot_time: `${dateAtOffset(day)}T${clock}` } })
    return { ...point, to: null }
  })
  const trend = [9, 12, 8, 16, 13, 19, 23].map((tasks, index) => {
    const key = dateAtOffset(index - 6)
    return { key, label: key.slice(5), tasks, findings: [12, 18, 9, 24, 13, 21, 24][index] }
  })
  const activity = [
    { id: 'demo-task-1', kind: 'task', title: 'G318 西段例行巡检', detail: '完成 26 个航点 · 148 张影像', time: `${today}T08:42:00`, status: '已完成', statusKey: 'completed' },
    { id: 'demo-order-1', kind: 'order', title: '示范路段积水处置', detail: '养护班组已提交验收', time: `${today}T08:26:00`, status: '已闭环', statusKey: 'closed' },
    { id: 'demo-task-2', kind: 'task', title: 'S106 南侧航线复巡', detail: '已完成 15 / 24 个航点', time: `${today}T08:12:00`, status: '执行中', statusKey: 'running' },
    { id: 'demo-order-2', kind: 'order', title: '护墙修复工单', detail: '环线示范段养护班组', time: `${today}T07:42:00`, status: '处理中', statusKey: 'processing' },
    ...points.map(detectionActivity),
  ].sort((a, b) => b.time.localeCompare(a.time)).map((item) => ({ ...item, to: null }))
  const totals = { roads: 28, routes: 16, tasks: 106, detections: 121, orders: 42 }
  const risks = RISK_LEVELS.map(({ key, label, color }, index) => ({ key, label, color, count: [33, 41, 22, 8][index] }))
  const statuses = Object.entries(TASK_STATUS).map(([key, label], index) => ({ label, key, count: [14, 12, 6, 68, 4, 2][index] }))
  return {
    ...emptyScreenData(), mode: 'demo', generatedAt: `${today}T08:45:00`, totals, sampled: { ...totals },
    metrics: { ...totals, images: 2486, closedOrders: 31, highRisk: 30 },
    trend, categories, statuses, risks, activity, points, roads, routes, roadRanking: roadCounts(points),
  }
}
