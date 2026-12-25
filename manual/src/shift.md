# The shift

The *shift* is what your companies' AI workers are doing right now, and what they need from
you. Each worker is a *ghost*: an AI coding agent that picks up work, makes the change and
opens a pull request. Each piece of its work is a *session*, one record that keeps its runs,
links and events together. VECTOR, the desktop's AI assistant, hands out the work.

On the desktop the shift is a small pill on the bar with coloured dots and counts, a quick
look called Peek, and a window of its own. The same shift shows in the lab console, in a terminal
and on the Lab board. Every one of them opens the same sessions.

This page covers where the shift shows and how to set it up.
[The Command Center](command-center.md) is the view that opens first, across every company
you belong to. [Steer a ghost](steering.md) covers what you can change, and from where.

## What you need

The shift reads a *session store*: a small service in your homelab that collects your
ghosts' work. bromigOS ships only the reader, so you need a lab that runs a session store.

1. Put the store's address in `~/.config/bromigos/ghosts.toml`:

   ```toml
   url = "https://sessions.example.org"
   company = "example-co"
   ```

   Put your own lab's address in place of `sessions.example.org`. `company` is optional.
   It picks the company whose sessions the shift window lists first, if you belong to more
   than one.

2. Sign in to your [Bromigos account](bromigos-account.md):

   ```bash
   bromigos login
   ```

You can also set the address in **Settings › Lab › Shift**. The store shows you a
company's work only if your account is a member of that company.

### Until it's set up

Each place says something different while no session store is set up:

| Where | What you see |
|---|---|
| The bar's pill | Nothing. It stays hidden. |
| Peek (`bromigos shift peek`) | "No session store is set up", and how to add one. |
| The shift window | "No session store is set up", with where to set it. |
| Notices | Nothing. No banner comes until a store is set up. |
| The Shift panel | "No session store yet", with an **Open Settings** button. |
| The Swarm deck | A selected ship's button reads **SHIFT**, not **OPEN SESSION**. It opens the shift window, which says none is set up. |
| The Lab deck | Clicking a task on the Tasks card opens the shift window, which says none is set up. |
| The lab console's Shift tab | That none is set up, and nothing else. |
| `bromigos ghosts` | That the address isn't set. It exits with status 2. |
| The Lab board | It has its own settings. Until it has read a company's store, a banner says so. See [The Lab board](lab-board.md). |

Once the store is set up, the pill says **Sign in again** when your sign-in has expired. It
shows a dash (–) when the store can't be read. Hover over it to see why.

## Where it shows

