import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import { displayCoordinate, makeTencentMapsFixture } from '@/utils/tencentMapFixture'

const rec = vi.hoisted(() => ({ query: {}, replace: [] }))
let maps
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

const { listRoutes, listRoads, listDetections } = vi.hoisted(() => ({
  listRoutes: vi.fn(), listRoads: vi.fn(), listDetections: vi.fn(),
}))
vi.mock('@/api/business', () => ({
  routesApi: { list: listRoutes },
  roadsApi: { list: listRoads },
  detectionsApi: { list: listDetections },
}))
vi.mock('vue-router', () => ({
  useRoute: () => ({ get query() { return rec.query } }),
  useRouter: () => ({ replace: (to) => { rec.replace.push(to) } }),
}))

import MapView from './MapView.vue'

const ROUTE_FOCUSED = {
  id: 3, code: 'R-003', name: 'G85 K12 上行巡检航线', road_id: 7, road_name: 'G85 渝昆高速 K12-K18',
  waypoint_count: 2, distance_km: 2.22, est_duration_min: 5,
  geometry: { type: 'LineString', coordinates: [[102.71, 25.04], [102.72, 25.05]] },
  waypoints: [
    { index: 0, lat: 25.04, lng: 102.71, action: 'home' },
    { index: 1, lat: 25.05, lng: 102.72, action: 'photo' },
  ],
}
const ROUTE_UNPLANNED = {
  id: 4, code: 'R-004', name: '历史台账航线', geometry: null, waypoints: null, waypoint_count: null,
}
const ROADS = [{
  id: 7, name: 'G85 渝昆高速 K12-K18',
  geometry: { type: 'LineString', coordinates: [[102.7, 25.03], [102.73, 25.06]] },
}]
const DETECTIONS = [{
  id: 11, cls: '纵向裂缝', level: 2, conf: 0.81,
  image: { gps_lat: 25.045, gps_lng: 102.715, url: '/uploads/frame-1.jpg' },
}]

const stubs = {
  'el-checkbox': {
    props: ['modelValue'], emits: ['update:modelValue'],
    template: '<label><input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" /><slot /></label>',
  },
  'el-button': {
    props: ['disabled', 'type', 'size', 'icon', 'link'],
    template: '<button type="button" :disabled="disabled"><slot /></button>',
  },
  'el-empty': { props: ['description'], template: '<div class="el-empty">{{ description }}</div>' },
}

const mountView = async (query = {}) => {
  rec.query = query
  const wrapper = mount(MapView, { global: { stubs } })
  await flushPromises()
  return wrapper
}

