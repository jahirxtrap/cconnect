## Manage Claude Code itself

The **Claude** screen is a remote manager for the Claude Code install on the
PC:

- See the active CLI version, switch where it comes from, update it, and read
  the official changelog without leaving the app.
- Browse any **marketplace** catalog and install **plugins** from the app;
  enable, disable, update, or uninstall the ones you have. A plugin with a newer
  version shows an **Update** tag, and one that needs a newer Claude Code says
  so instead of showing as active. **Update all** refreshes every marketplace
  and updates each plugin with a newer version, and the open chats reload once
  at the end.
- Add or remove **MCP servers**, with the credentials or environment variables
  they need, and marketplaces. A remote server can go to your account as a
  **claude.ai connector** instead, to have it on the web, desktop and mobile too.
- **Install from a link** an MCP server, a plugin, a marketplace, an ACP agent or
  a pack, from a web page, a message or a card Claude offers; the app shows what
  it runs before installing anything. The syntax is in the
  [[Install links]].
- Read the **skills** your plugins provide, and view or delete Claude's
  **memories**, globally or per project.
- Keep your own standing instructions in a **user prompt** editable from the
  app — it rides along every conversation.
- See your **plan usage** at a glance — a bar per limit window: current session,
  this week with where it went by product, and the per-model weekly caps, each
  with its reset time.
- Keep several **Claude accounts** on one backend and switch between them.

### Multiple accounts

One backend can hold more than one Claude login. Add an account from the Claude
screen and sign in without leaving the app: it hands you a link — open it on
whatever device you like, approve the account there and paste the code back.
Each account keeps its own credentials and its own plan, so the models and fast
mode offered are the ones that account has, and its dialog says when the sign-in
expires. A chat whose account was signed out says so and signs in again from there.

Everything else is one configuration for all of them — conversation history,
MCP servers, plugins, skills, settings and memories — so switching accounts only
changes who pays for the turn, not what you see.

An MCP server that asks for a sign-in takes one for every account: sign in, again
or out from its card in the Claude screen, and the chats of all your accounts
use it. If you finish the sign-in on another device and its last page doesn't
load, paste that page's address back.

Pick the account per chat from the composer bar, or set the default from the
Claude screen's header or in Settings.

### Model providers

An account doesn't have to be a Claude login. A **provider** one points the CLI
at an address of your own, anything answering the Anthropic API or OpenAI's, which
CConnect tells apart by itself — a model running on your machine with
[Ollama](https://ollama.com), or a gateway like
[OmniRoute](https://github.com/diegosouzapw/OmniRoute) standing in front of
hundreds of them. Give it the address and, if it asks for one, a token, an API
key or a header of your own; the models it serves become the list you pick from,
and the account keeps the one chats start with and how full the context gets
before they compact. Models that cannot call tools are left out, since Claude
Code needs them for everything it does. A provider's image, video and audio models
make pictures, clips and sound in the chat.

An account can also move between backends. Export it and you get a small zip
holding its credentials and its own settings. Import it from the same dialog you
add an account in: it always lands on a **new** account.

## Mods

Claude Code mods are plugins that change what Claude shows and how it behaves:
panes that stay beside the chat and update as it works, a band above the
composer, a status line, notices and commands of their own. CConnect draws them
in its own style instead of as terminal text, on desktop, web and Android alike.

Panes open in the side panel's **Mods** view, one tab each, and take the same
shortcuts as the chat's tabs. The band sits on top of the composer with the mods'
status line under it, and its bar hides and shows it; with **Collapsible mods
band** off in Settings that is left to a shortcut of your own. **Mods**, on by
default in the server settings, shows what mods report in any chat; panes and the
band also need persistent sessions. Mods are experimental.

**Reload plugins** under ⋮ in the Mods view, or `/reload-plugins` and
`/reload-skills` in the composer, bring in what you changed without leaving the
chat.

They install like any plugin, from a marketplace or from a folder. When Claude
writes one for you in a chat, CConnect asks before turning it on for that
session, and **Mods from chats** in the catalog installs it for every chat. In
the Claude screen a mod's card lists its commands and, in plain words, what it
reaches (the interface, your files, programs, the internet, requests to Claude),
and its options are edited from there.

## Built-in features

On top of plain Claude Code, the backend ships a few helpers so they're
available out of the box from the phone:

- **Cross-project progress check.** Ask things like _"how's the README I left
  running in <other-project> going?"_ and Claude summarizes that other
  session's latest activity into Done / Pending / Files touched / Next step,
  without you having to open it.
- **Editable system prompt.** Your personal additions go in the user prompt,
  edited straight from the Claude screen.
- **ACP agents.** A view for either panel runs agents that speak the Agent
  Client Protocol, such as Copilot, Codex or Gemini, installed from the
  official catalog or added by hand, with their chats listed on the left like
  Claude's. They hand you files and answer with galleries, PDFs and next-step
  buttons like Claude does, show the account they use, and a new chat starts
  with the model and options you last picked for that agent. With chats opening
  in a terminal they run in `cconnect-acp`, which looks like Claude Code and
  offers what the app's view does: their commands and settings, signing in,
  their questions as forms, and files limited to the chat's folder and its
  shared folder.
- **Delegation.** Claude can hand a task to another AI and get its answer
  back: an ACP agent, an agent CLI added under ACP agents, or another of your
  Claude accounts once its sheet says Claude can use it. Claude can also install
  an agent from the catalog when you ask.
- **Its own setup.** Ask Claude to install, update, turn on and off or uninstall
  plugins, marketplaces, MCP servers and skills, as the Claude screen does. Each
  built-in tool can be turned off under **Tools** in the server settings.
