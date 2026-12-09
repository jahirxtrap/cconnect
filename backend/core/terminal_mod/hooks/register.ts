import type { Register } from 'claude-code'

const KEPT =
  'This chat is open in CConnect, which gives each chat its own tab: open another chat or start a new one from CConnect\'s chat list. Nothing was changed.'

export const register: Register = (on) => {
  on('session.load', async ($, e, next) => (e.id === (await $.session.id()) ? next(e) : { skip: KEPT }))
}
