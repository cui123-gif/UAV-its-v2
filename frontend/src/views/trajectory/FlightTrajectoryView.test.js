import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import L from 'leaflet'
import FlightTrajectoryView from './FlightTrajectoryView.vue'

L.Browser.svg = true

const { tasksApi, routesApi, roadsApi, detectionsApi } = vi.hoisted(() => ({
  tasksApi: { list: vi.fn(), get: vi.fn() },
  routesApi: { list: vi.fn() },
  roadsApi: { list: vi.fn() },
  detectionsApi: { list: vi.fn() },
}))
vi.mock('@/api/business', () => ({ tasksApi, routesApi, roadsApi, detectionsApi }))

const road = {
  id: 1, code: 'S001', name: '测试路段',
  geometry: { type: 'LineString', coordinates: [[102.72, 25.038], [102.725, 25.042]] },
}
const route = {
  id: 5, code: 'R005', name: '测试航线', road_id: 1, speed_ms: 5, est_duration_min: 3,
  waypoints: [
    { index: 0, lat: 25.039, lng: 102.721, alt_m: 40, action: 'transit', dwell_s: 0, note: '' },
    { index: 1, lat: 25.041, lng: 102.724, alt_m: 60, action: 'photo', dwell_s: 10, note: '拍照点' },
  ],
  geometry: { type: 'LineString', coordinates: [[102.721, 25.039], [102.724, 25.041]] },
}
const task = {
  id: 7, code: 'T20261216001', name: '裂缝巡检', status: 'completed', road_id: 1, route_id: 5,
  route_name: '测试航线', road_name: '测试路段', progress_percent: 100,
}
const detail = {
  ...task, route, road,
  images: [{ id: 11, filename: 'a.jpg', gps_lat: 25.0395, gps_lng: 102.722 }],
  stats: {},
}
const detection = {
  id: 9, cls_name: '路面裂缝', level: 3, conf: 0.9, road_name: '测试路段',
  image: { gps_lat: 25.04, gps_lng: 102.722, shoot_time: '2026-12-16T10:00:00' },
}

function mockApis() {
  tasksApi.list.mockResolvedValue({ items: [task] })
  routesApi.list.mockResolvedValue({ items: [route] })
  roadsApi.list.mockResolvedValue({ items: [road] })
  tasksApi.get.mockResolvedValue(detail)
  detectionsApi.list.mockResolvedValue({ items: [detection] })
}

describe('只读飞行轨迹查看', () => {
  it('按任务加载规划轨迹、病害点位并支持航点定位与按航线切换', async () => {
    mockApis()
    const wrapper = mount(FlightTrajectoryView)

    await vi.waitFor(() => expect(wrapper.text()).toContain('轨迹 2 个航点'))
    expect(wrapper.text()).toContain('40.0 ~ 60.0 m')
    expect(wrapper.text()).toContain('病害点位')
    expect(wrapper.find('button[aria-label="路面裂缝"]').exists()).toBe(true)
    expect(wrapper.get('.trajectory__readout').text()).toContain('1 / 2')

    const waypoints = wrapper.findAll('.trajectory__waypoint')
    expect(waypoints).toHaveLength(2)
    await waypoints[1].trigger('click')
    expect(wrapper.get('.trajectory__progress').text()).toBe('100%')
    expect(wrapper.get('.trajectory__readout').text()).toContain('2 / 2')
    expect(wrapper.get('.trajectory__readout').text()).toContain('拍照')
    expect(wrapper.get('.trajectory__readout').text()).toContain('60.0 m')

    await wrapper.findAll('.trajectory__modes button')[1].trigger('click')
    await vi.waitFor(() => expect(wrapper.text()).toContain('R005 · 测试航线'))
    expect(wrapper.find('button[aria-label="路面裂缝"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('回放为规划航线示意')
    wrapper.unmount()
  })
})
