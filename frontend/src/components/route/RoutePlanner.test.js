import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const { createMap, createRoute, updateRoute } = vi.hoisted(() => ({
  createMap: vi.fn(), createRoute: vi.fn(), updateRoute: vi.fn(),
}))
vi.mock('@/utils/imageryMap', () => ({ createImageryMap: createMap }))
vi.mock('@/api/business', () => ({
  routesApi: { create: createRoute, update: updateRoute },
  roadsApi: { create: vi.fn(), update: vi.fn() },
}))
vi.mock('element-plus', () => ({ ElMessage: { success: vi.fn(), warning: vi.fn(), error: vi.fn() } }))

import RoutePlanner from './RoutePlanner.vue'

let map
function layer() { return { entries: [], set(entries) { this.entries = entries } } }
const stubs = {
  'el-form': { template: '<form><slot /></form>' },
  'el-form-item': { props: ['label'], template: '<div><span>{{ label }}</span><slot /></div>' },
  'el-input': { props: ['modelValue'], emits: ['update:modelValue'], template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />' },
  'el-input-number': { props: ['modelValue'], emits: ['update:modelValue'], template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />' },
  'el-select': { props: ['modelValue'], emits: ['update:modelValue'], template: '<select :value="modelValue" @change="$emit(\'update:modelValue\', $event.target.value)"><slot /></select>' },
  'el-option': { props: ['label', 'value'], template: '<option :value="value">{{ label }}</option>' },
  'el-button': { props: ['disabled'], template: '<button type="button" :disabled="disabled"><slot /></button>' },
  'el-checkbox': { props: ['modelValue'], emits: ['update:modelValue'], template: '<label><input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" /><slot /></label>' },
}

beforeEach(() => {
  vi.clearAllMocks()
  map = {
    lines: [], points: [], fit: vi.fn(), destroy: vi.fn(),
    makeLineLayer() { const result = layer(); this.lines.push(result); return result },
    makePointLayer() { const result = layer(); this.points.push(result); return result },
  }
  createMap.mockReturnValue(map)
  createRoute.mockResolvedValue({ id: 91, code: 'R-091' })
  updateRoute.mockResolvedValue({ id: 7, code: 'R-007' })
})

describe('Leaflet 航点规划', () => {
  it('地图点击以 WGS-84 保存航点并绘制折线', async () => {
    const wrapper = mount(RoutePlanner, { props: { canWrite: true }, global: { stubs } })
    await flushPromises()
    expect(wrapper.text()).toContain('Leaflet 卫星影像 · WGS-84')
    const click = createMap.mock.calls[0][1].onClick
    click({ lat: 25.04, lng: 102.71 })
    click({ lat: 25.05, lng: 102.72 })
    await flushPromises()
    expect(wrapper.vm.waypoints.map(({ lat, lng }) => [lat, lng])).toEqual([[25.04, 102.71], [25.05, 102.72]])
    expect(map.lines[1].entries[0].points.map(({ lat, lng }) => [lat, lng]))
      .toEqual([[25.04, 102.71], [25.05, 102.72]])
    wrapper.unmount()
    expect(map.destroy).toHaveBeenCalled()
  })

  it('没有编辑权限时点击地图不追加航点', async () => {
    const wrapper = mount(RoutePlanner, { props: { canWrite: false }, global: { stubs } })
    await flushPromises()
    createMap.mock.calls[0][1].onClick({ lat: 25.04, lng: 102.71 })
    await flushPromises()
    expect(wrapper.vm.waypoints).toHaveLength(0)
    wrapper.unmount()
  })
})
