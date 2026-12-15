import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, inject, provide } from 'vue'
import DetectionList from './DetectionList.vue'

const { push, list, generate, auth, routeRef, metaApi } = vi.hoisted(() => ({
  push: vi.fn(),
  list: vi.fn(),
  generate: vi.fn(),
  auth: { can: vi.fn(() => true) },
  routeRef: { query: {} },
  metaApi: { levels: vi.fn(), categories: vi.fn() },
}))

vi.mock('vue-router', () => ({ useRouter: () => ({ push }), useRoute: () => routeRef }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('@/api/business', () => ({ detectionsApi: { list }, assessmentsApi: { generate } }))
vi.mock('@/api', () => ({ metaApi }))

const ElTableStub = defineComponent({
  props: ['data'],
  setup(props, { slots }) {
    provide('stubRows', () => props.data || [])
    return () => h('div', { class: 'stub-table' }, [slots.default?.({}), slots.empty?.()])
  },
})
const ElTableColumnStub = defineComponent({
  props: ['label', 'prop', 'formatter'],
  setup(props, { slots }) {
    const rows = inject('stubRows', () => [])
    return () => h('div', { class: 'stub-column', 'data-label': props.label }, rows().map((row) => h('span', {},
      slots.default ? slots.default({ row })
        : String(props.formatter ? props.formatter(row) : row[props.prop] ?? '-'))))
  },
})

const stubs = {
  ElTable: ElTableStub,
  'el-table': ElTableStub,
  ElTableColumn: ElTableColumnStub,
  'el-table-column': ElTableColumnStub,
  ElButton: { props: ['disabled', 'type', 'link', 'size', 'icon'], template: '<button :disabled="disabled"><slot /></button>' },
  'el-button': { props: ['disabled', 'type', 'link', 'size', 'icon'], template: '<button :disabled="disabled"><slot /></button>' },
  ElTag: {
    props: ['closable', 'type', 'size'],
    emits: ['close'],
    template: '<span><slot /><button v-if="closable !== undefined" data-testid="tag-close" @click="$emit(\'close\')">关闭</button></span>',
  },
  'el-tag': {
    props: ['closable', 'type', 'size'],
    emits: ['close'],
    template: '<span><slot /><button v-if="closable !== undefined" data-testid="tag-close" @click="$emit(\'close\')">关闭</button></span>',
  },
  ElSelect: { props: ['modelValue', 'clearable', 'placeholder'], template: '<div><slot /></div>' },
  'el-select': { props: ['modelValue', 'clearable', 'placeholder'], template: '<div><slot /></div>' },
  'el-input-number': {
    emits: ['update:modelValue', 'change'],
    template: '<input type="number" @change="$emit(\'update:modelValue\', $event.target.valueAsNumber); $emit(\'change\')" />',
  },
  ElOption: { props: ['label', 'value'], template: '<span>{{ label }}</span>' },
  'el-option': { props: ['label', 'value'], template: '<span>{{ label }}</span>' },
  ElDialog: {
    props: ['modelValue', 'title'],
    template: '<div v-if="modelValue" class="stub-dialog"><b>{{ title }}</b><slot /><footer><slot name="footer" /></footer></div>',
  },
  'el-dialog': {
    props: ['modelValue', 'title'],
    template: '<div v-if="modelValue" class="stub-dialog"><b>{{ title }}</b><slot /><footer><slot name="footer" /></footer></div>',
  },
  ElDescriptions: { template: '<div><slot /></div>' },
  'el-descriptions': { template: '<div><slot /></div>' },
  ElDescriptionsItem: { props: ['label'], template: '<div><em>{{ label }}</em><slot /></div>' },
  'el-descriptions-item': { props: ['label'], template: '<div><em>{{ label }}</em><slot /></div>' },
}

const videoRow = {
  id: 4, cls: 'longitudinal_crack', conf: 0.9, level: 3, review_status: 'pending',
  bbox: [0.1, 0.2, 0.3, 0.2], image_id: 3, task_id: 1, task_code: 'TASK-001', route_id: 7,
  video_job_id: 9, frame_index: 20, timestamp_ms: 2000,
  image: { id: 3, url: '/uploads/TASK/f.jpg', gps_lat: 30.1234567, gps_lng: 120.7654321 },
}
const imageRow = {
  id: 5, cls: 'pothole', conf: 0.7, level: 2, review_status: 'confirmed',
  bbox: [0, 0, 0, 0], image_id: 6, task_id: 1, image: { id: 6, url: '/uploads/TASK/i.jpg' },
}

const mountList = async () => {
  const wrapper = mount(DetectionList, { global: { stubs, directives: { loading: {} } } })
  await flushPromises()
  return wrapper
}

describe('DetectionList cross-source linkage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    auth.can.mockReturnValue(true)
    routeRef.query = {}
    list.mockResolvedValue([videoRow, imageRow])
    generate.mockResolvedValue({ id: 1 })
    metaApi.levels.mockResolvedValue([
      { level: 1, code: 'Ⅰ', name: '轻微' }, { level: 2, code: 'Ⅱ', name: '一般' },
      { level: 3, code: 'Ⅲ', name: '严重' }, { level: 4, code: 'Ⅳ', name: '危急' },
    ])
    metaApi.categories.mockResolvedValue([{ cls: 'longitudinal_crack', name: '纵向裂缝' }])
  })

  it('applies the incoming query parameters as the initial scope', async () => {
    routeRef.query = { job_id: '9', task_id: '1', route_id: '7', road_id: '3', level: '3', review_status: 'pending' }
    const wrapper = await mountList()
    expect(list).toHaveBeenCalledWith({
      level: 3, review_status: 'pending', job_id: '9', task_id: '1', route_id: '7', road_id: '3',
    })
    const tags = wrapper.get('[data-testid="scope-tags"]').text()
    expect(tags).toContain('视频检测任务 #9')
    expect(tags).toContain('巡检任务 #1')
    expect(tags).toContain('危害等级 Ⅲ')
    expect(tags).toContain('复核状态 待复核')
    wrapper.unmount()
  })

  it('sends a zero confidence bound alongside the source scope and clears it from its tag', async () => {
    routeRef.query = { job_id: '9' }
    const wrapper = await mountList()
    await wrapper.get('[aria-label="最低置信度"]').setValue(0)
    expect(list).toHaveBeenLastCalledWith({ job_id: '9', min_conf: 0 })
    const confidenceTag = wrapper.findAll('[data-testid="scope-tag"]').find((tag) => tag.text().includes('≥'))
    await confidenceTag.get('[data-testid="tag-close"]').trigger('click')
    expect(list).toHaveBeenLastCalledWith({ job_id: '9' })
    wrapper.unmount()
  })

  it('loads unscoped again once the scope tag is closed', async () => {
    routeRef.query = { job_id: '9' }
    const wrapper = await mountList()
    list.mockClear()
    await wrapper.get('[data-testid="tag-close"]').trigger('click')
    expect(list).toHaveBeenCalledWith({})
    expect(wrapper.find('[data-testid="scope-tags"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('scopes the table to the frame asked for by the video workspace', async () => {
    routeRef.query = { job_id: '9', frame: '20' }
    const wrapper = await mountList()
    expect(wrapper.findAll('[data-testid="source-cell"]')).toHaveLength(1)
    expect(wrapper.get('[data-testid="scope-tags"]').text()).toContain('定位视频帧 #20')
    wrapper.unmount()
  })

  it('links video frames back to the video job and images to their task', async () => {
    const wrapper = await mountList()
    const video = wrapper.findAll('[data-testid="source-video"]')
    expect(video).toHaveLength(1)
    expect(video[0].text()).toContain('视频帧 #20')
    expect(video[0].text()).toContain('00:02')
    await video[0].trigger('click')
    expect(push).toHaveBeenCalledWith('/video-inspections?task_id=1&job_id=9')
    expect(wrapper.findAll('[data-testid="source-image"]')).toHaveLength(1)
    await wrapper.findAll('[data-testid="source-task"]')[0].trigger('click')
    expect(push).toHaveBeenCalledWith('/tasks/1')
    wrapper.unmount()
  })

  it('reveals gps, task, route and the map hand-off in the detail dialog', async () => {
    const wrapper = await mountList()
    await wrapper.findAll('button').filter((b) => b.text() === '查看')[0].trigger('click')
    const dialog = wrapper.get('.stub-dialog')
    expect(dialog.text()).toContain('30.123457, 120.765432')
    expect(dialog.text()).toContain('TASK-001')
    expect(dialog.text()).toContain('航线 #7')
    expect(dialog.text()).toContain('来自视频检测任务 #9 · 帧 #20 · 00:02')
    await wrapper.get('[data-testid="map-link"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/map?detection=4')
    wrapper.unmount()
  })

  it('says the api returned nothing instead of fabricating coordinates', async () => {
    const wrapper = await mountList()
    await wrapper.findAll('button').filter((b) => b.text() === '查看')[1].trigger('click')
    const dialog = wrapper.get('.stub-dialog')
    expect(dialog.text()).toContain('接口未返回坐标')
    expect(dialog.text()).toContain('来自影像批量检测')
    expect(wrapper.find('[data-testid="map-link"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('still triggers an assessment from the row action', async () => {
    const wrapper = await mountList()
    await wrapper.findAll('button').filter((b) => b.text() === '生成评估')[0].trigger('click')
    expect(generate).toHaveBeenCalledWith(4)
    wrapper.unmount()
  })
})
