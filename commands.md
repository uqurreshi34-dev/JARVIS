# What you can say to JARVIS

Every command starts with **"Jarvis"** unless a follow-up window is open.
That rule is for the desk. On your phone, see below — the microphone
button is itself the invocation, so no wake word is needed there.

Anything marked **free** costs nothing — no API call. That is nearly
everything. General-knowledge questions, asking the camera what it sees,
and drafting a commit message need a live model request. A command phrased
in a way not listed here may also fall through to the language model.

**At the desk, say "Hey Jarvis", not just "Jarvis".** With Groq or
Whisper listening (STT_ENGINE), a small wake-word model on the PC listens
for "Hey Jarvis" in the sound itself. Only what you say with it, or in a follow-up window,
is written out -- and with Groq, sent. Everything else said in the room,
and the television, stays on the PC. Plain "Jarvis" on its own is not
enough for the model: say "Hey Jarvis, what time is it". The model's
three small files are fetched once, the first time JARVIS starts (it
needs the internet that once). `JARVIS_WAKE_MODEL=off` in `.env` goes
back to the old way: everything is written out and "Jarvis" is looked for
in the words. With STT_ENGINE=vosk nothing changes: Vosk hears "Jarvis"
on the PC already.

Personal-memory questions are different: JARVIS retrieves remembered facts
locally using semantic memory, so a strong match skips the command-classifier
API call. When a language model is available, the final answer uses one model
request. If both language-model providers are unavailable, JARVIS can still
answer from the retrieved memory locally.

Where a phrase is shown, close variations usually work too — "what's the
time" and "what time is it" both land in the same place.

---

## From your phone

JARVIS prints a URL when he starts. Open it on a phone on the same
network and bookmark it. Everything below works from there too — it is
the same JARVIS, not a smaller version of him.

| Do | Does |
|---|---|
| type a command, press Send | exactly as if you'd said it at the desk |
| hold 🎙, speak, release | same, spoken |
| tap 🔊 | turns the spoken reply on or off |
| tap 🔔 | once, to allow notifications |
| tap 📍 | sends where you are |

**No wake word on the phone.** Holding the microphone button already
says you're talking to him, which is the only job "Jarvis" ever did.

**A reply to something you asked from the phone comes back to the phone,
not the room.** Your desk stays silent for that one — it would only be
talking to an empty chair. The HUD there still shows what happened.

This does not apply to things he says on his own. He has no idea which
room you're in, so those go to both, a second or so apart.

**While you hold the microphone, the desk stops listening.** Speech meant
for your phone can't set off the PC, even in the same room. It starts
listening again once the reply has finished playing.

**Anything he says on his own reaches you.** Battery warnings, market
alerts, the morning diary — they wait on the phone until you look, with
the time he actually said them. He doesn't need the page open at the
time; open it later and they're still there.

**Tap 🔔 once and he'll notify you properly.** After that his
announcements arrive as Android notifications the moment they happen,
even with the page closed. The waiting list above still works
underneath, so a notification you miss isn't news you lose. He stays
quiet overnight, same as he does at the desk.

**A stray tap does nothing.** Too short to be a command, so it's ignored
rather than guessed at.

### Setting it up

The page is served over HTTPS, because mobile browsers refuse microphone
access otherwise. JARVIS generates the certificates himself on first
start. Install `jarvis-phone-ca.cer` on the phone as a CA certificate so
the browser trusts him. `jarvis-phone-key.pem` is the private key and
stays on the PC.

---

## Time, weather and the machine

| Say | Does |
|---|---|
| what time is it | date and time |
| what's the weather like | forecast for wherever you've said you are |
| how's my system | CPU, memory, disk, battery |
| status report | JARVIS himself: which connected services are up, the sensor boards, today's sensor record and its gaps, how quickly he has been answering, and the last day's model calls with the share read from the cache, and how many of today's requests needed the internet (also "run diagnostics", "run a self check") |
| request report | How JARVIS's requests were handled over the last 7 days: how many, how many needed the internet and for what (hearing you, the AI, his voice), how many stayed on the PC, how long to his first word, what the wake word kept on the PC, and what failed over. Read from requests-YYYY-MM.jsonl; no model call, and no words are kept in it (also "weekly report", "how much went online", "what went online today") |
| how are my trades going | Your own trades at OANDA, the ones placed by hand: how many, won and lost, the result overall and in R, how many reached the target or the stop; then the gold trader's record. Kept in manual-trades.csv (also "how's my trading", "read my trade journal") |
| show me the top traders | The trader board: Hyperliquid's best recent performers, judged on their whole record -- consistent ones first, with profit curves, each part of the period, deepest fall and the working. Read-only (also "best traders", "copy traders") |
| show trader three | One trader's record in full on the board: the curve with its falls shaded, every trade, the calculations, open positions and how close each is to liquidation |
| close the traders | Puts the trader board away |
| shall I buy or sell gold | The trade plan for that market on the four-hour chart -- gold, silver, oil, copper, natural gas and any other market in trade-plan.json: support and resistance found from the chart (and your own lines), RSI, and for each side what has to happen first -- the break, the retest, the confirmation -- with exact entry, stop, target and reward : risk, drawn on the chart in its own panel. Price back at an old broken line (a ceiling now support) is that line's retest, however old the break, and the plan waits for confirmation there. Targets are three times the risk, with every line and level price stalled at on the way named as a warning (target_mode level aims short of the first instead); the nearest are drawn faint. A broken line still doing its new job, or one whose setup has passed, waits for price to come back to it on both pages. A break only counts after the line formed, so a bounce off a floor never broken is not a retest. A third return (or later) to a line is warned of, and the price is shown with the time OANDA quoted it. On the 15-minute page, 15-minute closes through a 4-hour line set up its retest there. Rules, not a forecast; read-only (also "should I go long on oil", "silver plan") |
| close the gold plan | Puts the trade plan away (also "close the trade plan") |
| how much battery do I have | battery only |
| take a screenshot | saves to your JARVIS folder |
| minimise everything | clears the desktop |
| bring my windows back | restores them |

## Volume and media

| Say | Does |
|---|---|
| mute / unmute | system volume |
| turn it up / turn it down | in steps |
| set volume to 40 | absolute |
| how loud is it | current level |
| pause / play | media keys |
| next track / previous track | skips |

## Applications and projects

| Say | Does |
|---|---|
| open chrome | any installed application |
| close outlook | closes it |
| I'm done with chrome | also closes it |
| open youtube | a website, when no app matches |
| open my project | your default project |
| my default project is JARVIS | sets it |
| set up a Python and React project | checks prerequisites, asks for a project name, then asks whether to use the recommended defaults |
| yes | uses the recipe defaults and creates the project |
| no | asks only the choices defined by the selected recipes |

### Project setup

