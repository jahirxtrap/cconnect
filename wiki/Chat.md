## In the chat

Claude Code's own slash commands show up in the composer, plus a `/usage` view
of your plan's token limits, and `@` lists your subagents to hand the message
to one. A message that starts with `!` runs as a shell command, like `!` in
Claude Code, and Claude reads the command and its output and answers; it runs
in the folder Claude's own shell is in, and the menu offers the chat's earlier
commands. It takes the security key, like the
terminal. The context ring in the composer bar shows how full the context is,
your session and weekly limits, how long the cache has left and, under **Media**,
the pictures and documents that travel with each message: once it is full, Claude
Code leaves the oldest ones out. A **quick
chat** button opens a pane under the chat for a throwaway question — handy to
ask something while a long task keeps running, without derailing it. While the
chat's Claude process is running, that Claude answers from the whole
conversation, without tools, and the question stays out of the chat; otherwise
a separate Claude answers it from the chat's latest messages.

**Queue** keeps your messages flowing: send another while Claude is still
working and it waits above the composer until Claude Code takes it, in order,
and only then shows in the chat. **Send now** in the queue hands it over at
once, Stop sends whatever is still waiting, and anything still waiting comes
back if you reload or resume the chat. A message whose files are still uploading
waits there too, showing how far they are, and what you send next goes after it.
A message sent before Claude has started
answering the previous one replaces it: that answer is dropped and Claude goes
straight to the new message. With **Quick reply** on in Settings → Generation, a
message you send while Claude works goes into the chat at once, and Claude
answers it right away in a line under it without stopping the task; it acts on
what you asked at its next step. Claude Code gives no quick replies while a mod
is enabled or with a model provider's account, so messages wait in the queue as
if it were off. A message that does not arrive because the connection drops stays at
the end of the chat with **Send again**.

**Date while scrolling**, in Settings → Interface, puts the day you are reading on the
button that goes to the end of the chat; press it to go to another day.

**Chats write to each other.** Ask Claude to tell another chat something, by its
name, and it does, also when that chat is closed: CConnect starts it in the
background with the account, model and permission mode of the one that writes. When
several chats share the name, Claude sees what each one is about and picks the one
that fits, or asks you which. The message looks the same in both chats, under the name
of the other one, with a button that opens it in a tab. A message from a chat in a different permission mode waits in the
other one until you allow it, once or with **Always allow**, which Settings →
Server → Sessions lists and takes back. With a project locked, only its own chats
are in reach. Claude can also send files along, open a new chat when you ask for one,
and reach the chats of another server, one of the SSH hosts in Connections that runs
CConnect too: see [[The PC]]. From a terminal, or over SSH from another machine,
`cconnect send` does the same: see [[Getting started]].

**Questions come as forms.** When Claude needs something from you it asks in
the chat itself — choices, text fields, toggles and a note kept apart from the
answer — and longer questions arrive as pages you move through. An MCP server
that needs a value or wants you to open a page asks the same way. Replies can
carry more than text too: galleries, audio, PDFs, office documents, ebooks and
live previews, from the server or from the web, each with a tag that says the
file's extension. The files Claude hands you come as cards: a tap opens one, its
menu has the rest of its actions, and under several of them **Save** and **Save
as** take them all. There are also drawings
once **Drawings in replies** is on in Settings → Tools: a checklist or a diagram
sketched right in the reply, that opens large like an image to save, share or save
to Shared. Ask what the session is spending and the plan usage is
drawn in the chat, and ask it to compact and it does, then goes on with whatever you
asked for after it.

**Ask to be told.** Tell Claude to let you know when something ends, or to remind you
at a given time, and it notifies the devices that have that chat open in a tab, or every
device with CConnect open when none has it; a tap opens the
chat. **Notifications**, in the Device settings, turns off on that device the ones
**Sent by Claude** or **Sent by mods**; while no device takes them, Claude's wait for the
first one that does. A notification that asks for a permission brings its buttons, so you
answer without opening the app, once the phone is unlocked. Each device keeps its
notifications until you see the chat there, and one that waits for your answer leaves
them all as soon as you give it. On the desktop and the web the app's icon counts the
ones you have not seen.

**Code reviews** end in a list of findings, each with how serious it is and whether it
was confirmed. A tap on one opens the file at its line with only what changed there.

**Attachments** travel with your message: tap the clip, pick any files, or
photos and videos from **Gallery** on a phone, and they land on the PC before
the prompt runs. Claude
sees images as images and opens other files directly. Pasting works without
clicking the box first: files and images become attachments, text goes into the
message. **Capture screen** and **Crop screen**, in the Companion's **+** menu,
attach what is on your screen, whole or the part you drag over; Android and the
browser ask each time. Sharing text, a link or files from another Android app puts them in the
chat, or in the Companion while its bubble is on.

