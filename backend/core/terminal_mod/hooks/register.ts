import type { Register } from 'claude-code'

export const register: Register = (on) => {
  on('session.load', async ($, e, next) => {
    if (e.id === (await $.session.id())) return next(e)
    return { skip: (await $.env.get('CCONNECT_CHAT_KEPT')) ?? '' }
  })

  on('ui.render', { component: 'CodeBlock', language: 'cconnect' }, async ($, e, next) => {
    const url = await $.env.get('CCONNECT_BLOCK_URL')
    if (!e.isClosed || !url) return next(e)
    const answer = await $.http.fetch(url, { method: 'POST', body: e.source })
    if (!answer.ok || answer.text.startsWith('```')) return next(e)
    const { Markdown } = $.ui.resolve(e)
    return h(Markdown, { text: answer.text })
  })
}