describe('MapView 地图看板', () => {
  beforeEach(() => {
    maps = makeTencentMapsFixture()
    vi.stubGlobal('TMap', maps.sdk)
    rec.replace.length = 0
    vi.clearAllMocks()
    listRoutes.mockResolvedValue([ROUTE_FOCUSED, ROUTE_UNPLANNED])
    listRoads.mockResolvedValue(ROADS)
    listDetections.mockResolvedValue(DETECTIONS)
  })

  it('绘制带几何的航线折线，未规划航线的空几何不绘制任何点位', async () => {
    const wrapper = await mountView()

    const routeLines = maps.paths('#20dfa1')
    expect(routeLines).toHaveLength(1)
    expect(routeLines[0].coordinates).toEqual([displayCoordinate(25.04, 102.71), displayCoordinate(25.05, 102.72)])
    expect(maps.paths('#1a73e8')).toHaveLength(1)
    expect(maps.points()).toHaveLength(1)
    expect(wrapper.text()).toContain('腾讯地图 · GCJ-02')

    const { click, geometry } = routeLines[0]
    click({ geometry, latLng: geometry.paths[0] })
    const popup = maps.map.popups[0].content
    expect(popup).toContain('G85 K12 上行巡检航线')
    expect(popup).toContain('航点数：2 个')
    expect(popup).toContain('里程：2.22 km')
    expect(popup).toContain('预计时长：5 min')
    expect(popup).toContain('关联路段：G85 渝昆高速 K12-K18')
    expect(popup).toContain('/routes?focus=3')
    expect(popup).toContain('打开航线规划')
    wrapper.unmount()
  })

  it('?route=3 聚焦该航线：定位到其范围并淡化路段、标注航点序号', async () => {
    const wrapper = await mountView({ route: '3' })

    expect(maps.map.fit).toHaveLength(1)
    const coords = maps.map.fit[0].bounds.points
    expect(coords).toContainEqual(displayCoordinate(25.04, 102.71))
    expect(coords).toContainEqual(displayCoordinate(25.05, 102.72))
    expect(coords).not.toContainEqual(displayCoordinate(25.06, 102.73))

    const roadLines = maps.paths('rgba(26,115,232,.22)')
    expect(roadLines).toHaveLength(1)
    expect(maps.paths('#20dfa1')[0].style.width).toBe(4)
    const labels = maps.points().map((n) => n.el.textContent).filter(Boolean)
    expect(labels).toEqual(['1', '2'])
    expect(wrapper.text()).toContain('已定位航线「G85 K12 上行巡检航线」')

    await wrapper.get('.map-toolbar button').trigger('click')
    expect(rec.replace).toEqual([{ query: {} }])
    wrapper.unmount()
  })

  it('未聚焦时不绘制航点序号，病害点保持原有渲染', async () => {
    const wrapper = await mountView()
    expect(maps.points().every((n) => n.el.textContent === '')).toBe(true)
    const detection = maps.points()[0]
    expect([detection.position.lat, detection.position.lng]).toEqual(displayCoordinate(25.045, 102.715))
    expect(detection.el.style.backgroundColor).toBe('rgb(230, 162, 60)')
    detection.el.click()
    expect(maps.map.popups[0].content).toContain('纵向裂缝')
    wrapper.unmount()
  })

  it('图层开关关闭后不再绘制该图层', async () => {
    const wrapper = await mountView()
    expect(maps.paths('#20dfa1')).toHaveLength(1)
    expect(maps.points()).toHaveLength(1)

    await wrapper.findAll('input[type="checkbox"]')[1].setValue(false)
    await flushPromises()
    expect(maps.paths('#20dfa1')).toHaveLength(0)
    expect(maps.paths('#1a73e8')).toHaveLength(1)

    await wrapper.findAll('input[type="checkbox"]')[0].setValue(false)
    await flushPromises()
    expect(maps.paths('#1a73e8')).toHaveLength(0)
    wrapper.unmount()
  })

  it('缺少腾讯地图 Key 时显示配置提示', async () => {
    vi.stubGlobal('TMap', undefined)
    vi.stubEnv('VITE_TENCENT_MAP_KEY', '')
    const wrapper = await mountView()

    expect(wrapper.get('[role="alert"]').text()).toContain('VITE_TENCENT_MAP_KEY')
    expect(maps.maps).toHaveLength(0)
    wrapper.unmount()
  })

  it('?detection=11 打开对应病害弹窗', async () => {
    const wrapper = await mountView({ detection: '11' })
    expect(maps.map.popups).toHaveLength(1)
    expect(maps.map.popups[0].content).toContain('纵向裂缝')
    expect(maps.map.fit[0].bounds.points).toEqual([displayCoordinate(25.045, 102.715)])
    wrapper.unmount()
  })

  it('?road=7 定位到该路段', async () => {
    const wrapper = await mountView({ road: '7' })
    expect(maps.map.fit[0].bounds.points).toEqual([displayCoordinate(25.03, 102.7), displayCoordinate(25.06, 102.73)])
    wrapper.unmount()
  })

  it('空数据时不做空集合定位并说明原因', async () => {
    listRoutes.mockResolvedValue([])
    listRoads.mockResolvedValue([])
    listDetections.mockResolvedValue([])
    const wrapper = await mountView()

    expect(maps.map.fit).toHaveLength(0)
    expect(maps.paths()).toHaveLength(0)
    expect(maps.points()).toHaveLength(0)
    expect(wrapper.get('.el-empty').text()).toContain('不做任何模拟生成')
    wrapper.unmount()
  })

  it('接口失败时给出可重试的错误提示', async () => {
    listRoutes.mockRejectedValue(new Error('boom'))
    const wrapper = await mountView()
    expect(wrapper.get('.map-error').text()).toContain('地图数据加载失败')
    wrapper.unmount()
  })
})
