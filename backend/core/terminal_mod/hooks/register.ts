import type { EngineInterface, Register } from 'claude-code'

const OWN_TOOLS = /^mcp__cconnect__/
const GROUP_INDENT = 2
const JSON_HEADERS = { 'Content-Type': 'application/json' }
const MARKDOWN_LINK = /\[([^\]\n]+)\]\(([^)\s]+)\)/g
const WEB_LINK = /^(https?|file):/
const drawn = new Map<string, string | null>()
const blocks = new Map<string, string | null>()
const asked = new Set<string>()

const textOf = (output: unknown): string => {
  if (typeof output === 'string') return output
  const blocks: unknown = Array.isArray(output) ? output : (output as { content?: unknown } | null)?.content
  if (!Array.isArray(blocks)) return JSON.stringify(output ?? '')
  return blocks.map((block: { text?: unknown } | null) => (typeof block?.text === 'string' ? block.text : '')).join('\n')
}

async function draw($: EngineInterface, id: string, tool: string, input: unknown, output: unknown): Promise<void> {
  const url = await $.env.get('CCONNECT_TOOL_URL')
  const body = JSON.stringify({ tool, input, result: output === undefined ? '' : textOf(output) })
  const answer = url ? await $.http.fetch(url, { method: 'POST', headers: JSON_HEADERS, body }).catch(() => null) : null
  drawn.set(id, answer?.ok ? answer.text : null)
}

type Elements = ReturnType<EngineInterface['ui']['resolve']>

function drawing(elements: Elements, markdown: string) {
  const { Box, Text, Link, Markdown } = elements
  const drawn: ReturnType<typeof Markdown>[] = []
  let plain: string[] = []
  const flush = () => {
    if (plain.length) drawn.push(Markdown({ text: plain.join('\n') }))
    plain = []
  }
  for (const line of markdown.split('\n')) {
    const links = [...line.matchAll(MARKDOWN_LINK)].map((link) => ({ at: link.index ?? 0, whole: link[0], label: link[1] ?? '', href: link[2] ?? '' }))
    if (links.every((link) => WEB_LINK.test(link.href))) {
      plain.push(line)
      continue
    }
    flush()
    const pieces: (string | ReturnType<typeof Link>)[] = []
    let at = 0
    for (const link of links) {
      pieces.push(line.slice(at, link.at), Link({ href: link.href, label: link.label }))
      at = link.at + link.whole.length
    }
    pieces.push(line.slice(at))
    drawn.push(Text({ children: pieces.filter((piece) => piece !== '') }))
  }
  flush()
  const [only] = drawn
  return drawn.length === 1 && only ? only : Box({ flexDirection: 'column', children: drawn })
}

async function block($: EngineInterface, source: string): Promise<void> {
  const url = await $.env.get('CCONNECT_BLOCK_URL')
  const answer = url ? await $.http.fetch(url, { method: 'POST', body: source }).catch(() => null) : null
  blocks.set(source, answer?.ok && !answer.text.startsWith('```') ? answer.text : null)
}

function shown($: EngineInterface, id: string, tool: string, input: unknown, output: unknown): string | null {
  if (!drawn.has(id) && !asked.has(id)) {
    asked.add(id)
    void draw($, id, tool, input, output).then(() => $.ui.invalidate('ui.render'))
  }
  return drawn.get(id) ?? null
}

export const register: Register = (on) => {
  on('session.load', async ($, e, next) => {
    if (e.id === (await $.session.id())) return next(e)
    return { skip: (await $.env.get('CCONNECT_CHAT_KEPT')) ?? '' }
  })

  on('tool.call', { tool: OWN_TOOLS }, async ($, e, next) => {
    const answer = await next(e)
    const { tool, tool_use_id: id, ...input } = e
    if (!answer.deny && !answer.isError) await draw($, id, tool, input, answer.result).catch(() => drawn.set(id, null))
    return answer
  })

  on('ui.render', { component: 'CodeBlock', props: { language: 'cconnect' } }, ($, e, next) => {
    if (!e.props.isClosed) return next(e)
    const source = e.props.source
    if (!blocks.has(source) && !asked.has(source)) {
      asked.add(source)
      void block($, source).then(() => $.ui.invalidate('ui.render'))
    }
    const markdown = blocks.get(source)
    return markdown ? drawing($.ui.resolve(e), markdown) : next(e)
  })

  on('ui.render', { component: 'ToolResult', props: { tool: OWN_TOOLS } }, ($, e, next) => {
    const { tool, tool_use_id: id, output, isErrored, isExpanded } = e.props
    if (isErrored || isExpanded) return next(e)
    const markdown = shown($, id, tool, {}, output)
    return markdown ? drawing($.ui.resolve(e), markdown) : next(e)
  })

  on('ui.render', { component: 'ToolGroup' }, async ($, e, next) => {
    const finished = e.props.calls.filter((call) => OWN_TOOLS.test(call.tool) && !call.isRunning && !call.isErrored)
    const texts = e.props.isExpanded
      ? []
      : finished.map((call) => (call.tool_use_id ? shown($, call.tool_use_id, call.tool, call.input, call.output) : null)).filter((text): text is string => !!text)
    if (!texts.length) return next(e)
    const elements = $.ui.resolve(e)
    const line = await next(e)
    const { Box } = elements
    return Box({ flexDirection: 'column', children: [line, ...texts.map((text) => Box({ paddingLeft: GROUP_INDENT, children: [drawing(elements, text)] }))] })
  })
}
