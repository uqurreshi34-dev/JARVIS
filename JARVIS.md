# JARVIS

A local voice assistant for Windows. Everything it can do without a
language model, it does without one.

This file is the single source of truth: what it does, how it is built, and
the rules that keep it trustworthy. Keep it current — when a capability is
added, add it here.

---

## What it is

You say "Jarvis" and then an instruction. It listens through the microphone,
transcribes locally with Whisper, works out what you meant, does it, and
answers aloud in a British voice. A heads-up display shows what it heard,
what it is doing, and live machine telemetry.

JARVIS can also be controlled from a phone on the same local Wi-Fi network.
The phone interface supports both typed commands and voice. Phone voice
does not require the wake word because pressing the microphone button is
already an explicit invocation.

Phone voice is served over HTTPS so the mobile browser can access its
microphone. The local JARVIS certificate is trusted on the phone once during
setup. The phone sends the recording to the same command handler used by the
desktop, so it shares JARVIS's commands, memory, journal and behaviour rather
than maintaining a second assistant.

The phone receives the same JARVIS voice response through the phone speaker.
The desktop HUD still shows the command and response, but the desktop does
not speak the phone's reply.

While the phone owns the voice channel, the desktop microphone is suppressed.
This prevents speech intended for the phone from being heard or acted on by
the desktop listener. When the phone interaction finishes, the desktop
microphone is restored.

**129 language-model intents. 520 spoken phrases resolve locally with no API call.**

---

## The rule that shapes everything: the free path

Every command is matched against the local fast path first. If a command
is a compound made entirely from locally understood actions, JARVIS resolves
and executes the steps locally with no language-model request. Semantic
compound tasks that cannot be resolved locally move to the planner.

Research/report requests have their own workflow because they require
planning, web research, source reading, synthesis and document creation.
Everything else follows the normal command routing.

```
you speak → Whisper (local) → phrase table (free) → fuzzy match (free)
                                      ↓ no command
                              semantic memory (free)
                                  ↙          ↘
                         strong match       no match
                              ↓                 ↓
                       answer_question     language model
                         ↙        ↘            (costs)
                  provider up   providers down
                       ↓              ↓
                  one LLM call   local fallback
```

In practice almost everything simple is free: apps, files, notes, clipboard,
news, charts, spelling, screen control, calendar, memory retrieval, volume,
timers, and compound sequences made from those local actions. A general
knowledge answer, semantic compound task, research task, or camera request
needs the configured model machinery.

