import type { EngineInterface, Register } from 'claude-code'

const OWN_TOOLS = /^mcp__cconnect__/
const GROUP_INDENT = 2
const JSON_HEADERS = { 'Content-Type': 'application/json' }
const MARKDOWN_LINK = /\[([^\]\n]+)\]\(([^)\s]+)\)/g
const WEB_LINK = /^(https?|file):/
const UNAVAILABLE = "CConnect couldn't switch this chat right now"
const QUICK = 'quick'
const QUICK_TITLE = 'Quick chat'
const QUICK_FAILED = "CConnect couldn't answer right now"
const QUICK_OPENED = 'Quick chat open · esc to close'
const ASK_TIMEOUT = 600_000
const drawn = new Map<string, string | null>()
const blocks = new Map<string, string | null>()
const asked = new Set<string>()
let accountLabel: string | null = null

type Turn = { question: string; answer: string; done: boolean }
let turns: Turn[] = []

type Account = { id: string; label: string }
type Generation = { account: string; accounts: Account[]; yolo: boolean; yolo_offered: boolean }

async function generation($: EngineInterface): Promise<Generation | null> {
  const url = await $.env.get('CCONNECT_GENERATION_URL')
  const answer = url ? await $.http.fetch(url).catch(() => null) : null
  return answer?.ok ? ((JSON.parse(answer.text) as { data?: Generation }).data ?? null) : null
}

async function retune($: EngineInterface, change: { account: string } | { yolo: boolean }, done: string): Promise<{ text: string }> {
  const url = await $.env.get('CCONNECT_GENERATION_URL')
  if (!url) return { text: UNAVAILABLE }
  const answer = await $.http.fetch(url, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(change) }).catch(() => null)
  if (answer?.ok) return { text: done }
  const reason = answer ? (JSON.parse(answer.text) as { message?: string }).message : null
  return { text: reason || UNAVAILABLE }
}

async function ask($: EngineInterface, question: string): Promise<void> {
  const turn: Turn = { question, answer: '', done: false }
  turns = [...turns, turn]
  $.ui.invalidate('ui.render')
  const url = await $.env.get('CCONNECT_ASK_URL')
  let pending = ''
  try {
    if (!url) throw new Error(QUICK_FAILED)
    const feed = $.http.stream(url, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ question }), timeoutMs: ASK_TIMEOUT })
    for await (const piece of feed) {
      if (!('text' in piece)) continue
      const lines = (pending + piece.text).split('\n')
      pending = lines.pop() ?? ''
      for (const line of lines.filter(Boolean)) {
        const event = JSON.parse(line) as { text?: string; done?: string }
        turn.answer = event.done ?? turn.answer + (event.text ?? '')
      }
      $.ui.invalidate('ui.render')
    }
  } catch {
    turn.answer ||= QUICK_FAILED
  }
  turn.done = true
  $.ui.invalidate('ui.render')
}

type Choice = { value: string; description: string }

const ACCOUNT = 'account'
const YOLO = 'yolo'
const YOLO_STATES = ['on', 'off'] as const

async function choicesOf($: EngineInterface, command: string): Promise<Choice[]> {
  const info = await generation($)
  if (!info) return []
  if (command === ACCOUNT) {
    return info.accounts
      .filter((account) => account.id !== info.account)
      .map((account) => ({ value: account.label, description: `Open this chat again on ${account.label}` }))
  }
  if (command === YOLO && info.yolo_offered) {
    return YOLO_STATES.filter((state) => (state === 'on') !== info.yolo).map((state) => ({ value: state, description: `Open this chat again with YOLO ${state}` }))
  }
  return []
}

async function suggested($: EngineInterface, text: string, token: string, start: number) {
  const head = text.slice(0, start).trim()
  const command = [ACCOUNT, YOLO].find((name) => head === `/${name}`)
  if (!command) return []
  const wanted = token.toLowerCase()
  return (await choicesOf($, command))
    .filter((choice) => choice.value.toLowerCase().startsWith(wanted))
    .map((choice) => ({ text: choice.value, description: choice.description }))
}

const labelOf = (info: Generation) => info.accounts.find((account) => account.id === info.account)?.label ?? info.account

const othersOf = (info: Generation) =>
  info.accounts
    .filter((account) => account.id !== info.account)
    .map((account) => account.label)
    .join(', ')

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

