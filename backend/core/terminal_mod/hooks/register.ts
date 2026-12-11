import type { EngineInterface, Register } from 'claude-code'

const OWN_TOOLS = /^mcp__cconnect__/
const GROUP_INDENT = 2
const JSON_HEADERS = { 'Content-Type': 'application/json' }
const drawn = new Map<string, string | null>()

const textOf = (output: unknown): string => {
  if (typeof output === 'string') return output
  const blocks: unknown = Array.isArray(output) ? output : (output as { content?: unknown } | null)?.content
  if (!Array.isArray(blocks)) return JSON.stringify(output ?? '')
  return blocks.map((block: { text?: unknown } | null) => (typeof block?.text === 'string' ? block.text : '')).join('\n')
}

async function markdownOf($: EngineInterface, id: string, tool: string, input: unknown, output: unknown): Promise<string | null> {
  if (!drawn.has(id)) {
    const url = await $.env.get('CCONNECT_TOOL_URL')
    const body = JSON.stringify({ tool, input, result: output === undefined ? '' : textOf(output) })
    const answer = url ? await $.http.fetch(url, { method: 'POST', headers: JSON_HEADERS, body }) : null
    drawn.set(id, answer?.ok ? answer.text : null)
  }
  return drawn.get(id) ?? null
}

export const register: Register = (on) => {
  on('session.load', async ($, e, next) => {
    if (e.id === (await $.session.id())) return next(e)
    return { skip: (await $.env.get('CCONNECT_CHAT_KEPT')) ?? '' }
  })

  on('ui.render', { component: 'CodeBlock', props: { language: 'cconnect' } }, async ($, e, next) => {
    const url = await $.env.get('CCONNECT_BLOCK_URL')
    if (!e.props.isClosed || !url) return next(e)
    const answer = await $.http.fetch(url, { method: 'POST', body: e.props.source })
    if (!answer.ok || answer.text.startsWith('```')) return next(e)
    return $.ui.resolve(e).Markdown({ text: answer.text })
  })

  on('ui.render', { component: 'ToolResult', props: { tool: OWN_TOOLS } }, async ($, e, next) => {
    const { tool, tool_use_id: id, output, isErrored, isExpanded } = e.props
    if (isErrored || isExpanded) return next(e)
    const markdown = await markdownOf($, id, tool, {}, output)
    return markdown ? $.ui.resolve(e).Markdown({ text: markdown }) : next(e)
  })

  on('ui.render', { component: 'ToolGroup' }, async ($, e, next) => {
    const finished = e.props.calls.filter((call) => OWN_TOOLS.test(call.tool) && call.tool_use_id && !call.isRunning && !call.isErrored)
    if (e.props.isExpanded || !finished.length) return next(e)
    const shown = await Promise.all(finished.map((call) => markdownOf($, `${call.tool_use_id}:group`, call.tool, call.input, call.output)))
    const texts = shown.filter((text): text is string => !!text)
    if (!texts.length) return next(e)
    const { Box, Markdown } = $.ui.resolve(e)
    const line = await next(e)
    return Box({ flexDirection: 'column', children: [line, ...texts.map((text) => Box({ paddingLeft: GROUP_INDENT, children: [Markdown({ text })] }))] })
  })
}
