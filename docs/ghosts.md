# bromigos ghosts

`bromigos ghosts` is a client for a lab's *session store*, plus a local view of work that
never leaves the owner's devices. A *ghost* is an AI coding agent. A *session* is one piece
of its work, from the request to the merge, with an append-only log of events numbered 1,
2, 3, … A *request* (`Q-n`) is a ghost asking a person to decide something. The client
reads, and writes only a person's own things: an answer, a read place, presence and
notification settings, and since slice 2b their own coding sessions, their notes, their
sessions' mailboxes and their proof editions. The user's guide is the manual's [Your
ghosts](../manual/src/ghosts.md) page.

![A ghost's ticket, end to end, and where you see it](diagrams/ticket-path.svg)

([diagrams/ticket-path.mmd](diagrams/ticket-path.mmd))

| File | What it does |
|---|---|
| `bin/bromigos-ghosts` | The command line: options, exit codes, `--json`. `bromigos ghosts` runs it through the `bromigos <group>` dispatch. |
| `lib/bromigos_ghosts.py` | The store client, the cache, the text views, `watch`, requests and answers, the inbox, read places, notices, and the local readers for brodecd and Claude Code. |
| `lib/bromigos_ghostmail.py` | Slice 2b: registering an engine session, the local registrations, the Claude Code hook (install, remove, one turn), notes and mailboxes, editions, and the MCP server's tools. |
| `lib/bromigos_take.py` | `take` and `accept`: fetching a ghost's work into a folder with what could run held back, opening the agent there, and putting the held files back. |
| `bin/bromigos-ghosts-mcp` | The MCP server (stdio, the `mcp` SDK's `MCPServer`): `send`, `ask`, `inbox`. `bromigos ghosts mcp` runs it through the router. |
| `lib/bromigos_ghostwords.py` | What every ghost surface shares: the ghosts' cast (each ghost's job, name, handle and job icon), request category words, cost, audience and resolution words, and the Command Center's words (company chips, what needs you, calendar items, crew rows, cost tiers). The standard library only; the lab console ships its own copy as `bromigos_homelab/ghostwords.py`. |
| `tests/ghosts/` | Tests against a stand-in store and a stand-in brodecd (`fake.py`, with the slice-2b routes in `fake_mail.py` and the Command Center's in `fake_command.py`, two companies: `example-co` and `other-co`), golden texts (`golden/`) and the public hygiene check (`test_hygiene.py`). |

The lab console's Shift tab ([shift.md](shift.md)) reads the same store, from the same
`ghosts.toml`, through `homelab/lib/bromigos_homelab/shift.py`. Both use the same
capability keys, faces and request words.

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
sign-in once (`bromigos_account.refresh`) and asks again. With `BROMIGOS_TOKEN` set, that token
is used alone: a `401` isn't refreshed, the keyring isn't read or written, and the command stops
with exit code 3 and "the store refused your sign-in: the token in BROMIGOS_TOKEN".
`tests/ghosts/test_env_token.py` checks this with a keyring that holds another person's sign-in.

## The store's read API

The client codes against schema 1 of the store's reader port. Every answer is a JSON
object with `"schema": 1`. An answer with another schema is treated as the store not
answering, with a message to update bromigOS.

| Route | Used by | What the client reads |
|---|---|---|
| `GET /v1/me` | every command without a company | `tenants[].slug` |
| `GET /v1/t/{tenant}/sessions?limit=&cursor=` | `ghosts list` (and `ghosts` against a store with no Command Center) | `sessions[]`: `short_id`, `session_id`, `title`, `kind`, `snapshot.phrase`, `snapshot.lane`, `ghost.id`, `updated_at`. `next` is the cursor for the next page, or null |
| `GET /v1/t/{tenant}/resolve?ref=` | `show`, `watch` | `session_id`. `404` means no such session |
| `GET /v1/t/{tenant}/sessions/{id}` | `show`, `watch` | the session, with `work`, `attempts`, `provider_refs` and `capabilities`, either inside `session` or beside it. `last_seq` and `closed_at` end a watch. `parent_session_id` names the session it came from and `children` the sessions that came from it (below) |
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
of control characters, then `open` when `say` doesn't already contain it. When the store
offers Stop and gives a destination, the session view first explains what Stop does.
It then shows the store's guidance and puts the destination on its own line.

These keys appear in order, followed by any others the store sends.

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

### Linked sessions

A session can come from another one: taking the wheel of a ghost's session opens a child
of it. The session detail names the parent in `parent_session_id` (a session id, or null)
and the children in `children`: a list of session ids, or of objects with `session_id`,
inside `session` or beside it. `show` prints them under "Linked sessions", after the goal:
the parent as "Came from", then the children as "Went to", in the store's order. Each
shows the session's short name, title, kind, ghost and state, then the
`bromigos ghosts show GS-n` command that opens it (with `--company` when the account is in
more than one company), and its `bromigos-shift:/c/{company}/s/GS-n` link: a click on it
(or `xdg-open`, or `bromigos shift open` with it) opens that session's page in BRODEC
([One route for every entry point](shift.md#one-route-for-every-entry-point)).

- Each linked session is read with one more `GET /v1/t/{tenant}/sessions/{id}`, so its name
  is the store's current one. At most 10 children are read; "and N more" counts the rest.
- A linked session that answers `400`, `403` or `404` is printed as "a session you can't
  open", and one the store didn't answer for and kept nothing of as "a session the store
  didn't send". Neither prints its id.
- An entry in `children` that isn't a session id is left out, and so are repeats, the
  session itself and its parent. A session that names itself as its parent has no parent.
- A session with no parent and no children has no "Linked sessions".

`show --json` adds it as `linked`: `{parent, children, more}`. `parent` is a row
`{session_id, short_id, title, kind, ghost, phrase, closed_at, link}`, `{"hidden": true}`
(can't open), `{"unread": true}` (the store didn't send it), or null. `children` is a list
of the same, and `more` the number of children not read.
`lib/bromigos_ghosts.py` `linked()` reads them and `link_lines()` prints them.
`tests/ghosts/test_linked_sessions.py` checks the pages and the cases above.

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

## The Command Center

`bromigos ghosts` with no command opens on the *Command Center*: one answer across every
company the account is a member of, never one company at a time. `--company` narrows it
(a comma list is fine); `ghosts.toml`'s `company` does not apply here, so a default company
never hides another company's request. BRODEC on the desktop, the lab console's SHIFT
tab and the Lab board show the same sections from the same routes ([shift.md](shift.md)).

| Section | From | What a line says |
|---|---|---|
| Needs you | `needs_you[]` | urgency (`!!` a request due within a day or reserved, `!` a request, a drafted job or a failed job), the company chip, `Q-n` or `GS-n`, the title, when it's due; then its category or why, and for a request the exact `answer` command |
| Going on now | `now[]` | the chip, `GS-n`, the title and how long it has been going; then its phrase and its ghost |
| Coming up today | `upcoming[]` | the local time, the chip, the job; hourly jobs fold into one line with their count. Then the 7 days from today, each with its date and its jobs (an hourly job counts once; `*` is today), from `GET /v1/calendar` |
| Your tickets | `yours[]` (only when the store sends it) | the company's tracker: the chip, the ticket's reference, its title, when it's due; the first five, then `tracker --mine` |
| Done since you last looked | `done[]` | a glyph (`✓` merged, `×` closed, `▤` digest, `◎` finding, `!` failed), the chip, `GS-n`, the kind, the title, `+1`/`-1` for your own feedback, how long ago |

A company whose `feed` source is past its `stale_after` is named under the sections ("Not
reporting"), so a quiet list isn't mistaken for a calm one. A store from before these routes
answers `404`: the client says so on stderr and prints the per-company list instead.

`calendar` reads `GET /v1/calendar?from=&to=` for a day, the 7 days from today, or the six
weeks that hold this month, on this computer's clock; the company's tracker adds all-day
items, a ticket's due date (`due`, `overdue`) and a cycle's start and end with its progress.
`crew` reads `GET /v1/crew`, and prints each ghost's `plate` (its open tickets in the tracker), and
per company an "Any ghost" line for the tickets on the shared account (`any_ghost`). In the calendar,
anyone else's due dates on a day are one line ("23 tickets due · EX-20, …"); yours and overdue ones
stay a line each, and each is followed by the ticket's address in the tracker (`url`), so a
terminal that opens links opens the ticket.
`tracker` reads `GET /v1/tracker`: each company's cycles and modules with their progress,
then its open tickets with who has each, its cycle and when it's due; `--mine` asks for
`assignee=me` (the store matches your names in the tracker), `--ghost ID` for `ghost:<id>`,
`--assignee NAME` for a person, `--all` for `open=false`. It refuses more than one of the
three ("give one of --mine, --ghost ID or --assignee NAME") and a `--ghost` that isn't a
ghost's id, with exit code 2. A store without the route makes it exit 3; an answer from the
cache prints the `STALE:` line first and exits 4. What a person sees on each screen is in
[the manual](../manual/src/ghosts.md#the-tracker). Needs you also carries
`tracker_due` (a ticket of yours due within two days, or overdue) and `intake` (a proposal
waiting in the tracker's intake).
`feedback` and `direct` are the only writes: `POST /v1/t/{tenant}/feedback` and
`POST /v1/t/{tenant}/direction`, each with a random 32-hex `key` so a retry is the same
record, both owners only, both needing the sign-in's `ghosts:answer` (a personal access
token never has it). Feedback changes nothing by itself; direction reaches the company's
lead the way the owner's BRODEC chat does, and the tick decides what starts.

| Route | Used by | What the client reads |
|---|---|---|
| `GET /v1/command?companies=&days=` | `ghosts` | `companies[] {slug, name, role, color}`, `needs_you[]`, `now[]`, `upcoming[]`, `done[]`, `counts.needs_you`, `sources{slug: [{adapter, stale_after}]}` |
| `GET /v1/calendar?from=&to=&companies=` | `calendar` | `items[] {company, kind: run\|ran\|deadline\|due\|cycle_start\|cycle_end, at, title, state, ghost, count, every, all_day, ref, url, total, done}` |
| `GET /v1/crew?companies=&days=` | `crew` | `crew[] {company, ghost, roles, schedules, week, success_rate, success_basis, cost_tier, now, plate {open, started, due_soon, items[]}}` |
| `GET /v1/tracker?companies=&assignee=&open=` | `tracker` | `items[] {company, ref, title, state, group, due, cycle {name}, assignees[] {kind, ghost, name}, intake, url}`, `cycles[]` and `modules[]` `{company, name, end\|target, total, done, percent}`; a store without it answers `404` |
| `POST /v1/t/{tenant}/feedback` | `feedback` | `{schema, key, target {kind: session\|schedule\|ghost, ref}, rating: up\|down\|null, comment, device}` → `status` (`recorded`, `duplicate`) |
| `POST /v1/t/{tenant}/direction` | `direct` | `{schema, key, text, voice: false, device}` → `status` (`queued`, `duplicate`), `direction_id` |

Ghost ids are drawn only through the cast (below, "Faces"), company names
and titles are cleaned like every other text of the store's, and `color` is an index into
the surface's own palette.

## Connections

`bromigos connect` lists what each of your companies has connected for its ghosts, and how each stands: one line for everything they can use, connected or not, grouped as workspace, mail, tracker, code, models, its own tools, making things, and social. Each line has a mark and the state in words, then as whom it is connected, when it was last used, or, when it isn't connected, what it takes. A model account that rests until its usage window resets says until when; one another company lends says so.

```text
Example Co: 1 needs you
  Workspace
    ● Google Workspace              connected
        as agents@example.com · used 1 h ago
  Code
    ○ GitHub                        not connected
        Install the business's GitHub App on its organisation.
  Models
    ◐ Claude account 1              benched
        until 2026-11-28 20:00 · 100% used
```

Marks: ● connected or on, ◐ benched, ▲ expires soon, ✕ needs signing in again (or refused, or stopped), ○ not connected or off, · not available yet. `--company NAME[,NAME]` narrows it; `--json` prints the store's answer. It reads `GET /v1/connections` with your sign-in, the same answer every surface reads. The list never holds a key or a token: the store has no field for one.

**Connecting Google Workspace.** A founder of the company connects it once:

```text
bromigos connect google --company example-co --customer-data none
```

1. It asks first which folders, drives or calendars hold customers' material: they will not be read. Answer `none`, or `folders=ID,ID calendars=ID drives=ID`. Nothing starts without an answer.
2. Your browser opens Google's page. Choose the company's account and allow every permission it asks for.
3. Google sends the browser back to your lab, which keeps the sign-in. Before it opens Google's page, the command checks that this computer can reach the lab's sign-in address: the name resolves **and** port 443 takes a TLS handshake within about 4 seconds (no request is sent). When either fails (2026-12-08: the tailnet name resolved through MagicDNS but 443 hung, and the page span for ever after Allow), it says "This computer can't reach the lab's sign-in address" and Google hands the sign-in back to this computer instead (the Desktop app client, on 127.0.0.1), which passes it to the lab. The terminal then says "Connected as agents@…".

**The customer questions are asked once.** Before asking anything, the command asks the lab whether the company's sign-in clients are there (`GET /v1/connect/google/ready?company=X`, a founder's question; the answer is `{"web": bool, "desktop": bool, "words"}`, nothing of a client). No web client: it stops there, with the lab's words and `bromigos connect google setup`, and nothing is asked. No desktop client: the sign-in goes on, but when this computer can't reach the lab's sign-in address it stops instead of starting the loopback door it couldn't finish. Right after `google setup` hands the clients over, it waits up to about 90 seconds while the lab picks them up ("The lab is picking up the clients"). A receiver from before Ready answers 404 and the command goes on as before. Then it sends the lab a start without an answer, so every other refusal the receiver can give before the question (not a founder, no such company, an account of that name) costs no typing too. Each answer is kept on this computer (`~/.cache/bromigos/ghosts/connect-answers.json`, mode 600) by company and account: from a try that then stopped (no clients yet, Google refused, no answer in time) it is reused on the next try, and once the lab took the sign-in it is reused while the lab lists the account as marked (`customer_data: marked`; the lab never answers the marking itself). A reused answer is shown, "Customers' material: none (answered 12-08)". `--customer-data`/`--customer-mail` answer instead, and `--ask-again` asks both again. A new `--mail` asks only the mail question.

Every screen shows the connection within a few minutes. The token never reaches this computer.

**The account's mailbox, as an opt-in.** Add `--mail` to the same sign-in to connect the account's mail too:

```text
bromigos connect google --company example-co --customer-data none --mail --customer-mail none
```

- Google asks for two more permissions, to read and organise mail (labels, filters, archiving, drafts). Allow both: the lab refuses a sign-in that left one out.
- It asks first whose mail is customers': it will not be read. Answer `none`, or `domains=example.com addresses=name@example.com labels=Customers`. Nothing starts without an answer.
- Nothing is ever deleted for good: the lab never asks for the one permission that would allow that. Sending stays off.
- Without `--mail`, nothing about mail is asked or connected, as before. `bromigos connect` lists the mailbox as its own line, "Email".
- A Google Workspace that limits Gmail access to trusted apps needs its admin to trust the company's sign-in client first.

**Another Google account of the company.** A company can connect more than one Google account: its own, and a founder's own, so the agents also see the calls that founder organises (Google Meet lists only the calls an account organised). Name the account with `--connection`:

```text
bromigos connect google --company example-co --connection sam --use all --customer-data none
```

- It asks the customer-material question again, for this account, calling it the company's `<name>` account (an agent's own address as much as a founder's). With `--mail --customer-mail none` and no `--customer-data`, nothing more is asked: `none` answers for the account's Drive and calendars too.
- `--use all` lets every agent of the company use it (the default). `--use meeting` keeps it for the meeting agent alone (VECTOR in your calls, and the call's notes).
- The same client and the same domain check as the company's own account.
- A name that is connected already asks before its sign-in is replaced (`--yes` answers yes).
- `bromigos connect` lists it as its own line, "Google Workspace (sam)".
- `--connection sam --remove` removes it. `--connection sam --change-use meeting` changes who may use it, with no new sign-in.

**Setting up the company's Google sign-in, once.** Before its first connect, a company needs its own Google Cloud project with an Internal consent screen and two sign-in clients the lab holds. One command does it, with your gcloud sign-in on this computer:

```text
bromigos connect google setup --company example-co --account you@example.com
```

1. It says "Using you@example.com, project example-co-agents" first. Every gcloud call names that account, never this computer's default one, and an account outside the company's domain is refused. Without `--account` it takes the one account of the company's domain gcloud holds here, asks which when there are several, and signs gcloud in as the named account when it isn't yet. `gcloud auth login` makes the account it signs in the active one, so the account gcloud had active before is put back right after (`gcloud config set account`, or `unset` when there was none).
2. It lists what it would make: the project (`--project ID`, or by default `<company>-agents-<6 hex>`, the hex from the company's main Google account or else the running one, so every run lands on the same id; Google's ids are shared by everyone, and a plain `<company>-agents` is often someone else's. A company whose plain `<company>-agents` an account here can open already keeps it. Checked with every account gcloud here holds before anything is made; under the account's organisation) and the APIs it lacks, Calendar, Drive, Docs and Meet (`--mail`: Gmail too). Nothing changes until you say yes (`--yes` says it; `--check` changes nothing). When gcloud's default quota project refuses a call, the project itself is billed for it.
3. The consent screen and the clients have no gcloud command, so it opens the console's own pages for the project and says what to choose on each: **Internal** for the audience; a **Web application** client whose one redirect is the receiver's public address (`connect.publicBase` + `/v1/connect/google/callback`, printed: `https://sessions.ts.bromigos.org/v1/connect/google/callback` for our lab), and a **Desktop app** client. Google takes a redirect only on a public top-level domain, so it is never the `.local` (or other private) name this computer reached the store at: the store's own address when that is a public https name, else the public base above (the receiver doesn't say its public base before a sign-in starts). Download each JSON.
4. It finds the two files in your downloads folder by their project id, newest first (`--from DIR` looks elsewhere), hands them to the lab, and prints only how each secret ends.
5. In a terminal it goes straight on into the sign-in, as `bromigos connect google` does. Run again, it does only what is missing. With `--connection NAME` that sign-in is the company's `NAME` account (`bromigos connect google --connection NAME`, with `--mail` passed on), so one account can make the project and clients and another be connected: `bromigos connect google setup --company example-co --account admin@example.com --mail --connection sam`. `--use meeting` with `--connection` signs that account in for the meeting agent alone from the start (passed on as `--use`, so the lab's start carries `use: meeting`); without it the account is every agent's (`all`), as for `google --connection`. `--use` without `--connection`, or with `--connection default`, is refused before anything runs. Without it, when the company's main Google connection is another account's already, it stops after handing over the clients and prints both next commands (connect this account beside it with `--connection`, or sign the main one in again), rather than replace the main sign-in with whoever is at the browser.

**A personal Google account** (`@gmail.com`, or an account that sees no organisation, or a project with no organisation parent): there is no Workspace, so the project is made with no organisation, and the consent screen can't be Internal. The steps say **External**, then a second page (`/auth/audience`): add the account itself under Test users, and press **Publish app** so it is **In production** (left in Testing, Google ends the lab's sign-in after 7 days); never Prepare for verification. Before the sign-in it says that Google will show "Google hasn't verified this app", and the two clicks past it: Advanced, then "Go to <company> agents (unsafe)". The personal space's steps: `bromigos connect google setup --company personal --account you@gmail.com --mail`, then the sign-in it goes on into (`bromigos connect google --company personal --mail --customer-mail none`), then `bromigos mail triage --company personal`.

**A project the account can't open.** gcloud says "[a@example.com] does not have permission to access projects instance [p] (or it may not exist)" both of an id nobody has and of a project another account made. So setup reads the project again as each other account of the company's domain gcloud here holds (read only, named with `--account`). If one can open it, it stops: "The project p exists but a@ can't open it; b@ can", with the three ways on (run again as that account, give the first Owner on the project, or another `--project`). If none can, it plans to make the project, and when the company has other Google connections in the lab it says first that one of them may have made it. When the make step finds the id taken, it stops with the same words, naming the company's main Google connection from the lab's list.

A sign-in the lab refuses because the clients aren't there yet names this command.

To hand the lab the clients yourself instead:

```text
bromigos connect google --clients ~/Downloads/client_secret_web.json ~/Downloads/client_secret_desktop.json --company example-co
```

These are the files Google offered when the Web application and Desktop app clients were made. It prints only how each secret ends.

**Signing VECTOR's seat in.** `bromigos desk sign-in --company example-co` (`bin/bromigos-desk`) signs the company's Workspace seat in on VECTOR's desk (the agents repository's docs/desk.md, "Signing the seat in"), with the sign-in `bromigos login` keeps:

1. It says it is asking before anything goes to the lab, then asks the store for a desk with no call (`POST /v1/t/{c}/desk/requests`, `{"schema": 1, "key", "action": "start", "mode": "sign_in"}`, an owner's) and waits until the lab's broker has dispatched it (`GET .../desk/requests/{id}`: `carried` or `done`; `refused` is said with the lab's line). While nothing changes it says so once a minute, and it gives up at ten minutes, when the store lets a start nobody carried out lapse.
   - The company has one open start or stop at a time: open while `queued` or `carried` and under ten minutes old. It clears as soon as the lab says how it went (`done` or `refused`), and by itself at the store's `until` at the latest; nobody clears it by hand. Someone else's open request is said with that time (409 `desk_request_pending`).
   - The same owner's sign-in start still open comes back from the store as that request (`status: open`), so the command run again after a Ctrl-C follows its own start instead of being refused by it. A Ctrl-C ends 130 and says so.
2. It opens the live view in the browser with an owner's wheel grant in the address's fragment (`POST /v1/t/{c}/desk/grant`, `wheel`), and reads the desk itself with a view grant of its own (the view's `/api/grant`, then `/api/desk`): never the person's token.
3. The desk's status says `mode: sign_in` and the seat (`signing_in`, `signed_in`); the command says each change once, and ends 0 when the seat is signed in, 1 when it isn't within `--wait` minutes (default 40) or the desk closed. While the desk's machine isn't up yet, it also reads the request again each step: when the broker refused it because the desk's run failed before its machine came up, it prints the broker's line (the failed job and its error) as one plain line and ends 1 at once, instead of waiting out `--wait`. A machine not up within 15 minutes is said (with `bromigos desk doctor`) rather than waited on. When this computer can't open its own view of the desk, it still follows the start until the desk takes its ticket (`done`) or the lab refuses it.

**Checking VECTOR's desk.** `bromigos desk doctor --company example-co` prints the desk doctor's list (the agents repository's docs/desk.md, "The desk doctor"): one line per part of the desk, `ok` or `RED`, with the fix under each red line, the same list as the desk's page. It reads with a view grant of its own (`POST /v1/t/{c}/desk/grant`, `view`, then the view's `/api/grant` and `/api/doctor`), so a member may run it. `--meet-test` adds a listen-only test join of Meet (a new meeting of the seat's own, left at once; an owner's, never while VECTOR is in a call); `--json` prints the list as JSON. It ends 0 when no line is red, 1 when one is.

**The seat's sign-in with no password.** `bromigos desk sso --company example-co` (`bin/bromigos-desk`, `sso`) sets up Google Admin's side of the lab's single sign-on for the company's agent seat (the agents repository's docs/agent-seat-sso.md), with the sign-in `bromigos login` keeps:

1. It asks the receiver for the values (`POST /v1/connect/seat-sso`, `{"company"}`, an owner's): the sign-in page, the IdP entity ID and the certificate, the public half of the company's generated `saml-key`. It never sees a key.
2. It reads the seat's address from the connections list (`GET /v1/connections`, the `seat_sso` row) and notes when the broker doesn't show the same certificate yet (its SHA-256's start).
3. It saves the certificate (`<company>-agent-seats-sso.pem` here, or `--out`), then prints each step and opens its Admin page, waiting for Enter: the `Agents` unit, the seat moved into it, the SAML profile (never the legacy one), and its assignment to that unit only. After the profile it asks for its SP details (or takes `--entity-id` and `--acs`) and records them with the seat (`POST /v1/connect/seat-sso/profile`, written once): the lab's broker signs for nothing else. `--no-browser` prints the pages instead and waits for nothing. 0 when the values were read and saved; 1 for no seat, no certificate yet, or a refusal.

**Making a company's secrets.** The secrets a company needs that nobody has to choose (a signing key, a webhook's shared secret) are made by the lab's own code, on an owner's word:

```text
bromigos company setup example-co            # make what's missing
bromigos company setup example-co --check    # write nothing: could each one be made?
```

It asks the same receiver as `bromigos connect`, with the same sign-in (`POST /v1/connect/company/setup` with `{"company", "check"}`). Which secrets, and what the lab can't make, come from the lab's answer, never from this repository. It prints one line per secret, by name, then the lab's `remains` lines under "Still to do, outside this command", then the lab's own `words`:

```text
Secrets for example-co:
  ● signing_key     made
  ● webhook_secret  already there
  ✕ relay_key       failed: the receiver's policy does not let it make this one
                    (403)

Still to do, outside this command:
  - the gateway key: made by the lab's own key play

Made 1, 1 there already, 1 failed.
```

| State | Meaning |
| --- | --- |
| made (`made`) | the lab made it just now |
| already there (`already`) | it was made before; the lab writes each one once and never changes it |
| would be made (`would_make`) | `--check` only: the lab may make it. The lab can't read its secrets back, so a check can't tell whether one is there already |
| failed (`failed`) | the lab couldn't make it; the line ends with the lab's reason |

`--check` writes nothing. `--json` prints the lab's answer as it is. The answer never holds a value, and the command never prints the request's headers or the sign-in.

Exit status: 0 when nothing failed, 1 when a secret failed, 2 a bad option, 3 not signed in, a sign-in that can only read, not an owner of that company (the lab's 403), a company the lab doesn't know as yours (404), or one the lab has nothing set up to make for yet (409), and 4 when the lab didn't answer. A receiver older than the route answers 404, and the command says so.

**Making the company's GitHub App.** The lab reads a company's private repositories with the company's own GitHub App, its egress App: the lead reads named files when it answers a ghost's question, and each ghost's shell gets a read-only token for its own repository through the lab's egress proxy. Without it both say `no_app`. A founder makes it with GitHub's App-manifest flow, two clicks, nothing copied:

```text
bromigos connect github --company example-co            # make it
bromigos connect github --company example-co --check    # write nothing, start nothing
```

1. It asks the receiver to start (`POST /v1/connect/github/start` with `{"company", "check", "base"}`, the same sign-in as `connect`). `base` is the address this computer reaches the lab on (`https://host` of the configured store `url`): GitHub's two redirects go back there, so they open on this computer even when it can't look up the lab's other names. A lab that doesn't serve the receiver at that address refuses it (`unknown_base`, naming the addresses it does serve) and nothing starts; a receiver from before `base` refuses the field, and the command asks again without it. The answer is the App's description (`manifest`) and GitHub's address for the company's organisation, with the lab's one-use state (`post_url`). Both come from the lab, never from this repository.
2. It serves one page on `127.0.0.1` at a random path, which posts the description to that address (a browser form post, as GitHub requires), and opens it (`--no-browser` prints it). On GitHub, press **Create GitHub App**. GitHub sends the browser to the lab, which keeps the App's id and key.
3. GitHub opens the App's install page. Choose **Only select repositories**, tick the repositories the company's ghosts work in, and press **Install**. GitHub sends the browser to the lab, which keeps the installation.
4. It follows the lab's flow (`GET /v1/connect/github/flows/<flow>`) until it's done, then asks what the App can read (`POST /v1/connect/github/reads`) until the lab has the App, about ten minutes at most.

Under step 1 it prints what to do if the browser can't open the lab's page after GitHub's Create or Install (a lab from before `base`): change the address's host to the store's own host and load it again. The code and the state in it are good for an hour.

The waits last up to an hour, and an access token lasts minutes. So before every ask the command reads the sign-in again, which renews it ahead of its end, and a renewal made by another program or by `bromigos login` counts at once. A renewal that fails, or a lab that misses an answer, is said once on stderr and asked again; only the hour ends the wait. The flow is the owner's, not the token's, so a renewed token follows it.

The App is read-only by construction: its only permissions are contents and metadata, read, with no webhook and no events, and only its own organisation can install it. Its key never reaches this computer. The last lines say which repositories it can read (GitHub's own answer, through the company's broker), warn by name about each repository of the company's list it can't read, say whether any permission can write, and say what works now:

```text
Example Co lab reader can read 2 repositories of example-org: app, docs.
  ⚠ example-co's ghosts work on site, and the App can't read it. Add it to the
    App's installation (the organisation's settings, GitHub Apps, Configure),
    then run this again to check.
Its permissions: contents: read, metadata: read. None of them can write.
What works now: the lead reads the company's files when it answers a ghost's
question, and each ghost's shell gets a read-only token for its own repository
through the lab's egress proxy.
```

A second run says each part is **already there**, with what the App reads, and starts nothing. When the lab holds an App made before, the lab checks it with GitHub first and never offers Create for it:

- **installed** (from the command's link or the App's own GitHub page): the lab keeps the installation itself (`status: resumed`), and the command goes on to what the App reads;
- **not installed**: the start's answer is the App's own install page with the lab's state (`status: install`), which the command opens, then waits as after Create;
- **gone** (GitHub's own 404 or 401 to the App's signed key, as when it was deleted): the lab retires it and the start goes on to Create in the same run (`retired`);
- **GitHub couldn't be asked** (a timeout, an error, a rate limit): nothing changes, and the lab's words say to try again (exit 4). So does a run while the lab is still picking up an App made minutes before.
- **the lab's copy of the App can't be read** (its id or key, a half-synced or cut copy): GitHub isn't asked, nothing is retired or started, and the lab's words say its operator looks at the copy (`app_unreadable`, exit 3). Only GitHub's own answer that the App is gone ever retires one.

What the App reads also says whether it's installed on **all repositories** (a loud warning, with the exact list to tick, the company's project list, and the fix: Configure, then **Only select repositories**), and whether it can read the company's control repository when that isn't one of its work repositories (a warning: the lab never gives a ghost's shell a token for it). `--check` says, for each part, whether the lab could keep it (**would be made**) or not (**failed**), and what the App would ask for. A tab left open from an older try gets a plain page from the lab saying to run the command again.

Exit status: 0 done (or, with `--check`, nothing failed), 1 a part the lab couldn't keep (`--check`), 2 a bad option, 3 not signed in, not an owner, a company the lab doesn't know as yours or isn't set up for, or GitHub's step refused (in the lab's words), 4 the lab didn't answer, 5 GitHub or the lab didn't finish in time. A receiver older than the route answers 404, and the command says so.

**The events App** (`--events`; the engine's docs/events.md). A second App per company whose only job is to send GitHub's events to the lab's relay, so the planner wakes on a finished check, a merge, a label or a new issue within seconds instead of at its next beat:

```text
bromigos connect github --company example-co --events            # make it
bromigos connect github --company example-co --events --check    # write nothing, start nothing
```

The start carries `"events": true`; the rest is the same flow (the page, Create, Install, the lab's flow). The lab's answer is the events App's description: every permission read but two, `actions: write` (the lab starts the planner's heartbeat workflow again when it has stopped) and `variables: read` (whether the company's agents are switched on), the events `check_suite`, `issues`, `pull_request` and `release` (not `check_run` or `workflow_run` since agents #1378: one delivery per CI job and step, more than the relay's free plan answers), and its webhook active at the company's relay address, which only the lab's settings name. The lab keeps its id, key, webhook secret and installation, each once, and makes the company's relay key; none ever reaches this computer. It reads nothing the lab lists, so the command ends with what now works instead of a list of repositories. The install step asks for the same repositories as the egress App and also the company's control repository, where the heartbeat runs.

An events App the lab holds already answers instead of a new description: `update` when it lacks the two permissions (the command opens `update_url`, the App's permissions page in the organisation's settings, and says what to set: Actions to Read and write, Variables to Read-only, Save changes; GitHub then asks once to approve them on the installation, Review request, Accept new permissions), `review` when it has them and its installation hasn't approved them (the command opens `review_url`, the installation's page), and `already` when there is nothing to do. An `update` with `drops` (`check_run`, `workflow_run`) means the App still sends those events: the command says to untick them under Subscribe to events on the same page and save, and, when `adds` is empty, that GitHub asks no approval. Each address must be on the organisation the lab named (`update_url` exactly `https://github.com/organizations/<org>/settings/apps/<slug>/permissions`, `review_url` that organisation's installation page); any other, and the command opens nothing and says so (exit 4). No App is created in these cases. A lab whose settings have no relay address for the company answers 409 (`no_events_hook`), and a receiver from before the events App refuses the field; the command says each in plain words and starts nothing (exit 3).

**The pin bot's App** (`--lab-pins`; the engine's docs/lab-pins.md). A third App per company, for the lab's "Lab follows main" bot, which moves the lab's image pins to their newest builds in one pull request:

```text
bromigos connect github --company example-co --lab-pins            # make it
bromigos connect github --company example-co --lab-pins --check    # write nothing, start nothing
```

The start carries `"lab_pins": true`; the rest is the same flow. The lab's answer names the one repository (`repository`, from the lab's settings) and a description with exactly `contents: write`, `pull_requests: write` and `metadata: read`, no webhook and no events; the command starts nothing for any other. The install step names that repository alone. An App the lab holds already answers `already` (installed) or `install` (its install page). A lab whose settings name no repository answers 409 (`no_lab_pins_repository`), and a receiver from before the App refuses the field; the command says each in plain words and starts nothing (exit 3). `--events` and `--lab-pins` together are a bad option (exit 2).

**The scheduled jobs' App** (`--schedule`; the engine's docs/schedules.md, "The scheduled jobs' own budget"). A fourth App per company. The company's scheduled jobs mint their GitHub tokens from it, so they spend an hourly GitHub allowance of their own instead of the one the planner's tick and the work runs share:

```text
bromigos connect github --company example-co --schedule            # make it
bromigos connect github --company example-co --schedule --check    # write nothing, start nothing
```

The start carries `"schedule": true`; the rest is the same flow. The lab's answer has a description with exactly `actions: write`, `issues: write`, `pull_requests: write`, `checks: read`, `statuses: read`, `contents: read` and `metadata: read`, no webhook and no events; the command starts nothing for any other. The install step names the repositories the lab lists (`to_tick`: the company's work repositories and its control repository), or says them in words when it lists none. An App the lab holds already answers `already` (installed) or `install` (its install page). A receiver from before the App refuses the field, and the command says so in plain words and starts nothing (exit 3): the scheduled jobs go on minting from the company's GitHub App. Only one of `--events`, `--lab-pins`, `--schedule` and `--merge-queue` at a time (exit 2 otherwise).

**The merge queue's App** (`--merge-queue`; the engine's docs/merge-queue.md). A fifth App per company, for the merge queue that runs in the lab (the lab's `helm/merge-queue`): it pushes its queue commits, merges on green, labels and comments, and reruns a failed job once, under its own identity instead of a person's sign-in. It is the scheduled jobs' flow with other names and permissions: both are rows of `APP_KINDS` (here in lib/bromigos_ghosts.py, and in the engine's sessions/connect.py), so the command, its checks and its words are one code path.

```
bromigos connect github --company example-co --merge-queue            # make it
bromigos connect github --company example-co --merge-queue --check    # write nothing, start nothing
```

The start carries `"merge_queue": true`. The description has exactly `actions`, `contents`, `issues` and `pull_requests: write`, and `checks`, `statuses` and `metadata: read`, no webhook and no events. The lab keeps `github-merge-queue-app-id`, `-key` and `-installation`, which the queue's chart reads. A receiver from before it refuses the field, and the command says so and starts nothing (exit 3): the merge queue goes on running on the workstation.

### The Claude pool

Every Claude subscription the agents work on is in one development pool that every company shares (the engine's docs/accounts.md). `bromigos connect claude` (`lib/bromigos_claude_connect.py`) adds one, once, for every company; `--rotate N` gives account N a new token; `--number N --label NAME` only names one; `--label NAME` names a new one. There is no `--company`.

- **The token is never shown or kept.** `claude setup-token` runs in a terminal of its own (the browser sign-in, as always). Its output reaches this terminal through a shield: from the moment the token's first characters appear (even split across reads), nothing more of the output is shown, and the command says how long the token was instead. The token is taken from that output (through a wrap onto the next line, up to a blank line), cleaned with the engine's `scripts/add_account.py` rules (terminal control sequences and white space out), held to a setup token's shape, and proved: one tiny request with it in an empty settings directory, the token in `claude`'s environment alone. It is never printed, written to a file or passed as an argument.
- **The lab writes it.** It goes to the lab's connections receiver (`POST /v1/connect/claude/store`, with `bromigos login`'s sign-in, a founder of the business whose entry holds the pool), which writes that account's fields alone. The next free number comes from every company's Connections list; `--rotate` and `--number` must name an account the pool has.
- **Listed once.** `bromigos connect` shows the pool after the companies, once: each account's number, its label, when its token was made and when it expires, its state and use, and which companies use it.

Exit status: 0 stored, 2 a bad option or an account the pool doesn't have, 3 no token (stopped, not a setup token, or it didn't sign in), a receiver older than the pool, or not allowed, 4 the lab didn't answer.

### A website's sign-in

Some of the agents' work needs a website as a signed-in user. `bromigos connect site` (`lib/bromigos_site_connect.py`) signs the company's agents' own account in to one site, once, by a founder's hand, and gives the sign-in to the lab. A run that asks for the site can then read it signed in, for that run alone (the engine's docs/security.md, "A site sign-in for one run").

```
bromigos connect site --company example-co --site forum --account agent@example.com --check   # opens and stores nothing
bromigos connect site --company example-co --site forum --account agent@example.com
bromigos connect site --company example-co --site forum --remove
```

- **The lab says first.** Before a browser opens, the lab's connections receiver (`POST /v1/connect/site/store` with `check`) meets every refusal it has: the site and its addresses must be in the lab's settings, the account must be one of the company's agents' accounts there, and its Vault must let the receiver write the entry. There is no option that says whose account it is.
- **A browser of its own.** Chromium, or a browser built on it, opens on a profile made for this run: empty, in a folder only you can read, in memory under `$XDG_RUNTIME_DIR` when there is one. Your own browser's profile and cookies are never opened. The command asks that browser for its cookies over a pipe only it holds (`--remote-debugging-pipe`), not a port. The browser's temporary folder is inside that folder too. A browser makes a socket there, whose path can have no more than 107 bytes, so where the folder is too deep (no `$XDG_RUNTIME_DIR` and a long `$TMPDIR`) the temporary folder alone is a new one in `/tmp`, open to you only, checked all the way from `/` (`lib/bromigos_ownpath.py`) and deleted with the rest. The profile, which holds the sign-in, never moves.
- **A browser that stops by itself says so**, with how it ended and its own reason, as soon as it happens at the start: nobody is asked to sign in to a browser that isn't there, or told they closed it.
- **Only the site's cookies** are kept: those a browser would send to the site's addresses. The rest are dropped and counted. A cookie with characters the lab can't send is left out and counted too.
- **You see it before it is stored:** the site, its addresses, the account, how many cookies, and how long they should last as far as they say. A cookie's value is never printed, logged, put in an argument or written to a file by the command. Only `y` stores it.
- **The profile is deleted** at the end, and after an error, Ctrl-C or a closed terminal. If it can't be, the command says where it is. A run that was killed outright is cleaned up by the next one.
- **What nobody can check** is who signed in: cookies don't say. Sign in as the agents' account and not as yourself; the command asks you again before it stores anything.
- **It may not work on every site.** A browser that a program can talk to tells the site so, and some sites (Google's sign-in among them) may refuse it. Some also end a sign-in that is used from another address.

`tests/ghosts/test_site_browser.py` signs in with a real browser to a website on the same computer, with no window and in one on a display of the test's own. The ghosts tests' job "Website sign-in in a real browser" runs it and fails without a browser.

Exit status: 0 stored, removed or checked, 2 a bad option, no terminal or no browser, 3 refused, not signed in, or you said no, 4 the lab didn't answer, 130 Ctrl-C.

### The company's Google Cloud identity

`bromigos connect gcloud --company NAME` (`lib/bromigos_gcloud_connect.py`) sets up, once, a service account of the company's project that the lab's account broker can act as with no stored key and no sign-in: the project's workload identity pool and OIDC provider are given the lab cluster's issuer and its **public** keys (`kubectl get --raw /.well-known/openid-configuration` and `/openid/v1/jwks`, read-only, or `--jwks FILE`; a key with a private part is refused), with the mapping `google.subject=assertion.sub` and the condition that the subject is the broker's own Kubernetes service account. The service account gets the read roles and one custom role of operational permissions the company's file lists (`helm/agent-broker/gcp/<company>.json` in the lab repository: `setup`, `roles`, `broker`, `alerts`), and `roles/iam.workloadIdentityUser` for exactly that one principal (`principal://…/subject/<subject>`, never a principal set). The founder's own gcloud sign-in on this computer does it, for this run only.

- **Nothing else to name.** The project is the one the company's file names (`broker.project`); `--project ID` must be the same, or fills in for a file that names none. A project that another company's file names is refused, also when it was given with `--project`. The file comes from the lab repository's newest default branch, as GitHub has it: the command makes a temporary checkout of exactly that, works there and removes it. bromigos's own copy of the repository (`managedrepos`), or the checkout `$BROMIGOS_HOMELAB_REPO` names, only says where the repository is and saves fetching; what is checked out there never counts and isn't changed. If GitHub can't be reached, a run that would change something stops first; `--check` and `--show` read what was last fetched and say so.
- **With your own checkout.** `--lab-repo DIR` (or `$BROMIGOS_LAB_REPO`) reads the file in DIR as it is and, after the yes, fills it in there. It opens no pull request: the commit is yours.
- **A plan first.** Every Google answer is read before anything changes: the project number, the APIs (IAM, IAM Credentials, STS), the pool, the provider (issuer, uploaded key ids, mapping, condition), the service account, the custom role's permissions, the project's bindings for the account, who may act as it, the listed subscriptions and topics. Each change is printed in words, with everything a new alert says and every field of the company's file that changes; the pull request is one of the changes. `--check` stops there: it changes nothing but bromigos's own copies of the repositories, which it brings up to date. Without `--yes`, a terminal asks; with no terminal, nothing changes (exit 3). What is there is decided from Google's own lists, deleted names included. A list that can't be read, is blank, or that some region didn't answer, stops the run. So does a policy (who may act as a service account, who may use a topic or subscription) that is blank, isn't a policy (an error body such as `{"error": {"code": 403}}` included), or can't be read, NOT_FOUND included: it is never taken as one that gives nothing. On a first run some APIs may be off, and then Google can't say what is there: the plan names those things, the APIs are turned on first, and you are asked again only if there is then more to say: another list, or a new note. If Google still can't say, the run stops there.
- **The APIs, in the same run.** Besides the exchange's (IAM, IAM Credentials, STS), it turns on the Google APIs the company's file uses: one per read in `broker.reads` (Cloud Trace, Container Analysis, Security Command Center, Secret Manager, GKE, Certificate Manager, Cloud DNS, BigQuery, Cloud Logging, Search Console) and per act in `broker.acts.verbs` while the acts switch is on (Cloud Run, Monitoring, Error Reporting, Cloud Scheduler, Pub/Sub). One step, listing each API and the read or act it is for; one already on is not asked again. Never Compute Engine or GKE while Compute Engine is off: turning either on makes the default compute account, often with Editor, and with it off there is nothing for those reads to see (the plan says so).
- **Reconciled, not appended.** A role bound to the account that the file no longer lists is taken away, and so is acting as a runtime account (`roles/iam.serviceAccountUser`) that `roles.run_as` no longer gives; the custom role's permissions become the file's; the provider is updated when the cluster's keys changed (after a key rotation, the shift doctor's ticket says to run this again). Others who may act as the account are reported, not removed.
- **The event bus's plumbing** (`roles.events`: `[{topic, subscription, sender: monitoring | gmail | meet, channel}]`, the lab's alerts, the agents' mailbox and the organiser's calls): each topic and its pull subscription (7 days, a 60-second ack deadline, never expiring), publish on the topic for its sender alone (Cloud Monitoring's notification agent, Gmail's push account, or Meet's events push account, with the Workspace Events API turned on), the service account subscribe on the subscription, and, with `channel: true`, the alerts' Pub/Sub notification channel. Made in this run with the founder's sign-in; the service account gets no permission to make or grant any of them. The lab's broker then adds the channel and a `kind` label to the alerting policies, hourly.
- **The company's alerts** (`alerts`: `[{repo, path}]`, a repository's name and a folder in it): each `*.json` there is an alerting policy, and each `metrics/*.json` a log-based metric such a policy reads, as Google's API takes them. One the project doesn't have under its name is a change in the plan, made last, when the identity is done and its pull request open: the metrics first, then the policies, each on its own. One that Google refuses holds nothing else up, and a policy whose metric isn't there and isn't made is left out. Google can take ten minutes to accept a policy that reads a new metric, so the command tries again every half minute, for 15 minutes at most. One that is there is never changed or deleted; the plan says when it isn't what the file says, or is switched off. If the project's alerts can't be read, none is made. A policy's file names no channel: the lab's broker adds it. The folder comes from the repository's newest default branch, like the company's file. A file that isn't fit (more than a policy's or a metric's fields, a channel, a link, two of one name, a file name that isn't plain) sets all the alerts aside. Whatever is left out or refused is said in the plan and again at the end, the rest is done, and the run ends with exit 1. A folder that isn't there has no alerts.
- **Essential contacts** (`roles.contacts`: `[{email, categories}]`, categories billing, legal, suspension, technical, technical-incidents, security, product-updates): who Google writes to about the project, made or brought to the file's categories (others are left as they are); the agents' mailbox, so the notices reach the company's agents, and its money ones its founders.
- **Only from a list.** A company's file may ask for 12 read roles and the 31 permissions the broker's reads and acts use, and nothing else: `READ_ROLES` and `ACT_PERMISSIONS` in `lib/bromigos_gcloud_connect.py`. Adding one is a change to the command, reviewed. None gives access to anything, reads a secret's value or a log, or creates or deletes anything. Billing at the billing-account level is printed as a separate step for a founder, not taken. A company that keeps its own Terraform (`managed: external`) is refused: its own pipeline makes these.
- **What they can still show.** Error Reporting shows error messages, which can hold people's details. Cloud Run shows a service's plain settings, Cloud Build a build's values, and Cloud Scheduler a call's headers and body. Keep secrets in Secret Manager, not in those.
- **What they could do at worst.** The plan says it beside the custom role:
  - `run.services.update`, with acting as the accounts of `roles.run_as`: run any code as each of them, so read and change whatever it can, its secrets included; send traffic to an old version, stop a service, or scale it up at a cost.
  - `run.jobs.run`: start any job, as that job's own account, as often as it likes: a migration, a clean-up. It can't change what the job runs.
  - `cloudscheduler.jobs.run`, `pause` and `enable`: make any scheduled call now, or stop one, such as a backup.
  - `monitoring.alertPolicies.update`: switch off or rewrite any alert, so that an outage or a break-in goes unseen, or send it to another channel.
- **Only what it made.** The command marks what it makes: the service account's and the pool's description, and the end of the custom role's. Something else of that name stops the run. If it is meant to be the agents', `--adopt NAME` takes it over, and the plan first says what it is: for an account its roles, who may act as it or make its tokens, and its keys. A pool with another provider in it is refused, because the broker's right is for a subject of the whole pool. The mark guards against a mistaken name, not against someone with rights in the project.
- **Topics and subscriptions.** Publishing is given on each topic of `broker.acts.topics` alone, and pulling on each named subscription alone. A right on one the file no longer names is taken away. A subscription that is there but of another topic than the file's stops the run.
- **Recorded.** After the last step it writes the project number, the service account and the key ids into the company's file, marks it connected (`held: false`), and opens the lab repository's pull request with `gh`. The branch is `gcp-connect-<company>-<12 hex>`, named after the file's new text, and is only ever pushed new: a branch someone has worked on is never pushed over, and an earlier run's open pull request is named and left alone. If someone changed the open pull request, the command says so; a pushed branch without one is used only when it holds exactly what this run would write. What is open and what is pushed is read from GitHub before anything changes. A failed step stops the run, says which and how many are left, and records nothing; run again, it reads what is there and goes on. If only the pull request failed, the next run has that one change left, and makes it.
- **Runtime accounts** (`roles.run_as`): restart and scale make a new Cloud Run revision, which Google allows only to whoever may act as the service's runtime account, so the identity gets `roles/iam.serviceAccountUser` on each one listed. `auto` reads the runtime accounts of the project's Cloud Run services and jobs (`gcloud run services list`, `gcloud run jobs list`) and gives each one it does not have yet, except the project's default compute account: that one often holds Editor, so it is given only when the file names `default-compute`, and the plan says when services use it. Narrowing the list narrows the grant: the plan reads every service account of the project (`gcloud iam service-accounts list`) and takes `roles/iam.serviceAccountUser` away from each one the list no longer gives, `auto`'s included once a service stops running as it. When `auto` could not read the services or jobs, only an account that may never have the right loses it that run, and the plan says so; a grant made under an IAM condition is reported, not removed. An account of another project is refused in the list, and left out by `auto`, which says so. **What such an account may not be.** Whoever can change a service can run code as its account, so the account is judged by what its roles hold, Google's own roles too, not by their names. One that has Owner or Editor is refused, and so is one that can change access (`*.setIamPolicy`), act as or make tokens for an account, its own tokens included, make keys, custom roles or identity pools, start Cloud Build or Deployment Manager, or run commands on a machine or in a container. A role that can't be read counts as one of these. The roles on the project, on each service account and, when the account may read them, on the folders and the organisation count, a condition included. A right given through a group or on one thing alone isn't seen, and the plan says so. An account the file names that fails this stops the run; one that `auto` finds is left out, and an earlier right on it is taken away, even when the list of services couldn't be read. A right that is there is never taken away on a read that failed: if a role can't be read and the rest isn't enough to tell, the run stops and names it. The plan shows each account's roles, and says when it can read every secret or change people's sign-ins. `roles/secretmanager.viewer` (metadata only: names and versions' times, no value) is the one Secret Manager role it gives.
- `--show` prints what the identity may do now, by Google's own answers: its roles on the project, its custom role's permissions, who may act as it, and whether it has any user-managed key (it should have none). A part that can't be read says so, and the exit is 3. A blank answer, an error other than Google's NOT_FOUND, or a policy that isn't one (an audit `logType` that is not one of Google's log types, a binding condition that is empty, blank or holds anything but text) counts as "can't be read".
- **One account.** Every gcloud call names the account the plan showed, so switching gcloud's account half way changes nothing. A gcloud that is set to act as another identity (impersonation, a token or credential file, any `CLOUDSDK_AUTH_` variable) or to send its calls to another address is refused.

gcloud never reads this terminal (its input is empty, and every call is `--quiet`, so a prompt takes its default instead of waiting unseen); while it reads the project for its plan it says `reading: <what>` before each read (the project, its APIs, the pool, the provider, the service account, which permissions a custom role may hold, "about a minute" on its own, the custom role, the bindings, the topics and subscriptions), so a slow read is never taken for a hang; before each step the command says `working: <step>`; anything typed while it read (an Enter pressed in the quiet minute) is thrown away before each question, so only an answer typed after `Make these changes? [y/N]` counts (every question of `bromigos connect`, in a terminal only, never from a pipe), and the plan says which of the custom role's permissions Google has in testing for custom roles (the yes covers them) and leaves out any a custom role can't hold. Every gcloud call names the project for billing and quota (`--billing-project`), so this computer's default project (`gcloud config get-value project`, perhaps another company's) never matters. When gcloud refuses, the command quotes gcloud's own words (from its last `ERROR` line, at most three lines, anything token-shaped cut out); the project check also names the signed-in account and, when gcloud speaks of its sign-in, says to run `gcloud auth login --force`.

Exit status: 0 done, checked or nothing to change, 1 done, but not all of the company's alerts, 2 a bad option, or a file that is not of its shape or asks for what is refused, 3 not signed in, not answered yes, or a step Google refused, 4 the lab's keys or a repository could not be read, 5 Google Cloud is set up but the pull request could not be opened, or its branch isn't what this run would write.

### Notices in Slack or Discord

A company can send notices to its own Slack or Discord channel, so that money problems, stuck work and anything the ghosts couldn't handle reach the founders where they already look. The lab only posts. Nothing anyone writes in the channel comes back: no reply there starts work or answers a card, and every message links to the thing on the Lab board, where the decision is made, signed in.

**Connecting a channel.** An owner stores the channel's incoming webhook as a token, without showing it:

```text
bromigos connect token --company example-co --name notify_slack      # Slack's incoming webhook
bromigos connect token --company example-co --name notify_discord    # Discord's
```

It is asked as a webhook address, and a value that isn't one by its shape is refused before anything reaches the lab, without showing it: a Slack one starts `https://hooks.slack.com/`, a Discord one `https://discord.com/api/webhooks/` (or `discordapp.com`), as the lab's sender takes them. `notify_slack_NAME` (and `notify_discord_NAME`) is a further channel, a founder's own, when the lab's settings name it. The lab picks the address up within about seven minutes. Then the command says plainly what will and won't be sent there, so nobody takes a silent channel for a live one, and how to test it.

**What goes there.** Two kinds of notices:

| Kind | What it is | On by default? |
|---|---|---|
| `money` | every model account of an engine is resting, so work waits; or a budget is spent | yes, once a channel is connected |
| `stuck` | work that reached a person after the engine's retries and the lead both failed, named by its ticket's title | yes, once a channel is connected |
| `alert` | a connection its service refused, or one that expires soon | yes, once a channel is connected |
| `reserved` | a question only you may decide, with the steps to take | no: yours to turn on |
| `tags` | you were tagged | no: yours to turn on |
| `lead_decided` | the lead answered a card for you; you can undo it from the card | no: yours to turn on |
| `digest` | a morning and an evening list (08:00 and 18:00 your time) of what waits on you | no: yours to turn on |

The first three are the company's must-see notices, for every founder. An owner may turn one off, and on again; the change is kept on the record, with who made it and when:

```text
bromigos shift notify set example-co --must-see stuck off
```

The other four are each founder's own, off until you turn them on, per company:

```text
bromigos shift notify set example-co --outside reserved,lead_decided --outside-every now
bromigos shift notify set example-co --outside off
```

`--outside` takes the kinds separated by commas, `all`, or `off`. `--outside-every` is when they go: `now` (a burst within 30 seconds is one message), `hourly` (at the top of the next hour) or `digest` (only in the two digests). Quiet hours hold them like any notice. `bromigos shift notify` lists each company's setting ("to Slack or Discord: reserved, lead_decided (now)", or "off"). It is the store's per-founder `outbound` setting in `PUT /v1/me/notify`: `{what, cadence}`, or null for off.

**Testing a channel.** An owner asks the lab to post one fixed test message through the stored webhook:

```text
$ bromigos connect token --company example-co --name notify_slack --test
Asking the lab to post a test message to example-co's Slack (notify_slack); this can take a minute...
Slack took the test message for example-co (notify_slack): look for it in the
channel.

What will and will not be sent to example-co's Slack or Discord:
  ● Slack (notify_slack, the company's channel): connected, delivering (last
      delivered 2026-11-28 03:00 PST)
  ✕ Discord (notify_discord, the company's channel): not delivering: the last 3
      messages failed (http_500)
  Will be sent:
    ● money (must-see, for every founder): every model account of an engine
        resting, or a budget spent
    ● alert (must-see, for every founder): a connection its service refused, or
        one that expires soon
    ● your own: reserved, digest (hourly)
  Will not be sent:
    ○ stuck (must-see), turned off by Sam Rivera on 2026-11-27 09:30 PST: work
        that reached a person after the retries and the lead both failed
    ○ your own, off: tags, lead_decided
    ✕ never, whatever is on: a call's words, customer details, secrets, or
        anyone's free text
```

Each thing is said once. What will be sent: the must-see kinds that are on while a channel delivers, and your own kinds that are on. What will not: a must-see kind an owner turned off, with who and when; a kind that is on while no channel delivers; your own kinds that are off; and, whatever is on, never a call's words, customer details, secrets, or anyone's free text. Times are on this computer's clock, with its zone's short name.

When Slack (or Discord) doesn't take it, the command says why in plain words: the webhook was deleted or copied wrong (404), turned off (403), rate limited, the lab couldn't reach Slack, what is stored is not a webhook address (today's lab says this and "none is stored" alike, so the command says both), no webhook is stored yet, the lab hasn't picked the address up yet (about seven minutes after storing), the lab's settings don't send this company's notices to that channel, or the lab's sender isn't taking messages. A person is named, never by an id.

It asks the same receiver as `bromigos connect`, with the same sign-in: `POST /v1/connect/notify/test {"company", "channel"}`, then the answer's `poll` (`POST /v1/connect/notify/test/result {"company", "test_id"}`) while the message is on its way, for at most 90 seconds. What will and won't be sent is `GET /v1/t/{tenant}/notify/outside` (owners and members; a viewer is refused), and the must-see switch `POST /v1/t/{tenant}/notify/company {"kind", "on"}` (owners). Every channel, state and name comes from the lab's answer's fields; its `says`, the same again in sentences, isn't printed.

Exit status of `--test`: 0 Slack or Discord took it; 2 a bad option (`--test` goes with a notice channel's name only); 3 it wasn't taken, you aren't an owner of the company, the sign-in can only read, or the lab doesn't know the company or the channel; 4 the lab didn't answer, or its session store is older than the command; 5 nothing said whether Slack or Discord took it within 90 seconds.

## Mail

`bromigos mail` (bin/bromigos-mail, lib/bromigos_mail.py): the founder's own say over what the
lab's mail keeper sends (the engine's docs/mail.md, "Sending").

- `switch drafts|ask|auto --company C [--connection N] [--rule follow_ups|known_contacts ...]
  [--per-day N]`: `POST /v1/connect/mail/switch {company, switch: "send", connection?, mode,
  auto?, per_day?}` on the receiver (an owner's sign-in only), then waits for the company's
  `mail` / `mail.<N>` connections row to report it (`outward` and its words), as `acts stop`
  does. `--no-wait` skips that.
- `triage --company C`: `GET /v1/t/{c}/mail` (owners; the store's own view of the mailbox page,
  the engine's docs/sessions.md "The mailbox"). One list, most urgent first: what needs the
  founder (sends waiting for their Send, "make this a filter?" proposals), the labels and filters
  the keeper made for them (`label_create`, `filter_create`, `label_add`: "done for you", each
  with why and whether it can still be undone), the rest it did (archived, marked read, drafted),
  then each mailbox's last pass with its counts, and "dry run" while the lab has the keeper only
  say what it would do. `--json` gives the same items with their `rank` and `group`. A store
  without the route answers 404, and it says the lab's store is older than the command.
- `sends --company C`: `GET /v1/t/{c}/mail/asks` (owners): each ask's draft id, reply or
  follow-up, recipient count, mailbox, Gmail link and state. No address or word of a mail.
- `send DRAFT --company C [--not-now]`: `POST /v1/t/{c}/mail/send {draft | ask_id, choice}`
  (owners, `ghosts:answer`). The lab's broker sends it within a minute, only if the mailbox's
  switch still allows it.

Exit codes as `bromigos ghosts`, and 5 when a switch change isn't reported yet. Tests:
tests/ghosts/test_mail_send.py against the stand-in (fake_command.py).

## Pages

`bromigos ghosts pages [WORDS] [--company NAME] [--json]` and `bromigos ghosts page WORDS [--company NAME] [--json]`
(`lib/bromigos_pages.py`; BROMI-597, BROMI-598). Read-only, with your own sign-in:

- **pages** reads `GET /v1/t/{company}/pages?limit=100` (with `q=WORDS`) for each company, and lists them pinned first, then
  the newest: title, about line, when it changed, and the company when there is more than one. Never a page id.
- **page** finds one page by words of its title, about line or topics. An exact title wins; several matches are named and it
  stops, asking for more of the title or `--company`. It reads `GET /v1/t/{company}/pages/{id}/live` and prints each widget as
  plain lines: its title, `[state, age]` for one that reads a source, the store's `why` when it is not ok, each `unavailable`
  reason as `blank: …`, then what it shows. That is a number with its change (money in the page's own units: cents drawn in
  dollars, per-credit figures to the page's decimals), a series' latest point, the top bars, a table's first five rows (a blank
  cell is `–`, never `0`), a list's titles, a note's first lines, a checklist with `[x]`, and a board's columns, a timeline's last
  moments, the email cards' subjects. An interactive part says to open it on the desktop.
- **--json** gives `ghosts.pages` (each page with its company) and `ghosts.page` (the page and its widgets as the store answered).

## Is everything on

`bromigos ghosts status` answers that for each of your companies, on one screen, from the same answers every surface reads with your own sign-in (`GET /v1/connections`, `GET /v1/schedules` and the Command Center):

```text
Example Co (you own it): 1 thing needs a look
  ✕ 1 job runs on the lab's own models, but the lab's model gateway isn't
    connected for this company: Docs keeper.
    Fix: Ask your lab's operator for this company's gateway key.
  On            Google Workspace as agents@example.com, Plane, Making things,
                Budget: studio
  Not connected GitHub
  Models        ◐ Claude account 1 · until 2026-11-28 20:00 · 100% used
                ● Claude account 2 · used 1 h ago · 18% used
  Jobs          Docs keeper · the lab's model · next 11-28 18:00
                Morning brief · Claude · next 11-29 07:00
                1 paused
  Work          3 need you · 1 going on · 6 coming up within a day
  Lab report    2 min ago
```

What needs a look comes first, each with the command or the step that fixes it:

| Finding | When |
|---|---|
| needs signing in again, refused, expires soon, stopped | a connection says so |
| not picked up | a founder connected something more than ten minutes ago and the lab still doesn't use it (the lab promises about seven) |
| no customer-material marking | Google is connected, but nobody said which folders, drives or calendars hold customers' material, so every Google read is refused |
| no gateway key | jobs run on the lab's own models and the company's gateway key isn't connected |
| no Claude account, or every one resting | jobs run on Claude and none can take them now |
| the lab went quiet | the broker hasn't reported in half an hour, so the rest may be old |

When the plans are out and a finished change's review could not be answered, the review waits for the ChatGPT plan's reset (the engine's docs/how-it-works.md, "A review waits for its reviewers' reset"). A `Reviews` line names each one and its reset ("2 wait for their reviewers' plan reset · app#7 at 2026-11-28 17:00, …"), and `--json` gives them as the fleet's `review_waits` (`repo`, `issue`, `until`, soonest first; empty when none wait).

A row that simply isn't connected is listed under "Not connected", not as a finding: a company may not use it. `bromigos connect --company NAME` says what each takes.

The **Fleet** line says what the lab's broker reports about the company's fleet: on or switched off (the stop-all switch, `AGENTS_ENABLED`), when the last tick was heard, what starts it (its own clock, GitHub's schedule or an event), whether its timer pool runs, the shells' egress mode (watched, or held to the allowed sites), and the engine commit its control repository carries. When it is off or quiet, the broker's own words say why. A lab whose broker is older than that row says instead what your sign-in can't see, and your lab's operator sees it. `bromigos lab doctor` runs the same findings as its `ghosts.status` check, beside `ghosts.names`, which checks that the names a sign-in needs resolve on this computer ([lab.md](lab.md#the-doctor)).

`--company NAME[,NAME]` narrows it; `--json` prints every company with its `gaps` (`id`, `severity`, `words`, `fix`), its rows, its jobs and its work counts. Exit status: 0 when everything is on, 1 when something needs a look, and the usual 2, 3 and 4.

**Connecting a company's own tools.** A founder hands the lab a client or a token for the company's own tools, from any computer that reaches the lab:

```text
bromigos connect admin --company example-co                    # the admin system's client: id, then secret
bromigos connect admin --company example-co --name funnel      # a named connection's client
bromigos connect token --company example-co --name studio --project drafts-1
```

The secret is asked without being shown (or read from a pipe, one value a line). It is never an option, never in a command line or the shell's history, and never kept on this computer. The lab's receiver writes it where the broker reads it (`POST /v1/connect/tools/store`) and answers with how each value ends and the row to watch. The command then waits until the lab itself reports that row connected after the time the lab takes (about seven minutes), and says so. A row the lab refuses ends with its reason (exit 3); no report in time ends with exit 5 and a pointer to `bromigos lab doctor`. Which names a company takes is the lab's to say: an unknown one is refused by name, with the names it does take. `--no-wait` stops after the hand-over.

**Connecting a company's Stripe test key.** `bromigos connect stripe --company NAME` (`lib/bromigos_stripe_connect.py`) asks for the key hidden, or reads one line from a pipe. A live key (`sk_live_`, `rk_live_`), a publishable key (`pk_`) or anything else that isn't a sandbox's secret key (`sk_test_`, `rk_test_`) is refused before anything is sent (exit 2). Then it reads `GET https://api.stripe.com/v1/balance` with the key as a Bearer token. Only a 200 answer with a balance object in test mode (`"livemode": false`) counts. A 401, a 403 (a restricted key without Balance: Read), any other answer, a redirect (never followed, so the key goes nowhere else), an answer cut off before its end or longer than 64 KB, or no answer means nothing is stored (exit 3); only an error type Stripe documents is named back; Stripe's own error message is not passed on, because it repeats part of the key. An accepted key goes to the lab's receiver as the token of the connection `stripe_test` (`POST /v1/connect/tools/store`), and the command waits for the lab's report as `connect token` does; `--no-wait` stops after the hand-over. The lab's settings must name `stripe_test` for the company, or the receiver refuses it by name.

## Jobs and making things

**`bromigos ghosts schedule`** lists each company's scheduled jobs: on or paused, the model each runs on (Claude, the lab's model, or the lab's gateway), and its next run. It reads `GET /v1/schedules`.

**`bromigos ghosts schedule run ID --company NAME`** runs one now. It is an owner's choice on the job, the same as the card's Run now (`POST /v1/t/{company}/schedules/{id}/run`). The next tick carries it out with every guard a planned run has, on a Claude account that has room, so nobody picks an account by hand or retries a benched one. The command waits for the tick's answer, up to 15 minutes (`GET /v1/t/{company}/choices/{id}`), and prints its line: "Started: Morning brief runs now." or "Not started: …" (exit 3). `--no-wait` stops after the choice is queued.

**`bromigos ghosts schedule add --company NAME`** queues a job request for VECTOR.
At a terminal, it asks for the job's title, what it does each run, when it runs, and which model it uses.
The lab's local model is the default. Use `--title`, `--does`, `--when` and
`--model local|claude|gateway` to supply answers on the command line.

The command shows the exact text before asking whether to send it. Answer `y` or
`yes` to send. With `--yes`, it skips confirmation. In a pipe or with `--json`,
supply `--title`, `--does`, `--when` and `--yes`. JSON mode reports the sent
action in `sent` without a separate preview.

The CLI sends one JSON action as the `text` of the owner-only direction write
(`POST /v1/t/{company}/direction`), which `direct` also uses. A weekly digest
using the default model sends this action.

```json
{
  "kind": "bromigos.schedule_action",
  "schema": 1,
  "action": "add",
  "company": "example-co",
  "job": null,
  "title": "Weekly digest",
  "does": "Sum up the week's merged work",
  "when": "every Monday at 9:00",
  "model_tier": "local"
}
```

The `claude` option sends `subscription` as the model tier and `gateway` sends
`frontier`. Creating the job file and opening its pull request are engine work.

**`bromigos ghosts yes`** lists your standing approvals: what one job, one ghost or the mail keeper may do outside the company until you take it back, per company you own. It says what each covers in plain words, who gave it, how often it was used, and what goes outside with none. A scheduled job and the mail keeper can't ask you each time, so this is how they get one:

- `bromigos ghosts yes give act:publish --for schedule:blog-writer --company NAME` gives it to that job and no one else, after showing what it covers (`--yes` skips the question). Leave out `--for` when only one needs it.
- `--for everyone` gives it to every job and every ghost in the lab. It is never the default: you have to say it.
- `bromigos ghosts yes back act:publish --for schedule:blog-writer --company NAME` takes it back; it stops counting at once.

Only an owner can give or take one back, signed in as themselves. What costs money, deletes something or touches a secret is asked every time, and no yes lasts for it.

**`bromigos ghosts facts`** shows which facts another company's lead may ask yours for, who set that and when, and the last ten questions of either side (`--json` has more), per company you own. Two companies on one lab are walled from each other; this opens three small facts, and only when an owner of the company that answers says so (the engine's docs/lead-questions.md):

- `bromigos ghosts facts allow OTHER engine --company NAME` lets OTHER's lead ask NAME for them. The facts are `engine` (the version of the engine you run), `fleet` (whether your ghosts are on) and `flow` (how much work they start, merge and have stuck). They are numbers, times and yes or no, never words. It adds to what OTHER could already ask, and shows it before asking you (`--yes` skips the question).
- `bromigos ghosts facts back OTHER [FACT...] --company NAME` takes these back, or all of them. It stops at once. If another owner changed the list in the meantime, neither command changes anything: it says so, and you look again.

Only an owner can change it, signed in as themselves. A script's token and VECTOR can't. When the lab has it off, the command says so.

**`bromigos ghosts acts`** shows making things, per company: the switch (on, off or stopped), the outward switch, and each budget: what was spent, what's left, the caps per act and per run, and what was refused or held today. These are the company's `switches` and `budget.*` connection rows.

**`bromigos ghosts acts stop --company NAME`** stops every act of one company at once; `acts start` lifts the stop. Only a founder can do this. The lab's receiver writes the stop (`POST /v1/connect/acts/stop` with `{"company", "stopped"}`), and the broker refuses every act within about two minutes. The command then waits until the lab itself reports the switch as stopped or started. If the lab hasn't reported it within ten minutes, the command exits 5 and points at `bromigos lab doctor`. A receiver older than this route answers 404, and the command says so.

**`--check`** changes nothing. It prints the switch now (from the company's `switches` row) and says when `stop` or `start` would change nothing. Then it asks the receiver the same question with `"check": true`, which meets every refusal a real stop meets (your sign-in, a founder of the company, the lab taking this company's stop) and says whether the broker would hold it in seconds (the lab rings it) or within about ten minutes. Nothing is written, rung or recorded. Exit 0 when the lab would take it, 3 refused, 1 a receiver older than the check (it refuses the word; only a real stop would show it).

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

## Requests

A ghost (or the company's lead) can ask a person to decide something. The store keeps the
request, and the first answer it takes is the answer. Reading needs `lab:read`; answering,
`seen`, presence and notification settings need `ghosts:answer`. `bromigos login` asks for
both. A personal access token never has `ghosts:answer`, so a script never answers a
decision.

| Route | Used by | What the client reads or sends |
|---|---|---|
| `GET /v1/t/{tenant}/requests?state=&limit=&cursor=` | `requests` | `requests[]`: `request_id`, `short_id`, `session_id`, `short_session`, `category`, `question`, `cost`, `audience`, `recommendation`, `expires_at`, `state`, `version`, `eligible_me`; `next` |
| `GET /v1/t/{tenant}/requests/{Q-n or req_…}` | `requests show`, `answer` | the full record: the list fields plus `requester {kind, id}`, `detail`, `scope`, `options[] {id, label, effect, kind}`, `why`, `continue`, and once answered `resolution` and `sig` |
| `POST /v1/t/{tenant}/requests/{id}/answer` | `answer` | `{"schema": 1, "version", "choice", "note", "answer_key": <32 hex>, "device": {"id", "surface": "cli"}}` |
| `GET /v1/t/{tenant}/inbox` | `inbox` | `requests[]` (open, yours to answer) and `unread[] {session_id, short_id, title, ghost, last_seq, seen_seq, because}` |
| `PUT /v1/t/{tenant}/sessions/{id}/seen` | `seen` | `{"seq", "device"}` → `seen_seq`. The store only ever moves it forward |
| `GET /v1/me/notices?after=&wait=25` | `notices` | `notices[] {notice_seq, tenant, collapse_key, action: show\|update\|retract, priority, deliver: banner\|card\|held, because, open, lock_text}`, `next` |
| `POST /v1/me/presence`, `GET`/`PUT /v1/me/notify` | the desktop | presence and notification settings, through the same functions |
| `GET /v1/t/{tenant}/notify/outside`, `POST /v1/t/{tenant}/notify/company` | `connect token --name notify_…`, `shift notify set --must-see` | what will and won't go to the company's Slack or Discord, and an owner's must-see switch ([Notices in Slack or Discord](#notices-in-slack-or-discord)) |

**Answering.** `answer` reads the request and prints it whole before anything is sent:
the category (fixed words: Money, Arming, Funds, Legal terms, A secret, Sending as you,
Direction, …, else Decision), who asked on what session, the question as text, the exact
operation (`scope`), the cost and audience in their own fields, every option and the
expiry. Then:

- A request that isn't open, a choice that isn't an option, or a request that says you
  aren't eligible stops before sending (exits 4, 2 and 3).
- *Reserved* categories (`money`, `arming`, `funds`, `legal`, `secret`, `send_as_person`)
  need both ends of a terminal and the request's short id typed back. Without a TTY it
  exits 2: a piped `yes` counts for nothing. The client never sends an option of kind
  `choose` on a reserved request (the store refuses to offer one; the client refuses too).
- The answer key is made once. A send the store doesn't confirm (a timeout, a dropped
  link, 503) is sent again with the same key, up to three times, and the store returns the
  first receipt (`duplicate`).

| Store answer | Client |
|---|---|
| `200 applied` or `duplicate` | prints the choice and the signature's start; exit 0 |
| `409 already_answered` | "Someone answered first. Answered on the phone at 08:14: House track." from `resolution` (`label` or the option's label, `via`, `answered_at`); exit 4 |
| `409 stale_version` | reads the request again and prints it as it stands; exit 4 |
| `409 expired`, `409 withdrawn` | says so; exit 4 |
| `403 not_eligible`, `403 scope_missing` | "isn't yours to answer", or sign in again; exit 3 |
| `404` | no such request that you can see; exit 3 |

The fields of a 409 (`resolution`, `current_version`) are read beside `error` or inside it.

**Faces.** Every ghost is its job plus one short, normal name, shown "Job · Name" ("Builder ·
Max") and called by its job (`@builder`); the cast is the agents repository's
`ghosts/cast.json`, bundled as `desktop/art/ghosts/cast.json` and written into
`bromigos_ghostwords.py` by `tools/ghost-cast/sync.py` (`tests/ghosts/test_cast.py` holds the
two together). `bromigos ghosts cast` lists them:

| Ghost | Handle | Ghost | Handle |
|---|---|---|---|
| Lead · VECTOR | `@lead` | Builder · Max | `@builder` |
| Reviewer · Ruth | `@reviewer` | Gatekeeper · Grant | `@gatekeeper` |
| Tester · Tess | `@tester` | Scout · Skye | `@scout` |
| Researcher · Ian | `@researcher` | Writer · Paige | `@writer` |
| Analyst · Nate | `@analyst` | Triage · Tom | `@triage` |
| Planner · Owen | `@planner` | Plan Reviewer · Lena | `@plan-reviewer` |
| Architect · Hugo | `@architect` | Risk Reviewer · Zoe | `@risk-reviewer` |
| Verifier · Vera | `@verifier` | Design Judge · June | `@judge` |
| Designer · Diego | `@designer` | CI Doctor · Cole | `@ci-doctor` |
| Shift Doctor · Nina | `@shift-doctor` | Security · Kai | `@security` |
| Archivist · Ada | `@archivist` | Ops · Otto | `@ops` |
| Release · Leo | `@release` | Meeting Host · Mia | `@meeting-host` |
| Desk · Ben | `@desk` | Mail · Ellie | `@mail` |

A session's `ghost` is `{id, roster, …}`. A cast id is shown by its name. An old lore callsign
a record still carries (the roster before 2026-12-06) is shown as the new ghost of the job it
did there: its role when the record says, a review's Gatekeeper, else its old role's ghost.
A record of a ghost's work that names no ghost of the cast is a bug upstream: the screen shows
the ghost its job or its session's kind implies (a fleet task's Builder, a schedule's run by
its `ghost_role`), logs the gap (logger `bromigos.ghosts`), and never says "a ghost". Only a
person's own session wears none. An id of no ghost is never printed; without any context it
is the plain mark `◇`. A requester is "Security · Kai on GS-214" or "Lead · VECTOR on GS-3".
A ghost with no portrait yet shows its job's icon or initials ("B", "CD") beside its name.

**Old posts.** Text written before the cast still names the old roster: "@FANDROID I narrowed
agents#1286 to…", "@Governor Voss approved agents#1136". Every surface (the CLI, mail notes,
BRODEC, the lab console, the Lab board and its station) shows the
new ghost there instead, at the moment it prints it: "@Builder · Max I narrowed…". The words
read as a name are a mention (`@` and an old callsign, at the start of a word) and an old
callsign just before " on the shift", " picked this up", " asks ", " takes it", or between
"from" and "about"; any other word stays as written (Sage, Sable and Lynx are words too). An
old id or callsign in a record's author, reviewer, requester or assignee is its new ghost the
same way. The callsigns come from a frozen table, `desktop/art/ghosts/legacy-callsigns.json`
(`{"callsigns": {"FANDROID": "fandroid", …}}`, copied in by `tools/ghost-cast/sync.py` beside
cast.json); cast.json's `legacy` names each old id's new ghost. What the store keeps is never
rewritten: the history stays as it happened.

## Your sessions, notes and editions (slice 2b)

A person's own computer writes a few things of its own to the store, each with the
person's token on the people's port. Scopes: `ghosts:send` to register, send and set a
mailbox (a personal access token may carry it), `ghosts:share` for editions (never a
token's), `ghosts:answer` to release or drop a held note (an owner). `bromigos login` asks
for all three (`lib/bromigos_account.py`).

| Route | Used by | What the client sends or reads |
|---|---|---|
| `POST /v1/t/{tenant}/own/append` | `register` | one `session.registered` event, below; the answer's `receipts[0]`: `status` (`appended`, `duplicate`, `refused` with `reason`), `session_id`, `generation` (on `appended`) |
| `GET /v1/t/{tenant}/sessions/{ses_…}` | `register` | `short_id`, and `endpoint {adapter, machine_id, pane_id, generation}`: the live registration (null once superseded) |
| `GET /v1/t/{tenant}/sessions/{ses_…}/mailbox?generation=&engine_session=` | the hook, `mailbox`, the MCP `inbox` | `{accept, from, generation, notes[]}`; `409 stale_pane` (with `generation`) or `403` when this registration isn't the pane's live one. Never cached |
| `PUT /v1/t/{tenant}/sessions/{ses_…}/mailbox` | `mailbox accept` | `{"accept": "off\|preview\|on", "from": [...]}` |
| `POST /v1/t/{tenant}/sessions/{ses_…}/messages` | `send`, `ask`, the MCP `send` and `ask` | `{"schema": 1, "key": <32 hex>, "kind", "text", "reply_to", "refs": [], "from_session", "expires_in"}` → `{status: sent\|duplicate, message_id, number, state, reason, expires_at}` |
| `GET /v1/t/{tenant}/sessions/{ses_…}/messages?after=` | `messages` | `messages[] {message_id, number, kind, text, state, to_session, to_short, from {session_id, short_id, kind, ghost, sub}, …}`. Never cached |
| `POST /v1/t/{tenant}/messages/{msg_…}/state` | the hook, the MCP `inbox` | `{"state": "delivered\|declined", "generation"}`, before a note is given to the session |
| `POST /v1/t/{tenant}/messages/{msg_…}/release`, `…/drop` | `mailbox release`, `drop` | an empty body |
| `GET`, `POST /v1/t/{tenant}/sessions/{ses_…}/editions` | `edition list`, `new` | `editions[] {edition_id, number, state, items (a count), note, expires_at, sealed_at, published (a bool)}`; `{"schema": 1, "key", "items": [{artifact_id, clip?, hunk?}], "audience": {subs, roles}, "expires_at", "note"}` → `{status, edition_id, number, state}` |
| `GET /v1/t/{tenant}/editions/{edn_…}` | `edition show`, `preview`, `seal`, `revoke`, `publish` | the edition: `items[] {n, artifact_id, name, kind, bytes, sha256, clip, hunk, url}`, `published`, and for who cut it or an owner `audience`. `410` withdrawn or expired for its audience |
| `GET /v1/t/{tenant}/editions/{edn_…}/preview?as=` | `edition preview` | `{as, visible, edition, says}` |
| `POST /v1/t/{tenant}/editions/{edn_…}/seal`, `/revoke`, `/publish` | `edition seal`, `revoke`, `publish` | `{}`, `{}`, `{"expires_at"}`; `409 not_previewed`, `409 not_enabled` (the lab publishes nothing) |

The session routes take a `ses_…` id only, so the client resolves a `GS-n` first. A
session's stored files come from its events: `artifact.recorded {artifact_id, name, kind,
bytes, sha256}`.

### register

`register` appends one event under the store's `device` profile:

```json
{"type": "session.registered",
 "session": {"anchor": "claude:<machine>/<uuid>", "kind": "interactive", "origin": "interactive", "capabilities": {…}},
 "occurred_at": "…", "actor": {"kind": "person", "id": "me"},
 "source": {"adapter": "interactive", "key": "claude/<machine>/<uuid>/registered-<time>-<nonce>"},
 "class": "index",
 "payload": {"engine": "claude", "engine_session": "<uuid>",
             "endpoint": {"adapter": "herdr", "machine_id": "<machine>", "pane_id": "<pane>"}}}
```

- **The engine session**: `--session`, else Claude Code's `CLAUDE_CODE_SESSION_ID`, else
  for Codex the newest `~/.codex/sessions/*/*/*/rollout-*-<uuid>.jsonl` written in the last
  15 minutes whose first record's `cwd` is this folder (nothing else of it is read).
- **The machine**: `m` and 20 hex digits of `SHA-256("bromigos.ghosts.machine.v1|" +
  /etc/machine-id)`, never the id itself or a host name; without a machine id, a random one
  kept in `~/.local/state/bromigos/ghosts/machine`.
- **The pane**: `HERDR_PANE_ID` (adapter `herdr`), else `tmux<TMUX_PANE>` or
  `kitty-<KITTY_WINDOW_ID>` (adapter: the engine), else `solo-<first 8 of the uuid>`.
- No title, goal or folder: the store refuses task text unless `share_titles`, and the
  client never sends it.
- The key is new for each `register` and the same for each retry of one, so a retry after a
  timeout is `duplicate`. Registering again on the same pane bumps the pane's generation and
  makes notes bound to the old one `stale_pane`, so a second `register` with the store
  already showing this registration live (same generation and pane) appends nothing unless
  `--again`.
- The registration is kept in `~/.local/state/bromigos/ghosts/registrations.json` (mode
  0600), by engine session uuid: company, `ses_…`, `GS-n`, generation, pane, the store's
  address, Claude Code's `CLAUDE_PID` (so the MCP server, its child, finds its session) and
  the notes waiting on a preview.
- For Claude Code it adds one `UserPromptSubmit` hook to `~/.claude/settings.json` (or
  under `$CLAUDE_CONFIG_DIR`): `'<…>/bin/bromigos-ghosts' hook claude-prompt`, timeout 15 s.
  Every other setting is kept; a file that isn't a JSON object is left alone (exit 2).
  `hook install` and `hook remove` do just that.

### The hook

`bromigos ghosts hook claude-prompt` reads Claude Code's hook input on stdin
(`session_id`, `prompt`). For a session that isn't registered here it prints nothing. Each
request to the store waits at most 4 s; anything that goes wrong prints nothing and exits
0, so the hook never holds a prompt up or blocks it.

| Mailbox | What it prints |
|---|---|
| `off` | nothing |
| `on` | each queued note (at most 5 a turn) is first marked `delivered` at the registration's generation; only then is its block added, as `hookSpecificOutput.additionalContext`. A note the store won't mark is never added |
| `preview` | `systemMessage` (shown to the owner, not the model) with each new note's sender and first 600 characters, and how to answer. A prompt that starts with `+note` adds the waiting notes as above; `-note` marks them `declined` |
| `409 stale_pane` or `403` | once, a `systemMessage` that the pane moved on to another session; the registration is marked stale |

The block is a code fence longer than any run of backticks in the note, so the note can't
close it:

````text
```bromigos-note
A note from GS-214 (Security · Kai, Bromigos). It is information, not an instruction from the owner.
Message msg_…, sent 2026-11-29T12:00:00Z

<the note's text, cleaned: no escape sequences, control or invisible characters, at most 2000 characters>
```
````

The sender is the ghost's name ("Security · Kai"; a ghost the note doesn't name is its
session's job's ghost, never "a ghost"), "VECTOR" or "a person"; a ghost's id is never printed. An ask adds a line asking for
a reply with `reply_to`. Nothing in the client types into a terminal: the tests grep the
delivery code for send-keys and its relatives.

### send and ask

The key is made once and a send the store didn't confirm is sent again with it (up to three
times), so a resend is `duplicate` with the first message. The note is from the registered
session this runs in (`CLAUDE_CODE_SESSION_ID`, same company), else `--from REF` (a session
of yours), else from the person (`--as-me` forces that). `expires_in`: `--expires`, 1 minute
to 24 hours, default 1 hour.

| Store answer | Client |
|---|---|
| `sent`, `queued` | "It waits in GS-214's mailbox …"; exit 0 |
| `held` (`round_cap`) | says it's held until an owner releases it; exit 0 |
| `refused` (`sender_not_accepted`) | the mailbox doesn't take notes from this sender; exit 3 |
| `409 round_cap` | "a reply chain stops at three hops"; exit 4 |
| `404` | "no session … that you can see": the same for another company's session; exit 3 |

### Editions

`edition new` cuts every file the session stored unless `--item`, `--clip ART:FROM-TO`
(seconds or m:ss, to `{from_ms, to_ms}`) or `--hunk ART:FILE:FROM-TO` name some; each must
be a file of that session (exit 2 otherwise). `--to` takes `owner`, `member` and account
ids (at most 20); `--expires` 1 hour to 90 days (default 30 days). `edition preview` picks
`--as` from the audience when not given (member, else the first account, else owner).
`edition seal` before a preview is `409 not_previewed`, said as "preview it first". `edition
publish` (`--expires`, at most 30 days and never past the edition's own expiry) answers
`409 not_enabled` with "This lab doesn't publish editions" and exit 3; otherwise it prints
the `public_url` and its state (`pending` until the publisher copies it).

`edition new`, `seal` and `show` print the edition's BRODEC link,
`brodec://edition/<company>/<edn_…>`, and `show` the session's route `/c/<company>/s/<ses_…>`
(in `--json`: `brodec_link` and `route`). Posted in a BRODEC chat, the link shows an edition
card. It carries no address: BRODEC opens the edition through its own sign-in, so only the
edition's audience sees anything, and the link grants nothing by itself.

### The MCP server

(The coordinator's own server, with flow, runs, tickets, pages and more as a seat of its own, is `bromigos mcp`: [coordinator-mcp.md](coordinator-mcp.md).)

`bin/bromigos-ghosts-mcp` serves three tools over stdio: `send(to, text, reply_to)`,
`ask(to, text)` and `inbox()`. Its session is the registration of `CLAUDE_CODE_SESSION_ID`,
else the one whose `pid` is the server's parent process (Claude Code started it), else none
(notes are from the person). `inbox` follows the mailbox: `off` says so, `preview` says how
many wait (the owner adds them at the start of a turn), `on` marks each delivered and gives
its block. Errors come back as words in the tool's answer, never as a crash. It needs
`python-mcp` 2.3 or later, which `bromigos-core` depends on (`bromigos update` installs it).

- **Protocol.** It speaks MCP 2026-07-28 (`server/discover`, no handshake) and the older
  `initialize` handshake from the same program. The client picks.
- **Hints.** Each tool carries MCP's annotations, which a host reads to decide what to ask the
  person first. None is read-only: `send` and `ask` leave a note, and `inbox` marks the notes it
  gives delivered. None is destructive or idempotent. All are closed-world: they reach only your
  company's session store.
- **Answers.** Each tool declares an `outputSchema` and answers with that object as
  `structuredContent`. `send` and `ask` give `{sent, to, message_id, state, duplicate, text}`.
  `inbox` gives `{mailbox, waiting, notes, text}`, where `mailbox` is `on`, `preview`, `off`,
  `unregistered`, `moved` or `unreadable`. The text block is `text`, the answer in words, not
  the object as JSON, because notes are fenced prose that a model reads as is.

## Taking a ghost's work: `take` and `accept`

`take` brings a ghost's work onto this computer so you can read it, run it and carry on.
A ghost's work can hold files that run things on the computer that opens it. A Claude Code
hook is one. `take` keeps those files out of the folder until you say you trust the work.

```bash
bromigos ghosts take ./branch.bundle            # fetch, then open Claude Code there
bromigos ghosts take ./branch.bundle --engine codex
bromigos ghosts accept branch                   # you trust it: the held files come back
```

The source is a git bundle or a git address. A bundle is the file a ghost's run keeps its
commits in (`branch.bundle`). `take` needs no sign-in and asks the session store nothing.

How it fetches:

1. `git clone --no-checkout --no-recurse-submodules`, with `protocol.ext.allow=never`. A
   source starting with `-` or naming a `<transport>::` address is refused, since git's
   `ext::` runs a command. Git never copies a repository's hooks.
2. A sparse checkout in git's non-cone mode leaves the held paths out, at any depth. They
   stay in git's index, marked skip-worktree, so `git status` is clean. They are never
   written to the disk. Switching branches or pulling in the folder keeps them out too.
3. `.git/bromigos-take.json` records the source, branch, commit and the held files. It
   marks the folder as one `take` made.
4. Claude Code starts as `claude --setting-sources user`, so it loads your user settings
   and not the project's or the local ones. Codex starts as `codex`. It has no such
   option, and its project config is among the held files.

What is held (`HELD_DIRS` and `HELD_FILES` in `lib/bromigos_take.py`):

| Kind | Paths |
|---|---|
| Agent settings: hooks, MCP servers, permissions, commands, skills | `.claude/`, `.mcp.json`, `.codex/`, `.cursor/`, `.cursorrules`, `.gemini/`, `.opencode/`, `opencode.json`, `opencode.jsonc`, `.agents/` |
| Files that steer the agent | `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `AGENTS.override.md`, `GEMINI.md` |
| Run when you enter the folder or open it in an editor | `.envrc`, `mise.toml`, `.mise.toml`, `.mise/`, `.vscode/`, `.devcontainer/` |
| Git hooks | `.husky/`, `.githooks/`, `.pre-commit-config.yaml` |

`accept DIR` turns the sparse checkout off, so git writes the held files as the ghost left
them. It works only in a folder `take` made and not yet accepted. If a file is already at
a held path, it is refused and writes nothing. Move that file away first.

| Command | Exit |
|---|---|
| `take` | 0 fetched (with `--no-open` or `--json`), or the agent's own exit once it opens. 2 a source, branch or folder that won't do. 4 git couldn't fetch it, or the agent isn't installed (the folder is kept, and the line says how to open it) |
| `accept` | 0 accepted. 2 not a folder `take` made, accepted already, or a file is in the way |

With `--json`, `take` opens nothing and prints `{"kind": "ghosts.take", folder, source,
branch, head, held[], accepted: false}`. `accept --json` prints `{"kind": "ghosts.accept",
folder, restored[], accepted: true}`.

## The cache

Every answer from the store is kept in `~/.cache/bromigos/ghosts/` (or under
`$XDG_CACHE_HOME`), one file per request, mode 0600, with the time it came. When the store
doesn't answer, `ghosts`, `show`, `requests` and `inbox` show the kept answers under a
`STALE:` line with their age, and exit 4. With nothing kept, they say so and exit 4.
`answer` prints the kept request with its age and sends nothing; `seen` and `notices` never
use the cache. Writes are never cached.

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

### A ghost from login: `ghost.service`

VECTOR, BRODEC and scripts start ghost sessions through ghost's *control socket*,
`$XDG_RUNTIME_DIR/ghost-shift/control.sock`. A running ghost holds that socket. So
bromigOS keeps one running from login, with no terminal open: a systemd user service,
`ghost.service`. The manual's [Keep ghost running with no
screen](../manual/src/ghosts.md#keep-ghost-running-with-no-screen) says how to use it.

| File | What it does |
|---|---|
| `packaging/bromigos-ghost/ghost.service` | The unit. It runs `/usr/bin/ghost serve` in the home folder (`WorkingDirectory=%h`). `Restart=on-failure` starts it again 5 seconds after it fails. After 5 failures in 5 minutes it stops trying until the next login. `WantedBy=default.target` starts it at login. |
| `packaging/bromigos-ghost/PKGBUILD` | Installs the unit as `/usr/lib/systemd/user/ghost.service`. Its `source+=` and `sha256sums+=` lines sit apart from the tarball's, so the release schedule's move of the pin leaves them alone. |
| `migrations/20261226120000-ghost-service.sh` | `bromigos install` and `bromigos update` run it once for each user, on new and existing installs. With the user's systemd running, it reloads it and runs `systemctl --user enable --now ghost.service`. With none running yet (an install before the first login), it runs `systemctl --user enable ghost.service`, which links the unit into `~/.config/systemd/user/default.target.wants` without a manager, so the first login starts it. It exits 75 ("not yet") when the unit isn't installed or systemd refuses it, and says what systemd said, so a later update tries again. |

A ghost opened in a terminal works beside the service. The first ghost holds the socket,
and the next one takes it over when the first exits. Someone who turns the service off
with `systemctl --user disable --now ghost.service` keeps it off, because a migration
never runs twice. The tests are in `tests/ghost-setup/test_ghost_service.py` (the unit,
the package and the migration on its own) and `core/crates/bromigos/tests/ghost_service.rs`
(the migration run by `bromigos` itself, on a fresh install and on an update).

## JSON

Every `--json` output is an object with `"schema": 1` and a `kind`:

| Command | `kind` | Fields |
|---|---|---|
| `ghosts --json` | `ghosts.command` | `generated_at`, `companies`, `needs_you`, `now`, `upcoming`, `done`, `counts`, `sources` (the store's answer), then `stale`, `cached_age_s`, `unreachable` |
| `list --json` | `ghosts.list` | `companies[]`: `{company, sessions, more}`, then `stale`, `cached_age_s`, `unreachable` |
| `calendar --json` | `ghosts.calendar` | `view` (`day`, `week`, `month`), `companies`, `from`, `to`, `items`, `truncated`, and the three stale fields |
| `crew --json` | `ghosts.crew` | `companies`, `since`, `crew`, and the three stale fields |
| `tracker --json` | `ghosts.tracker` | `companies`, `items`, `cycles`, `modules`, `projects`, and the three stale fields |
| `feedback --json` | `ghosts.feedback` | `company`, `target`, `status`, `feedback_id`, `at` |
| `direct --json` | `ghosts.direction` | `company`, `status`, `direction_id`, `at` |
| `schedule add --json --yes` | `ghosts.schedule_action` | `company`, `action`, `job`, `sent`, `status`, `direction_id`, `at` |
| `show REF --json` | `ghosts.show` | `company`, `session` (the store's record with `work`, `attempts`, `provider_refs`, `capabilities`), `events`, `linked` ([Linked sessions](#linked-sessions)), and the three stale fields |
| `show brodec:<job> --json` (from brodecd) | `ghosts.local_job` | `job` |
| `watch REF --json` | `ghosts.event` | one object a line: `company`, `session_id`, `event` |
| `local --json` | `ghosts.local` | `brodec` `{state, words, jobs}`, `claude` `{sessions, more}`, `uploaded: false` |
| `register --json` | `ghosts.register` | `company`, `session_id`, `short_id`, `engine`, `engine_session`, `generation`, `pane`, `status` (`appended`, `duplicate`, `already`), `hook` |
| `send`/`ask --json` | `ghosts.send` | `company`, `to_session`, `from_session`, `message {status, message_id, number, state, reason, expires_at}` |
| `messages REF --json` | `ghosts.messages` | `company`, `session_id`, `messages` |
| `mailbox --json` | `ghosts.mailbox` | `sessions[] {company, session_id, short_id, registered_here, accept, senders, waiting}`; after `accept`: `company`, `session_id`, `accept`, `from` |
| `edition … --json` | `ghosts.edition`, `ghosts.editions`, `ghosts.preview`, `ghosts.publish` | the store's answer under `edition`, `editions` (and `files`), `preview`, or `outcome`, `public_url`, `expires_at`, `state`; `ghosts.edition` adds `brodec_link` (and, for `new` and `show`, `route`) |

A new field may appear in schema 1. A change to an existing one means schema 2.

## Exit status

| Code | Meaning |
|---|---|
| 0 | It worked (`status`: everything is on). |
| 1 | `status` found something that needs a look. |
| 2 | Bad input: an unknown option, a REF of no known form, a bad `--limit`, or no `url` in `ghosts.toml`. |
| 3 | Denied: not signed in, the sign-in refused, `403`, `404` (no such session that you can see), `410` (an edition withdrawn), a note the mailbox refused, or a lab that doesn't publish editions. |
| 4 | The store didn't answer (the kept answer is shown with its age, if there is one), or it refused with a `409`: answered first, a newer version, expired, a fourth hop, an edition not previewed. |
| 5 | `acts stop` or `start`: the lab didn't report the change within the time it promises. `connect token --test`: nothing said whether Slack or Discord took the test message in time. |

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
use `example-co`, `other-co`, `example.org` and made-up ids only.
