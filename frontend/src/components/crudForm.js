export function prepareCrudPayload(form, fields) {
  const data = {}
  for (const field of fields) {
    const value = form[field.prop]
    if (field.required && (value === undefined || value === null || String(value).trim() === '')) {
      return { error: `请填写${field.label || '必填项'}` }
    }
    if (field.type === 'number') {
      if (value === '' || value === null || value === undefined) data[field.prop] = null
      else {
        const number = Number(value)
        if (!Number.isFinite(number)) return { error: `${field.label}必须是数字` }
        data[field.prop] = number
      }
    } else if (field.type === 'json' && typeof value === 'string') {
      try {
        data[field.prop] = value.trim() ? JSON.parse(value) : null
      } catch {
        return { error: `${field.label}必须是有效的 JSON` }
      }
    } else if (value !== undefined) data[field.prop] = typeof value === 'string' ? value.trim() : value
  }
  return { data }
}
