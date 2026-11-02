import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const { status, chat, report, taskList } = vi.hoisted(() => ({
  status: vi.fn(), chat: vi.fn(), report: vi.fn(), taskList: vi.fn(),
}))

vi.mock('@/api/business', () => ({
  aiApi: { status, chat, report },
  tasksApi: { list: taskList },
}))

import AiAssistant from './AiAssistant.vue'

describe('AiAssistant', () => {
  beforeEach(() => {
    localStorage.clear(); vi.clearAllMocks()
    status.mockResolvedValue({ llm: { enabled: true, configured: true, model: 'deepseek-chat' }, vision: { status: 'online' } })
    taskList.mockResolvedValue([{ id: 9, code: 'TASK-009', name: '真实飞行巡检' }])
    chat.mockResolvedValue({ reply: '## 建议\n<script>alert(1)</script>先人工复核。', disclaimer: '仅供辅助决策' })
    report.mockResolvedValue({ reply: '# 巡检报告\n数据来自真实任务。', disclaimer: '仅供辅助决策' })
  })

  it('opens globally, shows service status and renders sanitized Markdown', async () => {
    const wrapper = mount(AiAssistant, { props: { userId: 7, canReport: true } })
    await wrapper.get('[aria-label="打开小路 AI 助手"]').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('小路')
    expect(wrapper.text()).toContain('deepseek-chat')
    expect(wrapper.text()).toContain('视觉模型在线')

    await wrapper.get('textarea').setValue('分析这处病害')
    await wrapper.get('[aria-label="发送消息"]').trigger('click')
    await flushPromises()
    expect(chat).toHaveBeenCalledWith({ messages: [{ role: 'user', content: '分析这处病害' }] })
    expect(wrapper.find('.ai-message__content h2').text()).toBe('建议')
    expect(wrapper.html()).not.toContain('<script>')
    expect(localStorage.getItem('uavits.ai.history.7')).toContain('人工复核')
  })

  it('supports report generation only for permitted roles and can clear/minimize history', async () => {
    const wrapper = mount(AiAssistant, { props: { userId: 8, canReport: true } })
    await wrapper.get('[aria-label="打开小路 AI 助手"]').trigger('click'); await flushPromises()
    expect(wrapper.find('[data-action="report"]').exists()).toBe(true)
    await wrapper.get('[data-action="report"]').trigger('click'); await flushPromises()
    expect(report).toHaveBeenCalledWith({ task_id: 9, instruction: '生成结构化巡检研判报告' })
    expect(wrapper.text()).toContain('下载报告')
    await wrapper.get('[aria-label="清空对话"]').trigger('click')
    expect(localStorage.getItem('uavits.ai.history.8')).toBe('[]')
    await wrapper.get('[aria-label="最小化小路"]').trigger('click')
    expect(wrapper.find('.ai-assistant__panel').exists()).toBe(false)

    const viewer = mount(AiAssistant, { props: { userId: 10, canReport: false } })
    await viewer.get('[aria-label="打开小路 AI 助手"]').trigger('click'); await flushPromises()
    expect(viewer.find('[data-action="report"]').exists()).toBe(false)
  })

  it('disables sending when the server model is not configured', async () => {
    status.mockResolvedValue({ llm: { enabled: false, configured: false, model: 'deepseek-chat' }, vision: { status: 'offline' } })
    const wrapper = mount(AiAssistant, { props: { userId: 11, canReport: false } })
    await wrapper.get('[aria-label="打开小路 AI 助手"]').trigger('click'); await flushPromises()
    expect(wrapper.text()).toContain('企业大模型未配置')
    expect(wrapper.get('[aria-label="发送消息"]').attributes('disabled')).toBeDefined()
  })

  it('keeps outbound chat within the server character budget', async () => {
    localStorage.setItem('uavits.ai.history.12', JSON.stringify([
      { role: 'user', content: '甲'.repeat(4000), ts: 1 },
      { role: 'assistant', content: '乙'.repeat(9000), report: true, ts: 2 },
      { role: 'user', content: '丙'.repeat(4000), ts: 3 },
    ]))
    const wrapper = mount(AiAssistant, { props: { userId: 12, canReport: false } })
    await wrapper.get('[aria-label="打开小路 AI 助手"]').trigger('click'); await flushPromises()
    await wrapper.get('textarea').setValue('新的问题')
    await wrapper.get('[aria-label="发送消息"]').trigger('click'); await flushPromises()

    const messages = chat.mock.calls[0][0].messages
    expect(messages.length).toBeLessThanOrEqual(12)
    expect(messages.every((item) => item.content.length <= 4000)).toBe(true)
    expect(messages.reduce((sum, item) => sum + item.content.length, 0)).toBeLessThanOrEqual(12000)
    expect(messages.at(-1).content).toBe('新的问题')
  })
})
