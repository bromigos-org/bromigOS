# The shift

The *shift* is what a company's AI workers are doing right now. Each worker is a *ghost*,
and each piece of work is a *session*: one lasting record of that work across its runs,
its pull requests and the devices that look at it. bromigOS reads sessions from the
*session store*, a small service in your lab, and shows the same picture everywhere.

This page is for contributors. In the manual, [The shift](../manual/src/shift.md), [The
Command Center](../manual/src/command-center.md) and [Steer a ghost](../manual/src/steering.md)
cover using it.

## What reads the shift

| Surface | Where | What it shows |
|---|---|---|
| The SHIFT tab of `bromigos lab` | `homelab/lib/bromigos_homelab/shifttab.py` | The Command Center's band (every company, a line a section, with the week's calendar strip), sessions grouped by who moves next, the selected session's plan, capabilities, events and raw stream, and the company's account windows |
| The bar's SHIFT item | `desktop/waybar/config.jsonc` (`custom/shift`), `bromigos shift bar` | Needs you (across every company, with a Command Center), working and unread counts, at EMBER level |
| Peek | `desktop/lib/bromigos_shiftpeek.py` (`bromigos shift peek`) | The session that matters most, with its top finding, and the next few |
| The shift window | `desktop/lib/bromigos_shiftwin.py` (`bromigos shift open`), its landing pages in `desktop/lib/bromigos_shiftcc.py` | Opens on the Command Center (every company): Needs you, Going on now, Coming up, Done since you last looked and the direction bar; the Calendar and the Crew; one company's sessions, one in depth |
| The Shift panel | `widgets/plugins/shift.py` | Faces by who moves next, and the account windows; one line at its smallest |
| The Flow panel | `widgets/plugins/flow.py` | Every company's line, Queued to Live, with the checks running now and the runner sets (below, "Flow") |
| The Swarm deck | `live/live/swarm_deck.py` | OPEN SESSION on a selected ship whose Herdr pane the store knows |
| The Lab deck | `homelab/live/lab_deck.py` | A task on the Tasks card opens its session |
| Settings › Lab › Shift | `desktop/settings/pages/shift.py` | The store's address, the company, the bar item |
| Notices | `desktop/lib/bromigos_shiftnotices.py` (`bromigos shift notices`, `bromigos-shift-notices.service`) | The store's notices as desktop banners, one per session or request; presence from logind |
| Settings › Notifications › Ghosts | `desktop/settings/pages/shift.py` (`bromigos shift notify`) | Quiet hours, finished work, the digest, requests in quiet hours |

![Every surface reads the shift through one module](diagrams/shift-surfaces.svg)

([diagrams/shift-surfaces.mmd](diagrams/shift-surfaces.mmd))

Every surface reads through one module,
[`homelab/lib/bromigos_homelab/shift.py`](../homelab/lib/bromigos_homelab/shift.py), so they
all use the same lanes, words and links. It ships with `bromigos-lab`, so a lab console on
plain Arch Linux can follow a shift without the desktop.

## Where the data comes from

The session store answers a read-only HTTP API. Each answer is JSON with `"schema": 1`.

| Route | Answer |
|---|---|
| `GET /v1/me` | Who you are, and the companies you belong to |
| `GET /v1/t/{company}/sessions` | Sessions, newest change first (under `sessions`), and each writer's freshness (`sources`) |
| `GET /v1/t/{company}/sessions/{id}` | One session: its work, attempts, links and capabilities |
| `GET /v1/t/{company}/sessions/{id}/events?after=N` | Its events, in order |
| `GET /v1/t/{company}/resolve?ref=…` | The session for `GS-n`, `org/repo#n` and other native ids |
| `GET /v1/t/{company}/requests?state=open` | A ghost's open requests (`Q-n`), and `GET …/requests/{Q-n}` one in full |
| `POST /v1/t/{company}/requests/{id}/answer` | Your answer (scope `ghosts:answer`) |
| `PUT /v1/t/{company}/sessions/{id}/seen` | Your read place in a session, on every device |
| `GET /v1/me/notices?after=N&wait=25` | What the store would tell you, for the desktop's notices |
| `POST /v1/me/presence`, `GET`/`PUT /v1/me/notify` | That you're at the desktop; your notification settings |
| `GET`/`PUT /v1/t/{company}/sessions/{id}/mailbox` | A session registered on this computer: whether notes reach it (scope `ghosts:send`) |
| `POST /v1/t/{company}/sessions/{id}/messages` | A note from you to a session (`ghosts:send`) |
| `GET /v1/t/{company}/sessions/{id}/editions`, `GET /v1/t/{company}/editions/{id}[/preview]` | A session's proof editions, one in full, and what a recipient would see |
| `POST /v1/t/{company}/editions/{id}/seal`, `…/revoke` | Seal or withdraw your edition (`ghosts:share`) |

The store's address is in `~/.config/bromigos/ghosts.toml`, the file `bromigos ghosts`
also reads:

```toml
url = "https://sessions.example.com"   # your lab's session store; bromigOS ships no default
company = "example-co"                 # optional: the company to show first
```

Sign in with `bromigos login`. The store accepts your Bromigos account's token. It answers
404 for an unknown company, a company you don't belong to and an unknown session alike, and
every surface says "Not found, or not a company you belong to".

`StoreSource` reads the store through `bromigos ghosts`'s own client
(`lib/bromigos_ghosts.py`, `Store`), so the token, its refresh and the error words are the
same everywhere. Its answer cache is off here, because each surface keeps its last answer and
says how old it is. A lab console without bromigos-core has no `bromigos ghosts`, so there
`StoreSource` reads the same routes with its own small HTTP reader.

Some fields the screens use:

| Field | What a screen does with it |
|---|---|
| `snapshot.next_actor`, `until` | Who moves next: `owner` reads "you". `quota` and `schedule` with `until` read "account reset at …" or "next run at …" |
| `sources` | `{adapter, last_ok_at, last_event_at, stale_after}`. A writer past its `stale_after` is named, such as "gh-ledger stopped reporting 50m ago", so an old row isn't taken for a fresh one |
| `review.verdict` | `request_changes` is a blocking finding, with its `risk` and the reviewer's `note`. `approve` goes on the proof shelf |
| `decision.recorded` | Its `what`, with the person who answered |
| `receipt.published` | Proof from the system's own `verification` records, never the agent's words |
| `capabilities.control` | Queue, steer and stop. A capability an older writer named `steer` is read when `control` is absent |
| `ghost` | `{id, roster}`. A screen shows the ghost's name, "Job · Name" ("Builder · Max"), from the cast (`lib/bromigos_ghostwords.py`, [ghosts.md](ghosts.md) "Faces"); an old lore callsign is its job's new ghost, a ghost's session that names none the ghost its kind implies, never "a ghost" and never the id |
| `open_requests`, `seen_seq` | A session with an open request is in Needs you. `seen_seq` is your read place on the store, so a session read on the phone isn't unread here |

Account windows and schedules come from the company's fleet report, the same feed
`bromigos lab tasks` reads ([lab.md](lab.md), "Tasks"). A window the report doesn't know
says how old the report is. No surface shows a percentage the source didn't give.

## The model

`shift.py` turns the store's answers into what a screen prints.

| Function | What it gives |
|---|---|
| `source()` | The store from the config, or the demo fixture when `BROMIGOS_SHIFT_DEMO` is set |
| `shift_view(sessions, seen)` | Four lanes (Needs you, Working, Waiting, Finished), counts, a headline and the next unread session |
| `capabilities(session)` | Events, Transcript, Diff, Receipt, Terminal, Screen, control (queue, steer and stop) and Message, each with the store's own sentence (`say`) and where it lives (`open`) |
| `places(session)` | The native places to attach to: a Herdr pane, BRODEC, GitHub or Plane |
| `top_finding(session, events)` | The one thing worth knowing before you open a session, from its evidence |
| `usage_lines(usage)` | Account windows, with reset times or the report's age |
| `route(company, session, seq)` | The one address of a session or an event: `/c/{company}/s/{session}/event/{seq}` |

