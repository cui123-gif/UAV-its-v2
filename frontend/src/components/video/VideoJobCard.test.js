import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import VideoJobCard from './VideoJobCard.vue'

const base = {
  id: 9, task_id: 1, task_code: 'TASK-001', task_name: '东环巡检', filename: 'flight.mp4',
  status: 'processing', progress_percent: 42, sampled_frames: 8, positive_frames: 1,
  detection_count: 2, has_annotated_video: false, eta_seconds: 30, elapsed_seconds: 40.6,
}

describe('VideoJobCard', () => {
  it('shows the linked task and the annotated-video state', () => {
    const wrapper = mount(VideoJobCard, { props: { job: { ...base, status: 'completed', has_annotated_video: true } } })
    expect(wrapper.get('[data-testid="job-task"]').text()).toBe('关联任务 TASK-001 · 东环巡检')
    expect(wrapper.get('[data-testid="annotated-badge"]').text()).toBe('带框视频')
    expect(wrapper.text()).toContain('已完成')
  })

  it('marks an unlinked job honestly instead of inventing a task', () => {
    const wrapper = mount(VideoJobCard, { props: { job: { ...base, task_code: undefined, task_name: undefined } } })
    expect(wrapper.text()).toContain('未关联巡检任务')
    expect(wrapper.find('[data-testid="annotated-badge"]').exists()).toBe(false)
  })

  it('renders the ETA line only when the backend sends eta_seconds', () => {
    const running = mount(VideoJobCard, { props: { job: { ...base, eta_seconds: 30.4 } } })
    expect(running.get('[data-testid="job-eta"]').text()).toContain('预计剩余 31 秒')
    expect(running.get('[data-testid="job-eta"]').text()).toContain('已用 41 秒')

    const noEstimate = mount(VideoJobCard, { props: { job: { ...base, eta_seconds: null, elapsed_seconds: null } } })
    expect(noEstimate.find('[data-testid="job-eta"]').exists()).toBe(false)

    const failed = mount(VideoJobCard, { props: { job: { ...base, status: 'failed', eta_seconds: null } } })
    expect(failed.find('[data-testid="job-eta"]').exists()).toBe(false)

    const done = mount(VideoJobCard, { props: { job: { ...base, status: 'completed', eta_seconds: null, elapsed_seconds: null } } })
    expect(done.get('[data-testid="job-eta"]').text()).toBe('已完成')
  })

  it('keeps unknown counters unrounded and exposes real stats', () => {
    const wrapper = mount(VideoJobCard, {
      props: { job: { ...base, sampled_frames: null, positive_frames: null, detection_count: null } },
    })
    expect(wrapper.get('.video-job-card__stats').text()).toContain('采样 -')
    expect(wrapper.get('.video-job-card__stats').text()).toContain('病害 -')
  })

  it('emits select, keyboard select and retry without bubbling', async () => {
    const job = { ...base, status: 'failed', error_message: '解码失败' }
    const wrapper = mount(VideoJobCard, { props: { job, canRetry: true } })
    await wrapper.trigger('click')
    expect(wrapper.emitted('select')).toEqual([[job]])
    await wrapper.trigger('keydown.enter')
    expect(wrapper.emitted('select')).toHaveLength(2)
    expect(wrapper.text()).toContain('解码失败')
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('retry')).toEqual([[job]])
    expect(wrapper.emitted('select')).toHaveLength(2)
    expect(wrapper.attributes('aria-label')).toContain('flight.mp4')
  })

  it('labels a retrying job in Chinese and hides retry without permission', () => {
    const wrapper = mount(VideoJobCard, { props: { job: { ...base, status: 'retrying' }, canRetry: false } })
    expect(wrapper.text()).toContain('重新排队')
    expect(wrapper.find('button').exists()).toBe(false)
  })
})
