# VECTOR's builders (`bromigos builders`)

A **builder** is a coding session that does one card's work when no ghost can: engine work in a file no ghost may change, or lab work that needs the lab's access. Until December 2026 a person's chat started each builder by hand, pushed its branch, and read and merged its pull request. Now VECTOR does both of those jobs itself:

- it **starts, steers and stops** builder sessions for cards on the builder lane (`start_builder`, `steer_builder`, `stop_builder`);
- it **queues a builder's pull request** for review and the merge queue (`queue_pr`). A reviewer of another model family approves it, and the lab's merge queue merges it on green under its own GitHub App. No person's account merges it.

The lab's lead and the shift doctor ask through the same path, so a card waiting for "a builder" starts without anyone's chat.

| File | What |
|---|---|
| `lib/bromigos_builders.py` | the builder host: config, registry, ghost's control socket, the shell runner, git and GitHub through the wrapper, the guards, the follow loop |
| `bin/bromigos-builders` | `bromigos builders host`, `list`, `start`, `steer`, `stop`, `queue-pr`, `install` |
| `lib/bromigos_mcp.py` | VECTOR's tools `builders`, `start_builder`, `steer_builder`, `stop_builder`, `queue_pr`, and `flow`'s `builders` block ([coordinator-mcp.md](coordinator-mcp.md)) |
| `packaging/bromigos-core/bromigos-builders-host.service` | the user unit, shipped off |
| `packaging/bromigos-core/restart.d/bromigos-core.toml` | what `bromigos update` restarts once bromigos-core is newer than the running host (the host's python never changes, so nothing else would see it run old code). The restart (`KillMode=process`, `TimeoutStopSec=1900`) signals the host alone, which ends after the ask it is carrying out, so a builder it started is in its registry first (a builder from before scopes, still in the host's cgroup, is left running too); each shell builder runs in a systemd user scope of its own (`bromigos-builder-<id>.scope`, `--expand-environment=no`), which the host waits for before registering it, so it runs on and the new host follows it. Every signal the host sends goes through `signal_group`: never pid 1 or less, never its own process group, only a group the builder leads and only the process it started (its start time). At start, run as `bromigos-builders-host.service` and nowhere else, it stops a launcher an older host started and never registered, known by its own command line and exit file in the host's log folder; run by hand in a terminal it touches nothing |
| `tests/ghosts/test_builders.py` | the host against a stand-in store, a stand-in ghost socket, a stand-in `gh` and a real git |

## How an ask travels

```
VECTOR (MCP, BRODEC) ─┐
the lab's lead ───────┼─▶ session store: POST /v1/t/{c}/builders {op: start|steer|stop|queue_pr}
the shift doctor ─────┘        │  (guards: VECTOR's seat or an owner; never a founders' card; one builder per card)
                               ▼
              builder host on a computer with ghost (`bromigos builders host`, as VECTOR's seat)
                 GET …/builders/asks  →  carry it out  →  POST …/asks/{id}/result
                 follow each builder  →  POST …/builders/{id}/state
```

The store keeps each builder as a session of its own, linked to its card: the card's page, the sessions list, BRODEC and `flow` all show it. One host carries every ask out, whoever asked; `bromigos builders start` and the MCP tools ask the store too.

## What the host does

**start.** It checks the card (below), keeps a clone of the card's repository under `root` (fetched as the builders' GitHub identity, through `wrapper`), and adds a worktree on the branch `builder/<card>` from the default branch. The clone's git identity is the wrapper's GitHub login, so the builder's commits are the builders' own. Then it starts the session:

- **ghost** when ghost's control socket answers (`$XDG_RUNTIME_DIR/ghost-shift/control.sock`; ghost's `docs/control-socket.md`): `session.start` with job `builder`, mode `auto` and the worktree as its folder. ghost refuses a job no model can play right now, and the ask fails in ghost's own words.
- **shell** otherwise: `ghost run --auto --agent builder --title … "<brief>"`, started in the worktree in a session of its own, with its pid, its start time and its log kept (`$XDG_STATE_HOME/bromigos/builders/<id>.log`).

The brief says what the card is, where to work and what was asked, and gives the builders' rules: commit but never push, never merge, never `git stash` or `gh pr update-branch`, secrets only from Vault with the builders' narrow token (`VAULT_CONFIG_PATH`, from `vault_config`), kubectl only to read, as the builders' read-only login (`KUBECONFIG=~/.config/bromigos/builders.kubeconfig`, never `--context default` or the default kubeconfig; it can't read a Secret, exec or write), no sudo, infrastructure through the repositories, never the owner's sign-in, never another company's repositories, GitHub at most every 2 minutes, the lab repository's chart and validate tests before a commit, and a `Needs agents#N` line on config that needs new engine code. The session runs without `DISPLAY` or `WAYLAND_DISPLAY`: nothing opens on the computer's screen.

