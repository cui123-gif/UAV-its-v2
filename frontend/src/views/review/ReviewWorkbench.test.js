import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ReviewWorkbench from './ReviewWorkbench.vue'

const { queue, submit, warning } = vi.hoisted(() => ({ queue: vi.fn(), submit: vi.fn(), warning: vi.fn() }))

vi.mock('@/api/business', () => ({
  reviewsApi: { queue, submit },
  tasksApi: { list: async () => [] },
}))
vi.mock('@/api', () => ({ metaApi: { categories: async () => [], levels: async () => [] } }))
vi.mock('element-plus', async (importOriginal) => ({
  ...(await importOriginal()), ElMessage: { warning, success: vi.fn(), info: vi.fn() },
}))

const slot = { template: '<div><slot /></div>' }
const stubs = {
  'el-select': slot, 'el-option': true, 'el-row': slot, 'el-col': slot,
  'el-descriptions': slot, 'el-descriptions-item': slot, 'el-tag': slot,
  'el-form': slot, 'el-form-item': slot, 'el-empty': true, 'el-table': slot, 'el-table-column': true,
  'el-radio': slot,
  'el-button': { props: ['loading'], template: '<button :disabled="loading"><slot /></button>' },
  'el-input': {
    props: ['modelValue'], emits: ['update:modelValue'],
    template: '<textarea :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
  'el-radio-group': {
    emits: ['update:modelValue'],
    template: '<button data-test="reject" @click="$emit(\'update:modelValue\', \'reject\')">驳回</button>',
  },
  'el-pagination': {
    emits: ['current-change'],
    template: '<button data-test="page-2" @click="$emit(\'current-change\', 2)">第 2 页</button>',
  },
  RouterLink: slot,
}
const row = (id) => ({ id, cls: 'rock', level: 4 })
const page = (items, total, current = 1) => ({
  items, total, page: current, page_size: 20, pages: Math.ceil(total / 20),
})

describe('Review workbench handoff', () => {
  let wrapper

  beforeEach(() => {
    vi.resetAllMocks()
    queue.mockResolvedValue(page([row(1)], 1))
    submit.mockResolvedValue({ id: 10 })
  })

  afterEach(() => wrapper?.unmount())

  async function mountWorkbench() {
    wrapper = mount(ReviewWorkbench, { global: { stubs, directives: { loading: {} } } })
    await flushPromises()
  }

  function button(label) {
    return wrapper.findAll('button').find(item => item.text() === label)
  }

  it('retains the selected review draft after the worklist is refreshed', async () => {
    await mountWorkbench()
    await wrapper.get('[data-test="reject"]').trigger('click')
    await button('提交复核').trigger('click')
    expect(warning).toHaveBeenCalled()
    expect(submit).not.toHaveBeenCalled()
    await wrapper.get('textarea').setValue('  缺少清晰画面  ')
    window.dispatchEvent(new Event('refresh-worklist'))
    await flushPromises()
    expect(wrapper.get('textarea').element.value).toBe('  缺少清晰画面  ')
    await button('提交复核').trigger('click')
    await flushPromises()
    expect(submit).toHaveBeenCalledWith({ detection_id: 1, action: 'reject', comment: '缺少清晰画面' })
  })

  it('returns to the last valid page when the final item on the current page is reviewed', async () => {
    queue.mockResolvedValueOnce(page([row(1)], 21))
      .mockResolvedValueOnce(page([row(21)], 21, 2))
      .mockResolvedValueOnce(page([], 20, 2))
      .mockResolvedValueOnce(page([row(1)], 20))
    await mountWorkbench()
    await wrapper.get('[data-test="page-2"]').trigger('click')
    await flushPromises()
    await button('提交复核').trigger('click')
    await flushPromises()
    expect(submit).toHaveBeenCalledWith({ detection_id: 21, action: 'confirm', comment: '' })
    expect(queue.mock.calls.map(([params]) => params.page)).toEqual([1, 2, 2, 1])
    expect(wrapper.text()).toContain('待复核 20 条')
  })
})