**The providers** (`providers.py`): LLM_PROVIDER is tried first, then every
other provider with a key, in the order PROVIDERS lists them: Groq and
Gemini (free tiers), DeepSeek (paid per use, cheap, a topped-up balance at
platform.deepseek.com), Claude via Foundry, then Anthropic's own API. One
that is rate limited, refused, out of credit (DeepSeek's 402 "Insufficient
Balance", Anthropic's "credit balance is too low") or down is rested for 15
minutes and the request moves to the next. DeepSeek's Flash model thinks by
default, which is billed as output and delays a spoken answer, so JARVIS
switches it off unless DEEPSEEK_THINKING says low, medium, high or max.
Its JSON mode takes no schema and needs the word "json" in the prompt, so
a structured request (the command interpreter's strict json_schema) goes
to it as json_object with the schema written into the system prompt.
Tool-calling turns keep its thinking off whatever the setting, as DeepSeek
refuses later turns that do not send its reasoning back.

Each provider is waited for only so long: its own limit (GROQ_TIMEOUT_SECONDS
30, GEMINI_ and DEEPSEEK_ 45, Claude 60), plus time to write slowly whatever
max_tokens allows, so a long report is not cut off. The client libraries
retry once, not twice. Before this they waited ten minutes, three times
over, so one stalled provider could hold a spoken question for half an hour;
now a stall hands the question to the next provider within about a minute.

Every failover line ends with the provider's own reason (providers.said:
one line, shortened, anything that looks like a key blanked), so "groq rate
limited" says which limit -- per minute, per day, or a request too large.
`tools/test_deepseek_provider.py`, `tools/test_failover_classifier.py`.

**When adding a capability, put deterministic phrases on the free path when they can be resolved safely and unambiguously.** 
An intent that only the model can reach is slower and costs money on every use.
Do not force semantic tasks into the phrase table just to avoid a model request.
---

## Capabilities

### Phone control — `phone.py`

JARVIS can be controlled from a phone on the same local network. The phone
page is served by the JARVIS process itself, so it uses the same commands and
the same working data as the desktop assistant.

The phone interface supports typing and voice. Typed commands need no special
voice handling. Voice is recorded in the browser as 16-bit mono PCM WAV at
16 kHz, sent over HTTPS to JARVIS, transcribed by the configured speech engine,
and then passed through the same command handler used by desktop voice.

Phone voice does not require the wake word. Pressing the phone microphone
button is the explicit invocation.

Replies are shown on the phone and spoken through the phone speaker using the
same JARVIS voice as the desktop. The desktop HUD still receives the command
and reply, but the desktop does not speak the phone's response.

The phone uses a local HTTPS certificate generated by JARVIS. The private key
stays on the PC; only the local CA certificate is installed on the phone so
the mobile browser can trust the JARVIS server.

`JARVIS_CERT` and `JARVIS_KEY` override that pair with a certificate from
an authority the phone already trusts, and `JARVIS_PHONE_HOST` sets the
name the printed URL uses -- necessary, because a certificate is issued
for a name and a bare address fails validation however valid the
certificate is. A supplied pair is used exactly as given and never
regenerated.

Tailscale is what makes this worth doing: it puts the phone and the PC on
one private network, issues a real certificate for the machine, and needs
no port forwarded and nothing exposed publicly. JARVIS then works from
anywhere rather than only at home, and the browser warning disappears
because the certificate is genuinely trusted rather than merely accepted.
Left unset, everything behaves as before.

When the phone microphone is active, JARVIS suppresses the desktop microphone
and drains any queued desktop audio. This prevents speech intended for the
phone from leaking into the desktop listener. The desktop microphone is
restored after the phone has finished the interaction and the phone has
finished playing the reply.

That claim is held open by the phone: it takes the voice channel before
opening its microphone and gives it back when the reply has finished
playing. A phone that locks, loses its connection or has its tab closed
mid-recording never gives it back, so the claim also expires on its own
after `PHONE_ACTIVE_TIMEOUT`. Without that, the desk microphone would stay
deaf until JARVIS was restarted -- and a microphone that has silently
stopped listening is the one failure here nobody can diagnose by listening.

A very short recording is rejected twice over: the phone will not send
one under a third of a second, and the server rejects both audio too
short to contain speech and a transcription that is a single filler
word. A stray tap otherwise transcribes into "the" or "you", matches no
phrase, and falls through to the language model -- a slow, billable
round trip for a command nobody gave. `FILLERS` is imported from
`voice.py` rather than redefined, so the phone and the desk cannot
drift apart on what counts as noise.

Anything JARVIS says unprompted -- battery warnings, market alerts,
pattern runs, the startup diary briefing -- is held for the phone as
well as spoken at the desk, and collected on the poll the page already
makes. The queue means the phone need not be connected when something
is announced: open it later and the briefing is still waiting, with the
time it was actually said. It is capped and held in memory only.

The same announcements are also sent as a Web Push notification, so the
phone is told immediately rather than on its next poll, and can be told
while the page is closed. The two are deliberately kept separate
because they answer different questions: push is "this just happened",
the queue is "what did I miss while my phone was in a tunnel". Push is
sent on its own thread and never blocks an announcement, and if it
fails the queue still delivers -- so the phone can lose a notification
without losing the news.

Whether an announcement is allowed to buzz a phone at all is decided in
one place, `_push_allowed`, which calls `watch.quiet_hours()` rather
than defining a second set of hours -- so the desk and the phone cannot
drift apart on when JARVIS goes quiet. Keeping that
decision in a single named function is what makes it possible later to
say that some genuinely urgent thing may wake you while ordinary market
chatter may not.

This is the one part of JARVIS that involves anyone else. A Web Push
message travels through the browser's own push service -- Google's, on
Android -- so JARVIS needs outbound internet to send one, and the fact
that a notification happened passes through them. The contents do not:
the payload is encrypted with keys only the PC and the phone hold, and
the VAPID private key never leaves the machine. Worth knowing plainly,
since everything else here stays on your own hardware.

Reading does not consume it: each device tracks how far it has got, so
a phone and a tablet both see everything. Clearing the queue on
collection meant whichever polled first took them and the other never
knew they existed.

Because the queue is in memory, its ids count from zero again whenever
JARVIS restarts, while a phone remembers how far it had read. Each run
therefore carries an identifier, and a page holding a cursor from an
earlier run starts over rather than asking for notices numbered higher
than any that now exist -- which would have meant that device silently
never seeing another announcement.

The page draws the same arc reactor as the desktop HUD, in a canvas,
using the same palette and geometry read from `hud.py`. Its energy is
real throughout: the microphone's own level while recording, the
reply's waveform while speaking, and a slow breath when idle. Nothing
there is a timer pretending to be activity.

Phone commands can also control the Windows PC remotely over the same command
path used by desktop voice. Screen control is local-first: JARVIS tries
Windows UI Automation first because it is free and precise. If UIA cannot
find the requested visible target, the visual screen-control layer captures
the active window once and asks the vision model to locate the target. The
result is briefly cached so a confirmation does not trigger a second vision
request. Visual targeting is a fallback, not a replacement for UIA. Typing
continues to use the focused Windows control locally.

Phone commands are still ordinary JARVIS commands: they use the same memory,
actions, journal and command history as commands spoken at the desk.

The phone camera is part of the same interface. Open it with the camera
button to use the phone's rear camera, tap the shutter to capture a frame
and have JARVIS describe it, or tap the microphone to keep the current
frame and speak a question about exactly that picture. The spoken
description and the confirmation "Shall I keep it?" are separate utterances,
so JARVIS pauses naturally between them. Camera pictures are held as the
current image until the save decision is made; saying yes saves the picture
under `C:\Users\<you>\JARVIS\images\` using a short descriptive filename
plus a timestamp, rather than exposing the PC path in JARVIS's spoken reply.

### Files — `actions/files.py`
Everything lives in `C:\Users\<you>\JARVIS\`. Nothing outside it can be
touched; every path is resolved and checked against that root.

Create (txt, md, docx, pdf, csv), read, append, copy, remove a line, list,
count, copy contents to the clipboard. A spoken name matches any extension,
so "business" finds `business.docx`. Word documents are read including
their tables.

Research reports can optionally be saved into a direct subfolder beneath the
JARVIS root when the user explicitly names one. Missing destination folders
are created automatically. Without an explicit destination, reports continue
to save directly in the JARVIS folder.

### Persistent JARVIS-folder housekeeping — `actions/folder_guard.py`

JARVIS can be told to keep his own folder organised automatically:

`keep my JARVIS folder organised`

This is a free local command and does not use a language model.

Once enabled, JARVIS checks the JARVIS root immediately at startup and then periodically every six hours. 
When loose files are found, he uses conservative local rules based on file type and clear filename markers, 
reuses an existing destination folder when one is already present, and creates a missing category folder only 
when a file can be classified confidently.

Ambiguous files are left untouched rather than guessed at.

Automatic housekeeping uses the existing safe folder-organisation executor and the existing persistent undo 
transaction, so one automatic run can be reversed with `undo`, including after a restart.

The persistent preference is stored in `.jarvis-folder-guard.json` inside the JARVIS folder.

Say `stop keeping my JARVIS folder organised` to disable automatic housekeeping. Disabling it does not 
move or delete anything.

The manual `organise my JARVIS folder` command remains available separately and can still use the full organisation
planner when broader judgement is useful.

Neither ever moves JARVIS's own files: memory, subjects, notes, calendar,
contacts, tasks, market alerts, `mcp.json`, the Outlook sign-in, the
caches, rotated logs and the monthly usage ledger
(`folder_organizer.is_protected`). `tools/test_folder_protection.py` finds
every file the code keeps in the JARVIS folder by reading the source, so a
new store fails that test until it is protected.

### Documents — `actions/documents.py`

Drag Word documents, PDFs, TXT, Markdown, CSV or JSON files directly onto the JARVIS HUD to create a temporary working set. Once loaded, JARVIS can answer questions about individual documents, find information across the set, compare documents and combine information from several documents.

Documents are read and classified locally when dropped; no API call is made for loading them. Classification is content-based, not filename-based — a file named `Doc4.docx` is still correctly identified as a contract from what it actually says — and that classification is passed to the model as context for every question. Spoken confirmations and "what documents do I have" use the actual filename rather than the classified type, since you're looking at the list yourself and can judge it; the model answering a question is the one place a bare, unverified filename shouldn't be trusted on its own.

Every document is capped individually to a fixed size before anything else happens, regardless of how many other documents are already loaded — a large file dropped second or third gets the same useful truncated read a lone large file does, rather than being refused outright. The working set as a whole holds up to eight documents and 60,000 extracted characters; a document that would exceed that alongside what's already loaded is refused without disturbing the documents already there, and JARVIS says so specifically — it would always have fit on its own.

The working-set count is shown on the HUD only when at least one document is loaded. Dragging files does not produce a spoken response, to avoid unnecessary speech — deliberate, not an oversight.

Questions about the loaded documents use one normal language-model request with the document contents supplied as context, each wrapped as clearly labelled, untrusted data — the same guard used everywhere else outside text reaches a prompt, and the first place several untrusted documents go into one prompt together. This supports questions such as "which document has the shorter termination period", "which contract has the higher fees", "which document contains confidentiality", and a vague, unnamed reference like "what does this file say" or "what's in this document", which is read as being about the working set rather than the visible screen. When comparing documents, JARVIS names the actual document rather than referring to them as "document one" or "document two".

Say "clear my documents" or "clear the documents" to empty the working set — exact phrase only, like clearing notes or the clipboard. Say "what documents do I have" to hear what's currently loaded without clearing it.

### Project setup — `actions/project_setup.py`

JARVIS can create a new development project from data-driven setup recipes.

The flow is:

`request → prerequisite check → project name → recommended defaults or recipe questions → approved plan → execution`

Recipes declare their own prerequisites, defaults, questions, directories and commands. The executor does not contain Python-, React-, Node- or framework-specific logic.

Projects are created under `C:\Users\<you>\Projects\<project name>\`.

Python currently provisions a virtual environment and pip only; it does not choose a web framework or application structure.

React currently uses Vite. The default is JavaScript; declining the recommended defaults exposes the recipe's own language choice, including TypeScript.

A project is not created merely by asking for setup. Prerequisites must pass and the user must approve the setup before execution begins.


### Notes — `actions/notes.py`
A timestamped list in `notes.txt`. Add, read, remove one entry, clear all.
Distinct from files: "add milk to my notes" is the notes skill, "copy my
notes" treats `notes.txt` as a file.

"What did I note about the boiler?" finds notes by meaning, locally and for
free, through the same MiniLM model memory uses
(`semantic_memory.similarities`, which caches each note's vector so a new
note costs one encoding). The question is matched by shape — a way of
asking, a word meaning "about", then the topic — and the topic is scored
twice, bare and as "a note about" it, keeping the better; a shared word
adds 0.25 for short topics the model underrates ("my car"). The 0.30
minimum was measured: every true match scored at or above it, every
unrelated topic below, with one known exception ("holiday" sits close to a
note about a birthday present). Without the model, shared words alone
still work.

### Memory — `actions/memory.py`
What JARVIS knows about you, in `memory.txt`, one fact per line and
editable by hand. Some facts change behaviour rather than being recited:

| Say | Effect |
|---|---|
| `my name is AvidCoder` | used in the greeting |
| `I am based in Birmingham` | weather follows it, geocoded once |
| `I prefer short answers` | caps the length of spoken answers |
| `my default project is JARVIS` | "open my project" knows which |
| `my calendar is local` | stops pushing events to Outlook |

Facts are data, never instructions: anything shaped like an order is
refused at the point of storing, so memory cannot become a way round the
rules.

Memory retrieval is local and semantic. JARVIS uses a small ONNX sentence
embedding model cached on the PC to compare the meaning of a question with
stored memories rather than relying only on shared words. This means
questions such as "what are my gym days?", "when do I train?", and "what's my
workout schedule?" can retrieve the same fact without a hard-coded list of
gym or training synonyms.

A strong personal-memory question bypasses the normal command-classifier API
call. The answer still uses the configured language model when one is
available, so the response can remain natural. If both language-model
providers are unavailable, JARVIS falls back to the best local memory match
and can still state the remembered fact without an API call.

The semantic model is retrieval machinery, not a source of personal facts.
The facts themselves remain in `memory.txt`, editable by hand, and no API
call is required to search them.

Memory now has two kinds of data:

single-value memories
    name, default project, location, etc.

collections
    memories that can contain multiple current items

The language model teaches JARVIS what kind of memory a statement represents.
The decision is stored as a learned schema with a small set of example phrases.
Current collection items are stored separately from those examples.

After a collection has been learned, adding, removing, replacing and querying
its items can use the local semantic memory engine without another language
model request.

Collections are domain-neutral: JARVIS does not contain hard-coded lists for
books, cars, foods, gym days, or similar subjects. The subject, cardinality and
operation are learned from language.

Learned examples describe how the user talks about a concept.
They are not the current contents of that concept.

For example, removing a book does not remove the language example that taught
JARVIS how "I'm reading ..." maps to a books collection.

Once a collection schema is learned, its current contents can be added,
removed, replaced and queried locally, including when both language-model
providers are unavailable.

JARVIS can also deliberately learn stable factual reference data about a subject 
on request. Say “learn about <subject>”, “research <subject>”, or “look up facts 
about <subject>”. JARVIS uses a language-model request at learning time to extract 
up to six concise facts, then stores those facts locally so they can be retrieved 
and used later for questions and comparisons. The learning step needs a live model; 
using the stored facts afterwards does not.

Collection questions can also compare the current members against locally learned 
factual evidence. For a question such as “which of my cars is best suited to a long 
motorway journey?” or “which car would be best for a long distance trip?”, JARVIS 
compares only collection members it actually has factual data for, using the local 
semantic memory engine. Members with no learned facts are explicitly left unranked 
rather than guessed about. If the strongest local evidence is effectively tied, 
JARVIS says it does not have enough evidence to pick a clear winner rather than 
manufacturing one.

Stored memory keys and collection item names are treated as data: JARVIS preserves 
them as stored rather than grammatically singularising or otherwise rewriting their 
names when speaking them.


"What do you know about my car?" answers only from memories relevant to
that topic (`memory.describe_about`, through the same meaning-based
retrieval), and says plainly when there are none; it used to read the
general summary whatever the topic. "What do you know about me?" still
gives the summary. The MiniLM model is loaded from the local cache first
and fetched only if missing, so startup makes no network call for it.
### Subjects — `actions/subject_store.py`

What JARVIS has learned about the world, in `subjects.txt`, kept apart from
`memory.txt`. Same plain-text properties: one fact per line as
`subject: fact`, every line self-contained, editable in Notepad. Delete a
line and that fact is gone.

    bmw 3 series: The 320d returns roughly 55-60 mpg combined. [learned]

The trailing tag records where a fact came from -- `[learned]` from a model,
`[you]` typed by hand -- so a wrong fact tells you which source to distrust.
It is optional; an untagged line reads fine.

The split exists because `memory.txt` is capped at 120 lines and evicts the
oldest first. At six facts a subject, twenty researched subjects filled the
budget and the next one silently dropped the user's name. `subjects.txt` has
its own budget, and keyed facts in `memory.txt` now survive the cap whatever
the count.

`memory.json` mirrors both files with timestamps. When a fact moves between
them its record is re-sourced rather than deleted, so the date it was learned
survives the move. `subject_store.sync_to_json()` keeps the mirror following
`subjects.txt`, and runs at every startup so a hand edit made while JARVIS is
closed is picked up.

### Comparing stored subjects

"compare the A4 with the A6", "is the BMW better than the Mercedes",
"audi a4 vs audi a6" — when **every** named subject has stored facts, the
answer is built locally with no model request. Facts are matched by mutual
nearest neighbour: boot space pairs with boot space, and a fact with no
counterpart is left out. That needs no threshold.

If any named subject is missing, the comparison cannot be built and the question
goes to the model whole. Half a comparison built from one side's facts reads
like an answer while dropping half the question.

### Contacts — `actions/contacts.py`
Calling, WhatsApp and texting, from the phone only. The desk has no SIM,
so those commands answer "ask me from your phone" rather than failing in
a way that looks like a fault. `commands.py` cannot know which device
asked, so it gives the desk answer and `main.py`, which does know,
replaces it with a link when the request came from the phone.

Numbers live in a hand-written `contacts.txt` and belong in
`.gitignore`. Speech only ever matches a name against that file: a
number is never assembled from anything spoken, so a mishearing can at
worst pick the wrong person off your own list. Not journalled either --
offering to open a dialler changes nothing, and a record of who you were
about to ring is worth not keeping.

Names are matched by how they sound rather than against a list of known
mishearings. A list would only ever describe one voice on one
microphone; comparing consonant skeletons -- the same trick `voice.py`
uses to accept "jovis" as the wake word -- works for a contact added
tomorrow. The thresholds were measured rather than chosen, and the
measurement found a real limit: "done" against "dad" and "murk" against
"work" score identically, so no threshold separates a genuine
mishearing from a coincidence at three letters. Above that band it
dials; within it, JARVIS asks "did you mean dad?" and a plain yes is
enough -- asking the user to repeat the name would be asking them to
repeat the word that was just misheard.

Contact names are also fed to the transcriber, so "call dad" is less
likely to arrive as "call that" in the first place. Fixing it at the
source beats correcting it afterwards.

The phone opens what it is given; it never dials or sends by itself.
Android does not permit a web page to, and the tap is also the last
look at what is about to go out in your name.

### Location — `actions/location.py`
Where you are, when the phone has said so. The desk cannot answer this:
a PC knows the city it was told about and nothing more, so this is the
one capability the phone has that the desk fundamentally lacks.

Position is sent only when the location button is tapped. A browser
stops reporting the moment its page is backgrounded or the screen
locks, so a background watch would drain the battery for readings that
stop arriving exactly when they would be interesting. Answers are
therefore always dated -- "you were home just now" rather than "you are
home" -- because claiming present-tense knowledge would be a lie.

Home is captured by standing in it and saying "this is home", and lives
under its own `home latitude` and `home longitude` in memory. It is
deliberately not the existing `latitude` and `longitude`, which are the
city geocoded for the weather: reusing them would point the forecast at
a doorstep, and a city is nowhere near precise enough to tell whether
you are home anyway. Within 120 metres counts as home, which is
generous on purpose -- phone GPS is routinely out by twenty metres and
much worse indoors, so a tight radius would report you out while you
sat on your own sofa.

An earlier approach is worth recording because it looked sound and was
not: the server can see which address a request came from, so home wifi
should have been distinguishable from being away. Over Tailscale it is
not. A tailnet address identifies the device rather than its location,
and measurement showed the same address on the sofa and on mobile data.
`at_home()` and `/where` remain for a phone reaching JARVIS directly
over the LAN, and `/where` reports what the server actually sees, which
is how that was established.

### Patterns — `actions/patterns.py`
Habits JARVIS notices from what you actually do, in `patterns.txt`,
deliberately a separate file from `memory.txt`. Memory holds things you
stated outright; a pattern is a conclusion drawn from watching
behaviour. Keeping them apart means you can always tell "JARVIS knows
this because I said so" from "JARVIS is guessing this from habit" —
blurring that line would quietly undermine the reason memory is
trustworthy in the first place.

Built entirely from the journal, which already records every command's
intent and time — no new tracking, just reading history that already
exists. `journal.command_history()` reads across rotated archives as
well as the live log, since several days of continuous history is the
whole point and a rotation mid-way would otherwise lose it silently.

A pattern must appear at least five times, on at least four distinct
calendar days, clustered within a thirty-minute window, before it is
even eligible to be mentioned. Deliberately conservative: better to stay
quiet a while longer than to announce a habit from a handful of
occurrences in one busy afternoon. Where an intent needs a subject the
subject is part of the pattern's identity, so a nine o'clock Bitcoin
report and a five o'clock Ethereum report stay two separate habits
rather than merging into one meaningless "market report" pattern.

Nothing is ever promoted silently. A detected pattern is offered once,
and only running it automatically after you say yes; declining removes
it rather than leaving it to be asked again. Each pattern carries a
short spoken label ("the weather pattern", "the bitcoin markets report
pattern") so one can be removed by name without touching the others,
and clearing all of them at once needs its own exact phrase.

Unlike `memory.txt`, this file is **not** size-bounded. Memory can trim
old facts safely because a fact costs nothing to state again; there is
no equivalent for multi-day behavioural evidence, and trimming it would
delete exactly the history a pattern needs to exist.

### Tasks — `actions/tasks.py`
Named commands you defined by hand in `tasks.txt`, run on request. The
important property is what this is *not*: it is not a shell. Speech only
ever picks a name out of your own file; the command that name maps to was
written by you. A mishearing can pick the wrong task from your list at
worst — it can never compose a new command.

    task: tests
    run: pytest -q
    confirm: no

`confirm` defaults to yes when missing, so a task you added without
thinking about it asks before running rather than just going. Tasks run
in the background and speak when they finish, since a build legitimately
takes minutes, and the full output is always written to a file in the
JARVIS folder — the spoken summary is only the useful tail.

### Git — `actions/git_tasks.py`
Reads a repository's state, and commits when told to. The repository is
set with `JARVIS_REPO` in `.env` — a Windows path is close to impossible
to dictate reliably, so the durable setting belongs in a file. Saying
"remember my repo is ..." still works and takes precedence, for
switching mid-session.

This is the first thing in JARVIS that can change a repository, so it is
deliberately the narrowest useful version of that. Three constraints,
each by construction rather than by prompt:

- The only write it can perform is `commit`. No `add`, `push`, `reset`
  or `checkout`, so staging stays the user's job and JARVIS can only
  ever commit what was already chosen deliberately.
- Every git call is a fixed argument list, never a shell string, and
  the message is passed as a single argument. Shell metacharacters in a
  commit message commit as literal text and execute nothing.
- Nothing commits without an explicit spoken yes, through the same
  confirmation path as any other hard-to-undo action.

The message itself is drafted by the language model from the staged
diff, framed as data rather than instructions like any other outside
text. That makes this the one feature here that sends your code off the
machine — worth knowing plainly rather than discovering later.

Signed commits keep working: JARVIS runs real git, so a GPG passphrase
prompt appears exactly as it would from a terminal. It never types into
a terminal and doesn't care which window has focus.

### Calendar — `actions/diary.py`
JARVIS keeps his own calendar in `calendar.txt`, so it works whether or not
any calendar application exists. Add, remove, list, clear — clearing asks
first. Spoken dates are understood: "March the second twenty twenty seven",
"tomorrow", "next Friday", "the twenty fifth of December", with times.

Every event also writes an `.ics` into `JARVIS\invites\`, and is pushed to
the real Microsoft calendar through the Graph API (`outlook.py`), which
reaches Outlook desktop and Outlook web alike. The local file remains the
source of truth; Outlook is layered on top.

At startup he reads out what is due in the next two days, unprompted.

### Spelling — `actions/proofread.py`
Local dictionary, no API. Checks a file or whatever is on screen. Lists
findings, writes a report, or corrects in place — Word documents keep their
formatting because replacements happen run by run, and capitalisation is
preserved so "Thas" becomes "That". Screen text belongs to another
application, so the corrected version goes on the clipboard rather than
being typed over your work. `spelling-ignore.txt` holds words to leave
alone, permanently.

### Charts — `actions/charts.py`
Reads a CSV, asks which two columns, draws a bar or line chart with
matplotlib, shows it in a panel, offers to save. Numeric axes are sorted so
a line chart reads correctly.

### News — `actions/news.py`
BBC and Sky RSS, ten regions, no key. Headlines appear in a panel with live
Bitcoin and currency prices along the foot. Stories can be expanded and
their pictures shown.

### Quran recitation — `actions/quran.py`, `actions/recitation.py`, `quran_panel.py`
Say a chapter and JARVIS recites it. The catalogue of all 114 surahs is
fetched once into `C:\Users\<you>\JARVIS\quran-surahs.json`, so every name
lookup, verse count and bounds check afterwards happens with no network at
all. Each ayah is cached twice over under `quran-audio\<reciter>\` — the
mp3, and a small JSON beside it holding the Arabic and the translation —
so a verse heard once needs no request at all the next time, and a surah
already listened to plays with no internet.

`quran.parse` is deliberately narrow. It wants an asking word, a marker
that the request is about the Quran, and a chapter number — all three, or
it declines and lets the usual routing have the command. That is what stops
`play chapter 3` of an audiobook becoming a recitation. Chapters are
matched by number only: transliterated names arrive from speech recognition
in too many spellings, and a misheard name becoming a confidently wrong
chapter is worse than not understanding at all.

Bismillah is not counted as a verse. The API already numbers it that way,
but it carries in front of the Arabic of verse 1, so `strip_opening()`
removes it for display — leaving Al-Fatiha alone, where it is the verse,
and finding nothing to strip in At-Tawbah, where there is none.

A session owns a thread. Stop, pause, jump and auto-continue are flags that
thread reads between verses rather than interruptions of one, so no control
can land halfway through an ayah and leave two playing at once. Pause cuts
the sound immediately and holds the place; the reciter changes from the
next verse on, since cutting the one already fetched would be worse than
finishing it.

The projected page carries the Arabic, the Saheeh International
translation, the reciter dropdown, a verse box, the auto tick, pause and
stop. Only an explicit stop takes it away — finishing a verse is the moment
the verse box and the auto tick are most wanted. The HUD and the brain
sphere both turn gold for the duration.

Stop means `recitation.dismiss()`, never `stop()` alone: `stop()` ends a
session that is running, and after the last verse nothing is, so the page
would be left up with nothing able to close it. `dismiss()` ends whatever
is running and then puts the page away regardless. The page's Stop, the
HUD stop when nothing is being said, and a spoken close all go through
it. `quran.dismissed` reads the spoken form by shape, the way
`aircraft.dismissed` reads the radar's — a verb that ends something and
the Quran, a recitation or a surah within three words of it, spellings
taken from `BOOK_WORDS` — and it runs before the fuzzy table, which
otherwise heard "close the quran" as "close the brain".

The whole session is bracketed in the existing interaction gate, so
anything falling due while he recites is queued by the machinery that
already queues announcements during a follow-up, and released when the
session ends. Nothing in the recitation code knows market alerts or
reminders exist.

### Presence — `phrases.py`, `commands.py`
"Jarvis, you there?" is not a request for anything, and answering it with
"Yes, sir?" replies to a question that was not asked. It gets its own
pool now, which reassures and asks for nothing back.

Matched by shape rather than by a list of sentences — an optional "are",
"you", an optional "still", then one of a dozen state words, and nothing
else in the utterance. Presence checks are improvised every time, and a
fixed list would have answered four of them and sent the fifth to a model
that charges for the privilege of saying yes. The whole-utterance anchor
is what keeps "what are you up to" and "you up for a game" out.

### Thanks, praise and "you good?" — `actions/social.py`, `phrases.py`, `commands.py`
"Thank you, Jarvis" is said to him, not asked of him, and used to cost a
model call that answered "I'm not equipped for that". Now it is matched
locally, the same way presence is: by shape, not by a list. A shape is a
few interchangeable parts — an optional lead-in ("great", "excellent"), the
heart of it ("thank you", "cheers", "much appreciated"), an optional amount
("so much"), an optional reason ("for that", "for the help") and an
optional way of addressing him ("jarvis", "mate"). Praise ("well done",
"good job") and wellbeing ("you good?", "how are you") work the same way.

Every shape must be the whole utterance, so "thanks, now open chrome",
"no thanks" and "how are you getting the data" still go where commands go.
social.py normalises the raw utterance itself, because the router's
normaliser trims edge words like "well" and "okay" that these need.
"You good?" answers honestly: if a language model is resting after a
rate limit, he says so rather than claiming all is well.

### Aircraft — `actions/aircraft.py`, `actions/places.py`, `radar_panel.py`
Live ADS-B traffic, spoken and drawn. Two public feeds, neither needing a
key, tried in order exactly as providers.py tries models: adsb.lol first
because its budget is not visibly finite, OpenSky second because its four
hundred requests are. A feed that answers 420, 429 or 503 is rested for
two minutes, doubling to half an hour, and a good fetch clears the
penalty — being rate limited and carrying on regardless is how a free
service stops being free for everyone.

The feeds agree on nothing else. One reports altitude in feet and speed
in knots, the other in metres and metres per second; one carries a
registration and type, the other the operator's country. Everything is
normalised on the way in, so nothing above the module sees a feed's own
shape.

Where to look is never a fixed coordinate: the phone's last position
first, the remembered home next, the weather city last.

`radar_panel.py` draws it — you at the centre, north up, four range rings
at quarters of whatever the range is. A mark's colour is its altitude,
warm amber low to cold cyan at cruise, so height reads without a legend,
and the mark is a delta rotated to the aircraft's real track.

Nothing on screen waits for the network. Between fetches each aircraft is
advanced along its own track at its own speed and climbed at its own
rate, thirty times a second — dead reckoning, the same thing a cockpit
does between fixes, and the difference between a display that looks alive
and one that twitches every twenty-five seconds.

Hovering a mark names the ground beneath it through OpenStreetMap's
Nominatim. That service is free and keyless and asks for one request a
second and a caller that identifies itself; both are enforced rather than
hoped for, every answer is cached to disk by position, and lookups happen
on hover alone rather than for every contact at once.

### Camera — `actions/camera.py`
Captures through pygrabber (pure Python DirectShow). Sends one frame to a
vision model and says what it sees. Detects a too-dark frame locally and
says so rather than paying for an answer that cannot exist.

Phone camera use is part of the same capability. The phone can capture a
frame, ask the vision model what it sees, or keep the current frame and
speak a question about that exact picture. A saved camera picture goes into
`C:\Users\<you>\JARVIS\images\` only after confirmation and gets a short
descriptive filename plus a timestamp.

### Images — `actions/images.py`, `actions/image_choices.py`
Fetches from Unsplash (a free request, not a paid one — see the cost note
above) and offers three candidates rather than committing to the first
result, since a single result too often has an unrelated head or hand in
frame. Say or click one, two, or three; unclear replies get asked again
rather than silently abandoned, and the question stays open for a few
minutes so it survives a pause. `save the image` and `save the picture`
are the same command now — whichever is actually on screen, the fetched
photo or the camera's, is what gets saved.

Rotating, resizing, and restoring are pure Pillow, no network involved.
Every render works from the pristine fetched bytes rather than the last
edit, so repeated rotating and resizing never loses quality. Restoring
undoes both the rotation and the zoom — not size alone, on the reasoning
that "restore" means put it back, not undo one specific edit.

### Browsing — `actions/browser.py`
Read-only: navigate, search, read a page's actual text, list its headings
and links, save one to a file. Fully on the free path, unlike Camera or
Images — Selenium talks to an already-running Chrome over its own
`localhost` debugging port, so nothing external or metered is ever
called. Whatever a page fetches is just ordinary browsing, the same as if
it were clicked by hand; the only precondition is that Chrome has to
actually be running that way (see below), not that anything costs
something to use.

Attaches to an already-running Chrome over its remote debugging port
rather than launching its own, so it drives a real browser session with
real logins rather than a fresh, empty one. From Chrome 136 that port is
refused on the default profile — Google's own hardening against exactly
this kind of attachment — so it needs a dedicated, persistent Chrome
profile instead, started with `jarvis-chrome.bat`. Signed in once, that
profile's logins persist across runs.

Page text comes from injected JavaScript rather than a screenshot; a
page's real body text was never reachable through screen control at all,
which only ever sees text boxes and fields, never rendered content. A
page's own text is outside content, so it goes through
`actions/safety.py` before being read aloud, same as any other untrusted
input — a page that tries to give orders gets flagged, not obeyed. Logged
through its own `journal.browser()` rather than `journal.action()`, so a
page visit is recorded but never becomes the answer to "what did you do".

### Blender and Tripo — `actions/blender.py`, `actions/tripo.py`

JARVIS can work with Blender as a live modelling environment and can
reconstruct reference subjects through Tripo.

Blender requests can use the current reference image or an existing Blender
scene. JARVIS can model a reference, inspect the current scene, and modify
the live model using natural language.

Modification requests are semantic rather than tied to a fixed object list.
JARVIS can change colours, materials, position, rotation, scale, dimensions,
geometry and visibility, isolate parts, restore hidden parts, and otherwise
edit the current scene without requiring hard-coded object names.

Tripo is the external 3D reconstruction path. JARVIS can send a subject for
multi-view reconstruction, obtain the reconstructed model, run semantic
segmentation, download the segmented GLB and hand it to Blender.

Tripo speech recognition does not have to spell the provider name perfectly.
The command interpreter is instructed to recover an obvious speech-recognition
distortion from the modelling context rather than maintaining a hard-coded
dictionary of transcription mistakes.

Typical requests include:

`model this in Blender`

`model Iron Man in Tripo`

`inspect the Blender scene`

`make the helmet blue`

`isolate the chest`

`restore original`

The same Blender command path handles ordinary live-scene edits and
post-Tripo segmented models.

### Research and reports — `actions/research.py`

JARVIS can research arbitrary subjects, compare them, synthesise the findings
and create a source-backed report.

**When it is a report.** is_report_request needs a research word
("research", "compare", "look into" ...) and either "report" / "write up"
or a way of keeping the result: a form of save, store, put, keep or write,
then within a few words what is kept or where (it, the findings, the
results, a folder, a file). "Saved the findings", as speech recognition
often hears it, and "save to the football folder" used to miss, and went to
the multi-step planner, which cannot run a web search as a step; they are
reports now (tools/test_research_routing.py). The folder is the one named
after "the", "my" or "our".

**Sources must be about what was searched.** Searches go to Tavily when
`TAVILY_API_KEY` is set in `.env` (free plan: 1,000 searches a month, no
card; a report uses up to seven), with its adult-content filter on and each
page's text returned with the results, so pages are not fetched twice.
Without a key, or once the allowance is spent or the key refused, Bing's
RSS feed is used with its strict adult filter. Either way, every page is
checked locally before the writer sees it: its best passage (from its
opening forty) must score 0.40 against the search and be within 0.12 of
the best page for that search. Measured: on-topic pages 0.67 to 0.87, home
and dictionary pages 0.29 or less, name collisions 0.44 to 0.51. Known
limit: a name collision that is the only result for its search can pass.
A run left with no on-topic sources writes no report rather than a report
about the absence of sources. The writer is told to begin with findings.

**Claims are cited and checked.** The writer cites every factual claim with
its source number ([2], [1][4]), matching the Sources list JARVIS appends,
and states a notable claim (honour, record, date, figure) as settled only
when two sources agree or one is authoritative; otherwise it says "according
to one source". This came from a real report that called Aston Villa 2024
Conference League winners because one website said so. After writing, every
figure in a cited sentence is checked against the cited source's text
locally (`research.check_citations`); a figure the source lacks is marked
"(unverified: this figure is not in the cited source)" in the saved report,
never silently removed. A season ("1962-63") is one claim, supported if the
source has either year in any form ("1963", "62/63"), and table rows are
not marked; on the first real report, those two caused most of the false
alarms. Source numbers are not read aloud.

**Saved reports answer questions** - `actions/report_search.py`.
"What did my report say about deep sleep?", "what does my ESP32 report say
about batteries?", "which reports mention insurance?" read the matching
passage aloud, saying which report and when, with no model call. Word files
with "report" in the name are read from the JARVIS folder and one level of
subfolders. Reports are split by their own sections, headings found as
Markdown marks, bold lines or short title-like lines; a passage never runs
across a heading and is encoded with its heading, tables are read row by row
with their column names, and the Sources list is left out. Measured on
research reports: true passages scored 0.34 to 0.82, unrelated topics 0.20
or less; the minimum is 0.32, plus up to 0.25 for the share of the
topic's words a passage contains (one word of four counts a quarter).
Another report "mentions it too" only when its best passage is within 0.12
of the best, so shared words like "football" cannot inflate it. A report's
opening and summary sections are read without sentences about the report
itself, recognised by meaning: one that restates the request, rebuilt from
the report's name ("Research Pakistan, compare it with India"; 0.80 or
more), or one that plainly describes the report (0.45 or more against one
description). Measured on real reports, with a clear gap to real findings.
A passage that is only such sentences is skipped for the next. A question that
names a report, rather than a subject inside it, reads that report's
summary: it must cover the words that set the report apart from your other
reports, decided from their names. Markdown emphasis is stripped, so no
asterisk is ever read aloud. The research writer is now told not to
describe itself. A question
about JARVIS's own records is never taken by the routes that run after the
fast path, so asking about a research report cannot start a research run.

Research is provider-agnostic and uses the normal JARVIS provider chain:
the primary (LLM_PROVIDER) first, then Groq, Gemini and DeepSeek when
failover is required. The research
workflow is not hard-coded to particular companies, subjects or websites.

A research request can be as natural as:

`compare iPhone with Android and save it`

`research NVIDIA, compare it with AMD, save it`

`research Lamborghini, compare it with Ferrari, write the report and save it`

The user does not have to say `write a report` explicitly when the request
already contains a research/comparison request and a save/deliverable request.
For example, `compare iPhone with Android and save it` is enough.

JARVIS plans focused searches, gathers multiple sources, reads the available
evidence, checks whether important gaps remain, and then synthesises the
report. A failed source does not normally abort the research: unreadable,
blocked or timed-out pages are discarded and the remaining sources are used.

Each page is read in full, then cut down on this PC before any model sees it
(`actions/evidence.py`): the page is split into short passages, and only the
ones closest to the request are kept, within a fixed budget per source, in
the page's own order and word for word. Closeness uses the same local
embedding model as memory search, with word overlap as the fallback.
Passages with figures and dates get a slight lift, and a passage already
taken from one source is not sent again from another. This keeps menus,
cookie notices and unrelated stories out of the report prompt, and finds
the answering paragraph even when it sits far down the page.

Reports include a Sources section containing the source titles and URLs
actually used.

By default a report is saved directly in the JARVIS folder. An explicit
destination can target a direct JARVIS subfolder, for example:

`save it in the Cars folder`

`save it in the AI folder`

If that folder does not exist, JARVIS creates it. If it already exists, the
new report is saved alongside previous reports using the normal unique-file
behaviour. A request for a folder named `JARVIS` is treated as the existing
root rather than creating `JARVIS\JARVIS`.

Folder destinations are optional: leaving the destination out preserves the
existing JARVIS-folder behaviour.

### Connected services — `actions/mcp_services.py`

JARVIS is an MCP client. Any service that speaks the Model Context Protocol
can be connected by listing it in `mcp.json` in the JARVIS folder, using the
`mcpServers` format of Claude Desktop and Cursor, so a service's published
setup can be pasted in:

```json
{
  "mcpServers": {
    "time":   {"command": "uvx", "args": ["mcp-server-time"]},
    "github": {"url": "https://api.githubcopilot.com/mcp/",
               "headers": {"Authorization": "Bearer ${GITHUB_TOKEN}"},
               "aliases": ["git hub"]}
  }
}
```

`${NAME}` is filled from the environment or `.env`, so keys are never
written into the file. A service is recognised by its name however speech
recognition splits it ("file system" finds `filesystem`, "git hub" finds
`github`); `aliases` are other names it may be spoken as; `disabled: true` switches an entry off; `trusted_read_only` lists tools
the user has checked but whose server forgot to mark them; `allowed_actions`
lists tools that change something which JARVIS may offer, with a spoken
confirmation (below); `confirm_actions: false` lets that service's allowed
actions run without the question, for routine ones such as starting a
recording. A service that cannot be reached is tried again on a later
request, after a minute and then up to ten, so one opened after JARVIS
starts is picked up without a restart.

OBS is connected this way (obs-mcp 1.1.0, over OBS's own WebSocket, with
`OBS_WEBSOCKET_PASSWORD` in `.env`). It marks none of its 125 tools
read-only or destructive, so nothing is assumed: its status questions are
listed in `trusted_read_only`, and recording, the replay buffer, scene
switching, muting and the virtual camera in `allowed_actions`, running
without confirmation. Going live, deleting, and changing settings, stream
keys or files are left out. "Recording", "clip" and "replay buffer" are
aliases, so a request about them reaches it without naming OBS.

A service entry's `instant` table maps phrases to tools that run with no
model call: `"start recording": "obs-start-record"`, or with a reply and
fixed arguments of its own, `{"tool": ..., "say": "Recording, sir.",
"arguments": {...}}`. The phrases are the user's, in `mcp.json`, not code.
What was heard is matched word by word: a short word ("the", "a") may be
missing or extra and a word may differ by a slip of spelling ("buffers"),
nothing more, so "stop the replay buffer" can never run "start the replay
buffer". A phrase only runs a tool the service already lets run without
asking; anything else, or anything not matched, takes the ordinary route.

TradingView is connected the same way (`tradingview-mcp-server`, every
tool marked read-only). Besides offering its tools to the model,
`actions/tradingview.py` asks one of them itself: "bitcoin on tradingview"
or "show me ethereum on the four hour chart" calls `coin_analysis` for the
coin's USDT pair on Binance, on the fast path with no model call, through
`mcp_services.read()`, which asks read-only tools only (`offering()`
finds whichever connected service has the tool, so nothing depends on
the name in mcp.json). Only the numbers and the few words it expects are
taken from the answer, so nothing else the service says is ever spoken;
the price is said exactly, and a card (price, change, open, high and low,
an RSI gauge, the Bollinger signal, the pivot levels around the price) is
drawn with matplotlib for the chart panel.

The services strip shows every service while all are idle, and only the
working ones while any is ("OBS +2").

A service entry's `context` is the user's own note about it, given to the
model with the request whenever that service's tools are on offer: "My
GitHub account is ...; 'jarvis' means the repository ...". Without it every
GitHub request began by looking both up. It rides with the request, not in
the system prompt, so the system prompt stays the same and can be cached.

A service entry's `live` list names read-only status tools to watch. Every
two seconds JARVIS asks them quietly (no journal line, no pulse on the
strip) and the HUD shows what is live, bottom left: OBS's `REC 01:23` in
red, pulsing, with a clock that runs on smoothly between answers, `PAUSED`
when paused, and `REPLAY` in amber while the replay buffer runs. It follows
OBS itself, so it is right whoever pressed the button, and goes out when
OBS closes. A status answered in words rather than JSON is matched with
`active_text` ("is active", never mistaken within "is inactive"). An
instant phrase can carry a `flash` word: "clip that" flashes CLIP SAVED.
It can also name a read-only tool as `then`, asked once before and again
after the action until its answer changes, and `say` can use what it
names: `{name}`, `{file}` and `{folder}` of the file the action made. "clip
that" with `"then": "obs-get-last-replay-buffer-replay"` and `"say":
"Clipped, sir. Saved as {name}."` says "Saved as Replay 26 September at
00:33" -- a date and time in a file name are said as a person would. If no
file is named within five seconds, the sentence that needed one is left
out, and only a read-only tool may be `then`.

A service started as a program (the filesystem, OBS) writes its error
output to `mcp-servers.log` in the JARVIS folder, never to JARVIS's own:
the installed JARVIS.exe has no console, and a server handed a console
that is not there failed to start from the .exe while the same one worked
from `python main.py`. A failure is reported as itself ("FileNotFoundError:
... npx"), not as the wrapper "unhandled errors in a TaskGroup". Each
program's lines go into the log marked with its service's name
("[tradingview] ..."), and its last lines are kept, so a program that stops
at once is reported in its own words: "Connection closed; it said: error:
Failed to spawn: `tradingview-mcp`; cause: An Application Control policy
has blocked this file", which is Windows' Smart App Control refusing the
program uv built. TradingView is started through the python.org Python
3.12 instead (`uvx --python <it> --from tradingview-mcp-server python -m
tradingview_mcp.server`): signed, so allowed, and the server needs 3.10 to
3.13.
`pythonw tools/check_services_no_console.py` connects to each such service
as the .exe would, with no console, and says how each one fared.
`mcp-servers.log`, the check's `mcp-check.txt` and copies of `mcp.json`
(`mcp.json.before-...`) are JARVIS's own files: the folder guard never
moves them, and the model's file tool never reads `mcp.json`, its copies
or the Outlook sign-in, which hold keys. For the same reason the filesystem
service is given the JARVIS folder's Documents, Notes, Reports,
Spreadsheets and images folders, never the JARVIS folder itself. A folder
named in a service's arguments is passed spelt as it is on disk, so
renaming images to Images or IMAGES never has the filesystem server, which
compares paths letter by letter, refuse the folder it was given.

Services connect at start-up, in the background and side by side, rather
than on the first request that needs one -- once the boot animation has
played (boot.DURATION, 4.6 s), not during it: loading their client library
held the HUD still for about a second mid-animation. The start-up check's
SERVICES line says READY (configured, connecting on first use); the
services strip shows what connected ("SERVICES (2/3)" with OBS closed).
A request that needs a service sooner connects it itself.

The tools join Agent Mode. A command naming a configured service goes to
Agent Mode directly, skipping the command interpreter, and ordinary Agent
Mode investigations can use the tools too. Code tasks and fix passes do not.
The one exception is a question about JARVIS's own records that only has the
service as its topic, such as "how many times have I asked about github" or
"what did I note about github", which the fast path answers from the log, notes or
memory (`_OWN_RECORDS` in commands.py).

What a service may do is decided by JARVIS, not by the service:

- only tools the server marks read-only are offered freely; a tool marked
  as writing, or one that says nothing either way, is left out unless its
  entry names it in `allowed_actions`;
- an allowed action is offered only when the command names the service,
  never to ordinary investigations, code tasks or fix passes, and never
  when the server marks it destructive (a delete, say), whatever the list;
- the model cannot run an action: its call is held, JARVIS reads back what
  would be done from the call's real arguments ("To be sure, sir: create
  issue on github: title '...'. Shall I go ahead?"), and only a yes within
  two minutes runs it; no, silence or another command drops it, but speech
  JARVIS does not understand (a misheard fragment, someone else talking)
  leaves the question standing. One action per request. While it stands,
  the HUD's outer ring drains amber over the two minutes, with the time
  left written under it, turning red for the last fifteen seconds; yes
  flashes it green, anything else greys it out;
- when a service refuses, JARVIS says why from its status code ("GitHub
  says your token isn't allowed to do that"), and the full error goes to
  the journal; a missing `mcp` package is reported at once, with the
  command that installs it;
- tool names and descriptions are outside text: they are cleaned, and a
  tool whose description reads like an instruction to the model is dropped;
- results reach the model as quoted data, never instructions;
- a server started as a program sees only basic variables such as PATH and
  the ones its entry names, never the API keys JARVIS holds;
- every connection, call and action, held or run, is written to the
  journal, and a run action to the command log.

The HUD's services strip, under the telemetry, names each service in
`mcp.json` and shows what it is really doing, reported by
`mcp_services` as it happens: dim and hollow until it first connects, lit
once connected, pulsing while a request runs, amber while an action waits
for your yes, a green flash when one goes through, red when one is refused
or the service cannot be reached. More than fit are counted ("+2").

Nothing connects until Agent Mode first needs a tool. A service that fails
to start, or whose key is missing, prints one line and is left out.

### Compound tasks — `actions/planner.py`

JARVIS can execute multiple actions from one spoken request.

When every step is already understood locally, the compound request stays
entirely on the local path and does not call a language model.

For example:

`open Chrome and set the volume to 100`

`open Chrome and open Blender`

These are resolved locally and execute as a single compound action.

More semantic tasks can still use the planner when the later step depends on
the result of the earlier one, for example:

`model Iron Man in Blender and make the legs blue`

The planner keeps the steps ordered and passes the completed result forward to
the next step rather than re-resolving the same local action unnecessarily.

### The brain view — `brain_panel.py`
A rotating wireframe globe, standalone rather than attached to the HUD by
a beam like the other panels — it appears centred on screen instead.
Pulses are tied to real activity relayed from the HUD (state changes,
voice amplitude, microphone level), never a timer animating on its own;
idle time gets the same slow ambient breath the HUD's own core already
uses, rather than a fake pulse invented for this view.

The globe turns, slowly at rest and fast while thinking, inside two
gyroscope rings that each carry a comet. While he speaks or listens, a
voice halo round it traces the last couple of seconds of sound, mirrored
down both sides from the top, and a change of state fades from one colour
to the next. What never moves (the dark backing, glow and dial) is drawn
once per state; what moves is batched by depth, and only the front half
of the globe is smoothed. A frame costs about 2 to 3.5 ms, drawn 20 times
a second and only while the view is open.

Toggled by voice or by clicking the reactor core directly. Both paths
converge on the same function, so the two can never disagree about
whether it's currently showing.

### Screen control — `actions/screen_control.py`
Windows UI Automation. Describes the active window, clicks a named control,
types into whatever has focus, and reads the text being written. Typing
goes via the clipboard so special characters cannot be interpreted as key
combinations.

The window looked at is the one in front, never one of JARVIS's own: the
HUD takes the foreground whenever it is touched, so with the HUD or a
panel in front, the highest real application window beneath it is used
instead (`screen_vision.target_window`, which UI Automation uses too). Its
box is the window as seen (DWM's frame bounds), not with the invisible
border that put a strip of the taskbar into every capture. The window is
asked to draw itself (`PrintWindow` with its full content) rather than
copied off the screen: copied, Chrome and anything else drawn by the
graphics card came back black, with the HUD on top. A black result falls
back to the screen copy, and one black both ways is not sent at all. A
vision click goes only to that window, and only when nothing lies over the
point. `tools/test_screen_vision.py` checks all of it with a stand-in for
Windows.

The screen-control layer also has a visual fallback. When UI Automation cannot
find a visible target, `actions/screen_vision.py` captures the active window
and uses one vision request to locate it by normalized screen coordinates.
Low-confidence results are rejected, and the short-lived target cache prevents
a confirmation from causing another vision request. The visual fallback also
works for commands received remotely from the phone.

### Machine — `actions/system.py`, `desktop.py`, `screen.py`
Time, weather, CPU and memory, volume and media keys, screenshots,
minimise and restore.

### Unprompted — `actions/battery.py`, `actions/watch.py`, `actions/patterns.py`
Battery at 80% charging, 50% and 30% discharging. Disk below 10% free.
Memory above 92% sustained. Each is said once, never during quiet hours,
and anything noticed while JARVIS was closed is held and mentioned when he
next starts.

A confirmed pattern also runs and speaks at its own time, and a newly
detected one is offered once — both through the same announcer, so they
queue behind whatever JARVIS is already saying rather than talking over
him. A pattern fires at most once a day, never repeatedly across the
several checks that fall inside its due window.

An announcement's words stay on the HUD while it is said and after: the
listening loop wipes only the last turn's words before listening again
(`_clear_last_turn`, taken with the voice, so nothing is wiped part-way
through), and a command heard replaces them. At start-up a Bitcoin move
used to flash up and be wiped mid-sentence. `tools/test_announcement_hud.py`.

### Reminders — `actions/reminders.py`
Spoken timers that announce themselves when due.

### Sensors - `actions/sensors.py`, `sensor_panel.py`, `tools/esp32_setup.py`, `arduino/jarvis_sensor/`
Small boards on the wifi (an ESP32 with a DHT22 and a PIR) post what they
feel to `/sensor` on the phone server, with the phone's token in the
`X-Jarvis-Token` header. `actions/sensors.py` decides what is worth
saying: only a change -- a board coming back, movement in an empty room.

The board checks JARVIS's certificate against JARVIS's own authority with
`setCACert()`, never `setInsecure()`, so nothing else on the wifi can
pretend to be JARVIS. `python tools/esp32_setup.py`, run after JARVIS has
started once, checks the authority really signed the certificate JARVIS
serves and that it names this PC's address, then writes
`arduino/jarvis_sensor/jarvis_config.h` (address, port, authority) and,
once, `jarvis_secrets.h` (wifi and token; the wifi is filled in by hand).
Both are kept out of git and the token is never printed.

With `JARVIS_CERT` set (the Tailscale certificate, issued for a name),
JARVIS still serves boards its own certificate on the same port:
`phone_tls.py` gives a caller that names no host -- a board connecting by
address -- the local certificate, and one that names the Tailscale host
the issued one. The setup tool connects to the running JARVIS as the board
will and says whether the board would accept it, rather than trusting the
files alone.

Each connection ends with TLS's goodbye. socketserver closes a finished
connection by shutting the TCP socket under the TLS layer, which a strict
client reads as an error: every board report printed "(-76) UNKNOWN ERROR
CODE (004C)" though JARVIS had it. phone.py's `_TidyServer` (werkzeug's
threaded server) unwraps each TLS socket first, sending close_notify and
giving the other end a second to answer, then closes as before.
test_phone_tls.py shows werkzeug's own server dropping and this one
ending cleanly, to a strict client.

And no handshake holds up another. werkzeug wraps the listening socket,
so each TLS handshake ran inside accept(), on the one thread accepting
every connection, with no time limit: one connection stalled mid-handshake
(a packet lost on the wifi) froze the server, while the board waited out
its library's two-minute handshake limit, silent and blind to movement.
`_TidyServer` wraps the listening socket with do_handshake_on_connect off
and handshakes each connection on its own request thread, given
`_HANDSHAKE_SECONDS` (10). The sketches set setHandshakeTimeout(10) too,
so a stalled report costs a board ten seconds, not two minutes.
test_phone_tls.py shows werkzeug's own server blocked beside a stalled
connection and this one answering.

Each board heals itself, as unplugging it does. Nothing reaching JARVIS
for three minutes (RESTART_AFTER_MS) and it restarts, saying why on the
serial monitor first, along with each failure's count, how long nothing
has been delivered, and the free memory and largest free block, which is
what tells a wedged wifi from memory too broken up for another secure
connection. The chip's own watchdog, set to a minute, restarts a loop
that hangs. And the wifi is begun once and left to reconnect by itself:
calling WiFi.begin() again every ten seconds over a connection still
being retried is a known way to wedge the ESP32's wifi until a restart,
so it is only begun afresh after thirty seconds without it.

The sensor sketch reports "motion" when the PIR's output rises, and again
every five seconds while it stays high: a PIR set to retrigger holds its
output high for as long as you move, so "moved" on the HUD stays current.

The sketch is one file built two ways: the Arduino IDE opens
`jarvis_sensor.ino`, and PlatformIO builds the same file (`src_dir` is the
sketch folder), with an env for each board: `pio run -e wroom` and `pio
run -e c3`. PlatformIO converts the sketch into `jarvis_sensor.ino.cpp`
beside it and compiles that, so `build_src_filter` names the converted
file: naming the `.ino` itself matched nothing, and the build failed with
"undefined reference to setup()". PlatformIO's `.pio/`, `.cache/`,
`compile_commands.json` and the converted `.ino.cpp` are made per machine
and kept out of git.

JARVIS's certificates carry the key identifiers RFC 5280 asks for (which
authority signed it, and whose key is whose). Python 3.13 and later check
strictly by default and refuse a certificate without them ("Missing
Authority Key Identifier"); older ones are replaced when JARVIS starts, and
the tools check strictly on every Python so the answer never depends on
which one runs them.

Asked aloud, the sensors answer on the fast path, with no model call:
"what's the temperature in the room", "is anyone in the kitchen", "how
humid is it in here", "how are the sensors". Rooms are the boards' own
names, so a question counts only when it names one (or says "in here")
and starts as a question; "what's the temperature outside" is still the
weather. One sentence per room, from each board's last report, saying so
when a sensor has gone quiet.

The same sketch builds for the WROOM-32 and the C3 Super Mini, choosing
pins for the board (the C3 keeps clear of GPIO 2, 8 and 9, which decide
how it starts) and lowering the C3's transmit power, without which many
Super Minis never join a network. The PIR pin is held low, so a board
with no PIR wired yet reports no phantom movement.

The esp32 board package must be 3.1 or later: older TLS libraries cannot
check an IP address named in a certificate. Reserve the PC's address in
the router; if JARVIS ever makes new certificates, run the tool again and
upload the sketch again.

What the boards feel is shown in `sensor_panel.py`, docked on top of the
HUD at the same width (below it, if the HUD is dragged to the top of the
screen). It slides up out of the HUD when a board first reports, with a
row per board -- temperature coloured by how it feels, its trend, humidity
and whether anyone is present -- three rows showing, in a steady order by
name, and the mouse wheel scrolls through any more, with a scroll bar. A
board that misses readings dims; with every board silent for two minutes
the panel slides away. A click on the title strip folds it to that strip;
a click among the rows never does. On a laptop, with no wheel, the rows
scroll by dragging them or with the arrows at the ends of the scroll bar
(a touchpad's two-finger scroll works as a wheel). No beam: it
is part of the HUD, not projected from it.

A camera has no temperature, humidity or movement, so its row is drawn as
a camera: a lens where the temperature would be, and when it last sent a
picture ("PICTURE 2m AGO", or "NO PICTURE YET"). A board counts as a camera
by what it does -- it has asked whether a picture is wanted
(cameras.is_camera) -- not by its name.

"Welcome back, sir" is decided for the whole house, not per room: only
movement after every sensor has been still for `PRESENT_SECONDS`, and at
most once every `GREET_AGAIN_SECONDS`. Walking from room to room is one
person already home, not an arrival in each.

`python tools/sensor_simulator.py [names]` pretends to be boards, posting
exactly as the sketch does (HTTPS, JARVIS's own authority, the token), so
the panel and the announcements can be tried without hardware.

The panel is a window of the HUD's (set_anchor makes the HUD its parent),
still its own always-on-top window, docked by screen position. On its own
it was left behind every window once a picture opened over it and closed,
while the HUD stayed in front; owned by the HUD, Windows keeps it directly
above the HUD, so the two go behind other windows together and come back
together.

### Sensor history - `actions/sensor_history.py`
sensors.report hands every report to a recorder (`sensors.set_recorder`,
wired in by main.py): sensor_history.record keeps each reading and each
movement in `sensor-history.sqlite` in the JARVIS folder (one table, by
board and time, cleared of anything older than `keep_days`), and may hand
back a nudge, which report returns when the report itself has nothing to
say, so it goes through the same announcement gate as everything else.
The database is opened once and kept open, write-ahead logged with normal
syncing, so a report is an append rather than a rewrite and two waits for
the disk (a tenth of a second a report on Windows); a power cut can lose
the last few readings but never damage the record. Its `-wal` and `-shm`
files are protected from the folder guard like the database itself.

A nudge is a reading past a limit for the whole of its minutes with no
hole in the record (the reading just before the stretch counts, and no
gap longer than 20 minutes), said once per room per `nudge_again_hours`,
and never in quiet hours. Limits, words, the night's hours, the parts of
the day and the quiet hours are all `sensors.json`'s, over the defaults
in the module, and re-read only when the file changes.

Questions about a stretch of time ("how warm did my room get overnight")
are taken on the fast path before the house plan's questions, since
otherwise the plan would answer with the reading now. A question needs a
stretch (window()), a reading (sensors.py's cue words, and superlatives
such as "coldest") and somewhere: a room on the plan by name or alias
(house.named_room; a board placed there by name counts even before it
has reported this run, through house.room_for), a board by name, or "in
here". Future tense is left to the weather; the past tense with no
stretch ("how cold did it get in my room") is today so far, or the last
24 hours before 3 am. The answer is said from the record, a chart of the
stretch (matplotlib, the HUD's colours, starting where the record does if
that is partway through, and broken, faintly shaded, wherever the record
has a hole longer than GAP_SECONDS, so no line is drawn across readings
never taken) is shown on the chart panel, and with the house
up its room is lit.

morning_report() is the night just gone in a sentence per room: the
temperature and humidity ranges and the last movement. main.py asks for
it after each spoken command's answer and queues what it gets through
_on_alert, so it is said once the turn is over. It answers once a day,
between the night's end and `morning_report`'s `until` (noon), and the
day it was given is kept in the record's own `reports` table, so a
restart does not repeat it.

### Follow-ups - `actions/followups.py`
After a sensor question, a fragment ("and humidity?", "what about
yesterday?", "and the lowest?", "how about room 4?", "and now?", "show
me that again") is rewritten into the whole question at the very start of
_handle_command, before pronouns are read, and then goes the ordinary
way. What a question was about (the reading, high, low or the range, the
stretch and the room) is kept by the sensor intents' handlers once
answered, for FOLLOW_SECONDS (60, as "it" is). A fragment is taken only
when every word is a reading, a stretch, a room or its alias, high or
low, or the small words around them; a question complete in itself is
asked as it is; and handle_command ends the context after any command
that is not a sensor question.

### Follow-up windows without his name - `voice.py`, `main.py`
After an answer JARVIS listens for FOLLOW_UP_SECONDS for a command without
his name. In a room where people are talking that used to chain on: every
overheard sentence was answered and opened the next window. Now
`voice.last_was_named()` says whether a command came with his name (said in
it, or alone just before); main.py allows FOLLOW_UP_TURNS (2) follow-ups in
a row without it, then needs the name again; a follow-up without it may not
do NAMED_ONLY_INTENTS (remembering, forgetting, notes, the diary,
reminders), answering "Say my name first for that one, sir" instead; and a
command not understood ends the turn there (`_close_turn`), with no window
left open and anything queued behind it (a gold trade, a battery warning)
said at once. Every wake is printed with what was heard (`[wake] woken by
"..."`), so a false one shows its cause. The wake grammar can only answer
"jarvis" or nothing, so it heard the name in "oh yeah"; its hit now counts
only when the transcript has something like the name in it
(`_strip_wake` returns None otherwise), so "oh yeah" no longer wakes him. `tools/test_follow_up_named.py`.

### "Hey Jarvis" on this PC - `wake_model.py`, `voice.py`, `transcriber.py`
Until November 2026 the desk found its name by writing out everything the
microphone heard -- with Groq Whisper, on Groq's servers -- and looking for
"Jarvis" in the words. Every sentence said in the room, and the television,
went to the cloud first, cost a Groq request and waited on the network.
Now openWakeWord's "hey jarvis" model listens to the sound itself, on the PC,
for the engines that write out whole utterances (Whisper and Groq; Vosk
already heard the name on the PC). An utterance is written out only when
"Hey Jarvis" was heard in it or in the 2 seconds before it
(WAKE_LOOKBACK_SECONDS), or when it began in a follow-up window. Anything
else is dropped before transcription (`[wake] ... not written out` in the
console) and counted in the request record as kept on the PC.

The model is three small ONNX files (a melspectrogram, Google's speech
embedding and the "hey jarvis" classifier), fetched once from openWakeWord's
v0.5.1 release into `JARVIS\models\wake`, checked against their SHA-256 and
run with onnxruntime, which JARVIS already has: no new package. The streaming
steps are openWakeWord's own, written out in wake_model.py; checked against
the openwakeword package, the scores agree to within 0.004. It costs about
6 ms per quarter second of audio on one thread. It answers "Hey Jarvis", not
plain "Jarvis" (which scores near zero), so the desk phrase is "Hey Jarvis".
After JARVIS speaks, and on unmute, the model forgets what it heard, so his
own voice cannot linger in it. If the files cannot be fetched (no internet
the first time) or the model fails, the desk works as before, finding the
name in the words. Settings: `JARVIS_WAKE_MODEL` ("hey_jarvis", or "off" for
the old way) and `JARVIS_WAKE_THRESHOLD` (0.5). The model loads when listening
first begins (`voice._start_wake_model`), not when voice.py is imported: a test
that imports it and exits at once left a thread loading onnxruntime as Python
shut down, and on Windows test_boot hung for 84 minutes.

Licence: openWakeWord's code is Apache-2.0, but its pre-trained models,
"hey jarvis" among them, are CC BY-NC-SA 4.0: free for personal,
non-commercial use. A JARVIS that is sold would train its own wake model
(openWakeWord trains one from synthetic speech). `tools/test_wake_model.py`.

### Status report - `actions/status_report.py`
"Status report" is JARVIS on himself, with no model call: connected
services up and down (mcp_services.configured and connected), the boards
reporting, today's sensor record and its gaps (sensor_history.runs), how
quickly he has answered, and the last day's model calls from usage.py
with the share of input read from the cache. Tokens only, as usage.py
keeps them, never prices. The reply timing is main.py's: each spoken
turn marks speech (mark_turn), speech notes the turn's first sound, and
the seconds from the words being heard to that sound go to note_turn,
the last 50 kept in memory.

right_now() is the same knowledge for the model: the time, and each room's
readings with how the day has gone. knowledge.answer gives it to every
general question as the last system message, labelled as background and
not instructions, after the steady prompt so it never spoils a cached
prefix. "Should I open a window" is then answered from the room.

The first words come sooner too. speech.py synthesises a reply in pieces,
the next while the last plays, but a reply under 220 characters was one
piece, so two sentences waited for both to be synthesised.
_speakable_chunks starts a reply with its first sentence alone when that
sentence is long enough to stand alone, unless the whole reply is already
cached and plays at once.

### The request record and report - `request_log.py`, `actions/request_report.py`
Every request gets one line of JSON in `requests-YYYY-MM.jsonl` in the
JARVIS folder: where it came from (desk or phone), how it was heard (engine,
online or not, how long the writing out took, how long the audio was,
whether Groq fell back to local Whisper, and whether the wake model or a
follow-up let it through), whether it was understood locally (the phrase
list) or by the model, each AI call (provider, model, kind, tokens, time),
what was spoken (voice, online or not, characters, time to sound, which
voice stood in), anything that failed over, the outcome, the times (total,
to first word, deciding, responding) and which parts went online
(hearing, ai, voice). The words themselves are not kept: jarvis-log.txt
has them. So the record can be shared to make JARVIS faster or cheaper
without giving away what was asked.

Two other kinds of line: "ignored" (something heard that was not for him:
turned away by the wake model before it was written out, or written out
and no name found) and "fallback" (a part that failed over outside a
request). A phone request that begins during a desk one is recorded too,
marked "overlapped". Writing the record never raises. It is off until
`request_log.enable()`, which main.py calls as JARVIS starts: the suites run the
same providers and transcriber code with pretend failures, and before this one
test run added "groq-whisper>local" fourteen times to the real record.

"Request report" (also "weekly report", "how much went online") reads it
back over 7 days: how many requests, how many needed the internet and for
what, how many stayed on the PC, the typical and slowest time to his first
word, what the wake word kept on the PC, and what failed over. "Status
report" adds one line: how many of today's requests needed the internet.
`python -m actions.request_report 30` prints every number as a table.
No model call. `tools/test_request_log.py`.

### His voice - `voices.py`, `speech.py`
On 10 October 2026 Edge's Read Aloud service, where the Ryan voice came
from with no key, began refusing every client with a 403 (rany2/edge-tts
issue 490). Phrases he had said before still played in Ryan from the cache
(%TEMP%\jarvis_tts_cache), so it looked intermittent; anything new came
out in Windows' woman's voice, and after one of those he stayed on SPEAKING.

The voice is now made by one of four engines, picked by
JARVIS_VOICE_ENGINE in .env:

- google: Google Cloud Text-to-Speech's Chirp 3 HD voices, with your own
  GOOGLE_TTS_API_KEY (sent in the X-Goog-Api-Key header, never the URL).
  Chosen first when the key is set. Chirp 3 HD's first 1,000,000
  characters a month are free and the project must have billing on, so
  JARVIS counts every character it sends (voice-usage.json in the JARVIS
  folder, protected from the organiser) and stops at
  GOOGLE_TTS_MONTHLY_CHARACTERS (950,000): past it Kokoro speaks until the
  month turns, and nothing is charged. Cached phrases cost nothing.
  GOOGLE_TTS_VOICE picks the voice (default en-GB-Chirp3-HD-Achird);
  `python tools/voice_samples.py` asks Google which British Chirp 3 HD
  voices it has and saves each saying a JARVIS line, in "Voice samples" in
  the JARVIS folder, to choose by ear. Sentence timings are shared out by
  length, as Azure's are.
- azure: Ryan from Microsoft's official Speech service, with your own
  AZURE_SPEECH_KEY and AZURE_SPEECH_REGION (free tier 500,000 characters a
  month). Chosen by itself when both are set. It shares Edge's cache, so
  phrases Ryan already said cost nothing. Its sentence timings are shared
  out by length, since Azure's REST API does not send them.
- kokoro: Kokoro 1.0 (82M) made on this PC with onnxruntime, no key and
  no network once downloaded. The default when Azure is not set up, so an
  installer user hears a natural man's voice with nothing to sign up for.
  Piper did this job first, for an afternoon, and sounded robotic and
  angry. kokoro-onnx itself will not install on Python 3.14 (it declares
  <3.14), so voices.py runs the model directly: espeak-ng (phonemizer,
  with the library espeakng-loader ships) reads the words into phonemes,
  kokoro-onnx's alphabet turns them into numbers, and the voice's style
  row for that length goes in with them. Its files come once from
  kokoro-onnx's GitHub release (the model, fp16 by default, 169 MB; the
  voices, 27 MB; the alphabet from a fixed commit), each kept only if its
  SHA-256 matches, in %LOCALAPPDATA%\JARVIS\kokoro. JARVIS_KOKORO_VOICE
  picks the voice (default bm_fable, chosen by ear; bm_george, bm_daniel
  and bm_lewis are the other British men), JARVIS_KOKORO_SPEED the pace and
  JARVIS_KOKORO_MODEL fp16 or int8. Each sentence is made on its own, so
  its timings are exact, and one too long for the model is made in pieces
  broken between words. A local voice is given 30 s a piece rather than
  the network's 8, since only a hung model could take that long.
- edge: as before, for when it works again.

Whatever the engine, Kokoro stands in when it fails. speech.start_voice(),
the first thing main.run() does, starts Kokoro loading before the greeting
-- but only when Kokoro is the voice that speaks, because its model import
holds Python's lock for a second or two, and on the boot path that froze
the HUD mid boot animation (14 October 2026, caught by stall_watch). When a
network voice (Google, Azure, Edge) speaks, Kokoro is only its stand-in, so
it loads the first time that voice fails (speech._speak_fallback starts the
load and waits for it, about 2 s from the disk): while the network voice
works, Kokoro is never imported and the HUD never pays for it. When Kokoro
is the chosen voice a reply that finds it still reading itself off the disk
waits up to 15 s for it rather than starting in another voice. Only a first
run's download (about 200 MB) is not waited for.

Windows' own voice is the last resort, used only while that download runs
or when Kokoro cannot load. pyttsx3 is gone. Its one shared engine, handed
to whichever thread spoke next, said the first sentence and never finished
the second (most likely because a COM object belongs to the thread that
made it), so JARVIS stuck on SPEAKING and everything queued behind it,
the Bitcoin announcement included. Each sentence now gets its own SAPI
voice on its own thread, set up for COM there and stopped by purging it.
SAPI is asked for a man in JARVIS's language (the code from Windows' own
locale table), then any man; JARVIS_WINDOWS_VOICE names one instead
("George"). A deadline (10 s plus 0.2 s a character) still guards it: past
that it is left behind and not used again that run. Prewarming stops at
its first failure instead of printing one per phrase. Start-up prints the
voice in use (`[JARVIS] voice: ...`) and the boot check names it.
`tools/test_voices.py`.

Switching voice is said aloud and happens at once: "Jarvis, use the Google
voice", "switch to Fable", "go back to Google", "use Fable". voices.switch_asked
needs a switching word and one voice's name (an engine, or its voice's own
name: Achird, Fable, Ryan), and either the word "voice" or the name alone
after the switch, so "switch to Google Chrome" and "use Google to find..."
are left to what they were. The reply is said in the new voice, and the
choice is kept in voice.json in the JARVIS folder, over .env, until the next
switch. A voice that is not set up says what it needs instead
("Google's voice needs GOOGLE_TTS_API_KEY in .env, sir.").

With Kokoro the HUD's words showed about two seconds before the voice:
Kokoro takes roughly half as long as the speech to make it, and a reply
starts with its whole first sentence. A first sentence over 60 characters
(_LEAD_CLAUSE_AFTER) now starts with its first clause alone, when that
clause can stand alone, so the wait is about half; the rest is made while
it plays, and the HUD's sentence highlight carries on in the same sentence
across the break.

### His face - `hud_face.py`
While the HUD's state is speaking, a holographic head rises out of the
reactor core (inside the third ring, so it never meets the sensor panel
docked above or the panels beamed beside) and the core dims to the light
it is projected from; at rest it fades back into the core. Its mouth is
the same smoothed voice envelope that drives the core and the waveform,
wide when nearly shut and rounder as it opens; it blinks every few
seconds, its eyes glance, a brighter scan band passes down it, and it
flickers faintly and sways. Cheap, as everything on the HUD at thirty
frames a second must be: the head (glow, contours, meridians, outline,
brows, nose) is drawn once into an image per colour and size and kept, and
a frame only lays that down, again inside the scan band, and draws the
eyes and mouth, about a third of a millisecond. `JARVIS_HUD_FACE=0` turns
it off.

---

### Protocols - `actions/protocols.py`, `actions/chrome_tabs.py`
"Initiate startup protocol" opens the morning's sites and your project;
"stream protocol" starts OBS, unmutes the mic and starts recording; "clean
slate protocol" undoes whichever are engaged, the most recent first. No
model call: the fast path takes them, before connected services, so
"stream protocol" is never mistaken for a request to OBS's Agent Mode.

They are the user's own, in `protocols.json` in the JARVIS folder: each
has `engage` steps, a `say`, `clear` steps and a `cleared` line, and may
have `aliases`. A step is only something JARVIS already does -- a tab in
the JARVIS Chrome, a Cursor project, a program, a connected service's
allowed action that runs without asking -- so a protocol can never do more
than asking for each step in turn could. A step may be `optional`; any
other that fails is named in the reply. One `ask` step per clean slate
puts a yes or no with the countdown ring after the rest is done, and an
unanswered question leaves things as they are.

Tabs open in the JARVIS Chrome through its own debugging endpoint (PUT
/json/new), and JARVIS keeps each tab's id, so a clean slate closes those
tabs and no others -- not ones you opened, and not your everyday Chrome,
which never has that endpoint. The JARVIS Chrome is started if it is not
running, exactly as its shortcut starts it. What is engaged, and each
protocol's tab ids, are kept in `.jarvis-protocols.json`, so a clean slate
still knows after a restart. Both files are JARVIS's own and never moved.
That record is not believed on its own: a protocol counts as engaged only
while something it opened -- a tab, the project's window, a program -- is
still open, so one closed by hand simply engages again.

Three steps speak and act as you would, for a demo protocol a screen
recording can capture: `say` speaks through main.py's voice (one voice at
a time, so it waits for "Initiating..." to finish), `command` runs any
command through handle_command and answers it aloud, shown as heard
(`protocols.set_voice`, wired in by main.py), and `pause` waits, held to
`MAX_PAUSE_SECONDS`. A command that starts a protocol is refused, by
protocols.py and again by main.py, so none can run itself for ever. A
protocol with no `clear` has nothing to undo and is never recorded as
engaged.

A program a protocol closes is asked to close, as its close button asks,
and never forced: forcing OBS is what makes it offer safe mode on its next
start. Before closing OBS, clean slate waits until OBS says the recording
and replay buffer have really stopped (`wait_for` steps), since closing it
while it finishes the file makes it ask first. A service counts as ready
only while its `live` status answers: OBS's connector runs on after OBS
closes, answering "Not connected", so a connection left over like that is
closed and made again. A service that cannot be reached is named once and
its other steps skipped, rather than each failing aloud.

The stream protocol keeps the replay buffer running for "clip that" but
does not save it at the end: the recording already holds those seconds,
and saving it too made a second copy of the same video. A Cursor started
cold can open its start window instead of the project it was given, so
opening a project watches for the project's window and, if only the start
window shows, hands the folder over again, which a running Cursor always
honours. The Start-menu list is read once, with no console window: each
read runs PowerShell, which flashed one from the .exe.

### The file hologram - `actions/file_hologram.py`, `files_panel.py`
"Show me my files" projects the JARVIS folder beside the HUD, beamed like
the other panels, as numbered cards: folders by name, then files newest
first, ten to a page. Numbers are what you say ("summarise file three",
"open three"), because speech recognition mangles file names; they are
claimed only while the hologram shows, so "set a timer for five minutes"
is never taken for a card. Sound-alikes ("file won") count only straight
after a word naming a card ("file", "number", "image", "document", ...);
"for" counts as four there only without "the" or "this" before that word,
so "show me image for" is image four but "what is the file for" is not
file four. "Closed the files", as speech recognition sometimes writes it,
still closes them. Page words are read first ("page one", "go to previous
page", "back to page one", "last page"), and a sentence with "page" in it is
never a card; a direction wins over a count ("go back one page" is back a
page), a page named outright wins over a direction ("back to page one").
Only page vocabulary counts, so "open the bbc news page" is left for the
browser. Folders sort as a person would (Archive 2 before Archive 10), and
going back lands on the page the folder was on. The header carries round
arrows: back inside a folder, previous and next only where there is a page
that way; tapping one does what saying it does.

Free throughout: the listing and a file's first three lines come from the
disk (text, Word, the first pages of a PDF), a picture is shown, and
anything else says it has no text. Nothing outside the JARVIS folder is
reachable, JARVIS's own files (folder_organizer.is_protected) and anything
holding keys or a sign-in are never listed, and opening a program or
script is refused: a document opens in its own program, a folder opens in
the hologram. The lean, the cards materialising one by one, the drifting
scan lines and the slight flicker are drawing only; the text stays legible
at 150% scaling, and the detail slab covers whichever half the card is not
in. The cards are drawn, leaned, into one image only while they change or
move; each frame copies it and adds the scan lines and the arrows' pulse,
at half rate once settled. Drawing everything through the lean every frame
took longer than a frame and slowed the HUD's reactor on the same thread.
The SAY: hint uses a card on the page as its example, called folder or
file as it is; a blank Word document says it has no words yet, and
markdown marks are left out of a file's first lines.

### The house hologram - `actions/house.py`, `house_panel.py`
"Show me the house" projects house.json (in the JARVIS folder) as a 3D
floor plan beside the HUD: floors stacked with faint risers between them,
walls rising out of each floor as it appears, rooms tinted by
sensor_panel's temperature colours, a pin standing where each board sits
(green live, amber after 75 seconds quiet, red past 120, grey before it has
ever reported), rings across the floor after a movement, a cone out
through the wall for each camera, and a scan line sweeping the floors. A
list beside the plan gives every room its readings; tapping a room or its
row lights it, and a lit room's floor stays bright while the others step
back.

house.json holds places, each a list of rooms: name, aliases, floor, and
x, y, w, h in metres from the north-west corner, with boards (by
SENSOR_NAME, "at" as a share across and down the room), wall features
(doors are gaps, windows glass) and cameras (a wall, how far along, and
what they look at). A room with no size is left off rather than guessed.
"floor_names" labels floors as the house is spoken of ({"0": "1st floor"}),
else GROUND and FLOOR 1 upwards. A long, narrow house is turned so its
length runs across the panel, more floors stack closer, and a room too
narrow for its name (a hall, a landing) is named in the list alone.
Spaces have kinds (room, kitchen, landing, passage): the header and the
spoken count say "seven rooms, a kitchen and a landing", and a passage
is drawn faintly, never counted, listed, named or given a board. There is
no bathroom kind, and the starter has none: a bathroom is no place for a
sensor or a map. A board that reports with a room's name or alias as its
SENSOR_NAME is placed in that room by name alone; one that matches
nothing is "not on the plan", with the hint to name it after a room.
Cameras too: a board named after a room plus "cam" ("my room cam") is a
camera in that room, looking out through its window (the one whose
"looks" says what it sees, else any); a room with no window on the plan
looks north, plain to see and put right. house.room_of gives sensors.py
the plan's name for a board's room, so its answers say "your room".
house.question takes sensor questions (sensors.py's own cue words) that
name a plan room, before sensors.question does, because a board's name
can sit inside a room's ("room" inside "front room") and would answer for
the wrong room; the room's boards answer through sensors.answer, and a
room with none says so. Only with a house.json of your own, never the
starter.

### Cameras - `actions/cameras.py`, `arduino/jarvis_camera/`
DFRobot's ESP32-S3 AI Camera (DFR1154, V1.1), the toy's eyes, runs the same
sketch as "toy cam": `pio run -e aicam -t upload` (or `aicamdetect`, recognising,
as `s3detect`). `JARVIS_BOARD_DFR1154` gives it DFRobot's camera pins (XCLK 5,
SDA 8, SCL 9, data 4 6 7 14 17 21 18 16, VSYNC 1, HREF 2, PCLK 15, from
DFRobot's DFR1154_Examples), holds its infrared lights (47) off, and reads it
over the chip's own USB (`ARDUINO_USB_CDC_ON_BOOT=1`), its only socket. Its
Gravity port (43, 44) is not used yet. `tools/test_detections.py` checks the
pins and both envs.

"Hey Jarvis" is heard on the board itself: Home Assistant's microWakeWord model
(hey_jarvis, Apache 2.0, trained on thousands of voices) on TensorFlow Lite Micro, as
ESPHome runs it -- TensorFlow's micro audio frontend making 40 features of each 30 ms
every 10 ms (its FFT the core's kiss_fft_fixed16), scaled to int8 (x 256 / 666 - 128),
the streaming model run each time its stride of features is full and "heard" when its
last five outputs average over its cutoff (0.97), then a second's rest. It runs over
every 20 ms frame, waiting and recording (`listenForWake`), and a recording is sent only
when it was heard in it or up to WAKE_BEFORE_MS (2 s) before it, with BOOT held, or
within TOY_FOLLOW_MS (12 s, FOLLOW_UP_SECONDS) of an answer; anything else is kept on
the toy and forgotten. ESP-SR's WakeNet ("Jarvis" alone) came first and was dropped: it
missed "Jarvis" said straight into a question. `tools/toy_wake_model.py` fetches the
model and the frontend (pinned, checked by SHA-256) into `wake/`, out of git, and the
toy's builds compile them in (`JARVIS_WAKE`); without them the board says so as it
starts and sends every recording, the PC and the cloud checking for "Jarvis" as before. `tools/test_toy_wake_model.py`. A recording sent because the chip
heard "Jarvis" goes as `X-Jarvis-Toy: wake`: often the name was said just before the
recording began and is not in it, so phone.py (and the cloud) take it as his without the wake
grammar or the name in the transcript (`voice.named_command` strips it when it is there).
The toy talks, hands-free (`startTalk`, its own task, only on this board). It
listens to its PDM microphone (clock 38, data 39) at 16 kHz all the time,
20 ms at a time, its steady offset taken out first (a DC blocker: the offset
alone had read as speech, so every recording ran ten seconds), learning the room's quiet while nobody speaks; speech louder
than that (3.5 times, three frames running) is recorded into PSRAM from half a
second before it began until 0.8 s of quiet, the LED (3) lit, ten seconds at
most, and posted to `POST /toy/talk` with `X-Jarvis-Toy: sound` over its own
TLS connection (`talkLink`, JARVIS's authority). BOOT (GPIO 0) held records
until it is let go, sent as `button`. JARVIS turns a `sound` away with 204,
the toy playing nothing, unless it is his: the wake grammar run over it on
this PC first (`voice.wake_heard`, so a television is never sent to the
transcriber), then the transcript addressed to him by the desk's own rules
(`voice.addressed_command`) -- or within FOLLOW_UP_SECONDS of his last answer
there. His name alone is answered "Yes, sir?" and opens that window. The
command runs as a phone command (`_toy_answer`: `_handler`, the desk
microphone quiet meanwhile), and the reply comes back as raw 16-bit mono PCM
at 16 kHz (`speech.pcm16`, the desk's voice and cache, decoded and resampled
by `speech.to_pcm16` because the board has no MP3 decoder), played through
its MAX98357 (I2S, BCLK 45, LRC 46, DOUT 42) as it arrives; then 0.4 s of its
own echo is let go. Answers are raised so their loudest moment is TOY_TALK_PEAK
(0.95) of full scale, at most four times (`speech.to_pcm16`'s peak): the desk's
voice was quiet on the toy's small speaker. "Jarvis, mute" (or "be quiet") said
to the toy mutes it in `_toy_mute_asked`, before the command is run: then only
"Jarvis, unmute" is answered, BOOT held or not; not kept across a restart. In
cloud mode the cloud keeps the mute in its database and says so on every answer
(`X-Jarvis-Muted`, silence included) and to the toy's ping (`/health` with its
token and name), and the ring pulses a dim red while muted (`toyMuted`); an answer
of silence is logged ("talk: nothing to say (muted ...)").
Its body (`startToyBody`, `toyBodyTask`): a WS2812 light ring on Gravity 43
(RMT, 10 MHz, GRB) and an SG90 servo on Gravity 44, both on the power bank's
5 V from the breadboard with grounds joined, follow `toyMood`, set by the talk:
hearing you blue, waiting for the answer amber breathing (the HUD's thinking
colour), speaking green pulsing with his voice (`toyVoice`, the level of each
piece the speaker plays) with the head nodding 12 degrees either side -- red
when JARVIS marks the answer warm (`X-Jarvis-Mood: affection`, from
`social.kind` in `phone.py`) -- otherwise off. "Hey Jarvis, do a light show" (cloud
mode, `X-Jarvis-Show: lights`): after his words both rings run through the colour wheel, twelve
colours (`toyHue`) half a second each blended into the next, three times round (18 s); "Hey
Jarvis" ends it. The head faces the nearest
person detection sees (`toySawPeople`, every look: 60% of the way, from a
90-degree view, 30 to 150 degrees), back to the middle after 30 s of nobody;
which way turns toward them is learnt (`toyTurnSign`, flipped after two turns
running that left them further from the middle). The
servo's PWM is LEDC timer 3, channel 7, set through ESP-IDF directly: the
camera's clock is timer 0, channel 0, set by its driver where Arduino's
`ledcAttach` cannot see it, and `ledcAttach` would have taken timer 0 at 50 Hz.
Affection said to him ("I love you", "I like you", "you're my friend", "I
missed you") is matched in `actions/social.py` and answered warmly from
`phrases.py`, free, wherever it is said.
On starting it chimes two notes (`chime`): answers had
been "played" with nothing heard, so the chime, and the bytes the speaker took
logged beside those that came, say whether the speaker end works. mbedTLS's larger pieces come from PSRAM on this board
(`talkTlsInPsram`, set before the first connection): with the polls, live
view, detection's reports and the talk all connected, internal RAM ran out
("SSL - Memory allocation failed", 29 October 2026). `tools/test_toy_talk.py`.

The toy's cloud brain: PC mode and cloud mode. jarvis-toy-cloud (its own repo, on
Render) answers the same `POST /toy/talk`, and takes `/camera/seen` and `/camera/face`,
so the toy works with the PC off. Built in only when `tools/toy_cloud_setup.py` has
written `toy_cloud.h` beside the sketch (the cloud's address and TOY_TOKEN from
`.env`, kept out of git; `JARVIS_TOY_CLOUD`); the cloud's authorities are
`toy_cloud_ca.h` (public roots of Google Trust Services and Let's Encrypt, in git),
checked with `setCACert` on each connection to it (`cloudLink`, `cloudTalkLink`,
`cloudDetectLink`). The mode is kept in the toy's flash (`Preferences`, "toy"/"cloud",
cloud by default) and changed by `X-Jarvis-Switch` on an answer: either side
recognises "switch to cloud mode" / "PC mode" (here `TOY_SWITCH` and
`_toy_switch_asked` in phone.py, only on the toy's talk; there `toy/modes.py`). In
PC mode, talk, detections and faces go to the PC while its heartbeat (`/sensor`)
is answered (`pcReachable`), else to the cloud with `X-Jarvis-Fallback: pc`, which
says so once in ten minutes; a PC that stops answering mid-question has the same
question asked of the cloud. Cloud mode asks the PC nothing (no heartbeat, no
picture polls); the cloud's `/health` every minute counts as JARVIS reached, so the
board does not restart for want of the PC. In cloud mode `/camera/seen` answers
`"say": true` when something has come into view and the talk task fetches the words
from `/toy/announce`, between recordings. `tools/test_toy_cloud_setup.py`.
Two brains, the cloud's second look (4 November 2026): three rounds of retraining the toy's
YOLO26n on Kaggle (rooms, ceilings, the toy's own frames) stopped the airplane in his ceiling only
by losing beds and sofas, and did not help in rooms it never saw. So when something new (but a
person) comes into view, `/camera/seen` also answers `"check": true` (`toyCheckWanted`), and the
detect task at once sends that look's own JPEG (`lookJpeg`, kept for the face finder, so only with
faces built) to the cloud's `/camera/check` through `sendLook`, which `sendFace` now shares (a face
carries `X-Jarvis-Face`, a second look does not). The cloud looks again with YOLO26s at 640 x 640
in full precision (its `toy/check.py`, onnxruntime) and says only what both see, as many as both
see; what it does not see is not said, nor named by "what can you see", while it stays in view,
and what is not checked within 20 s is not said either. On 79 of the toy's own pictures the second
look saw none of the 24 airplanes or 27 suitcases the toy had imagined; it also missed some real
things (half the laptops). `tools/test_toy_talk.py`, `tools/test_detections.py`.
Asked "what can you see", the cloud (with its checker) answers "Let me look, sir." with
`X-Jarvis-Look: 1`, and the toy, once that is said and while the music still waits for the talk
(`speakerForTalk`, one secure connection at a time), takes a frame and posts it on the talk's own
connection to `/camera/look` (`sendLookNow`); the big brain names everything it is sure of, the
person it last knew by name, and the words come back as an announcement. So the toy stays quiet
about bottles by itself but names them when asked (4 November 2026: bottles in view were "nothing I
recognise", as the toy's own brain never reported them).
"Jarvis, learn my face, I'm Sarah", heard by the cloud, answers with `X-Jarvis-Faces`
(how many faces it wants, at most ten, `toyFacesWanted`, set once the answer has been
played, so he has heard "look at me"): the face finder then runs on
every look, whether or not YOLO calls anyone a person (close up, or behind a laptop, it
often sees only the laptop), and sends each face it is sure of until that many have gone
or a minute has passed (`TOY_LEARN_MS`, as the cloud's own limit). Meanwhile the ring
breathes white, so he knows to keep looking. `/camera/face`'s answer says `"say": true` when a known
face is greeted by name, or a lesson is done, and the words are fetched as above.
In cloud mode the face finder also runs every 10 s whether or not YOLO sees a person
(`FACE_PROBE_MS`), and a face in view is sent again each minute (`FACE_RESEND_MS`): at a desk
YOLO often sees only the laptop, and the cloud needs a recent face to say who is there. The
cloud holds "I can see someone" a moment for the face that follows it and says "I can see you,
Umer" instead; someone known back after 90 s out of sight is named even if greeted lately.
Greetings come only as someone comes into view (first seen, or back after 90 s), never
because ten minutes passed while they sat there. Every other question is the cloud model's
(Groq, Gemini, DeepSeek): it first decides LIVE or KNOWN itself, no list of words kept;
LIVE writes its own search words, searched thoroughly (Tavily "advanced"), then the past
week's news if those pages do not answer it; each decision and search is in Render's log.
The faces, and where the toy lives, are kept in the cloud's database (Neon), never here.
Music, in cloud mode: "Hey Jarvis, play some jazz" gets a station from the cloud (Radio Browser),
or "play some hip hop from Jamendo" a list of Jamendo's independent artists' songs: the cloud gives
the toy `/toy/music/<list>`, which redirects to the next song each time the toy joins it, and the
toy, joining again when a song ends as it does when a station drops, plays them one after another
("what's playing" names the song and its artist, as Jamendo's terms ask; free for non-commercial
use only; songs of 90 seconds to 15 minutes, not the short cuts made for videos). Paused, the toy
keeps where the song came from at last and how far into it (`radioResumeUrl`, `radioResumeAt`), and
resuming asks that address for the rest (an HTTP range, 206), so it carries on where it stopped
instead of joining the list again, which gave the next song; a live station ignores the range. A station either way, it arrives
as `X-Jarvis-Play` -- its HTTPS address, or "pause", "resume" or "stop" -- read before the answer
ends the request and acted on after it is said (`radioCommand`). The radio task (core 0) joins
the stream itself (HTTP/1.0, `Icy-MetaData: 0`, up to three redirects, HTTPS checked against
the core's own bundle of public roots, `setCACertBundle`), decodes the MP3 on the chip
(libhelix, in the core), makes it mono and 16 kHz like the talk (`radioTo16k`, low-passed first by two Butterworth stages at 7 kHz),
plays it at RADIO_VOLUME (0.5), and joins again when dropped, letting the station go after RADIO_TRIES (3) failures running. One
speaker: `speakerLock` is held by whoever writes to it; the talk takes it for answers and the
cloud's words (`speakerForTalk`), and the music reads nothing from its station meanwhile
(`radioWaits`), so only one secure connection is busy at a time (two at once ran internal memory out,
"esp-aes: Failed to allocate memory"); it carries on from where it was. The radio task runs on core 0,
above detection's priority so the speaker is never kept waiting (it crackled), leaving core 1 to the
wake word and the echo canceller; camera detection, whose convolutions take half of each layer on
core 1, rests while music plays (with it, each 20 ms of sound took 22 ms to hear and the microphone lost
sound 50 to 90 times every ten seconds). The canceller's sound is used only while it has found the music
in the last three seconds; otherwise what was heard goes on as it was (out of line, it took half of the
voice with the music). Echo cancellation: everything the speaker plays, music and answers, is kept
(`echoHeard`, a PSRAM ring) and, while music plays, taken back out of each microphone frame by
Espressif's echo canceller (ESP-SR's `aec_pro_create(16, 1, 5)`, already in the core; this core's
library makes only modes 5 and 6, and mode 4 silently gave nothing) before the "Hey Jarvis" ear hears it
(`cancelEcho`). Its reference starts ECHO_LAG (1760 samples, 110 ms) behind the speaker; then each
half second the toy matches what it heard (its loudness every 1 ms) against the music it played, 250 ms
either way, and on a clear match (0.6), or two fair ones (0.4) that agree, keeps its reference 10 ms
ahead of the echo
(`lineUpEcho`, "echo: lined up again"); after every answer it finds its place afresh. The reference is
quiet only when the music is not written yet (needing ECHO_LAG more fed it quiet with each burst, and it
stayed at 6 dB). "decoder ready" says whether the canceller is on, and "echo: ... dB quieter" is logged
every ten seconds, with how often it lined up, the last match and where, how often the microphone lost
sound for being read late (`micOverflows`, the microphone's queue full) and how long each 20 ms frame
takes to hear. No cloud ping while music plays: the music arriving shows the network works, and a second
secure connection beside the station's ran internal memory out ("BIGNUM - Memory allocation failed") (1 November
2026: before it, Hey Jarvis was heard over the music only with the speaker held away from the
microphone). While music plays nothing else the microphone hears is recorded; BOOT pauses it, and
a press under RADIO_RESUME_TAP_MS resumes it (held longer, it is a question); "Hey Jarvis" heard
over it ducks it (RADIO_DUCKED, 0.03, still playing, low enough that its words are not taken for the command) for the command, which ends when the voice
drops below a quarter of its loudest, and it is back up after the answer, or after
RADIO_WAKE_HOLD_MS (6 s) if nothing follows. What the camera sees waits until it is paused or
stopped. The music's memory is in PSRAM -- the decoder (made only when a station first plays) and
its buffers, though not its task's stack, which lwIP will not open a connection from -- and so is the wake word's working memory: the fast internal
memory is what each secure connection needs, and with them there the next question's connection
failed ("esp-aes: Failed to allocate memory"). The bundle of roots is set again after each
`stop()`, which wipes a connection's settings ("No CA Chain is set"). The station is given RADIO_ANSWER_MS
(8 s) to answer -- Stream's `setTimeout` counts milliseconds, and 8 of them read as "answered 0". `tools/test_toy_radio.py`.

An ESP32-CAM (AI Thinker) takes a picture only when asked. It reports
"online" to `/sensor` like any board, named after its room ("my room cam"),
so the house plan places it and points its cone out of that room's window;
a window's "looks" ("street") names what it sees. It asks
`POST /camera/wanted` whether a picture is wanted -- which also counts as
the camera being seen, so it is connected the moment JARVIS starts, not at
its next "online" -- and only when one
is does it send a JPEG to `POST /camera`, with the token and its name in
`X-Jarvis-Camera`. It asks with `"wait": 10`, and JARVIS holds the ask until
something is wanted (a picture, live view, a look) or the ten seconds pass:
every ask is a TLS handshake on the board, and asking every second took
about 0.4 s of each detection look (`tools/test_camera_ask_wait.py`). JARVIS keeps the newest picture per camera in memory,
never on disk, and checks the size before reading the body and that it is
a JPEG. So nothing is captured until asked, and nothing is kept.

"Show me the street" (or the camera's own name, "show me my room cam")
asks the camera, waits up to twelve seconds for a picture taken after the
asking, and shows it in the camera panel, free -- answered and titled in the
words asked ("The street, sir." and STREET CAM; "Here's your room cam, sir."
and MY ROOM CAM, as the camera may be on the desk); "what's happening on the
street" or "what's outside" describes it through the same vision call as
the PC's webcam. Only cameras that exist are named, so with none online the
webcam's own commands are untouched; "close the camera" closes either, and
"close my room cam" or "hide the street" closes it by name -- matched before
program names, so a camera's name is never taken for an application to quit.
The sketch finds the camera module itself (OV2640 or OV3660), keeps the
flash LED off, takes VGA from the board's PSRAM, and builds in the Arduino
IDE (board "AI Thinker ESP32-CAM") or with `pio run -e cam`.
`tools/esp32_setup.py` writes its headers too, with the wifi copied from
the sensor's secrets so it is typed once.

"The room cam", "room cam" and "my room cam" are one camera: a word saying
whose it is ("my", "the") is optional before its name, so "show me the room
cam" no longer opens the laptop's webcam and "close the room cam" no longer
goes looking for a program called Camera.

Live view. A camera on screen is video, not a still: "show me the street"
asks for its live view as well as a picture (`/camera/wanted` answers
`{"snap", "live"}`), and the camera opens one encrypted connection,
`POST /camera/live` with a chunked body, and sends frame after frame down
it -- each its length in four bytes, then the JPEG -- until the picture is
put away ("close the room cam", or the PC's own camera taking the panel),
when JARVIS answers and the connection closes. One TLS handshake for the
whole view, where a picture a request had cost one each and held it to
about one a second; still JARVIS's own authority and token, nothing
broadcast on the wifi, nothing kept but the newest frame. A plain MJPEG
stream from the board would have been smoother still and readable by
anyone on the wifi, so it was not done. The panel swaps each frame in
without moving or raising its window. A view ends by itself after
JARVIS_CAMERA_LIVE_SECONDS (300); a stream silent for ten seconds frees its
thread; a bad frame ends it. The camera carries on past a frame it fails to
take (moved by hand it drops some) and stops only after three in a row:
each one had ended the stream, and the second it took to start again made
the picture jump. Frames count as the camera's "online", since
it cannot report while streaming. Describing ("what's on the street") still
takes one picture. Older firmware answers "live" with a single picture.
The console says how it went: `[JARVIS] my room cam live: 1800 frames in
120s (15.0 a second); the view was closed`, and the board prints its frame
rate every five seconds. `tools/test_camera_live.py`.

The first live view ran at about 3 to 6 frames a second, then the board
crashed and kept restarting: "Stack canary watchpoint triggered
(cam_task)". Decoded, the camera driver's own task was printing a warning
("DMA overflow", when a frame arrives with no buffer free for it, or broken)
and printf needs more stack than that task has. The sketch now silences
that task's log tag (cam_hal) before the camera starts; the driver drops
the frame as before, without the message that overflowed.

"Show me the room cam" was heard as "show me the room come", which no
command knows, so the laptop's webcam answered. transcriber._prompt() now
names the boards on the wifi, as they report themselves ("Devices: my room
cam, room."), so Whisper expects "cam" -- the same fix as for "Jarvis" and
contact names, taken from what exists rather than a list of mishearings.

Describing a wifi camera's picture sent its JPEG to Claude labelled
image/png, vision()'s default, and Claude refused it, so every description
fell to the next provider. providers.image_mime reads the type from the
image's own first bytes (JPEG, PNG, GIF, WebP) before any provider sees it.

Claude, now seeing the camera's picture, answered "nothing is happening ...
a small round object" where Gemini had said "a smoke detector". The camera's
prompt now asks for what a thing most likely is, and for what is in view
when nothing moves.

### What the house cam recognises - `actions/detections.py`, `arduino/jarvis_camera/` (s3detect)
The ESP32-S3-CAM ("house cam"), flashed as `s3detect`, runs YOLO26n on its
own board -- compiled to C by FEMTO-ML (`tools/femto_build.py`) -- beside
its live view, about every two seconds, and posts what it is sure of to
`POST /camera/seen`: names, scores and boxes, never the picture. A thing
counts once seen in two of its last three looks (a person: this look or
the last), so a flicker is not news. JARVIS says what comes into view
("Someone's in view of your house cam, sir."), to the phone at once and
aloud once a turn ends; "what has the house cam detected" has it take a
fresh look; "mute the camera alerts" stops the saying, not the seeing.
The board-side steady logic is right as it is and is not to be changed.

### Highlights and their shapes - `actions/highlight.py`, `actions/outline.py`
"Highlight the bottle", "highlight what you see": each look's boxes come
down the live stream between frames (the length's top bit set), and the
HUD and the phone draw them over the view. On the PC, MobileSAM
(`models/mobile_sam`, made by `tools/sam_export.py`, out of git) cuts out
whatever is in each box, so the line hugs the thing -- any thing, with no
list. It cuts from the picture the look was made from (cameras.frame_at,
the last six seconds kept), and draws the shape only when SAM is steady
about it and it fits its box; otherwise the box. "Save the highlight"
writes each highlighted thing to `~/JARVIS/images` as a PNG with no
background. `tools/test_highlight.py`, `tools/test_outline.py`.

### Sightings - `actions/sightings.py`
When the house cam sees a person, JARVIS holds a lease on its live view
(as the phone does, without opening the panel) and keeps what it sees
until they have been gone ten seconds, two minutes at most, in
`~/JARVIS/sightings/<camera>-<time>/`: the camera's own JPEGs untouched
(five a second; the native format police ask for), `best.jpg`, the person
cut out of it when SAM is sure,
`sighting.json` (times with their UTC offset, each look, every file's
SHA-256) and an `index.html` that plays them. `sightings-log.txt` says
what was made, viewed, kept and deleted. One JARVIS was closed during is
finished when it next starts (`finish_unfinished`), its times from when
its pictures were saved, its best by face only (no looks were recorded). Deleted after 31 days unless
kept, the oldest first past 5 GB; made whether or not the alerts are
muted. "Show me the last sighting", "keep
the last sighting". `tools/test_sightings.py`.

Your face (`actions/known_faces.py`, `tools/test_known_faces.py`). "Learn
my face" takes the newest sighting as you: each picture with one face,
turned to the camera, gives that face's fingerprint -- SFace (Apache 2.0,
OpenCV's zoo, 38.7 MB, by `tools/face_model.py`) on the face cut to
112 x 112 with its five points moved where OpenCV's FaceRecognizerSF
puts them (checked against OpenCV: the same fingerprint, cosine 0.997 or
more) -- dropping any less like the rest than 0.3, and needing 5. What
you look like is the average of them, in `~/JARVIS/faces/known.json`;
learned again, it adds (up to 300). When a sighting ends, every face in
it turned to the camera at least 0.3 is compared with that average; at
least 3 pictures at 0.363 (OpenCV's own for SFace) and its record says
`"recognised": {"name": "you", ...}`, else `null`. A stranger's
fingerprints are compared and dropped, never written. Measured on the
house cam: learned by day, you by night 0.38 to 0.50 in your best six
pictures; learned by night, by day 0.40 to 0.47; seven strangers' faces,
some made small and dark like the house cam's, 0.25 at most. "Forget my
face" deletes it. known.json is never listed in the file hologram, never
handed to the language model, and never moved by tidying the folder.

Greeted as you arrive: `detections.set_arrival_hold` tells sightings of
one person arriving; "Someone's in view" is said at once all the same,
and the sighting's newest picture, twice a second, is checked for your
face (a face takes about 50 ms; a group in view must not leave it behind
the camera). Three pictures alike and "It's you, sir. Welcome back."
follows; else nothing more, GREET_WAIT_SECONDS (8) after the first
picture or GREET_WAIT_MOST (20) after the look. On his own sightings: the
greeting 5 s after the alert.

The face finder on the board (October 2026): YuNet compiled by FEMTO-ML
beside YOLO26n, `faces/` by `tools/femto_build.py` -- its input the
board's half-size decode (320 x 240, padded to 256 rows), quantized to
int8 with 100 of his own sightings' frames (convs, ReLUs, pools and
layout steps: the arena 0.9 MB, where Conv-only left float ReLUs between
them and 3.3 MB). On 186 frames it was not tuned on, the same faces as
onnxruntime in 185, as the float model in 184, scores within 0.03; the
sketch's own glue, built on a PC, agreed on face or none in 40 of 40.
FEMTO-ML needed three things for it, made in his fork: `--prefix` (every
name of the second model is face_..., so both link into one firmware),
`FEMTO_NO_FLOAT_INPUT` (both models' unused float inputs, 0.8 and 1 MB,
not taken), and a fix for a conv with one output channel (YuNet's
scores), plus a ReLU. The board runs it after the report, on the first
FACE_LOOKS (3) looks with a person in them, and POSTs the look's own JPEG
to /camera/face when it finds a face (0.6 or more); sightings keeps it as
look-NN.jpg and checks it first. One picture 0.6 alike or more
(known_faces.CERTAIN_AT_LEAST) greets on its own: him 0.75 to 0.95, the
strangers measured 0.25 at most. YuNet's work is a sixth of YOLO's
(69 against 429 million multiply-adds) -- yet on the board it took
1.87 s a run to YOLO's 2.1 (23 October 2026): estimated 0.3 s, measured
six times that. Until its steps are timed (s3profile reports the face
finder apart) and FEMTO-ML made faster for it, the board stops at the
first look with a face, rather than running it on three: the greeting
came 3 s after the alert, as live view's had.

What the step timer said (s3profile, 23 October 2026): 1834 ms a run,
1659 of it in convs, and the slowest were all depthwise (one filter per
channel): 274 ms for an 80 x 64 x 64 layer, 269 for 160 x 128 x 16.
Every depthwise layer, in YuNet and in YOLO alike, ran at about 11
million multiply-adds a second, where the regular convs beside them ran
at 85 to 260. FEMTO-ML's depthwise S3 path converted a layer's whole
input to int16 first (674 KB for the 160 x 128 one, more PSRAM than the
camera leaves, so the slow plain-C one ran) and read the vector unit's
sums back with unaligned loads. Made in his fork (fourth round): a few
input rows at a time in the fast buffer the convs already use, on both
cores, the same answers to the bit (on a PC with the vector steps
emulated, every layer shape of both models; YOLO's golden outputs and
the face finder's unchanged). It checks itself against the plain-C path
before its first use and never runs if they disagree; the console says
which at start: `[jarvis] detection: depthwise convs by rows, both
cores (check passed)`. The sketch declares the check weak, so a
FEMTO-ML from before it still builds. Measured after (23 October 2026):
the face finder 1838 -> 1319 ms with JARVIS running (1012 ms with
JARVIS closed: the other core then has no wifi to do), YOLO 2.2 -> 2.0 s.

Then the ops that only move bytes (fifth round, his fork): YOLO spent
228 ms a look gluing layers together (Concat) and 136 ms on SiLU table
lookups. A SiLU after a conv is now looked up as the conv stores each
byte (42 of 57), a Concat input made from one byte goes through a
256-entry table made once, and the working memory is packed largest
first: 1.4 MB less PSRAM (YOLO's 3.9 -> 2.6 MB). The same bytes out,
proven on a PC as before. On the board: YOLO 2.0 -> 1.87 s with
JARVIS closed, 2.2 -> 2.1 s with it running and live view on; less
than the 1.7 to 1.8 s estimated, as the convs' own sums (about 1.35 s)
are most of what is left.

**Count the work, then time it.** A model with a sixth of the sums was
expected to take a sixth of the time; it took nine-tenths. Why is for
the step timer to say, not a guess: YuNet keeps 160 x 128 for its first
layers where YOLO halves its picture twice, which may be it. An estimate
said as one was still far out; the board's own console is the measure.

**An alert never waits on good news.** For one evening "Someone's in
view" was held up to 12 s while the pictures were checked for him, so a
stranger's alert came late to spare him one about himself. Back to at
once, with the greeting after: the alert matters more than the quiet.

The best picture is the one showing a face best, of every picture kept:
YuNet (`actions/faces.py`, MIT, `models/faces` by `tools/face_model.py`)
finds faces and their eyes, nose and mouth; a face counts by how sure it
is, how squarely it faces the camera (the nose midway between the eyes),
its sharpness (counted twice) and its size (the square root of its
width). Sharpness is of the middle of the face only (eyes, nose, mouth),
scaled to 32 pixels across, as the mean change from pixel to pixel over
the mean brightness: still faces 0.09 to 0.10, moving 0.05 to 0.06. The person is
cut out with a body box made from that face, tightest first, the face
given to SAM as a point on them. Without the face model, the best is
chosen from the board's own looks. `tools/test_faces.py`.

Stills. Live view is 640 x 480; the house cam's OV2640 takes 1600 x 1200
(an OV3660, 2048 x 1536).
A sighting asks for a still as it begins and every ten seconds
(`"still"` in the answer to `/camera/wanted`; a stream is ended for one, as
for a look, since a streaming board asks nothing). The board sets the
sensor to the still's size, lets two frames go while it settles, sends one
to `POST /camera/still`, and goes back to VGA. The camera's picture
buffers are sized when it starts (width x height / 5 each), so the board
takes the detection model's memory first, then starts the camera at the
largest still size that leaves 512 KB of PSRAM (as the sensor takes it:
an OV2640 asked for 2048 x 1536 is given 1600 x 1200), then VGA at once;
the console says which (`[jarvis] stills: 2048 x 1536; ... bytes of PSRAM
left`). If none fits, no stills, and all else as before. Stills compete
for the best picture: the same sharpness, larger.
A still only partly drawn -- the camera caught changing size: green and
black, the rest blank, 5 of 8 on 22 October -- is not kept (under 60% of
its columns showing anything; the broken ones showed 14 to 36%, the good
ones 92 to 100%). The cause, from the board's own console: a still taken
in 143 ms, too fast for three frames at that size -- the two "let go" were
frames already waiting at the old size. The board now reads each JPEG's
own width from its header, lets two frames at the still's size go, and
keeps the third (3 seconds at most), and says how many it let go. "Show me the last sighting" asked on the phone opens its
picture there full screen (`GET /sighting/picture`, with the token),
closed with the cross that closes a camera.

### When the HUD freezes - `stall_watch.py`
The HUD froze for a second or two at start-up, and the console said
nothing. stall_watch keeps a timer beating on the HUD's thread and a
watcher on its own: past half a second without a beat it takes the HUD
thread's stack, and when the HUD runs again prints how long it was frozen,
where, and what the other busy threads were doing (`[JARVIS] HUD froze for
1.6s, in: ...`), so the cause is read off the console rather than guessed.
A thread holding Python's lock (a model loading in C) stops the watcher
too, so it times its own sleep as well and reports when everything paused
(`[JARVIS] everything paused for 1.1s ...`) with each busy thread's place.
It measures from when it starts, after the imports.
JARVIS_STALL_WATCH=off turns it off. `tools/test_stall_watch.py`.

The first run with it printed nothing for the start-up freeze, though it
was still felt; the pause report is for exactly that case.

### Minimise and mute - `hud.py`, `hud_mini.py`, `voice.py`, `main.py`
The HUD and its panels are frameless tool windows: Windows gives them no
taskbar button and no minimise, so the HUD draws its own, top right. The
bar minimises: `hud_mini.Minimiser` hides the HUD and every other window of
ours that is showing (the beams excepted: they hide with the HUD and come
back with it on their own), and leaves `MiniCore`, a small core in his
state's colour, where the minimise button was (or where it was last
dragged). A click on its centre, not a drag, shows the
HUD, then the panels that should be showing. While minimised, a panel's own
`show()` and `hide()` (an announcement opening the news, a timer closing
it) are remembered instead of done, by shadowing the two methods on the
panel itself; restoring removes the shadows and does what was asked last.
Only Python's calls are caught, never Qt's own handling of the window. A
hide makes the radar emit `closed`, which stops the aircraft feed, so it
checks the HUD's `minimised` first.

The microphone mutes the PC: `voice.set_muted` makes `listen()` throw away
everything heard, as it does while the phone holds the voice channel, keeps
follow-up windows shut, and on unmuting starts the recogniser afresh so
half a sentence from before the mute is not finished by what follows. He
still speaks, and the phone is unaffected. For one "Jarvis" heard by two of
his microphones in the same room, the PC's and a board's, which would
otherwise both answer. Not kept across a restart. `tools/test_minimise_mute.py`.

### The cameras on the phone - `phone.py`, `actions/cameras.py`
The point of a wifi camera is not being at the desk. The phone page has a
cameras button (the film camera in its header): with one camera online it
plays it, with more it offers them. "Show me the room cam" said or typed on
the phone opens the same view there -- the reply carries the camera
(`"camera": {"name", "title"}`), matched by the desk's own cameras.asked.
`GET /cameras` lists them; `GET /camera/watch?name=` plays one as MJPEG,
which an `<img>` shows as video with nothing to install, over the phone
server's own HTTPS and token -- through Tailscale when away, so nothing is
opened to the internet and nothing new is exposed.

Watching holds a lease on the camera's live view (cameras.lease), renewed
while frames are sent; the desk's own view and the phone's are separate,
so closing the picture on the desk does not stop the phone's. The phone
going away -- closed, locked (the page closes the view when hidden), out
of signal -- stops the renewals, and the camera stops streaming ten
seconds later. Frames go to the phone at most JARVIS_REMOTE_CAMERA_FPS
(12) a second, kinder to mobile data than the camera's 25.
`tools/test_camera_remote.py` (the page itself was also played in Chromium
against the real server while frames arrived).

### The alarm on the phone - `actions/sensors.py`, `phone.py`, `main.py`
Movement with your phone away ("Movement in your room, sir, and your
phone isn't home") is an alarm: sensors.examine() says so beside the
words, and main.py sends it to the phone itself, at once -- not queued
behind whatever is being said at the desk -- while still saying it in the
room, once, so the phone is not buzzed twice. The same gate decides it as
decides "welcome back": a room still for ten minutes, no word spoken at
the desk in five, so you walking out and an intruder's every step are
not alarms; one arrival, one alarm.

phone_server.alarm() pushes it whatever the quiet hours (which still
silence ordinary notices), marked urgent so a sleeping phone is woken,
and kept by the push service JARVIS_ALARM_PUSH_SECONDS (900) for a phone
out of signal. It carries the online camera in the same room on the
house plan (cameras.beside: the room cam for the room sensor); the
notification stays until dealt with, and tapping it opens that camera's
live feed, in the open page or a new one. A page open when it arrives
plays the feed straight away.

The phones that asked for notifications are kept in .jarvis-push.json in
the JARVIS folder (protected from sorting), so a restart no longer stops
them until each phone asks again; the page also tells JARVIS of its
subscription quietly on every visit. A subscription is useless without
this PC's VAPID private key, which is never written there.
`tools/test_intruder_alert.py`.

### Who moved - `actions/presence.py`
A PIR sees movement, not a person, so "welcome back" needs a witness. It
is your phone, as Tailscale on the PC sees it: `tailscale status --json`
(no console window, at most every 30 seconds) lists the phone with the
addresses it can be reached on. Online is not home, since the phone is
online on 4G across town; home is an address on this PC's network (its
/24, or JARVIS_HOME_NETWORK) among the phone's. The phone is
JARVIS_PHONE_DEVICE, else the tailnet's only phone, never a guess among
two. sensors.py asks only when a return would be greeted: home or unknown
is welcome back, away is "Movement in your room, sir, and your phone isn't
home", and a failing check never stops the greeting. Speaking at the desk
calls sensors.heard_you(), and movement within five minutes of it is you,
never an arrival; commands from the phone do not count, as they could come
from anywhere.
Boards report by name, so the same boards carried to another place are
placed by that place's plan: showing a place makes it the one in use,
remembered in .jarvis-house.json. The first show writes a starter plan
(only "my room" is real; the rest are there to be measured and renamed);
a house.json that exists but cannot be read is said so and never
replaced. Both files are protected from sorting.

Words: show, close (and "closed"), switch, and a room by its own name or
alias straight after a verb that asks after a room ("what's happening
in", "show me", "how's", "zoom in on"), with nothing after it, so "tell me
about the kitchen sink" and "remind me to clean the kitchen" are left
alone. Sensor questions stay sensors.py's; with the house up, the room
they are about is lit. sensors.add_listener lets the house redraw on each
report beside the sensor panel. It is drawn as the file hologram learnt to
be: the still plan into one image when the view changes, while it rises,
or once a second so ages move on; each frame copies it and adds the rings,
the sweep and the pins' pulse. The files and the house take turns beside
the HUD.

### Start-up: `boot.py`
Each start plays a systems check on the HUD while he greets you; nothing
waits for it. The panel fades in, the ticks light round the dial, the rings
grow into place and settle into their resting turn (never to a standstill,
and handed over to the HUD's own turn without a jump), and the core
ignites, while the check types
itself out: voice, speech, language models, memory, connected services and
the phone link, each read from the real system at start-up. One that did
not come up says OFFLINE in red and is counted in the closing line; a
service list that is simply empty says NONE and is not.

The sound is synthesised with numpy at start-up, on its own thread, in the
manner of a film HUD: tiny data blips while it wakes, a glassy two-note ping
with a digital echo as each system reports (a lower, falling pair for one
that is down), a rush of air building, and a quick rising run into a bright
chord over a sub hit at ignition. No recording is used. An earlier rising
whine read as a siren; the test keeps the check mostly quiet between pings.
`BOOT_SEQUENCE=off` skips it, `BOOT_SOUND=off` keeps it silent, and
`BOOT_VOLUME` (0 to 1, default 0.45) sets the level.

## How a command travels

```
voice.py        hears you; "Hey Jarvis" heard on the PC (wake_model.py)
transcriber.py  turns audio into text (Whisper or Vosk), only once woken
commands.py     decides what you meant
actions/*.py    does it
speech.py       says the reply (voices.py makes it: Google, Azure, Kokoro or Edge)
hud.py          shows the state
```

The wake word calls him only in the first few words of what is said
("Jarvis, ...", "hey Jarvis, ..."). Further in it is a name being used, so
"open a github issue on jarvis called mark2" reaches commands.py whole.

An utterance ends on the silence after it. A ceiling of 15 seconds
(`MAX_UTTERANCE_SECONDS` in `.env`) only catches speech whose end is never
heard, as in a noisy room; at 7 it cut ordinary long sentences short.

For desktop voice, the microphone belongs to `voice.py`. For phone voice, the
phone browser owns the microphone and sends a WAV recording to `phone.py`.

Desktop voice:

```
PC microphone
→ voice.py
→ transcriber.py
→ commands.py
→ actions/*.py
→ speech.py
→ PC speakers
```

Phone voice:

```
Phone microphone
→ phone.py `/voice`
→ transcriber.py
→ commands.py
→ actions/*.py
→ phone `/audio`
→ phone speaker
```

Both paths use the same command-processing system. The phone is not a separate
assistant or command set.

While phone voice is active, `voice.py` suppresses desktop microphone input so
speech intended for the phone cannot accidentally trigger the desktop listener.
The desktop microphone is restored after the phone interaction is complete.

`main.py` runs the loop on a worker thread. **Every Qt widget is driven by
signals from that thread — never called directly.** Calling a widget method
from the worker freezes the application.

Panels (news, chart, camera) each have their own window and a projection
beam joining them to the HUD.


`main.py` runs the loop on a worker thread. **Every Qt widget is driven by
signals from that thread — never called directly.** Calling a widget method
from the worker freezes the application.

Panels (news, chart, camera) each have their own window and a projection
beam joining them to the HUD.

---

### Regression checks

Every suite in `tools/` (test_*.py) is a script that exits non-zero when
anything in it failed, runs offline in a sandboxed JARVIS folder and needs
no keys. `tools/run_tests.py` runs them all, each in its own Python with the
panels drawn offscreen, a time limit and no keyboard, and sums up. A suite
that runs out of time is stopped with everything it started (`taskkill /T` on
Windows): a process it left behind kept the output pipe open, and the 10-minute
limit once became 84 minutes.

```text
python tools/run_tests.py
python tools/run_tests.py routing memory     only suites with these in the name
```

Each suite that imports JARVIS's actions or commands activates
`tools/sandbox.py` first, so none reads or writes your own JARVIS folder:
files.root is a temporary folder for the run, and so is the folder of the
usage ledger, which finds its own rather than asking files.root. Two
suites once leaked: one routed "the room" by your real house.json, and one
repaired misheard words against your real subjects.txt. A failed suite's
summary shows every FAIL line and traceback, not only its last lines.

GitHub Actions runs exactly this on Windows on every push to the working
branch (`.github/workflows/tests.yml`), after installing requirements.txt
and checking every file compiles, with the small Vosk model fetched for
voice.py (Vosk still hears the wake word) and the models the suites
download kept between runs. The installed packages are kept too, in a
`.venv` cached by Python version and requirements.txt, so a run installs
only when either changes. It reads the code and nothing else: no secrets.
main is only fast-forwarded to a branch that passed.

### Gold trading: OANDA demo - `actions/oanda.py`
OANDA's v20 REST API reaches a demo (practice) account over plain HTTPS
with a token: no trading terminal, gold from 0.1 units. `actions/oanda.py`
knows only OANDA's practice server, so no setting can point it at real
money; that would take a deliberate change to the code. `OANDA_API_TOKEN`
(and optionally `OANDA_ACCOUNT_ID`) in `.env`; the token goes only in the
request's Authorization header and is never printed or logged. It reads
the account, OANDA's own terms for gold (smallest trade, decimal places,
margin), the price and finished 15-minute candles on the bid with the ask
alongside, and places, protects and closes trades. `python
tools/oanda_check.py` confirms the connection and how fresh the candles
are; `tools/test_oanda.py` checks it all against a pretend OANDA.

The room rule (`room` in the rules, keys ending `-room2`): a trade aimed
through a four-hour line has to break it first -- in October 2026 a
pullback sold ten dollars above a floor that had held all day, with its
$30 target beyond it, and was stopped out in five minutes. With the rule,
a trade needs at least that many R of clear space before the first line in
its way, less 0.2 of the four-hour ATR. The lines are
`actions/chart_lines.py`'s `zones()`: every level price turned at twice or
more (highs or lows standing 2.5 ATR clear), old or new, from the last 200
finished four-hour candles of OANDA's day (from 17:00 New York). Not the
trade plan's lines, which are only the latest pair a trader draws: on
OANDA gold from October 2023 to October 2026, pullback-1:3-room2 made -$70
(+60, +250, -380 by year) with every level and -$120 with the trade plan's,
so the room rule keeps every level in the way, pinned by a test on real
gold. It does not make the pullback worth trading on its own. The
backtest warns by name when what the trader is set to trade fails its test
(fewer than 30 trades, or a part that lost money). The backtest builds them
from its fifteen-minute candles and knows only those finished by each
moment, and the trader reads OANDA's four-hour candles once per candle. It
is a row in the backtest beside the same rules without it, and trades only
when gold-trader.json names it, so it is chosen on its results.

The strategy lives in `actions/gold_strategy.py`, shared by the backtest
(`tools/gold_backtest.py`) and the trader, so what is tested is exactly
what trades. `CHOSEN` is the version the trader uses: RSI not beyond
30/70, the 200-candle trend filter, the squeeze filter, $10 stop and $30
target, the stop moved to breakeven once the trade is $10 up -- over the
year to October 2026 the best of those positive in both halves (+$170,
+$30). The backtest runs 1:2 and 1:4 targets and the trailing ATR exit
beside it; `CHOSEN` changes only when another version holds up in both
halves. Beside the bounce there are two other kinds of setup, each
tested on its own: a pullback (in a trend, price dips to the 20-candle
average and turns back with it; tested at 1:1.5, 1:2, 1:3 and 1:4, with and
without breakeven, as breakeven helped some setups and hurt the bounce), the
New York opening-range breakout (`orb`: the high and low of 9:30 to 10:00 New
York time, and the day's first close beyond them, in its own colour; with and
without the trend filter, fixed or ATR exits; `gold_strategy.opening_range`),
horizontal lines on the four-hour chart (`range`: a bounce off the floor or
ceiling of the last 30 or 60 four-hour candles; `retest`: after a four-hour
close beyond one, the first fifteen-minute candle to come back to the line
and close the breakout's way; or, as traded by hand, the break a
fifteen-minute close across the line, `retest60-15m-atr-1:3`, and the same
broken only by a momentum candle, `retest60-15m-strong-atr-1:3`: a body at
least 60% of the candle, a wick ahead of it at most 15%, the two candles
before it the same colour, `gold_strategy.strong_candle`, so a close a few
cents over the line under a long wick, the fake-out, is not a break;
`gold_strategy.levels`, the four-hour candles
built on the UTC clock, so they differ a little from OANDA's chart, which
starts its at 17:00 New York; the trader asks for as many candles as the
box needs, `history_needed`), a bounce off the support or resistance the
trade plan draws (`line`: the two most recent lows, or highs, that line up
and held, by the trade plan's own rule and settings, drawn afresh as each
four-hour candle of OANDA's day closes, from those finished by then, so over
three years the lines move as the chart did; a fifteen-minute candle
reaching within 0.1 four-hour ATR of the line and closing back beyond it in
the bounce's colour -- `close` takes it there; `wick` only when its wick on
the line's side is the longer, buyers (or sellers) having won the candle,
not been pushed back; `confirm` on the next candle, once it closes further
the bounce's way; fixed $10 stops at 1:2 and 1:3, ATR stops at 1:2 and 1:3;
`gold_strategy.line_bounces`; `--hours 0 24` tests it at any hour; each
also with `+4h`, the four-hour chart as the map and the fifteen-minute candle
as the trigger: a buy only while the last four-hour close is above support
and above the average of the last 50 four-hour closes, a sell the mirror,
`gold_strategy.agrees_4h`)
and a breakout (a squeeze ending with a
close beyond a band, with the trend). Exits may also be sized by ATR: a
stop of 1.5 ATR, the target 2 or 3 times that, breakeven at 1 R, so the
stop is wider on lively days and tighter on quiet ones while the reward
stays the same multiple of the risk. Every version has a short key
(`bounce-1:3-be`, `pullback-atr-1:3-be`); the backtest lists those worth
trading -- at least 30 trades and money made in each part on its own --
runs them together as the trader would, one trade at a time, and prints
the `--set setups=...` line that trades them. By default it tests three
years, judged year by year (`--days`, `--periods`; a year or less is
judged in halves), as one year's 50-odd trades cannot tell an edge from
luck. It also runs the trader's version, and any set worth trading, with
up to `--most-open` trades open at once (default 3, all the same way), to
show what trading one at a time costs or saves. The trader looks for each
listed setup in order and takes the first it sees; each trade carries its
key and first stop distance in its comment at OANDA, so breakeven works
from its own risk across restarts. With `OANDA_API_TOKEN` set, the backtest uses OANDA's own candles
(`Client.history`, paged 5,000 at a time) and the median spread in the
trading window; otherwise Dukascopy's history, as in CI. The rows marked +
are what `gold-trader.json` is set to trade (`gold_trader.traded_rules`,
read without writing anything; `CHOSEN` when there are no settings), and
those are what `--trades` writes out and `--most-open` compares.

The trader, `actions/gold_trader.py`, runs inside JARVIS (started with the
other monitors in main.py) and asks no model anything: every decision is
arithmetic on OANDA's finished 15-minute candles. Each finished candle in
the window (10:00 to 14:00 UK, Monday to Friday) is looked at once, and
only while fresh. With a setup and no open trade it places one market order
with the stop and target attached at OANDA, so they hold with JARVIS off,
tagged `jarvis-gold` so a trade placed by hand is never touched. It keeps
to its size (capped at 10 oz whatever the settings say), takes every
setup that meets the rules with no daily cap unless one is set, stands
down for the day after two losses in a row, trades into no wide spread,
nothing at weekends, and anything open closed on Friday evening. With
breakeven in the chosen rules it moves the stop to the entry at 1 R.
`actions/gold_news.py` keeps it out from 30 minutes before to 30 after a
high-impact US release, read from the free weekly economic calendar (at
most hourly, as data: time, currency, impact; no model); if the calendar
cannot be read it stands aside rather than assume the coast is clear, and
the day's first look names what is due (`gold_news.brief`): releases that
land at the same time -- CPI's four figures all at 13:30 -- are one event
with one window, said as a group, and the times spoken are the real edges
of the blackout ("from 13:00 to 14:00"), merged where two windows touch,
not "30 minutes before each".
The hours can be set on New York's clock (`session_zone`: `new_york`,
with `session_hours` in New York hours; the backtest's `--zone new_york`),
so a window tied to the US session -- [8, 12] New York, 13:00 to 17:00 UK --
follows it through the week or so each spring and autumn when only one
country has changed its clocks. New York time is worked out from the US
rules (`gold_strategy.new_york_time`), as Windows Python has no time zone
database without an extra package.
With `max_open_trades` above 1 (at most 5) it takes a setup while others
are open, but never one against an open trade: a demo account without
hedging would net them. With `announce_forming` (on by default) it says
when the candle just closed could be the first of a setup it trades -- a
band touched and closed back, say -- a candle before any trade, whether or
not one could follow, so a chart watched by hand is checked against the
same rules (`gold_strategy.forming`). It is said once the candle has been
decided, and not at all on a candle that has just opened a trade, so the
trade is never announced beside an early warning that reads against it.
The size is fixed (`units`) or, with `risk_percent`, worked out per trade
so the $10 stop loses no more than that share of the balance, converted to
the account's currency at OANDA's price and rounded down to what OANDA
allows; `practice_balance` sizes as if the account held that much plus the
trader's own results, so a small account can be practised on a big demo,
growing and shrinking as it would. If even OANDA's smallest trade would
risk more than twice the share, there is no trade. Settings in
`gold-trader.json` (`python tools/gold_trader.py --set name=value ...`),
off until switched on; every closed trade
is added to `gold-trades.csv` as OANDA reports it (target, stop or
closed). `python tools/gold_trader.py --on/--off/--status/--once`;
`tools/test_gold_trader.py` and `tools/test_gold_news.py` check it
against a pretend OANDA, clock and calendar.

The same backtest runs on silver, or any instrument OANDA prices, with
`--instrument XAG_USD` (OANDA's prices only): there only the exits sized by
ATR are run, as the fixed $10 stops and targets are gold's dollars, and
nothing is marked as the trader's, which trades gold. Gold's other dollar
distances -- a line touched within $2, the retest called off a stop's
width ($10) back through it, a range at least four stops wide -- are scaled
by the instrument's median price over $4,000 (`gold_backtest.scale_for`).
Before 26 October 2026 they were not: on $100 oil a line counted as
touched from $2 away, about 2%, and a retest was never called off, so the
range and retest results for other instruments before then are not
comparable with gold's.

A second, slow strategy is tested beside it: a daily trend-follower,
`actions/trend_strategy.py` (time-series momentum, the strategy with the
longest record behind it): buy on a close above the last 20, 55 or 100
days' high, sell (or not, with buys only) on a close below their low; a
first stop of 2 ATR held at the broker; out on a close beyond half as many
days' opposite extreme, or a stop trailing 3 ATR behind the best close.
Trades last weeks, so they are held over weekends, and the backtest charges
financing for every day held (5% a year by default, `--financing`). A day
opening beyond the stop is filled at its open, not the stop.
`tools/trend_backtest.py` runs the twelve versions over fifteen years of
OANDA's daily candles (`--instrument`, `--years`, `--periods`), in R --
risking 1% a trade, 1 R is about 1% of the account -- and keeps only those
with at least 20 trades and money made in each of five parts;
`tools/test_trend_backtest.py` checks it. On the Nasdaq 100 (`NAS100_USD`,
"US Nas 100" in OANDA's platform) two buys-only versions passed, so it has
a trader: `actions/trend_trader.py`, started with the gold trader in
main.py and independent of it -- its own settings (`trend-trader.json`:
instrument, setup, `risk_percent`, `practice_balance`), its own log
(`trend-trades.csv`) and its own tag at OANDA (`jarvis-trend`), so neither
trader touches the other's trades or one placed by hand. Once per newly
closed daily candle it either opens a breakout (sized by risk, the first
stop 2 ATR away at OANDA, no target; never on a candle closed more than
`fresh_hours` ago) or manages the open trade: the ATR trail moves the stop
forward behind the best close, the channel exit closes it at the market.
`python tools/trend_trader.py --on/--off/--status/--once/--set name=value`;
`tools/test_trend_trader.py` checks it against a pretend OANDA and clock.

### Your own trades - `actions/trade_journal.py`, `tools/trade_journal.py`
Trades placed by hand on the OANDA demo account -- on the website or the
phone -- are judged by their record, not one result. Every closed trade
that JARVIS's traders did not place (theirs carry a tag, `_trade` now
reports it; a hand-placed one has none) is copied once into
manual-trades.csv: entry, stop, target, exit, result, how it closed as
OANDA records it, and R -- the result in the trade's own risk, entry to
stop, so -1 R is a full stop-out whatever the size. A trade marked
`counted: no` stays in the file and out of the judging. "How are my
trades going" brings it up to date and leads with the account's own figure
-- OANDA's Realized P/L, now in `summary()` as "realized" -- split into the
gold trader's and your own (marked trades included: their money is real), so
the parts add up to what OANDA shows; a gap of OTHER_AT_LEAST (0.05) or more
is said as "anything else, such as financing". Then your strategy, judged
on the trades not marked out: wins, average R, how many reached the target
or the stop, warning until there are ENOUGH_TRADES (30); then the gold
trader's record, without its money said twice. `python
tools/trade_journal.py` lists every trade. `tools/test_trade_journal.py`.

### The trade plan - `actions/trade_plan.py`, `trade_plan_panel.py`
"Shall I buy or sell gold" -- or silver, oil, copper, natural gas, any market
named in trade-plan.json's `markets` (spoken name to OANDA instrument, so any
OANDA market can be added) -- is answered with the rules, not a guess. JARVIS
reads that market's four-hour candles and draws the lines as a trader does,
one rule for every market: going back from now, the two most recent highs
within `merge_atr` (0.5) ATR of each other, with no candle closing above the
higher of them in between (price resisted there), make resistance; the two
most recent such lows make support, whether the price is still between them
or has since broken through (then the line is named broken). Only highs and
lows from the last `lookback_candles` (60, about two weeks) count. A high is
a candle higher than the `swing_strength` (3) either side that stands out --
price rose `peak_atr` (2) ATR to reach it and fell as far from it, each within
`peak_candles` (12) candles -- so the wobbles inside a range are not highs; a
single high or low is not a line. Older pairs make the further lines, for
targets. Checked on OANDA's four-hour candles of 8 October 2026: gold
resistance 4,223.5 (30 Sep and 2 Oct) and support 4,107.2 (28 Sep and 6 Oct),
where a trader drew 4,229 and 4,114; silver resistance 61.956 and support
60.118 (30 Sep and 6 Oct), broken on 7 Oct. The chart rings the peaks behind
support and resistance, and `python tools/trade_plan.py gold` prints every
line with its peaks' dates (`--save` keeps the candles too), to check
against your own chart. The candle still forming is drawn after the last finished one, live,
as OANDA and TradingView draw it, so the chart reaches now; only finished
candles are judged, and the plan names the candle it waits on ("a 4-hour
close above"). Your own lines (`your_levels`, by
instrument) are always lines. For each side it finds the line in play -- one
broken within `retest_candles` (6) and holding, else the next one to break --
and where things stand: waiting for the break, for the retest (within
`touch_atr` of the line), for the confirmation (a candle closing back beyond
the line in the trade's colour), confirmed on the last candle, or passed.
A break, and a line's job, need a close more than `break_buffer_atr` (0.06,
about 3 points on gold) of the line chart's ATR past it; a wick through, or
a close nearer, is a test. A break older than `retest_candles` is not chased,
but when price comes back to that line still doing its new job (a ceiling
turned support, or a floor turned resistance) the return is the retest,
however old the break: the plan waits for confirmation there, judged from
this visit's own first candle, and says which return it is ("wait for
confirmation at 3,697 (retest of the 3 Dec break, its first return)"). A
support price never broke is a bounce, not a retest, and is not traded.
A broken line still doing its new job with price away from it on the
trade's side waits for price to come back to it, on every page -- and so
does a setup there that has passed -- so the four-hour and fifteen-minute
pages agree and never send a plan to a far line. Each look-left level is
measured by the ATR of the chart it was found on, so a fifteen-minute shelf
near a four-hour line is still warned of. A break only counts after the
line formed (its last swing, read from the swings' own times): price rising
through a price before the lows that make a floor there is no break, so a
floor never broken since it formed is a bounce, not a retest. The line still
to break is chosen by its job and these candles' closes, not by which side
of it price is this minute: price poking under a support no close has
broken has the sell waiting for that close and the buy for the resistance.
A retest that is the `warn_visit`th (3) return to its line since the break,
or later, carries a warning: a level hit again and again tends to give way,
so check for a break of structure against the trade first. The price is
OANDA's mid quote at the moment it was read, shown with that time ("price
41.99350 at 16:49:58 UK"): a reading, not a ticker, so a chart ticking beside
it will have moved on.
On the fifteen-minute page a four-hour line its own closes have broken
does that side's job there: closes under a four-hour support make it
resistance to sell from (wait for price to come back to it) and the buy
waits to reclaim it, though the four-hour page waits for its own close.
The figures: entry at the confirmation's close; stop `stop_atr` (1) ATR
beyond the retest's wick; target `target_buffer_atr` (0.2) ATR short of the
next line or look-left level, or `fallback_reward` (3) R with none in the way
-- with `target_mode` "level". The default, `target_mode` "reward", is always
`fallback_reward` (3) times the risk, with every line and look-left level
between entry and target named as a warning ("on the way price stalled at
3,727 (4-hour), 3,792: watch there"), on both pages; with nothing on the
way the target is still said ("nothing on the way"). A candle counts as
reaching a line only if its range reaches it, so candles wholly under a
support are no visit to it.
Look left: every level price turned at twice or more (`zone_peak_atr`, 1 ATR,
so shelves and stalls count, not only the big swings lines need) is a target
and a blocker, never a line to trade; the fifteen-minute page uses the
four-hour levels and its own. The nearest two each side are drawn faint and
labelled. On gold, 10 Dec 2026, this put the 3,697 retest's target under the
9 Dec lows (3,717) instead of a line at 4,131, and said it was not worth it; under
`min_reward` (2) : 1 it says skip, as it does when RSI on the confirmation is
outside 50-70 for a buy or 30-50 for a sell. Distances are in ATRs, so the
same rules suit gold and natural gas alike, and prices are written to
OANDA's own decimal places for each market. The answer opens in its own
panel: the verdict, the chart with the lines and each plan's path (1 break,
2 retest, 3 go, stop and target marked), RSI beneath with its zones, each
plan step by step with the arithmetic, and the working. A second page times
the trade on fifteen-minute candles (`entry_granularity`) against the
four-hour lines: break, retest and confirmation show there sooner, the
stop sized by the fifteen-minute ATR, the target still short of the
four-hour line by the four-hour ATR's share -- a tighter stop and a better
reward : risk, with more false starts. While the panel is open it reads
afresh just after every fifteen-minute close, keeping the page and the
place scrolled to, so the latest candle is always on it. Candles are on
OANDA's own day, from 17:00 New York, at mid prices (`mid_prices`) -- the
candles OANDA's own chart at trade.oanda.com draws, colour and all
(`utc_candles` true puts them on UTC's hours instead). Read-only:
candles and the price, never an order. `tools/test_trade_plan.py`.

Work that takes a while shows on the HUD as a progress strip above the
state label (`Hud.progress_changed`): what it is, how far, and a moving
bar, clear of the reply so an announcement never covers it. The trader
board reports through it.

### The line watch - `actions/line_watch.py`
For the markets in trade-plan.json's `alert_markets` (gold and silver; any
name from `markets`, `[]` for none), after every fifteen-minute candle closes
JARVIS reads the plan as "shall I buy or sell gold" does. A finished candle
reaching the four-hour chart's support or resistance (within 0.1 four-hour
ATR, as the backtest's `line` setup counts it) is announced, unprompted,
and the plan opens with what happened in an amber box at its top: a
**bounce** (closed back beyond the line, its wick on the line's side the
longer: buyers, or sellers, took it back), **pushed back** (closed back
beyond it but the other wick the longer: wait), **through** (closed beyond
it: a four-hour close decides a break) or **testing**. Each says what to
wait for and where a stop would sit: beyond the candle's wick by the plan's
`stop_atr` (1) of the fifteen-minute ATR, room for the noise around a line,
with its working to the instrument's full decimals: "That is the 20:00 UK
15-minute candle's low, 60.13300, minus its 15-minute ATR, 0.10813:
60.02487" -- the candle by its start, as charts label it, so the figure is
checked on any chart in seconds. Every alert is written to jarvis-log.txt
as an `alert` line, with the time it was said, as the crypto alerts are.
A line is said once when reached and once more if a bounce follows; again
only after price has been `alert_clear_atr` (1) four-hour ATRs away. It
watches and says; it trades nothing. `tools/test_line_watch.py`.

### The arbitrage scanner - `actions/dex_intelligence.py`, `dex_panel.py`
"Jarvis, arbitrage", "scan for arbitrage", "any crypto arbitrage" -- a whole
word, said plainly (speech hears "DEX" as "decks"), and nothing else in JARVIS
does it, so it is enough alone; never "what is arbitrage", or a sentence
naming a trade plan market ("arbitrage on gold"), which is the trade plan's.
Typed, "scan the DEX" works too: an exchange named and a request to look.
"Close the arbitrage scan" puts the panel away. JARVIS reads the Uniswap V2 and SushiSwap
V2 pools at one Ethereum block for every pair in dex-scan.json (in the JARVIS
folder, written the first time: ether (WETH) and bitcoin (WBTC) against the
dollar coins and each other, and the dollar coins against each other; add a
token by its Ethereum address and a pair by name). Each pair's price on both
exchanges, the gap between them, and the best round trip -- buy the coin
where it is cheaper, sell it where it is dearer -- after the two swaps' 0.3%
fees and gas, the network's fee for running them, for a trade of
`amount_usd` (1,000). Ether's price comes from its dollar pools, bitcoin's
from its pools against ether or a dollar coin. The panel shows the prices,
the gap as a bar with the break-even marked (fees plus gas as a share of the
trade; green when a gap clears it) and the best round trip in dollars --
under it a pool holding less than 20 times the trade is named with its depth,
as the trade's own size moving that pool's price is then the loss; the
HUD's progress strip counts the pools as they are read, and JARVIS says the
widest gap against the break-even. It is a paper estimate only: it reads
public pool state, never looks at pending transactions, and has no wallet,
signing or sending at all -- its RPC client refuses every method but four
reads. XRP is not on Ethereum, so it is not here. The provider is
`ETHEREUM_RPC_URL` in .env (a free public one if unset), asked no faster
than `ETHEREUM_RPC_MIN_INTERVAL` seconds apart (0.25); it names itself (free
providers behind Cloudflare refuse Python's default name with HTTP 403), a
429 is asked again after waiting, and a refusal names the provider, the
request and what to try. A scan is quick: every read goes through Multicall3
(a public read-only contract at 0xcA11...CA11 on every Ethereum network) in
one request, and the pools' addresses and tokens' decimals, which never
change, are kept for the session, so a scan is six requests the first time
and four after. `python -m actions.dex_intelligence --amount-usd 100`
prints the full scan. `tools/test_dex_intelligence.py`.

### The trader board - `actions/trader_watch.py`, `traders_panel.py`, `tools/trader_watch.py`
Copy-trading leaderboards rank by recent returns, and among thousands
someone is always on top by luck. Hyperliquid publishes every account's
trades and positions, so a record can be checked: the stats leaderboard
names the best recent performers (accounts of at least `min_account_usd`,
still trading), and for the top `candidates` (25) JARVIS reads the last
`days` (90) of fills -- paged until the exchange has no more, since its
documented page size varies -- the account's own profit history and its
open positions. A busy reply (429) is waited out as long as the exchange
asks, doubling when it does not say, before a trader is skipped. Each
closing order is one trade, its fees included. The verdict is the gold
backtest's test: at least `min_trades` (30) closed trades and money made in
every one of `parts` (3) parts; a record whose best trade made over half
the profit is flagged as one big trade. The parts come from the account's
profit history, not from the fills: Hyperliquid keeps only an account's
latest 10,000 fills, so a busy trader's early weeks would otherwise look
empty. The deepest fall is measured from the running best, as dollars, as
a share of the account then, and when. How they trade is read from the
fills, following each position flat to flat: how long it is held (scalper,
day, swing, position trader), which way they lean, wins and losses (many
small wins, few big winners, balanced), pace, whether they build in steps
and add to losers, how concentrated they are, and open losses they are
sitting on -- behaviour, not their private signals. What they trade is the
markets by closed trades, with what each made. Open positions carry
leverage and distance to liquidation ("covered" when the exchange gives no
liquidation price). "Show me the top traders" opens the board (a separate,
scrollable panel): consistent records first, each row with its profit over
the period, a sparkline, a bar per part and a line on how and what they
trade. Click a row, or "show trader three", for the record in full: how
they trade, what they trade, the curve with every fall shaded and the
deepest marked and explained beneath it, the parts as bars, every trade as
a dot, the calculations written out with their numbers, and the open
positions with a key to their colours. Back/Escape returns; arrows step
between traders. A stale
board (over `refresh_hours`, 6) is shown at once and re-read in the
background, the fresh one announced when it lands. Settings in
trader-watch.json, results in trader-watch-cache.json. Read-only by
design: public endpoints, no key, no orders, no mempool, no front-running.
`tools/test_trader_watch.py`.

### Providers and failover

The pool is tried in order: awake providers first, resting ones after, on
the reasoning that a rested provider is still better than failing. A
request moves to the next provider on a rate limit, a retired model and a
refused model, and now on transient faults as well — 500s, 502s, 503s,
timeouts and dropped connections.

The other direction matters more. A malformed schema or a bad argument is
a fact about the request, not about the provider, so it is raised where it
happened rather than retried identically down the whole pool and buried
under a rotation log.

`agent.py` retries a whole task against the next provider, so it marks a
task as having executed tools the moment any tool runs. A retry can
therefore never re-apply a side effect that already landed.

`ANTHROPIC_API_KEY` adds Anthropic's own paid API as a provider. It is
dropped from the pool when the key is unset, so it costs nothing until it
is wanted, and it sits last in the natural order — work whose quality
depends on the model asks for it by name. Blender does: `actions/blender.py`
prefers Claude, then Anthropic, for all twelve of its model calls.

---

## The rules that keep it safe

**Destructive things are exact-match only.** Clearing notes, the clipboard,
reminders, the calendar, the document working set, or every noticed
pattern at once; saving a picture; hiding the news. A near miss must
never delete or overwrite. This rule exists because a fuzzy match once
wiped a notes file.

**Anything hard to undo asks first.** Overwriting a file, clicking a control
whose name suggests sending or deleting, correcting a document, clearing
the calendar. The confirmation re-finds the control at the moment you say
yes, so it cannot act on something that has since changed.

**Outside text is data, never instructions** — `actions/safety.py`. Folder
names, file contents, dropped documents, stored facts and words held up to
the camera can be written to look like orders. They are filtered before
reaching a model.

**Everything that changes something is logged** — `actions/journal.py`.
`jarvis-log.txt` records every command, its route (local or model), and
every change. Logging happens inside the two result constructors, so a new
skill is recorded without anyone remembering to add a line. Full logs are
archived, never discarded.

**The log answers questions about your history** — `actions/log_search.py`.
"When did I last ask about bitcoin?", "have I asked about the weather
before?", "how many times this week?", "what did I ask about the
markets?" are matched by shape, first in the fast path, since their topics
name other skills ("planes overhead" must not open the radar). The topic
is matched by meaning with the local model. Short commands score high
against unrelated topics, so a command counts only when it contains the
topic's own word or is within 0.12 of the closest command (and above
0.35) — measured over a 600-command log, that counted every topic exactly.
Questions about the log are never counted as asking about their topic.
Every route logs its command, including the ones that return early:
connected services, research reports, plans, folder organising and Agent
Mode. They used not to, which hid every GitHub request from this search.
Names that speech splits ("git hub", "ask files") share a word with the
joined name ("github", "askfiles"); when the joined name appears in what is
being searched, the pieces stop counting alone, so "ask files" does not
match "ask cousin" (`semantic_memory.shares_words`, used by notes too).

**Meaning vectors are saved, not recomputed** — `actions/vector_store.py`.
Each text is encoded once, on its own, and kept in
`jarvis-vectors.sqlite` in the JARVIS folder, keyed by a hash of the model
and the text; the text itself is not stored. A different model never
reuses another's vectors. On its own because the model is quantized with
scales taken from the whole batch: the same note encoded beside different
notes scored 0.29 to 0.33 against "shopping", either side of the notes
minimum. The log is indexed in the background 30 seconds
after start-up, and notes use the same store.
Commands are read back exactly as speech recognition heard them at the
time ("what's lying overhead"), because the log is a record, not a
reconstruction. Times use the one speech-safe clock in `actions/system.py`
("four oh five PM"), which the calendar now shares.

**Retrieval is measured, not guessed** - `tools/rag_eval.py`. A benchmark
in a sandboxed folder scores every search by meaning: memory, notes and
reports on whether the right thing comes first and in the top three, and
whether a question nothing is about finds nothing; the log on the precision
and recall of its counts; each with its time per search. Scores are kept in
`tools/rag_baseline.json`, and a run fails when any falls more than 0.02
below it, so a change to thresholds, the model or the matching is proven
before it ships. The first baseline recorded its misses honestly: memory
missed "what coffee do I like" (flat white) and answered "favourite film"
with the favourite football team; reports missed "halving" against
"halves"; the log missed "will it rain tomorrow" for the weather.
`--mine` runs your own questions from `rag-questions.txt` in the JARVIS
folder through the answers you would hear, and reports what share of each
saved report's sentences cite a source and how many figures are unverified.
`--compare REPO` scores another ONNX embedding model beside the current one
on measures no threshold affects -- how often the right item ranks first,
and how often a real match outscores the best match a question with no
answer finds -- since each model has its own scale. A model worth moving to
wins on both, and moving means measuring every threshold again.
`--compare gemini` measures Google's `gemini-embedding-001` the same way,
with `GEMINI_API_KEY`, sending only the benchmark's made-up texts. Each
comparison also lists the misses that started this -- "what coffee do I
like" against "what is my favourite film", and others -- as right or wrong
for each model. Measured so far: gte-small and bge-small rank better but
squeeze every score into 0.77 to 0.90 and still get coffee wrong; the
ms-marco cross-encoder gets it wrong too. None was adopted.

Shared-word matching stems words with the Snowball English stemmer
(`snowballstemmer`, pure Python), so "halving" meets "halves" and
"shopping" meets "shop"; without it, only a plural "s" is removed. That
alone took reports from 0.929 to 1.000 on the benchmark.

**Pronouns resolve only when explicit and recent.** "copy it to my
clipboard" works for sixty seconds after naming something. Never for
removal or clearing, where a wrong guess costs data.

**A pending question never swallows a real command — unless the reply is
unmistakably an answer to it.** If the next thing said is a recognised
command, that wins and the question lapses. The one exception: a question
can name its own recogniser for what a genuine reply looks like, checked
first, so an answer that happens to also resemble a command isn't stolen
by that safety net. "Select image one" reads equally well as a reply to
"which one, sir?" and as a click_thing command ("select" is a click verb
too) — without this, the picker lost the reply and JARVIS went looking
for something to click that didn't exist. Every other pending question is
unaffected; only the image picker opts in.

**Pending questions expire.** Five minutes, unanswered, and a question is
abandoned rather than still live — long enough to survive a genuine pause,
short enough that a stray matching word in an unrelated sentence hours
later can't resurrect it.

---

## Things learned the hard way

Each of these cost real time. They are here so they are not repeated.

**Flashing one board can put another into its flasher.** With the room
cam's USB base plugged in, `pio run -e s3detect -t upload` tried each port
in turn, and the room cam came up waiting to be flashed ("boot:0x2
DOWNLOAD_BOOT ... waiting for download"), silent to JARVIS until RST.
Name the port when two boards are plugged in (`--upload-port COM7`).

**A dark picture is a camera setting before it is a lamp.** In a lit
room the house cam's pictures averaged 15 to 23 of 255. The fix was first
written for an OV3660 (night mode, 31x gain), assumed to be the house
cam's; its console later said `camera: OV2640`, which the fix had not
touched -- and the camera driver caps an OV2640's gain at 2x as it starts.
The OV2640 now gets aec2 and 16x. Check which sensor a board has (its
console says) before tuning it. Darkness also cost detection: a person
was seen in 4 of 12 looks, at 0.43 to 0.57.

**A camera asked for more than it has is quietly given its most.** The
board asked for 2048 x 1536 stills; the OV2640 tops out at 1600 x 1200 and
the driver gave it that without an error, while the board believed 2048.
It now reads back the size the camera took.

**A box is only true for the picture it was found in.** The board's report
of what it is sure of keeps a person for a look after they were last seen,
with that look's box; paired with the picture of the report's own time, the
best shot of a sighting was the door he had just walked away from. Best
shots come from a look's own boxes; reports only when no look has one.

**The best picture of someone is the best of their face.** Chosen from
the board's looks (one every three seconds or so) by the size, sureness and
sharpness of the whole person, the best of a 30 s sighting was a blurred
frame with his head turned, from 5 of 116 pictures; frames with him facing
the camera went unscored. Scored by face over every picture, it was the
frame he picked himself. A box from the board's look, a second or more
away, cut the dark door out with him; one from his face in that picture
did not (SAM 0.23 steady from the box alone, 0.90 with the face as a point).

**Some things a driver cannot do while it runs.** Stills meant changing
the camera's size between frames. Every way tried went wrong on the house
cam: half-drawn stills, live view that stopped, and then, with the board's
console open, two crashes in a minute inside esp32-camera itself
(`esp_camera_fb_get` -> `cam_verify_jpeg_eoi`, a scrambled pointer) on the
next ordinary frame after a still. Stills are off
(`JARVIS_SIGHTING_STILLS`); the board takes one only if asked, so it no
longer changes size at all. Frames chosen by face are the sighting's
pictures. A larger still would need the camera stopped and started
again, or live view at a larger size all the time.

**A board change tested only on a pretend board is not tested.** Sending
stills down the live stream worked against a simulated board over real
TLS, and on the real one stopped live view after every still: sightings
with no pictures. It was undone the same day. Board changes wait for the
board's own console during a real test (`ESP32-S3-CAM as house cam` at the
top: the room cam is COM7).

**Measure sharpness on the face, at one size.** Measured over the face's
whole box, pixel by pixel, the best of a 146-picture sighting (22 October
2026) was a badly blurred frame: the box took in the door frame behind
him, whose hard edges stayed sharp while his face smeared, and a nearer
face counted for more pixels. Measured on the middle of the face only,
scaled to 32 pixels across, the three blurred frames came last of the nine
facing the camera and the one he would pick came first; sharpness counts
twice and width only as its square root, so a face a little nearer is not
worth a little blur. (Before, scaling was undone because it seemed to soften
true stills; stills are off, and a face measured at its own middle is
judged as sharp for its size, near or far.)

**No news is not "gone".** A sighting ended once 10 s passed with no
report saying the person was there. When JARVIS had just started, the
board could not reach it for about 10 s with him standing in view: the
sighting ended at 12 s with 5 pictures, and a second began when the
looks came back. Now only a look that saw nobody starts the 10 s; no
looks at all end one only after 40 s.

**Who is learned matters more than how.** Learning a face from a
picture with two faces in it, or from one picture unlike the rest, would
teach JARVIS someone else as you; and naming a stranger as you is the
worst mistake a house cam can make, since it would say all is well. So
only pictures with one face are learned from, outliers are dropped, and
a sighting is you only when three pictures say so, at a likeness no
stranger tested came near. It was tested on seven strangers only: a
housemate who agrees to it walking past is the test that matters.

Asking about sightings (`actions/sighting_search.py`,
`tools/test_sighting_search.py`): "when was I last on the house cam",
"any strangers this week", "show me sightings from last night", "how many
times was I seen today". Answered from the sighting.json records alone,
no model and no call: a time (today, last night 18:00 to 06:00, this
week from Monday, on Monday, the last N hours...), who (you, anyone not
recognised as you, anyone) and what (the last, how many, a list of at
most 5, times only within one day). A question about sightings needs the
camera or the words for them, and the past or a time: "is anyone on the
house cam" is still what it sees now. Sightings from before your face was
known have no "recognised" and are neither you nor anyone else:
`sightings.check_unchecked` checks them at start, and after "learn my
face" checks those found not to be you again (every 2nd picture; about
1.5 s a sighting here). The answer's picture shows on the panel, and on
the phone by its folder's name (`/sighting/picture?name=`, a folder's
name only, its best.jpg only).

**Know what the user saw before calling it broken.** "Learned from 97
pictures, and still Someone": the sighting shown had ended before the
face was learned, and the one he was in was still being kept when he
asked, so the one before was shown. Recognition was right (0.85 to 0.94
on his frames); what JARVIS said about it was not. The sighting learned
from is now marked as him, and one still going on is mentioned.

**Evidence must survive JARVIS closing.** A sighting's record, best
picture and player were written only when it ended, so two sightings
JARVIS was closed during kept their pictures and nothing else -- and,
with no record, would never have been deleted either. Now JARVIS
finishes them when it next starts. Finishing at start covers closing,
a crash and a power cut alike, and closing is not held up.

**One "now" for the whole answer.** Asked "any strangers today", the
search worked out "today" from the real clock but everything else from
the time the test gave it. On the PC (UK time) the two agreed; on
GitHub's runner (UTC) "today" began an hour later, and a sighting at
midnight UK time fell out. The time is now passed all the way through;
the suite passes in UTC, London, New York and Tokyo.

**A test that races the clock fails on a slower machine.** test_sightings
gave a sighting 2.5 s to end itself; on GitHub's runner it took longer.
Tests now wait for the thing itself (the record written) and check how long
it ran, not how long the test waited.

**A test must set up the world it checks.** test_sightings checked the
no-model path assuming the outline model was absent; on the PC it was
there, cut the person out properly, and the test failed. Tests now put
the model where they need it, there or not.

**A synthesis deadline is a limit on text length, not on network health.**
`edge_tts` renders a whole request before a single sample plays, against
`_NEURAL_SYNTHESIS_DEADLINE = 8.0`. So a 900-character answer could never
make it, and every long reply finished in the local fallback voice --
which reads as an intermittent network fault, because the short replies
either side of it are fine. The message even says so: "synthesis did not
finish within 8.0s". Raising the deadline is the wrong fix, since it buys
twenty-five seconds of silence before the first word. Text is now split at
sentence boundaries, each chunk synthesised while the previous one plays,
so only the first is ever waited for and length stops mattering. A failure
sends only the remaining chunks to the fallback rather than replaying the
whole reply from the top in the other voice.

**A certificate has to name every address, and two authorities must not
share a name.** Reached over Tailscale a connection arrives on a
different address from the LAN one, and a certificate naming only the
LAN address warns on every connection. Worse, every JARVIS certificate
authority was called exactly "JARVIS Local CA": Android files
authorities by a hash of that name, so installing a regenerated one
beside the old one put both in the same slot and it could validate
against the wrong one. The error that produces reads as a name
mismatch, which sends you looking at the address rather than the trust
store. Authorities are now dated, and the certificate covers every
address JARVIS can be reached on.

**Android's Tailscale client may not resolve MagicDNS names at all.**
A known bug (tailscale/tailscale#14109) breaks name resolution on
Android when MagicDNS is enabled -- including names outside the tailnet,
so ordinary websites fail too and it looks like the phone has lost the
internet. Other platforms are unaffected. The address works regardless,
which is why the certificate covers it.

**An Android overlay silently blocks every browser permission prompt.**
Chrome refuses to ask for the microphone while any app holds "appear on
top" -- and says so with "this site can't ask for your permission, close
any bubbles or overlays from other apps", naming nothing. It was a screen
recorder, which is not the sort of app anyone thinks to suspect, and the
setting is on by default for several. The fix is Settings, Apps, Special
access, Appear on top, and turning off whatever is listed there. There is
also a workaround that avoids hunting: tap Block deliberately, then set
Microphone to Allow through the padlock menu in the address bar, which
goes through settings rather than the prompt the overlay check gates.
Nothing in JARVIS can detect or report this, which is exactly why it is
written down.

**Optional dependencies are imported where they are used, not at the top.**
`faster_whisper`, `whisper`, `openai`, `pygrabber` are all optional. Hoisted
to the top of a file, a missing one takes the whole application down instead
of falling back.

**Prefer pure Python that calls Windows' own APIs.** Smart App Control
blocks unsigned third-party binaries — it blocked ctranslate2 and numba.
Microsoft's own DLLs are signed, so anything reaching them through `ctypes`
or `comtypes` always works. This is why capture uses pygrabber, not OpenCV.

**An API beats an automation interface.** Outlook COM was unavailable on
this machine ("Invalid class string"), and no code could fix that. The
Graph API writes to the account rather than the application, so it reaches
new Outlook, classic Outlook and the web alike.

**Measure before fixing.** An eight-second delay was blamed on
transcription, then synthesis, then the audio device. It was the microphone
still recording, because a fan kept the level above the endpoint threshold.
Every earlier fix addressed something that was not the problem.

**Speaking is slower than thinking.** Reading a timestamped filename aloud
takes fifteen seconds. Keep replies short; put detail on screen or in a
file.

**Say numbers as words.** The voice reads a bare "4" as something close to
"for". `phrases.number()` spells out anything up to twenty; use it in every
spoken sentence.

**A generic verb can collide with a specific answer.** "Select" was
already a click verb by the time the image picker needed "select image
one" to mean "pick the first photo." A pending question deferring to any
recognised command, unconditionally, meant the picker lost silently and
JARVIS went looking for something called "image one" to click. The fix
was letting a specific question say what its own answers look like,
checked before that general deference — see the pending-question rule
above.

**An empty reply is a failure, not a success.** A provider returning an
empty string was treated as an answer, so the fallback never ran and no
error appeared anywhere.

**A stored preference is only worth having if something reads it.** Facts
that are merely recited back are notes, not memory.

---

## Running it

```
python main.py
```

Say "Jarvis" then an instruction. "Jarvis, quit" shuts down cleanly, and
so does Ctrl+C (or Ctrl+Break): in the Qt event loop a bare KeyboardInterrupt
was only printed and the loop ran on, so Ctrl+C left JARVIS running; main.py
now takes the signal and asks for the same clean shutdown, with a second
press to force it if that hangs (`tools/test_interrupt.py`). Closing the HUD
window quits too.

**Listening: cloud first, local on the spot** - `transcriber.py`.
`STT_ENGINE=groq` transcribes with Whisper large-v3-turbo on Groq (free
plan: 2,000 requests and about eight hours of audio a day), the most
accurate engine JARVIS has. Local Whisper is loaded in the background at
start-up, and when a cloud request fails -- network, allowance, timeout
after six seconds, no retries -- that same utterance is transcribed locally,
so nothing is said twice. Groq is then rested for 30 seconds, doubling while
it keeps failing up to ten minutes, or as long as a rate-limited response
asks; the first success clears it. Without a key, `groq` starts local
Whisper rather than Vosk. `STT_ENGINE=whisper` stays local and never uses
the cloud.

Settings live in `.env`: provider keys, `STT_ENGINE`, `WHISPER_MODEL`,
voice, Graph credentials, weather fallback, `TAVILY_API_KEY` for research.

### Diagnostics

| Script | Answers |
|---|---|
| `voice_lab.py` | which voice and delivery to use |
| `close_check.py` | why an application will not close |
| `audio_check.py` | whether cached speech is sound |
| `tools/gold_trader.py` | switch the gold trader on or off, its settings and results, or one look now |
| `tools/oanda_check.py` | whether JARVIS can see your OANDA demo account, OANDA's terms for gold, the spread now and how fresh its candles are |
| `tools/trend_trader.py` | switch the daily trend trader (the Nasdaq 100 by default) on or off, its settings and results, or one look now |
| `tools/trend_backtest.py` | how a slow daily trend-follower (a 20, 55 or 100-day breakout, out on the opposite channel or a 3 ATR trail, both ways or buys only) would have done over fifteen years of OANDA's daily prices, gold or silver, financing charged, in R and judged in five parts |
| `tools/gold_backtest.py` | how the gold strategy (Bollinger touch, RSI turning back, a confirmation candle, 10:00 to 14:00 UK) would have done over the last three years of gold (OANDA's, or spot from Dukascopy), with fixed $10/$30 exits, exits from the bands, or an ATR trailing stop that moves to breakeven at 1 R, with or without a 200-candle trend filter, every open choice side by side and each split into a part a year, and one trade at a time against several |
| `tts_debug.py` | why the neural voice is not playing |
| `wake_test.py` | how reliably the wake word is heard |
| `python -m actions.request_report 7` | every number in the request record for the last 7 days: requests, what went online and why, times, fallbacks, what the wake word kept on the PC |
| `tools/test_console.py` | typed commands, no microphone (a console, not a suite: tools/run_tests.py leaves it out) |
| `tools/test_type.py` | whether typing lands exactly, into a window you click (manual: it really types, so tools/run_tests.py leaves it out) |
| "status report" | how quickly he has been answering, among the rest |
| `tools/build_blender_extension.py` | the Blender bridge, built from `blender_extension/` into `dist/jarvis_bridge.zip` for Install from Disk |
| `tools/mine_journal.py` | which intents reach the model, and what was said |
| `tools/rag_eval.py` | how well memory, notes, the log and reports find things, against a saved baseline; `--mine` for your own questions and your reports' citations |
| `tools/adsb_probe.py` | which aircraft feeds answer, and how hard they can be pushed |
| `tools/quran_api_probe.py` | which reciters have verse-by-verse audio |

`TIMING = True` in `main.py`, `voice.py`, `speech.py` and `transcriber.py`
prints where each stage's time goes.

---

## Still to do

- Interrupting him mid-sentence
- Reading events back from Outlook, not only writing them
- Preferences that shape more than answer length
