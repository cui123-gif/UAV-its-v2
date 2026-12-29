import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import DetectionTimeline from './DetectionTimeline.vue'

const segments = [
  {
    seq: 1, start_ms: 2000, end_ms: 8000, start_frame: 50, end_frame: 200, duration_ms: 6000,
    frame_count: 150, detection_count: 3, max_level: 3,
    classes: [{ cls: 'longitudinal_crack', cls_name: '纵向裂缝', count: 2, max_conf: 0.91, level: 3 },
              { cls: 'pothole', cls_name: '坑槽', count: 1, max_conf: 0.77, level: 4 }],
    image_ids: [11, 12], review_status: 'pending', order_count: 1,
  },
  {
    seq: 2, start_ms: 30000, end_ms: 36000, detection_count: 1, max_level: 1,
    classes: [{ cls: 'transverse_crack', cls_name: '横向裂缝', count: 1, max_conf: 0.6, level: 1 }],
    image_ids: [13], review_status: 'confirmed', order_count: 0,
  },
]

const mountTimeline = (props = {}) => mount(DetectionTimeline, {
  props: { segments, durationMs: 60000, activeMs: null, canWrite: true, ...props },
})

describe('DetectionTimeline', () => {
  it('renders one proportional block per segment coloured by max level', () => {
    const wrapper = mountTimeline()
    const blocks = wrapper.findAll('[data-testid="tl-block"]')
    expect(blocks).toHaveLength(2)
    expect(blocks[0].attributes('style')).toContain('left: 3.33%')
    expect(blocks[0].attributes('style')).toContain('width: 10%')
    expect(blocks[0].attributes('style')).toContain('background: rgb(255, 122, 69)')
    expect(blocks[1].attributes('style')).toContain('left: 50%')
    expect(blocks[1].attributes('style')).toContain('background: rgb(64, 158, 255)')
    expect(wrapper.get('[data-testid="tl-summary"]').text()).toBe('2 段 · 全长 01:00')
  })

  it('lists real timestamps, classes, level and review state in Chinese', () => {
    const wrapper = mountTimeline()
    const rows = wrapper.findAll('.tl-row')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('00:02–00:08')
    expect(rows[0].text()).toContain('纵向裂缝 ×2、坑槽 ×1')
    expect(rows[0].text()).toContain('Ⅲ级 严重')
    expect(rows[0].text()).toContain('待复核')
    expect(rows[0].text()).toContain('病害 3 · 工单 1')
    expect(rows[1].text()).toContain('00:30–00:36')
    expect(rows[1].text()).toContain('已确认')
  })

  it('emits seek with the real segment start when a block or 定位 is clicked', async () => {
    const wrapper = mountTimeline()
    await wrapper.findAll('[data-testid="tl-block"]')[1].trigger('click')
    await wrapper.findAll('[data-testid="tl-locate"]')[0].trigger('click')
    expect(wrapper.emitted('seek')).toEqual([[30000], [2000]])
  })

  it('emits select-image with the underlying image id only for writers', async () => {
    const writer = mountTimeline()
    await writer.findAll('[data-testid="tl-frame"]')[0].trigger('click')
    expect(writer.emitted('select-image')).toEqual([[11]])

    const reader = mountTimeline({ canWrite: false })
    expect(reader.find('[data-testid="tl-frame"]').exists()).toBe(false)
    await reader.findAll('[data-testid="tl-locate"]')[0].trigger('click')
    expect(reader.emitted('seek')).toEqual([[2000]])
  })

  it('shows an honest empty state and no blocks when nothing was detected', () => {
    const wrapper = mountTimeline({ segments: [] })
    expect(wrapper.findAll('[data-testid="tl-block"]')).toHaveLength(0)
    expect(wrapper.find('[data-testid="tl-track"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="tl-empty"]').text()).toBe('本段视频未检出病害')
    expect(wrapper.find('.tl-row').exists()).toBe(false)
  })

  it('scales against the last detected time when the video duration is unknown', () => {
    const wrapper = mountTimeline({ durationMs: null })
    const blocks = wrapper.findAll('[data-testid="tl-block"]')
    expect(blocks).toHaveLength(2)
    expect(blocks[1].attributes('style')).toContain('left: 83.33%')
    expect(wrapper.get('[data-testid="tl-span"]').text()).toBe('00:36')
    expect(wrapper.get('[data-testid="tl-summary"]').text())
      .toBe('2 段 · 视频时长未知，按最后检出时刻 00:36 展示')
    expect(wrapper.findAll('.tl-row')).toHaveLength(2)
    expect(wrapper.findAll('[data-testid="tl-locate"]')[0].text()).toBe('00:02–00:08')
  })

  it('moves the playhead with the current video time and flags the active segment', () => {
    const wrapper = mountTimeline({ activeMs: 33000 })
    const playhead = wrapper.get('[data-testid="tl-playhead"]')
    expect(playhead.attributes('style')).toContain('left: 55%')
    expect(wrapper.findAll('.tl-row')[0].classes()).not.toContain('is-active')
    expect(wrapper.findAll('.tl-row')[1].classes()).toContain('is-active')
    expect(wrapper.findAll('[data-testid="tl-block"]')[1].classes()).toContain('is-active')
  })

  it('labels missing payload values as unknown instead of inventing them', () => {
    const wrapper = mountTimeline({
      durationMs: null,
      segments: [{ seq: 1, start_ms: null, end_ms: null, max_level: null, review_status: null, classes: [] }],
    })
    const row = wrapper.get('.tl-row')
    expect(row.text()).toContain('时长未知–时长未知')
    expect(row.text()).toContain('无类别信息')
    expect(row.text()).toContain('等级未知')
    expect(row.text()).toContain('复核状态未知')
    expect(row.text()).toContain('病害 - · 工单 -')
  })
})
