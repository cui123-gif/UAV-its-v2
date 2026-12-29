import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import InspectionOrbit from './InspectionOrbit.vue'

const items = [
  { key: 'roads', label: '在册路段', value: 0, unit: '段' },
  { key: 'tasks', label: '巡检任务', value: null, unit: '项' },
  { key: 'detections', label: '检出病害', value: 1268, unit: '处' },
]

describe('巡检指标环绕场景', () => {
  it('允许停用动效后依然选中并将指标移至前方，且区分零与缺失数据', async () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    const orbit = mount(InspectionOrbit, { props: { items, motion: false } })

    expect(orbit.get('[aria-live="polite"]').text()).toContain('0')
    const tasks = orbit.get('button[aria-label="聚焦巡检任务"]')
    await tasks.trigger('click')
    expect(orbit.emitted('select')).toEqual([['tasks']])
    await orbit.setProps({ selected: 'tasks' })
    expect(tasks.attributes('aria-pressed')).toBe('true')
    expect(tasks.attributes('data-depth')).toBe('front')
    expect(orbit.get('[aria-live="polite"]').text()).toContain('—')

    await orbit.setProps({ selected: 'detections', demo: true })
    expect(orbit.get('[aria-live="polite"]').text()).toContain('1,268')
    expect(orbit.text()).toContain('演示指标')
    orbit.unmount()
  })

  it('把后方指标沿轨道移至前方，并能暂停连续帧', async () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
    const scheduled = new Map()
    let id = 0
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((callback) => {
      scheduled.set(++id, callback)
      return id
    })
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation((id) => scheduled.delete(id))
    const orbit = mount(InspectionOrbit, { props: { items } })
    const detections = orbit.get('button[aria-label="聚焦检出病害"]')
    expect(detections.attributes('data-depth')).toBe('back')

    await detections.trigger('click')
    await orbit.setProps({ selected: 'detections' })
    for (let time = 0; time <= 450; time += 50) {
      const callbacks = [...scheduled.values()]
      scheduled.clear()
      callbacks.forEach((callback) => callback(time))
    }
    await orbit.vm.$nextTick()
    expect(detections.attributes('data-depth')).toBe('front')
    expect(scheduled.size).toBe(1)

    await orbit.setProps({ motion: false })
    expect(scheduled.size).toBe(0)
    expect(orbit.text()).toContain('动效已暂停')
    orbit.unmount()
  })
})
