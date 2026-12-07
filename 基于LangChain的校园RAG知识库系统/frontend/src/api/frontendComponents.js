import request from './request'

export function getRuntimeFrontendComponents(client) {
  return request.get('/frontend-components', { params: { client } })
}

export function getAdminFrontendComponents() {
  return request.get('/admin/frontend-components')
}

export function updateAdminFrontendComponents(items) {
  return request.patch('/admin/frontend-components', { items })
}

export function resetAdminFrontendComponents() {
  return request.post('/admin/frontend-components/reset')
}
