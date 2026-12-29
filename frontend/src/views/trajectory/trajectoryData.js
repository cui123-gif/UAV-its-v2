export const TRACK_ACTIONS = {
  transit: '巡航',
  photo: '拍照',
  video: '录像',
  hover: '悬停',
  home: '返航',
}

const EARTH_RADIUS_KM = 6371.0088

function finiteOrNull(value) {
  if (typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function validCoordinates(lat, lng) {
  return Number.isFinite(lat) && Math.abs(lat) <= 90 && Number.isFinite(lng) && Math.abs(lng) <= 180
}

export function actionLabel(action) {
  const key = typeof action === 'string' ? action.trim().toLowerCase() : ''
  return TRACK_ACTIONS[key] || action || '航点'
}

export function cleanTrack(source) {
  if (!Array.isArray(source)) return []
  const points = []
  for (const item of source) {
    if (Array.isArray(item) && item.length >= 2) {
      const lng = finiteOrNull(item[0])
      const lat = finiteOrNull(item[1])
      if (lat === null || lng === null || !validCoordinates(lat, lng)) continue
      const alt = finiteOrNull(item[2])
      points.push(alt === null ? { lat, lng } : { lat, lng, alt_m: alt })
      continue
    }
    if (!item || typeof item !== 'object') continue
    const lat = finiteOrNull(item.lat)
    const lng = finiteOrNull(item.lng)
    if (lat === null || lng === null || !validCoordinates(lat, lng)) continue
    const alt = finiteOrNull(item.alt_m ?? item.alt ?? item.altitude)
    const point = { lat, lng }
    if (alt !== null) point.alt_m = alt
    const action = typeof item.action === 'string' ? item.action.trim().toLowerCase() : ''
    if (action) point.action = action
    const dwell = finiteOrNull(item.dwell_s)
    if (dwell !== null) point.dwell_s = dwell
    if (typeof item.note === 'string' && item.note.trim()) point.note = item.note.trim()
    points.push(point)
  }
  return points
}

export function haversineKm(a, b) {
  if (!a || !b) return 0
  const toRad = (value) => value * Math.PI / 180
  const lat1 = toRad(a.lat)
  const lat2 = toRad(b.lat)
  const dLat = lat2 - lat1
  const dLng = toRad(b.lng) - toRad(a.lng)
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLng / 2) ** 2
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.min(1, Math.sqrt(h)))
}

export function trackMetrics(track) {
  const points = Array.isArray(track) ? track : []
  const cumulative = []
  let total = 0
  points.forEach((point, index) => {
    if (index > 0) total += haversineKm(points[index - 1], point)
    cumulative.push(total)
  })
  const distanceKm = total
  const fractions = points.map((_, index) => {
    if (total > 0) return cumulative[index] / total
    if (points.length <= 1) return 0
    return index / (points.length - 1)
  })
  const altitudes = points.map((point) => point.alt_m).filter(Number.isFinite)
  return {
    distanceKm,
    cumulative,
    fractions,
    minAlt: altitudes.length ? Math.min(...altitudes) : null,
    maxAlt: altitudes.length ? Math.max(...altitudes) : null,
    avgAlt: altitudes.length ? altitudes.reduce((sum, value) => sum + value, 0) / altitudes.length : null,
  }
}

export function pointAlongTrack(track, progress, metrics = trackMetrics(track)) {
  const points = Array.isArray(track) ? track : []
  if (!points.length) return null
  const raw = Number(progress)
  const clamped = Math.min(1, Math.max(0, Number.isFinite(raw) ? raw : 0))
  if (points.length === 1) {
    return {
      lat: points[0].lat, lng: points[0].lng,
      alt_m: Number.isFinite(points[0].alt_m) ? points[0].alt_m : null,
      progress: clamped, waypointIndex: 0, segmentIndex: 0,
    }
  }
  const fractions = metrics.fractions || trackMetrics(points).fractions
  let waypointIndex = 0
  for (let index = 0; index < fractions.length; index++) {
    if (fractions[index] <= clamped + 1e-9) waypointIndex = index
  }
  if (clamped >= 1) waypointIndex = points.length - 1
  if (!(metrics.distanceKm > 0)) {
    const point = points[waypointIndex]
    return {
      lat: point.lat, lng: point.lng,
      alt_m: Number.isFinite(point.alt_m) ? point.alt_m : null,
      progress: clamped, waypointIndex, segmentIndex: waypointIndex,
    }
  }
  const target = clamped * metrics.distanceKm
  let segmentIndex = points.length - 2
  for (let index = 0; index < points.length - 1; index++) {
    if (target <= metrics.cumulative[index + 1] + 1e-9) {
      segmentIndex = index
      break
    }
  }
  const start = points[segmentIndex]
  const end = points[segmentIndex + 1]
  const segmentStart = metrics.cumulative[segmentIndex]
  const segmentLength = metrics.cumulative[segmentIndex + 1] - segmentStart
  const t = segmentLength > 0 ? Math.min(1, Math.max(0, (target - segmentStart) / segmentLength)) : 0
  let altitude = null
  if (Number.isFinite(start.alt_m) && Number.isFinite(end.alt_m)) altitude = start.alt_m + (end.alt_m - start.alt_m) * t
  else if (Number.isFinite(start.alt_m)) altitude = start.alt_m
  else if (Number.isFinite(end.alt_m)) altitude = end.alt_m
  return {
    lat: start.lat + (end.lat - start.lat) * t,
    lng: start.lng + (end.lng - start.lng) * t,
    alt_m: altitude,
    progress: clamped,
    waypointIndex,
    segmentIndex,
  }
}

export function buildTrajectoryPoints(task, detections) {
  const points = []
  const rows = Array.isArray(detections) ? detections : []
  for (const row of rows) {
    const lat = finiteOrNull(row?.image?.gps_lat)
    const lng = finiteOrNull(row?.image?.gps_lng)
    if (lat === null || lng === null || !validCoordinates(lat, lng)) continue
    const levelValue = finiteOrNull(row?.level)
    const level = levelValue !== null && levelValue >= 1 && levelValue <= 4 ? Math.trunc(levelValue) : null
    const conf = finiteOrNull(row?.conf)
    const shootTime = typeof row?.image?.shoot_time === 'string' ? row.image.shoot_time.trim() : ''
    points.push({
      id: `detection-${row.id}`,
      title: row.cls_name || row.cls || '未分类病害',
      lat, lng, level,
      conf: conf !== null && conf >= 0 && conf <= 1 ? conf : null,
      detail: row.road_name || row.task_name || (shootTime ? `拍摄 ${shootTime.replace('T', ' ').slice(0, 16)}` : '检测点'),
      kind: 'detection',
    })
  }
  if (points.length) return points
  const images = Array.isArray(task?.images) ? task.images : []
  for (const image of images) {
    const lat = finiteOrNull(image?.gps_lat)
    const lng = finiteOrNull(image?.gps_lng)
    if (lat === null || lng === null || !validCoordinates(lat, lng)) continue
    const shootTime = typeof image?.shoot_time === 'string' ? image.shoot_time.trim() : ''
    points.push({
      id: `image-${image.id}`,
      title: image.filename || '采集影像',
      lat, lng, level: null, conf: null,
      detail: shootTime ? `拍摄 ${shootTime.replace('T', ' ').slice(0, 16)}` : '采集影像（暂无检测结果）',
      kind: 'image',
    })
  }
  return points
}