**Images, videos and audio** come from the model menu: with the models of a
provider account that make them, describe a picture, a clip or the music, or
write what a voice should say, and pick the options the model offers, such as
the size and how many pictures, the length and resolution of a video or the
voice. An image model shows its price per picture and can take an attached
picture to start from. What they make lands in the project's `generations`
folder, under `images`, `videos` or `audio`. Videos come from providers with the
standard video API, such as OpenRouter.

**Rewind** takes a conversation back to an earlier point. Pick the moment,
preview what would change on disk, and roll back the conversation alone or code
and conversation together. Until your next message the chat offers **Undo**.
**Earlier points** at the end of the list reaches the stretches before each
compaction, to fork from.

**Fork** copies a chat into a new one and leaves the original as it is: the
whole conversation from the chat's menu, or up to a point from Rewind or from
the row under each reply, which also shares and copies it.

**Reply** answers a message from the row under it; with part of the reply
selected, the same button answers just that part. The quote rides above what you
write and stays on your message once sent; a tap on it takes you back to the
message. **Reply**, in the menu of a photo or a file of the chat, answers that one, and
in the menu of a change Claude made to a file, that change. Select some of its lines and
**Reply to the selection** answers only those.

**Capture** turns a reply into an image from the camera in the row under it;
with part of it selected, only that part. Window, Background and Line numbers
dress it up; Copy puts it on the clipboard, and the ⋮ menu saves, opens or
shares it.

**Right-click** opens CConnect's own menu: Copy, Reply to the selection, Capture
the selection and Select all on selected text, Open and Copy link on a link, and
the image's own menu in the viewer and the gallery. On the button of a side panel
it offers **Reset size**. Shift + right-click brings the system's menu.

Links and the files you mention with `@` show as links inside your own messages
too, with the file's icon. An external link asks before it opens, in the chat, in
the files you open, in mods and in the terminal, and opens in your browser, never
inside CConnect; **External link confirmation** in the Interface settings
turns that off.

A file the app saves for you — a capture, a note, a drawing, a screenshot, an
export, a backup — is named after what it holds and when it was made, like
`Umbral_de_compactado-20261206-112805.png`. What you save, share or open shows
up in the transfers panel, and a tap there opens the file; on the desktop
**Show in folder** reveals a download where it was saved. Several files are all
listed from the start and go three at a time, and one whose name is taken gets a
number instead of replacing the file that was there.

**Listen** reads a reply aloud — from the row under it, or just the part you
select — with the voices the system ships. **Read aloud** in the Device settings
picks the voice and the speed, and can read the last reply by itself when the
work is done, always or only while the app is in the background.

**Arrow up walks back** through what you already sent in this chat, straight
from the composer, and arrow down comes forward again, giving back what you were
writing at the end. Holding **Send** (right-click on the desktop) lists them to
pick one.

**Continue** picks up a turn that stopped halfway, and a passing error from
Anthropic's servers offers **Retry** instead.

**Dictate instead of typing.** The microphone next to Send writes what you say
into the composer as you speak. On Android it uses the phone's own recogniser,
which works offline once the language is downloaded. Attach and the slash
commands are in the **+** menu beside it.

**Persistent sessions** keep a chat's Claude process running while you have it
open, so a message is answered right away and commands can keep working in the
background between turns. **Sessions** in the Server settings chooses how many
chats and ACP agents may keep one at once and how long each waits after the last
device closes it. An ACP agent counts that wait from the moment no device has its
chat in view, and starts again when you write to it. You can close either yourself
from the chat's header or its menu in the list, or ask
Claude to: at once, after a while or as soon as it finishes, which frees the
memory it takes. Closing another chat's takes the security key. Whatever
runs in the background is listed under **Running** in that header, each task
with a button to stop it, and while Claude waits on that work the chat shows
**Waiting** with the tasks it waits for. A tool that takes more than two minutes moves
there on its own, so Claude can go on with the rest. A `/loop` or a scheduled task keeps
the session open too, even with the app closed, and what it asks Claude shows in the chat
as **Scheduled message**. The ones to come are listed under **Scheduled** in the same
menu, with when each runs next and an X that cancels it. When the server restarts they stop until you
write in that chat again.

Model, effort and the effort subagents run at, **Ultracode**, permission mode,
whether Claude may write outside the chat's working folders, how much of each
turn you see, when the context gets compacted and whether that is prepared in
the background, which of CLAUDE.md and AGENTS.md Claude reads as the project's
instructions, and which Claude CLI the backend drives are all set from the app.
Ultracode is a switch under the effort: Claude splits large tasks into workflows
of subagents, where your account and the model allow it. A workflow shows as one block
with its agents by phase, the step each one is on and what it answered. The permission modes
run from most to least freedom, starting with **YOLO**, which skips even what
Bypass still asks about; picking it asks you to confirm first, and takes the
security key on a public server. A chat's model, effort, Ultracode and
permission mode follow it on every device that has it open, and the context ring
shows where the chat compacts. Each device can choose how much of a turn it
shows, including a **simple mode** that folds thinking, tool detail and file
changes into a single working block. **Elapsed time**, in Settings → Interface,
adds to the status under the chat's title how long it has been working, and
**Last used** shows in the chat list how long ago each chat was used.