| Place | How to open it | What it's for |
|---|---|---|
| [The bar's pill](#the-bar) | It's on the bar, beside VECTOR. | Counts at a glance. |
| [Peek](#peek) | Click the pill. | The one thing that matters most, and a few faces. |
| [The shift window](#the-shift-window) | Right-click the pill, or run `bromigos shift`. | Everything: the Command Center, the calendar, the crew and each session in full. |
| [Notices](#notices) | They come to you. | A banner when a ghost asks something, or work finishes or fails. |
| [The Shift panel](#the-shift-panel) | Add it in edit mode. | Faces on your desktop. |
| [The Flow panel](#the-flow-panel) | Add it in edit mode. | Every company's work moving from queued to live. |
| [The lab console's Shift tab](lab.md#the-shift) | `bromigos lab shift` | The same shift in a terminal dashboard. |
| [`bromigos ghosts`](ghosts.md) | Run it in a terminal. | The Command Center and each session as text, and scripts. |
| [The Lab board](lab-board.md) | Its **Shift** place. | Every company on one big screen. |

BRODEC, a separate app, can show the shift too. Its own help covers it. This manual covers
the places bromigOS itself ships.

On the desktop every ghost shows its face in a circle. The ring shows its state: amber when
it needs you, the theme's accent colour when it's at work, dimmed while it waits. A ghost
that isn't on the public roster shows as `◇`.

![The bar's pill beside VECTOR, Peek open under it with a ghost's question at the top, and a ghost's notice with its face](images/shift-desk.webp)

### The bar

The pill beside VECTOR counts three things, across every company you belong to:

- an amber dot: what needs you;
- a green dot: what's being worked on;
- a cyan dot: what has news you haven't read.

It says "all clear" when none of these has anything. Hover over it to read the same in
words. A screen reader reads that sentence too.

| On the pill | What it does |
|---|---|
| Click | Open Peek. |
| Right-click | Open the shift window, on the Command Center. |
| Middle-click | Open **Settings › Lab › Shift**. |

### Peek

Peek is a small drop-down under the pill. It shows the one thing that matters most first,
as a card:

- a ghost's question, if one is waiting. **Open** opens it in the shift window, where you
  answer it. **Later** closes Peek, and the question stays in Needs you.
- the most urgent thing in another of your companies, when that's where it is. The card
  names the company. **Open** opens it, and **Command Center** opens everything that needs
  you, in every company.
- otherwise, the session that matters most and its latest finding. **Attach** opens it where
  it lives, such as its terminal pane or GitHub. **Open** opens it in the shift window.

Peek doesn't answer questions itself. Below the card are faces, grouped **Needs you**,
**Working** and **Unread**. Click one to open it in the shift window. **Open the shift** at
the foot opens the window. Press <kbd>Esc</kbd>, or click anywhere else, to close Peek.

### The shift window

Run `bromigos shift`, or right-click the pill. The window opens on
[the Command Center](command-center.md). The rail on its left has an icon for each view:

- the Command Center;
- the calendar of scheduled jobs;
- the crew: each company's ghosts;
- the shift: one company's sessions, and one in depth.

In the shift view, your company's ghosts are on the left, as faces grouped by who moves next.
The ghosts' questions head **Needs you**. In the middle is the session you chose: its latest
finding, its plan and its work, one line a step. Its ids and engines are under **Details**.
A session that came from another one, such as your stretch at a ghost's wheel, starts with
**Came from**: click it to open the ghost's session it came from.
On the right is what it can show you, and **Proof so far**: its checks, and its proof shelf.
Click a ghost's face for its profile: its role and its other work.

- **Watch** follows the session's events in a terminal. **Take the wheel** and **Stop** open
  the place where it's steered. See [Steer a ghost](steering.md#take-the-wheel-or-stop-it).
- The proof shelf has **Preview**, **Seal** and **Revoke** for each proof edition: the run's
  files, cut for the people you choose. See [Share the proof](ghosts.md#share-the-proof).
- On a session registered on this computer, **Mailbox** sets whether notes reach it: off,
  preview or on. See
  [Let ghosts leave notes](ghosts.md#let-ghosts-leave-notes-in-your-claude-code-session).

![The shift window: faces on the left, a session's finding, plan and work in the middle, its proof on the right](images/shift-window.webp)

To open the window at one session, give its address:

```bash
bromigos shift open /c/example-co/s/GS-226
bromigos shift open --ref example-co/app#211
```

The second line opens the session for an issue or pull request. Other apps can open a
session with a `bromigos-shift:` link, such as `bromigos-shift:/c/example-co/s/GS-226`, or
a request with `bromigos-shift:/c/example-co/s/GS-226/request/Q-41`.

The first time the window opens, it offers a short tour of five steps. Each step compares
how a task goes today with how it goes with the shift, and **Try it** opens the real thing.
Press <kbd>Esc</kbd> to skip it. The tour button on the rail brings it back.

### Notices

A banner tells you when a ghost asks you something, when work you asked for finishes, and
when something fails. It shows the ghost's face, its question and why. Click it to open the
request or the session.

- A banner goes away by itself once it's answered or you've read it, here or on your phone.
- While your screen is locked, it says only "A shift needs you".
- While you're at the desktop, your phone holds back what you'll see here.

**Settings › Notifications › Ghosts** sets the quiet hours, whether finished work tells you
or waits for the daily digest, when the digest comes, and whether a request may come
through quiet hours. The same settings are a command:

```bash
bromigos shift notify set example-co --quiet 22:00-07:00 --completions digest
```

These settings are kept on your session store, so your phone and watch keep the same hours.

### The Shift panel

Add the Shift panel (widget) to your desktop in edit mode. It shows your ghosts' faces by
who moves next. Click one to open it. At its smallest it's one line.

### The Flow panel

Add the Flow panel to your desktop in edit mode. It shows a line for each company, with
stations from **Queued** to **Live** and how many pieces of work are at each. A ring on
**Checks** fills as the GitHub Actions jobs running now finish. At its foot are the build
runners and how many runs wait for one. Hover a station to read it; click it to open the work
there. The Lab board's [Flow](lab-board.md) tab shows the same line, larger and moving.

### The holograms

- **The Swarm deck.** Select a ship. **OPEN SESSION** opens its session, when the session
  store knows its terminal pane.
- **The Lab deck.** On the Tasks card, click a task to open its session.

See [Holograms](holograms.md).

## Read and unread

A dot beside a session means it has news you haven't read. Opening a session marks it read
on every device you use, so your phone stops telling you about it. In a terminal,
`bromigos ghosts seen GS-12` does the same.

## Settings

**Settings › Lab › Shift** holds the session store's address, the company to show first,
and whether the bar shows the pill and its unread count.

What each company's ghosts may do on their own is set in its
[business manifest](business.md), not here.
