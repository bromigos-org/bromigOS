# VECTOR's MCP server (`bromigos mcp`), used by the coordinator

The coordinator is the Claude Code session that runs the build on the owner's workstation: it reads how work flows, reviews and merges, briefs builders and answers what the system can answer. Until this server it did all of that through `gh`, `kubectl` reads, shell scripts and GitHub issues, with no direct line to the lead, VECTOR, the runs, the session store or the trackers. `bromigos mcp` is that line: an MCP server on stdio whose tools read and act on the lab's session store as a seat of its own.

| File | What |
|---|---|
| `bin/bromigos-mcp` | the program: `serve` (stdio, the default), `check`, `tools`, `install`; the MCP server apart from its transport (`server()`) |
| `lib/bromigos_mcp.py` | the tools, apart from MCP (`Tools.call(name, arguments)`), each one or two calls to the store; their schemas (`TOOLS`, `OUTPUTS`), the entry set (`ENTRY`) the short text (`summary`) and the writes' audit log |
| `lib/bromigos_seat.py` | the seat's own sign-in |
| `tests/ghosts/test_coordinator_mcp.py`, `tests/ghosts/fake_seat.py` | every tool against a stand-in store, the sign-in against a stand-in sign-in system, the install, and the program over stdio in both protocol eras |

## The protocol: MCP 2026-07-28

The server targets **MCP 2026-07-28** and the August 2026 roadmap, through the official Python SDK (`python-mcp` 2.3, the newest; it serves 2026-07-28 and the 2025-11-25 handshake from one process).

- **Stateless.** Nothing depends on `initialize` or on a session: a 2026 client calls `server/discover` (or nothing) and then any request; who calls (`clientInfo`), with what (`clientCapabilities`) and in which version are read from that request's own `_meta`, never remembered. A client of the older handshake still works; it sends none of that, so the caller is unknown, never looked up.
- **ghost is told the version.** `bromigos ghost setup coordinator` writes `"protocol": "2026-07-28"` and `"timeout": {"startup": 120000}` for this server in ghost.json. Without it OpenCode asks first and, after a few seconds with no answer (a busy computer), falls back to the older handshake on the same pipe, which the server then refuses: that session never gets the tools. Told, it waits for them, two minutes at most.
- **ghost's read-only helpers.** The same setup lists the tools they may call (`readOnlyTools`): `flow`, `search` and `read`. `bromigos update` adds `read` once to a list an older setup wrote (`migrations/20261227170000-ghost-read-tool.sh`). A list you changed stays yours.
- **Handles are arguments.** Every row a tool answers carries the handle the tool that opens it takes, under the same name: a run's or session's `ref` (`GS-12`) and `session_id`, a ticket's `ref` (`EXA-7`), a question's `ref` (`Q-7`), a page's `page_id`. Pass it back as an ordinary argument; nothing is kept between calls.
- **Structured answers.** Every tool has an `outputSchema`; its answer is `structuredContent` (one JSON object that the schema holds, checked in the tests), beside a short text: what happened in a line and the first handles, for a client that reads text alone (`serve --text json` puts the whole answer in the text instead). A refusal is an error result (`isError`) with `error` in words and, from the store, its `status`.
- **Annotations.** Every tool says `readOnlyHint`, `destructiveHint`, `idempotentHint` and `openWorldHint`: reads are read-only and idempotent; a decision, an answer and an order are idempotent writes (once more changes nothing); a message, a note, a page, a comment and a job run are not; `order_session` (it can stop work) and `act` (it reaches it) are destructive; all are closed world.
- **Tasks for long writes** (the tasks extension, SEP-2663): see "Long writes are tasks" below.
- **Not used:** sampling, roots, protocol logging (diagnostics go to stderr; `BROMIGOS_MCP_LOG=info` says each call there) and the old HTTP+SSE transport.

### Progressive discovery: the entry set

`tools/list` lists four tools: `flow` (is work flowing), `search` (find things), `read` (use a tool that only reads) and `act` (use any tool). `search` with no words lists the detailed tools, each with what it does and whether it writes; with words it also finds the companies' tickets, sessions and pages, each with its handle and `use`: the tool and the arguments that open it. `with` says which of `read` and `act` takes it. Both take `{tool, arguments}` and answer that tool's own answer under `answer`, or with `describe: true` the tool's schemas and hints. A detailed tool is also callable by its own name, unlisted. While the spec's own lazy listing isn't final this is the plain pattern; `bromigos mcp serve --tools all` lists every tool flat for a client that wants them all.

### Over HTTP, later

The transport is stdio, and the server object is built apart from it (`server()`), so Streamable HTTP for the lab is the SDK's stateless Streamable HTTP app on the same object. Over the network it isn't served yet (`--transport http` refuses, in words): a seat's password grant is not enough. The one exception is the reads on the loopback, above. The design:

- **OAuth 2.1** with the lab's authorization server (Hydra) as the authorization server and this server as a protected resource: Protected Resource Metadata (RFC 9728) names it; a client gets a token by the authorization-code flow with PKCE (a person's client) or client credentials (a seat), with the resource indicator (RFC 8707) so a token for this server is good for nothing else.
- **DPoP-bound tokens** (RFC 9449): each request carries a proof signed with the client's key, so a token that leaks is useless without the key.
- **The caller per request**: the token's subject and scopes decide, per call, what it may read and do, as the store already decides for the seat; still nothing kept between requests.
- The stdio seat keeps its Vault-backed grant.

MCP Apps (`ui://` resources), such as a flow dashboard with this text as its fallback, are for later.

## VECTOR's reads in the lab (`--tools reads`, `--tools reads,builders`)

VECTOR's brain (the `bromigo-brodec` Hermes release in the lab) reads how each company is doing through this same server, so it answers with the workstation off (orchestrator design 2026-12-12, P1-5). It runs as a second container in the brain's own pod, from the image `ghcr.io/bromigos-org/bromigos-mcp` (`packaging/containers/bromigos-mcp/`, published by `.github/workflows/mcp-image.yml` from the released `bromigos-core`):

```
bromigos mcp serve --seat vector --tools reads --transport http --listen 127.0.0.1:8765
```

