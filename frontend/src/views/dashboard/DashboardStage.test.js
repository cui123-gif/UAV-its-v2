import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import DashboardStage from './DashboardStage.vue'

afterEach(() => vi.unstubAllGlobals())

function mockViewportSize(element, size) {
  Object.defineProperties(element, {
    clientWidth: { get: () => size.width, configurable: true },
    clientHeight: { get: () => size.height, configurable: true },
  })
}

describe('DashboardStage', () => {
  it('fits the fixed stage on both axes and preserves slotted elements through fullscreen changes', async () => {
    let onResize
    const observe = vi.fn()
    const disconnect = vi.fn()
    vi.stubGlobal('ResizeObserver', class {
      constructor(callback) { onResize = callback }
      observe = observe
      disconnect = disconnect
    })

    const wrapper = mount(DashboardStage, {
      props: { designWidth: 1920, designHeight: 1080 },
      slots: { default: '<button>巡检详情</button>' },
    })
    const slot = wrapper.get('button').element
    const canvas = wrapper.get('.dashboard-stage__canvas').element
    const size = { width: 1536, height: 900 }
    mockViewportSize(wrapper.element, size)

    expect(canvas.style.width).toBe('')
    expect(observe).not.toHaveBeenCalled()

    await wrapper.setProps({ expanded: true })
    expect(canvas.style.width).toBe('1920px')
    expect(canvas.style.height).toBe('1080px')
    expect(canvas.style.getPropertyValue('--stage-scale')).toBe('0.8')
    expect(observe).toHaveBeenCalledWith(wrapper.element)

    size.width = 2560
    size.height = 1080
    onResize()
    await nextTick()
    expect(canvas.style.getPropertyValue('--stage-scale')).toBe('1')

    await wrapper.setProps({ expanded: false })
    expect(wrapper.get('button').element).toBe(slot)
    expect(canvas.style.width).toBe('')
    expect(disconnect).toHaveBeenCalledOnce()
    wrapper.unmount()
  })

  it('scales the 21:9 4K canvas by default and preserves the aspect ratio', async () => {
    let onResize
    const observe = vi.fn()
    vi.stubGlobal('ResizeObserver', class {
      constructor(callback) { onResize = callback }
      observe = observe
      disconnect = vi.fn()
    })

    const wrapper = mount(DashboardStage, { slots: { default: '<span>大屏</span>' } })
    const canvas = wrapper.get('.dashboard-stage__canvas').element
    mockViewportSize(wrapper.element, { width: 2560, height: 1080 })

    await wrapper.setProps({ expanded: true })
    expect(canvas.style.width).toBe('5120px')
    expect(canvas.style.height).toBe('2160px')
    expect(canvas.style.getPropertyValue('--stage-scale')).toBe('0.5')

    mockViewportSize(wrapper.element, { width: 5120, height: 2160 })
    onResize()
    await nextTick()
    expect(canvas.style.getPropertyValue('--stage-scale')).toBe('1')
    wrapper.unmount()
  })

  it('updates with a window resize when ResizeObserver is unavailable', async () => {
    vi.stubGlobal('ResizeObserver', undefined)
    const removeListener = vi.spyOn(window, 'removeEventListener')
    const wrapper = mount(DashboardStage, { props: { designWidth: 1920, designHeight: 1080 } })
    const canvas = wrapper.get('.dashboard-stage__canvas').element
    const size = { width: 1920, height: 0 }
    mockViewportSize(wrapper.element, size)

    await wrapper.setProps({ expanded: true })
    expect(canvas.style.visibility).toBe('hidden')

    size.height = 540
    window.dispatchEvent(new Event('resize'))
    await nextTick()
    expect(canvas.style.visibility).toBe('')
    expect(canvas.style.getPropertyValue('--stage-scale')).toBe('0.5')

    wrapper.unmount()
    expect(removeListener).toHaveBeenCalledWith('resize', expect.any(Function))
  })
})
