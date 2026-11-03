import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import VideoInspectionView from './VideoInspectionView.vue'
import DetectionFrameCard from '@/components/video/DetectionFrameCard.vue'

const { push, auth, api, tasksApi } = vi.hoisted(() => ({
  push: vi.fn(),
  auth: { can: vi.fn((permission) => permission === 'video:write') },
  api: { list: vi.fn(), get: vi.fn(), upload: vi.fn(), retry: vi.fn() },
  tasksApi: { list: vi.fn() },
}))

vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('@/api/business', () => ({ videoInspectionsApi: api, tasksApi }))

describe('video inspection workspace', () => {
  beforeEach(() => {
    vi.clearAllMocks(); vi.useFakeTimers(); vi.clearAllTimers()
    tasksApi.list.mockResolvedValue([{ id: 1, code: 'TASK-001', name: '真实巡检' }])
    api.list.mockResolvedValue([{ id: 9, task_id: 1, filename: 'flight.mp4', status: 'processing', progress_percent: 42,
      sampled_frames: 8, positive_frames: 1, detection_count: 2 }])
    api.get.mockResolvedValue({ id: 9, status: 'completed', progress_percent: 100, results: [] })
    api.upload.mockResolvedValue({ id: 10, status: 'queued' })
    api.retry.mockResolvedValue({ id: 9, status: 'queued' })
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

  it('renders real detection boxes and navigates to disease records', async () => {
    const result = { frame_index: 20, timestamp_ms: 2000,
      image: { id: 3, url: '/uploads/TASK/frame.jpg', filename: 'frame.jpg', width: 640, height: 480 },
      detections: [{ id: 4, cls: 'surface_damage', conf: .9, bbox: [.1, .2, .3, .2] }] }
    const wrapper = mount(DetectionFrameCard, { props: { result } })
    const box = wrapper.find('.frame-detection-box')
    expect(box.attributes('style')).toContain('left: 10%')
    expect(box.attributes('style')).toContain('width: 30%')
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