async function ran($: EngineInterface): Promise<void> {
  const url = await $.env.get('CCONNECT_RUN_URL')
  if (url) await $.http.fetch(url, { method: 'POST' })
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
  on('session.start', async ($, e, next) => {
    const started = await next(e)
    const info = await generation($)
    if (info && info.accounts.length > 1) {
      accountLabel = labelOf(info)
      $.ui.invalidate('ui.render')
      await $.command.register({ name: ACCOUNT, description: 'Open this chat again on another CConnect account', argumentHint: '[name]' })
    }
    await $.command.register({ name: QUICK, description: 'Ask a quick side question without touching this chat', argumentHint: '[question]', immediate: true })
    if (info?.yolo_offered) {
      await $.command.register({ name: YOLO, description: 'Open this chat again with YOLO on or off', argumentHint: '[on|off]' })
    }
    return started
  })

  on('command.run', { command: ACCOUNT }, async ($, e) => {
    const info = await generation($)
    if (!info) return { text: UNAVAILABLE }
    const wanted = e.args.trim().toLowerCase()
    if (!wanted) return { text: `On ${labelOf(info)} · /account <name> to switch to ${othersOf(info)}` }
    const target = info.accounts.find((account) => account.id.toLowerCase() === wanted || account.label.toLowerCase() === wanted)
    if (!target) return { text: `No signed-in account is named ${e.args.trim()}. Accounts: ${othersOf(info)}` }
    if (target.id === info.account) return { text: `This chat is already on ${target.label}` }
    return retune($, { account: target.id }, `Opening this chat again on ${target.label}…`)
  })

  on('command.run', { command: QUICK }, async ($, e) => {
    await $.ui.open({ id: QUICK, title: QUICK_TITLE, focus: true, closeOnEscape: true })
    const question = e.args.trim()
    if (question) void ask($, question)
    return { text: QUICK_OPENED }
  })

  on('ui.render', { component: 'Pane', requestId: QUICK }, ($, e) => {
    const { Box, Text, Markdown, Input } = $.ui.resolve(e)
    return Box({
      flexDirection: 'column',
      children: [
        ...turns.flatMap((turn) => [
          Text({ bold: true, children: [`❯ ${turn.question}`] }),
          turn.answer ? Markdown({ text: turn.answer }) : Text({ dimColor: true, children: [turn.done ? QUICK_FAILED : '…'] }),
        ]),
        Input({
          key: 'question',
          placeholder: 'Ask a quick question',
          submitLabel: 'ask',
          autoFocus: true,
          value: '',
          onSubmit: (value) => {
            if (value.trim()) void ask($, value.trim())
          },
        }),
      ],
    })
  })

  on('command.run', { command: YOLO }, async ($, e) => {
    const info = await generation($)
    if (!info) return { text: UNAVAILABLE }
    const asked = e.args.trim().toLowerCase()
    const yolo = asked === 'on' ? true : asked === 'off' ? false : !info.yolo
    if (yolo === info.yolo) return { text: `YOLO is already ${yolo ? 'on' : 'off'}` }
    return retune($, { yolo }, `Opening this chat again with YOLO ${yolo ? 'on' : 'off'}…`)
  })

  on('prompt.autocomplete', async ($, e, next) => {
    const offered = await next(e)
    const mine = await suggested($, e.text, e.token, e.start).catch(() => [])
    return mine.length ? { suggestions: [...offered.suggestions, ...mine] } : offered
  })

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

  on('tool.run', async ($, e, next) => {
    const told = ran($).catch(() => undefined)
    const answer = await next(e)
    await told
    return answer
  })

  on('ui.render', { component: 'SessionMode' }, ($, e, next) =>
    accountLabel ? next({ ...e, props: { ...e.props, modes: [...e.props.modes, accountLabel] } }) : next(e),
  )

  on('ui.render', { component: 'CodeBlock', props: { language: 'cconnect' } }, ($, e, next) => {
    const elements = $.ui.resolve(e)
    if (!e.props.isClosed) return elements.Box({})
    const source = e.props.source
    if (!blocks.has(source) && !asked.has(source)) {
      asked.add(source)
      void block($, source).then(() => $.ui.invalidate('ui.render'))
    }
    const markdown = blocks.get(source)
    if (markdown === undefined) return elements.Box({})
    if (markdown === null) return next(e)
    return markdown ? drawing(elements, markdown) : elements.Box({})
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