New projects are created under `C:\Users\<you>\Projects\<project name>\`.

JARVIS checks the prerequisites declared by each selected recipe before doing anything. 
He asks for the project name, then asks whether to use the recommended defaults.

For Python, the default creates a `.venv` and upgrades pip. It does not choose an 
application framework or create application files.

For React, the default creates a JavaScript Vite project. Declining the defaults allows 
the recipe's own questions to choose TypeScript or other supported options.

Nothing is created until the setup has been approved.

## Compound tasks

JARVIS can handle several instructions in one utterance.

When every step is a known local action, the whole compound request stays
local and does not require a language-model call.

| Say | Does |
|---|---|
| open chrome and set the volume to 100 | opens Chrome, then sets volume to 100 |
| open chrome and open blender | opens both in order |
| mute and set volume to 50 | performs both local actions |

Semantic compounds can still use JARVIS's planner when a task needs reasoning
between steps.

| Say | Does |
|---|---|
| model Iron Man in Blender and make the legs blue | models first, then modifies the resulting scene |

## Notes

Notes are a timestamped list, separate from files.

| Say | Does |
|---|---|
| add milk to my notes | appends |
| read my notes | reads them back |
| what did I note about the boiler | finds notes on a topic, by meaning |
| do I have a note about my car | same — also "search my notes for…", "any notes on…" |
| remove milk from my notes | takes one out |
| clear my notes | removes all — asks first |

Topic searches are free and local. "Heating" finds the note about the
boiler; very broad words ("travel", "money") may miss, and now and then a
loosely related note is read out instead.

## Files

Everything lives in `C:\Users\<you>\JARVIS\`. Nothing outside it is touched.

| Say | Does |
|---|---|
| create a text file called shopping list | also word, pdf, markdown, csv |
| add milk to my shopping list file | appends a line |
| read my shopping list | reads it aloud |
| what's in my business file | same, for any file |
| copy my shopping list | duplicates it |
| copy my shopping list to my clipboard | contents to clipboard |
| remove chocolate from my shopping list | takes one line out |
| list my files | names the most recent four |
| how many files do I have | count only |

Saying **"file"** always works. Leaving it off works when the file already
exists.

### Your files, as a hologram

**Free**: no model call. Every card has a number, so you never have to say
a file's name.

| Say | Does |
|---|---|
| show me my files | projects your JARVIS folder beside the HUD: folders, then files, newest first |
| show me my reports files | the same, for a folder inside it |
| what's file three | what it is: a folder and how many items, or a file's type, size and age |
| summarise file three | its first three lines, on the hologram and aloud (or "it's empty") |
| what's in file three / what is file three about | the same |
| three | the same, while the files are showing |
| show me file three | the same; for a folder, steps inside it |
| open three | a folder: step inside it; a file: opens it in its own program |
| go back | up a folder, back to the page that folder was on |
| next page / previous page / go to previous page / go back a page | ten at a time; numbers stay with their files |
| page one / go to page two / the second page | straight to that page |
| first page / last page | the first or the final page |
| which page am I on | says which page of how many |
| close the files | puts it away |

Numbers work as words, digits, "number three" or "the third", and a card
can be called what it is ("image four", "document two"). A picture is
shown on the hologram; a video or zip has no text to show and says so.
JARVIS's own files and anything holding a key are never listed, and a
program or script is never run from here. Clicking a card does the same as
saying its number. Anything with "page" in it is about pages, never a card,
so "page one" is page one and "file one" is file one. Round arrows in the
hologram's header can be tapped too: a back arrow inside a folder, and page
arrows only where there is a page that way.

## Folders

| Say | Does |
|---|---|
| open the technology folder | opens it in Explorer |
| open jarvis folder | opens the JARVIS folder itself |
| close the technology folder | closes that Explorer window |
| list my folders | names the most recent four |
| how many folders do I have | count only |

Names are matched against what is really there, so "the technology folder"
finds `Technologies`. A folder is never created to satisfy a request — if it
doesn't exist, JARVIS says so and tells you what is there. If a folder exists
but isn't open, "close it" says so rather than failing silently.

Both listings count only your folders and files; JARVIS's own dot-prefixed
state is excluded from each.

## Persistent JARVIS-folder housekeeping

| Say | Does |
|---|---|
| keep my JARVIS folder organised | enables automatic local housekeeping |
| keep my JARVIS folder organized | same |
| stop keeping my JARVIS folder organised | disables automatic housekeeping |
| stop keeping my JARVIS folder organized | same |

Once enabled, JARVIS checks the JARVIS folder at startup and then every six hours.

If he finds clearly classifiable loose files, he organises them automatically using local rules. 
Existing destination folders are reused; missing category folders are created when needed; 
ambiguous files are left alone.

There is no language-model call for the automatic housekeeping check.

When automatic organisation changes files, JARVIS reports what he moved and returns to listening 
mode, so `undo` can immediately reverse the latest organisation transaction.

The setting survives restarts in `.jarvis-folder-guard.json`.

The manual `organise my JARVIS folder` command remains available when you want the broader planner 
to inspect the folder and propose an organisation first.

Say `stop keeping my JARVIS folder organised` or `stop keeping my JARVIS folder organized` to turn 
the automatic behaviour off.

## Documents

Drag Word documents, PDFs, TXT, Markdown, CSV or JSON files directly onto the JARVIS HUD to load them into a temporary working set.

| Say / Do | Does |
|---|---|
| drag a document onto the HUD | loads it into the working set |
| drag several documents onto the HUD | loads all that fit |
| which document has the shorter termination period | compares the relevant documents |
| which contract has the higher fees | compares the relevant documents |
| which document contains confidentiality | finds the relevant document or documents |
| what does the Smith Consulting contract say about termination | answers from the loaded documents |
| what's in this document / what does this file say | answers from whichever documents are loaded, unnamed |
| what documents do I have | lists what's currently loaded, without clearing it |
| clear my documents | clears the working set |
| clear the documents | clears the working set |

Every document is capped to a fixed size individually before anything else happens, regardless of how many others are already loaded — a large file dropped second or third is truncated the same way a lone large file is, rather than refused. The working set as a whole holds up to eight documents and 60,000 extracted characters; a document that doesn't fit alongside what's already loaded is refused on its own, without disturbing the rest — it would always have fit by itself. Documents are extracted and classified locally; loading them does not make an API call.

The HUD shows the current working-set count when one or more documents are loaded, for example "3 / 8". The indicator disappears when there are no documents loaded.

JARVIS does not speak when documents are successfully dropped onto the HUD. He speaks when documents are cleared and when answering questions about them.

When comparing documents, JARVIS names the actual document rather than referring to them only as "document one" or "document two".

## Clipboard

| Say | Does |
|---|---|
| copy hello world to my clipboard | plain text |
| what's on my clipboard | reads it |
| clear my clipboard | empties it — exact phrase only |

## Spelling

Local dictionary, no API. Works on files and on whatever is on screen.

| Say | Does |
|---|---|
| proofread my letter | checks a file |
| proofread my screen | checks what you're writing |
| list them | reads the first four |
| fix them | corrects the file — asks first |
| copy the corrected text | screen text to clipboard |
| write a report | a report file with line numbers |
| add qurreshi to the ignore list | never flag that word again |

Word documents keep their formatting when corrected. Screen text goes to
the clipboard rather than being typed over your work.

## Images

Fetched from Unsplash — costs a request to find a photo, the same way the
camera costs a call to see one. Everything after that (rotating, resizing,
saving) is free: pure local pixel work, no network involved.

| Say | Does |
|---|---|
| show me an image of the Eiffel Tower | finds three candidates, shows them side by side |
| one / the second one / three | picks one — say or click a card |
| none of these | closes the picker without choosing |
| rotate the image 90 degrees | turns it — also "left", "counterclockwise", 180, 270 |
| make the image bigger / smaller | zooms in or out, visibly, in the panel |
| restore the image | back to exactly how it was fetched — undoes both the zoom and any rotation |
| save the image / save the picture | either phrase saves whichever is actually on screen — the fetched photo if one's showing, otherwise the camera's |
| close the image | dismisses the panel |

Saved images go into `JARVIS\images\`, created the first time it's needed.
Whatever rotation and zoom are in effect when you save is what ends up in
the file — the preview and the save always match.

If nothing is chosen or the reply isn't clear, JARVIS asks again rather
than silently giving up; the question stays open for a few minutes, so
going quiet and coming back later (even needing the wake word again)
still works.

## Charts

| Say | Does |
|---|---|
| plot my sales csv | asks which columns |
| names on x axis and salary on y axis | draws it |
| save the chart | keeps it, any time later |
| close the chart | dismisses the panel |

## News

| Say | Does |
|---|---|
| show me the news | ten UK headlines, in a panel |
| show me america news | also world, europe, tech, business, sport, science, politics, health |
| expand story 3 | reads it out |
| show me the picture for story 2 | shows the photograph |
| close the news | dismisses it |

## Quran

| Say | Does |
|---|---|
| recite surah 36 | the whole chapter, verse by verse |
| recite quran chapter 2 verse 255 | that one verse |
| play surah 112 | the whole chapter |
| read chapter 18 ayah 10 | that one verse |
| close the quran | stops the recitation and closes the page |
| stop reciting | the same |
| close the recitation | the same |

Quran, Qur'an, quraan and koran are all recognised, and so are surah, sura
and chapter. The chapter has to be a number — names are too easily
misheard to act on.

A verse the chapter does not have is refused with the real count, so
`recite surah 112 verse 40` gets told Al-Ikhlas has 4 verses.

The rest is on the projected page rather than spoken:

| Control | Does |
|---|---|
| reciter dropdown | changes voice from the next verse on |
| verse box | jumps to that verse |
| auto | carries on to the next verse when this one ends |
| pause | cuts the sound immediately, holds the place |
| stop | ends the recitation and closes the page |

Ticking auto after a single verse carries on from the next verse rather
than repeating the one just heard. Finishing a verse leaves the page up;
only stop takes it away. The HUD stop button ends the recitation too.
Stop and close work whether the recitation is still playing or has
already finished.

Anything he would have announced while reciting — a market alert, a
reminder — waits and is delivered when the session ends.

## The sandbox

The MEV scanner in its own panel, with its console showing live.

| Say | Does |
|---|---|
| begin sandbox | opens the panel |
| open sandbox | the same |
| close sandbox | stops the scanner and closes the panel |

The panel has three buttons:

| Button | Does |
|---|---|
| ARM | starts the scanner in its own virtual environment |
| DISARM | stops the scanner cleanly |
| CLOSE | same as saying "close sandbox" |

**Voice opens the panel; it never starts the scanner.** Only ARM does,
and only by a click on the panel. A misheard command in the room can
bring the console up but cannot start a single trade.

The scanner follows `.env` exactly:

- `SIMULATION_MODE=true` (the default) — bundles are built and logged,
  but never submitted to the relay. Nothing is spent.
- `SIMULATION_MODE=false` — real bundles. Only edit `.env` by hand and
  restart JARVIS when you mean it.

Every line the scanner prints is shown on the panel, with anything that
looks like a private key redacted before display. The scanner runs in a
minimal environment with no access to JARVIS's own variables.

Closing the panel, or shutting JARVIS down, stops the scanner.

## The sky

Live aircraft within twenty-five miles, spoken and then drawn on a radar
face beside the HUD.

| Say | Does |
|---|---|
| what's flying overhead | counts them, names the nearest and the highest |
| show me the radar | the same, with the radar face |
| aircraft above me | the same |
| any jets nearby | the same |
| close the radar | puts it away and stops the feed |

He needs something that flies and somewhere to look, in either order, so
"book me a flight to Dubai" and "I'm flying to Spain on Tuesday" both
fall through to the usual routing.

Reading the face: you are the cross at the centre, north is at the top,
and the rings are quarters of the range. Where a mark sits is where the
aircraft is on the ground below — its height is the number beneath the
callsign, not its distance from the middle. So an aircraft crossing
directly over you slides through the centre without its altitude
changing at all.

| On the face | Means |
|---|---|
| amber mark | low — circuits, approach, helicopters |
| pale mark | climbing or descending through the middle altitudes |
| cyan mark | at cruise, thirty thousand feet and above |
| which way the delta points | the direction it is actually flying |
| ↑ or ↓ by the altitude | climbing or descending faster than 100 feet a minute |
| hovering a mark | names the ground underneath it |

Close it when you are not watching. The feeds are free and shared, and
the radar keeps asking them for as long as it is open.

## Protocols

A run of things he already does, in one sentence. **Free**: no model call.
Yours to change, in `protocols.json` in your JARVIS folder.

| Say | Does |
|---|---|
| initiate startup protocol | Sky Sports, BBC News and GitHub in the JARVIS Chrome, and your JARVIS project |
| initiate stream protocol | starts OBS, unmutes the mic, starts the replay buffer and recording |
| clean slate protocol | undoes whatever is engaged: closes only the tabs he opened, stops recording and the replay buffer, closes OBS, then asks "Shall I close the JARVIS project?" (yes closes it; no, or no answer, leaves it open) |
| clear the stream protocol | undoes just that one |
| initiate demo protocol | your own show reel, if you add one: see below |

"Start up protocol" and "clean slate" alone work too. A step that fails is
named in his reply; the rest still happen.

A step can also speak and act as you would: `{"say": "..."}` has him say
it, `{"command": "show me my files"}` does anything you could say to him,
answered aloud and shown as heard, and `{"pause": 4}` waits (a minute at
most). A command can never start another protocol. A protocol with no
"clear" is never kept as engaged, so a demo runs again whenever asked:

    "demo": {
      "aliases": ["demonstration"],
      "engage": [
        {"service": "obs", "wait": 10, "optional": true},
        {"service": "obs", "tool": "obs-start-record", "optional": true},
        {"say": "Good evening. Allow me to show you around."},
        {"command": "show me my files"}, {"pause": 4}, {"command": "close the files"},
        {"command": "show me the house"}, {"pause": 3},
        {"command": "what's happening in my room"}, {"command": "close the house"},
        {"command": "how warm did my room get overnight"}, {"pause": 4},
        {"command": "show me bitcoin on tradingview"}, {"pause": 5},
        {"command": "close the chart"},
        {"say": "That concludes the tour."},
        {"service": "obs", "tool": "obs-stop-record", "optional": true}
      ],
      "say": "Demo complete, sir."
    }

With OBS open first, the recording holds the whole run; without it, the
OBS steps are skipped silently and the rest still plays.

## The sensors

Boards on the wifi (see JARVIS.md) report to a panel on top of the HUD,
and can be asked aloud. **Free**: no model call.

| Say | Does |
|---|---|
| what's the temperature in the room | that board's last temperature |
| how humid is it in the kitchen | its humidity |
| is anyone in the room | whether it has seen movement lately |
| is it cold in here | every room's temperature |
| how are the sensors | everything, a sentence per room |

A room is whatever the board is called (SENSOR_NAME), so a new board can
be asked about as soon as it reports. "What's the temperature outside"
names no board, so it is still the weather.

With a house.json, the same questions work for any room on the plan by
its own name or alias ("is anyone in the kitchen", "how warm is room 4",
"is anybody in my bedroom"): the room's boards answer, and a room with
none says so ("The kitchen has no sensor yet, sir").

### Over time

Every reading is kept for 30 days, in `sensor-history.sqlite` in the
JARVIS folder, never sent anywhere. Ask about a stretch of time and a
chart of it goes up on the HUD. **Free**: no model call.

| Say | Does |
|---|---|
| how warm did my room get overnight | the highest, and when |
| what was the coldest it got in here last night | the lowest, and when |
| what was the humidity in my room today | the range, the average, and now |
| was anyone in my room overnight | movement: how often, first and last |
| show me the temperature in my room over the last 6 hours | the same, for any stretch |
| how cold did it get in my room | no stretch named: today so far |

Stretches: overnight / last night (10 pm to 7 am; at 11 pm it is still
last night), tonight, today, yesterday, this morning / afternoon /
evening, yesterday evening, since this morning, the last hour, the last
half hour, the last 6 hours, a couple of hours, the last 3 days, this
week. A question needs a reading and a room ("in here" counts), and a
stretch or the past tense ("did it get", "was"), so "how cold did it get
last night" alone is still the weather and "how cold is my room" is the
reading now. The chart starts where the record does.

The first time you speak to him each morning, after his answer, he tells
you how the night went: "Overnight, your room went from 18.2 to 21.4
degrees, humidity went from 55 to 63 percent and the last movement was at
1:12 am, sir." Once a day, between the end of the night and noon, and
only if a board reported overnight. `"morning_report": false` in
sensors.json turns it off; `{"until": "10:00"}` ends the morning sooner.

He also says when a room has been off for too long: humidity over 70
percent for two hours ("opening a window would help"), over 27 degrees or
under 16 for half an hour. Once per room every six hours, and never
between 11 pm and 7 am. All of it, the night's hours too, is yours in
`sensors.json` in the JARVIS folder (none is needed):

    {"overnight": {"from": "22:00", "to": "07:00"},
     "quiet_hours": {"from": "23:00", "to": "07:00"},
     "nudges": [{"reading": "humidity", "above": 65, "for_minutes": 90,
                 "say": "{Place} has been damp for {duration}, sir: {value} percent."}]}

### Following on

Straight after a sensor question, a fragment is enough: he keeps what
you asked about for a minute. **Free**: no model call.

| Say, after "how warm did my room get overnight" | He answers |
|---|---|
| and humidity? | how humid it got overnight |
| what about yesterday? | the same, yesterday |
| and the lowest? | the lowest instead |
| how about room 4? | another room (or that it has no sensor) |
| and now? | the reading now |
| and the past 3 hours? | that stretch instead |
| show me that again | the same answer and chart |

Only when every word is accounted for, so "and the weather?" or "what
about tomorrow?" go their own way, and any other command in between, or a
minute's silence, ends it.

Welcome back is for you. It is only said when nobody has moved for a
while, never while you have been talking to JARVIS in the last five
minutes (you are plainly there), and, with Tailscale on your phone, only
when your phone is home too. Movement with your phone away is said as it
is: "Movement in your room, sir, and your phone isn't home." With no way to
tell (Tailscale off, no phone found), it is welcome back as before.

### Your house, as a hologram

**Free**: no model call. A 3D floor plan beside the HUD, floors stacked,
each room tinted by its temperature, a pin where each board sits (green
live, amber quiet, red offline), rings where one has just seen movement,
and a cone where a camera looks out.

| Say | Does |
|---|---|
| show me the house | projects the plan in house.json, with every board's readings on it |
| show me mum's house | another place in house.json, which then becomes the place in use |
| what's happening in my room | that room's readings, movement and camera, and lights it |
| show me the kitchen / how's the landing / zoom in on the hall | the same, for any room |
| switch the house to mum's house | the boards now belong to that place's rooms |
| close the house | puts it away (as does "closed the house") |

Rooms are house.json's own names and aliases, so a room is only claimed by
its name, straight after one of those verbs: "tell me about the kitchen
sink" is not the kitchen. The first "show me the house" writes a starter
house.json in the JARVIS folder to edit; sizes are in metres, and
"floor_names" names the floors as you do ("1st floor"). Each space has a
kind: a room, the kitchen, a landing, or a passage (a corridor, stairs),
drawn faintly and never counted or listed; bathrooms are left off
altogether. A board is placed by its own name: call it after a room
(SENSOR_NAME "kitchen", or "room 7" for a room with that alias) and it
lights that room, with nothing added to house.json. A camera the same way:
SENSOR_NAME "my room cam" looks out through that room's window, and a
window with "looks": "street" names what the camera sees. A board that
reports but is on no room says so. Tap a room, on the plan or in the list,
to light it. The file hologram and the house take turns: showing one puts
the other away. Asking a sensor question ("what's the temperature in the
room") with the house up lights that room too.

## The camera

An ESP32-CAM named after its room ("my room cam") looks out of that room's
window on the house plan, and takes a picture only when asked. Nothing is
recorded: JARVIS keeps the newest picture in memory and nothing on disk.

| Say | Does |
|---|---|
| show me the street | asks the camera for a picture and shows it (**free**) |
| show me my room cam | the same, by the camera's own name |
| show me the house cam | the ESP32-S3-CAM, by its name |
| show me the toy cam | DFRobot's ESP32-S3 AI Camera, by its name |
| show me all the cameras / show my cameras | every camera live at once, a tile each; tap one to make it big, BACK for them all |
| what's happening on the street / what's outside | describes the picture (a model call) |
| close the camera / close all the cameras | puts the picture (or every camera) away |

What a camera looks at is the "looks" of its room's window in house.json.

### The toy's lights and head

The toy's light ring and servo (wired on the breadboard, powered by the
power bank) show what JARVIS is doing:

| The ring | When |
|---|---|
| blue, steady | it is hearing you |
| amber, breathing | it is waiting for JARVIS's answer (the HUD's thinking colour) |
| green, pulsing with his voice, the head nodding | JARVIS is speaking |
| red, pulsing with his voice | JARVIS is answering something warm ("I love you", "you're my friend") |
| off | otherwise |

The head turns to face the nearest person the camera sees, a little each
look, and back to the middle when nobody has been seen for 30 seconds. If
it turns away from you at first, it notices within a couple of looks and
turns the right way from then on.

On starting, the ring flashes white and the head looks left, right and
back to the middle: both are working.

### Talking through the toy

Say **"Hey Jarvis, ..."** to the toy: "Hey Jarvis, what time is it" (the
desk still answers plain "Jarvis"). Its light is on while it hears you. JARVIS answers through the
toy's own speaker, not the desk's, and for a few seconds after an answer
the next thing you say needs no "Hey Jarvis" at all. Said without his name,
nothing happens: the toy keeps listening, and nothing it heard is kept.
"Hey Jarvis" alone gets "Yes, sir?", and whatever it asks you to say
(unmuting, learning a face, where you live) starts "Hey Jarvis" too.

Holding **BOOT** while you speak does the same without his name.

On the toy, say **"Hey Jarvis, ..."**: the toy hears "Hey Jarvis" itself, on
its own chip (Home Assistant's microWakeWord ear, trained on thousands of
voices, so it works for anyone), and what you say without it never leaves
the toy at all, not even to be checked. "Hey Jarvis" alone gets "Yes, sir?".
Once, before flashing: `python tools/toy_wake_model.py` (it fetches the ear,
built into the firmware from then on). Without it the toy sends everything
it hears to be checked for "Jarvis", as before, and says so as it starts.

| Say to the toy | Does |
|---|---|
| Hey Jarvis, mute / Hey Jarvis, be quiet | the toy stops answering anything, BOOT included; its ring pulses a dim red while muted |
| Hey Jarvis, unmute | it answers again |

Muting the toy leaves the desk as it was, and the desk's mute leaves the toy.
In PC mode, a JARVIS started again always answers on the toy. In cloud mode the
mute is kept in the cloud's database: unplugging the toy, or the cloud
restarting, leaves it muted until "Hey Jarvis, unmute".

If you talk to the toy in the same room as the desk, mute the desk (the
microphone on the HUD), or both answer. Three quick blinks: no answer came
(JARVIS not running, or not on the same wifi).

### The toy with the PC switched off: cloud mode

The toy has two homes. In **cloud mode** it talks to jarvis-toy-cloud on
Render (its own repo), so it hears, answers, says what it sees ("I can see
someone, sir.") and sends the faces it finds with this PC switched off. In
**PC mode** it works with JARVIS here, as before, live view included. It
starts in cloud mode and keeps whichever you choose, even after a restart.

| Say to the toy | Does |
|---|---|
| Hey Jarvis, switch to cloud mode | the toy uses the cloud; the PC can be off |
| Hey Jarvis, switch to PC mode | the toy uses JARVIS on this PC |

In PC mode with the PC off, the toy falls back to the cloud by itself and
says so first: "Defaulting to the cloud, sir: your PC isn't answering. Turn
it on and try again for PC mode." It says that once, and again only after
ten minutes.

In cloud mode the toy also knows, with the PC off:

| Say to the toy | Does |
|---|---|
| Hey Jarvis, what time is it / what's the date | answered at once, in the toy's own time zone |
| Hey Jarvis, what's the weather like / will it rain tomorrow | the weather where the toy is |
| Hey Jarvis, I live in Leeds | where it is, kept, for the time and the weather |
| Hey Jarvis, who's top of the Premier League / who's first in the Bundesliga | the AI decides itself whether it needs a live search (no list of words), writes its own search words, and tries the past week's news if the first search misses |
| Hey Jarvis, what can you see / is anyone there | "Let me look, sir.", then a fresh picture goes to the cloud's big brain, which names everything it sees in it: "I can see you, Umer, and two bottles." (even things the toy would not announce by itself) |
| (something new comes into view: a cup, a laptop) | the cloud looks again at that picture with a bigger brain, and the toy says it only if both see it: "I can see a laptop, sir." An airplane in a bright ceiling, or a suitcase in a pillow, is not said |
| Hey Jarvis, learn my face, I'm Sarah (or casually: can you remember me, I'm Sarah) | the ring breathes white: look at it until it stops (a minute at most), and it knows Sarah from then on |
| (someone it knows walks in) | I can see you, Umer (or Good evening, Umer): it waits a moment for the face, and looks for faces every 10 s even when it sees no person |
| Hey Jarvis, who am I / who do you know | the face it saw last, by name; everyone it knows |
| Hey Jarvis, forget my face / forget Sarah / forget everyone | deleted |
| Hey Jarvis, play some jazz / play Capital FM / play a Quran station / play something relaxing | internet radio: a station by name, else by genre (the AI picks the genre for "something relaxing") |
| Hey Jarvis, play Bob Marley / play Kendrick Lamar | a station named for the artist if there is one; else a station of their genre, and it says it cannot choose their songs on the radio |
| Hey Jarvis, play some hip hop from Jamendo / play Jamendo jazz / play Jamendo | independent artists' songs from Jamendo, one after another (free to stream; needs the cloud's Jamendo client id) |
| Hey Jarvis, what's playing / who is this / what song is this | the Jamendo song and its artist, or the radio station |
| Hey Jarvis, do a light show / show me your lights / rainbow | both rings run through every colour of the wheel (12 colours, half a second each), three times round; Hey Jarvis ends it |
| Hey Jarvis, next song / skip / another song | Jamendo's next song, in the same genre until you ask for another; a live station's songs cannot be skipped, and it says so |
| (BOOT, while music plays) | pauses it; a brief press resumes it |
| Hey Jarvis, pause / resume / stop | the music, any time: it ducks (goes quiet, still playing) as soon as it hears "Hey Jarvis" and comes back up after |

Music is internet radio (Radio Browser's free directory of stations), in cloud mode: a station
or a genre, not a particular song; or Jamendo's independent artists, song after song, and from
Jamendo too when no station matches at all. Pausing and resuming a Jamendo song carries on where it
stopped; a live station carries on live. A live station cannot pick up where it paused, so resuming
joins it again. The toy takes its own music out of what it hears (echo cancellation), so
"Hey Jarvis" works with the speaker where it is, over the music.

Two brains: the toy's own (YOLO26n, small, on its chip) notices things; the cloud's (YOLO26s, four
times bigger, at six times the pixels) checks them. When something new comes into view, the toy sends
that one picture to the cloud, which looks again and lets the toy say only what both see. What the
cloud does not see is not said, and not named by "what can you see", while it stays in view; if the
cloud cannot look within 20 seconds, it is not said either (quiet rather than wrong). People are not
checked this way: their faces are. The toy says less than before, but what it says is there. Render's
`TOY_CHECK=0` turns the second look off.

Anyone can teach it their face, each by their own name, and it greets them by
name as they come into view ("Good evening, Sarah.", once in ten minutes; "I can
see you, Sarah." when back sooner), never minutes later while they sit there.
A stranger's face is never kept. Faces and where it lives are kept in the
cloud's own database, not on this PC.

Set it up once, then flash the toy: add `TOY_TOKEN=...` to `.env` (the same
value as TOY_TOKEN in Render), run `python tools/toy_cloud_setup.py`, then
`pio run -e aicamdetect -t upload --upload-port COM8`.

### What the house cam recognises

Flashed as `s3detect`, the house cam runs YOLO26n (FEMTO-ML) on its own board,
beside its live view, and tells JARVIS what it sees -- never the picture.

| Say | Does |
|---|---|
| (nothing) | "Someone's in view of your house cam, sir.", "A cup is in view ..." -- to the phone at once (tap to open the camera), aloud once a turn ends |
| what has the house cam detected / is anyone on the house cam | what it sees now (**free**) |
| mute the camera alerts / unmute the camera alerts | stops or starts saying so |
| highlight the bottle / highlight bottles / outline the laptop and the keyboard | boxes them over the live view, on the HUD and the phone, following them look by look; opens the view if it is not up (**free**) |
| highlight what you see / highlight everything / highlight it / highlight someone | everything in view / what was just said / a person |
| stop highlighting / clear the highlights / highlights off | takes the boxes away (closing the view does too) |
| save the highlight / save the highlighted bottle / keep them | each highlighted thing as a PNG in JARVIS's images folder (made if it is not there), cut out with no background (**free**) |

Highlights hug each thing's exact shape once the outline model is set up: once,
`pip install timm onnx`, then `python tools/sam_export.py` (MobileSAM, 44 MB, into
models/mobile_sam, kept out of git), then restart JARVIS. It runs on the PC, for
anything, with no list of things. Without it, highlights are boxes and saved
pictures are what is in each box.
A shape is drawn only when the model is sure of it -- it cuts from the picture
the board's look was made from, and keeps the box when the shape is unsteady or
does not fit the box (a camera moved in the hand). The terminal says each time a
thing switches between the two: `outline of the laptop: steady 0.62, fits its
box 0.71 -> its box`.

### Sightings: what the house cam saw when someone came into view

When the house cam sees a person, JARVIS keeps what it sees until they have been
gone 10 seconds (at most two minutes a time), in `~/JARVIS/sightings/`, one folder
each -- whether or not the camera alerts are muted. Gone means the camera looked and
saw nobody: while its looks are not reaching JARVIS (JARVIS just started, the wifi
dropped) the sighting waits, up to 40 seconds with no looks at all:

- `frame-0001.jpg` ...: the camera's own pictures, five a second, untouched (what
  police ask for: the original format, nothing re-encoded or drawn on)
- `still-01.jpg` ...: larger pictures (2048 x 1536), only with
  `JARVIS_SIGHTING_STILLS=on` -- off, because changing the camera's size while it
  runs crashed the house cam's camera driver. A still only partly drawn is not kept
- `best.jpg`: the best of them (frames and stills) -- with the face model, the picture showing their
  face best of all kept (found, turned to the camera, sharp -- a blurred face loses
  even when nearer -- and large); without it,
  from the board's looks (the most of the person, sharpest, surest)
- `best-cutout.png`: the person alone, when the outline model is sure (with a face,
  cut out from a body box made from it); else `best-crop.jpg`, their box. For you
  to look at: the frames are the evidence
- `sighting.json`: times (your PC's clock, with its UTC offset), what each look
  saw, and every file's SHA-256, so a change to any of them shows
- `index.html`: plays the pictures in any browser

The face models, once: `python tools/face_model.py` (YuNet, MIT, 227 KB, finds
faces; SFace, Apache 2.0, 38.7 MB, tells faces apart; into models/faces, kept out
of git), then restart JARVIS. Run it again if you had only YuNet.

**Your face.** Stand in front of the house cam, facing it, for a few seconds; when
the sighting has ended, say "learn my face". JARVIS takes that sighting as you and
learns from every picture in it with one face turned to the camera (it needs 5).
Say it again after a sighting at night, so it knows you in any light. From then
on each sighting's record says whether it was you (in at least 3 pictures alike),
and "show me the last sighting" says "You were on your house cam..." instead of
"Someone...". No one else is ever named, and nothing of a stranger's face is kept.

**Greeted as you arrive.** "Someone's in view" is said at once, as always. Once JARVIS
knows your face, when one person comes into view of the house cam it then checks the
first pictures (for 8 seconds after they start, at most 20 after the camera saw them):
if 3 are you, it adds "It's you, sir. Welcome back." A stranger, or your face turned
away, and nothing more is said. No alert ever waits on the check. The sighting
you learn from is marked as you, and asking for the last sighting while one is still
being kept says so.

**The house cam finds faces itself.** Built with the face finder (below), the house cam
runs it after YOLO on up to 3 looks with someone in them, until one has a face in it,
and sends JARVIS that look's own picture -- so "It's you, sir" can come before live view
has even started. One picture that is clearly you (0.6 alike or more) is enough; less
alike, live view's frames carry on the check as before. The picture is kept in the
sighting as `look-01.jpg`, untouched. On the board the face finder takes about 1.3 s and
sending the picture 0.4 s, once each time someone arrives; nobody in view, nothing changes. The console says `[jarvis] face: <score> in <ms> ms, sent in <ms> ms` for each one.
At start it also says how FEMTO-ML's depthwise convs run: `by rows, both cores (check
passed)` is the fast way; `the old way` means an older FEMTO-ML or a failed check, and both
models then run as before, only slower.
What JARVIS knows of you is `~/JARVIS/faces/known.json`, on this PC only; "forget
my face" deletes it. Recognising faces of people in the street is not the same as
in your own home under data protection law: keep it to your own home.

If you close JARVIS while a sighting is being made, its pictures stay, and the next time
JARVIS starts it finishes it (best picture, `sighting.json`, `index.html`), with times from
when each picture was saved; the log says "finished".

`sightings-log.txt` says when each was made, kept, viewed and deleted. Sightings are deleted
after 31 days unless kept, and the oldest not kept go first if all of them pass
5 GB (a camera facing a street sees many people go by, a few MB each).

| Say | Does |
|---|---|
| show me the last sighting | its best picture on the panel -- and full screen on the phone, when asked there, closed with its cross -- and when it was (**free**) |
| keep the last sighting / keep that sighting | never deleted |
| learn my face | the last sighting is you: JARVIS learns your face from it (again, to learn more) |
| forget my face | JARVIS knows no one's face |
| when was I last on the house cam / when did you last see me | when, for how long, and its picture (**free**) |
| any strangers this week / when did a stranger last come | sightings not recognised as you (**free**) |
| show me sightings from last night / was anyone on the house cam yesterday | how many, when, you or someone; the newest one's picture (**free**) |
| how many times was I seen today | a count (**free**) |

**Asking about your sightings.** The questions above are answered from the sightings'
own records, on your PC, with no model or call. Times: today, yesterday, last night (6 pm
to 6 am), this morning, this afternoon, this evening, this week, last week, on Monday,
in the last hour, in the last 3 hours or 20 minutes; none means every sighting kept.
JARVIS says "not recognised as you", never "a stranger": your face has to be seen well
enough to be you. Sightings from before it knew your face are checked for it each time
JARVIS starts, and again (those not found to be you) after each "learn my face" -- so
learning your face in a dim room also re-checks last night's. Until then they're
"someone (not checked yet)", and it says how many. The picture shows on the panel, and
on the phone when asked there.

In the dark, both cameras turn their gain up further (the house cam's OV2640
to 16x, from the 2x it started with; an OV3660 to 31x, and it may keep its
shutter open longer, for fewer frames a second); daylight is as before.
Reflash after updating the sketch.

`JARVIS_SIGHTING_LABELS` (default `person`), `JARVIS_SIGHTING_QUIET` (seconds,
default 10), `JARVIS_SIGHTING_DAYS` (default 31) and `JARVIS_SIGHTING_MAX_GB`
(default 5) change what begins one, when it ends, and how long and how much is kept.

Once: `pip install onnx numpy`, then `python tools/femto_build.py` (FEMTO-ML cloned
beside JARVIS), then `pio run -e s3detect -t upload` from arduino/jarvis_camera.
It also builds the face finder into `faces/` when it can: FEMTO-ML with `--prefix`
(October 2026's third round), YuNet (`python tools/face_model.py`) and 30 or more
sightings' frames to tune it with (the first time; it keeps
`models/faces/face_detection_yunet_320x256_int8.onnx` -- delete it to tune again). If
not, it says why and builds as before. `--no-faces` leaves it out.
`pio run -e s3cam -t upload` goes back to the camera without detection.

Two boards, one sketch (arduino/jarvis_camera): `pio run -e cam -t upload` for the
ESP32-CAM ("my room cam"), `pio run -e s3cam -t upload` for the ESP32-S3-CAM ("house
cam"), plugged into its USB-C socket marked TTL. On the phone, the cameras button
opens the same grid.

## Is he there

| Say | Does |
|---|---|
| you up | I'm here, sir. |
| you awake | Always here, sir. |
| you there | For you, sir. Always. |
| you still there | Never far, sir. |
| you with me | Right here, sir. |

Seven replies, never the same one twice running. Costs nothing and
answers instantly — being asked whether you are there is not a question
worth a model request.

## Thanks, praise, affection and how he is

| Say | Does |
|---|---|
| thank you jarvis | You're welcome, sir. |
| thanks for that | My pleasure, sir. |
| cheers mate | Any time, sir. |
| well done | I do my best, sir. |
| good job jarvis | Kind of you to say, sir. |
| jarvis, you good? | Never better, sir. |
| how are you | Very well, sir. Thank you for asking. |
| jarvis, I love you | And I'm very fond of you, sir. It's an honour to look after you. |
| I like you / you're cool | The feeling's mutual, sir. You're rather good company. |
| you're my friend / will you be my friend | Always, sir. You can count on me. |
| I missed you | And I missed you, sir. Welcome back. |

Improvise freely — "excellent, thank you so much", "brilliant, cheers",
"are you okay jarvis" all work. Free and instant. Anything more than the
pleasantry itself ("thanks, now open chrome") is treated as a command.
If a language model is resting after a rate limit, "you good?" says so.

## Calendar

JARVIS keeps his own calendar, and also writes to Outlook and an `.ics`.

| Say | Does |
|---|---|
| add business meeting to my calendar | asks the date |
| March 2nd 2027 | files it |
| add dentist to my calendar for tomorrow at 9am | in one go |
| what's on my calendar | the next four |
| remove business meeting from my calendar | asks which date |
| clear my calendar | removes all — asks first |

Dates understood: "tomorrow", "next Friday", "the twenty fifth of December",
"March the second twenty twenty seven", with times.

## Markets

| Say | Does |
|---|---|
| how are the markets | Bitcoin, Ethereum, XRP and currencies |
| tell me when bitcoin moves 2 percent | sets an alert |
| what are you watching | current alert settings |
| write me a report on bitcoin | Word report, 24 hours / week / month |

Prices are always exact, never rounded. Alerts fire on a move in either
direction, once per move.

### TradingView

With the TradingView service connected (mcp.json), its readout of a coin
he watches, said and shown as a card on the HUD. **Free**: no model call.

| Say | Does |
|---|---|
| bitcoin on tradingview | the one hour chart: price, change, RSI, the Bollinger signal |
| show me ethereum on the four hour chart | another timeframe: five or fifteen minute, hour, four hour, daily, weekly, monthly |
| what's the rsi on xrp | the same readout |
| close the chart | puts the card away |

The card shows the price, the day's open, high and low, where RSI sits
between oversold and overbought, the signal, and the support and
resistance levels around the price. Prices are in dollars (the coin
against USDT on Binance) and exact. Only the numbers and the few words
expected are taken from TradingView's answer.

## Camera

Costs an API call, since it needs a vision model.

| Say | Does |
|---|---|
| what am I holding | looks and tells you |
| how about now | looks again |
| what do you see | same |
| save the picture | keeps it — or saves a fetched image instead, if one's on screen; see Images below |
| close the camera | releases it |

From the phone, tap the camera button to open the rear camera. Tap the
shutter to capture a picture and have JARVIS describe it, or tap the camera
microphone to keep the current frame and ask a spoken question about that
exact picture. The question is transcribed without being run as a desktop
command, so "what am I holding?" is asked of the photograph itself.

When JARVIS is asked to keep a phone picture, he confirms first. Saying
"yes" saves it into `JARVIS\images\` with a short descriptive filename and
a timestamp; saying no leaves it unsaved. The saved filename is based on
what the vision model described, but no extra vision request is made just
to name the file. Camera replies on the phone keep the description and
"Shall I keep it?" as separate spoken utterances so there is a deliberate
breath between them.

## Screen control

Works on whatever window is focused — any application, including a
browser. "What's on my screen" is not a required first step; each command
below looks at the live window itself, every time.

Screen control is local-first. JARVIS tries Windows UI Automation first,
because it is free and precise. If UI Automation cannot find a visible target,
he captures the active window and uses the vision model once to locate it.
The visual result is cached briefly so confirmation does not cause a second
vision request. This same fallback works when the command comes from the
phone, so the phone can remotely control the PC without using its camera.

| Say | Does |
|---|---|
| what's on my screen | describes the window |
| click send | clicks it — asks first if risky |
| type hello world | types into whatever has focus |

Examples of visual fallback commands include **"click File"**, **"click
Edit"**, or **"click the green button"** when the requested target is visible
but not exposed through Windows UI Automation. Typing still uses the currently
focused control and does not require a vision request.

A freshly loaded Chrome tab can briefly show nothing to click while its
own accessibility tree wakes up; a click that misses for that reason is
retried once automatically before giving up.

## Browsing

Read-only: goes somewhere and reads what's there. Needs the JARVIS Chrome
shortcut running (see JARVIS.md) — a separate, persistent Chrome profile
so it can run alongside your normal browser rather than needing it closed.

Reading a page's actual text — an article, its headings, saving it to a
file — is not something screen control can do at all: it only ever reads
text boxes and fields, never rendered page content. This is what fills
that gap.

| Say | Does |
|---|---|
| browse to the bbc | opens it in the attached Chrome |
| search for the offside rule | web search |
| read this page | title, length, and the opening, spoken |
| what's on this page | its headings and links |
| what page am I on | title and site, no reading |
| save this page | text saved to your JARVIS folder |

Clicking and typing on a web page are still screen control, above, same
as any other application — browsing does not change how those work.

## Blender and 3D modelling

JARVIS can model, inspect and modify Blender scenes using natural language.

| Say | Does |
|---|---|
| model this in Blender | turns the current reference into a Blender model |
| inspect the Blender scene | reads the current scene and its objects |
| make the helmet blue | modifies the current Blender model |
| isolate the chest | isolates the requested part |
| restore the model | restores Blender visibility state where appropriate |
| restore original | returns to the preserved original Blender snapshot |

### Tripo

JARVIS can also reconstruct a subject through Tripo and hand the resulting
segmented model to Blender.

| Say | Does |
|---|---|
| model Iron Man in Tripo | reconstructs the subject and opens it in Blender |
| model this using Tripo | same, using the current modelling request |

The provider name does not need to be perfectly transcribed. JARVIS uses the
meaning of the modelling request to correct obvious speech-recognition
distortions rather than depending on a fixed list of misspellings.

After Tripo reconstruction, the model can be modified through the same Blender
natural-language commands above.

## Research and reports

JARVIS can research arbitrary subjects, compare them and create source-backed
Word reports.

You do not always need to say "write a report". A research/comparison request
combined with a save request is enough.

| Say | Does |
|---|---|
| compare iPhone with Android and save it | researches both, compares them and creates the report |
| research NVIDIA, compare it with AMD and save it | same |
| research Lamborghini, compare it with Ferrari, write the report and save it | same |
| research Manchester City and save the findings in the football folder | the report, in `JARVIS\football\` |
| research Man City, compare with Liverpool and save to the football folder | same |

Any way of keeping the result counts: save, saved, store, put, keep or write
it, the findings, the results, or to a folder or file. "Research X" alone
learns facts about it instead, with no report.

For much better sources, add a free Tavily key to `.env` in the JARVIS
repo folder: `TAVILY_API_KEY=tvly-...` (tavily.com, 1,000 searches a month,
no card). Without it, Bing is used. Either way, pages that are not about
what was searched are left out, and if nothing on-topic is found he says
so instead of writing an empty report.

Reports cite a source number for each claim, say when something rests on a
single website, and mark any figure that its cited source does not contain.

Research uses the normal JARVIS provider chain: Claude first, then Groq, then
Gemini if failover is needed.

JARVIS plans searches dynamically, gathers multiple sources and synthesises
the evidence into the final report. Individual pages can fail without
aborting the whole research task; unusable sources are skipped and research
continues with the others.

Reports include a Sources section listing the sources actually used.

### Research destinations

By default reports are saved directly in the JARVIS folder.

You can name a destination folder explicitly:

| Say | Does |
|---|---|
| save it in the Cars folder | creates/uses `JARVIS\Cars\` |
| save it in the AI folder | creates/uses `JARVIS\AI\` |
| save it | uses the normal JARVIS folder |

A missing folder is created automatically. Existing reports are not
overwritten; a new unique filename is used beside previous reports.

Destination folders are direct children of the JARVIS folder. JARVIS cannot
use the feature to escape the JARVIS root.


### Asking what your reports say

| Say | Does |
|---|---|
| what did my report say about deep sleep | reads the passage, and says which report |
| what does my ESP32 report say about batteries | searches that report only |
| search my reports for energy use | same as asking what they say |
| which reports mention insurance | names each report, with its date |
| what does my report say about Aston Villa vs Birmingham City | naming a report reads its summary |

Free and local: the passage is found by meaning and read as written, with
no model call. Reports in the JARVIS folder and any folder inside it are
searched, including Reports. Asking about a report never starts a new
research run; "research X and write a report" still does.

## Connected services

Services that speak MCP (GitHub, Notion, a database, Home Assistant and many
more) can be connected by listing them in `mcp.json` in the JARVIS folder,
in the same `mcpServers` format Claude Desktop and Cursor use. Keys go in
`.env` and are referred to as `${NAME}`.

| Say | Does |
|---|---|
| name the service in the request, e.g. what's in my github issues | JARVIS uses that service's tools to answer |
| investigate … / look into … | Agent Mode, which can also use connected services |
| name the service and ask for a change, e.g. open a github issue on JARVIS titled HUD flicker | reads back exactly what it would do and asks; yes runs it |
| start recording / stop recording | OBS, instantly: **free**, no model call |
| start the replay buffer, then clip that | OBS keeps the last 30 seconds, then saves them, says which file, and CLIP SAVED flashes: **free** |
| pause the recording | OBS, at once, no question |
| switch to the (scene name) scene / mute the mic | OBS |

Uses a model request. Asking only reads: JARVIS uses tools a service marks
as read-only. A change happens only for a tool you list in that service's
`allowed_actions` in `mcp.json`, never one the service marks destructive,
and only after you say yes to the read-back within two minutes. The HUD's
outer ring counts those two minutes down, and the strip under the HUD's
telemetry shows each service lighting up as it is used.

## Memory

Facts are kept in `memory.txt`, editable by hand.

| Say | Does |
|---|---|
| my name is AvidCoder | used in the greeting |
| I am from Madrid | weather follows it |
| I prefer short answers | shortens spoken answers |
| my default project is JARVIS | for "open my project" |
| my calendar is local | stops pushing to Outlook |
| what do you know about me | reads it back |
| what do you know about my car | only what's remembered about that, or says there's nothing |
| forget about London | removes it |
| what are my gym days | retrieves the remembered gym schedule semantically |
| when do I train | finds the same memory even though the wording differs |
| what's my project | retrieves the remembered project locally |
| do I have any projects | yes/no personal-memory question can be answered locally

"Remember that…" is optional. He confirms what he understood — if he says
the vague *"I'll remember that"* rather than *"Your location is Madrid"*,
that phrasing didn't land.

Memory retrieval is local and semantic. JARVIS compares the meaning of a
question with the facts in `memory.txt`, rather than requiring the question
to repeat the exact words used when the fact was stored. This means
paraphrases such as "when do I train?" and "what's my workout schedule?" can
retrieve the same remembered fact without a hard-coded list of synonyms.

A strong personal-memory question bypasses the normal command-classifier
model call. The answer normally uses one language-model request for natural
wording, but if both providers are unavailable the best local memory match
can still be spoken directly.

The semantic retrieval system contains no personal facts itself. Facts remain
in `memory.txt`; the local model is only used to find the relevant fact.

### Learning factual subjects

This uses a live language-model request once to learn useful factual reference data, 
then stores the results locally for later questions and comparisons.

| Say                        | Does                                                  |
| -------------------------- | ----------------------------------------------------- |
| learn about Mercedes       | learns up to six useful facts and stores them locally |
| research the BMW 3 Series  | same                                                  |
| look up facts about Toyota | same                                                  |

These are model-assisted learning commands, not part of the free path at learning time.

Learned facts go to `subjects.txt`, not `memory.txt`, so researching a
hundred subjects can never push out what you told him about yourself.
Questions about them are answered locally with no API call:

| Say | Does |
|---|---|
| audi a4 boot space | reads the one stored fact that answers it |
| compare the A4 with the A6 | side by side, when both are stored |
| is the BMW better than the Mercedes | same |

A question can name a stored subject without any one fact being a
confident enough answer. "bmw 3 series history" is one: six facts are
stored, and none of them matches the word *history* closely enough for
JARVIS to recite it as the answer, even though one mentions the 1975
launch. That goes to the model — and the model is given **those six facts**
as its context, so it answers about the car.

Only when the subject itself isn't in `subjects.txt` does the model fall
back to your personal memory instead. That distinction is what stopped
"bmw 3 series history" coming back as a summary of your own cars.


### Collections

JARVIS can learn that a memory is a collection rather than a single value. Once that 
collection is learned, its current items can be added, removed, replaced and queried 
locally without another language-model request.

| Say                                                        | Does                                                                  |
| ---------------------------------------------------------- | --------------------------------------------------------------------- |
| what are my cars                                           | lists the current members of the learned cars collection              |
| what am I reading                                          | queries the current members of a learned collection such as books     |
| remove ferraris from my cars                               | removes that item locally                                             |
| which of my cars is best suited to a long motorway journey | compares the cars using only locally learned factual evidence         |
| which car would be best for a long distance trip           | the natural singular form can target the same learned cars collection |

For comparisons, JARVIS ranks only collection members for which it has learned factual
data. Members with no factual data are not guessed about, and a near-tie is reported as
insufficient evidence rather than turned into a made-up winner.

The collection name and its current items are learned from language rather than hard-coded 
lists, so the same behaviour works for cars, books, foods, projects, or another collection 
JARVIS has learned.


## Calling, WhatsApp and texting

Only from the phone — your PC has no SIM. Ask at the desk and he says so
rather than pretending.

Put people in `contacts.txt` in your JARVIS folder, one per line:

    mum: +447700900123
    dad: +447700900456
    work: +441214960000

Numbers must start with `+` and the country code. **Add `contacts.txt` to
your `.gitignore`.**

| Say | Does |
|---|---|
| call mum | opens the dialler with her number ready |
| ring dad / phone work | same |
| whatsapp dad | opens his WhatsApp conversation |
| text mum saying running late | opens a text with the message written |
| who are my contacts | lists who he can reach |

He opens it; you tap to send or call. Android won't let a web page dial
or send on its own, which is also your last look at what's about to go
out in your name.

**He matches names by how they sound**, so "dan", "done" and "daddy" all
find Dad without any of them being written down. When he's not sure he
asks — *"did you mean dad?"* — and a plain **yes** is enough. Say a
different name instead and he'll use that. Nothing is ever dialled from
a name that isn't in your file.

## Where you are

Only the phone can answer this — your PC has no idea where you are. Tap
📍 to send your position, then ask.

| Say | Does |
|---|---|
| this is home | remembers where you're standing as home |
| where am I | tells you, and how far from home |
| how far am I from home | the distance |
| am I home | yes or how far off you are |

Set home once, standing in it. He needs a fresh 📍 tap before each
question — a phone stops reporting position the moment you switch away
from the page, so he tells you *when* the reading was taken rather than
pretending to know where you are this second.

Anywhere within about 120 metres counts as home. Phone GPS isn't precise
enough to do better, and a tighter radius would say you were out while
you sat in your own front room.

Note he won't take "I'm home" as setting home — that far more often
means you've just arrived, and getting it wrong would overwrite the one
thing everything else here depends on.

## Patterns

Habits JARVIS notices from commands you ask him to carry out, kept in `patterns.txt`,
separate from `memory.txt`. Memory is what you told him; a pattern is something he works out 
from the commands he has logged you asking him to perform; he does not monitor applications 
you open or actions you take manually. Free — built from the log he already
keeps, no API call.

| Say | Does |
|---|---|
| what patterns have you noticed | lists them, and whether each is running |
| what have you noticed about me | same |
| yes (after he suggests one) | starts running it automatically |
| no (after he suggests one) | drops it, and won't ask again |
| forget the weather pattern | removes just that one |
| forget the bitcoin markets report pattern | removes just that one |
| forget all patterns | removes every one — exact phrase only, asks first |

He only mentions a habit after seeing it at least five times, across at
least four different days, at roughly the same time. Below that he says
nothing, so a few requests in one busy afternoon won't trigger anything.

Nothing runs automatically until you say yes. A suggestion is made once —
ignore it and he won't keep asking. Once confirmed, it runs at that time
each day and speaks the result, at most once a day.

Where the thing needs a subject, that's part of the habit: a nine o'clock
Bitcoin report and a five o'clock Ethereum report are two separate
patterns, not one. That's why the labels include the coin — so you always
know which one you're removing.

## Tasks

Define your own commands in `tasks.txt` in your JARVIS folder:

    task: tests
    run: pytest -q
    confirm: no

| Say | Does |
|---|---|
| what tasks do I have | lists what you've defined |
| run the tests | runs that task |
| run my build | same, for any name you defined |

He can only run what you wrote down. Nothing you say ever becomes part of
a command — speech only picks a name off your own list. Leave `confirm`
out and he'll ask first; set it to `no` for things like tests that are
safe to just run.

Tasks run in the background and he tells you when they finish, with the
last few lines of output. The full output goes to a file in your JARVIS
folder.

## Git

Set `JARVIS_REPO` in your `.env` to your repository folder — no quotes,
backslashes are fine. Reading is free; drafting a commit message costs a
call, since a model reads the diff.

| Say | Does |
|---|---|
| what have I changed | branch, staged, unstaged and untracked counts |
| what's staged | same |
| propose a commit message | drafts one from the staged diff, reads it, asks |
| commit my changes | same |
| yes | commits it |
| no | nothing happens, staging untouched |

**You stage, JARVIS commits, you push.** He never runs `git add`, `push`,
`reset` or anything else — the only thing he can do is commit exactly what
you already staged, and only after you say yes. `git log` in your own
terminal to see it land.

Signed commits work normally: he runs real git, so your GPG passphrase
prompt appears just as it would if you'd typed the command yourself.
That's also a useful tell — if a prompt appears, a real commit happened.

## The HUD's buttons

Top right of the HUD, always showing:

| Click | Does |
|---|---|
| the bar (-), in the corner | minimises: the HUD and every panel open (the Quran page, the radar, a chart...) give way to a small glowing core |
| the small core's glowing centre | brings the HUD back, with the panels that were open |
| the microphone | mutes: the PC stops listening, and the label reads MUTED; click again to unmute |

**Minimised, he carries on as normal.** He still hears you (unless muted),
still talks, and the core glows in his colour: blue waiting, green
speaking. Drag it anywhere and it stays there, the next time too. A panel he opens meanwhile, from the
phone say, appears when you bring the HUD back; one that closes itself
meanwhile stays closed.

**Muted, he still talks.** Announcements, reminders and replies are
spoken as usual, and the phone works as always: only the PC's
microphone stops counting. For saying "Jarvis" to another of his
devices in the room, or a call or a video, without the PC answering
too. Muting is not remembered: a JARVIS started again always listens.
While muted, "Jarvis, stop" is not heard either; the HUD's stop button
still works.

## The brain view

| Say | Does |
|---|---|
| show me your mind | the turning globe, pulsing with activity, with a voice halo while he speaks |
| hide your mind | closes it |

Clicking the reactor core in the HUD does the same.

While he speaks, his face rises out of the reactor core: a holographic
head in the reactor's colour, its mouth moving with his voice, blinking
and glancing, and it dissolves back into the core when he stops.
`JARVIS_HUD_FACE=0` in .env turns it off.

## The log

| Say | Does |
|---|---|
| what did you do | the last thing he changed |
| what have you done today | counts for the day |
| when did I last ask about bitcoin | the latest time, and what you said |
| have I asked you about the weather before | yes or no, how often, the latest |
| how many times did I ask about github this week | a count |
| what did I ask you about the markets | the latest few, as you said them |

Everything that changes anything is written to `jarvis-log.txt`.
Commands sent from your phone go through the same path, so they're
logged there too.

Questions about your own history are free and local, and found by
meaning: "crypto" finds "what's the bitcoin price". Add "today",
"yesterday", "this week", "last week", "this month" or "last month" to
narrow it. The first search after a long break may take a moment while
new commands are encoded; after that it is instant.

## Reminders

| Say | Does |
|---|---|
| remind me in ten minutes to call mum | spoken when due |
| what timers are running | lists them |
| cancel my reminders | cancels all — exact phrase only |

## Ending

| Say | Does |
|---|---|
| quit | shuts down cleanly |

Ctrl+C skips the cleanup, so prefer saying it.

---

## Things he says without being asked

- Battery at 80% charging, and at 50% and 30% on battery
- Disk below 10% free
- Memory above 92% for a sustained period
- A coin moving past your threshold
- A room too damp, too warm or too cold for too long (see The sensors)
- How the night went in your room, once a morning (see The sensors)
- What's in the diary for today and tomorrow, at startup
- Anything missed while he was closed, when he next starts
- A habit he's noticed, offered once — see Patterns
- Anything you've confirmed as a pattern, at its usual time

All of these reach your phone as well, and wait there until you look.

Nothing non-urgent between 10pm and 8am; it waits.

---

## When something doesn't work

**The phone won't let you grant microphone access, or notifications.** If Chrome says "this
site can't ask for your permission, close any bubbles or overlays from
other apps", something on your phone is drawing over the screen and
Android is blocking the prompt. It names no app, and it is often not one
you would suspect — a screen recorder, a blue light filter, chat bubbles,
a caller ID app. Look in Settings, Apps, Special access, Appear on top,
and turn off whatever is listed. Alternatively, tap Block deliberately,
then open the padlock menu in the address bar and set Microphone to
Allow — that route goes through settings rather than the prompt, so the
overlay doesn't block it.

**He says "That's beyond me for now, sir." or "I'm not equipped for that yet, sir."** The phrasing isn't in the
table above and the language model couldn't place it either. Try a phrase
from this file.

**He does the wrong thing.** Check the `You said:` line in the console —
usually the transcription, not the matching.

**A name is misheard.** Add it to `spelling-ignore.txt`; that list is also
fed to the transcriber, so it learns your vocabulary.

**Anything destructive needs the exact phrase.** Clearing notes, the
clipboard, the calendar, reminders or every noticed pattern will not
respond to a near miss. That is deliberate. Removing a single pattern by
name is not in that category — that one's specific enough to be safe.
