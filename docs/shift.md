# The shift

The *shift* is what a company's AI workers are doing right now. Each worker is a *ghost*,
and each piece of work is a *session*: one lasting record of that work across its runs,
its pull requests and the devices that look at it. bromigOS reads sessions from the
*session store*, a small service in your lab, and shows the same picture everywhere.

This page is for contributors. The manual's [Lab chapter](../manual/src/lab.md) covers
using it.

## What reads the shift

| Surface | Where | What it shows |
|---|---|---|
| The SHIFT tab of `bromigos lab` | `homelab/lib/bromigos_homelab/shifttab.py` | Sessions grouped by who moves next, the selected session's plan, capabilities, events and raw stream, and the company's account windows |
| The bar's SHIFT item | `desktop/waybar/config.jsonc` (`custom/shift`), `bromigos shift bar` | Needs you, working and unread counts, at EMBER level |
| Peek | `desktop/lib/bromigos_shiftpeek.py` (`bromigos shift peek`) | The session that matters most, with its top finding, and the next few |
| The shift window | `desktop/lib/bromigos_shiftwin.py` (`bromigos shift open`) | Sessions on the left; one session's plan, finding, places, capabilities, transcript and events on the right |
| The SHIFT panel | `widgets/plugins/shift.py` | The sessions by who moves next, and the account windows |
| The Swarm deck | `live/live/swarm_deck.py` | OPEN SESSION on a selected ship whose Herdr pane the store knows |
| The Lab deck | `homelab/live/lab_deck.py` | A task on the Tasks card opens its session |
| Settings › Lab › Shift | `desktop/settings/pages/shift.py` | The store's address, the company, the bar item |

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

## Read-only

Nothing in bromigOS writes to the store. Steering, stopping and answering happen in the
place a session names. For a fleet task, that's its GitHub issue. For a machine job, it's
BRODEC. For a local coding session, it's its Herdr pane.

Attaching opens that place:

- A web address opens in the browser.
- `herdr:pane/N` zooms that pane and attaches your Herdr session in the terminal. The
  dashboard steps aside and comes back when you detach.
- `brodec:job/…` starts BRODEC desktop when it's installed and names the job to pick.
  BRODEC desktop doesn't take an address yet.

## On the Lab board

On a bromigOS Server the Lab board's **Shift** place (`#room`, `board/web/views/Room.tsx`)
shows each company's room. The board's follower reads the session store, because the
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

A table with no `token_file`, a file that can't be read, an empty file, or a token the store
refuses each leaves the room down, with the reason in `errors`.

The follower reads each store once a minute at most. It writes the room to
`/run/bromigos-labjobs/shift.json` with `shift.room()`:

| Part of the room | Where it comes from |
|---|---|
| Sessions by who moves next | The store's sessions, with each one's top finding and last event |
| Asked | The company's open requests (`GET /v1/t/{company}/requests?state=open`): the category in fixed words, a *reserved* badge when only the owner answers, the question as plain text, the exact operation (scope), cost, audience, who asked on which session, and when it expires. Never a request's `detail` |
| On shift | One card per ghost: its callsign from the public roster, the sessions it's on and what it's doing now. A ghost that isn't on the public roster is a plain mark (◇), never a name |
| The proof shelf | Finished sessions with evidence the store recorded: a passed review, a merge, a receipt, a finished attempt's summary. Nothing a worker only claimed |
| Answered | `decision.recorded` events a person made, with who. Everyone in the company sees the same attribution |
| Detail | Each session's attempts, provider links and places |
| Schedules and accounts | The company's fleet report (`[[fleet]]`), matched by business name. A window the report doesn't know says how old the report is |

**The board never answers.** It has no person, and its reader token can't write. Each open
request says "Answer on phone or CLI" with the command (`bromigos ghosts answer Q-n`); the
page has no form or button for it, and its tests check there is none and that nothing on the
page sends anything but a read.

`GET /api/shift` answers from `shift.json` and `fleet.json`. When a store stops answering,
the room is the last one read, marked down, and `errors` says why. Read state stays in each
browser, so two founders see the same attribution with their own unread dots.

The page's fixtures come from `board/web/tests/contract/shift.json`.
`board/web/scripts/make-shift-contract.py` makes that file with the service's own code, and
`board/tests/test_shift.py` checks it is current.

## The SHIFT tab

The tab sits beside JOBS. Its keys are its own, and the footer lists the ones that apply.

