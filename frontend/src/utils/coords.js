/**
 * 坐标系换算工具。
 * 系统内所有经纬度统一以 WGS-84（无人机 GPS 原始坐标）存储；
 * 腾讯地图使用 GCJ-02 坐标，绘制前须 WGS-84 → GCJ-02，
 * 地图点选后须 GCJ-02 → WGS-84 再落库。
 */

const PI = Math.PI
/** Krasovsky 参考椭球长半轴 */
const AXIS = 6378245.0
/** Krasovsky 第一偏心率平方 */
const EE = 0.00669342162296594323
const EARTH_RADIUS_KM = 6371.0088

function outOfChina(lat, lng) {
  return !(lng > 73.66 && lng < 135.05 && lat > 3.86 && lat < 53.55)
}

function shiftLat(x, y) {
  let ret = -100 + 2 * x + 3 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x))
  ret += (20 * Math.sin(6 * x * PI) + 20 * Math.sin(2 * x * PI)) * 2 / 3
  ret += (20 * Math.sin(y * PI) + 40 * Math.sin(y / 3 * PI)) * 2 / 3
  ret += (160 * Math.sin(y / 12 * PI) + 320 * Math.sin(y * PI / 30)) * 2 / 3
  return ret
}

function shiftLng(x, y) {
  let ret = 300 + x + 2 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x))
  ret += (20 * Math.sin(6 * x * PI) + 20 * Math.sin(2 * x * PI)) * 2 / 3
  ret += (20 * Math.sin(x * PI) + 40 * Math.sin(x / 3 * PI)) * 2 / 3
  ret += (150 * Math.sin(x / 12 * PI) + 300 * Math.sin(x / 30 * PI)) * 2 / 3
  return ret
}

/** WGS-84 → GCJ-02。中国境外坐标按规范不加密，原样返回。 */
export function wgs84ToGcj02(lat, lng) {
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return { lat, lng }
  if (outOfChina(lat, lng)) return { lat, lng }
  let dLat = shiftLat(lng - 105, lat - 35)
  let dLng = shiftLng(lng - 105, lat - 35)
  const radLat = lat / 180 * PI
  let magic = Math.sin(radLat)
  magic = 1 - EE * magic * magic
  const sqrtMagic = Math.sqrt(magic)
  dLat = (dLat * 180) / ((AXIS * (1 - EE)) / (magic * sqrtMagic) * PI)
  dLng = (dLng * 180) / (AXIS / sqrtMagic * Math.cos(radLat) * PI)
  return { lat: lat + dLat, lng: lng + dLng }
}

/**
 * GCJ-02 → WGS-84。用正向换算迭代逼近反解，
 * 迭代收敛阈值为 1e-9°。
 */
export function gcj02ToWgs84(lat, lng) {
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return { lat, lng }
  if (outOfChina(lat, lng)) return { lat, lng }
  let wLat = lat
  let wLng = lng
  for (let i = 0; i < 12; i += 1) {
    const guess = wgs84ToGcj02(wLat, wLng)
    const dLat = lat - guess.lat
    const dLng = lng - guess.lng
    wLat += dLat
    wLng += dLng
    if (Math.abs(dLat) < 1e-9 && Math.abs(dLng) < 1e-9) break
  }
  return { lat: wLat, lng: wLng }
}

/** 两点球面距离（km），与后端航线里程口径一致 */
export function haversineKm(from, to) {
  const rad = (deg) => deg * PI / 180
  const dLat = rad(to.lat - from.lat)
  const dLng = rad(to.lng - from.lng)
  const a = Math.sin(dLat / 2) ** 2
    + Math.cos(rad(from.lat)) * Math.cos(rad(to.lat)) * Math.sin(dLng / 2) ** 2
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.min(1, Math.sqrt(a)))
}

/** 折线累计里程（km），保留 2 位小数，与后端 distance_km 口径一致 */
export function pathDistanceKm(points) {
  if (!Array.isArray(points) || points.length < 2) return 0
  let total = 0
  for (let i = 1; i < points.length; i += 1) total += haversineKm(points[i - 1], points[i])
  return Math.round(total * 100) / 100
}
