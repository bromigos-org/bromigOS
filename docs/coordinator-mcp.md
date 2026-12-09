# The coordinator's MCP server (`bromigos mcp`)

The coordinator is the Claude Code session that runs the build on the owner's workstation: it reads how work flows, reviews and merges, briefs builders and answers what the system can answer. Until this server it did all of that through `gh`, `kubectl` reads, shell scripts and GitHub issues, with no direct line to the lead, VECTOR, the runs, the session store or the trackers. `bromigos mcp` is that line: an MCP server on stdio whose tools read (and, with the write tools, act on) the lab's session store as a seat of its own.

| File | What |
|---|---|
| `bin/bromigos-mcp` | the program: `serve` (stdio, the default), `check`, `tools`, `install` |
| `lib/bromigos_mcp.py` | the tools, apart from MCP (`Tools.call(name, arguments)`), each one or two calls to the store |
| `lib/bromigos_seat.py` | the seat's own sign-in |
| `tests/ghosts/test_coordinator_mcp.py`, `tests/ghosts/fake_seat.py` | every tool against a stand-in store, the sign-in against a stand-in sign-in system, the install, and the program over stdio in both protocol eras |

## Who it is: a seat, never the owner

The server signs in as a **seat**: a service identity of the platform, defined in the platform repository (`identity/kratos/service-identities/<name>.json`) like the lab's sandbox tester and desk check. The coordinator's is `coordinator`. It is a **member** (never an owner) of each company it coordinates, in the session store's members list. So the store itself bounds it: an owners' page, an owners' line, an owner's direction to VECTOR, a reserved question and an owner's order are refused to it there, whatever the client asks.

- **Its sign-in identifier and where its password is** come from that definition (`traits.email`, `password_in_vault`), read from your checkout of the platform repository: `$BROMIGOS_PLATFORM_REPO`, else `repos.platform` in your private overlay.
- **The password** is read with the `vault` command, with the Vault token the process has. The coordinator's session runs with the builders' narrow token (its `VAULT_CONFIG_PATH` names the builders' token helper), and the builders' Vault policy reads the seat's entry. The password is held in memory for one sign-in, never printed, logged or written.
- **The sign-in** is the BRODEC phone's authorization-code flow with PKCE, through the account site's own password login, as the lab's checks sign in; scopes `openid offline_access lab:read ghosts:answer ghosts:send`. The token stays in the process's memory, is refreshed with its refresh token, and the seat signs in again when that fails.
- **Never the owner's**: the server never reads `bromigos login`'s keyring, `BROMIGOS_TOKEN` or a root Vault token, and nothing falls back to one (`SeatSignIn.test_through_the_store`).
- `BROMIGOS_SEAT_TOKEN`, when set, is a token used alone (the tests' stand-in): never refreshed, nothing read from Vault.

### Making the seat (the owner, once)

The definition is a platform pull request; the Vault policy line is a lab pull request (the builders' reads). Then one command, with the owner's own Vault login and gcloud sign-in:

```
bromigos lab identity add coordinator --apply
```

It puts a random password in Vault where the definition says, seeds the identity (printing its account id), and runs the lab's Vault play with the definition's tag (`builders`), so the builders' token can read the password. The account id it prints goes into the session store's members list for each company, as `member` (a lab pull request). `bromigos mcp check` then signs in and lists the companies and roles.

## Install

```
bromigos mcp install --project DIR
```

adds the server to `DIR/.mcp.json` (Claude Code's project servers) and turns it on in `DIR/.claude/settings.local.json` (`enabledMcpjsonServers`), keeping every other entry. The server entry carries `BROMIGOS_PLATFORM_REPO` and `VAULT_CONFIG_PATH` from the environment it was installed from, so the coordinator's session starts it with the same Vault token helper. `DIR` is the directory the coordinator's Claude Code session starts in. Running it again changes nothing.

## The tools

Every tool answers one JSON object (MCP `structuredContent`, and the same as its text); a refusal is an error result with `error` in words and, from the store, its `status`. A number the store can't know is null with its reason, never a zero.

### Reads

| Tool | Store route(s) | What it answers |
|---|---|---|
| `seat` | `GET /v1/me` | the seat's account id, its companies and its role in each |
| `flow` | `GET /v1/stats?bucket=day`, `GET /v1/command` | per company and local day: `started` (a ghost's first non-review attempt), `merged` (pull requests), `live` (the latest state says `flow_step` live); `ghost_merged` and `ghost_merged_per_day` (what the shift doctor's `work_flowing` reads); `stuck_middle` (review, merge, pin, roll, publish, check); `held` (the open cards grouped by who moves them and what they wait for); `needs_a_person` by kind; `ci_queue` (the runner pools: running, queued, size; the slots) |
| `runs` | `GET /v1/t/{c}/sessions?kind=fleet_task` or the ticket's session (`resolve`) | work sessions by ticket, ghost, model, lane or words; each with lane, `waits_for`, `mover`, `writer` (model, harness, plan) and reviewers |
| `run` | `GET /v1/t/{c}/sessions/{id}` | the work, each attempt (engine, model, account, outcome, times, the GitHub run), its references and where its log, diff and transcript are; token counts when the run reported them, else `tokens_note` says so |
| `tickets` | `GET /v1/tracker` | Plane's and each tenant's Linear items as the store indexes them; `q` narrows by ref, title or label |
| `channel` | `GET /v1/t/{c}/directions` | a channel (General, a line or a goal): messages to the lead and ghosts, the lead's answers and what came of each |
| `needs_you` | `GET /v1/t/{c}/requests?state=open` | the open questions; `system_may_answer` is true only for one the seat is eligible for that is not reserved |
| `request` | `GET /v1/t/{c}/requests/{ref}` | one question in full; a founder question (about a tracker item) is never the system's |
| `sessions`, `session` | `GET /v1/t/{c}/sessions`, `…/{id}`, `…/{id}/events` | sessions of any kind (ghost runs, desk calls, jobs) and one with its newest events |
| `transcript` | `GET /v1/t/{c}/sessions/{id}/transcript` | its live transcript |
| `notes` | `GET /v1/t/{c}/sessions/{id}/messages` | the notes to and from it |
| `pages`, `page` | `GET /v1/t/{c}/pages`, `…/pages/{id}[/versions/{n}]`, `…/pages/{id}/live` | pages and Dossiers; one page's declaration, or its widgets now |
| `usage` | `GET /v1/stats` | each model account's plan state (week and five-hour use, resets, benched until, scheduled and coding share) and which model wrote the jobs' runs |
| `doctor` | `GET /v1/t/{c}/sessions?kind=schedule` | the shift doctor's session and its newest reports |

### Not yet served by the store

- **The model gateway's spend per route and per role.** `usage.gateway` says `unavailable` with what it needs: a read of the gateway's spend on the store's people's port.
- **Tracker writes** (create a decision-ready ticket, label, close with a reason, link a GitHub issue) go through the broker's tracker clients, which only a company's tick may call today; they need a route for a member seat.
- **Running one shift doctor check**: the doctor runs as a scheduled job; running it now is that job's run (the write tools).

## Tests

```
PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_coordinator_mcp.py
```

CI runs them in the ghosts tests job, with `python-mcp`; without the SDK the two stdio tests are skipped.
