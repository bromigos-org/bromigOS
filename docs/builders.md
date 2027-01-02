# VECTOR's builders (`bromigos builders`)

A **builder** is a coding session that does one card's work on your computer: work that needs the computer itself (a desktop render, your devices, its setup, keys kept there), or a change to a file no ghost can make yet (a workflow, a file that instructs agents). Everything else is the lab's ghosts', the engine and the lab's configuration included. Until December 2026 a person's chat started each builder by hand, pushed its branch, and read and merged its pull request. Now VECTOR does both of those jobs itself:

- it **starts, steers and stops** builder sessions for cards on the builder lane (`start_builder`, `steer_builder`, `stop_builder`);
- it **queues a builder's pull request** for review and the merge queue (`queue_pr`). A reviewer of another model family approves it, and the lab's merge queue merges it on green under its own GitHub App. No person's account merges it.

The lab's lead and the shift doctor ask through the same path, so a card waiting for "a builder" starts without anyone's chat.

When work stands still in the lab, the store asks for a builder itself, and for a second one when the first didn't get it going. Such an ask says `attempt: 2`, and the host starts it in ghost's `deep` lane, whose first model is another company's than the usual one's.

| File | What |
|---|---|
| `lib/bromigos_area.py` | a builder's own area: its processes, what it can reach, its limits, its `/tmp` |
| `lib/bromigos_builders.py` | the builder host: config, registry, each builder's own ghost and its control socket, git and GitHub through the wrapper, the guards, the follow loop |
| `bin/bromigos-builders` | `bromigos builders host`, `list`, `start`, `steer`, `stop`, `queue-pr`, `install` |
| `lib/bromigos_mcp.py` | VECTOR's tools `builders`, `start_builder`, `steer_builder`, `stop_builder`, `queue_pr`, and `flow`'s `builders` block ([coordinator-mcp.md](coordinator-mcp.md)) |
| `packaging/bromigos-core/bromigos-builders-host.service` | the user unit, shipped off |
| `packaging/bromigos-core/restart.d/bromigos-core.toml` | what `bromigos update` restarts once bromigos-core is newer than the running host (the host's python never changes, so nothing else would see it run old code). The restart (`KillMode=process`, `TimeoutStopSec=1900`) signals the host alone, which ends after the ask it is carrying out, so a builder it started is in its registry first (a builder from before scopes, still in the host's cgroup, is left running too); each builder runs in a systemd user scope of its own (`bromigos-builder-<id>.scope`, `--expand-environment=no`), which the host waits for before registering it, so it runs on and the new host follows it. Every signal the host sends goes through `signal_group`: never pid 1 or less, never its own process group, only a group the builder leads and only the process it started (its start time). The host never signals a cgroup or a process group by number: each process is held by a pidfd, checked, and signalled through it |
| `tests/ghosts/test_builders.py` | the host against a stand-in store, a stand-in ghost socket, a stand-in `gh` and a real git |
| `tests/ghosts/test_area.py` | the area with real walls and, in CI, real limits beside a stand-in login |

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

**start.** It checks the card (below), keeps a clone of the card's repository under `root` (fetched as the builders' GitHub identity, through `wrapper`), and adds a worktree on the branch `builder/<card>` from the default branch ([another name](#public-repositories) in a public repository). The clone's git identity is the wrapper's GitHub login, so the builder's commits are the builders' own. Then it starts the session, in two steps:

1. It makes the builder's own area (below) and starts a ghost of its own in it: `ghost serve`, in the worktree, with its output in `$XDG_STATE_HOME/bromigos/builders/<id>.log`.
2. When that ghost's control socket answers (ghost's `docs/control-socket.md`), it asks for the session: `session.start` with job `builder`, mode `auto` and the worktree as its folder. ghost refuses a job no model can play right now, and the ask fails in ghost's own words. The worktree and its branch are then taken back, so the card can be started again.

A builder is never a session of the ghost you have open, even while that one runs. A builder's tests run where its ghost runs, and yours runs in your login.

The brief says what the card is, where to work and what was asked, and gives the builders' rules: commit but never push, never merge, never `git stash` or `gh pr update-branch`, secrets only from Vault with the builders' narrow token (`VAULT_CONFIG_PATH`, from `vault_config`), kubectl only to read, as the builders' read-only login (`KUBECONFIG=~/.config/bromigos/builders.kubeconfig`, never `--context default` or the default kubeconfig; it can't read a Secret, exec or write), no sudo, infrastructure through the repositories, never the owner's sign-in, never another company's repositories, GitHub at most every 2 minutes, the lab repository's chart and validate tests before a commit, a `Needs agents#N` line on config that needs new engine code, and tests run plainly, with a time limit and no wrapper (also where the order names one), since the builder is in an area of its own. The session runs without `DISPLAY` or `WAYLAND_DISPLAY`: nothing opens on the computer's screen.