| Key | What it does |
|---|---|
| j, k or ↓, ↑ | Move between sessions. Lane headings are skipped. |
| Enter | Open the session. On a narrow terminal the session fills the screen. |
| Tab | Switch the session between its events and the raw stream. |
| Ctrl+O | The raw stream. |
| n | The next session with events you haven't read. |
| a | Attach: open the session's own place. |
| o | Open the session's web link. |
| / | Filter by title or id. |
| Esc | Back to the list. |

Below 100 columns the list and the session take turns. Escape returns to the list with
its cursor and filter as they were.

## On the desktop

Every desktop piece reads one *snapshot*, so they all agree at the same moment.
[`desktop/lib/bromigos_shiftdesk.py`](../desktop/lib/bromigos_shiftdesk.py) keeps it in
`$XDG_RUNTIME_DIR/bromigos-shift.json`:

- The bar item writes it every 30 seconds (`bromigos shift bar`).
- Peek and the SHIFT panel read it, and read the store again when it's older than 30
  seconds.
- The Swarm deck reads only the file. It has no network code.

One reader at a time refreshes it, under a lock. When a read fails, the snapshot keeps the
last good rows, marks them stale and says why.

### One route for every entry point

A session's address is `/c/{company}/s/{session}`, with `/event/{seq}` for one event.
Every desktop entry point opens it the same way: `bromigos shift open ROUTE`.

| Entry point | What it calls |
|---|---|
| The bar item | `bromigos shift peek`, then a row's route |
| Peek | `bromigos shift open /c/…/s/…` |
| The SHIFT panel | `bromigos shift open /c/…/s/…` |
| The Swarm deck | `bromigos shift open /c/…/s/…` for a ship whose pane the store knows |
| The Lab deck | `bromigos shift open --ref org/repo#n` for a task |
| Any app, BRODEC's direct-link panel too | `xdg-open bromigos-shift:/c/…/s/…` |

`org.bromigos.Shift.desktop` registers the `bromigos-shift:` scheme. The window is one
GApplication (`org.bromigos.Shift`), so a second call moves the open window to the new
route. With no route it opens the last shift you opened. A route can name a session by
its short id (`GS-226`) or a native id. The window resolves it through the store.

### The tour

The first time the window opens with no route, it offers a tour of five steps
([`desktop/lib/bromigos_shifttour.py`](../desktop/lib/bromigos_shifttour.py)):

1. Say it.
2. It's on it.
3. Peek first.
4. Find the proof.
5. Take it back.

Each step shows how it goes **TODAY**, without the shift, beside how it goes with it
(**PROPOSED**). **TRY IT** opens the real surface: VECTOR, Settings, Peek or the window. No step
shows a number or a session of its own. What you see when you try it is your own shift.

Closing the tour marks it seen in `$XDG_STATE_HOME/bromigos/shift.json`. After that the
window opens straight on the last shift you opened. The **?** in the window's header opens
the tour again.

### Settings

**Settings › Lab › Shift** writes two files:

| File | Keys | Shared with |
|---|---|---|
| `~/.config/bromigos/ghosts.toml` | `url`, `company` | `bromigos ghosts`. Other keys are kept |
| `~/.config/bromigos/shift.toml` | `bar`, `unread` | Only this computer |

What a company's ghosts may do on their own is set in its business manifest
([business.md](business.md)). It belongs to the company, so it's the same on every device.

## Fixtures and the demo

The fixture [example-co.json](../homelab/tests/fixtures/shift/example-co.json) holds one made-up
company, `example-co`, shaped like the store's answers. Its times are relative (`"-5m"`), so
it reads the same whenever it runs.

Only tests and the demo flag read it. `bromigos lab shift --demo FILE` and
`BROMIGOS_SHIFT_DEMO=FILE` show a fixture file instead of the store. A demo never writes
the shared snapshot. Without the flag, a surface shows real data or says why it has none.

`bromigos shift render window|peek OUT.png --demo FILE [--route ROUTE]` draws the window or
Peek from a fixture. It needs a display, such as a headless weston of its own.

## Tests

```sh
cd homelab
PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift.py'
PYTHONPATH=lib python -m unittest discover -s tests -p 'test_lab_shift.py'
```

`SHIFT_SHOTS=DIR` also writes the tab's screens as SVG into `DIR`.

```sh
cd desktop && PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift_desktop.py'
cd widgets && python -m unittest discover -s tests -p 'test_plugin_shift.py'
```

The desktop tests draw the window and Peek on a private headless weston when GTK 4 and
weston are installed. They skip otherwise.