**Code mode**, in Settings → Generation, has Claude write a short program that
calls its tools, MCP ones included, instead of calling them one by one. Each
program shows as a **Script** row that opens to everything it did in order,
starting with what Claude said the program does. Closed, it says the step it is on
while it runs and keeps its edits, the messages it sent and its queries in sight
under the row. **Actions**, beside its arrow, hides or shows them in every script
at once, and is remembered. Not every model supports it.

**Open chats in** Settings → Interface chooses between **CConnect** and
**Terminal**, where each chat tab runs Claude Code itself in a terminal on the
server, with CConnect's tools and your instructions. The chat keeps its model,
effort, permission mode and account: what you change in the toolbar applies when
the terminal opens, and what you change in Claude Code (`/model`, `/effort`,
Shift+Tab) comes back to the toolbar. Three commands of CConnect's are added
there: `/account` opens the chat again on another of your accounts, whose name
shows at the bottom right, `/yolo` turns YOLO on or off, and `/quick` opens the
quick chat in a pane. After `/account` or `/yolo` and a first letter, the
accounts or `on` and `off` show as suggestions to pick. On a provider account
`/model` lists that provider's models, with a filter when there are many. **Claude Code screen** picks its full or
classic layout. A chat works in one place at a time: writing in the app's view
closes its terminal, and a chat still working in the app waits until it ends or
you choose **Open here**.

What Claude, or an ACP agent, suggests as a next step shows there as buttons under
the answer: a click sends it, or writes it for you to finish when it ends in `…`.
On the classic layout they are links that write the text without sending it.

## Tabs

Keep several chats open at once, each in its own tab with its own session,
project and environment — start a long task in one, switch to another, and come
back to find it where you left it. Desktop and web get a tab bar; on mobile a
switcher does the same, and the bar at the top shows the title of the chat you are
in. Open any chat or session in a new tab, reorder them, and
on desktop reach for the keyboard (Ctrl+T to open, Ctrl+W to close, Ctrl+Tab to
cycle, Ctrl+1–8 for a tab by its place and Ctrl+9 for the last), the same keys on
chat, ACP agent, terminal, browser and mod tabs. A middle click or Ctrl+click on a chat
of the list opens it in a tab without leaving the one you are in. Closing a tab
goes back to the one you were in before it. A new tab starts with the model,
effort and permission mode of the tab shown in its panel. Chats and ACP agents open in either panel, each panel with its own
tabs: a tab drags from one bar to the other, **Swap panels** in the panel menu
trades the two, and the list on the left shows the chats of the panel you are
in. The tabs you had open come back when you reopen the app. A chat's menu in
the list — long-press or right-click — also copies its session ID. The side
panel's views — terminal, browser, project files, mods and ACP agents — sit in a
bar you reorder by dragging, moving any of them into or out of its menu.

**Organize**, above the list, holds your categories and projects. Deleting a project
takes it off the list on every device and leaves its chats under **All projects**;
**Also delete its chats** takes them along, with what Claude remembers of the project.
It comes back when you add it again or write in one of its chats. With an ACP agent's
chats in the list, the ones deleted are the agent's.

## Companion

The **Companion** is CConnect in a small window that stays on top of the others.
The button beside Settings in the side menu opens it, and the tray too on the
desktop. It shares the tabs of the main window, each on the chat you pick, and a
bar beside the chat opens your ACP agents, with their tabs shared too, Shared,
Claude, Monitor, Terminal, Notes and Mods. **Companion** in the Device settings
chooses the side of that bar and whether the window shows its scroll bars.

On the desktop, **Minimize** folds it into a circle you can drag anywhere. When
a chat finishes or needs an answer, its notice shows beside the circle and
leaves a red dot, and a tap opens that chat. Unpin it and other windows can
cover it: the same button, the tray or the taskbar brings it back.

While the Companion shows, a notification you tap opens its chat there, an
agent's included, and the system's notifications stay quiet while you use it.
**Open CConnect**, at its top, brings up the main window on the Companion's tab.

On Android it is a bubble over your other apps, with the chat inside, or your
agents when the main screen shows them; the first time, Android asks you to
allow bubbles for CConnect. **Keep after closing CConnect**, in the Companion
settings, leaves the bubble open and sending notifications after you close the
app, at the cost of more battery. In Chrome, Edge and the browsers built on them,
the web app opens it as a floating window.