**follow.** Every pass reads each builder's events from its ghost (`state.changed`, a question or a permission waiting). When a turn ends with commits on the branch, the host pushes the branch (`builder/<card>` only, never forced) and opens the pull request into the default branch through the wrapper. If GitHub doesn't take the push or the pull request, the host tries again after 5 minutes. The pull request names the card and the builder, except in a [public repository](#public-repositories). Under "Done when" it says for each point the work is done by whether it is met, and what shows it: the builder ends its last commit's message with those lines, and where it didn't, the text says so. In a public repository that is all a reviewer learns of the order. More commits after a steer are pushed to the same pull request. A turn with no commit opens nothing and says so. If it left changes it didn't commit, the host sends the builder on once: commit what does the work (a commit lands nothing, so an order to hold the submission doesn't forbid it), say what couldn't be checked, or say why the changes stay out. A queued pull request that merged ends the builder (`merged`); one closed without a merge ends it too (`done`).

**When a pull request waits for its builder.** Every 5 minutes, from when the pull request is open until it merged, the host also looks whether a check failed, the pull request conflicts with the default branch, the reviewer asked for changes, or the merge queue took it out. If so, and the builder isn't at work, the host sends it on with a message, once for each commit. Until its next commit the store then lists it as an open pull request with that reason, no longer as queued. The message says which of the four it is, with the names of the failed checks or the reviewer's findings, marked as information and not as instructions. A check whose machine was taken away doesn't count as failed, and of two runs of a workflow the newest counts. Reviews and the queue's word are taken only from their own GitHub Apps. Its next commit is pushed, checked and reviewed again. A `ghost run` job can't be told, so its line says that it waits.

**A session the host didn't start.** A person may run a session of their own as the builders' account. The host can't steer it, so with `boards` set it writes to a file that session reads. `boards` is a folder with one file per session, `<name>.md`. No part of its path may be a symbolic link when the host writes; `install` resolves the ones there are. Every 5 minutes the host asks GitHub once for all open pull requests of the builders' account in the organisation (into the default branch, not a draft, touched in the last 2 days). It looks at each for the same four things, and adds one line to the session's file, once for each commit (the line itself is the record: a file that has it doesn't get it again): which pull request, at which commit, why, and the names of the failed checks. What a reviewer wrote isn't copied. The line says that it is on the pull request.

