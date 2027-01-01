import request from './request'

export function getCurrentAgreement() {
  return request.get('/agreements/current')
}

export function getAgreementStatus() {
  return request.get('/agreements/status')
}

export function getAdminAgreement() {
  return request.get('/admin/agreement')
}

export function updateAdminAgreement(payload) {
  return request.put('/admin/agreement', payload)
}

export function getAgreementRecords(params) {
  return request.get('/admin/agreements/records', { params })
}