A session counts once, in its lane. Read state is local to the computer. It is kept in
`$XDG_STATE_HOME/bromigos/shift.json` and never changes the work.

Titles, phrases and `say` sentences are other people's words. `clean()` puts each on one
line without control characters or escape sequences, and no surface reads them as markup.

## What it writes

bromigOS writes only a person's own things to the store, with their own sign-in: an answer
to a request, their read place, their presence and their notification settings; and since
slice 2b a note to a session, the mailbox of a session registered on this computer, and
their own editions' preview, seal and revoke. The code is `bromigos ghosts`'s
([ghosts.md](ghosts.md), "Requests" and "Your sessions, notes and editions"), so every
surface sends the same body, retries with the same key and reads a 409 the same way. A service reader's token
(the Lab board's) never writes. Steering and stopping happen in the place a session names.
For a fleet task, that's its GitHub issue. For a machine job, it's BRODEC. For a local coding
session, it's its Herdr pane.

**Requests on every surface.** Open requests head Needs you, the one that expires first at
the top. A request shows its category in fixed words, who asked on which session ("asked by
Security · Kai on GS-231"), the question as text (never a heading for an action), and the scope,
cost, audience and expiry each in its own field. A reserved request (money, arming, funds,
legal terms, secrets, sending as you) is the owner's alone: the TUI and the desktop ask for
its short id to be typed before they send, and no surface sends an option that would
approve one.

**Notes, mailboxes and editions on every surface.** A note is information for a session,
never an instruction and never an answer to a request. A session registered on this computer
(`bromigos ghosts register`; `local_sessions()` reads `~/.local/state/bromigos/ghosts/
registrations.json`) shows its mailbox: off (the default for your own sessions), preview
(you see each note first) or on. A session with editions, or with stored files
(`artifact.recorded`), shows its proof shelf: each edition's number, state, items, expiry,
note and, for who cut it or an owner, its audience. **Preview** shows exactly what one
recipient would see (`edition_row()` picks members, else the first account, else owners);
**Seal** fixes it for good and needs a preview first; **Revoke** withdraws it for its whole
audience. A sealed edition shows its BRODEC link, `brodec://edition/<company>/<edn_…>`:
posted in a BRODEC chat it is a card that opens the edition for its audience only (it holds
no address and grants nothing by itself). New editions are cut at a terminal (`bromigos ghosts edition new`). `shift.extras()`
reads a session's mailbox and shelf for the desktop and the TUI alike; what can't be read is
not shown.

Attaching opens that place:

- A web address opens in the browser.
- `herdr:pane/N` zooms that pane and attaches your Herdr session in the terminal. The
  dashboard steps aside and comes back when you detach.
- `brodec:job/…` starts BRODEC desktop when it's installed and names the job to pick.
  BRODEC desktop doesn't take an address yet.

## On the Lab board

On a bromigOS Server the Lab board's **Shift** place opens on every company at once
([below](#the-command-center-on-the-lab-board)); each company's room (`#c/COMPANY`,
`board/web/views/Room.tsx`) is a tap from there, in the Ghost UI: the crew by face and name ("Builder · Max"), then four
columns (**Needs you**, with the ghosts' questions first as decision cards, **Working** with
**Waiting** folded under it, **Finished** and **Answered**), then **Schedules**, **Accounts** and
**Now**.

Each ticket is a card: its face, a plain title, who · company · repository, how long, and one
sentence saying where it stands in everyday words ("Reviewed 4 times and sent back 3 times. The last
one found: the lock screen drops a theme whose folder path has a $ in it"). Every card wears a face,
an age and the company (and the repository when it's known), the finished rows and the answered
items too; a person's own session wears a person, and says who is at it ("You are editing",
"Builder · Max is editing"); who answered a decision wears their initials on a round badge, from their
name ("Ada Example" is AE; never from a role word or a one-word id, which keep the person icon),
their name in its hint (the board has no photos of people). When the newest review
sent a change back and left a point open, the card says so first in every lane, Working and Waiting
too: "The last review sent it back: the confirm token is never checked for expiry", then what the
ghost is doing now. The full review is one step away, in the ticket page's reviewer's notes. A ticket the shift stopped (stuck after two turned-down tries,
or a ghost that stopped without a change) carries its question and its choices as buttons: **Try
again, narrower**, **Hand to the coordinator**, **Drop it…** (which asks once). Each button's hint
says what it does. For the lab's owner, signed in with their account, a choice is sent as them,
and the card shows what the store and the shift said ([board.md](board.md#acting-from-the-board)).
For anyone else it shows the words to tell VECTOR ("Hand GS-240 to the coordinator to
finish."), with a copy button and why the board can't send them. A ghost's question says what
it costs and who it reaches on one quiet line ("cost $24 · reaches 2 people: the founders") and
what waits on it, and until when, on one more ("GS-231 waits on you · expires in 9h"); the phone and terminal ways to answer are folded behind the card's
**Details**, a phone icon. A finished ticket is one row: its face, title, company, what changed in the
product in two lines at most, ending at its last clause so it still reads on its own, else at a
word's end (what the ghost decided, else the pull request's
plain summary, else the ticket's own "what this is", else what done means, and only last "Merged as
#205: <title>"; never empty; the whole of it in its hint), its age and one mark, its merge; the rest of its proof and its sealed editions are on its page. The card's title opens the ticket's own page, `#c/COMPANY/s/SESSION`.
The page replaces the room rather than sitting over it, so it can be linked, reloaded and shared,
and **Esc** goes back. It shows, in order: the summary (what this is, what changed and why, why it
matters, where it stands, what we need, done means), so what changed comes before the decision; the
decision with each choice's sentence; what it looks like (when the run stored renders); the change
(what the ghost decided, and a link to the change itself: its pull request, or, until one opens, its
branch as a compare page when the store names the branch; then the ticket); the checks; the
reviewer's last notes as points, each with its status (**New**, **Still open**, **Fixed** or
**Passed**) and, apart from it, its severity (**Blocking**, **Should** or **Nit**: the gate's own,
else blocking for a point still open in a review that sent the change back, and should for the
rest; a pass has none), with the reviewer's own words a link away; and what happened, in plain
lines. Beside them: the ghost, the attachments, the facts (the reviews in the same words as the
card, "Reviewed 4 times and sent back 3 times", both from one count; the proof; the sealed
editions), and **Details** with the store's raw record. **Copy link** is an icon button with its
hint.

**The store's card and purpose line.** A store that serves them (the session store's "Cards" and
"Purpose") gives every card that asks something one shape, and the board draws it as it comes, in
the room, on the Command Center and on a ticket's page: **What it is**, **Why you**, **What was
checked**, **My pick** (the ghost's recommended choice, its label and why), then the choices as
buttons. The pick is marked on its own button, a **My pick** chip, and that button is the amber
one; it is never a separate action, and the choice goes the same way as any other. A ghost's
question reads the same: its scope as what it is, why it's yours ("Only you decide money: nobody
else may answer this."), what the ghost checked, and the option it recommends. What it is is left
out where it would say the card's title again, and a card drawn from the store's shape says why
it's yours instead of repeating the question. Each piece of work also carries a purpose line: its
goal and its state, at most six words each ("The lock screen follows the world. · Sent back;
waiting for your call."). A card shows it when the lead worded it (the store's own fact words say
no more than the card's sentence): under the title on a decision card, and leading the sentence on
any other ("Old confirm links stop working. The last review sent it back: …"). The goal shows only
when it says more than the title, and the state only when the card's sentence doesn't already
have its words. The ticket
page starts its summary with a **Purpose** line and its stage, a short bar with its words (asked,
planned, being built, built, approved and waiting to merge, merged; never past what happened). A
store from before them sends neither, and every card keeps the board's own words: the sentence,
the question, no pick.

The words are the follower's (`shift.story()`). The ticket's own fields win when its writer sent
them (`work.plain_title`, `what`, `why`, `snapshot.plain`, `snapshot.ask`, the gate's
`review.verdict.points`). Until then they are made from what the store holds, in fixed words: never
a model, never the ledger's phrase or the reviewer's Markdown. The room shows work only: a scheduled job between runs isn't waiting on anyone, so it is
under **Schedules** with its next run (the Schedules panel says how many are idle), and a tracker project's
index, VECTOR's own session and a session with no title aren't shown. Each column shows its first
few and a round **Show more** button with the number left ("+3"); opened, a list scrolls inside its
column, so the page fits one screen. Each piece of proof shows once. Ids, attempts and links are
behind **Details**, an icon button at the top. The routine controls are icons with a name and a
hover hint; the decision choices keep their words. Small text is at least the Ghost UI's `ink3`,
which clears 4.5:1 on its card in every world (a test checks each world). On a phone it's one column. The board's follower reads the session store, because the
board's own service has no network. Name the store in `/etc/bromigos/labjobs.toml`, one
table per company:

```toml
[[shift]]
url = "https://sessions.example.com"
company = "example-co"
token_file = "/etc/bromigos/shift-token"
```

| Option | What it does |
|---|---|
| `url` | Your lab's session store, at the address it serves its readers on. bromigOS ships no default. |
| `company` | The company to read. Its name is lower case letters, digits and dashes. |
| `token_file` | A file holding the reader token your store gives the Lab board. It is a plain string, not a person's sign-in: the follower sends it as it is, never refreshes it, and never uses anyone's account in its place. The file is read again on every read, so a new token counts at once with no restart. It must be a regular file (not a link) owned by root or by its folder's owner, and it is never logged. |
| `name` | The table's name. Give each its own. |
| `projects_url` | Optional: the company's projects view in its tracker (for example a saved view grouped by each project's label). The Command Center's **Projects** strip opens it when a project's chip is clicked. Without it the chips have no link. |
| `act_url` | Optional: the store's people's API, where the board sends the owner's answers and directions under the owner's own sign-in ([board.md](board.md#acting-from-the-board)). Without it the board doesn't act for this company. |

A table with no `token_file`, a file that can't be read, an empty file, or a token the store
refuses each leaves the room down, with the reason in `errors`.

The follower reads each store once a minute at most. It writes the room to
`/run/bromigos-labjobs/shift.json` with `shift.room()`:

| Part of the room | Where it comes from |
|---|---|
| A ticket in plain words | `shift.story()`: the plain title, the state sentence, the question and choices, the reviews in words (`said`, from `story_counts`), the reviewer's points with status and severity, the timeline, the change (decisions; what changed and why, from the pull request's `plain_summary` or the ghost's last decision; the pull request, its address from the session's refs when its event had none; the branch as a compare page when there is no pull request; the ticket), the checks from the receipt, and the files the runs stored |
| The card and the purpose line | The store's `card` on a stopped session (its list row or detail) and on each open request's full record (`GET /v1/t/{company}/requests/{id}`, read once per open request: a list row has none), and each session's `purpose`, cleaned by `shift.card_of()` and `shift.purpose_of()`: text only and cut at a sentence; a session's choices only of the kinds the board knows; a request's options as the board's answers by their place (`option-0`…), so the pick names the button it marks, and a pick only when it is one of the choices; a goal or state only when it is six words and 40 characters or fewer with no id, path, link or code, and a stage only one of the six. The Command Center's needs-you items get the same (`overview.clean_command`) |
| Sessions by who moves next | The store's work sessions, with each one's top finding and last event. Standing sessions (kind `schedule`, `tracker`, `assistant`) and untitled ones are left out and counted in `set_aside` (`schedules`, `other`) |
| Needs you | The company's open requests (`GET /v1/t/{company}/requests?state=open`): the category in fixed words, a *reserved* badge when only the owner answers, the question as plain text, the exact operation (scope), cost, audience, who asked on which session, when it was asked (the record's `created_at`, else its `request.opened` event) and when it expires. Never a request's `detail` |
| The crew | One face per ghost: its name ("Builder · Max", its job's mark until its portrait lands), its handle, and what it's doing now. Never "a ghost" |
| The proof shelf | Finished sessions with evidence the store recorded: a passed review, a merge, a receipt, a finished attempt's summary. Nothing a worker only claimed. Each one's sealed, unexpired editions, metadata only (`GET /v1/t/{company}/sessions/{id}/editions` on the readers' port): number, item count, note, when sealed, expiry, and whether a read-only copy is out. Never an item, an audience, a link or a draft |
| Answered | `decision.recorded` events a person made, with who. Everyone in the company sees the same attribution |
| Details | Each session's short id, attempts, provider links and places |
| Schedules and accounts | The company's fleet report (`[[fleet]]`), matched by business name. A window the report doesn't know says how old the report is |

**The board never answers.** It has no person, and its reader token can't write. Each open
request's **Details** fold says how to answer on the phone or with the command (`bromigos ghosts
answer Q-n`); the page has no form or button for it, and its tests check there is none and that nothing on the
page sends anything but a read.

`GET /api/shift` answers from `shift.json` and `fleet.json`. When a store stops answering,
the room is the last one read, marked down, and `errors` says why. Read state stays in each
browser, so two founders see the same attribution with their own unread dots.

The page's fixtures come from `board/web/tests/contract/shift.json`.
`board/web/scripts/make-shift-contract.py` makes that file with the service's own code, and
`board/tests/test_shift.py` checks it is current.

## The Command Center

Every surface opens on the *Command Center*: what needs the person and what's going on, in
**every company** they belong to at once, never one company at a time. It reads the store's
all-companies routes, through `shift.py`:

| Source method | Store route | Gives |
|---|---|---|
| `command(companies, days)` | `GET /v1/command` | `companies` (slug, name, role, `color` index), `needs_you`, `now`, `upcoming`, `done`, `counts`, `sources` |
| `calendar(start, end, companies)` | `GET /v1/calendar?from&to` | planned runs, runs that happened, deadlines, and the company's tracker: a ticket's due date and a cycle's start and end, all day (`kind`: `run`, `ran`, `deadline`, `due`, `cycle_start`, `cycle_end`; `all_day`, `date`, `ref`, `url` (the ticket in its tracker), `done`, `total`) |
| `crew(companies, days)` | `GET /v1/crew` | each company's ghosts: roles, owned jobs, this week's work, success rate, cost tier |
| `feedback(tenant, kind, ref, rating, comment)` | `POST /v1/t/{t}/feedback` | the owner's thumbs up or down (and a few words) on a session, a job or a ghost |
| `direct(tenant, text)` | `POST /v1/t/{t}/direction` | the owner's words to VECTOR, read by the company's lead like the BRODEC chat |

A service reader (the board's token) reads `/v1/svc/command`, `/v1/svc/calendar` and
`/v1/svc/crew` instead, with no person in them. A store from before these routes answers 404:
`shift.py` raises `NoCommandCenter`, and every surface shows the one-company shift as before.
`command_view()` turns an answer into the items every screen draws (the words come from
`lib/bromigos_ghostwords.py`: company chips, what each need is, calendar items, crew rows and
cost tiers), and `cal_window()`, `cal_days()`, `by_day()` and `week_counts()` lay out a day,
the 7 days from today, or the six weeks that hold a month, on the computer's own clock.

**Company colours.** The store sends an index (`color`, 0 to 7), never a colour: the
company's place in the lab's configuration. Each surface maps it onto its own hues, chosen
clear of the states' colours (amber needs you, green working, red failed):
`#3fe0c5`, `#b48cff`, `#ff8fb1`, `#7ab8ff`, `#c6f06a`, `#ffa05c`, `#4fd1d9`, `#e6d29a`. Every
item carries its company's chip: the name on a tint of its colour.

**The filter narrows; it never gates.** The company pills (All companies, then each company)
only hide the others; nothing asks for a company before showing anything. `ghosts.toml`'s
`company` sets the default for the one-company shift, never for the Command Center.

![The shift window's Command Center: Needs you with an inline answer, a drafted job's preview and a failed job; Going on now; Coming up with the week; Done since you last looked with feedback; the direction bar](images/shift-command-center.webp)

## The Command Center on the Lab board

The Lab board's Shift place (`#room`, `board/web/views/Overview.tsx`) opens on **All
companies**, never on one company: every company the `[[shift]]` tables name, on one big
screen. Three views, as tabs:

| View | Address | What it shows |
|---|---|---|
| Command Center | `#room` | The crew by face (each with its company's dot), then **Projects** (below), then four columns. **Needs you**: decisions, jobs VECTOR drafted (when it runs, what it reads, what it may write, its model, and its pull request), stuck work, failed runs, proposals, and proposals waiting in the company's tracker intake, the most urgent first. **Going on now**: who is at work, on what, for how long. **Coming up**: the rest of today, then a line a day for the week. **Done**: failures and merged changes first, then the doctor's findings, then the digests filed (a job's digests are one line a day, "10 digests filed today"), newest first within each. Each column shows its first few and a round **Show more** button with the number left ("+4"), which scrolls inside the column, so the page fits one screen. A ghost's question says what waits on the answer, and until when, in one short line ("The trailer's music waits on you · expires in 23h", from the request's `scope`, else its session), and its phone and terminal ways to answer are folded behind its **Details** (a phone icon). Each Needs you card has a clock icon, **Snooze** (below) |
| Calendar | `#room/calendar` | The week, Monday to Sunday, a column a day: every company's scheduled jobs (an hourly job is one line a day), the runs that happened with what they did, and deadlines (a request's expiry), and from the company's tracker each overdue ticket's due date ("EX-12 due: …", all day, in red), your own tickets apart ("Yours: EX-13 due: …", red while due; the board knows you by your Bromigos sign-in, and the store marks each member's tickets for it without ever learning who is looking), each ticket's own line a link to the ticket in the company's tracker (Plane or Linear, a new tab), the rest of a day's due dates, anyone else's included, as one line ("23 tickets due · EX-20, …") and each cycle's start and end with its progress ("5 of 12 done (42%)"). A line marks now. Below it, every job: when, next run, last run, what it reads, what it may write and its model (local, frontier or plan tokens) |
| Station | `#room/station` | The same answer drawn: every company's ghosts at their work on a deck of its own (below, "The station") |
| Flow | `#room/flow` | Every piece of work moving down its company's line, from picked up to live, with its GitHub Actions jobs running, the week's bursts and the runner queue (below, "Flow") |
| Crew | `#room/crew` | Each company's ghosts: role, the jobs each owns, this week's work, success rate (and what it counts), cost tier, whether it is at work now, and what is on its plate in the company's tracker (open tickets, started, due soon, the first references); an "Any ghost" card per company for the tickets on the shared account, assigned to no one ghost yet |
| Accounts | `#room/connections` | What each company has connected for its ghosts: a section a company, what needs you first, a card for everything they can use, connected or not, each saying the one useful fact (as whom, last used, "Back in 10 h · 100% used", "140 of 500 credits this week"). A Google card that needs you has **Connect** (or **Sign in again**): it asks which folders, drives or calendars hold customers' material (never read), the lab's connections receiver starts Google's sign-in under your own sign-in, and the card opens Google's page; Google sends you back to the lab, which keeps the sign-in. Email needs your decision first: its card asks what the agents may read from the company inbox (**Read everything**, **Only labels I pick**, **Not now**) and sends your choice to VECTOR as your direction, under your own sign-in; the card says "Recorded: …". Other cards that need you open what it takes. One rule for every card: a card that needs you is counted in its company's chip, comes first and is outlined. Each list shows 6 cards (one row on a wide screen), then **Show N more** |

**Projects.** One chip per active project of every company, from the company's project keeper
(a scheduled job of its ghost engine that checks each active project once a week): the
project's name, its CI on the default branch (green, red, or no runs), open bugs, days since
its last release, and the docs gaps the keeper proposed. A project that needs attention has an
amber edge and comes first. The hint on each chip says every number and check in words and
when it was checked; a click opens the company's projects view in its tracker (the
`projects_url` of its `[[shift]]` table). The numbers come with the job's record
(`GET /v1/svc/schedules`, its `projects`): numbers and states only, never a title or anything a
person wrote. Maintained projects are checked too but have no chip.

Every item wears its company's chip: a dot in the company's colour and its name. The colour
is the store's index for the company, mapped onto the same eight hues as every other surface
(`--co-0` to `--co-7` in `styles/overview.css`). The company chips in the head narrow the view and **All** brings
every company back; nothing is hidden for good, and each company's room is a link beside
them.

**Acting, like the room.** A decision's choices are buttons. For the lab's owner, signed in
with their account, a choice is sent as them: a stuck ticket's choice to the store's decide
route when the shift asked the question, an answer to a ghost's question, or else a direction
to VECTOR ([board.md](board.md#acting-from-the-board)). For anyone else it gives the words to
tell VECTOR, and still says where to answer ("Answer on phone or CLI", with `bromigos ghosts
answer Q-n`).

**Snooze.** The clock icon on a Needs you card sets it aside until later: for 1 hour, for 4
hours, until tomorrow 09:00, until Monday 09:00, or until a date and time you pick. It leaves
the list, and the column counts it under the list ("1 snoozed"). Click the count to see each
snoozed item with when it comes back; **Wake** (a back arrow) puts one back at once. When its
time comes it comes back by itself, with no reload. A snooze never lasts past the item's own
limit: a ghost's question comes back when it expires, and an item with a due date still ahead
comes back when it is due. A later time is cut to that limit, the card says "until it
expires", and a question that has already expired has no clock icon. The status line says it
too ("5 need you · 1 snoozed"); a company's chip still counts all of its items.

A snooze is kept in this browser only (its local storage, `board.overview.snoozed`), like the
company chips: another screen still shows the item, the store never hears of it, and nothing is
answered, dismissed or sent to VECTOR.

**Where it comes from.** The follower reads each session store once for all of its
companies, with the same reader token as the room, once a minute at most, on the store's
service readers' port (through `shift.py`'s `command()`, `calendar()` and `crew()`, which
take the `/v1/svc/` routes for a service reader):

| Route | Gives |
|---|---|
| `GET /v1/svc/command?companies=…&days=7` | Needs you, going on now, coming up, done, and each company's writers' freshness |
| `GET /v1/svc/calendar?companies=…&from=…&to=…` | The calendar from a week back to eight days on |
| `GET /v1/svc/schedules?companies=…` | Every job: when, what it reads, what it may write, its model tier, next and last run; the project keeper's job also each project's health (`projects`) |
| `GET /v1/svc/crew?companies=…&days=7` | Each company's ghosts and their week |
| `GET /v1/svc/stats?companies=…&days=7` | The statistics: the flow (started and fully done a day, what waits after merge), what landed, the fleet's runner sets and slots (for Flow) |
| `GET /v1/svc/checks?companies=…` | The live checks: every GitHub Actions run going or waiting in the companies' repositories, with its jobs (for Flow) |

`bromigos_homelab.overview` rebuilds every answer from a fixed list of fields (text cleaned,
addresses only http or https, ghost ids and routes checked against their shapes), so a field
it doesn't know never reaches the page; there is never a request's detail, a comment or a
person's read place on this port. The answers go to `/run/bromigos-labjobs/overview.json`,
and `GET /api/overview` answers from that file with no network. A store that stops answering
keeps its last answers, marked in `errors`. A store older than these routes answers 404: the
place then shows each company's room, as before.

When a company's ticket list is over 30 minutes old, the head says so in one line, in the
store's words: "tickets as of 14:23, 6 hours old" (the store's `ticket_lists`). A fresh list
says nothing.

The page's fixtures come from `board/web/tests/contract/overview.json`, which
`board/web/scripts/make-overview-contract.py` makes with the follower's own code from
`homelab/tests/fixtures/shift/overview.json`; `board/tests/test_overview.py` checks it is
current.

## The station

`#room/station` (`board/web/components/Station.tsx`, drawn by `board/web/lib/station/`) is the
Command Center's answer as a picture: one deck per company, each the station the Activity page's
post is drawn on, its company's name and colour on the deck's plate. **All** shows every company's
deck; a company chip narrows it to one. Every ghost the store lists for a company (its crew, and
any ghost its work names) is on that company's deck, wearing its own portrait over its head; its
name shows when the pointer or the keyboard is on it.

**One table.** Where a ghost stands is `board/web/lib/station/phases.ts`, and nothing else. The
service computes each session's **phase** from the store's raw fields before they are made plain
(`bromigos_homelab.shift.phase_of`: the session's kind first, then its lane, then the ledger's
phrase and the attempt's mode) and puts it on every `now` item of `GET /api/overview`:

| Phase or card | Where | How |
|---|---|---|
| preparing ("Starting") | the terminal, greenhouse | at work |
| writing ("Writing", "Opening the pull request") | the workshop bench | at work |
| fixing ("Writing · fix round n", a fix attempt) | the workshop bench | at work; the change is carried back there |
| checks ("Checks running", "Checking the change") | the server rack, control room | at work |
| review ("Reviewing", "Second review") | the hologram table, control room | the change on the table, its ghost standing by |
| merging ("Merging") | the landing pad | the change carried out to the shuttle; a merge sends it off |
| scheduled (a job's run) | the press, print shop | the machine runs by itself; nobody is sent |
| lead (VECTOR's own session) | the lead's console, control room | VECTOR, a hologram, at work |
| asks (a request, a proposal, a drafted job) | the comms booth, galley | standing on an amber ring |
| stuck ("Stuck ·", "Blocked ·") | where its ghost last worked, else the bench | stopped on a red ring, the room's light red |
| failed run (a job) | the press | stopped, the print shop's light red |
| waiting, done | the quarters | resting |
| elsewhere (a person's own session, a machine job) | not on the deck | listed in the strip |
| unknown (anything else) | the junction, in the corridor | on a grey ring, never in a room |

A ghost with several things at once is drawn for what waits on you first, then what is stuck,
then work; the others light their places. A ghost whose work moves on (to review, back for a
fix, out to the pad) walks there carrying a crate. Each rule's sentence is the hover hint on the
picture, and the strip under each deck says who is where in words (every ghost's face, name and
place), which is also how a phone reads it; **Zoom** enlarges one deck to scroll.

**From the picture to the work.** Pressing a ghost opens its session's own page
(`#c/COMPANY/s/SESSION`), with its choices and the link to its change; pressing a room lists
what is going on there (each opens its page) and, at the print shop, the jobs that run there with
their next run. The station has no action of its own.

**True or still.** It reads `GET /api/overview` every 15 seconds. A company whose store the
follower can't read (`health`: down) keeps its last picture, greyed and still, with a red line
saying why; a read the page can't make freezes every deck the same way. Nothing walks and no clip
plays on a frozen deck. A store never read shows nobody.

**Show me today.** The same decks played back through the day: every work session's phases come
with the company's room (`GET /api/shift`, each row's `phases`, from its events:
`shift.phase_steps`), the scheduled runs from the calendar's `ran` items. At any moment a session
is in the last phase it entered, drawn by the same table. What it can't show: sessions beyond the
newest 30 a room reads events for; how long a scheduled run lasted (the store keeps when it ran,
so a run shows for four minutes); and the reviewer's own ghost (a review seat isn't a session's).

**The ghosts' bodies.** A ghost with a body of its own (`board/web/public/post/station.json`,
`g-ID-LOOP.webp`, keyed by its cast id) walks and works in it; any other wears one of the shells'
(LINEMAN, OWL, EXO) under its portrait or its job's mark until it has one. The four bodies painted
for the old roster were re-keyed to the cast ghost each old character became (Builder, Reviewer,
Planner, CI Doctor); the others, whose new ghost already had one, were removed. A record that
still carries an old id stands in its new ghost's body. The bodies are painted on the lab
(docs/ASSETS.md). The sample day the page's tests and screenshots use
(`board/web/scripts/make-station-contract.py`: Example Co and Night Block, made up) is labelled
**Sample data** on the picture; the installed board never shows it.

## Flow

`#room/flow` (`board/web/components/Flow.tsx`, `styles/flow.css`) shows work in motion: every
piece of work on its company's **line**, a metro line of eight stations in the order work meets
them, with the GitHub Actions running now and the week behind it. The picture is put together by
one module, [`bromigos_homelab.flowline`](../homelab/lib/bromigos_homelab/flowline.py), so the
board and the desktop's Flow panel always agree; the board's follower puts its answer on
`GET /api/overview` as `flow_line`.

When the store shares its merge queue, **The merge line** appears first in Flow. Each
repository shows what waits, what is being tested and what landed. A dashed slot is free.
The ring shows how many runs finished. **Taken out** explains why a change left the queue.
Open a repository to see how long each run waited for a runner and how long it ran. Open a
change to see its session, if it has one. The arrow buttons open GitHub instead.

| Station | What is there | From |
|---|---|---|
| Queued | Work waiting for a free ghost | a `now` item whose phase is waiting |
| Picked up | A ghost has started: reading the ticket, preparing | phase preparing |
| Coding | Writing the change, or a fix round | phase writing or fixing |
| Checks | The pull request's GitHub Actions running | phase checks |
| Review | The reviewer ghost reading the change | phase review, or the statistics' `middle.review` |
| Merge | Approved, merging | phase merging, or `middle.merge` |
| Pin | Merged, waiting for the lab's pin, roll-out or publish | `middle.pin`, `roll`, `publish`, `check` |
| Live | Fully done this week | the statistics' `fully_done` |

A piece of work is drawn once, at the first of: the siding (stuck, or a ghost's question:
beside the line in amber, never on it), its live phase, the statistics' middle, fully done.
Scheduled jobs are not on the line (the Calendar and the Station show them).

**A train.** Each piece of work is a round train: its ghost's face (the cast portrait, else
its job's mark), a ring of how far its checks got (jobs done of jobs, clamped 5 to 95% so a
running ring never looks empty or full, the way Argo CD draws it), and red when a job failed.
Its hover hint says the work's title, the station in words, its checks and since when; a press
opens its session (`#c/COMPANY/s/SESSION`). A station shows at most three faces, then a `+N` chip whose
hint names the rest; every stack stays inside the card.

**The numbers agree.** The Checks station counts the work whose checks are running. The line's
head says how many of the company's Actions runs are for work on the line ("2 of 60 runs for this
work"); the rest are pull requests no ghost on the line opened (a builder's, a person's), which
the station's hint says and Checks running now lists.

**The checks.** Under the line, every Actions run going or waiting in the company's
repositories, grouped by pull request (or branch): its title (the session's when a ghost opened
it, else the run's own), each job as a chip that fills with its steps, and links to the pull
request and the run on GitHub. The store keeps these (the broker's checks watcher reads GitHub
for the App's installations, answering 304s on the App's own quota); nothing here polls GitHub,
and the page never sees a token.

**The week.** An ECharts bar a day per company: work started (pale), merged over it, and a dot
for what went fully live; bursts across companies show at a glance. Beside it, the runner sets
(running of their size, waiting for a runner) and the ghosts' slots in use.

**Motion means progress.** A train glides to its new station only when the work moved; a
check's ring grows only when a job finished; a pulse runs along the rail only while Actions are
running for that company. Nothing loops for decoration. With reduced motion asked for, nothing
moves at all. A store the follower can't read leaves its line still and says how old it is.

On a store older than `/v1/svc/stats` or `/v1/svc/checks` the line still has the Command
Center's work, and says the checks or the week aren't there.

**On the desktop.** The Flow panel (`widgets/plugins/flow.py`) draws the same line with your
own sign-in (`/v1/command`, `/v1/stats`, `/v1/checks`, through `flowline.read`), every minute
while it's on screen: a row per company, each station's count and the face of the ghost there
last, a ring on Checks for the jobs done, and the runner sets at its foot. It's still (EMBER on
the desktop). A station opens its first piece of work in the shift window.

## The SHIFT tab

The tab sits beside JOBS. Its keys are its own, and the footer lists the ones that apply.
It follows the Ghost UI's terminal form ([DRIFTGLASS.md](DRIFTGLASS.md#shape-and-type)):
no boxes, the lanes as captions in their colour, and each row a presence glyph in its state's
colour (● needs you, ○ working or waiting, ✓ done), the ghost's callsign, the title and the
time. Ids are in the session pane, not the list. The cursor is a muted band.

The footer is one line, as in the design: **space** peek, **↵** attach, **s** steer, **q** queue,
**a** answer, **m** mail, **p** profile, **n** next unseen, **?** help. The rest are in help.

| Key | What it does |
|---|---|
| j, k or ↓, ↑ | Move between sessions. Lane headings are skipped. |
| Space | Peek: open the session or question beside the list. On a narrow terminal it fills the screen. |
| Enter | Attach: open the session's own place (a Herdr pane, BRODEC, GitHub). On a question: answer it. |
| s | Steer: open the place where the session is steered, as the store's `control` capability names it, or say why there's none. |
| q | Queue a note (or an ask) from you for the session, read between its turns. |
| a | On a question: answer it (its options, a note; a reserved one asks for its short id). On a session: attach. |
| m | Mail: on a session registered on this computer, its mailbox, off, preview or on (b too). |
| p | Profile: the ghost on the session, its name, its job and handle (`@builder`) and its work on this shift. |
| n | The next session with events you haven't read. |
| Tab, Ctrl+O | Switch the session between its events and the raw stream. |
| e | The session's proof shelf: each edition, with preview, seal and revoke. |
| o | Open the session's web link. |
| / | Filter by title or id. |
| r | Read the store again. |
| Esc | Back to the list. |

Above the list, the **Command Center's band** (when the store has one): a line for each of
Needs you, Now, Coming up (the 7 days from today with their dates and a bar of jobs each, and
the next run) and Done, every company's
items with their company's colour and name. **c** opens it to a few items a section and the
rest of today's runs, and closes it again. A store without a Command Center leaves the band
out.

The lab's status line at the top is muted: its words are amber when cards want a look, and
red only when something doesn't answer or failed.

Below 100 columns the list and the session take turns. Escape returns to the list with
its cursor and filter as they were. Opening a session moves your read place on the store as
well as on this computer.

## On the desktop

Every desktop piece reads one *snapshot*, so they all agree at the same moment.
[`desktop/lib/bromigos_shiftdesk.py`](../desktop/lib/bromigos_shiftdesk.py) keeps it in
`$XDG_RUNTIME_DIR/bromigos-shift.json`:

- The bar item writes it every 30 seconds (`bromigos shift bar`).
- Peek and the Shift panel read it, and read the store again when it's older than 30
  seconds.
- The Swarm deck reads only the file. It has no network code.

One reader at a time refreshes it, under a lock. When a read fails, the snapshot keeps the
last good rows, marks them stale and says why.

The desktop's shift surfaces wear the Ghost UI, DRIFTGLASS's rounded look
([DRIFTGLASS.md](DRIFTGLASS.md#shape-and-type)): round ghost faces whose ring and motion show
their state, rounded cards, pills and Geist text, with mono kept for ids and times.

![The shift on the desktop: the bar's island, Peek open under it with a ghost's question as a decision card, and a ghost's notice with its face](images/shift-desk.webp)

### The bar's island

`bromigos shift bar` draws the bar item as a dark pill beside VECTOR: a dot and a count for
each lane that has something. Amber is "needs you", the accent is "working" and cyan is
"unread" (Settings › Lab › Shift can leave unread out). With nothing to count it reads "all
clear". A store that can't be read is a muted dash. It's EMBER: nothing moves, except one
Spark round the pill when the counts change (none under reduced motion).

With a Command Center in the store, the amber count is what needs you in **every** company,
and the hint names each one: "All companies: 6 need you (Example Co 4, Other Co 2), 4
working, 6 unread in example-co". Without one, it's the one company's.

Its hover hint starts with a sentence, "example-co: 1 needs you, 3 working, 6 unread", then
the first thing that needs you and when the store was read. That sentence is also the
item's name for a screen reader: `cffi/shift-name`, a waybar module that draws nothing,
copies the hint's first line into the item's accessible name
([`desktop/waybar/hover/bromigos-hover.c`](../desktop/waybar/hover/bromigos-hover.c),
`"accessible-name": "tooltip"`). A click opens Peek, a right-click the shift window, a
middle-click Settings › Lab › Shift.

### Peek

Peek ([`desktop/lib/bromigos_shiftpeek.py`](../desktop/lib/bromigos_shiftpeek.py)) is a rounded
dropdown under the island:

- **The decision card.** A ghost's open question comes first, as an amber card: the question
  as the title, why in a line (its cost, its reason or when it expires) and **Open**, which
  opens its answer sheet, or **Later**. With no open question, the card is the session that
  needs you, has news or is at work, with its top finding, **Open**, **Attach** (its own place)
  and **Later**.
- **Face rows**, grouped **Needs you**, **Working** and **Unread**, three to a group. A row is
  the ghost's face, the title and the time. Its hint says who, what it's doing and whether
  it's unread. A click opens it in the shift window.
- **Open the shift** at the foot, and the gear for Settings › Lab › Shift.
- **Every company.** With a Command Center, the head says "All companies · 6 need you" with a
  chip a company and its count, and the card is the most urgent thing in any company (with
  **Open**, **Command Center** and **Later**) when it isn't the shown company's own.

### One route for every entry point

A session's address is `/c/{company}/s/{session}`, with `/event/{seq}` for one event.
Every desktop entry point opens it the same way: `bromigos shift open ROUTE`.

| Entry point | What it calls |
|---|---|
| The bar item | `bromigos shift peek`, then a row's route |
| Peek | `bromigos shift open /c/…/s/…` |
| The Shift panel | `bromigos shift open /c/…/s/…` |
| The Swarm deck | `bromigos shift open /c/…/s/…` for a ship whose pane the store knows |
| The Lab deck | `bromigos shift open --ref org/repo#n` for a task |
| Any app, BRODEC's direct-link panel too | `xdg-open bromigos-shift:/c/…/s/…` |

`org.bromigos.Shift.desktop` registers the `bromigos-shift:` scheme. The window is one
GApplication (`org.bromigos.Shift`), so a second call moves the open window to the new
route. With no route it opens on the Command Center (a store without one: the last shift you
opened); `bromigos shift open command`, `calendar` (`calendar/day`, `calendar/month`) and
`crew` open those pages. A route can name a session by
its short id (`GS-226`) or a native id. The window resolves it through the store.

### The shift window

The window opens on its landing pages
([`desktop/lib/bromigos_shiftcc.py`](../desktop/lib/bromigos_shiftcc.py)), which the rail's
first three icons switch between:

- **Command Center.** The company pills at the top right (All companies first). On the left,
  **Needs you**, most urgent first: a ghost's question answered in place (its options as pills,
  the recommended one picked, then **Answer**, signed by the store; a reserved one has **Answer
  in its card**, where its short id is typed), a job VECTOR drafted with its preview (when, in
  its company's time and the next run in yours; what it reads; what it may write; the model
  tier; its role; the pull request) and the request's own options, a failed job, stuck work and
  proposals with **Open**. On the right, **Going on now** (a face, the company, the title, its
  phrase and how long), **Coming up** (today's runs and deadlines, and the 7 days from today,
  each with its own date and a bar of its jobs, today in the accent, read from the week's
  calendar on this computer's clock; it opens the Calendar) and **Done since you last looked**: each with 👍, 👎 and 💬 for a few
  words (owners only), which never change anything by themselves; opening one moves the read
  place on every device. The **direction bar** runs along the foot: a pill for the company it
  goes to (it asks when you own more than one), and what you type goes to VECTOR through that
  company's lead, the same as your BRODEC chat.
- **Calendar.** A week from today (the default), a day or a month, with back, Today and on.
  An event is a card edged in its company's colour: its time, runs folded for an hourly job
  (×24), its title, and its state as an icon (planned, running, filed, failed or missed, paused,
  a deadline); past runs are dimmed, failed ones red, deadlines amber. Its hint says the
  company, what it reads and may write, the model tier and the ghost that wears it. A month
  cell has the day, its runs, a warning for a failure and the first three jobs. A ticket's
  due date from the company's tracker reads "EX-12 due: …" ("Yours: …" for your own), and a
  click on it, in the day, week or month, opens the ticket in the tracker (Plane or Linear) in
  your browser. In the day and week, any other event, and a day's folded due dates ("23 tickets
  due"), opens its session; in the month, the rest are not links.
- **Crew.** Each company's ghosts as cards: the face, the callsign, the roles, "at work" when
  it is, the share of its work that lands (merged pull requests, or job runs that filed) with
  its basis in the hint, this week's work, the jobs it owns and its cost tier.

Opening anything from them (a card, a row, an event) goes to the sessions page at that route.

![The calendar's week: every company's jobs by day, each edged in its company's colour](images/shift-calendar.webp)

![The crew: every company's ghosts as cards, with face, roles, work this week and cost tier](images/shift-crew.webp)

The same three views as a short loop, made from the pictures above by `tools/media/clip.py`:

![A short loop: the Command Center, the calendar's week, the crew, then one session](images/command-center-tour.webp)

**The sessions page** (the rail's fourth icon) has four parts, left to right, in the Ghost UI:

![The shift window: the rail, the Shift column with face rows, REDLINE's session with its blocking finding, plan and folded work, and the proof pane](images/shift-window.webp)

- **The rail.** Icons for the Command Center, the Calendar, the Crew and the sessions, then
  VECTOR, the tour and reading the store again, with Settings › Lab › Shift at the foot.
- **The Shift column.** The company as pills, then the lanes as face rows: **Needs you**,
  with the ghosts' open questions first, **Working**, **Waiting** and **Done** (folded). A row
  is a face, the ghost's callsign, a plain title, one changing line and the time; ids are
  left out. Ctrl+F finds a session by its words or id. The account windows are one line at
  the foot, above VECTOR's composer: what you type there goes to VECTOR with `bromigos
  vector ask`, and he answers in his console.
- **The session.** Its ghost's face, title and name ("Builder · Max", from the cast; a session
  whose record names no ghost wears the ghost its kind implies, and a person's own says so),
  company and where it came from,
  then three actions:
  - **Watch** follows its events in a terminal (`bromigos ghosts watch`). Watching never
    takes control.
  - **Take the wheel** opens the session's own place, such as its Herdr pane, BRODEC or
    GitHub.
  - **Stop** opens the place the store gives for stopping. Where Stop is offered, the
    window says that it ends the run now and sends the work to checks and review.
    Restart the ticket manually.

  Below them come a ghost's open question as a decision card, the top finding (red when the
  last attempt failed or a review blocks), the result card of finished work (Done, what was
  delivered, its checks), the plan, and the work folded to one line a step under "Worked
  45m": a verb, what it touched and when, with a failed step in red. Ctrl+O shows the raw
  event stream instead. Its ids, attempts and engines, its links and what the store can show
  of it are under **Details**. The composer at the foot leaves the session a note
  (**Queue**). **Steer** and **Stop** open the place that owns them, as the store says.
- **The proof pane.** What the session's shell can show: terminal, diff, screen and
  transcript, each in the store's own words, with **Open** where it lives. Under it is
  **Proof so far**: the checks as pills, from the system's own records (checked, not checked,
  or a review that blocks; a ghost's own summary is shown as claimed), and the proof shelf.

A ghost's face opens its profile: its face, name, job and handle, state and its work on this shift. Esc
closes it.

### Answering on the desktop

Selecting a question in the window, or opening `/c/{company}/s/{session}/request/Q-n`, shows
it as an amber decision card: who asks, the question as the title, why, what it costs and
whom it reaches, its options, a note, **Answer** and **Not now**. Its short id, request id,
scope and expiry are under **Details**, and the session it's about is one click away in the
proof pane. The card says what the store said: "Answered Q-41: From support.", "Someone
answered first. Answered on the phone at 08:14: …", or, for a revised question, reads it
again and shows it as it stands. A request you aren't eligible for shows no controls. A
reserved one asks you to type its short id before **Answer** works.

### Mailboxes and the proof shelf on the desktop

A session registered on this computer shows a **Mailbox** card with three linked choices, Off,
Preview and On, and what reaches it ("On preview: you see each note first. From ghost,
vector. 1 waiting."). A change is sent at once and read back. A session whose pane moved on
says to register again. Under **Proof so far**, each edition of the proof shelf shows its
state, items and audience, with **Preview**, **Seal** (only on a draft) and **Revoke**, and
under it what the store said. A session with stored files and no edition says how to cut one.

### Notices

`bromigos shift notices` follows `GET /v1/me/notices` (long-poll, 25 seconds) as the user
service `bromigos-shift-notices.service`. The bar item starts it once a store is set up and
no follower has written its heartbeat (`$XDG_RUNTIME_DIR/bromigos-shift-notices.alive`) in two
minutes. It keeps its cursor and each banner's id in `$XDG_STATE_HOME/bromigos/shift-notices.json`.

| Notice | On the desktop |
|---|---|
| `action: show` or `update`, `deliver: banner` | One banner per `collapse_key`: notify-send with that key's replace id, so an update replaces it in place. A click opens `open` in the shift window |
| `action: retract` | The banner is withdrawn (`org.freedesktop.Notifications.CloseNotification`) |
| `deliver: card` | No banner: you're on another surface. The bar reads again |
| `deliver: held` | Kept until `hold_until`, then shown, unless a retract came first |
| any, while the screen is locked | The banner says only `lock_text`, "A shift needs you". The because line replaces it after unlock |

A banner shows the ghost's face as a round icon (a public ghost's, from
`/usr/share/bromigos/ghosts/faces`), the request's question as its title (read from the
store) and the because line under it. Above them is "Shift · company · ghost": the app name,
which dunst's `[bromigos_shift]` rules match. A question that needs you is an amber card, not
the critical red. A locked screen shows none of it: no face, no question, only "A shift needs
you".

A left click on a banner opens it. dunst's `mouse_left_click` is `do_action, close_current`:
it runs the banner's default action, then closes it, and a notice with no action just
closes. It used to be `close_current`, so a click closed the banner without opening anything
(the middle click opened it). dunst takes the mouse keys only in `[global]`, not in a rule
for one app: a rule's `mouse_left_click` is refused ("in the wrong section"). Both were tested
in the nested desktop, with a real dunst and a real left click through Hyprland's virtual
pointer. The same fix makes "click to annotate" on a screenshot's notice and "click here to
stop" on a recording's work as they say.

Request notices are critical, failures and results normal, the digest low. While logind
says the session is neither idle nor locked (`IdleHint`, `LockedHint`), it posts presence
(`surface: desktop`) once a minute, which the store keeps for two minutes.

### The tour

The first time the window opens with no route, it offers a tour of five steps
([`desktop/lib/bromigos_shifttour.py`](../desktop/lib/bromigos_shifttour.py)):

1. Say it.
2. It's on it.
3. Peek first.
4. Find the proof.
5. Take it back.

It wears the Ghost UI: numbered round steps, a rounded card, pills. Each step shows how it
goes **Today**, without the shift, beside how it goes **With the shift**. **Try it** opens the
real surface: VECTOR, Settings, Peek or the window. No step shows a number or a session of
its own. What you see when you try it is your own shift.

Closing the tour marks it seen in `$XDG_STATE_HOME/bromigos/shift.json`. After that the
window opens straight on the last shift you opened. The window's tour button opens it again.

### The shift doctor

The *shift doctor* is a scheduled job in the lab (`shift-doctor`) that checks a company's shift:
whether work flows, whether lanes wait for runners, whether the board reads the store, and
more. It runs in the lab, not on this computer. Each run adds reports to its own session in
the store.

```sh
bromigos shift doctor                         # its 10 newest reports, newest last
bromigos shift doctor --events 30 --json      # more of them, as JSON
bromigos shift doctor --run --company example-co
```

`--run` asks the lab to run its checks now. It is an owner's choice on the job, the same as
`bromigos ghosts schedule run shift-doctor` ([ghosts.md](ghosts.md)), which it calls: the next
tick starts the run with every guard a planned run has. The command waits for the tick (up to
15 minutes; `--no-wait` only asks), then shows the reports. Whatever that command
prints, a refusal included (not an owner, no such job in this lab), is passed on with its
words and exit code. With `--json`, `--run` prints only that command's output, byte for byte,
and ends with its exit code: run `bromigos shift doctor --json` afterwards for the reports.
When the run went through but the reports can't be read afterwards, the command keeps the
run's output and exit code and says on stderr why the reports are missing.

The reports are those of the session titled exactly "Shift doctor", character for character.
A job with another title, such as "Shift doctor archive", "shift doctor" or " Shift doctor ",
is a different job. When two sessions have that title, the command names both and stops
(exit 4), and `bromigos shift open` opens either.

`--company` picks the company, else the one in `~/.config/bromigos/ghosts.toml`, else the
first you belong to. When the company has no shift doctor session yet, it says so. `--json`
prints `{"kind": "shift.doctor", "company", "job", "session", "reports"}`. Exit codes: 0 done,
2 bad input, 3 refused or bromigos-lab missing, 4 the store can't be read; a refused `--run` ends with the code `bromigos ghosts schedule run` gave.

### Settings

**Settings › Notifications › Ghosts** reads and writes your notification settings on the
store, per company, through `bromigos shift notify` and `bromigos shift notify set`: quiet
hours (in this computer's time zone), `completions` (notify, digest or off), `digest_at`, and
`critical_through_quiet`. They're the store's, so the phone and watch follow them too.

**Settings › Lab › Shift** writes two files:

| File | Keys | Shared with |
|---|---|---|
| `~/.config/bromigos/ghosts.toml` | `url`, `company` | `bromigos ghosts`. Other keys are kept |
| `~/.config/bromigos/shift.toml` | `bar`, `unread` | Only this computer |

What a company's ghosts may do on their own is set in its business manifest
([business.md](business.md)). It belongs to the company, so it's the same on every device.

All of Settings wears the Ghost UI ([`style.py`](../desktop/settings/bromigos_settings/style.py)):
libadwaita's colours set from the theme's Ghost UI tokens, rounded borderless lists, pill
buttons and toggles, Geist in sentence case.

### The Shift panel and the windows' corners

The Shift panel (`widgets/plugins/shift.py`) draws the window's face rows in a rounded card in
the theme's Ghost UI colours: each ghost's round face with its state's ring and dot, its
callsign and title, one line of state and the time. At its compact size it's one line: the
faces of who moves next, then the sentence. Its hints name the ghost and the work, not ids.

Hyprland gives the shift window, Settings and BRODEC (`org.bromigos.Shift`,
`org.bromigos.Settings`, `ai.brodec.Desktop`) 14 px corners with one window rule in
`desktop/hypr/hyprland.lua`. Every other window keeps `rounding = 0`. The rule was checked in
the nested desktop: no config errors, 14 for those three classes and 0 for any other.

## Fixtures and the demo

The fixture [example-co.json](../homelab/tests/fixtures/shift/example-co.json) holds one made-up
company, `example-co`, shaped like the store's answers, with two open requests (one
reserved), an unread session, notices and notification settings. Its `"command"` names
[example-co.command.json](../homelab/tests/fixtures/shift/example-co.command.json), the
Command Center, calendar and crew answers for two made-up companies, `example-co` and
`other-co`. Its times are relative
(`"-5m"`), so it reads the same whenever it runs. A demo answer is kept in memory only.

Only tests and the demo flag read it. `bromigos lab shift --demo FILE` and
`BROMIGOS_SHIFT_DEMO=FILE` show a fixture file instead of the store. A demo never writes
the shared snapshot. Without the flag, a surface shows real data or says why it has none.

`bromigos shift render window|peek OUT.png --demo FILE [--route ROUTE]` draws the window or
Peek from a fixture; `--route` also takes `command`, `calendar`, `calendar/day`,
`calendar/month` and `crew` (with none, the Command Center). It needs a display, such as a headless weston of its own.

## Tests

```sh
cd homelab
PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift.py'
PYTHONPATH=lib python -m unittest discover -s tests -p 'test_lab_shift.py'
PYTHONPATH=lib:../lib python -m unittest discover -s tests -p 'test_flowline.py'
```

`SHIFT_SHOTS=DIR` also writes the tab's screens as SVG into `DIR`.

`test_lab_shift_soak.py` runs one SHIFT tab test 50 times in a row, in every run of the
homelab tests. Each time, the app must close with its timers stopped and nothing left to do.
It also fails when a SHIFT tab test waits a fixed time (`pilot.pause(0.5)`, a `sleep`)
instead of `settle()`. Run the soak with Textual installed and enable the CI check
that treats skips as failures.

```sh
cd homelab && BROMIGOS_NO_SKIPS=1 PYTHONPATH=lib:../lib:tests python -m pytest -q tests/test_lab_shift_soak.py
```

```sh
cd desktop && PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift_desktop.py'
cd desktop && PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift_notices.py'
cd widgets && python -m unittest discover -s tests -p 'test_plugin_shift.py'
cd widgets && python -m unittest discover -s tests -p 'test_plugin_flow.py'
```

The desktop tests draw the window and Peek on a private headless weston when GTK 4 and
weston are installed. They skip otherwise.