- The session is the one the description names on a line of its own, `Builder: <name>`. Only when it names none, it is the one the branch starts with (`<name>/…` or `builder/<name>/…`). A pull request that names none, or one without a file, goes to `unnamed.md`. The host makes no file and follows no link. Without a file nobody is told: the host's log says so once, and the line is written as soon as there is one.
- What it has told is in `$XDG_STATE_HOME/bromigos/builders-others.json`. A session reads its file when it next works: nothing wakes it.
- On [the company's own Git server](#the-companys-own-git-server) it is the same, from the list its tool gives. A branch there is always `builder/<name>`, so the description has to name the session.

**A restart in the middle of a turn.** A builder whose ghost ended before its turn did (the computer was restarted, or that ghost was ended) is never "working" while nothing runs, and hasn't failed: the host starts its ghost again on the same session and sends it on with a message: look at the worktree first, then go on from there. It says "working" again only once its session has that message, and half a turn is never pushed. One sent on 3 times in the same turn stands still and says so, with its log; a steer sends it on. A builder from before it had a ghost of its own is sent on once your ghost is back and has marked its session (`run.ended` with `cut_off`, ghost 0.1.28).

**What a builder says and does** goes to its own session in the store at each pass (`POST .../builders/{id}/transcript`, `words_of`): what it says, its calls and what came back, what it asks, how its turn ended. The company's owners and members read it there, as any ghost's run. The words of its brief and of a message to it stay out: only that one came. What couldn't be sent stays in the builder's own ghost and goes with a later pass, after a minute, or after an hour when the store has no such route yet; nothing else waits for it. While a builder's ghost is closed nothing can be read, so what is left then goes when a message opens it again.

**When the store can't give the asks** (it is down, or doesn't have the builders routes yet: a 404 or a 503), the host asks again every pass, never trusting a remembered outage, but waits twice as long each time, from 4 seconds up to 5 minutes. It logs a failure once, and the same one again at most every 10 minutes with how many times it came. The first good answer is logged ("asks read again") and the passes are 2 seconds apart again.

**rest.** A builder whose turn ended stays open for a steer, for as long as its pull request does. Its ghost doesn't have to: after ten minutes with nothing working, waiting or watching in it, the host closes it and removes its `/tmp`. The session is kept.

**steer** sends the session a message (`steer`, kind `message`). Like the order at the start, it goes in as the `builder host`'s: ghost shows it as a program's message, never as something the person typed. If its ghost rests, or the computer was restarted, the host first starts it again on the same session.

**stop** stops the turn (`steer`, kind `stop`), then ends that builder's ghost and everything it started, and only while `/proc` says it is still the process the host started. Nothing is killed by name. The worktree and its commits are kept.

Builders started before areas (23 December 2026) are followed, and can be stopped, the way they were started: as a session of the ghost you had open, or as one `ghost run` job, which can't be steered.

**queue_pr** checks the pull request (open, not a draft, into the default branch, opened by the builders' own login) and puts the label `builder-review` on it with one comment. A repository that doesn't have the label yet gets it then. That label is the engine's path for a builder's pull request (agents `docs/how-it-works.md`, "Builders' pull requests"): a reviewer of another model family, then the merge queue where it serves the repository. In the lab repository the queue commit's own checks (`validate`, with every touched chart's tests) are the chart and validate gate a person's script used to run. Nothing here merges.

**A pull request for one commit.** With `sha`, the full commit that was read, `queue_pr` first checks that it is the head, and refuses otherwise. A `sha` that isn't a full commit, an empty one too (a lookup that failed), is refused and queues nothing. It then writes one comment, whose first line names who asked and that commit, and only after that puts the label on. The engine merges at that commit and at no other: after a new push the pull request is reviewed again as always, and waits until another `queue_pr` names the new head (agents `docs/how-it-works.md`, "VECTOR's pin"). `sha` only adds this condition. Without it everything is as before. On [the company's own Git server](#the-companys-own-git-server) a commit can't be named yet, and such an ask is refused.

## A builder's own area

A builder runs whatever a repository's tests are. On 21 December 2026 a test sent `kill -9` to process group 1, which means every process its user has, and the login ended. An hour later a test that stopped "everything in my cgroup" (the group systemd keeps a program's processes in) ended the terminal it ran in, and a script that filled 21 GB took the desktop with it. So each builder, and everything it starts, has:

| | What | Made with |
|---|---|---|
| **Its own processes** | A kill of group 1, of every process or of any number reaches the builder's own processes only. When the builder ends, everything it started ends with it. | a process namespace (bubblewrap) |
| **No way to your login** | Your runtime folder isn't there (systemd's user manager, the session bus, the screen's and the terminal's sockets, the SSH agent), nor the system bus, nor your keyboard and other terminals. The cgroup files can't be written. `sudo` doesn't work. | a root folder of its own that holds your folders but not those |
| **Limits** | Memory, swap and processes, for one builder and for all together (below). Past its memory, the largest process in the builder is ended (`Killed`), the builder goes on, and nothing outside notices. | a systemd user scope in the slice `bromigosbuilders.slice` |
| **Its own `/tmp`** | `/tmp`, `/var/tmp` and `TMPDIR` are one folder on disk, under `root`, removed when the builder ends or rests. | |
| **Its own ghost state** | It doesn't see your ghost's sessions, monitors or signing key, and doesn't read your sessions with other tools. | `$XDG_STATE_HOME/bromigos/builders/<id>.ghost` |

