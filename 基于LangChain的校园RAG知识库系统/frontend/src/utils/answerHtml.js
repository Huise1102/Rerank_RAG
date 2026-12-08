import { marked } from 'marked'
import DOMPurify from 'dompurify'

marked.setOptions({ gfm: true, breaks: true })

const CACHE_LIMIT = 64
const cache = new Map()

function expandIndices(group) {
  const result = []
  for (const part of group) {
    const range = part.match(/^(\d+)-(\d+)$/)
    if (range) {
      const start = Number(range[1])
      const end = Math.min(Number(range[2]), start + 50)
      for (let index = start; index <= end; index += 1) {
        result.push(index)
      }
    } else if (/^\d+$/.test(part)) {
      result.push(Number(part))
    }
  }
  return result
}

function decorateCitations(html, citations) {
  const maxIndex = citations.length
  if (!maxIndex) {
    return html
  }
  const valid = new Set(citations.map((item, position) => item.index ?? position + 1))
  return html.replace(
    /\[(\d+(?:\s*-\s*\d+)?(?:\s*,\s*\d+(?:\s*-\s*\d+)?)*)\]/g,
    (whole, inner) => {
      const indices = [...new Set(expandIndices(inner.split(',').map((item) => item.trim())))]
      if (!indices.length || indices.every((index) => index > maxIndex)) {
        return whole
      }
      const invalid = indices.every((index) => !valid.has(index))
      const className = invalid ? 'cite-ref cite-ref--invalid' : 'cite-ref'
      const title = invalid ? `编号 ${indices.join(', ')} 没有对应的来源卡片` : '点击定位引用来源'
      const label = inner.replace(/\s+/g, '')
      return `<span class="${className}" data-indices="${indices.join(',')}" title="${title}">[${label}]</span>`
    }
  )
}

function hash(value) {
  let result = 5381
  const text = String(value || '')
  for (let index = 0; index < text.length; index += 1) {
    result = (result * 33) ^ text.charCodeAt(index)
  }
  return (result >>> 0).toString(36)
}

function signature(content, citations) {
  const citationKey = (citations || [])
    .map((item, position) => `${item.index ?? position + 1}:${item.doc_title || item.filename || ''}`)
    .join('|')
  return `${content.length}:${hash(content)}:${citations?.length || 0}:${hash(citationKey)}`
}

export function renderAnswerHtml(content, citations = []) {
  const source = content || ''
  if (!source) return ''
  const key = signature(source, citations)
  const hit = cache.get(key)
  if (hit !== undefined) {
    cache.delete(key)
    cache.set(key, hit)
    return hit
  }
  let rendered = ''
  try {
    rendered = marked.parse(source)
  } catch {
    rendered = source.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  }
  rendered = decorateCitations(rendered, citations)
  const html = DOMPurify.sanitize(rendered, { ADD_ATTR: ['title', 'data-indices'] })
  cache.set(key, html)
  if (cache.size > CACHE_LIMIT) {
    cache.delete(cache.keys().next().value)
  }
  return html
}

export function peekAnswerHtml(content, citations = []) {
  if (!content) return ''
  return cache.get(signature(content, citations)) || ''
}
