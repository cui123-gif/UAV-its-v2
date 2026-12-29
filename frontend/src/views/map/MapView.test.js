import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const { createMap, listRoutes, listRoads, listDetections } = vi.hoisted(() => ({
  createMap: vi.fn(), listRoutes: vi.fn(), listRoads: vi.fn(), listDetections: vi.fn(),
}))
vi.mock('@/utils/imageryMap', () => ({ createImageryMap: createMap }))
vi.mock('@/api/business', () => ({
  routesApi: { list: listRoutes }, roadsApi: { list: listRoads }, detectionsApi: { list: listDetections },
}))
vi.mock('vue-router', () => ({
  useRoute: () => ({ query: {} }), useRouter: () => ({ replace: vi.fn() }),
}))

import MapView from './MapView.vue'

let map
function layer() { return { entries: [], set(entries) { this.entries = entries } } }
const stubs = {
  'el-checkbox': { props: ['modelValue'], emits: ['update:modelValue'], template: '<label><input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" /><slot /></label>' },
  'el-button': { props: ['disabled'], template: '<button type="button" :disabled="disabled"><slot /></button>' },
  'el-input': { props: ['modelValue', 'placeholder'], emits: ['update:modelValue', 'clear'], template: '<input :value="modelValue" :placeholder="placeholder" @input="$emit(\'update:modelValue\', $event.target.value)" />' },
  'el-empty': { props: ['description'], template: '<div>{{ description }}</div>' },
}

beforeEach(() => {
  vi.clearAllMocks()
  map = {
    layers: [], fit: vi.fn(), closePopup: vi.fn(), openPopup: vi.fn(), destroy: vi.fn(),
    makeLineLayer() { const result = layer(); this.layers.push(result); return result },
    makePointLayer() { const result = layer(); this.layers.push(result); return result },
  }
  createMap.mockReturnValue(map)
  listRoutes.mockResolvedValue([{
    id: 3, code: 'R-003', name: '巡检航线', waypoint_count: 2, distance_km: 2.22,
    geometry: { type: 'LineString', coordinates: [[102.71, 25.04], [102.72, 25.05]] },
    waypoints: [{ lat: 25.04, lng: 102.71 }, { lat: 25.05, lng: 102.72 }],
  }])
  listRoads.mockResolvedValue([{ id: 7, name: '测试路段', geometry: { type: 'LineString', coordinates: [[102.7, 25.03], [102.73, 25.06]] } }])
  listDetections.mockResolvedValue([{ id: 11, cls_name: '纵向裂缝', level: 2, image: { gps_lat: 25.045, gps_lng: 102.715 } }])
})

describe('Leaflet GIS 地图', () => {
  it('按 WGS-84 原始坐标绘制路段、航线和病害点', async () => {
    const wrapper = mount(MapView, { global: { stubs } })
    await flushPromises()
    expect(createMap).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ zoom: 11 }))
    expect(wrapper.text()).toContain('Leaflet 卫星影像 · WGS-84')
    expect(map.layers[0].entries[0].points).toEqual([{ lat: 25.03, lng: 102.7 }, { lat: 25.06, lng: 102.73 }])
    expect(map.layers[1].entries[0].points).toEqual([{ lat: 25.04, lng: 102.71 }, { lat: 25.05, lng: 102.72 }])
    expect(map.layers[3].entries[0].point).toEqual({ lat: 25.045, lng: 102.715 })
    wrapper.unmount()
    expect(map.destroy).toHaveBeenCalled()
  })

  it('关闭航线图层后保留其他数据', async () => {
    const wrapper = mount(MapView, { global: { stubs } })
    await flushPromises()
    await wrapper.findAll('.map-layers input')[1].setValue(false)
    expect(map.layers[1].entries).toEqual([])
    expect(map.layers[0].entries).toHaveLength(1)
    expect(map.layers[3].entries).toHaveLength(1)
    wrapper.unmount()
  })
})
