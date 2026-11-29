# bromigos ghosts

`bromigos ghosts` is a read-only client for a lab's *session store*, plus a local view of
work that never leaves the owner's devices. A *ghost* is an AI coding agent. A *session*
is one piece of its work, from the request to the merge, with an append-only log of
events numbered 1, 2, 3, … The user's guide is the manual's
[Your ghosts](../manual/src/ghosts.md) page.

| File | What it does |
|---|---|
| `bin/bromigos-ghosts` | The command line: options, exit codes, `--json`. `bromigos ghosts` runs it through the `bromigos <group>` dispatch. |
| `lib/bromigos_ghosts.py` | The store client, the cache, the text views, `watch`, and the local readers for brodecd and Claude Code. |
| `tests/ghosts/` | Tests against a stand-in store and a stand-in brodecd (`fake.py`), golden texts (`golden/`) and the public hygiene check (`test_hygiene.py`). |

The lab console's Shift tab ([shift.md](shift.md)) reads the same store, from the same
`ghosts.toml`, through `homelab/lib/bromigos_homelab/shift.py`. Both use the same
capability keys.

The store itself is not part of bromigOS. It is a private service of the fleet. bromigOS
carries only this client and the API contract it codes against. No address, company name
or credential of any lab is in this repository.

## Configuration

`~/.config/bromigos/ghosts.toml` (or under `$XDG_CONFIG_HOME`):

| Key | What it is |
|---|---|
| `url` | The store's reader address, `http://` or `https://`, with no query. Required for every command but `local`. There is no default. |
| `company` | Optional. The company (the store calls it a tenant) shown when `--company` isn't given. Without it, the client asks `GET /v1/me` and reads every company the account belongs to. |

The bearer token is `bromigos login`'s: `token()` in `lib/bromigos_login.py`, so
`BROMIGOS_TOKEN` stands in for it as everywhere else. On a `401` the client refreshes the
sign-in once (`bromigos_account.refresh`) and asks again.

## The store's read API

The client codes against schema 1 of the store's reader port. Every answer is a JSON
object with `"schema": 1`. An answer with another schema is treated as the store not
answering, with a message to update bromigOS.

| Route | Used by | What the client reads |
|---|---|---|
| `GET /v1/me` | every command without a company | `tenants[].slug` |
| `GET /v1/t/{tenant}/sessions?limit=&cursor=` | `ghosts` | `sessions[]`: `short_id`, `session_id`, `title`, `kind`, `snapshot.phrase`, `snapshot.lane`, `ghost.id`, `updated_at`. `next` is the cursor for the next page, or null |
| `GET /v1/t/{tenant}/resolve?ref=` | `show`, `watch` | `session_id`. `404` means no such session |
| `GET /v1/t/{tenant}/sessions/{id}` | `show`, `watch` | the session, with `work`, `attempts`, `provider_refs` and `capabilities`, either inside `session` or beside it. `last_seq` and `closed_at` end a watch |
| `GET /v1/t/{tenant}/sessions/{id}/events?after=&limit=200` | `show`, `watch` | `events[]` in `seq` order; `next` null on the last page |
| `GET /v1/t/{tenant}/sessions/{id}/stream` | `watch` | Server-sent events: `id: <seq>`, `event: <type>`, `data: <event JSON>`. Comment lines are the heartbeat |

Errors: `400` exits 2. `401` after a refresh, `403` and `404` exit 3. The store answers
`404` both for a session that doesn't exist and for one in a company the account isn't a
member of, so the client says "no session … that you can see". Any other status, a
connection that fails, and an answer that isn't JSON count as the store not answering
(exit 4).

### References

`show` and `watch` take a REF. The client checks its form and passes it to `resolve`
unchanged, except that `GS-n` and the Plane project are upper-cased:

| Form | Example |
|---|---|
| `GS-<n>` | `GS-12` |
| `<org>/<repo>#<n>` | `example-co/widgets#34` |
| `plane:<PROJ>-<n>` | `plane:WID-7` |
| `lead:<id>` | a lead request id |
| `brodec:<job id>` | a BRODEC job id: 8 to 64 lower-case hex digits and dashes |
| `ses_<26 characters>` | a session id, read directly without `resolve` |

With several companies and no `--company`, the client resolves the REF in each. One match
is shown. Matches in two companies exit 2 and ask for `--company`.

A `brodec:` REF that the store doesn't have (in slice 1 it never does) is looked up in
the owner's brodecd instead. See [BRODEC jobs](#brodec-jobs).

### Capabilities

A session's `capabilities` is an object of entries `{state, say, open}`. `state` is
`available`, `elsewhere`, `unavailable` or `not_enabled`. `say` is the sentence to print,
and `open` is the native place, a URL or null. The client prints `say` verbatim, cleaned
of control characters, then `open` when `say` doesn't already contain it. It shows these
keys in this order, then any others it doesn't know:

| Key | Shown as |
|---|---|
| `events` | Events |
| `transcript` | Transcript |
| `diff` | Diff |
| `receipt` | Receipt |
| `terminal` | Terminal |
| `screen` | Screen |
| `steer` (or `control`) | Stop (queue, steer and stop) |
| `message` | Message |

### Events

The text views turn each event type into a line from its payload. These payload fields
are read when present, and an event without them still gets a line:

| Type | Payload fields read |
|---|---|
| `session.opened` | `title` |
| `ref.added` | `provider`, `native_kind`, `display`, `native_id` |
| `intake.received` | `quote` |
| `intake.outcome` | `outcome` |
| `ticket.filed` | `display`, `ref` |
| `attempt.started` | `mode`, `engine` |
| `attempt.cancelled` | `reason` |
| `attempt.finished` | `outcome` |
| `state.changed` | `phrase`, `lane` |
| `review.verdict` | `verdict`, `reviewer`, `coverage` (`{checked, total}`, another object, or a number) |
| `contract.recorded`, `decision.recorded` | `summary` |
| `receipt.published` | `url` |
| `pr.opened`, `pr.merged`, `pr.closed` | `display` |
| `correction` | `note`, and the event's `parent_seq` |

An event whose payload is `{"expired": true, …}` reads "its words have expired". A type
the client doesn't know is skipped in the text views, as the store's contract asks. Its
number still counts for `watch`'s gap check.

All text from the store is someone else's words. The client strips escape sequences,
control and invisible characters, and cuts it to length before printing (`clean()`).

## watch

`watch` keeps one number, the last `seq` it printed, and shows each event once:

1. Read the session, then page `events?after=` up to its `last_seq`. If the session is
   closed and everything is shown, stop with exit 0.
2. Open the stream with `?after=<seq>` and `Last-Event-ID: <seq>`.
3. Skip an event at or below the last number shown (a replay after a resume). An event
   more than one above it is a gap: say which numbers were missed, close the stream, and
   go back to step 1, which pages them in.
4. When the stream ends, drops, or is silent for 45 seconds (three missed heartbeats), go
   back to step 1.

When the store doesn't answer, `watch` tries again after 1, 2, 4, 8, 15 and 15 seconds. If
all six tries fail, it exits 4 and says the last number shown, so `watch REF --after N` can
carry on later. While watching, the cache is never used, so a
stale page can't hide a gap. Without `--after`, `watch` starts 10 events before
`last_seq`.

## The cache

Every answer from the store is kept in `~/.cache/bromigos/ghosts/` (or under
`$XDG_CACHE_HOME`), one file per request, mode 0600, with the time it came. When the store
doesn't answer, `ghosts`, `show` and `watch` show the kept answers under a `STALE:` line
with their age, and exit 4. With nothing kept, they say so and exit 4.

## This computer: `ghosts local`

`local` reads two things on the owner's computer and sends nothing anywhere. It never
asks the store.

### BRODEC jobs

