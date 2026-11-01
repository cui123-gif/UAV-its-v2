import request from './request'
import { tokenStore } from './request'

export const authApi = {
  login: (data) => request.post('/auth/login', data),
  demoLogin: (role) => request.post('/auth/demo-login', { role }),
  health: () => request.get('/health'),
  logout: (data) => request.post('/auth/logout', data),
  me: () => request.get('/auth/me'),
  changePassword: (data) => request.put('/auth/password', data),
}

export const usersApi = {
  list: (params) => request.get('/users', { params }),
  create: (data) => request.post('/users', data),
  update: (id, data) => request.put(`/users/${id}`, data),
  remove: (id) => request.delete(`/users/${id}`),
  resetPassword: (id, newPassword) =>
    request.put(`/users/${id}/password`, { new_password: newPassword }),
}

export const metaApi = {
  categories: () => request.get('/meta/categories'),
  levels: () => request.get('/meta/levels'),
  roles: () => request.get('/meta/roles'),
  taskStatus: () => request.get('/meta/task-status'),
  myPerms: () => request.get('/meta/me/perms'),
}

export { tokenStore }
