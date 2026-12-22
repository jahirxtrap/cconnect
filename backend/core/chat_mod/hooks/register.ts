import type { Register } from 'claude-code'

const UNSCHEDULE = 'cconnect-unschedule'
const UNKNOWN = 'No scheduled job'

export const register: Register = (on) => {
  on('ui.render', { component: 'Pane', requestId: UNSCHEDULE }, async ($, e) => {
    const { Text } = $.ui.resolve(e)
    const { isError, text } = await $.tool.call({ tool: 'CronDelete', id: e.props.title })
    return h(Text, null, isError && !text.includes(UNKNOWN) ? 'kept' : 'gone')
  })
}
