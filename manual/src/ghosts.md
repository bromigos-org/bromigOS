# Your ghosts

A *ghost* is an AI coding agent that works for you. It picks up an issue, writes the
change in a *shell* (the sandbox it works in), and opens a pull request. VECTOR hands out
the work in *shifts*. `bromigos ghosts` shows what your ghosts are doing, in one list, and
what happened to each piece of work.

Each piece of work is a *session*. A session keeps one record from your request to the
merge: the issue, the pull request, every attempt, the reviews, and a numbered log of
events. Sessions live in your lab's *session store*, a small service in your homelab. The
same command also shows two kinds of work that never leave your computers: BRODEC machine
jobs and Claude Code sessions.

`bromigos ghosts` only reads. It never starts, stops or changes anything. The lab
console's [Shift tab](lab.md#the-shift) shows the same sessions in a dashboard.

## Set it up

The session store's address is yours. bromigOS doesn't ship one. Put it in
`~/.config/bromigos/ghosts.toml`:

```toml
url = "https://sessions.example.org"
```

Put your own lab's address in place of `sessions.example.org`. If you belong to more than
one company in the store, you can choose the one shown by default:

```toml
company = "example-co"
```

Then sign in to your Bromigos account, if you haven't yet:

```bash
bromigos login
```

The store lets you see a company's sessions only if your account is a member of it.

## See what they're doing

```bash
bromigos ghosts
```

It lists each company's sessions, with the newest change first:

```text
example-co: 3 sessions
  GS-13  Add a dark mode switch to the settings page                   4 min ago
         Writing the change · fleet task · ghost wren
  GS-12  Fix the theme switcher's preview on wide screens             7 days ago
         Merged · fleet task
```

`GS-13` is the session's short name. The second line says what is happening now, in the
same words as [the lab console's Tasks](lab.md#tasks-from-your-coding-agents), and which
ghost has it.

To see one company only, add `--company example-co`. `--all` lists every session, not only
the newest 50.

## Look at one session

```bash
bromigos ghosts show GS-12
```

You can name a session in several ways:

| You type | It finds |
|---|---|
| `GS-12` | The session's short name. |
| `my-org/widgets#34` | The session for a GitHub issue or pull request. |
| `plane:WID-7` | The session for a Plane work item. |
| `lead:<id>` | The session for a request you made to the fleet's lead. |
| `brodec:<job id>` | A BRODEC machine job. See [below](#on-this-computer). |

It shows:

- where the work lives: the issue, the pull request and every run, with their links
- each attempt: a first try, then a fix if the checks failed
- each review, and how many of the checks it covered
- what you can do, and where
- the last 10 events

The "What you can do, and where" part uses the store's own sentences. For example:

```text
What you can do, and where
  Transcript:  No transcript was captured; open the run log
               https://github.com/my-org/agents/actions/runs/7000000002
  Diff:        In the pull request.
               https://github.com/my-org/widgets/pull/35
  Screen:      Screen isn't recorded for fleet runs.
  Stop:        In GitHub: take the agent-ready label off to stop.
```

Some things aren't kept for every kind of work. Work that ended before your lab had a
session store has no transcript and no recording of its screen. The line says so, and
links to the place that has what there is, such as the run's log on GitHub.

## Watch one live

```bash
bromigos ghosts watch GS-13
```

It prints the last 10 events, then each new one as it happens. Press
<kbd>Ctrl</kbd>+<kbd>C</kbd> to stop watching. The ghost carries on.

If the connection drops, it reconnects by itself and carries on from the last event it
showed. Every event has a number, so nothing is shown twice and nothing is skipped. To
start from an earlier point, give the number of the last event you saw:

```bash
bromigos ghosts watch GS-13 --after 40
```

When the session ends, watching ends too.

## On this computer

```bash
bromigos ghosts local
```

This shows two kinds of work that stay on your own devices:

- **BRODEC machine jobs.** It asks BRODEC on this computer for the jobs on your paired
  machines, and lists each one by its job id and machine. To see a job's changes, stop it
  or open its terminal, use BRODEC. The list says so with "In BRODEC". BRODEC needs to be
  running and signed in here.
- **Claude Code sessions.** It lists your newest sessions by their id, with their title,
  project folder and last activity. It reads nothing of what was said. The full
  transcript stays on this computer, in `~/.claude/projects`.

Nothing it reads is sent anywhere, and none of it goes into the session store.
`--limit 20` lists more Claude Code sessions.

`bromigos ghosts show brodec:<job id>` shows one job in full, from BRODEC on this
computer.

## When the store doesn't answer

If your lab is off, or you're away from it, the store can't answer. `bromigos ghosts`
then shows what the store said last time, and how old that is:

```text
STALE: The session store at sessions.example.org isn't answering (error 503,
       it asks to try again in 30 s). This is what it said 2 h 5 min ago.
```

Your computer keeps the store's last answers in `~/.cache/bromigos/ghosts/` for this.

| Exit status | What it means |
|---|---|
| 0 | It worked. |
| 2 | Something in the command was wrong, such as a session name it can't read, or the address isn't set. |
| 3 | Denied: you aren't signed in, the store refused your sign-in, or there's no such session that you can see. |
| 4 | The store didn't answer. What it said last time is shown, if there is anything. |

## For power users

Every command takes `--json`, and prints JSON whose `schema` field says its version.
`watch --json` prints one JSON object a line. [The developer
docs](https://github.com/bromigos-org/bromigOS/blob/main/docs/ghosts.md) describe the
store's API, the JSON and how the local part reads BRODEC and Claude Code.