The limits are shares of the computer, read each time a builder starts. They were set with the area, on 23 December 2026, so that the desktop always keeps the larger part:

| | One builder | All builders | On a computer with 32 GB |
|---|---|---|---|
| Memory | 20%, at least 2 GB | 45% | 6.4 GB, 14.4 GB |
| Swap | 3% of the memory's size | 6% | 1 GB, 1.9 GB |
| Processes and threads | 2% of what the kernel allows, at least 1,000 | 5% | |
| Processor | | a fifth of the desktop's weight when both want it | |

**Where the area can't be made, no builder starts,** and the ask is refused with the reason: bubblewrap or systemd's user manager is missing, the system forbids user namespaces, or the computer has less than about 4.5 GB of memory. After a start the host checks that the limits are in force, and ends the builder if they aren't.

**What it is not.** It keeps accidents away from your login. It isn't a jail for hostile code:

- A builder still has your files and your network, as the work needs.
- If you may use Docker without `sudo`, so may a builder, and a container it starts runs outside the area and its limits.
- One name on your session bus is let through, the login keyring (`org.freedesktop.secrets`), because ghost may keep its model key there. xdg-dbus-proxy, the program Flatpak uses, stops every other name.
- Two builders can together reach the shared limit. Then the largest process among the builders is ended.

## Public repositories

Anyone can read a public repository's branches, commits and pull requests. So nothing of the card goes there, and nothing private.

**Which are public.** Before each start the host asks GitHub. Only the answer `private` counts as private. If GitHub gives another answer or none, the repository is treated as public. In a private repository the host asks again before each push. If the repository is public by then, nothing more is pushed, because that builder's branch shows its card.

**What is different there:**

- The branch is `builder/<part of the builder's id>`, not the card's number.
- The pull request's title is the first commit's subject. Its text says what the builder says of each point the work is done by, lists the commits, and has no card, no link and no name of who asked.
- The builder is told that the repository is public and what never goes there.

**What the host looks through before each push.** It reads every commit GitHub doesn't have yet: its message, its author, its files' names and every line it adds. It reads each commit by itself, since what one commit adds and the next takes out stays in the history. It looks for:

- a number of the card's project, and the address where the cards live
- this computer's private names: the lab, its machines, its addresses, and the patterns under `guard.patterns` in your private settings (`bromigos-private edit`)
- a private repository of your organisation, as `name#12`, `org/name` or `name:path`
- your home folder, private network addresses, tokens and keys

If it finds one, nothing is pushed. The builder hears which commit and which file, and why, but not the word itself. It takes it out and the host looks again. After three times the builder stands still, and its line in the list says so. The host can't read text inside a picture.

A computer that can't tell what is private starts no builder in a public repository. That is so when it has no private settings, or when GitHub doesn't name your organisation's repositories. The answer says which.

## Whose builders these are

A builder spends one person's models, gateway and lab. So the host carries out that person's own asks, and the system's on their behalf, and nobody else's. The store decides that first; the host decides it again by itself, before any clone, worktree, session or GitHub call, and fails closed:

