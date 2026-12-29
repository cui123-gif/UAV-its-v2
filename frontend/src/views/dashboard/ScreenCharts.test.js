// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import ScreenCharts from './ScreenCharts.vue'

it('selects and clears a finding category using its legend button', async () => {
  const wrapper = mount(ScreenCharts, {
    props: {
      variant: 'categories',
      data: [
        { key: 'A', label: '道路异物', count: 6 },
        { key: 'B', label: '路面状态', count: 2 },
      ],
    },
  })

  await wrapper.get('button[aria-label="道路异物，6 起，占 75%"]').trigger('click')
  expect(wrapper.emitted('select')).toEqual([['A']])

  await wrapper.setProps({ selected: 'A' })
  const selected = wrapper.get('button[aria-pressed="true"]')
  expect(selected.text()).toContain('道路异物')
  await selected.trigger('click')
  expect(wrapper.emitted('select')).toEqual([['A'], [null]])
})

it('moves focus between trend days and selects the focused day', async () => {
  const wrapper = mount(ScreenCharts, {
    attachTo: document.body,
    props: {
      variant: 'trend',
      data: [
        { key: '2026-11-28', label: '11/28', tasks: 0, findings: 3 },
        { key: '2026-11-29', label: '11/29', tasks: 2, findings: 0 },
      ],
    },
  })

  try {
    const [first, second] = wrapper.findAll('button')
    first.element.focus()
    await first.trigger('keydown', { key: 'ArrowRight' })
    expect(document.activeElement).toBe(second.element)
    expect(second.attributes('aria-label')).toBe('11/29，新建任务 2，检出病害 0')

    await second.trigger('click')
    expect(wrapper.emitted('select')).toEqual([['2026-11-29']])
  } finally {
    wrapper.unmount()
  }
})

it('shows zero counts without representing unavailable series as zeros', async () => {
  const wrapper = mount(ScreenCharts, {
    props: {
      variant: 'trend',
      selected: '2026-11-29',
      data: [
        { key: '2026-11-28', label: '11/28', tasks: 1, findings: null },
        { key: '2026-11-29', label: '11/29', tasks: 0, findings: null },
      ],
    },
  })

  expect(wrapper.text()).not.toContain('检出病害')
  expect(wrapper.get('button[aria-pressed="true"]').attributes('aria-label'))
    .toBe('11/29，新建任务 0')

  await wrapper.setProps({
    data: [
      { key: '2026-11-28', label: '11/28', tasks: 1, findings: 2 },
      { key: '2026-11-29', label: '11/29', tasks: 0, findings: null },
      { key: '2026-11-30', label: '11/30', tasks: 1, findings: 3 },
    ],
  })
  expect(wrapper.get('button[aria-pressed="true"]').attributes('aria-label'))
    .toBe('11/29，新建任务 0，检出病害 暂无数据')
  expect(wrapper.get('.findings-line').attributes('d')).not.toContain('L')
})
