import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import VideoInspectionView from './VideoInspectionView.vue'
import DetectionFrameCard from '@/components/video/DetectionFrameCard.vue'

const { push, auth, api, tasksApi, assessmentsApi, ordersApi, routeQuery } = vi.hoisted(() => ({
  push: vi.fn(),
  auth: { can: vi.fn((permission) => permission === 'video:write') },
  api: { list: vi.fn(), get: vi.fn(), upload: vi.fn(), retry: vi.fn(), annotatedVideo: vi.fn() },
  tasksApi: { list: vi.fn() },
  assessmentsApi: { generate: vi.fn() },
  ordersApi: { create: vi.fn() },
  routeQuery: { query: {} },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push }),
  useRoute: () => routeQuery,
}))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('@/api/business', () => ({ videoInspectionsApi: api, tasksApi, assessmentsApi, ordersApi }))

describe('video inspection workspace', () => {
  beforeEach(() => {
    vi.clearAllMocks(); vi.useFakeTimers(); vi.clearAllTimers()
    routeQuery.query = {}
    auth.can.mockImplementation((permission) => permission === 'video:write')
    tasksApi.list.mockResolvedValue([{ id: 1, code: 'TASK-001', name: '真实巡检' }])
    api.list.mockResolvedValue([{ id: 9, task_id: 1, filename: 'flight.mp4', status: 'processing', progress_percent: 42,
      sampled_frames: 8, positive_frames: 1, detection_count: 2 }])
    api.get.mockResolvedValue({ id: 9, status: 'completed', progress_percent: 100, results: [] })
    api.upload.mockResolvedValue({ id: 10, status: 'queued' })
    api.retry.mockResolvedValue({ id: 9, status: 'queued' })
    api.annotatedVideo.mockResolvedValue(new Blob(['result'], { type: 'video/mp4' }))
  })

  it('shows write controls only with permission and polls active jobs every two seconds', async () => {
    const wrapper = mount(VideoInspectionView)
    await flushPromises()
    expect(wrapper.find('[data-testid="video-upload-zone"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('flight.mp4')
    await vi.advanceTimersByTimeAsync(2000)
    expect(api.get).toHaveBeenCalledWith(9)
    wrapper.unmount()

    auth.can.mockReturnValue(false)
    const viewer = mount(VideoInspectionView)
    await flushPromises()
    expect(viewer.find('[data-testid="video-upload-zone"]').exists()).toBe(false)
    viewer.unmount()
  })

  it('requires a task and sends real multipart upload fields with progress callback', async () => {
    const wrapper = mount(VideoInspectionView)
    await flushPromises()
    const file = new File(['video'], 'flight.mp4', { type: 'video/mp4' })
    await wrapper.vm.uploadSelectedFile(file)
    expect(api.upload).not.toHaveBeenCalled()
    wrapper.vm.selectedTaskId = 1
    await wrapper.vm.uploadSelectedFile(file)
    const [formData, progress] = api.upload.mock.calls[0]
    expect(formData.get('file')).toBe(file)
    expect(formData.get('task_id')).toBe('1')
    expect(formData.get('sample_interval_seconds')).toBe('2')
    expect(typeof progress).toBe('function')
  })

  it('accepts image files through the same asynchronous detection queue', async () => {
    const wrapper = mount(VideoInspectionView)
    await flushPromises()
    wrapper.vm.selectedTaskId = 1
    const file = new File(['image'], 'road.png', { type: 'image/png' })

    await wrapper.vm.uploadSelectedFile(file)

    expect(wrapper.get('input[type="file"]').attributes('accept')).toContain('.png')
    expect(api.upload).toHaveBeenCalledOnce()
    const [formData] = api.upload.mock.calls[0]
    expect(formData.get('file')).toBe(file)
    expect(formData.get('task_id')).toBe('1')
    wrapper.unmount()
  })

  it('loads the completed annotated video through the authenticated API', async () => {
    const createUrl = vi.fn(() => 'blob:annotated')
    const revokeUrl = vi.fn()
    vi.stubGlobal('URL', { createObjectURL: createUrl, revokeObjectURL: revokeUrl })
    api.get.mockResolvedValue({ id: 9, status: 'completed', progress_percent: 100, results: [],
      annotated_video_url: '/api/video-inspections/9/annotated-video' })
    const wrapper = mount(VideoInspectionView)
    await flushPromises()
    await wrapper.get('.video-job-card').trigger('click')
    await flushPromises()
    expect(api.annotatedVideo).toHaveBeenCalledWith(9)
    expect(wrapper.get('video').attributes('src')).toBe('blob:annotated')
    wrapper.unmount()
    expect(revokeUrl).toHaveBeenCalledWith('blob:annotated')
    vi.unstubAllGlobals()
  })

  it('renders real detection boxes and navigates to disease records', async () => {
    const result = { frame_index: 20, timestamp_ms: 2000,
      image: { id: 3, url: '/uploads/TASK/frame.jpg', filename: 'frame.jpg', width: 640, height: 480 },
      detections: [{ id: 4, cls: 'surface_damage', conf: .9, bbox: [.1, .2, .3, .2], track_id: 7 }] }
    const wrapper = mount(DetectionFrameCard, { props: { result } })
    const box = wrapper.find('.frame-detection-box')
    expect(box.attributes('style')).toContain('left: 10%')
    expect(box.attributes('style')).toContain('width: 30%')
    expect(box.text()).toContain('轨迹 #7')
    expect(wrapper.get('.frame-canvas').attributes('style')).toContain('aspect-ratio: 640 / 480')
    await wrapper.find('[data-testid="open-detections"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/detections')
  })

  it('does not start polling after the view was unmounted during initial loading', async () => {
    let resolveTasks
    tasksApi.list.mockReturnValue(new Promise((resolve) => { resolveTasks = resolve }))
    const wrapper = mount(VideoInspectionView)
    wrapper.unmount()
    api.get.mockClear()
    resolveTasks([])
    await flushPromises()
    await vi.advanceTimersByTimeAsync(4000)
    expect(api.get).not.toHaveBeenCalled()
  })
})

function richDetail(overrides = {}) {
  return {
    id: 9, task_id: 1, task_code: 'TASK-001', task_name: '真实巡检', filename: 'flight.mp4',
    status: 'completed', progress_percent: 100, total_frames: 1500, sampled_frames: 60,
    positive_frames: 1, detection_count: 2,
    elapsed_seconds: 121, eta_seconds: null,
    has_annotated_video: true, annotated_video_url: '/api/video-inspections/9/annotated-video',
    task: { id: 1, code: 'TASK-001', name: '真实巡检', road_id: 3, route_id: 7 },
    road: { id: 3, code: 'G101', name: '东环快速路' },
    route: { id: 7, code: 'R-07', name: '东环航线', waypoint_count: 12, distance_km: 4.6 },
    segments: [{
      seq: 1, start_ms: 2000, end_ms: 4000, detection_count: 2, max_level: 3,
      classes: [{ cls: 'longitudinal_crack', cls_name: '纵向裂缝', count: 2, max_conf: 0.9, level: 3 }],
      image_ids: [3], review_status: 'pending', order_count: 0,
    }],
    review_summary: { pending: 2, confirmed: 1, modified: 0, rejected: 0, false_positive: 0 },
    order_count: 1,
    results: [{
      frame_index: 20, timestamp_ms: 2000,
      image: { id: 3, url: '/uploads/TASK/frame.jpg', filename: 'frame.jpg', width: 640, height: 480 },
      detections: [{
        id: 4, cls: 'longitudinal_crack', cls_name: '纵向裂缝', conf: 0.9, level: 3,
        review_status: 'pending', bbox: [0.1, 0.2, 0.3, 0.2], image_id: 3, task_id: 1,
      }],
    }],
    ...overrides,
  }
}

async function mountWithDetail(detail) {
  api.get.mockResolvedValue(detail)
  const wrapper = mount(VideoInspectionView)
  await flushPromises()
  await wrapper.get('.video-job-card').trigger('click')
  await flushPromises()
  return wrapper
}

describe('video inspection cross-page linkage', () => {
  beforeEach(() => {
    vi.clearAllMocks(); vi.useFakeTimers(); vi.clearAllTimers()
    routeQuery.query = {}
    auth.can.mockImplementation((permission) => permission === 'video:write')
    tasksApi.list.mockResolvedValue([{ id: 1, code: 'TASK-001', name: '真实巡检' }])
    api.list.mockResolvedValue([{ id: 9, task_id: 1, filename: 'flight.mp4', status: 'completed', progress_percent: 100 }])
    api.annotatedVideo.mockResolvedValue(new Blob(['result'], { type: 'video/mp4' }))
    assessmentsApi.generate.mockResolvedValue({ id: 1 })
    ordersApi.create.mockResolvedValue({ id: 2 })
    vi.stubGlobal('URL', { createObjectURL: () => 'blob:annotated', revokeObjectURL: vi.fn() })
  })
  afterEach(() => { vi.unstubAllGlobals() })

  it('shows task, road and route context straight from the payload and links out', async () => {
    const wrapper = await mountWithDetail(richDetail())
    expect(wrapper.get('[data-testid="job-context"]').text()).toContain('TASK-001 · 真实巡检')
    expect(wrapper.get('[data-testid="ctx-road"]').text()).toBe('东环快速路')
    expect(wrapper.get('[data-testid="ctx-route"]').text()).toContain('东环航线')
    expect(wrapper.get('[data-testid="ctx-route"]').text()).toContain('12 航点')
    const video = wrapper.get('video')
    Object.defineProperty(video.element, 'duration', { value: 60, configurable: true })
    await video.trigger('loadedmetadata')
    expect(wrapper.get('[data-testid="ctx-media"]').text()).toBe('01:00 / 25 fps')
    expect(wrapper.get('[data-testid="ctx-timing"]').text()).toBe('已用 121 秒')
    await wrapper.get('[data-testid="ctx-task"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/tasks/1')
    await wrapper.get('[data-testid="ctx-route"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/routes?selected=7')
    wrapper.unmount()
    vi.unstubAllGlobals()
  })

  it('falls back to an honest estimate line when the backend sends no timing', async () => {
    const wrapper = await mountWithDetail(richDetail({
      elapsed_seconds: null, eta_seconds: null,
    }))
    expect(wrapper.get('[data-testid="ctx-timing"]').text()).toBe('处理中，暂无预估')
    expect(wrapper.get('[data-testid="ctx-media"]').text()).toBe('未知 / 帧率未知')
    wrapper.unmount()
    vi.unstubAllGlobals()
  })

  it('seeks the annotated video to the segment start and feeds the playhead back', async () => {
    const wrapper = await mountWithDetail(richDetail())
    expect(wrapper.findAll('[data-testid="tl-block"]')).toHaveLength(1)
    const video = wrapper.get('video').element
    video.play = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(video, 'duration', { value: 60, configurable: true })
    video.dispatchEvent(new Event('loadedmetadata'))
    await flushPromises()
    expect(wrapper.get('[data-testid="ctx-media"]').text()).toBe('01:00 / 25 fps')
    await wrapper.get('[data-testid="tl-locate"]').trigger('click')
    expect(video.currentTime).toBe(2)
    expect(video.play).toHaveBeenCalled()
    video.currentTime = 30
    video.dispatchEvent(new Event('timeupdate'))
    await flushPromises()
    expect(wrapper.get('[data-testid="tl-playhead"]').attributes('style')).toContain('left: 50%')
    wrapper.unmount()
    vi.unstubAllGlobals()
  })

  it('opens the underlying keyframe from the timeline and stops listening after unmount', async () => {
    const wrapper = await mountWithDetail(richDetail())
    const video = wrapper.get('video').element
    video.play = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(video, 'duration', { value: 60, configurable: true })
    video.dispatchEvent(new Event('loadedmetadata'))
    await flushPromises()
    await wrapper.get('[data-testid="tl-frame"]').trigger('click')
    expect(video.currentTime).toBe(2)
    const playhead = wrapper.get('[data-testid="tl-playhead"]')
    expect(playhead.attributes('style')).toContain('left: 3.33')
    wrapper.unmount()
    video.currentTime = 12
    video.dispatchEvent(new Event('timeupdate'))
    await flushPromises()
    expect(playhead.attributes('style')).toContain('left: 3.33')
    vi.unstubAllGlobals()
  })

  it('preselects the task and loads only that task jobs from ?task_id', async () => {
    routeQuery.query = { task_id: '1' }
    api.get.mockResolvedValue(richDetail({ annotated_video_url: null, has_annotated_video: false }))
    const wrapper = mount(VideoInspectionView)
    await flushPromises()
    expect(wrapper.vm.selectedTaskId).toBe(1)
    expect(api.list).toHaveBeenCalledWith({ task_id: 1 })
    expect(api.get).toHaveBeenCalledWith(9)
    expect(wrapper.find('video').exists()).toBe(false)
    wrapper.unmount()
    vi.unstubAllGlobals()
  })

  it('opens the job named by ?job_id even when it is not listed yet', async () => {
    routeQuery.query = { task_id: '1', job_id: '12' }
    api.get.mockResolvedValue(richDetail({ id: 12, annotated_video_url: null }))
    const wrapper = mount(VideoInspectionView)
    await flushPromises()
    expect(api.get).toHaveBeenCalledWith(12)
    expect(wrapper.get('[data-testid="job-context"]').text()).toContain('TASK-001')
    wrapper.unmount()
    vi.unstubAllGlobals()
  })

  it('reports review, order and detection destinations from real fields only', async () => {
    const wrapper = await mountWithDetail(richDetail())
    expect(wrapper.get('[data-testid="dest-review-value"]').text())
      .toBe('待复核 2 · 已确认 1 · 已修正 0 · 已驳回 0 · 误报 0')
    expect(wrapper.get('[data-testid="dest-orders-value"]').text()).toBe('1 单')
    await wrapper.get('[data-testid="dest-detections"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/detections?job_id=9')
    await wrapper.get('[data-testid="dest-orders"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/orders?detection_id=4')

    const bare = await mountWithDetail(richDetail({ review_summary: null, order_count: null, detection_count: null }))
    expect(bare.get('[data-testid="dest-review-value"]').text()).toBe('后端未返回复核统计')
    expect(bare.get('[data-testid="dest-orders-value"]').text()).toBe('后端未返回工单数')
    expect(bare.get('[data-testid="dest-detections-value"]').text()).toBe('后端未返回检出数')
    expect(bare.get('[data-testid="dest-orders"]').text()).toBe('已生成工单')
    bare.unmount()
    wrapper.unmount()
    vi.unstubAllGlobals()
  })

  it('generates an assessment and a work order from the frame then reloads the job', async () => {
    auth.can.mockImplementation((permission) => ['video:write', 'assessment:write', 'order:manage'].includes(permission))
    const wrapper = await mountWithDetail(richDetail())
    api.get.mockClear()
    await wrapper.get('[data-testid="frame-assess"]').trigger('click')
    await flushPromises()
    expect(assessmentsApi.generate).toHaveBeenCalledWith(4)
    expect(api.get).toHaveBeenCalledWith(9)
    await wrapper.get('[data-testid="frame-order"]').trigger('click')
    await flushPromises()
    expect(ordersApi.create).toHaveBeenCalledWith({
      title: '纵向裂缝 · 任务 TASK-001', detection_id: 4, priority: 'high',
      assignee_unit: null, deadline: null, est_cost: null,
    })
    wrapper.unmount()
    vi.unstubAllGlobals()
  })

  it('keeps detection write actions hidden without the matching permission', async () => {
    const wrapper = await mountWithDetail(richDetail())
    expect(wrapper.find('[data-testid="frame-assess"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="frame-order"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="tl-frame"]').exists()).toBe(true)
    wrapper.unmount()
    vi.unstubAllGlobals()
  })

  it('keeps the timeline usable while the annotated video is still being produced', async () => {
    api.list.mockResolvedValue([{ id: 9, task_id: 1, filename: 'flight.mp4', status: 'processing', progress_percent: 55 }])
    const wrapper = await mountWithDetail(richDetail({
      status: 'processing', annotated_video_url: null, has_annotated_video: false,
    }))
    expect(wrapper.find('video').exists()).toBe(false)
    expect(wrapper.get('[data-testid="ctx-media"]').text()).toBe('未知 / 帧率未知')
    expect(wrapper.findAll('[data-testid="tl-block"]')).toHaveLength(1)
    expect(wrapper.get('[data-testid="tl-summary"]').text())
      .toBe('1 段 · 视频时长未知，按最后检出时刻 00:04 展示')
    expect(wrapper.findAll('[data-testid="tl-locate"]')).toHaveLength(1)
    expect(wrapper.text()).toContain('带框检测视频尚未生成')
    wrapper.unmount()
  })

  it('carries the job and frame filter into the detection list link', async () => {
    const result = richDetail().results[0]
    const wrapper = mount(DetectionFrameCard, { props: { result, jobId: 9 } })
    await wrapper.get('[data-testid="open-detections"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/detections?job_id=9&frame=20')
  })

  it('emits seek with the real frame timestamp when the keyframe is clicked', async () => {
    const result = richDetail().results[0]
    const wrapper = mount(DetectionFrameCard, { props: { result, jobId: 9, canAssess: true, canOrder: true } })
    await wrapper.get('[data-testid="frame-canvas"]').trigger('click')
    expect(wrapper.emitted('seek')?.[0]).toEqual([2000])
    await wrapper.get('[data-testid="frame-assess"]').trigger('click')
    expect(wrapper.emitted('assess')?.[0]).toEqual([result.detections[0]])
    expect(wrapper.text()).toContain('待复核')
    expect(wrapper.text()).toContain('Ⅲ级')
  })

  it('does not invent a timestamp when the frame payload omits it', async () => {
    const result = { frame_index: 20, image: { id: 3, url: '/u/f.jpg', filename: 'f.jpg' }, detections: [] }
    const wrapper = mount(DetectionFrameCard, { props: { result } })
    await wrapper.get('[data-testid="frame-canvas"]').trigger('click')
    expect(wrapper.emitted('seek')).toBeUndefined()
    expect(wrapper.text()).toContain('时刻未知')
    expect(wrapper.text()).toContain('该帧无检出记录')
  })
})