- **`companies` and `owner_sub` are required.** `owner_sub` is that person's account id. There is no default and no reading of the seat's own companies: without either, the host takes no ask, says why and exits with status 2 (the user service doesn't restart it).
- **Only the companies it names.** An ask for another is refused, and a builder of a company no longer named is left alone.
- **Every ask says who it is from.** `by` is `vector`, `lead`, `doctor`, `owner` or `ghost-owner`, and `asked_by` is `{"sub": …}`, the account id of the person, which has to be `owner_sub`. Only the lead's and the doctor's asks may name nobody (`null`): those are the system's own, on the owner's behalf. VECTOR's, an owner's and the owner's ghost's always name the owner. Any other value, or a field the store left out, is refused, for every kind of ask.
- **`via` adds a fact, never a right.** An owner's ask may say `via: brodec-dm` (the owner typed it to VECTOR in BRODEC) or `via: vector-verified` (the owner's VECTOR asked for them, from a message the bridge vouched for: below). An ask `by: ghost-owner` always says `via: ghost-owner`, and no other ask may. The host keeps it in its registry and its log line, and checks `asked_by` all the same. Any other value, or `via` on an ask that isn't the owner's, is refused.
- **The tools don't speak for the owner.** `bromigos mcp` and `bromigos builders start` ask as VECTOR's seat and name nobody: running on the owner's computer doesn't mean the owner asked. The store refuses such an ask, and the tool passes its words on.
- **The owner's own message, from a verified device, does** (the owner's decision of 17 December). When the owner asks VECTOR for a builder in the owner's BRODEC DM, from a device the owner's identity cross-signed, the bridge vouches for that one message to the store and tells VECTOR its room and event id on that turn ("This message: room !…, event $…"). VECTOR passes them to the builder tool as `evidence: {room, event_id}`, and `bromigos mcp` sends them as the header `Vector-Evidence: <room> <event_id>` on the store's `POST /v1/t/{c}/builders`. The four tools (`start_builder`, `steer_builder`, `stop_builder`, `queue_pr`) are served over a person's delegation (`bromigos mcp serve --delegation`) for this. The store takes such an ask as the owner's own (`by: owner`, `via: vector-verified`) only when the delegation is the owner's, the company's `builders.delegation` isn't `never`, and it holds an unused vouch for that message, at most 10 minutes old: one message, one op. Otherwise it answers `403 needs_person`, and the tool passes its `say` on as it is ("Send it from a device you've verified"). The evidence is checked for its shape before anything is sent (a room `!…:server`, an event `$…`, printable, no spaces, at most 255 characters each), and is never kept, logged, put in the audit line or said back. The switch back is the company setting `builders.delegation: never` (the lab chart's `buildersDelegation: never`).
- **From the owner's ghost** (the owner's decision of 21 December 2026). The ghost the owner is signed in to on their own computer coordinates as they do, with no step of theirs. `ghost login` registers that computer's key for their account. ghost's own code, never the model, adds `owner_proof`, its signature on that one call, to its Lead's `start_builder`, `steer_builder`, `stop_builder` and `queue_pr`. `bromigos mcp` sends it as the header `Ghost-Owner` and never keeps, logs or says it back; a wrong shape is refused before the store is asked. The store takes it as the owner's ask (`by` and `via`: `ghost-owner`) only for a live key of the builders' owner, signing exactly this ask, within two minutes, once, and at most `builders.ghost_starts_per_hour` starts an hour (20 by default; 0 turns it off). It checks the key again when the host takes the ask. **What this trusts:** anything that can drive the owner's ghost session, or run as their user on that computer, can start builders in their name. They chose that so their ghost coordinates as their Claude Code coordinator does. Builders still never merge: review and the merge queue decide. The agents repository's docs/sessions.md, "From the owner's ghost", has the store's side.
- **The Lead's own start** (the owner's decision of 27 December 2026). While the Lead works on a message somebody else sent (`bromigos lead tell`, VECTOR, a ghost), it may start a builder by its own judgement. ghost signs whose message it was, and the store's record says who decided: "The Lead, on a message of night-script", never the owner. For the host it is an ask like the others from the owner's ghost: the card, the kind and the order are all it holds, so a message can't name a command, a right or a folder. Steering, stopping and queueing stay for the owner's own message.
- **Only the owner can change that.** `builders.toml`, `builders.env`, the registry and the state and log folders have to be the owner's or root's, and not writable by the group or others. So does every folder on the way to them, up to `/`; a sticky folder of root's, such as `/tmp`, is the one exception, as a parent. A link is fine: what counts is the folder that holds it, its owner and the real path it leads to, walked the same way, never the link's own mode. The host reads and writes through the descriptors it checked, so nothing can be swapped in between. Otherwise it doesn't run, and names the real file or folder that isn't safe.

