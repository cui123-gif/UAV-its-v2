// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import DiseaseRose from './DiseaseRose.vue'

const categories = [
  { key: 'pothole', label: '坑槽', count: 8 },
  { key: 'crack', label: '裂缝', count: 2 },
]

it('switches the selected category through a sector or accessible legend', async () => {
  const wrapper = mount(DiseaseRose, { props: { data: categories } })
  const sectors = wrapper.findAll('path.rose-sector')
  expect(sectors).toHaveLength(2)
  await sectors[0].trigger('pointerenter')
  expect(wrapper.get('.rose-readout').text()).toContain('坑槽')
  await sectors[0].trigger('click')
  expect(wrapper.emitted('select')).toEqual([['pothole']])

  await wrapper.setProps({ selected: 'pothole' })
  const legend = wrapper.get('button[aria-label="坑槽，8 条，占 80%"]')
  expect(legend.attributes('aria-pressed')).toBe('true')
  await legend.trigger('focus')
  await legend.trigger('click')
  expect(wrapper.emitted('select')).toEqual([['pothole'], [null]])
})

it('keeps percent and totals based on available categories and renders a specific empty state', async () => {
  const wrapper = mount(DiseaseRose, {
    props: { data: [...categories, { key: 'empty', label: '积水', count: 0 }], emptyText: '暂无病害记录' },
  })
  expect(wrapper.get('.rose-readout').text()).toContain('10')
  expect(wrapper.findAll('.rose-legend button')).toHaveLength(2)

  await wrapper.setProps({ data: [] })
  expect(wrapper.get('[role="status"]').text()).toBe('暂无病害记录')
})