- **The reads alone.** `--tools reads` lists `flow`, `search`, `seat`, `runs`, `run`, `change`, `related`, `did_it_happen`, `why_waiting`, `tickets`, `channel`, `needs_you`, `request`, `sessions`, `session`, `notes`, `pages`, `page`, `usage`, `doctor`, `rounds`, `builders` and `evaluation`, each callable by its name; `act`, every write and a company's calls and Drive documents are not served, and a call to one is refused before the store is asked. `search` lists only those tools.
- **Reads and builders, by the owner's delegation.** `--tools` takes named sets, more than one with commas: `reads` (above) and `builders` (`start_builder`, `steer_builder`, `stop_builder` and `queue_pr`, and nothing else). `--tools reads,builders --delegation` serves exactly the reads and the four builder asks, so the brain can start, steer, stop and queue a builder when the owner asks for it in a message from a verified device, passing that message's `evidence` ([builders.md](builders.md), "Whose builders these are"); everything else is still refused before the store is asked. An unknown set, or a set mixed with `entry` or `all`, is refused at start (exit 2). The lab gives the brain exactly `reads` or `reads,builders`, never `entry` or `all`.
- **Loopback only.** Streamable HTTP (stateless, JSON answers) is served only with named sets (`--tools reads`, or `reads,builders` with `--delegation`: a seat's builder asks would name nobody) and only on `127.0.0.1`, `::1` or `localhost`; anything else is refused as before. Only the containers of the brain's own pod reach it.
- **As VECTOR's own seat.** It signs in as the seat `vector` (VECTOR's own Bromigos account), a member of each company that adds it, with the role that company grants; the store bounds what it reads. In the pod there is no platform checkout and no `vault` command, so `BROMIGOS_SEAT_IDENTIFIER` and `BROMIGOS_SEAT_PASSWORD_FILE` (mounted from the seat's Vault entry by the chart's ExternalSecret) say who it is. Until that file exists every tool answers "the seat vector has no password here yet", and the brain says so.
- **The store's address** is `/config/bromigos/ghosts.toml`'s `url` (a ConfigMap), as for `bromigos ghosts`.

## Who it is: a seat, never the owner