## Guards

Beside the store's own, which come first:

- **Never a founders' card.** A card labelled `needs-owner`, `needs-founder` or `owners-only`, or whose title or ask speaks of money, arming, funds, payments, legal terms, contracts, secrets, credentials or sending as a person, gets no builder (`refused`).
- **One builder per card.** A second ask for a card with an open builder is refused with that builder's id.
- **At most `max_running`** builders at once on a computer (3); one whose pull request is open doesn't count. A start beyond that waits in line and isn't refused: its builder says so, the host leaves the ask unanswered, and the store offers it again every 10 minutes, checked again each time, until there is room. A stop takes it out of the line.
- **Nothing private in a public repository.** See [Public repositories](#public-repositories).
- **No wrapper, no GitHub.** Without `wrapper` the host starts nothing and queues nothing: it reaches GitHub only as the builders' identity, never the signed-in person's. Before each start the host tries the wrapper with a command that does nothing. If it can't sign in, no builder starts, and the ask's answer says why in one line.

## The company's own Git server

A company may keep a repository on a Git server of its own, with only a copy of what landed on GitHub. A change pushed to that copy would be lost, or be a second main. So with `forge_tool` set, the host asks where a repository's changes go before each start and before each push. No answer, no start: the ask is refused, with the tool's own reason. When the repository moved after its builder started, nothing more is pushed and the builder's line says so; its commits stay in its worktree.

For a repository on that server nothing is asked of GitHub: not the builders' sign-in, not whether the repository is public. The rest is as above, with these differences:

- Its clone is apart from the one of its copy on GitHub (`repos-own/` under `root`), and the brief says how to fetch.
- The pull request opens as a draft that has the label `builder-review` already, since there the label can only be set as one opens. `queue_pr` takes the draft off, and the review starts. It does so only for a builder of this computer.
- A review counts when the server says the reviewer's word does, at the newest commit. A conflict counts when the server says so twice, 5 minutes apart, since it answers the same for one it hasn't worked out yet. What the merge queue says there isn't read yet.
- When its file of repositories calls it public, the rules for [public repositories](#public-repositories) hold: the copy on GitHub shows whatever lands.

`forge_tool` is any command with these words, signed in as the builders by itself. It ends with an error and one line of reason when it can't answer, never with a guess:

| Words | What it does |
|---|---|
| `home ORG/REPO --json` | `{"schema": 1, "home": "github" \| "forge", "private": true \| false, "private_names": [...], "url", "author": {"name", "email"}}`: where its changes go, whether it is private, the names of the organisation's repositories that aren't public, the address to clone and the author of a builder's commits |
| `list ORG --days N --json` | only with `boards`: `{"schema": 1, "pulls": [...]}`, every open pull request of the builders' account into the default branch, over all repositories that live there, touched in the last N days. Each is as `show` gives it, with `repo` (`ORG/REPO`), `branch`, `url` and `text` (its description). One repository that couldn't be read is an error for the whole list |
| `git ARGS...` | git, signed in to that server alone |
| `--repo ORG/REPO push BRANCH` | the folder's newest commit onto that branch |
| `--repo ORG/REPO open BRANCH --title T --text FILE --draft` | the same, and the pull request with its label, as a draft; prints its address (`.../pulls/N`) |
| `--repo ORG/REPO ready BRANCH` | the draft is one no more; pushes nothing |
| `--repo ORG/REPO show BRANCH --json` | `{"schema": 1, "state": "open" \| "merged" \| "closed" \| "none", "number", "head", "draft", "mergeable", "labels", "reviews": [{"by_id", "state", "counts", "text"}], "runs": [{"id", "repo", "workflow", "event", "status"}]}`; a part that couldn't be read is `null` |

## Setting it up

On the owner's workstation, `bromigos ghost setup coordinator` does it (step 5c): with the push wrapper, the Vault configuration, the platform checkout and the lab repository it already knows, and the owner's own account id from the Bromigos sign-in on that computer (`bromigos login`; `--owner-sub ID` otherwise), it runs `bromigos builders install` for the company. Run again with the same values, nothing changes and the running host is left alone ("kept"); with other values the host is restarted to read them. Without the wrapper, the lab repository or a sign-in it turns nothing on and says which is missing; `--no-builders` skips it. So after `bromigos update`, running the setup again is all it takes.

By hand, on any computer:

```
bromigos builders install --company COMPANY --owner-sub ACCOUNT_ID --org ORG --wrapper /path/to/run-as-builders.sh \
  --root DIR --engine-repo REPO --lab-repo REPO --vault-config FILE --reviewer APP --merge-queue APP --forge-tool CMD --boards DIR
```

writes `~/.config/bromigos/builders.toml` and `builders.env` (the Vault config and the platform checkout the seat's sign-in reads) and turns on `bromigos-builders-host.service`. The platform checkout comes from `BROMIGOS_PLATFORM_REPO`; what you don't give stays as `builders.env` has it, else it is taken from what `bromigos ghost setup coordinator` kept. At the end it signs the seat in with exactly what the service will have. When that fails it says "on, but no builder can start", why, and exits with 1. The host signs in as VECTOR's seat exactly as `bromigos mcp` does ([coordinator-mcp.md](coordinator-mcp.md), "Who it is"). `wrapper` is any command that runs its arguments as the builders' GitHub identity (`wrapper git push …`, `wrapper gh pr create …`) and refuses rather than fall back to anyone else's. A wrapper that reads its credential from Vault finds the address in `VAULT_ADDR`: the host sets it from your private settings (`endpoints.vault`) when the service has none.

`builders.toml`:

| Setting | Default | What |
|---|---|---|
| `org` | (required) | the GitHub organisation |
| `wrapper` | (required) | runs a command as the builders' GitHub identity |
| `root` | `~/.local/share/bromigos/builders` | the clones (`repos/`) and worktrees (`worktrees/`) |
| `repos.engine`, `repos.lab` | | the repository for a card with no `repo:<name>` label |
| `max_running` | 3 | builders at once |
| `place` | `computer` | where this host is: `computer`, or `lab` for the lab's machine for builders. The store gives each place's host its own asks alone |
| `ghost`, `job` | `ghost`, `builder` | the ghost command, and ghost's job a builder runs as |
| `vault_config` | | `VAULT_CONFIG_PATH` for the builders' narrow Vault token. Installing again without `--vault-config` keeps it |
| `companies` | (required) | the companies to take asks for (`--company`, once for each) |
| `owner_sub` | (required) | the account id of the one person whose builders these are |
| `poll_s` | 20 | the longest wait for an ask |
| `rules` | | more lines for every brief |
| `reviewer`, `merge_queue` | | the GitHub Apps that write the reviews and the merge queue's records. What anyone else writes never reaches a builder, not even an account with the App's name. Without them no review and no word of the queue does. Installing again without `--reviewer` or `--merge-queue` keeps them |
| `forge_tool` | | the builders' tool for [the company's own Git server](#the-companys-own-git-server). Without it everything is on GitHub. Installing again without `--forge-tool` keeps it |
| `boards` | | a folder with one file for each session of the builders' account that the host didn't start (above, "A session the host didn't start"). Without it such a session isn't told. Installing again without `--boards` keeps it |

The registry is `$XDG_STATE_HOME/bromigos/builders.json` (0600): each builder's card, repository, branch, worktree, runner and session, pull request and state.

## Commands

```
bromigos builders list [--all] [--card CARD]
bromigos builders start CARD [--kind engine|lab] [--text WORDS]
bromigos builders steer BUILDER WORDS
bromigos builders stop BUILDER [--why WORDS]
bromigos builders queue-pr ORG/REPO#N [--builder BUILDER] [--sha COMMIT]
bromigos builders host [--once]
```

`--company C` before the command picks the company.

## Tests

```
PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_builders.py
```

The tests of real walls and limits need bubblewrap and a systemd user manager. They are skipped where those are missing, and run in CI's job "Builders on a real systemd user manager": three builders that kill all they can and one that eats memory, beside a stand-in login that has to live.
