import request, { dedupeGet } from './request'

export function listConversations(appKey, config = {}) {
  return dedupeGet('/conversations', { params: { app_key: appKey }, ...config })
}

export function createConversation(appKey) {
  return request.post('/conversations', null, { params: { app_key: appKey } })
}

export function deleteConversation(id) {
  return request.delete(`/conversations/${id}`)
}

export function listMessages(id, config = {}) {
  return dedupeGet(`/conversations/${id}/messages`, config)
}

export function getRetrievalDetail(messageId) {
  return request.get(`/messages/${messageId}/retrieval-detail`)
}

export function listKnowledgeBases(appMode = 'user', config = {}) {
  return dedupeGet(appMode === 'admin' ? '/kb' : '/knowledge-bases', config)
}

export function getChatCapabilities(kbId, config = {}) {
  return dedupeGet('/chat/capabilities', { params: { kb_id: kbId }, ...config })
}

export function transcribeAudio(file) {
  const form = new FormData()
  form.append('file', file)
  return request.post('/chat/asr', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 180000
  })
}

export function listStrategies(config = {}) {
  return dedupeGet('/strategies', config)
}

export function submitFeedback(payload) {
  return request.post('/feedback', payload)
}
