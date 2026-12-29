export const WORKLOAD_SERIES = [
  { key: 'completed_tasks', label: '完成任务', unit: '项', color: '#5ce5fe' },
  { key: 'images', label: '上传影像', unit: '张', color: '#7b9bff' },
  { key: 'detections', label: '检出病害', unit: '处', color: '#ffb55f' },
  { key: 'orders', label: '新建工单', unit: '单', color: '#6ee7b5' },
]

function count(value) {
  if (typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) return 0
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed > 0 ? Math.trunc(parsed) : 0
}

export function normalizeWorkloadRows(source) {
  if (!Array.isArray(source)) return []
  return source.map((row) => {
    const date = typeof row?.date === 'string' ? row.date.trim() : ''
    if (!date) return null
    const normalized = {
      date,
      label: typeof row.label === 'string' && row.label.trim() ? row.label.trim() : date.slice(5),
    }
    let total = 0
    for (const series of WORKLOAD_SERIES) {
      normalized[series.key] = count(row?.[series.key])
      total += normalized[series.key]
    }
    normalized.total = total
    return normalized
  }).filter(Boolean)
}

export function sumWorkloadRows(rows) {
  const totals = { total: 0 }
  for (const series of WORKLOAD_SERIES) totals[series.key] = 0
  for (const row of Array.isArray(rows) ? rows : []) {
    for (const series of WORKLOAD_SERIES) totals[series.key] += count(row?.[series.key])
    totals.total += count(row?.total)
  }
  return totals
}
