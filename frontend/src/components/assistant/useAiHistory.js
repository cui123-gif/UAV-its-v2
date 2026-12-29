import { ref } from 'vue'

const MAX_HISTORY = 20

export function useAiHistory(userId) {
  const key = `uavits.ai.history.${userId}`
  let initial = []
  try {
    const stored = JSON.parse(localStorage.getItem(key) || '[]')
    initial = Array.isArray(stored) ? stored.slice(-MAX_HISTORY) : []
  } catch { initial = [] }
  const history = ref(initial)

  function persist() {
    history.value = history.value.slice(-MAX_HISTORY)
    localStorage.setItem(key, JSON.stringify(history.value))
  }
  function add(message) {
    history.value.push({ ...message, ts: message.ts || Date.now() })
    persist()
  }
  function clear() {
    history.value = []
    persist()
  }
  return { history, add, clear, key }
}
