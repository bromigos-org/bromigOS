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

Every surface reads through one module,
[`homelab/lib/bromigos_homelab/shift.py`](../homelab/lib/bromigos_homelab/shift.py), so they
all use the same lanes, words and links. It ships with `bromigos-lab`, so a lab console on
plain Arch Linux can follow a shift without the desktop.

## Where the data comes from

The session store answers a read-only HTTP API. Each answer is JSON with `"schema": 1`.

| Route | Answer |
|---|---|
| `GET /v1/me` | Who you are, and the companies you belong to |
| `GET /v1/t/{company}/sessions` | Sessions, newest change first |
| `GET /v1/t/{company}/sessions/{id}` | One session: its work, attempts, links and capabilities |
| `GET /v1/t/{company}/sessions/{id}/events?after=N` | Its events, in order |
| `GET /v1/t/{company}/resolve?ref=…` | The session for `GS-n`, `org/repo#n` and other native ids |

The store's address is in `~/.config/bromigos/ghosts.toml`, the file `bromigos ghosts`
also reads:

```toml
url = "https://sessions.example.com"   # your lab's session store; bromigOS ships no default
company = "example-co"                 # optional: the company to show first
```

Sign in with `bromigos login`. The store accepts your Bromigos account's token, and it
answers "not found" for a company you don't belong to.

Account windows and schedules come from the company's fleet report, the same feed
`bromigos lab tasks` reads ([lab.md](lab.md), "Tasks"). A window the report doesn't know
says how old the report is. No surface shows a percentage the source didn't give.

## The model

`shift.py` turns the store's answers into what a screen prints.

| Function | What it gives |
|---|---|
| `source()` | The store from the config, or the demo fixture when `BROMIGOS_SHIFT_DEMO` is set |
| `shift_view(sessions, seen)` | Four lanes (Needs you, Working, Waiting, Finished), counts, a headline and the next unread session |
| `capabilities(session)` | Events, Transcript, Diff, Receipt, Terminal, Screen, steering and Message, each with the store's own sentence (`say`) and where it lives (`open`) |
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

## Fixtures and the demo

The fixture [example-co.json](../homelab/tests/fixtures/shift/example-co.json) holds one made-up
company, `example-co`, shaped like the store's answers. Its times are relative (`"-5m"`), so
it reads the same whenever it runs.

Only tests and the demo flag read it. `bromigos lab shift --demo FILE` shows a fixture file
instead of the store. Without the flag, a surface shows real data or says why it has none.

## Tests

```sh
cd homelab
PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift.py'
PYTHONPATH=lib python -m unittest discover -s tests -p 'test_lab_shift.py'
```

`SHIFT_SHOTS=DIR` also writes the tab's screens as SVG into `DIR`.
