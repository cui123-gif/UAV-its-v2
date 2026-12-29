import { flushPromises, shallowMount } from '@vue/test-utils'
import { reactive } from 'vue'
import { expect, it, vi } from 'vitest'
import OrderList from './OrderList.vue'

const route = reactive({ query: { detection_id: '103' } })
const { list, replace } = vi.hoisted(() => ({ list: vi.fn(), replace: vi.fn() }))

vi.mock('@/api/business', () => ({ ordersApi: { list } }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ can: () => false }) }))
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ replace }) }))

it('opens only the source detection orders and reloads the full list when the scope is cleared', async () => {
  list.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20, pages: 0 })
  replace.mockImplementation(({ query }) => { route.query = query })
  const wrapper = shallowMount(OrderList, {
    global: {
      directives: { loading: {} },
      stubs: {
        'el-tag': { emits: ['close'], template: '<button @click="$emit(\'close\')"><slot /></button>' },
        'el-select': true, 'el-option': true, 'el-checkbox': true, 'el-button': true,
        'el-table': true, 'el-table-column': true, 'el-pagination': true, 'el-empty': true,
        'el-dialog': true, 'el-form': true, 'el-form-item': true, 'el-input': true,
        'el-date-picker': true, 'el-timeline': true, 'el-timeline-item': true,
      },
    },
  })
  try {
    await flushPromises()
    expect(list).toHaveBeenLastCalledWith({ page: 1, page_size: 20, detection_id: 103 })
    const scope = wrapper.findAll('button').find(item => item.text() === '关联病害 #103')
    await scope.trigger('click')
    await flushPromises()
    expect(replace).toHaveBeenCalledWith({ query: {} })
    expect(list).toHaveBeenLastCalledWith({ page: 1, page_size: 20 })
  } finally {
    wrapper.unmount()
  }
})
