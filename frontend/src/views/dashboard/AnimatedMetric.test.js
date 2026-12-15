// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import AnimatedMetric from './AnimatedMetric.vue'

afterEach(() => vi.unstubAllGlobals())

function setupMotion(matches = false) {
  let id = 0
  const frames = new Map()
  const media = new EventTarget()
  media.matches = matches
  vi.stubGlobal('matchMedia', () => media)
  vi.stubGlobal('requestAnimationFrame', (callback) => {
    id += 1
    frames.set(id, callback)
    return id
  })
  vi.stubGlobal('cancelAnimationFrame', (frameId) => frames.delete(frameId))
  return {
    frames,
    media,
    async advance(time) {
      const callbacks = [...frames.values()]
      frames.clear()
      callbacks.forEach((callback) => callback(time))
      await nextTick()
    },
  }
}

it('eases from the current reading while exposing only the exact value to assistive technology', async () => {
  const { advance, frames } = setupMotion()
  const wrapper = mount(AnimatedMetric, { props: { value: 1000 } })
  const visible = wrapper.get('[aria-hidden="true"]')
  try {
    expect(visible.text()).toBe('1,000')

    await wrapper.setProps({ value: 2000 })
    await advance(0)
    await advance(120)
    const middle = Number(visible.text().replaceAll(',', ''))
    expect(middle).toBeGreaterThan(1000)
    expect(middle).toBeLessThan(2000)
    expect(wrapper.get('.animated-metric__target').text()).toBe('2,000')

    await wrapper.setProps({ value: 1500 })
    await advance(140)
    expect(Number(visible.text().replaceAll(',', ''))).toBe(middle)
    await advance(1000)
    expect(visible.text()).toBe('1,500')

    await wrapper.setProps({ value: null })
    expect(visible.text()).toBe('—')
    expect(wrapper.get('.animated-metric__target').text()).toBe('数据暂不可用')
    expect(frames.size).toBe(0)
  } finally {
    wrapper.unmount()
  }
})

it('cancels pending frames when either reduced motion or the screen pause setting takes effect', async () => {
  const { frames, media } = setupMotion(true)
  const wrapper = mount(AnimatedMetric, { props: { value: 1 } })
  const visible = wrapper.get('[aria-hidden="true"]')
  try {
    await wrapper.setProps({ value: 2 })
    expect(visible.text()).toBe('2')
    expect(frames.size).toBe(0)

    media.matches = false
    media.dispatchEvent(new Event('change'))
    await wrapper.setProps({ value: 3 })
    expect(frames.size).toBe(1)

    await wrapper.setProps({ motion: false })
    expect(visible.text()).toBe('3')
    expect(frames.size).toBe(0)

    await wrapper.setProps({ value: 4, motion: true })
    expect(frames.size).toBe(1)
  } finally {
    wrapper.unmount()
  }
  expect(frames.size).toBe(0)
})
