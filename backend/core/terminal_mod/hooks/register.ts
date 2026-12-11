import type { Register } from 'claude-code'

export const register: Register = (on) => {
  on('session.load', async ($, e, next) => {
    if (e.id === (await $.session.id())) return next(e)
    return { skip: (await $.env.get('CCONNECT_CHAT_KEPT')) ?? '' }
  })
}
