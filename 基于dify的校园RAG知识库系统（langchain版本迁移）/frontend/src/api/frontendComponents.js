import request, { dedupeGet } from './request'

export function getRuntimeFrontendComponents(client, config = {}) {
  return dedupeGet('/frontend-components', { params: { client }, ...config })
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
