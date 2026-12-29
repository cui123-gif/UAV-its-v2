/**
 * Parse a coordinate query string (e.g. "25.04, 102.71" or "102.71 25.04").
 * Returns { lat, lng } in WGS-84 or null when the input is not a coordinate pair.
 */
export function parseCoordinateQuery(raw) {
  const text = String(raw ?? '').trim()
  if (!text) return null
  const match = text.match(/^\s*(-?\d+(?:\.\d+)?)\s*[,，\s]\s*(-?\d+(?:\.\d+)?)\s*$/)
  if (!match) return null
  const a = Number(match[1])
  const b = Number(match[2])
  if (!Number.isFinite(a) || !Number.isFinite(b)) return null

  if (Math.abs(a) > 90 && Math.abs(a) <= 180 && Math.abs(b) <= 90) {
    return { lat: b, lng: a }
  }
  if (Math.abs(a) <= 90 && Math.abs(b) <= 180) {
    // Heuristic for China longitudes (73..136) entered as "lng, lat"
    if (a > 70 && b >= -90 && b <= 60) return { lat: b, lng: a }
    return { lat: a, lng: b }
  }
  return null
}

/**
 * Search loaded roads, routes, detections, and coordinate inputs locally.
 */
export function searchLocalGeo({ query, roads = [], routes = [], detections = [] }) {
  const text = String(query ?? '').trim()
  if (!text) return []

  const results = []
  const coord = parseCoordinateQuery(text)
  if (coord) {
    results.push({
      kind: 'coord',
      id: `coord-${coord.lat}-${coord.lng}`,
      label: `${coord.lat.toFixed(5)}, ${coord.lng.toFixed(5)}`,
      detail: '经纬度坐标定位 (WGS-84)',
      point: coord,
    })
  }

  const kw = text.toLowerCase()
  for (const road of roads) {
    const name = String(road?.name ?? '')
    const code = String(road?.code ?? '')
    if (name.toLowerCase().includes(kw) || code.toLowerCase().includes(kw)) {
      results.push({
        kind: 'road',
        id: `road-${road.id}`,
        label: name || code,
        detail: '台账路段',
        roadId: road.id,
      })
    }
  }

  for (const route of routes) {
    const name = String(route?.name ?? '')
    const code = String(route?.code ?? '')
    const roadName = String(route?.road_name ?? '')
    if (
      name.toLowerCase().includes(kw)
      || code.toLowerCase().includes(kw)
      || roadName.toLowerCase().includes(kw)
    ) {
      results.push({
        kind: 'route',
        id: `route-${route.id}`,
        label: name || code,
        detail: roadName ? `巡检航线 · ${roadName}` : '巡检航线',
        routeId: route.id,
      })
    }
  }

  for (const det of detections) {
    const clsName = String(det?.cls_name || det?.cls || '')
    const idText = String(det?.id ?? '')
    if (clsName.toLowerCase().includes(kw) || idText === text) {
      results.push({
        kind: 'detection',
        id: `det-${det.id}`,
        label: `${clsName || '病害'} #${det.id}`,
        detail: `病害点 · 等级 ${det.level ?? '-'}`,
        detectionId: det.id,
      })
    }
  }

  return results.slice(0, 12)
}

/**
 * Search geographic place names via OpenStreetMap Nominatim (returns WGS-84 coordinates).
 */
export async function searchRemotePlaces(query, { fetchImpl = globalThis.fetch, signal } = {}) {
  const text = String(query ?? '').trim()
  if (!text || typeof fetchImpl !== 'function') return []

  const url = new URL('https://nominatim.openstreetmap.org/search')
  url.search = new URLSearchParams({
    format: 'jsonv2',
    limit: '5',
    'accept-language': 'zh-CN',
    q: text,
  })

  const response = await fetchImpl(url.href, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    throw new Error(`地点搜索服务异常 (${response.status})`)
  }
  const list = await response.json()
  if (!Array.isArray(list)) return []

  return list
    .map((item, idx) => {
      const lat = Number(item?.lat)
      const lng = Number(item?.lon)
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null
      const display = String(item?.display_name || '')
      const shortName = String(item?.name || display.split(',')[0] || text).trim()
      return {
        kind: 'place',
        id: `place-${item?.place_id ?? idx}`,
        label: shortName,
        detail: display || `${lat.toFixed(5)}, ${lng.toFixed(5)}`,
        point: { lat, lng },
      }
    })
    .filter(Boolean)
}
