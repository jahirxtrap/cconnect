import type { EngineInterface, Register } from 'claude-code'

const OWN_TOOLS = /^mcp__cconnect__/
const GROUP_INDENT = 2
const JSON_HEADERS = { 'Content-Type': 'application/json' }
const MARKDOWN_LINK = /\[([^\]\n]+)\]\(([^)\s]+)\)/g
const WEB_LINK = /^(https?|file):/
const SUGGESTION_LINK = /^cconnect:\/\/suggest\/(send|draft)\?text=(.+)$/
const SUGGESTION_PICKED = 'Pressed a suggested next step'
const UNAVAILABLE = "CConnect couldn't switch this chat right now"
const QUICK = 'quick'
const QUICK_INPUT = 'question'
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
let quickDraft = ''

type Account = { id: string; label: string }
type Model = { id: string; label: string }
type Generation = { account: string; accounts: Account[]; yolo: boolean; yolo_offered: boolean; model: string; models: Model[] }

async function generation($: EngineInterface, withModels = false): Promise<Generation | null> {
  const url = await $.env.get('CCONNECT_GENERATION_URL')
  const answer = url ? await $.http.fetch(withModels ? `${url}?models=true` : url).catch(() => null) : null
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
const MODEL = 'model'
const MODEL_TITLE = 'Model'
const MODEL_FILTER = 'filter'
const SELECT_LIMIT = 64

let choosing: { current: string; models: Model[] } | null = null
let modelFilter = ''

const modelText = (model: Model) => (model.label && model.label !== model.id ? `${model.label} · ${model.id}` : model.id)
const matching = (models: Model[], wanted: string) => models.filter((model) => modelText(model).toLowerCase().includes(wanted.toLowerCase()))

async function choicesOf($: EngineInterface, command: string, wanted: string): Promise<Choice[]> {
  const info = await generation($, command === MODEL)
  if (!info) return []
  if (command === ACCOUNT) {
    return info.accounts
      .filter((account) => account.id !== info.account && account.label.toLowerCase().startsWith(wanted))
      .map((account) => ({ value: account.label, description: `Open this chat again on ${account.label}` }))
  }
  if (command === YOLO && info.yolo_offered) {
    return YOLO_STATES.filter((state) => (state === 'on') !== info.yolo && state.startsWith(wanted)).map((state) => ({ value: state, description: `Open this chat again with YOLO ${state}` }))
  }
  if (command === MODEL) {
    return matching(info.models, wanted)
      .filter((model) => model.id !== info.model)
      .slice(0, SELECT_LIMIT)
      .map((model) => ({ value: model.id, description: model.label }))
  }
  return []
}

async function suggested($: EngineInterface, text: string, token: string, start: number) {
  const head = text.slice(0, start).trim()
  const command = [ACCOUNT, YOLO, MODEL].find((name) => head === `/${name}`)
  if (!command) return []
  return (await choicesOf($, command, token.toLowerCase())).map((choice) => ({ text: choice.value, description: choice.description }))
}

async function pickModel($: EngineInterface, id: string): Promise<void> {
  choosing = null
  await $.ui.close({ id: MODEL })
  await $.command.run({ command: MODEL, args: id })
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
type Suggestion = { mode: string; text: string }

const suggestionOf = (href: string): Suggestion | null => {
  const [, mode, text] = SUGGESTION_LINK.exec(href) ?? []
  return mode && text ? { mode, text: decodeURIComponent(text) } : null
}

const pick = ($: EngineInterface, { mode, text }: Suggestion) =>
  mode === 'draft' ? $.prompt.fill({ text: `${text} ` }) : $.prompt.submit({ text, asUser: true, consent: SUGGESTION_PICKED })

function drawing(elements: Elements, markdown: string, onPick?: (suggestion: Suggestion) => Promise<unknown>) {
  const { Box, Button, Text, Link, Markdown } = elements
  const drawn: ReturnType<typeof Markdown>[] = []
  let plain: string[] = []
  let offered: ReturnType<typeof Button>[] = []
  const flush = () => {
    if (plain.some((line) => line.trim())) drawn.push(Markdown({ text: plain.join('\n') }))
    if (offered.length) drawn.push(Box({ flexDirection: 'column', marginTop: 1, children: offered }))
    plain = []
    offered = []
  }
  for (const line of markdown.split('\n')) {
    const links = [...line.matchAll(MARKDOWN_LINK)].map((link) => ({ at: link.index ?? 0, whole: link[0], label: link[1] ?? '', href: link[2] ?? '' }))
    if (links.every((link) => WEB_LINK.test(link.href))) {
      if (offered.length) flush()
      plain.push(line)
      continue
    }
    const [first] = links
    const suggestion = first?.whole === line.trim() ? suggestionOf(first.href) : null
    if (first && suggestion) {
      if (plain.length) flush()
      const unfinished = suggestion.mode === 'draft'
      const label = unfinished ? `${suggestion.text.replace(/…$/, '')}…` : suggestion.text
      offered.push(
        onPick
          ? Button({ label, variant: unfinished ? 'secondary' : 'primary', onPress: () => onPick(suggestion) })
          : Text({ children: [Link({ href: first.href, label })] }),
      )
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
    const elements = $.ui.resolve(e)
    const { Box, Text, Input } = elements
    const takesClicks = e.viewport?.isFullscreen === true
    const pickQuick = async ({ mode, text }: Suggestion) => {
      if (mode === 'send') void ask($, text)
      else quickDraft = `${text} `
      $.ui.invalidate('ui.render')
      await $.ui.focus({ requestId: QUICK, key: QUICK_INPUT })
    }
    return Box({
      flexDirection: 'column',
      children: [
        ...turns.flatMap((turn) => [
          Text({ bold: true, children: [`❯ ${turn.question}`] }),
          turn.answer
            ? drawing(elements, turn.answer, takesClicks ? pickQuick : undefined)
            : Text({ dimColor: true, children: [turn.done ? QUICK_FAILED : '…'] }),
        ]),
        Input({
          key: QUICK_INPUT,
          placeholder: 'Ask a quick question',
          submitLabel: 'ask',
          autoFocus: true,
          value: quickDraft,
          onInput: (value) => {
            quickDraft = value
          },
          onSubmit: (value) => {
            quickDraft = ''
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

  on('command.run', { command: MODEL }, async ($, e, next) => {
    const info = await generation($, true)
    if (!info?.models.length) return next(e)
    const wanted = e.args.trim()
    if (wanted) {
      const found = info.models.find((model) => [model.id, model.label].some((name) => name.toLowerCase() === wanted.toLowerCase()))
      return next(found ? { ...e, args: found.id } : e)
    }
    choosing = { current: info.model, models: info.models }
    modelFilter = ''
    await $.ui.open({ id: MODEL, title: MODEL_TITLE, focus: true, closeOnEscape: true })
    return { text: `Models of ${labelOf(info)} · esc to close`, isTextDisplayOnly: true }
  })

  on('ui.render', { component: 'Pane', requestId: MODEL }, ($, e) => {
    const { Box, Input, Select, Text } = $.ui.resolve(e)
    if (!choosing) return Box({})
    const found = matching(choosing.models, modelFilter)
    const shown = found.slice(0, SELECT_LIMIT)
    const filtered = choosing.models.length > SELECT_LIMIT
    return Box({
      flexDirection: 'column',
      children: [
        ...(filtered
          ? [
              Input({
                key: MODEL_FILTER,
                placeholder: `Filter ${choosing.models.length} models`,
                submitLabel: 'pick',
                autoFocus: true,
                value: modelFilter,
                onInput: (value) => {
                  modelFilter = value
                  $.ui.invalidate('ui.render')
                },
                onSubmit: () => {
                  const first = shown[0]
                  if (first) void pickModel($, first.id)
                },
              }),
            ]
          : []),
        shown.length
          ? Select({
              key: MODEL,
              options: shown.map((model) => ({ value: model.id, label: modelText(model) })),
              value: shown.some((model) => model.id === choosing?.current) ? choosing.current : undefined,
              ...(filtered ? {} : { autoFocus: true as const }),
              onSelect: (value) => void pickModel($, value),
            })
          : Text({ dimColor: true, children: ['No model matches'] }),
        ...(found.length > shown.length ? [Text({ dimColor: true, children: [`${shown.length} of ${found.length} · type to narrow`] })] : []),
      ],
    })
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
    const takesClicks = e.viewport?.isFullscreen === true
    return markdown ? drawing(elements, markdown, takesClicks ? (suggestion) => pick($, suggestion) : undefined) : elements.Box({})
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
