import { onBeforeUnmount, ref } from 'vue'

export function useLiveClock() {
  const now = ref(new Date())
  const timer = window.setInterval(() => { now.value = new Date() }, 1000)
  onBeforeUnmount(() => window.clearInterval(timer))
  return now
}
