import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import L from 'leaflet'
import ScreenMap from './ScreenMap.vue'

L.Browser.svg = true

const point = { id: 21, title: '路面裂缝', lat: 25.039, lng: 102.721, level: 3 }

describe('只读大屏巡检空间态势', () => {
  it('缺失坐标的检测记录不会成为地图点位', () => {
    const map = mount(ScreenMap, {
      props: { points: [{ id: 13, title: '无坐标的检测', lat: null, lng: null }] },
    })

    expect(map.text()).toContain('暂无可定位的数据')
    expect(map.find('button[aria-label="无坐标的检测"]').exists()).toBe(false)
    map.unmount()
  })

  it('选择点位将原始记录交给大屏并随图层切换隐藏详情', async () => {
    const map = mount(ScreenMap, { props: { points: [point] } })

    await map.get('button[aria-label="路面裂缝"]').trigger('click')
    expect(map.emitted('select')).toEqual([[point]])

    await map.setProps({ selectedId: 21 })
    expect(map.get('button[aria-label="路面裂缝"]').attributes('aria-pressed')).toBe('true')
    expect(map.text()).toContain('25.03900°N')

    await map.get('button[aria-label="病害点"]').trigger('click')
    expect(map.find('button[aria-label="路面裂缝"]').exists()).toBe(false)
    expect(map.text()).not.toContain('25.03900°N')
    map.unmount()
  })

  it('可逐条查看同一位置的病害，避免重复点互相覆盖', async () => {
    const secondPoint = { ...point, id: 22, title: '路面坑槽' }
    const map = mount(ScreenMap, { props: { points: [point, secondPoint] } })

    await map.get('button[aria-label="路面裂缝等 2 个同位置检测点"]').trigger('click')
    expect(map.emitted('select')).toEqual([[point]])

    await map.setProps({ selectedId: 21 })
    await map.get('button[aria-label="下一条同位置记录"]').trigger('click')
    expect(map.emitted('select')).toEqual([[point], [secondPoint]])
    map.unmount()
  })

  it('大屏从近期动态锁定点位时可重新打开病害图层', async () => {
    const map = mount(ScreenMap, { props: { points: [point] } })

    await map.get('button[aria-label="病害点"]').trigger('click')
    expect(map.get('button[aria-label="病害点"]').attributes('aria-pressed')).toBe('false')

    await map.setProps({ selectedId: 21 })
    expect(map.get('button[aria-label="病害点"]').attributes('aria-pressed')).toBe('true')
    expect(map.get('button[aria-label="路面裂缝"]').attributes('aria-pressed')).toBe('true')
    map.unmount()
  })

  it('可显示航线轨迹与回放位置，关闭轨迹图层后隐藏回放点', async () => {
    const track = [
      { lat: 25.039, lng: 102.721, alt_m: 40 },
      { lat: 25.041, lng: 102.724, alt_m: 60 },
    ]
    const map = mount(ScreenMap, {
      props: { track, trackPoint: { lat: 25.04, lng: 102.7225, alt_m: 50 } },
    })

    expect(map.text()).toContain('轨迹 2 航点')
    expect(map.find('[aria-label="轨迹当前位置"]').exists()).toBe(true)
    expect(map.get('button[aria-label="轨迹"]').attributes('aria-pressed')).toBe('true')

    await map.get('button[aria-label="轨迹"]').trigger('click')
    expect(map.get('button[aria-label="轨迹"]').attributes('aria-pressed')).toBe('false')
    expect(map.find('[aria-label="轨迹当前位置"]').exists()).toBe(false)
    expect(map.text()).toContain('当前图层暂无可显示数据')
    map.unmount()
  })
})