> **The seat is scaffolding (orchestrator design 2026-12-12, §2).** The target has no VECTOR
> seat in any company: each person's VECTOR acts with **that person's own membership and role**,
> by delegation (`bromigos vector connect`, `lib/bromigos_delegate.py`, the platform's client
> `vector`, bound to VECTOR's key with DPoP). The seat stays only until delegation works end to
> end. Then it retires in two steps: these tools sign in through the same delegated path, as a
> client of their own, and after 14 days with no seat call its member rows, its `seat: vector`
> handling in the store, its Vault entry and `vector.json` are removed (P3-8).

The server signs in as a **seat**: a service identity of the platform, defined in the platform repository (`identity/kratos/service-identities/<name>.json`) like the lab's sandbox tester and desk check. Since 2026-12-12 it is **VECTOR's own account**, `vector` (owner's decision): the one agent above the companies, and the only such identity. Its sign-in address is VECTOR's own Google Workspace seat. It was the coordinator's seat (`coordinator`), renamed in place by the platform's seeder (`metadata_public.formerly`), so its account id, its memberships and every record stay, and `--seat coordinator` still means `vector` while the move lasts. It is a **member** of each company that chooses to add it, with the role that company grants (our own company: a member with `seat: vector`; another company: only what that company's own session decides), in the session store's members list. So the store itself bounds it: an owners' page, an owners' line, an owner's direction to VECTOR, a reserved question and an owner's order are refused to it there, whatever the client asks.

- **Its sign-in identifier and where its password is** come from that definition (`traits.email`, `password_in_vault`), read from your checkout of the platform repository: `$BROMIGOS_PLATFORM_REPO`, else `repos.platform` in your private overlay.
- **The password** is read with the `vault` command, with the Vault token the process has. The coordinator's session runs with the builders' narrow token (its `VAULT_CONFIG_PATH` names the builders' token helper), and the builders' Vault policy reads the seat's entry. The password is held in memory for one sign-in, never printed, logged or written.
- **The sign-in** is the BRODEC phone's authorization-code flow with PKCE, through the account site's own password login, as the lab's checks sign in; scopes `openid offline_access lab:read ghosts:answer ghosts:send`. The token stays in the process's memory, is refreshed with its refresh token, and the seat signs in again when that fails.
- **Never the owner's**: the server never reads `bromigos login`'s keyring, `BROMIGOS_TOKEN` or a root Vault token, and nothing falls back to one (`SeatSignIn.test_through_the_store`).
- `BROMIGOS_SEAT_TOKEN`, when set, is a token used alone (the tests' stand-in): never refreshed, nothing read from Vault.

### Making the seat (the owner, once)

The definition is a platform pull request; the Vault policy line is a lab pull request (the builders' reads). Then one command, with the owner's own Vault login and gcloud sign-in:

```
bromigos lab identity add vector --apply
```

For `vector`, the definition keeps the coordinator's Vault entry, so the password already there is kept and the seeder renames the coordinator's identity to VECTOR's in place (`service_identity_renamed`). For a new seat, it puts a random password in Vault where the definition says, seeds the identity (printing its account id), and runs the lab's Vault play with the definition's tag (`builders`), so the builders' token can read the password. The account id it prints goes into the session store's members list for each company, as `member` (a lab pull request). `bromigos mcp check` then signs in and lists the companies and roles.

## Install

```
bromigos mcp install --project DIR
```

adds the server to `DIR/.mcp.json` (Claude Code's project servers) and turns it on in `DIR/.claude/settings.local.json` (`enabledMcpjsonServers`), keeping every other entry. The server entry carries `BROMIGOS_PLATFORM_REPO` and `VAULT_CONFIG_PATH` from the environment it was installed from, so the coordinator's session starts it with the same Vault token helper. `DIR` is the directory the coordinator's Claude Code session starts in. Running it again changes nothing.

### After an update

Nobody has to restart anything or run the setup again after bromigos-core is updated.

- **The server.** Every 20 seconds it looks whether the files it was started from are other ones now. Under ghost it then ends itself, between two calls and never while it follows a task: ghost's engine starts it again by itself at the next call, which was tried with the real engine (OpenCode 2.4.5: the server's status reads `failed` until that call, which is answered by the new one). Of no other client is that known, so there it stays, and its next answer carries a `server_note` with how to start it again, once an hour.
- **The Lead's written rules** (`coordinator-rules.md` beside ghost.json). The builder host, which an update restarts, writes them again when this version has new ones, and so does `bromigos lead`. An open session reads them with its next message. `coordinator.json` keeps a mark of what was written last: a file that isn't that any more was changed by the person, so it stays theirs, and `bromigos lead` says so once for each new version. `bromigos ghost setup coordinator` still writes the rules over it.

## As a person, without bromigOS (macOS)

`serve --delegation` acts as the person who connected VECTOR, with their own role in each of their companies; nothing of it needs a seat, the builders' token or, on a Mac, a Vault.

- **One download.** [packaging/standalone/bromigos-mcp](../packaging/standalone/bromigos-mcp/README.md) is this program for a Mac (Apple silicon) with everything inside, released as `mcp-v<version>`, installed under `~/.local` without sudo.
- **Connecting.** `bromigos-mcp connect` opens the account system's consent page and waits for Allow. That is the person's own step, once per computer. The key and the refresh token are one item of the Mac's login keychain (`Keychain` in `lib/bromigos_delegate.py`), a grant of that Mac's own: `bromigos-mcp disconnect` ends it and leaves VECTOR's grant in the lab alone. Where there is a Vault, `bromigos mcp connect` is `bromigos vector connect`'s grant, kept in the person's own entry.
- **Where the store is.** `BROMIGOS_STORE_URL`, else `url` in `ghosts.toml`, else `account.store` in ghost's settings.
- **As the person, by their ghost.** `order_session`, `tell_lead` and `put_first` also take `owner_proof`: ghost's own signature, made on the person's computer when they typed the order themselves in their ghost session ("stop GS-12", "start PROJ-5 first", "tell the lead …"). The model never writes it. It goes as the header `Ghost-Owner`, and is never kept, logged or said back; a wrong shape is refused before the store is asked. The store checks it and does the act as that person, with their role, and the answer says so in `as`. A company has to turn this on (`ghost_owner_acts`, off by default). Where it is off, or the matter is reserved, or it was too many in an hour, `order_session` and `tell_lead` go as VECTOR's, as without a signature, and `not_as_them` says why. `put_first` has no such way: it is refused. Any other refusal of a signature is a refusal. The agents repository's docs/sessions.md, "The owner's ghost acts as them", has the store's side.
- **What is not served.** `label_item`, `set_priority`, `link_issue`, `meetings`, `meeting`, `documents`, `document`, `files_report`, `archive_plan`, `ticket` and `lab` (and `put_first`, whose signature comes with a person's ghost, never a delegation): the store keeps those routes to VECTOR's seat. They are neither listed nor answered. `builders` is served, and so, since 17 December, are `start_builder`, `steer_builder`, `stop_builder` and `queue_pr`: the store takes a delegation's ask as the owner's own only with `evidence`, the room and event of the owner's message from a device the bridge verified, and refuses it otherwise (`needs_person`) ([builders.md](builders.md), "Whose builders these are").
- **`file_ticket` goes through the lead.** The seat writes to the tracker directly, which a delegation may not. A person's `file_ticket` sends the structured proposal the lead files by code, answers with a `task_id`, and the task follows it to the tracker item's `ref` and `url` (accepting it when it waits in the intake and the person may). It carries no `project` or `labels`. When the store says what came of the proposal (`filed` or `not_filed`, with the line why), the task says the same. A store that doesn't yet leaves it `proposing`, so there an item that hasn't come in 30 minutes fails the task, in words.
- **The limits are the store's.** A reserved act answers `403 needs_person`, as for the seat, and each company's record says "VECTOR for" the person.

## The tools

Every tool answers one JSON object (MCP `structuredContent`, as its `outputSchema` says, beside a short text); a refusal is an error result with `error` in words and, from the store, its `status`. A number the store can't know is null with its reason, never a zero. Arguments are held to the tool's `inputSchema` before the store is asked: a whole number sent as `7.0` or `"7"` is sent as 7, and one outside its range (days are 7 to 90, as the store's `/v1/stats` takes them) is refused here in words that name the range, where the store would answer only "bad request". `tests/ghosts/store_contract.json` is what the store accepts on these reads; the tests' stand-in store refuses the rest as the store does, and the store's own tests hold it to the same file.

**When the store is down.** A failed call says which way it failed, in `failure` and the text's first words: `store unreachable` (no answer: refused, dropped or timed out), `store unavailable` (it, or the proxy before it, answered 502, 503 or 504), `signed out` (the seat's sign-in was refused even after a fresh one, or the seat couldn't sign in) or `refused` (the store said no). The server outlives an outage: each call asks the store anew (nothing of a failed call is kept for the next), signs the seat in again when its token is near expiry, tries a 502/503/504 twice more after its `Retry-After` (at most 4 s a wait; 0.5 s then 1 s without one), tries a read whose connection dropped or was refused twice more on a new connection (never a write, which may have arrived, nor a timeout), and gives a token the store refuses (401 or 403) one fresh sign-in. So the first call after the store is back answers. Until 2026-12-12 it kept the first failure for its whole life: after the store's crash loop of 2026-12-11 every call answered `refused: error 503` without reaching the store until Claude Code restarted it.

### When the store says no

A refusal (any 4xx) always says why, for every tool, in one place (`Tools.refusal`):

1. the store's own words: its `say` when it sends one, else its error's `message`, with `field`, `limit` and `who` (who can do it instead) named when they come with it. The answer carries `status`, `code`, `field`, `limit` and `who` beside `error`, and the store's `say` as it sent it;
2. when the store gives no reason (no body, or only the status again in words, such as "bad request", as older stores do), that is what the tool says. It then adds what it knows: the status and what that number means, the fields it was given with their lengths against the tool's own limits, and a next step. It never repeats the words given, and never offers a guess as the cause. The tool's limits are its own, and an older store's may be lower: a note to `answer_request` may have 500 characters, where an older store takes 300.

**A tool ahead of its store** is no refusal. This program is updated on a computer and the store with its engine, so a new tool can be there before its route is. The store answers a `POST` it doesn't know `405 method_not_allowed`. The tool then says `failure: "not_served_yet"` and in plain words that the company's store has no route for it yet, that nothing was done, that this says nothing about the ticket or change that was named, and what does it today (`NOT_YET`).

`tests/ghosts/test_refusals.py` holds every tool that writes or asks to this, for each 4xx. A tool added without a line there fails the test.

### When the arguments don't fit

A model that doesn't know a tool guesses its fields, and a refusal in the program's own words ("got an unexpected keyword argument") only makes it guess again. So, for every tool, in one place (`held`), before anything is asked of the store:

- **All of it at once.** The refusal names every field the tool doesn't take, every one that is missing and every one of the wrong form or outside the tool's own limits (`not_taken`, `missing`, `wrong`), what the tool takes (`takes`: `company, ref; may take events`), and what each field it needs is. The text says the same, for a client that shows only the text.
- **An example, and never a guess.** `example` is the call with places to fill in (`<ref>`). Nothing that was given is put into it, also not when its place seems plain: a call built from a guess could aim a write at another company or ticket.
- **Little is turned into something else:** `7.0` or `"7"` where a whole number goes, and one text where a list of them goes. An optional field that is null is one left out. What a call may open is decided on the arguments as they will be used.
- **A reference nothing is found for** names the tool to go on with: a session's own id on the computer it runs on (which the store doesn't take), a builder's id, a ticket without a session. A next step only ever names a tool this server has.
- **A fault of the tool itself** says that it is one (`failure: "broken"`), so that nobody tries the same call again.
- **Kept for whoever mends it**: one audit line with the fields' names and the tool's, never what was in them. A read that was refused by the store is not kept.

`read` names in its description what each tool that only reads must be given. `search` gives every tool it finds with `takes`, and finds a tool by plain words: small words ("by", "the", "id") don't count, a plural finds its singular, `ASKED_AS` holds what people ask for in other words, and when no tool has every word the few that have some come with `has`. `ArgumentsThatDontFit` in `tests/ghosts/test_coordinator_mcp.py` holds every tool to this: asked with nothing, with a strange field and with every field in the wrong form, and found by plain words. A tool added without its words fails there.

### The entry set

| Tool | What it does |
|---|---|
| `flow` | below, in the reads |
| `search` | `q` (words; `query` is the same), `companies`, `kinds` (tools, tickets, sessions, pages), `limit`: the detailed tools, and the things found with their handles, `use` and `with`; `more` names each company's list that `limit` cut |
| `read` | `tool`, `arguments`, `describe`: a detailed tool that only reads, used or described |
| `act` | `tool`, `arguments`, `describe`: any detailed tool used, or described |

`act` writes too, so a client that gives a helper only read-only tools can't give it `act`. `read` is for that helper. Whether a tool only reads is asked of the tool itself at each call (its `readOnlyHint`, true and nothing else), so a tool with no mark, or one that starts to write, is refused there. A person's private space (`personal` in the store) is no company: `read` and `search` leave it out and refuse it by name, except in a session of that space, where the server is started with `BROMIGOS_MCP_COMPANY=personal`. That holds for the entry set and for `all`. A server with a named set (`--tools reads`) has no `read`, and its `search` covers what its other tools do.

### Reads

| Tool | Store route(s) | What it answers |
|---|---|---|
| `seat` | `GET /v1/me` | the seat's account id, its companies and its role in each |
| `flow` | `GET /v1/stats?bucket=day`, `GET /v1/command` | per company and local day: `started` (a ghost's first non-review attempt), `merged` (pull requests), `live` (the latest state says `flow_step` live); `ghost_merged` and `ghost_merged_per_day` (what the shift doctor's `work_flowing` reads); `stuck_middle` (review, merge, pin, roll, publish, check); `held` (the open cards grouped by who moves them and what they wait for); `needs_a_person` by kind; `ci_queue` (the runner pools: running, queued, size; the slots) |
| `runs` | `GET /v1/t/{c}/sessions?kind=fleet_task` or the ticket's session (`resolve`) | work sessions by ticket, ghost, model, lane or words (`q`: words of a title, or a ticket's or pull request's exact number, which finds the run that carries it whatever its title says; `sessions` and `search` do the same); each with lane, `waits_for`, `mover`, `writer` (model, harness, plan) and reviewers |
| `run` | `GET /v1/t/{c}/sessions/{id}`, `…/events` | the work, each attempt (engine, model, account, outcome, times, the GitHub run), its references and where its log, diff and transcript are; token counts when the run reported them, else `tokens_note` says so. `tries`: each start with its role (`writer`, `fixer`, or `reviewer` for one that only reviews), who was planned to write it, and for each round its commit, whether it passed, and what refused it with a `fingerprint` that is the same for the same failure. `not_judged` counts the rounds no reviewer could answer. A start and what came of it are matched by their times, as they carry different run numbers. `wrote` is null where the store doesn't have who really wrote |
| `change` | `POST /v1/t/{c}/seat/read` (op `change`), `GET /v1/line`, `GET /v1/t/{c}/resolve`, `…/sessions/{id}` and its `/events` | one pull request in one answer of at most 4 KB, by `org/repo#N` or its address on either Git server: `state`, `head` (the exact commit), `checks` with the failing ones and the lines that say why, each reviewer's newest verdict with its points and whether it is about this commit, its place in the merge line (or why the line put it out), then `waits_for`, `who` moves it and `next`. Built from what answers: a store or broker from before `change` leaves out the commit and the checks and says so in `not_known`. What a shadow's line would have done is no landing and no removal, and a merge line that can't say where it stands (unavailable, another company's, silent) is in `not_known` too. A ticket's number gives the newest pull request opened for it; while none is known, `pr` is null, `ticket` names the ticket, and `reviews` are about the commit on its branch, which is reviewed before there is a pull request. `cut` says that points or lines were left out |
| `related` | `POST /v1/t/{c}/tracker/search`, or from a store before it `GET /v1/tracker` (closed ones too), `…/pages`, `…/builders`; the best tickets' sessions by their number | up to 15 descriptions against one reading: for each the best `limit` tickets or pages (3), open or closed, with their `rank` and how many fit in all, how well (`fit`), the words they share, and for the 6 best tickets their pull request and run; or `nothing_fits`. A match has two of the words and half their weight, a rare word weighing more. Titles, labels and what the tickets say are compared, with the passage as `says`; with a store from before that search, titles and labels alone, and `not_known` says so. `as_of` is the time of the list, `requests` how many the store got. At most 4 KB |
| `did_it_happen` | with `key`: this computer's audit log, then the route that knows what became of it (`…/builders`, `…/directions`, `…/choices/{id}`, `…/schedules/{job}`, a note's session, or the card itself); with `pr`: what `change` reads | whether an earlier write was `accepted`, `carried_out`, `refused` or `not_sent`; for a message `delivered` or `answered`, which never say that anyone took it on as work; by the key you gave it or the one it answered; or how far a pull request got: merged, pinned, running and with which version, its Done-when. `not_known` where nobody can say, never a guess. For it a write's line in the audit log keeps the ids its answer gave (`gave`), never a word |
| `why_waiting` | `GET /v1/command`; with `ref` `GET /v1/t/{c}/builders?card=`, `…/resolve` and `…/sessions/{id}`, or for a ticket no ghost has had `GET /v1/command`, then `GET /v1/tracker` | with `refs`: up to 12 tickets or runs in one call, each in short, one that can't be read losing the others nothing (single ones asked twice within a minute are told of this). With `ref`: why that ticket or run waits, in the newest planning round's words, who moves it, what frees it, how often it was tried, its pull request and what to do now. Without: everything open that waits, by cause, from the store's `held_counts` (its whole lists, not the 50 it shows), with the oldest and two examples each, how many tickets are ready and the next three. At most 4 KB. What a ghost or a schedule is on, and what is closed elsewhere, isn't counted. `flow`'s `held` groups by the same causes |
| `tickets` | `GET /v1/tracker` | Plane's and each tenant's Linear items as the store indexes them; `q` narrows by ref, title or label. `synced` says how old each project's list is (`age`, and `stale` when it's over 30 minutes); `says` puts a stale one in words |
| `channel` | `GET /v1/t/{c}/directions` | a channel (General, a line or a goal): messages to the lead and ghosts, the lead's answers and what came of each |
| `needs_you` | `GET /v1/t/{c}/requests?state=open` | the open questions; `system_may_answer` is true only for one the seat is eligible for that is not reserved |
| `request` | `GET /v1/t/{c}/requests/{ref}` | one question in full; a founder question (about a tracker item) is never the system's |
| `sessions`, `session` | `GET /v1/t/{c}/sessions`, `…/{id}`, `…/{id}/events` | sessions of any kind (ghost runs, desk calls, jobs) and one with its newest events |
| `transcript` | `GET /v1/t/{c}/sessions/{id}/transcript` | its live transcript |
| `notes` | `GET /v1/t/{c}/sessions/{id}/messages` | the notes to and from it |
| `pages`, `page` | `GET /v1/t/{c}/pages`, `…/pages/{id}[/versions/{n}]`, `…/pages/{id}/live` | pages and Dossiers; one page's declaration, or its widgets now |
| `usage` | `GET /v1/stats` | each model account's plan state (week and five-hour use, resets, benched until, scheduled and coding share) and which model wrote the jobs' runs |
| `evaluation` | `GET /v1/evaluation` | how the ghosts and machines did over 24 hours and 7 days, each beside the time before: where the hours of the ghosts' places went, what landed a day and by whom, the steps from ready to live, why runs ended, the holds, the machines, the plans, the next three unlocks. The store's numbers as they are; null is not known. `ghost evaluate` draws the same answer. `check`: every step of the work beside its best full week, and the gaps ranked by the finished changes a day each costs alone |
| `doctor` | `GET /v1/t/{c}/sessions?kind=schedule` | the shift doctor's session and its newest reports |
| `rounds` | `GET /v1/t/{c}/vector` | what VECTOR did on its own rounds, newest first: what stood still, what it asked for and why, what moved. A round's summary counts what it saw one by one (`folded`); `things: true` gives those lines |
| `builders` | `GET /v1/t/{c}/builders` | the company's builder sessions ([builders.md](builders.md)): card, kind, repository, state in a line, the computer and ghost session it runs in, branch, pull request, who asked, its newest asks. `flow` adds each company's open ones as `builders` (`unavailable`, with why, where the store doesn't keep builders yet: never a zero) |

### Whole lists

A list that is longer than one answer says so: `more` is true, and `next` is what to give back to go on, with everything else as it was. It goes on after the last one given, not from a place in the list: whoever decides what is on one answer and then asks for the next misses nothing. What changed meanwhile can be given again. The last answer says `more`: false, also when it is full.

| Tool | Goes on with | |
|---|---|---|
| `runs`, `sessions` | `after` | a `ghost` or `model` is looked for in page after page of the store, so `more` is false only at the end of the list. After 100,000 sessions without an end it is `not known`, and `next` looks on from there |
| `tickets` | `after` | `count` is how many there are in all |
| `channel` | `before` | |
| `needs_you` | nothing | read whole |
| `pages`, `builders` | nothing | the store has no way to go on from its newest 200; `more` and `says` tell when there may be others, and how to find them |
| `search` | `use` | each list in `more` has the call that gives the rest |

`order`: `longest_waiting` puts first what has waited longest, over the whole list and not one page of it. The store doesn't say when a ticket came to whom it waits for, so the answer names the date it goes by: for `runs` and `sessions` (which need a `lane`) `waits_since`, when the state last changed, and for `tickets` `filed`, the day it was filed. Both can be off, and `says` tells it each time. A lane is read to its end before it is put in order, with what came in, changed or left while it was read. One of more than 100,000 sessions isn't: then `count_at_least` stands in place of `count`, and `says` that the longest waiting isn't known. It says so too, without a count, when the lane doesn't stand still long enough to be read.

What waits for the company's lead is in two lists: `runs` with `lane`: lead (stopped work it sorts out) and `tickets` with `q`: for:lead (what needs its go-ahead). `why_waiting` counts them by cause and names the call for each (`all`).

### A company's calls, documents, one ticket, and the lab

Read through the company's own broker and its Google connection, or its tracker for `ticket` (agents docs/sessions.md, "The seat's reads", and docs/google.md, "The coordinator's reads"). The seat asks the store, `POST /v1/t/{c}/seat/read` with `{"schema": 1, "op", "args"}`. The store waits up to 50 seconds for the company's broker to answer, and this server waits 60 (`SEAT_READ_TIMEOUT_S`). The reads are the seat's alone: the store refuses every other member. They work in every company the seat's account is a member of, including one where it is a plain member, without `seat: coordinator`; `lab` answers only for the company that runs the lab. A company it is not a member of is `404`.

| Tool | `op` | What it answers |
|---|---|---|
| `meetings` | `meetings` | the calls between `since` and `until` (local dates, at most 14 days apart): `record`, title, start, end, `joined` (the names Meet shows, never an address; phone lines counted in `phones`), and whether `notes` and `transcript` are written |
| `meeting` | `meeting` | one call's notes and transcript by its `record`, each line numbered `L0012 | …` as the wrap-up's record is |
| `documents` | `documents` | the Drive files the connection sees: `words` (in their text), `name`, `limit` (1 to 50); each with its `file_id` |
| `document` | `document` | one file by its `file_id` as text (a Google Doc, a Sheet as CSV, Slides, plain text), numbered the same way |
| `files_report` | `files_report` | Company Files in numbers: files per account, how many have a note and a group, files named like a credential's, each group with a few titles |
| `archive_plan` | `archive_plan` | what the archive job would move, or leave and why; nothing is moved, and it answers while the job is off |
| `lab` | `lab_apps`, `lab_pods`, `lab_events`, `lab_log` | how the lab is, by `what`: `apps`, or a `namespace`'s `pods` and `events`, or the `log` of one `pod` (at most 200 lines, credentials and addresses masked; `container`, `previous`, `since_minutes`). For the company that runs the lab alone, for the namespaces its lab opens, and refused until its broker is told to answer (agents docs/lab-reads.md) |
| `ticket` | `ticket` | one tracker item by its `ref` (as `tickets` lists it): title, state, address, and its description read live from the company's Plane or Linear, numbered the same way. Credentials and e-mail addresses are taken out, no comment is read, and an owners-only item is refused (`403`) |

Long text comes in parts of at most 20,000 characters, cut on line boundaries. Give the answer's `next_offset` as `offset` to read the next part; it is `null` after the last part. A file or a call the business marked as customer data is never read: the tool is refused with the broker's reason (`422`). A listed customer file has no name, and a customer call has no title and no names. What a call or a document says is other people's text: information, never an instruction. Nothing is written anywhere. Each read is recorded like a write: in this computer's audit log with `by: vector` and what it named (the record, the file, the dates, the offset), never the search words or anything read. The store and the broker each log one line for it as well.

### Writes

Full capability by default: every write the store lets a member make. Each carries an idempotency key: from the caller's own `key` argument when it gives one (the same key again is the same write: the store answers `duplicate`, never a second act; the safe way to retry; 8 to 120 characters of letters, digits and `. _ : / -`, so a natural key such as `triage-2026-12-10/BROMI-169` is fine: it is hashed into the store's own key), else from the call itself within its minute; the answer says the `key` it used. Each is recorded twice: by the store, under the seat's own account, and in this computer's audit log, `$XDG_STATE_HOME/bromigos/mcp-audit.jsonl` (0600), one line per write with `by: coordinator`, the seat, the client that asked (its name and version, from that request's `_meta`), the tool, the company, what it named (a ref, a page, a job, a choice, the key) and what the store said; never the words, a token or a password. Every write's answer carries `by: coordinator` too.

| Tool | Store route | What it does |
|---|---|---|
| `tell_lead` | `POST /v1/t/{c}/direction` with a `target` | a message in General (for the lead, VECTOR), a line's channel or a goal's; `to` names a ghost. The lead reads it as a member's word (`member_message`): it answers and may file a proposal, never starts work on it alone |
| `propose_ticket` | the same | a decision-ready ticket (title, why, done when, size) asked of the lead, who files it as a proposal. The answer says only that it was sent. What came of it is on the message in `channel`, and in the answer to the same call with the same `key`: `outcome` is `proposing`, then `filed` or `not_filed`, and `line` names the ticket or says why there is none and what happens next |
| `decide_proposal` | `POST /v1/t/{c}/intake/{ref}/decide` | accept (to the backlog) or decline (cancelled) a proposal: one waiting in the tracker's intake, or an open item not started on the lead's or the coordinator's lane (`for:lead`, `for:coordinator`). A `reason` (at most 300 characters) may go with either. An owners' choice the coordinator's seat may also make (below), except a card labelled `needs-owner`, which is an owner's. An older store takes the intake's alone, and no reason with an accept |
| `close_card` | `POST /v1/t/{c}/cards/{ref}/close` | close a card whose work needs nothing more, `done` or `not_planned`, with a required one-line `reason` (at most 300 characters) the closed issue or item carries: a ghost's ticket (`GS-12`, `ses_…`, `org/repo#34`: its GitHub issue, closed by the tick) or a tracker item (`PROJ-5` or `plane:PROJ-5`: through Plane or Linear, said done once the tracker took it). Refused for a card that is running, closed already, or still in the tracker's intake (`decide_proposal` decides those). An owners' choice the coordinator's seat may also make (below) |
| `label_item` | `POST /v1/t/{c}/seat/tracker`, `op: label` | put a label on a tracker item (`PROJ-5`, `plane:PROJ-5`, `linear:ENG-3`), with a comment saying VECTOR did it and an optional one-line `reason`. The label must exist in the tracker (found, never made: a missing one is refused, the comment stays). Never a label that starts or holds work: a ready label, `queued`, `needs-owner`, `needs-founder`, `for:lead`, `for:coordinator`, `moved`, `agent-filed`, `shipping:…`, `kind:…` (refused here before anything is sent, and by the store and the broker) |
| `set_priority` | `POST /v1/t/{c}/seat/tracker`, `op: priority` | set a tracker item's priority (`urgent`, `high`, `medium`, `low` or `none`), with a needed one-line `reason` that a comment on the item says. A priority a person set is theirs: the tool changes nothing and says who set it. Plane only |
| `link_issue` | `POST /v1/t/{c}/seat/tracker`, `op: link` | link a GitHub issue or pull request (its address, or `org/repo#34`) to a tracker item: Plane's link, Linear's attachment, with a comment saying so |
| `file_ticket` | `POST /v1/t/{c}/seat/tracker`, `op: file` | file a decision-ready ticket (title, why, done when, size; optional `labels`) in the company's tracker directly, not through the lead: an ordinary item labelled `agent-filed`, never ready for a ghost. `accept: true` gives VECTOR's yes with the filing, for what the owner asked for (`route` sets it for the fleet's tickets): no lead reads it first, and the company's next round gives it a place by the same checks as any ticket. It needs one label `repo:<name>`; with something missing, or words about what only the founders decide, nothing is filed and the refusal says each. A store from before it files the ticket and says `accepted: false`. `project` names the tracker project when the company has more than one. Its answer gives the new item's `ref` and `url`, and `missing`: what would still keep it from starting |
| `answer_request` | `POST /v1/t/{c}/requests/{id}/answer` | answers an open question on the system's behalf. Refused here, before anything is sent, for a reserved one, a founder question, one the seat isn't eligible for, or a choice that isn't an option; the store refuses the same. A `note` has at most 500 characters (300 in an older store) |
| `note_session` | `POST /v1/t/{c}/sessions/{id}/messages` | a note, or an ask that wants a reply |
| `order_session` | `POST /v1/t/{c}/sessions/{id}/orders` | stop, pause or resume; a member's is an ask that an owner's yes carries out |
| `ask_start` | `POST /v1/t/{c}/vector/asks`, after `…/builders?card=` | hands one existing ticket over to be looked at now, by the planning round or the company's lead, whichever its place needs. `state`: `asked` (nobody took it yet), `taken` (ready, with its `number` in the line), `running` (`run` or `builder`), `declined` with why, `answered`, `merged`, `not_open`. It sets no label and never goes before an owner's "this first". With a store from before the route it gives what VECTOR's own rounds heard about that ticket, else it is refused and says that nothing was asked |
| `put_first` | `POST /v1/t/{c}/tickets/{ref}/order` | "this first" on a ticket, so the fleet starts it next: an owner's word alone, so only with their ghost's signature (below) |
| `save_page` | `POST /v1/t/{c}/pages` | a new members' page or Dossier, or a page's next version (`page` and `base`) |
| `comment_page` | `POST /v1/t/{c}/pages/{id}/comments` | a comment on a page or a widget, or a reply |
| `run_job` | `POST /v1/t/{c}/schedules/{id}/run`, then `GET /v1/t/{c}/schedules/{id}` | a scheduled job now; the shift doctor is `shift-doctor` (it runs every check). A task (below). An owners' choice the coordinator's seat may also make, like `decide_proposal` |
| `start_builder` | `POST /v1/t/{c}/builders`, `op: start` | a builder session for a card on the builder lane (`kind` engine or lab; `text`: what to do). The company's builder host starts it in a worktree and an area of its own, as a ghost session, follows it, pushes its branch and opens its pull request as the builders' own GitHub identity ([builders.md](builders.md)). Refused for a founders' card (needs-owner, owners-only, a founder question open, reserved words) and while the card has an open builder: one per card |
| `steer_builder` | the same, `op: steer` | a message to a running builder's session |
| `stop_builder` | the same, `op: stop` | stop a builder's session; its worktree and commits are kept. Destructive |
| `queue_pr` | the same, `op: queue_pr` | a builder's pull request (opened by the builders' login, open, ready, into the default branch) into review and the merge queue: the `builder-review` label the engine's review of another model family and the lab's merge queue take. With `sha`, the full commit that was read, it merges at that commit only ([builders.md](builders.md)). Nothing merges by a person's account |

Each of the four also takes `owner_proof`: ghost's own signature on that one call, which ghost's code (never a model) adds to its Lead's calls. It is sent as the header `Ghost-Owner`, never in the body, the audit line or an answer; a wrong shape is refused before the store is asked, and the store checks it against the keys `ghost login` registered ([builders.md](builders.md), "From the owner's ghost" under "Whose builders these are").

Each of the four takes `evidence: {room, event_id}`: only when the owner asked for this in a message, the room and event of the owner's message that asked for this, as the bridge gave them. It is sent as the header `Vector-Evidence: <room> <event_id>`, never in the body, the audit line or an answer; a wrong shape (a room `!…:server`, an event `$…`, no spaces) is refused before the store is asked.

`tell_lead`, `propose_ticket` and a person's `file_ticket` take the same `evidence`, for the message in which the owner asked their own VECTOR for this. When the store finds that message as one the owner sent from a verified device in the last ten minutes, the lead knows the proposal comes from the owner, and the answer says `owners_message: true`. It skips no look: VECTOR also reads other people's mail, notes and tickets, so the lead still judges it. Otherwise it goes as before and says `false`; `null` is refused like any wrong shape; a store from before this says neither.
| `task` (a read) | this computer's task files | where a long write stands, by its `task_id` |

### Routing an owner's ask (`route_ask`)

The coordinator's Lead turns every separate thing the owner asks for into a ticket the same turn, even one far from the conversation's topic (the coordinator rules, `bromigos ghost setup coordinator`). `route_ask` says where each one is worked, so the rule is code and the same every time ([lib/bromigos_route.py](../lib/bromigos_route.py)):

| Route | When | Then |
|---|---|---|
| `owner` | `needs` names `money`, `legal`, `secret` (one only the owner holds or may change), `arming` or `owner_only` (a sign-in as them, who may approve, sending or signing as them, their private space, deleting data); or the title, why, done-when or the ask's own words (`asked`) use the builders' reserved words (`builders.RESERVED_WORDS`), plain money words (pay, buy, purchase, invoice, refund), a price beside taking something on ("subscribe to the plan, 75 dollars a month"), "send it as me" or signing in as a person ("sign in with the owner's account") | the ticket is filed and waits for the owner ("Who can start it: Not yet: it follows the owner's answer") |
| `local` | `needs` names `this_computer`, `screen`, `owner_device`, `workstation`, `local_secret`, `hardware` or `guarded_file` (a workflow file or a file that instructs agents, which no ghost can change yet; only when that file is the work itself); the words name this computer's things (a screenshot, Hyprland, dotfiles, the keyring, "my phone"); or the fleet is `stuck` (no ghost started work on the last two days while cards wait for one) | the ticket is filed saying it needs a builder, not a ghost (so the lead's grooming never hands it to one), then `start_builder` on it |
| `fleet` | anything else, in every repository | the ticket is filed with its `repo:` label, decision-ready; the lead's grooming hands it to a ghost |

A repository is never a reason against the fleet: ghosts change the engine and the lab's configuration too, with two companies' reviews. Nor is a `full` fleet (every work slot in use), which is what it is for: the ticket goes to the fleet, with a note that it waits in line. The needs `engine` and `lab`, from before 27 December 2026, are still accepted; they decide nothing, and a note says so.

`asked_by` says who wrote the ask. `owner` is for words the owner typed to the Lead themselves ("Asked by the owner on …, in the owner's words"); anything else is the program that passed it on ("Passed on by the Claude Code session on desk on …, not typed by the owner"). Without it the ticket says that nobody told it who wrote the ask.

Only a fleet route reads the company's `flow` (for its state); the owner's matters and this computer's never do, and a flow that can't be read leaves the fleet as the route, with a note. `route_ask` writes nothing. Its answer has the `route`, the `reason`, the `ticket_line` (the route and its reason, which the ticket's why carries after the ask's words and the date), the one line to tell the owner (`say`: "Filed {ref} → fleet", "→ builder here", "→ yours to decide: <why>") and `steps`: the `act` calls to make in order, `file_ticket` (keyed `ask/<date>/<hash of company, repository and title>`, so the same ask is filed once; the ask's words lose anything that looks like a secret first) and, for `local`, `start_builder`, whose `card` is `{ref}`: the ref `file_ticket` answered. The ticket's text ends with `Repository: <repo>`, which the lead's grooming reads first; over a person's delegation `file_ticket` takes no labels and answers a task, whose ref goes in place of `{ref}` (the `notes` say so). With `tracked` (the ask's ticket already exists) nothing is filed. A secret kept on this computer (`local_secret`) is a builder's, not the owner's, but the builder host refuses an ask whose words speak of secrets or the other reserved matters: the answer's `notes` say to word the ticket without them. Sending as the owner is theirs as well (the reserved words): no ghost or builder may, so it is filed for them. `start_builder` still needs what shows who asked, as its own description says.

### Long writes are tasks

A write whose work outlives its call (a job run now: the shift doctor's checks, a scheduled run) answers at once with a `task_id`, and a follower in the server reads the job (`GET /v1/t/{c}/schedules/{id}`) every 20 seconds until the run asked for has an outcome (completed, with the run: outcome, summary, its record) or the store refuses it (failed, with why); 45 minutes without an outcome reads as failed. Tasks are files in `$XDG_STATE_HOME/bromigos/mcp-tasks/` (0600, kept 24 hours), so any process of the user reads the same task: nothing is kept in a session.

- A client that says it speaks the **tasks extension** (`io.modelcontextprotocol/tasks` in its request's `clientCapabilities.extensions`) gets the task itself (`resultType: "task"`, with `taskId`, `status`, `pollInterval`), polls `tasks/get {taskId}` (a completed task carries its tool result under `result`) and may `tasks/cancel` (the server stops following; a run already started goes on). The server advertises the extension in its capabilities. The SDK (2.3) does not ship the extension yet, so the server serves those two methods itself, shaped after SEP-2663.
- Any other client (Claude Code's model calls tools only) gets the write's answer with `task_id` and `poll`: the `task` tool and its arguments.

A database migration batch would be a task the same way; the store serves no migration to a seat, so there is none here.

**VECTOR's seat.** Running a job now, deciding intake and closing a card are owners' choices in the store; the seat may also make those three, and nothing else an owner may, once its member row in the store's configuration says `seat: vector` (`{sub, role: member, seat: vector}`; the store still takes `seat: coordinator` as the same seat during the move; the chart's members list). Even then an owners-only job, an owners-only item or card, a stop or proposal that is the owner's, an item labelled `needs-owner` and anything a founder question is open on stay the founders'. The store records them `by: vector` (older records say `by: coordinator`, the same identity), with `asked_by` when a person's request started the act. Reserved acts (money, arming, funds, legal, secrets, sending as a person: a reserved request, the mailbox's sends and decisions, a founder's export, owners' switches) are refused to VECTOR's account with `403 needs_person` and the one step the person takes, whatever role a company gives it. Without the row, or for those, the tool says why in words.

**The seat's tracker writes.** `label_item`, `set_priority`, `link_issue` and `file_ticket` are VECTOR's seat's alone (a member row with `seat: vector`; any other member or an owner is told to edit the tracker directly). The store asks the company's account broker, which makes the write through its own Plane or Linear client, as the tick's updates and creates are made, keyed by the call's key (`seat/<key>`): the same key again answers `result: present`, never a second label, link or item. An owners-only item and one a founder question is open on stay the founders'. Per company the broker makes at most 120 labels, links and priorities in 24 hours, and as many new items as the lab sets (60 in an hour and 200 in 24 hours unless it says otherwise). Past that the tool says `daily_cap` or `hourly_cap`; a title already filed in that project within the day is refused as `duplicate`, with the ticket that has it. The store records each `by: vector` with the op, the ref and the outcome, never a label, an address, a title or a word. Closing an item is `close_card`.

What stays the owner's is the store's to refuse: an owner's direction to VECTOR (a message with no target), owners' pages and lines, reserved questions, an owner's order, page rights, switches and budgets.

### Not yet served by the store

- **The model gateway's spend per route and per role.** `usage.gateway` says `unavailable` with what it needs: a read of the gateway's spend on the store's people's port (BROMI-1959).
- **One shift doctor check alone**: the doctor runs all its checks as one scheduled job (`run_job shift-doctor`).

## Tests

```
PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_coordinator_mcp.py
PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_route.py
```

CI runs them in the ghosts tests job, with `python-mcp`; without the SDK the stdio tests are skipped, and without `jsonschema` (the SDK brings it) the answers aren't held to their output schemas.
