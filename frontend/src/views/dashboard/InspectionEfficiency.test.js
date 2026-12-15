import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import InspectionEfficiency from './InspectionEfficiency.vue'

it('shows completion and closure against their own denominators', () => {
  const wrapper = mount(InspectionEfficiency, {
    props: { tasks: 50, completed: 0, orders: 42, closed: 31 },
  })

  const meters = wrapper.findAll('[role="meter"]')
  expect(meters.map(meter => meter.attributes('aria-valuenow'))).toEqual(['0', '73.8'])
  expect(wrapper.text()).toContain('0 / 50 项')
  expect(wrapper.text()).toContain('31 / 42 单')
  wrapper.unmount()
})

it('shows unavailable rather than presenting an invalid rate', async () => {
  const wrapper = mount(InspectionEfficiency, {
    props: { tasks: 0, completed: 0, orders: 5, closed: 7, motion: false },
  })

  expect(wrapper.findAll('[role="meter"]')).toHaveLength(0)
  expect(wrapper.findAll('.efficiency-value').map(value => value.text())).toEqual(['—', '—'])
  expect(wrapper.classes()).toContain('efficiency-gauges--static')

  await wrapper.setProps({ tasks: 10, completed: null, closed: 5 })
  expect(wrapper.findAll('[role="meter"]')).toHaveLength(1)
  expect(wrapper.get('[role="meter"]').attributes('aria-valuenow')).toBe('100')
  wrapper.unmount()
})
