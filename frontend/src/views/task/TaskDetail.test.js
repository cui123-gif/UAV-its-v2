import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, inject, provide } from 'vue'
import TaskDetail from './TaskDetail.vue'

const { push, taskGet, auth, routeRef, detectTask } = vi.hoisted(() => ({
  push: vi.fn(),
  taskGet: vi.fn(),
  auth: { can: vi.fn(() => true) },
  routeRef: { params: { id: '1' }, query: {} },
  detectTask: vi.fn(),
}))

vi.mock('vue-router', () => ({ useRouter: () => ({ push }), useRoute: () => routeRef }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('@/api/business', () => ({
  tasksApi: { get: taskGet },
  detectionsApi: { detectTask },
}))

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
  ElButton: { props: ['disabled', 'type', 'link', 'size', 'loading', 'icon'], template: '<button :disabled="disabled"><slot /></button>' },
  'el-button': { props: ['disabled', 'type', 'link', 'size', 'loading', 'icon'], template: '<button :disabled="disabled"><slot /></button>' },
  ElTag: { template: '<span><slot /></span>' },
  'el-tag': { template: '<span><slot /></span>' },
  ElCard: { template: '<div><slot name="header" /><slot /></div>' },
  'el-card': { template: '<div><slot name="header" /><slot /></div>' },
  ElDescriptions: { template: '<div><slot /></div>' },
  'el-descriptions': { template: '<div><slot /></div>' },
  ElDescriptionsItem: { props: ['label'], template: '<div><em>{{ label }}</em><slot /></div>' },
  'el-descriptions-item': { props: ['label'], template: '<div><em>{{ label }}</em><slot /></div>' },
  ElPageHeader: { template: '<div><slot name="content" /></div>' },
  'el-page-header': { template: '<div><slot name="content" /></div>' },
}

const fullTask = {
  id: 1, code: 'TASK-001', name: '东环巡检', status: 'completed', progress_percent: 100,
  device: { id: 4, name: '机库A-御4T' }, operator_name: '张工',
  road: { id: 3, code: 'G101', name: '东环快速路', road_class: '城市快速路', start_stake: 'K0+000', end_stake: 'K4+600', length_km: 4.6, region: '城东' },
  route: { id: 7, code: 'R-07', name: '东环航线', waypoint_count: 12, distance_km: 4.6, est_duration_min: 18, altitude_m: 80, speed_ms: 5 },
  video_jobs: [
    { id: 9, filename: 'flight-01.mp4', status: 'completed', progress_percent: 100, sampled_frames: 60, positive_frames: 4, detection_count: 7, has_annotated_video: true, created_at: '2026-03-02 10:00:00' },
    { id: 10, filename: 'flight-02.mp4', status: 'processing', progress_percent: 30, sampled_frames: 12, positive_frames: 1, detection_count: 2, has_annotated_video: false, created_at: '2026-03-02 11:00:00' },
  ],
  stats: { image_count: 20, detection_count: 9, pending_review: 3, confirmed: 6, assessment_count: 4, order_count: 2, open_order_count: 1, cycle_status: 'repair', closed_loop: false, level_counts: { 1: 1, 2: 2, 3: 4, 4: 2 } },
  images: [{ filename: 'a.jpg', format: 'jpg', size_bytes: 2048, shoot_time: '2026-03-02 09:00:00', detect_status: 'done' }],
}

const mountView = (task) => {
  taskGet.mockResolvedValue(task)
  const wrapper = mount(TaskDetail, { global: { stubs } })
  return flushPromises().then(() => wrapper)
}

describe('TaskDetail linkage hub', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    auth.can.mockReturnValue(true)
    routeRef.params = { id: '1' }
  })

  it('renders route, road and stats straight from the task payload', async () => {
    const wrapper = await mountView(fullTask)
    const routeCard = wrapper.get('[data-testid="route-card"]')
    expect(routeCard.text()).toContain('东环航线')
    expect(routeCard.text()).toContain('航点数12')
    expect(routeCard.text()).toContain('里程4.6')
    expect(routeCard.text()).toContain('预计时长18 分钟')
    expect(wrapper.get('[data-testid="road-card"]').text()).toContain('东环快速路')
    expect(wrapper.get('[data-testid="road-card"]').text()).toContain('起点桩号K0+000')
    expect(wrapper.get('[data-testid="task-stats"]').text())
      .toBe('影像 20检测目标 9待复核 3已确认 6评估 4工单 2未闭环工单 1等级分布 Ⅰ级 1Ⅱ级 2Ⅲ级 4Ⅳ级 2')
    expect(wrapper.get('[data-testid="task-loop"]').text()).toBe('修复未闭环')
    expect(wrapper.text()).toContain('机库A-御4T')
    expect(wrapper.text()).toContain('张工')
    await wrapper.get('[data-testid="map-route"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/routes?selected=7')
    await wrapper.get('[data-testid="edit-route"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/routes')
    wrapper.unmount()
  })

  it('lists video jobs and hands the user back to the video workspace', async () => {
    const wrapper = await mountView(fullTask)
    const jobs = wrapper.get('[data-testid="video-jobs"]')
    expect(jobs.text()).toContain('视频检测任务（2）')
    expect(jobs.text()).toContain('flight-01.mp4')
    expect(jobs.text()).toContain('flight-02.mp4')
    expect(jobs.text()).toContain('AI 检测中')
    expect(jobs.text()).toContain('已生成')
    const opens = jobs.findAll('[data-testid="job-open"]')
    expect(opens).toHaveLength(2)
    await opens[1].trigger('click')
    expect(push).toHaveBeenCalledWith('/video-inspections?task_id=1&job_id=10')
    wrapper.unmount()
  })

  it('shows dashes instead of invented numbers when stats and links are missing', async () => {
    const wrapper = await mountView({ id: 1, code: 'TASK-001', name: '东环巡检', status: 'pending' })
    expect(wrapper.get('[data-testid="task-stats"]').text())
      .toBe('影像 -检测目标 -待复核 -已确认 -评估 -工单 -未闭环工单 -等级分布 Ⅰ级 -Ⅱ级 -Ⅲ级 -Ⅳ级 -')
    expect(wrapper.get('[data-testid="route-card"]').text()).toContain('未关联')
    expect(wrapper.get('[data-testid="video-jobs"]').text()).toContain('该任务暂无视频检测任务')
    expect(wrapper.get('[data-testid="map-route"]').attributes('disabled')).toBeDefined()
    wrapper.unmount()
  })

  it('hides task-scoped buttons when the permission is absent', async () => {
    auth.can.mockReturnValue(false)
    const wrapper = await mountView(fullTask)
    expect(wrapper.find('[data-testid="video-upload"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="image-upload"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('批量检测')
    wrapper.unmount()
  })
})
