import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import AerialInspectionScene from './AerialInspectionScene.vue'

describe('AerialInspectionScene', () => {
  it('labels simulated telemetry and exposes interactive layer controls', async () => {
    const wrapper = mount(AerialInspectionScene, {
      props: {
        sceneMode: 'demo', playing: true, showDetections: true,
        telemetry: { altitude: 86, speed: 12.4, battery: 78, heading: 126 },
        routePoints: [{ x: 0.2, y: 0.8 }, { x: 0.7, y: 0.2 }],
        detections: [{ id: 1, x: 0.45, y: 0.36, w: 0.16, h: 0.12, label: '路面损坏', confidence: 0.91 }],
      },
    })

    expect(wrapper.text()).toContain('场景演示')
    expect(wrapper.text()).toContain('路面损坏')
    await wrapper.get('[aria-label="暂停巡检动画"]').trigger('click')
    expect(wrapper.emitted('update:playing')?.[0]).toEqual([false])
  })

  it('opens video inspection from the real drone without hijacking detection clicks', async () => {
    const wrapper = mount(AerialInspectionScene, {
      props: {
        sceneMode: 'demo', playing: true, showDetections: true,
        telemetry: { altitude: 86, speed: 12.4, battery: 78, heading: 126 },
        detections: [{ id: 1, x: 0.45, y: 0.36, w: 0.16, h: 0.12, label: '路面损坏', confidence: 0.91 }],
      },
    })

    const drone = wrapper.get('[aria-label="进入无人机视频识别检测"]')
    expect(drone.element.tagName).toBe('BUTTON')
    expect(drone.find('img').attributes('alt')).toContain('真实无人机')

    await wrapper.get('.detection-box').trigger('click')
    expect(wrapper.emitted('select-detection')).toHaveLength(1)
    expect(wrapper.emitted('open-inspection')).toBeUndefined()

    await drone.trigger('click')
    expect(wrapper.emitted('open-inspection')).toHaveLength(1)
  })
})
