<template>
  <div class="answer-body" @click="handleClick" v-html="html"></div>
</template>

<script>
import { renderAnswerHtml } from '../utils/answerHtml'

export default {
  name: 'AnswerContent',
  props: {
    content: { type: String, default: '' },
    citations: { type: Array, default: () => [] },
    preRendered: { type: String, default: '' }
  },
  emits: ['cite'],
  computed: {
    html() {
      if (this.preRendered) {
        return this.preRendered
      }
      return renderAnswerHtml(this.content, this.citations)
    }
  },
  methods: {
    handleClick(event) {
      const target = event.target.closest('.cite-ref')
      if (!target) {
        return
      }
      const raw = target.getAttribute('data-indices') || ''
      const indices = raw.split(',').filter(Boolean).map(Number)
      if (indices.length) {
        this.$emit('cite', indices)
      }
    }
  }
}
</script>
