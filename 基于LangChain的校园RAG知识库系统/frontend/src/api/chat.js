import request from './request'

export function listConversations(appKey) {
  return request.get('/conversations', { params: { app_key: appKey } })
}

export function createConversation(appKey) {
  return request.post('/conversations', null, { params: { app_key: appKey } })
}

export function deleteConversation(id) {
  return request.delete(`/conversations/${id}`)
}

export function listMessages(id) {
  return request.get(`/conversations/${id}/messages`)
}

export function getRetrievalDetail(messageId) {
  return request.get(`/messages/${messageId}/retrieval-detail`)
}

export function listKnowledgeBases(appMode = 'user') {
  return request.get(appMode === 'admin' ? '/kb' : '/knowledge-bases')
}

export function getChatCapabilities(kbId) {
  return request.get('/chat/capabilities', { params: { kb_id: kbId } })
}

export function transcribeAudio(file) {
  const form = new FormData()
  form.append('file', file)
  return request.post('/chat/asr', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 180000
  })
}

export function listStrategies() {
  return request.get('/strategies')
}

export function submitFeedback(payload) {
  return request.post('/feedback', payload)
}
