import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, inject, provide } from 'vue'
import ParamManage from './ParamManage.vue'

const { list, setParam, purgeLogs, message, box } = vi.hoisted(() => ({
  list: vi.fn(),
  setParam: vi.fn(),
  purgeLogs: vi.fn(),
  message: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
  box: { confirm: vi.fn(), alert: vi.fn() },
}))

vi.mock('@/api/business', () => ({ systemApi: { params: list, setParam, purgeLogs } }))
vi.mock('element-plus', () => ({ ElMessage: message, ElMessageBox: box }))

const ElTableStub = defineComponent({
  props: ['data'],
  setup(props, { slots }) {
    provide('stubRows', () => props.data || [])
    return () => h('div', { class: 'stub-table' }, [slots.default?.({}), slots.empty?.()])
  },
})
const ElTableColumnStub = defineComponent({
  props: ['label', 'prop'],
  setup(props, { slots }) {
    const rows = inject('stubRows', () => [])
    return () => h('div', { class: 'stub-column', 'data-label': props.label },
      rows().map((row) => h('span', {}, slots.default ? slots.default({ row }) : String(row[props.prop] ?? '-'))))
  },
})

const stubs = {
  ElTable: ElTableStub,
  'el-table': ElTableStub,
  ElTableColumn: ElTableColumnStub,
  'el-table-column': ElTableColumnStub,
  ElButton: { props: ['disabled', 'type', 'link', 'size', 'icon', 'loading'], template: '<button :disabled="disabled"><slot /></button>' },
  'el-button': { props: ['disabled', 'type', 'link', 'size', 'icon', 'loading'], template: '<button :disabled="disabled"><slot /></button>' },
  ElTag: { props: ['type', 'size', 'effect'], template: '<span class="tag"><slot /></span>' },
  'el-tag': { props: ['type', 'size', 'effect'], template: '<span class="tag"><slot /></span>' },
  ElAlert: { props: ['title', 'description', 'type'], template: '<div>{{ title }} {{ description }}</div>' },
  'el-alert': { props: ['title', 'description', 'type'], template: '<div>{{ title }} {{ description }}</div>' },
  'el-input-number': {
    props: ['modelValue', 'min', 'max', 'step', 'precision'],
    emits: ['update:modelValue'],
    template: '<input type="number" :value="modelValue" :min="min" :max="max" :step="step" @input="$emit(\'update:modelValue\', Number($event.target.value))" />',
  },
}

const CATALOG = [
  {
    param_key: 'iou_threshold', param_value: '0.45', description: 'NMS 交并比阈值',
    type: 'float', unit: '', min: 0.05, max: 0.95, step: 0.05, default: '0.45',
    effect: '推理请求的非极大值抑制阈值；请求显式传 iou 时以请求为准',
    consumers: 'api/detections.py、services/video_inspection.py',
    effective_value: '0.45', value_source: '系统参数', updated_at: '2026-11-26 10:00:00',
  },
  {
    param_key: 'image_max_mb', param_value: null, description: '单张影像上传上限(MB)',
    type: 'int', unit: 'MB', min: 1, max: 1024, step: 1, default: '50',
    effect: '影像上传接口的大小校验与 413 文案；参数缺失时回退环境变量 IMAGE_MAX_MB',
    consumers: 'services/storage.py',
    effective_value: '50', value_source: '环境变量回退（IMAGE_MAX_MB）', updated_at: null,
  },
  {
    param_key: 'legacy_flag', param_value: 'on', description: '历史遗留参数', type: 'text',
    unit: '', effect: '', consumers: '', effective_value: 'on',
    value_source: '未接入运行逻辑（只读登记）', updated_at: null,
  },
]

async function mountPage() {
  list.mockResolvedValue(CATALOG)
  const wrapper = mount(ParamManage, { global: { stubs } })
  await flushPromises()
  return wrapper
}

function column(wrapper, label) {
  return wrapper.findAll('.stub-column').find((node) => node.attributes('data-label') === label)
}

beforeEach(() => {
  list.mockReset()
  setParam.mockReset()
  purgeLogs.mockReset()
  message.success.mockReset()
  box.confirm.mockReset()
})

describe('ParamManage', () => {
  it('shows which value is actually in effect and where it came from', async () => {
    const wrapper = await mountPage()
    const effective = column(wrapper, '当前生效值').text()

    expect(effective).toContain('0.45')
    expect(effective).toContain('系统参数')
    expect(effective).toContain('50MB')
    expect(effective).toContain('环境变量回退（IMAGE_MAX_MB）')
    expect(column(wrapper, '参数键').text()).toContain('services/storage.py')
    expect(column(wrapper, '说明与生效范围').text()).toContain('非极大值抑制阈值')
    expect(column(wrapper, '取值范围').text()).toContain('1MB ~ 1024MB，步长 1MB')
  })

  it('keeps saving locked until the draft differs from the stored value', async () => {
    const wrapper = await mountPage()
    const edit = column(wrapper, '编辑')
    expect(edit.findAll('button')[0].attributes('disabled')).toBeDefined()

    await edit.find('input').setValue(0.3)
    expect(edit.findAll('button')[0].attributes('disabled')).toBeUndefined()
  })

  it('saves the typed value as a string and reloads the effective catalog', async () => {
    setParam.mockResolvedValue({})
    const wrapper = await mountPage()
    await column(wrapper, '编辑').find('input').setValue(0.3)
    await column(wrapper, '编辑').findAll('button')[0].trigger('click')
    await flushPromises()

    expect(setParam).toHaveBeenCalledWith('iou_threshold', '0.3')
    expect(list).toHaveBeenCalledTimes(2)
    expect(message.success).toHaveBeenCalledWith('iou_threshold 已生效')
  })

  it('renders unwired params read-only', async () => {
    const wrapper = await mountPage()
    const edit = column(wrapper, '编辑')

    expect(edit.text()).toContain('只读')
    expect(edit.findAll('input')).toHaveLength(2)
    expect(column(wrapper, '参数键').text()).toContain('未接入')
  })

  it('reports how many audit logs the retention purge removed', async () => {
    purgeLogs.mockResolvedValue({ deleted: 7, months: 6, cutoff: '2026-05-01 00:00:00' })
    box.confirm.mockResolvedValue('confirm')
    const wrapper = await mountPage()

    await wrapper.findAll('button').find((b) => b.text() === '按保留期清理日志').trigger('click')
    await flushPromises()

    expect(purgeLogs).toHaveBeenCalledTimes(1)
    expect(message.success).toHaveBeenCalledWith('已删除 7 条（保留 6 个月，早于 2026-05-01 00:00:00）')
  })

  it('does not purge when the admin cancels the confirmation', async () => {
    box.confirm.mockRejectedValue('cancel')
    const wrapper = await mountPage()

    await wrapper.findAll('button').find((b) => b.text() === '按保留期清理日志').trigger('click')
    await flushPromises()

    expect(purgeLogs).not.toHaveBeenCalled()
  })
})
