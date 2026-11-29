import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import { displayCoordinate, makeTencentMapsFixture } from '@/utils/tencentMapFixture'

let maps
afterEach(() => vi.unstubAllGlobals())

const { list, create, update, remove, get, kml } = vi.hoisted(() => ({
  list: vi.fn(), create: vi.fn(), update: vi.fn(), remove: vi.fn(), get: vi.fn(), kml: vi.fn(),
}))
vi.mock('@/api/business', () => ({ routesApi: { list, create, update, remove, get, kml } }))
vi.mock('element-plus', () => ({
  ElMessage: { success: vi.fn(), warning: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

import RoutePlanner from './RoutePlanner.vue'

const stubs = {
  'el-form': { template: '<form><slot /></form>' },
  'el-form-item': { props: ['label'], template: '<div class="fi"><span>{{ label }}</span><slot /></div>' },
  'el-input': {
    props: ['modelValue'], emits: ['update:modelValue'],
    template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
  'el-input-number': {
    props: ['modelValue'], emits: ['update:modelValue'],
    template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
  'el-select': {
    props: ['modelValue'], emits: ['update:modelValue', 'change'],
    template: '<select :value="modelValue" @change="$emit(\'update:modelValue\', $event.target.value);$emit(\'change\', $event.target.value)"><slot /></select>',
  },
  'el-option': { props: ['label', 'value'], template: '<option :value="value">{{ label }}</option>' },
  'el-button': {
    props: ['disabled', 'type', 'loading', 'size'],
    template: '<button type="button" :disabled="disabled"><slot /></button>',
  },
}

const routePolylines = () => maps.paths('#20dfa1')
const clickMap = async (points) => {
  for (const { lat, lng } of points) maps.clickMap(lat, lng)
  await flushPromises()
}

describe('RoutePlanner 地图航点规划', () => {
  beforeEach(() => {
    maps = makeTencentMapsFixture()
    vi.stubGlobal('TMap', maps.sdk)
    vi.clearAllMocks()
    create.mockResolvedValue({ id: 91, code: 'R-091' })
    update.mockResolvedValue({ id: 7, code: 'R-007' })
  })

  it('点击地图追加航点，并按存储坐标重绘折线', async () => {
    const wrapper = mount(RoutePlanner, { props: { canWrite: true }, global: { stubs } })
    await flushPromises()

    expect(routePolylines()).toHaveLength(0)
    expect(maps.points()).toHaveLength(0)
    expect(maps.map.fit).toHaveLength(0)
    expect(wrapper.text()).toContain('在地图上依次单击添加航点')

    await clickMap([{ lat: 25.04, lng: 102.71 }, { lat: 25.05, lng: 102.71 }])

    expect(wrapper.vm.waypoints.map((w) => [w.lat, w.lng]))
      .toEqual([[25.04, 102.71], [25.05, 102.71]])
    expect(routePolylines()).toHaveLength(1)
    expect(routePolylines()[0].coordinates).toEqual([displayCoordinate(25.04, 102.71), displayCoordinate(25.05, 102.71)])
    expect(maps.points()).toHaveLength(2)
    expect(maps.points()[1].el.textContent).toBe('2')
    expect(maps.points()[0].el.style.cursor).toBe('grab')

    wrapper.unmount()
    expect(maps.map.destroyed).toBe(true)
  })

  it('腾讯底图使用 GCJ-02，航点坐标换算回 WGS-84 保存', async () => {
    const wrapper = mount(RoutePlanner, { props: { canWrite: true }, global: { stubs } })
    await flushPromises()
    expect(maps.map.options.center.getLat()).toBeCloseTo(25.037024196, 8)
    expect(maps.map.options.center.getLng()).toBeCloseTo(102.711437175, 8)

    maps.map.listeners.click({ latLng: new maps.sdk.LatLng(25.037024196, 102.711437175) })
    const [wp] = wrapper.vm.waypoints
    expect(wp.lat).toBeCloseTo(25.04, 6)
    expect(wp.lng).toBeCloseTo(102.71, 6)
    expect(wrapper.text()).toContain('腾讯地图 · GCJ-02')
    wrapper.unmount()
  })

  it('里程按球面距离实时估算，1° 纬度约 111 km', async () => {
    const wrapper = mount(RoutePlanner, { props: { canWrite: true }, global: { stubs } })
    await flushPromises()
    await clickMap([{ lat: 30, lng: 100 }, { lat: 31, lng: 100 }])

    expect(Math.abs(wrapper.vm.distanceKm - 111.19)).toBeLessThan(1)
    expect(wrapper.text()).toContain('111.')
    expect(wrapper.vm.durationMin).toBeNull()
    wrapper.vm.form.speed_ms = 8
    await flushPromises()
    // 111.19 km / 8 m/s ≈ 231.7 min → 向上取整 232
    expect(wrapper.vm.durationMin).toBe(232)
    wrapper.unmount()
  })

  it('航点不足 2 个时禁止保存并给出原因', async () => {
    const wrapper = mount(RoutePlanner, { props: { canWrite: true }, global: { stubs } })
    await flushPromises()
    wrapper.vm.form.code = 'R-001'
    wrapper.vm.form.name = 'G85 上行巡检航线'
    await flushPromises()

    expect(wrapper.text()).toContain('至少需要 2 个航点才能保存')
    expect(wrapper.get('[data-testid="route-save"]').attributes('disabled')).toBeDefined()

    await wrapper.get('[data-testid="route-save"]').trigger('click')
    await flushPromises()
    expect(create).not.toHaveBeenCalled()
    expect(wrapper.emitted('saved')).toBeUndefined()
    wrapper.unmount()
  })

  it('保存提交契约字段，不提交服务端派生值', async () => {
    const wrapper = mount(RoutePlanner, { props: { canWrite: true }, global: { stubs } })
    await flushPromises()
    wrapper.vm.form.code = ' R-091 '
    wrapper.vm.form.name = 'G85 上行巡检航线'
    wrapper.vm.form.altitude_m = 80
    wrapper.vm.form.speed_ms = 8
    await clickMap([{ lat: 25.04, lng: 102.71 }, { lat: 25.05, lng: 102.71 }])
    wrapper.vm.waypoints[1].action = 'photo'
    wrapper.vm.waypoints[1].dwell_s = 5
    wrapper.vm.waypoints[1].note = '桥面'
    await flushPromises()

    await wrapper.get('[data-testid="route-save"]').trigger('click')
    await flushPromises()

    expect(create).toHaveBeenCalledTimes(1)
    const body = create.mock.calls[0][0]
    expect(body.code).toBe('R-091')
    expect(body.name).toBe('G85 上行巡检航线')
    expect(body.road_id).toBeNull()
    expect(body.altitude_m).toBe(80)
    expect(body.speed_ms).toBe(8)
    expect(body.remark).toBeNull()
    expect(Object.keys(body).sort())
      .toEqual(['altitude_m', 'code', 'name', 'remark', 'road_id', 'speed_ms', 'waypoints'])
    expect(body.waypoints).toHaveLength(2)
    expect(Object.keys(body.waypoints[1]).sort())
      .toEqual(['action', 'alt_m', 'dwell_s', 'lat', 'lng', 'note'])
    expect(body.waypoints[1]).toMatchObject({ action: 'photo', dwell_s: 5, note: '桥面' })
    expect(body.waypoints[0].alt_m).toBe(80)
    expect(wrapper.emitted('saved')?.[0]).toEqual([{ id: 91, code: 'R-091' }])
    wrapper.unmount()
  })

  it('编辑已有航线走 update，并可下载 KML', async () => {
    const route = {
      id: 7, code: 'R-007', name: '既有航线', road_id: 3, altitude_m: 80, speed_ms: 8,
      distance_km: 4.32, est_duration_min: 10, waypoint_count: 2, remark: '',
      waypoints: [
        { index: 0, lat: 25.04, lng: 102.71, alt_m: 80, action: 'home', dwell_s: 0, note: null },
        { index: 1, lat: 25.05, lng: 102.72, alt_m: 80, action: 'photo', dwell_s: 5, note: '桥面' },
      ],
    }
    const wrapper = mount(RoutePlanner, { props: { route, canWrite: true }, global: { stubs } })
    await flushPromises()

    expect(wrapper.vm.waypoints).toHaveLength(2)
    expect(wrapper.vm.waypoints[1].note).toBe('桥面')
    expect(wrapper.vm.waypoints[1].action).toBe('photo')
    expect(wrapper.text()).not.toContain('台账值')

    await wrapper.get('[data-testid="route-save"]').trigger('click')
    await flushPromises()
    expect(update).toHaveBeenCalledTimes(1)
    expect(update.mock.calls[0][0]).toBe(7)
    expect(update.mock.calls[0][1].waypoints).toHaveLength(2)
    expect('distance_km' in update.mock.calls[0][1]).toBe(false)

    URL.createObjectURL = vi.fn(() => 'blob:kml')
    URL.revokeObjectURL = vi.fn()
    const clicked = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    kml.mockResolvedValue(new Blob(['<kml />'], { type: 'application/vnd.google-earth.kml+xml' }))
    const kmlButton = wrapper.get('[data-testid="route-kml"]')
    await kmlButton.trigger('click')
    await flushPromises()
    expect(kml).toHaveBeenCalledWith(7)
    expect(clicked).toHaveBeenCalledTimes(1)
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:kml')

    wrapper.unmount()
  })

  it('未规划航点的历史台账仍展示服务端既有里程与时长', async () => {
    const route = { id: 8, code: 'R-008', name: '历史航线', waypoints: null, distance_km: 6.4, est_duration_min: 15, waypoint_count: null }
    const wrapper = mount(RoutePlanner, { props: { route, canWrite: true }, global: { stubs } })
    await flushPromises()

    expect(wrapper.vm.waypoints).toEqual([])
    expect(wrapper.text()).toContain('台账值（未规划航点）')
    expect(wrapper.text()).toContain('6.4')
    expect(wrapper.text()).toContain('在地图上依次单击添加航点')
    expect(routePolylines()).toHaveLength(0)
    wrapper.unmount()
  })

  it('点击航点可编辑、排序与删除', async () => {
    const roads = [{ id: 3, name: 'G85 渝昆高速', geometry: { type: 'LineString', coordinates: [[102.7, 25.03], [102.72, 25.05]] } }]
    const wrapper = mount(RoutePlanner, { props: { canWrite: true, roads }, global: { stubs } })
    await flushPromises()
    await clickMap([
      { lat: 25.04, lng: 102.71 }, { lat: 25.05, lng: 102.71 }, { lat: 25.06, lng: 102.71 },
    ])

    maps.points().at(-1).el.click()
    await flushPromises()
    expect(wrapper.vm.selected).toBe(2)
    expect(wrapper.text()).toContain('终点')

    const editor = wrapper.get('.planner__editor')
    await editor.find('button.danger').trigger('click')
    await flushPromises()
    expect(wrapper.vm.waypoints).toHaveLength(2)
    expect(wrapper.vm.selected).toBeNull()

    wrapper.vm.selected = 1
    await flushPromises()
    const second = wrapper.vm.waypoints[1].lat
    await wrapper.get('.planner__editor-actions button:not(.danger)').trigger('click')
    await flushPromises()
    expect(wrapper.vm.waypoints[0].lat).toBe(second)
    expect(wrapper.vm.selected).toBe(0)

    await wrapper.get('[data-testid="route-save"]').trigger('click')
    await flushPromises()
    expect(wrapper.vm.waypoints.map((w) => w.lat)).toEqual([25.05, 25.04])
    wrapper.unmount()
  })

  it('从路段线形反向生成可编辑航点，并保留已有草稿', async () => {
    const roads = [{ id: 3, geometry: { type: 'LineString', coordinates: [
      [102.7, 25], [102.71, 25], [102.71, 25.01],
    ] } }]
    const route = { road_id: 3, altitude_m: 80 }
    const wrapper = mount(RoutePlanner, { props: { canWrite: true, roads, route }, global: { stubs } })
    await wrapper.get('[data-testid="route-generate-reverse"]').trigger('click')

    expect(wrapper.vm.payload().waypoints).toEqual([
      { lng: 102.71, lat: 25.01, alt_m: 80, action: 'transit', dwell_s: 0, note: null },
      { lng: 102.71, lat: 25, alt_m: 80, action: 'transit', dwell_s: 0, note: null },
      { lng: 102.7, lat: 25, alt_m: 80, action: 'transit', dwell_s: 0, note: null },
    ])
    expect(wrapper.get('[data-testid="route-generate-forward"]').element.disabled).toBe(true)
    wrapper.unmount()
  })

  it('关联路段几何以灰色虚线参考绘制，只读账号不可加点', async () => {
    const roads = [{ id: 3, name: 'G85 渝昆高速', geometry: { type: 'LineString', coordinates: [[102.7, 25.03], [102.72, 25.05]] } }]
    const wrapper = mount(RoutePlanner, { props: { canWrite: false, roads }, global: { stubs } })
    await flushPromises()
    wrapper.vm.form.road_id = 3
    await flushPromises()

    const guide = maps.paths('#8fa7bd')
    expect(guide).toHaveLength(1)
    expect(guide[0].coordinates).toEqual([displayCoordinate(25.03, 102.7), displayCoordinate(25.05, 102.72)])
    expect(guide[0].style.dashArray).toEqual([6, 6])

    maps.clickMap(25.04, 102.71)
    await flushPromises()
    expect(wrapper.vm.waypoints).toHaveLength(0)
    expect(wrapper.text()).toContain('当前账号为只读')
    expect(wrapper.text()).toContain('当前账号为只读，无法保存航线')

    await wrapper.get('[data-testid="route-save"]').trigger('click')
    await flushPromises()
    expect(create).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('拖动航点即时更新坐标与统计，且不中断拖拽', async () => {
    const wrapper = mount(RoutePlanner, { props: { canWrite: true }, global: { stubs } })
    await flushPromises()
    expect(maps.map.fit).toHaveLength(0)
    await clickMap([{ lat: 25.04, lng: 102.71 }, { lat: 25.05, lng: 102.71 }])
    const marker = maps.points().at(-1)
    const before = maps.map.points.length
    maps.pointer(marker, 'pointerdown', 25.05, 102.71)
    expect(maps.map.draggable).toBe(false)
    maps.pointer(marker, 'pointermove', 25.06, 102.71)
    await flushPromises()
    expect(wrapper.vm.waypoints[1].lat).toBe(25.06)
    expect(wrapper.vm.distanceKm).toBeCloseTo(2.22, 2)
    expect(maps.map.points).toHaveLength(before)
    expect(maps.points()).toHaveLength(2)
    expect(routePolylines()[0].coordinates[1]).toEqual(displayCoordinate(25.06, 102.71))

    maps.pointer(marker, 'pointerup', 25.06, 102.71)
    await flushPromises()
    expect(maps.map.draggable).toBe(true)
    expect(maps.points()).toHaveLength(2)

    await wrapper.get('.planner__tools button:nth-child(1)').trigger('click')
    await flushPromises()
    expect(wrapper.vm.waypoints).toHaveLength(1)
    await wrapper.get('.planner__tools button:nth-child(2)').trigger('click')
    await flushPromises()
    expect(wrapper.vm.waypoints).toHaveLength(0)
    wrapper.unmount()
  })
})