**follow.** Every pass reads each builder: ghost's events (`state.changed`, a question or a permission waiting) or the shell job's process and exit status. When a turn ends with commits on the branch, the host pushes the branch (`builder/<card>` only, never forced) and opens the pull request into the default branch through the wrapper. The pull request names the card and the builder. More commits after a steer are pushed to the same pull request. A turn with no commit opens nothing and says so. A queued pull request that merged ends the builder (`merged`); one closed without a merge ends it too (`done`).

**When the store can't give the asks** (it is down, or doesn't have the builders routes yet: a 404 or a 503), the host asks again every pass, never trusting a remembered outage, but waits twice as long each time, from 4 seconds up to 5 minutes. It logs a failure once, and the same one again at most every 10 minutes with how many times it came. The first good answer is logged ("asks read again") and the passes are 2 seconds apart again.

**steer** sends a ghost session a message (`steer`, kind `message`). A shell job can't be steered: stop it and start again.

**stop** stops a ghost session (`steer`, kind `stop`), or ends the shell job's own process group, and only while `/proc` says it is still the process the host started. Nothing is killed by name. The worktree and its commits are kept.

**queue_pr** checks the pull request (open, not a draft, into the default branch, opened by the builders' own login) and puts the label `builder-review` on it with one comment. That label is the engine's path for a builder's pull request (agents `docs/how-it-works.md`, "Builders' pull requests"): a reviewer of another model family, then the merge queue where it serves the repository. In the lab repository the queue commit's own checks (`validate`, with every touched chart's tests) are the chart and validate gate a person's script used to run. Nothing here merges.

## Whose builders these are

A builder spends one person's models, gateway and lab. So the host carries out that person's own asks, and the system's on their behalf, and nobody else's. The store decides that first; the host decides it again by itself, before any clone, worktree, session or GitHub call, and fails closed:

- **`companies` and `owner_sub` are required.** `owner_sub` is that person's account id. There is no default and no reading of the seat's own companies: without either, the host takes no ask, says why and exits with status 2 (the user service doesn't restart it).
- **Only the companies it names.** An ask for another is refused, and a builder of a company no longer named is left alone.
- **Every ask says who it is from.** `by` is `vector`, `lead`, `doctor`, `owner` or `ghost-owner`, and `asked_by` is `{"sub": …}`, the account id of the person, which has to be `owner_sub`. Only the lead's and the doctor's asks may name nobody (`null`): those are the system's own, on the owner's behalf. VECTOR's, an owner's and the owner's ghost's always name the owner. Any other value, or a field the store left out, is refused, for every kind of ask.
- **`via` adds a fact, never a right.** An owner's ask may say `via: brodec-dm` (the owner typed it to VECTOR in BRODEC) or `via: vector-verified` (the owner's VECTOR asked for them, from a message the bridge vouched for: below). An ask `by: ghost-owner` always says `via: ghost-owner`, and no other ask may. The host keeps it in its registry and its log line, and checks `asked_by` all the same. Any other value, or `via` on an ask that isn't the owner's, is refused.
- **The tools don't speak for the owner.** `bromigos mcp` and `bromigos builders start` ask as VECTOR's seat and name nobody: running on the owner's computer doesn't mean the owner asked. The store refuses such an ask, and the tool passes its words on.
- **The owner's own message, from a verified device, does** (the owner's decision of 17 December). When the owner asks VECTOR for a builder in the owner's BRODEC DM, from a device the owner's identity cross-signed, the bridge vouches for that one message to the store and tells VECTOR its room and event id on that turn ("This message: room !…, event $…"). VECTOR passes them to the builder tool as `evidence: {room, event_id}`, and `bromigos mcp` sends them as the header `Vector-Evidence: <room> <event_id>` on the store's `POST /v1/t/{c}/builders`. The four tools (`start_builder`, `steer_builder`, `stop_builder`, `queue_pr`) are served over a person's delegation (`bromigos mcp serve --delegation`) for this. The store takes such an ask as the owner's own (`by: owner`, `via: vector-verified`) only when the delegation is the owner's, the company's `builders.delegation` isn't `never`, and it holds an unused vouch for that message, at most 10 minutes old: one message, one op. Otherwise it answers `403 needs_person`, and the tool passes its `say` on as it is ("Send it from a device you've verified"). The evidence is checked for its shape before anything is sent (a room `!…:server`, an event `$…`, printable, no spaces, at most 255 characters each), and is never kept, logged, put in the audit line or said back. The switch back is the company setting `builders.delegation: never` (the lab chart's `buildersDelegation: never`).
- **From the owner's ghost** (the owner's decision of 21 December 2026). The ghost the owner is signed in to on his own computer coordinates as he does, with no step of his. `ghost login` registers that computer's key for his account. ghost's own code, never the model, adds `owner_proof`, its signature on that one call, to its Lead's `start_builder`, `steer_builder`, `stop_builder` and `queue_pr`. `bromigos mcp` sends it as the header `Ghost-Owner` and never keeps, logs or says it back; a wrong shape is refused before the store is asked. The store takes it as the owner's ask (`by` and `via`: `ghost-owner`) only for a live key of the builders' owner, signing exactly this ask, within two minutes, once, and at most `builders.ghost_starts_per_hour` starts an hour (20 by default; 0 turns it off). It checks the key again when the host takes the ask. **What this trusts:** anything that can drive the owner's ghost session, or run as his user on that computer, can start builders in his name. He chose that so his ghost coordinates as his Claude Code coordinator does. Builders still never merge: review and the merge queue decide. The agents repository's docs/sessions.md, "From the owner's ghost", has the store's side.
- **Only the owner can change that.** `builders.toml`, `builders.env`, the registry and the state and log folders have to be the owner's or root's, and not writable by the group or others. So does every folder on the way to them, up to `/`; a sticky folder of root's, such as `/tmp`, is the one exception, as a parent. A link is fine: what counts is the folder that holds it, its owner and the real path it leads to, walked the same way, never the link's own mode. The host reads and writes through the descriptors it checked, so nothing can be swapped in between. Otherwise it doesn't run, and names the real file or folder that isn't safe.

