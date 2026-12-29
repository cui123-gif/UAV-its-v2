import { computed, ref } from 'vue'

export function isCoordinate(point) {
  const { lat, lng } = point ?? {}
  return Number.isFinite(lat) && Math.abs(lat) <= 90 && Number.isFinite(lng) && Math.abs(lng) <= 180
}

export function linePoints(line) {
  const source = line.points || line.geometry?.coordinates
  if (!Array.isArray(source)) return []
  const vertices = source.map((item) => (Array.isArray(item) ? { lng: item[0], lat: item[1] } : item))
  return vertices.length >= 2 && vertices.every(isCoordinate) ? vertices : []
}

export function coordinateKey({ lat, lng }) {
  return `${lat},${lng}`
}

export function useScreenProjection(props, size, zoom, offset) {
  const pointsWithCoordinates = computed(() => props.points.filter(isCoordinate))
  const geometry = computed(() => ({
    roads: props.roads.map(linePoints).filter((vertices) => vertices.length),
    routes: props.routes.map(linePoints).filter((vertices) => vertices.length),
  }))

  const extent = computed(() => {
    const all = [...pointsWithCoordinates.value, ...geometry.value.roads.flat(), ...geometry.value.routes.flat()]
    if (!all.length) return null
    let minLat = 90, maxLat = -90, minLng = 180, maxLng = -180
    for (const { lat, lng } of all) {
      minLat = Math.min(minLat, lat)
      maxLat = Math.max(maxLat, lat)
      minLng = Math.min(minLng, lng)
      maxLng = Math.max(maxLng, lng)
    }
    return { minLat, maxLat, minLng, maxLng }
  })

  const hasData = computed(() => Boolean(extent.value))

  const projection = computed(() => {
    if (!extent.value) return null
    const { minLat, maxLat, minLng, maxLng } = extent.value
    const width = size.value.width || 680
    const height = size.value.height || 380
    const lat = (minLat + maxLat) / 2
    const lng = (minLng + maxLng) / 2
    const correction = Math.max(0.01, Math.cos((lat * Math.PI) / 180))
    const scale = Math.min(
      (width * 0.72) / Math.max((maxLng - minLng) * correction, 0.003),
      (height * 0.62) / Math.max(maxLat - minLat, 0.003),
    ) * zoom.value

    return {
      width,
      height,
      location: (point) => ({
        x: width / 2 + offset.value.x + (point.lng - lng) * correction * scale,
        y: height / 2 + offset.value.y - (point.lat - lat) * scale,
      }),
    }
  })

  const pointGroups = computed(() => {
    const groups = new Map()
    for (const point of pointsWithCoordinates.value) {
      const key = coordinateKey(point)
      if (!groups.has(key)) groups.set(key, [])
      groups.get(key).push(point)
    }
    return groups
  })

  return { pointsWithCoordinates, geometry, extent, hasData, projection, pointGroups }
}