import { onMounted, onUnmounted } from 'vue'

// A deliberate click can reload a queue. Background polling never resets a draft.
export function useWorklistRefresh(load) {
  const refresh = () => load()
  onMounted(() => window.addEventListener('refresh-worklist', refresh))
  onUnmounted(() => window.removeEventListener('refresh-worklist', refresh))
}