## Guards

Beside the store's own, which come first:

- **Never a founders' card.** A card labelled `needs-owner`, `needs-founder` or `owners-only`, or whose title or ask speaks of money, arming, funds, payments, legal terms, contracts, secrets, credentials or sending as a person, gets no builder (`refused`).
- **One builder per card.** A second ask for a card with an open builder is refused with that builder's id.
- **At most `max_running`** builders at once on a computer (3).
- **No wrapper, no GitHub.** Without `wrapper` the host starts nothing and queues nothing: it reaches GitHub only as the builders' identity, never the signed-in person's.

## Setting it up

On the owner's workstation, `bromigos ghost setup coordinator` does it (step 5c): with the push wrapper, the Vault configuration, the platform checkout and the lab repository it already knows, and the owner's own account id from the Bromigos sign-in on that computer (`bromigos login`; `--owner-sub ID` otherwise), it runs `bromigos builders install` for the company. Run again with the same values, nothing changes and the running host is left alone ("kept"); with other values the host is restarted to read them. Without the wrapper, the lab repository or a sign-in it turns nothing on and says which is missing; `--no-builders` skips it. So after `bromigos update`, running the setup again is all it takes.

By hand, on any computer:

```
bromigos builders install --company COMPANY --owner-sub ACCOUNT_ID --org ORG --wrapper /path/to/run-as-builders.sh \
  --root DIR --engine-repo REPO --lab-repo REPO --vault-config FILE
```

writes `~/.config/bromigos/builders.toml` and `builders.env` (the Vault config and the platform checkout the seat's sign-in reads) and turns on `bromigos-builders-host.service`. The host signs in as VECTOR's seat exactly as `bromigos mcp` does ([coordinator-mcp.md](coordinator-mcp.md), "Who it is"). `wrapper` is any command that runs its arguments as the builders' GitHub identity (`wrapper git push …`, `wrapper gh pr create …`) and refuses rather than fall back to anyone else's.

`builders.toml`:

| Setting | Default | What |
|---|---|---|
| `org` | (required) | the GitHub organisation |
| `wrapper` | (required) | runs a command as the builders' GitHub identity |
| `root` | `~/.local/share/bromigos/builders` | the clones (`repos/`) and worktrees (`worktrees/`) |
| `repos.engine`, `repos.lab` | | the repository for a card with no `repo:<name>` label |
| `max_running` | 3 | builders at once |
| `ghost`, `job` | `ghost`, `builder` | the shell runner's command, and ghost's job a builder runs as |
| `vault_config` | | `VAULT_CONFIG_PATH` for the builders' narrow Vault token |
| `companies` | (required) | the companies to take asks for (`--company`, once for each) |
| `owner_sub` | (required) | the account id of the one person whose builders these are |
| `poll_s` | 20 | the longest wait for an ask |
| `rules` | | more lines for every brief |

The registry is `$XDG_STATE_HOME/bromigos/builders.json` (0600): each builder's card, repository, branch, worktree, runner and session, pull request and state.

## Commands

```
bromigos builders list [--all] [--card CARD]
bromigos builders start CARD [--kind engine|lab] [--text WORDS]
bromigos builders steer BUILDER WORDS
bromigos builders stop BUILDER [--why WORDS]
bromigos builders queue-pr ORG/REPO#N [--builder BUILDER]
bromigos builders host [--once]
```

`--company C` before the command picks the company.

## Tests

```
PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_builders.py
```
