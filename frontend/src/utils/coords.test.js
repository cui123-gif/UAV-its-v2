import { describe, expect, it } from 'vitest'

import {
  gcj02ToWgs84,
  haversineKm,
  pathDistanceKm,
  wgs84ToGcj02,
} from './coords'

describe('WGS-84 / GCJ-02 换算', () => {
  it('北京已知点：GCJ-02 相对 WGS-84 的偏移落在规范区间内', () => {
    const gcj = wgs84ToGcj02(39.908, 116.397)
    expect(gcj.lat - 39.908).toBeGreaterThan(0.001)
    expect(gcj.lat - 39.908).toBeLessThan(0.006)
    expect(gcj.lng - 116.397).toBeGreaterThan(0.004)
    expect(gcj.lng - 116.397).toBeLessThan(0.008)
  })

  it('管养区域内的点位同样被加密（昆明）', () => {
    const gcj = wgs84ToGcj02(25.04, 102.71)
    expect(gcj.lat).not.toBe(25.04)
    expect(gcj.lng).not.toBe(102.71)
    expect(Math.abs(gcj.lat - 25.04)).toBeLessThan(0.01)
  })

  it('往返换算误差优于 1e-6 度', () => {
    const samples = [
      [39.908, 116.397], [25.04, 102.71], [31.23, 121.47],
      [22.54, 114.06], [43.82, 87.62], [29.65, 91.14],
    ]
    for (const [lat, lng] of samples) {
      const back = gcj02ToWgs84(...Object.values(wgs84ToGcj02(lat, lng)))
      expect(Math.abs(back.lat - lat)).toBeLessThan(1e-6)
      expect(Math.abs(back.lng - lng)).toBeLessThan(1e-6)
    }
  })

  it('中国境外坐标不加密，原样返回（东京）', () => {
    expect(wgs84ToGcj02(35.68, 139.69)).toEqual({ lat: 35.68, lng: 139.69 })
    expect(gcj02ToWgs84(35.68, 139.69)).toEqual({ lat: 35.68, lng: 139.69 })
  })

  it('非法输入不抛异常', () => {
    expect(wgs84ToGcj02(Number.NaN, 116.397)).toEqual({ lat: Number.NaN, lng: 116.397 })
    expect(gcj02ToWgs84(undefined, 116.397)).toEqual({ lat: undefined, lng: 116.397 })
  })

})

describe('航线里程计算（与后端口径一致）', () => {
  it('纬度相差 1° 的球面距离约 111 km', () => {
    expect(haversineKm({ lat: 30, lng: 100 }, { lat: 31, lng: 100 })).toBeCloseTo(111.19, 1)
  })

  it('折线累计里程保留 2 位小数，少于 2 点记 0', () => {
    expect(pathDistanceKm([{ lat: 25.04, lng: 102.71 }])).toBe(0)
    expect(pathDistanceKm([])).toBe(0)
    const km = pathDistanceKm([
      { lat: 25.04, lng: 102.71 },
      { lat: 25.05, lng: 102.71 },
      { lat: 25.06, lng: 102.72 },
    ])
    expect(km).toBe(Number(km.toFixed(2)))
    expect(km).toBeGreaterThan(2)
    expect(km).toBeLessThan(3)
  })
})
