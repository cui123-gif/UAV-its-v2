import request from './request'

const crud = (base) => ({
  list: (params) => request.get(base, { params }),
  create: (data) => request.post(base, data),
  update: (id, data) => request.put(`${base}/${id}`, data),
  remove: (id) => request.delete(`${base}/${id}`),
})

export const roadsApi = crud('/roads')
export const devicesApi = crud('/devices')
export const routesApi = {
  ...crud('/routes'),
  get: (id) => request.get(`/routes/${id}`),
  kml: (id) => request.get(`/routes/${id}/kml`, { responseType: 'blob' }),
}

export const tasksApi = {
  ...crud('/tasks'),
  get: (id) => request.get(`/tasks/${id}`),
  transition: (id, data) => request.post(`/tasks/${id}/transition`, data),
}

export const imagesApi = {
  list: (params) => request.get('/images', { params }),
  upload: (formData, onProgress) => request.post('/images', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (event) => {
      if (onProgress) onProgress(event.total ? Math.round((event.loaded * 100) / event.total) : 0)
    },
  }),
  remove: (id) => request.delete(`/images/${id}`),
}

export const detectionsApi = {
  list: (params) => request.get('/detections', { params }),
  get: (id) => request.get(`/detections/${id}`),
  detectImage: (imageId, params) => request.post(`/detections/detect/image/${imageId}`, null, { params }),
  detectTask: (taskId) => request.post(`/detections/detect/task/${taskId}`),
}

export const reviewsApi = {
  queue: (params) => request.get('/reviews/queue', { params }),
  submitResults: (data) => request.post('/reviews/submissions', data),
  submissions: (params) => request.get('/reviews/submissions', { params }),
  confirmEmpty: (id) => request.post(`/reviews/submissions/${id}/confirm-empty`),
  list: (params) => request.get('/reviews', { params }),
  submit: (data) => request.post('/reviews', data),
}

export const maintenanceApi = {
  candidates: (params) => request.get('/maintenance-manuals/candidates', { params }),
  get: (id) => request.get(`/maintenance-manuals/${id}`),
  generate: (data) => request.post('/maintenance-manuals/generate', data, { timeout: 125000 }),
  save: (id, data) => request.put(`/maintenance-manuals/${id}`, data),
  submit: (id, data) => request.post(`/maintenance-manuals/${id}/submit`, data),
  assignees: () => request.get('/maintenance-manuals/assignees'),
}

export const assessmentsApi = {
  list: (params) => request.get('/assessments', { params }),
  get: (id) => request.get(`/assessments/${id}`),
  generate: (detectionId) => request.post(`/assessments/generate/${detectionId}`),
  adjust: (id, data) => request.put(`/assessments/${id}`, data),
}

export const ordersApi = {
  list: (params) => request.get('/orders', { params }),
  get: (id) => request.get(`/orders/${id}`),
  create: (data) => request.post('/orders', data),
  action: (id, data) => request.post(`/orders/${id}/action`, data),
  remove: (id) => request.delete(`/orders/${id}`),
}

export const systemApi = {
  models: () => request.get('/models'),
  modelHealth: () => request.get('/models/health'),
  createModel: (data) => request.post('/models', data),
  activateModel: (id) => request.post(`/models/${id}/activate`),
  params: () => request.get('/params'),
  setParam: (key, value) => request.put(`/params/${key}`, { param_value: value }),
  logs: (params) => request.get('/logs', { params }),
  purgeLogs: () => request.post('/logs/purge'),
}

export const reportApi = {
  summary: (params) => request.get('/report/summary', { params }),
  export: (params) => request.get('/report/export', { params, responseType: 'blob' }),
  exportUrl: (params) => {
    const q = new URLSearchParams(params).toString()
    return `/api/report/export${q ? '?' + q : ''}`
  },
}

export const dashboardApi = {
  stats: (params) => request.get('/dashboard/stats', { params }),
  todos: () => request.get('/dashboard/todos'),
}

export const videoInspectionsApi = {
  list: (params) => request.get('/video-inspections', { params }),
  get: (id) => request.get(`/video-inspections/${id}`),
  upload: (formData, onUploadProgress) => request.post('/video-inspections', formData, {
    headers: { 'Content-Type': 'multipart/form-data' }, onUploadProgress,
    timeout: 30 * 60 * 1000,
  }),
  retry: (id) => request.post(`/video-inspections/${id}/retry`),
    annotatedVideo: (id) => request.get(`/video-inspections/${id}/annotated-video`, {
      responseType: 'blob', timeout: 30 * 60 * 1000,
    }),
}

export const aiApi = {
  status: () => request.get('/ai/status', { timeout: 40000 }),
  chat: (data) => request.post('/ai/chat', data, { timeout: 125000 }),
  report: (data) => request.post('/ai/report', data, { timeout: 40000 }),
  screen: (data) => request.post('/ai/screen', data, { timeout: 60000 }),
  screenProgress: (jobId) => request.get(`/ai/screen/${jobId}/progress`),
  verify: (data) => request.post('/ai/verify', data, { timeout: 60000 }),
  submit: (data) => request.post('/ai/submit', data),
  assessmentDraft: (data) => request.post('/ai/assessment/draft', data),
  assessmentConfirm: (draftId, data) => request.post(`/ai/assessment/${draftId}/confirm`, data),
  reportDraft: (data) => request.post('/ai/report/draft', data),
  orderDraft: (data) => request.post('/ai/order/draft', data),
  judgements: (params) => request.get('/ai/judgements', { params }),
  hardExamples: (params) => request.get('/ai/hard_examples', { params }),
  createHardExample: (data) => request.post('/ai/hard_examples', data),
  annotateHardExample: (id, data) => request.patch(`/ai/hard_examples/${id}/annotate`, data),
}