BRODEC's daemon, brodecd, serves a JSON-lines protocol on
`$XDG_RUNTIME_DIR/brodec/brodecd.sock`, a socket only its user can open. The client sends
one line and reads one line back (protocol version 1, brodec
`engine/crates/brodec-proto/src/lib.rs`):

```text
→ {"v":1,"id":"ghosts","cmd":"machines"}
← {"v":1,"id":"ghosts","ok":true,"result":[MachineView, …]}
← {"v":1,"id":"ghosts","ok":false,"error":{"code":"not_logged_in","message":"…"}}
```

Each `MachineView` has `machine.name` and `jobs[]`. Each job (a `JobView`) has `job_id`,
`state`, `repo`, `task`, `engine`, `mode`, `branch`, `requested_at`, `started_at` and
`updated_at` in milliseconds, and `result` and `pushed`. The client lists every live job
(`sent`, `queued`, `running`, `waiting_reply`, `finishing`, `pushing`) and the five newest
that ended. It never prints a job's progress items.

| brodecd | What `local` says |
|---|---|
| No socket, or nobody listening | "BRODEC isn't running on this computer." |
| `not_logged_in` | "BRODEC isn't signed in on this computer." |
| `unsupported_version` | This brodecd speaks another protocol version. |
| Any other error | brodecd's own message. |

Every action on a job is in BRODEC, which signs it on the owner's device. So a job's
capabilities are `elsewhere`, "In BRODEC.", and Message is `not_enabled`.

### Claude Code sessions

The client lists `~/.claude/projects/<project>/<uuid>.jsonl` (or under
`$CLAUDE_CONFIG_DIR`), newest first, 10 by default. It opens only files of that shape whose
real path is under that folder, the same allowlist as VECTOR's Claude reader. It never
opens Claude Code's login, keys or settings. From each transcript it reads only:

- the project folder: the first record's `cwd`
- the title: the last `ai-title` record, else the last `summary`
- the last activity: the file's modification time. Within 3 minutes reads as live.

It never reads or prints what was said. Transcript is `available` on this computer;
Screen is `unavailable`; Events, Stop and Message are `not_enabled`.

## JSON

Every `--json` output is an object with `"schema": 1` and a `kind`:

| Command | `kind` | Fields |
|---|---|---|
| `ghosts --json` | `ghosts.list` | `companies[]`: `{company, sessions, more}`, then `stale`, `cached_age_s`, `unreachable` |
| `show REF --json` | `ghosts.show` | `company`, `session` (the store's record with `work`, `attempts`, `provider_refs`, `capabilities`), `events`, and the three stale fields |
| `show brodec:<job> --json` (from brodecd) | `ghosts.local_job` | `job` |
| `watch REF --json` | `ghosts.event` | one object a line: `company`, `session_id`, `event` |
| `local --json` | `ghosts.local` | `brodec` `{state, words, jobs}`, `claude` `{sessions, more}`, `uploaded: false` |

A new field may appear in schema 1. A change to an existing one means schema 2.

## Exit status

| Code | Meaning |
|---|---|
| 0 | It worked. |
| 2 | Bad input: an unknown option, a REF of no known form, a bad `--limit`, or no `url` in `ghosts.toml`. |
| 3 | Denied: not signed in, the sign-in refused, `403`, or `404` (no such session that you can see). |
| 4 | The store didn't answer. The kept answer is shown with its age, if there is one. |

## Tests

```bash
PYTHONPATH=lib python -m unittest discover -s tests/ghosts
BROMIGOS_UPDATE_GOLDEN=1 PYTHONPATH=lib python -m unittest discover -s tests/ghosts   # rewrite golden/
```

CI's `ghosts tests` workflow runs them on a pull request, and the `bromigos-core`
package's `check()` runs them on every build. `test_hygiene.py` reads every file of this
client, its docs and its tests for anything private: private addresses, internal host
names, tokens, Vault paths, account ids, a company other than the fixtures' `example-co`,
and the private words the repository refuses (`tools/privacy/private_words.py`). Fixtures
use `example-co`, `example.org` and made-up ids only.
