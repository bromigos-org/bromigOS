# Business manifests

A business manifest is one YAML file that describes one company whose coding agents run
as a fleet. `bromigos business` reads it and renders every other file that fleet needs.
This page covers the file's format, what each command does and what gets rendered. The
manual's [Business manifests](../manual/src/business.md) page explains how to use it.

It checks manifests, renders files to the screen or to a local folder, reads a business that
was set up by hand, and compares. One command writes: `provision tickets` puts what a
business's tracker needs into the lab repository, as an edit of a checkout or a pull request.
Nothing writes to GitHub's settings or a secret store, and nothing is ever applied to a
cluster: the lab's own GitOps applies a merged change.

## Why one file

A *fleet* is a set of coding agents that work through the issues of one business's
repositories by themselves ([lab.md, "Tasks"](lab.md#tasks)). Two places hold its
settings today:

- **The control repository.** A repository on GitHub that holds the fleet's workflows and
  settings: `business.yml`, an optional `policy.yml`, repository variables and
  environments.
- **The lab repository.** A GitOps repository that Argo CD applies to your homelab's
  Kubernetes cluster. It holds the business's *lane*, the pool of throwaway runner
  machines that run only that business's agent jobs, and its entry in the *account
  broker*, the service that hands an agent job the sign-in for the account it runs on.

**What's public.** The manifest, schema, loader and renderers are in this repository.
[Ghost Shift](https://github.com/bromigos-org/ghost-shift) publishes the fleet engine
and signed broker and session-service images. The local runtime charts ship with
`bromigos-lab`. [Fleet setup](../manual/src/fleet.md) prepares the version pinned by
the installed release catalog for a company's own accounts. The GitOps renderer
below also supports existing lab repositories. `validate` and `render` need no
running fleet; `adopt` and `render --diff` read a business already running one.

The same facts, such as the GitHub organisation, the lane's name and the control
repository's id, appear in several of those files. A business manifest holds each fact
once. The rendered files follow from it.

## The commands

| Command | What it does |
|---|---|
| `bromigos business init FILE --json` | Read company details as JSON on stdin. Create a private manifest, or a separate draft listing missing identity fields. `--replace-draft` updates only the draft. |
| `bromigos business validate FILE` | Check a manifest. Lists every problem at once, each with its path and line. |
| `bromigos business render FILE` | Print the files the manifest renders. `--out DIR` writes them under `DIR` instead. |
| `bromigos business render FILE --diff --control-repo OWNER/NAME [--lab-repo PATH]` | Compare the rendered files with what's live. Exit 0 when nothing would change. |
| `bromigos business adopt ID [--control-repo OWNER/NAME] [--lab-repo PATH]` | Read a business set up by hand and write its manifest. `--out FILE` writes it to a file. |
| `bromigos business provision tickets FILE` | What the business's tracker needs in its lab: Plane's bot member, its projects and their labels ([below](#provision-tickets)). Prints it; `--out DIR` writes files; `--lab-repo PATH --write` edits that checkout; `--pr` opens a pull request in the lab repository (from `--lab-repo PATH`, else from its own up-to-date copy). |
| `bromigos business engine take FILE\|ID --to REF` | Take a newer engine into the control repository as a pull request, with the settings the copy lacks ([below](#engine-take)). `--check` says what would change and changes nothing. |
| `bromigos business setup FILE control-repo\|runner-app\|app-permission` | An owner's GitHub steps, guided: open GitHub's page, wait, then read GitHub (and Vault) to see it was done ([below](#owner-steps)). `--check` says what is there and changes nothing. |

Every command takes `--json`. `render` takes `--target github`, `--target lab` or
`--target all` (the default). `--lab-repo PATH` is a local checkout of the lab
repository. It also tells `render` how that lab names and places things
([below](#what-belongs-to-the-lab)). Where a command needs the lab repository and you
don't give `--lab-repo` (`render --diff`'s lab half, `adopt`, `provision tickets --pr`),
it uses its own copy, fetched newest from GitHub into `~/.cache/bromigos/repos/homelab`.
Your own checkouts are never touched. The private overlay's `repos.homelab` (`OWNER/NAME`,
a git URL, or a checkout whose `origin` it reads) says which repository that is; the
default is `bromigos-org/homelab`. `--write` still needs `--lab-repo`.

Exit codes are the same for all of them:

| Code | Meaning |
|---|---|
| 0 | Valid, rendered, or equal |
| 1 | Invalid, or different from what's live |
| 2 | Something couldn't be read, or the arguments were wrong |

The command needs PyYAML and jsonschema. Both are dependencies of `bromigos-lab`.

## The manifest

The schema is `bromigos.business/v1`. Its JSON Schema ships beside the code, in
`homelab/lib/bromigos_homelab/business/manifest.schema.json`. A key that isn't in the
schema is an error. A missing key that has a default means that default.

```yaml
schema: bromigos.business/v1
id: example-co                   # lower-case letters, digits and dashes; 31 at most
name: Example Co
timezone: America/Los_Angeles
people: { owners: [alex-example], start_work: [alex-example], lead_owner: alex-example }
github:
  org: example-org
  org_id: "123"
  control_repo: { name: agents, id: "456", default_branch: main }
  agent_app: { slug: example-agent, app_id: 1, installation_id: 2, bot_user_id: 3, permissions: default }
  runner_app: { shared_lab_app: true, secret: "vault:secret/lab/runners" }
repos: { exclude: [agents, ".github", "*-archive"], include_public: false, skip_archived: true, skip_forks: true }
engine: { version: "1.0.0", channel: stable, form: engine }
lab: { profile: lab, lane: { runners: 2, memory_per_runner: 12Gi }, timer: true, broker: true, lead: true, readers: [board] }
accounts: { exclude: [], share: 1 }
models: { gateway: "http://gateway.example.internal:4000", prefilter: small-local, gate: [gate-model-a, gate-model-b], second_reviewer: claude, author: [claude], agent_model: "" }
review: { high_risk_paths: { use_default: true, add: [] }, ai_approvals: allowed, external_gates: [] }
limits: { max_parallel_work: 2, tick_minutes: 10 }
tickets:
  plane:
    workspace: example
    projects: { EXA: { default_repo: "" } }
    token: "vault:secret/lab/plane#api_token"
    provision: { bot: ghosts, repo_labels: [app, site] }
  linear:
    workspace: example-co
    teams: { ENG: {} }
    token: "vault:secret/lab/linear/example-co#api_key"
policy: {}
commits: { ai_attribution: allowed }
connections: []
records: { database: true, bucket: true, memory: echomancer }
data: { customer_data: production-only }
budgets: { api_usd_per_month: 0, schedules_per_day: 10 }
brodec: { color: "#d4a017", machines: [{ name: desk-one, role: desk }] }
desktop: { fleet_source: mirror }
```

`schema`, `id`, `name`, `timezone`, `people`, `github` and `engine` are required. The
tests hold two complete examples: `homelab/tests/fixtures/business/example-co.yaml`, and
`outside-co.yaml`, a business with an engine of its own.

### The keys

| Key | What it holds | Rendered in this version |
|---|---|---|
| `id` | The business's short name. The lane is `<id>-agents`, its Argo CD app `business-<id>`. | yes |
| `name` | The business's name, as people write it | yes |
| `timezone` | An IANA time zone this machine knows | yes |
| `people.owners` | The people who own the business. `lead_owner` is one of them; the first by default. | no |
| `people.start_work` | The people whose `agent-ready` label starts work | yes |
| `github.org`, `org_id` | The GitHub organisation, and its numeric id as text | yes |
| `github.control_repo` | The control repository's name, numeric id (as text) and default branch | yes |
| `github.agent_app` | The GitHub App the agents act as: slug, ids, its bot account's user id | yes |
| `github.runner_app` | The GitHub App the lane's runners register with. `shared_lab_app: true` for the lab's own, or its `slug`, `app_id` and `installation_id`. `secret` says where its keys are. | yes |
| `repos` | Which repositories the agents work in | yes |
| `engine` | The fleet's engine. `form: engine` is ours; `form: external` is the business's own, and only the lab half is rendered. `source` is the engine's repository (`OWNER/NAME`), which `engine take` fetches. | `form` only |
| `lab` | Where its jobs run. Leave it out for a business without a lab. `profile: hosted` is planned, and renders nothing yet. `egress` sets an outside fleet's ghost shells to `observe` (the default) or `enforce` ([lab-provision.md](lab-provision.md#ghost-shell-walls)). | `lane`, `timer`, `broker`, `egress` |
| `accounts` | Which subscription accounts the fleet uses | no |
| `models` | The model gateway, the reviewers and the agents' model. `gate` lists the gate model first, then up to three fallbacks. | yes |
| `review` | High-risk paths (the engine's defaults, plus `add`), whether AI approvals count, outside checks that must pass | `high_risk_paths` |
| `limits` | Agent runs at once, and the heartbeat's interval in minutes | yes |
| `tickets` | The trackers the founders hand work to ghosts from: `plane` (self-hosted Plane) and `linear` (Linear), each with the control repository's keys, where the broker reads its token, and (Plane) what to provision ([below](#tickets)) | yes |
| `policy` | Any mapping. Rendered as it is, to the control repository's `policy.yml`. | yes |
| `commits`, `connections`, `records`, `data`, `budgets` | Commit attribution, outside services, the business's own storage, where customer data may go, spending limits | no |
| `brodec` | The business's colour and machines in the optional messenger app | no |
| `desktop` | Where the desktop reads the fleet's status: `github` or the lab's `mirror` | no |

"No" means the key is checked but nothing is rendered from it yet. Later versions render
those keys too.

### Create a company

The desktop company form and the CLI share `business init`. Give the command a JSON
object with the manifest's keys on standard input:

```bash
bromigos business init company.yaml --json < company-details.json
```

Supply the company's real GitHub organization id, repository id, App slug, App id,
installation id and bot user id. The initializer does not create GitHub resources or
invent these identities. Model names are your gateway's aliases. `engine.version` is a
version such as `1.0.0`, not a Git commit.

Complete details produce `company.yaml`, validated with the same checks as `validate`.
Missing fields produce `company.yaml.draft.json` instead. The JSON response has `status`
(`ready` or `draft`), `ready`, `path`, `missing` and `next_actions`. A saved draft exits
successfully but cannot be used by the fleet. Its schema is `bromigos.business-draft/v1`.
Fill in the draft and submit it again to create the real manifest:

```bash
bromigos business init company.yaml --replace-draft --json < company.yaml.draft.json
```

Both files are published atomically with owner-only permissions (`0600`). Existing
manifests are never overwritten. `--replace-draft` replaces only the draft. Unknown keys
and invalid values are errors; no file is written for them. Credentials belong in provider
sign-in or the secret store, never in company details.

### Writers and independent reviewers

`models.author` selects the initial writer families: `claude`, `gpt`, and `local`.
Existing manifests default to Claude. GPT needs `models.work_gpt.model`; local writing
needs `models.work_local.model`. These blocks use the engine's keys:

```yaml
models:
  gateway: http://gateway.example.internal:4000
  gate: [review-gate]
  author: [gpt, local]
  second_reviewer: gateway
  second_models: [review-local, claude-review]
  model_families: {review-gate: lab, review-local: lab}
  work_gpt:
    model: gpt-writer
    fallback_models: [gpt-backup]
    merge: after_review
  work_local:
    model: local-code
    context_tokens: 65536
    merge: after_review
writers:
  weights: {claude: 0, gpt: 100}
  second_try: important
  schedules_on_claude: false
  lanes:
    small:
      families: [lab, gpt]
      labels: [small-change]
```

This example uses placeholder aliases: configure each named model at the gateway first.
The renderer writes `work_gpt`, `work_local`, and `writers` at the engine file's top
level, and reviewer settings under `review`. GPT fallbacks are at most two distinct
GPT-family aliases with the Codex harness. The engine recognizes names beginning with
`gpt-`, `chatgpt-`, `codex`, or `o` followed by a digit, optionally prefixed `openai/`.
Copilot routing is not configured by this manifest. Local context is 8,192 to 2,000,000
tokens. New writer blocks default to `merge: after_review`, which requires a second
reviewer. Adoption retains the engine's existing merge policy instead.

Gateway second review needs one to four distinct `second_models`. The engine chooses
a reviewer from another model family; an unknown family cannot establish independence.
Use `model_families` for aliases whose names do not identify their family. Values are
`claude`, `gpt`, `lab`, or `gemini`; local models use `lab`. Reviewers run separately
from the writing session. `second_reviewer: claude` remains supported, without
`second_models`.

Without explicit `writers.weights`, Claude and GPT each get share 1 if selected, 0
otherwise. Explicit weights must give both cloud families values from 0 to 100, with
at least one positive share. Lanes name families in preference order and need matching
`labels`, `words`, or `paths`. A lane uses `lab` for the local family. Local work can
also be selected with the engine's `model:local` label.

The current engine cannot schedule general work with only a local writer: a local-only
author list is rejected. Configure local alongside a cloud family and select its work
explicitly. Author selection controls initial routing; it is not an absolute provider
allowlist. The engine's escalation ladder can still offer Claude after a stopped run,
even with Claude's initial share at zero. Fully local scheduling and a strict provider
allowlist need engine changes. Adoption preserves writer shares, lane order, fallback
models, reviewer candidates and family mappings.

### Secret references

A manifest never holds a secret, only where one lives. A reference is `kind:path`, the
same form as the secret store's answer files ([lab-secrets.md](lab-secrets.md)):
`vault:secret/team/app`, `sops:name`, `local:name`, `bitwarden:item#field` or
`env:NAME`. A lab lane reads its runner App's keys from Vault, so
`github.runner_app.secret` must be `vault:<mount>/<path>` there, with no `#field`.

### What the checks cover

The JSON Schema checks each key's type, pattern, range and allowed values. The code checks
what a schema says badly:

- the time zone exists on this machine;
- `people.lead_owner` is one of `people.owners`;
- `form: engine` names `github.org_id`, `github.control_repo`, `github.agent_app`,
  `models`, and at least one login in `people.start_work`;
- `github.runner_app` is one of its two shapes, and a lab with `profile: lab` has one;
- each connection's `id` and each machine's `name` is used once.

### Tickets

A *ticket source* is a tracker the business's founders hand work to its ghosts (the fleet's
agents) from, without opening GitHub: they put the label `ghost-ready` on an item, a ghost
takes it as a GitHub issue in the repository its `repo:<name>` label names, and the item
hears back about the pull request, the merge, or anything only a person can decide. The item
stays in its tracker: a Linear issue stays in Linear, a Plane work item in Plane. The
tracker's token is held by the lab's account broker, never at GitHub and never on a machine
that runs a model.

```yaml
tickets:
  plane:                              # or linear: the same keys, with `teams` for `projects`
    workspace: example                # Plane's workspace slug (Linear: its URL key)
    url: ""                           # optional: where people open it, https://host; "" asks the broker
    ready_label: ghost-ready          # the label that hands an item over
    open_at_once: 4                   # items with an open issue at once, 1 to 50
    per_tick: 2                       # issues filed per tick, 1 to 10
    projects:                         # 1 to 10, by identifier, in capitals
      EXA:
        default_repo: ""              # where an item without a `repo:` label goes ("" for nowhere)
        states: { review: In Review } # what the tracker shows per event: a state, group:<group>, or ""
    token: "vault:secret/lab/plane#api_token"   # where the broker reads the token: one field of one path
    provision:                        # Plane only: what `provision tickets` sets up in the lab's Plane
      bot: ghosts                     # the bot member the fleet comments as
      repo_labels: [app, site]        # a `repo:<name>` label per repository, in each project
```

The events are `working`, `review`, `done`, `needs` and `closed`; their defaults are
`group:started`, nothing, `group:completed`, nothing, nothing. The groups are `backlog`,
`unstarted`, `started`, `completed` and `cancelled`.

The checks: `tickets` needs `lab.broker: true` (without the broker, the control repository
reads no tickets) and our engine (`engine.form: engine`); a token is `vault:<mount>/<path>#<field>`;
a `default_repo` isn't in `repos.exclude`; a ready label doesn't start with `repo:`.

## What gets rendered

### The GitHub half

For `form: engine`, three things:

- **`business.yml`**, in the control repository's format. Its reader is strict and takes
  a subset of YAML: mappings, lists of plain values, strings, whole numbers, `true` and
  `false`, two spaces per level. The renderer writes only that subset. What the manifest
  doesn't hold, such as the other limits, the labels and the merge method, is left to the
  engine's own defaults. With `tickets`, the file's `tickets` section: the control
  repository's keys only, a project's states where they differ from the engine's. The
  token's place and what to provision belong to the lab, so they aren't written there.
- **`policy.yml`**, from `policy`, when it isn't empty. Written in the same subset, so a
  policy can't hold lists of mappings or empty values.
- **Repository variables and environments.** `AGENT_BOT_USER_ID`, and with a lab
  `AGENT_LANE`, `AGENT_TIMER` (with `lab.timer`) and `AGENT_BROKER_URL` (with
  `lab.broker`). The environments `agents` and `agents-write`, each allowing only the
  default branch. `AGENTS_ENABLED`, `AGENT_ACCOUNT_COUNT` and the
  `agent-account-<n>` environments are switches and counts, not settings, so they're
  listed but never rendered.

`render --out DIR` writes these as `github/business.yml`, `github/policy.yml` and
`github/repository.json`.

### The lab half

For `lab.profile: lab`:

| File in the lab repository | What it is |
|---|---|
| `helm/business/businesses/<id>.yaml` | The lane's values: its GitHub org and App, its size (`runners` × `memory_per_runner`), and its timer pool with `lab.timer` |
| `gitops/argocd-apps/business-<id>.yaml` | The Argo CD application that deploys the lane, and labels its namespace as a lane |
| one entry under `businesses:` in `helm/agent-broker/values.yaml` | With `lab.broker`: which control repository's workflows the account broker answers, by numeric ids. With `tickets.plane`, its `plane:` too: the workspace, and the Vault path and field of the token |

The broker's values file holds every business, so `render --out` writes this business's
entry to a file of its own, `lab/helm/agent-broker/businesses-<id>.yaml`.

The lane chart sets each runner's memory. A `memory_per_runner` other than the chart's
is refused for now, since it would need the chart's runner template changed.

### What belongs to the lab

Some facts belong to the lab, not to a business: the lab repository's URL, its Argo CD
project, the label that marks a lane's namespace, where the broker's sign-ins live in the
secret store, the broker's address and the chart's runner size. With `--lab-repo PATH`,
`render` reads them from the lab repository's own files:

| Fact | Read from |
|---|---|
| The repository URL and Argo CD project | An existing `gitops/argocd-apps/business-*.yaml`, then any application there, then `git remote` |
| The lane label, the sign-ins' path, the broker's address | `helm/agent-broker/values.yaml` |
| The runner size | `helm/business/values.yaml` |

Without `--lab-repo`, they're placeholders such as `https://git.example.org/you/lab`.

## Provision tickets

`bromigos business provision tickets FILE` writes what a business's tracker needs in its lab.

**Plane** runs in the lab. A business there needs its workspace and projects, the label
`ghost-ready` and a `repo:<name>` label per repository in each project, and a bot member
whose API token the account broker holds, so what the fleet writes on items shows as the bot,
not as a founder. The lab's Plane chart does the last two from one values block, `ghostsBot`:
a Job after every sync makes the bot (a Plane bot user: it can't sign in, it acts only
through its token), adds it to the workspace and the projects as a member, makes the missing
labels, and gives it exactly one API token, the value in the lab's secret store. This command
renders that block from `tickets.plane`:

```yaml
# Provisioned by `bromigos business provision tickets`: change the business manifest, not this block.
# Example Co's tracker in this lab's Plane (schema bromigos.business/v1, tickets.plane):
# the bot member the fleet comments as, its projects and their labels.
ghostsBot:
  enabled: true
  workspace: example
  username: ghosts
  displayName: ghosts
  projects: [EXA, OPS]
  readyLabel: ghost-ready
  repoLabels: [app, site]
```

| Option | What happens |
|---|---|
| (none) | Prints the block and what's left to do |
| `--out DIR` | Writes it to `DIR/lab/helm/plane/ghostsBot-<id>.yaml` |
| `--lab-repo PATH --write` | Replaces the `ghostsBot:` block of `helm/plane/values.yaml` in that checkout (or adds it), leaving every other line as it was. You commit it. |
| `--lab-repo PATH --pr` | The same on a new branch (`business-<id>-tickets`, or `--branch NAME`), one commit, a push, and a pull request with `gh`. The checkout must have no uncommitted changes. |

Merging is what applies it: the lab's GitOps syncs the chart. A person still makes the
workspace and the projects in Plane at the first sign-in, and stores the bot's token in the
secret store where the chart reads it; the command says so. The broker's own entry, which
says where it reads the token, comes from `render --target lab`.

**Linear** is hosted by Linear, outside the lab, so there is nothing to provision there. The
broker needs the key at `tickets.linear.token` and a way out to Linear's API; the command
prints that.

## Engine take

`bromigos business engine take FILE --to REF` brings a newer engine into the business's control repository. The command never depends on a checkout you have:

1. It says who it acts as (your `gh` login) and refuses before doing anything when that login may not push to the control repository.
2. It resolves REF (a branch, a tag or a commit) to the engine's full commit, and fetches the engine's archive of that commit into an empty directory.
3. It clones the control repository fresh and runs the engine's own `scripts/engine.py take` there. Which files are the engine's and which are the business's is the engine's to say: the business's settings, schedules and its own tests stay as they are, and the copy records the commit in `.engine.json`.
4. It adds the settings the copy lacks. It renders the manifest's `business.yml` and `policy.yml` (as `render` does), and compares each with the clone's file after the engine's take. Every key the rendered file has and the clone's file lacks is added, at any depth, even when its value is one the engine would assume anyway. A key the file already has keeps its value: where that value differs from the manifest's, the pull request lists it and leaves it. The file's other lines, its comments among them, stay as they were. A control repository with no such file gets the rendered file whole; a file of comments only keeps its comments, with the rendered file after them. A mapping written on one line, like `scope: {include_public: true}`, is compared like any other, but a key missing under it can't be added safely: the command names it and stops, and nothing is pushed. A settings file that is a link, or not a plain file, stops the command too, before anything is written.
5. It opens one pull request on a branch `engine/<commit>`, with the engine's files and the added settings in one commit, and reads it back: its state and head. When the engine has nothing new but settings are missing, the pull request holds only the settings. The control repository's CI runs the whole suite there.

The engine's take runs on the fresh clone before any setting is added, so its own checks in the copy (step 3) see the settings as they were. The pull request's CI checks the added settings.

`--engine OWNER/NAME` names the engine's repository (default: the manifest's `engine.source`); `--control-repo OWNER/NAME` overrides the manifest's. `--check` stops after step 4, says which settings it would add, and changes nothing. A business with `engine.form: external` has nothing of ours to take. Exit 0 taken (or nothing to take or add), 1 a check failed in the copy, 2 refused or couldn't be read.

**A first take, into an empty repository.** A control repository just made (the personal
space's, by `setup control-repo`) has no commit and no branch, so there is nothing to open a
pull request against. The take sees that (`gh api repos/OWNER/NAME/branches` is empty), writes
the manifest's `business.yml` and `policy.yml` into the fresh clone first (the engine's take
refuses a directory without `business.yml`), runs the engine's take, and pushes that one
commit to the default branch. Then it sets the repository variables the manifest renders, and
`CI_RUNNER` (the lane, so the copy's own CI runs there), and makes the `agents` and
`agents-write` environments, each limited to the default branch. It reads both first, on every
page of the repository's environments, and changes nothing at all (no push, no variable) when
one exists with any other rule, when GitHub's answers disagree, or when GitHub shows the
repository no environments (a plan without them, or a login that can't see them): the agents'
App secrets live there, so the fleet can't run without them. After its writes it reads both
again, and the take isn't done, and never switches on, unless each is the default branch alone.
`--check` reads them too and says a refusal. The switch (`--switch-on`) reads the repository's
default branch, its tick and both environments itself before it changes anything, and refuses
unless each is as it must be; a dry run (`--check --switch-on`) predicts no switch. `AGENTS_ENABLED`, the kill switch, is
left off unless you ask for it (below). A repository with commits is never pushed to directly,
with one exception: a repository whose every commit is a first take of this command's (its setup
never finished, for example because the engine's checks failed). Running the same command again
finishes it the same way: the next commit goes on top of the first take's, on the default
branch, and the variables and the environment are set again. With nothing left to add, it pushes
nothing and only sets them. Only the default branch's commits count: a pull request an older take
opened meanwhile (on `engine/<commit>`, titled `Engine: take …`) doesn't make the setup look
finished. Once the setup is finished, the command closes those pull requests with a comment and
deletes their branches. Nobody else's pull request is touched, and a close GitHub refuses is
reported without undoing the setup.

A first take, and its rerun, also makes the business's own folders that the engine's checks read
when the repository has none: `schedules/`, empty (a `.gitkeep`), since the engine's
`plan --check` loads it. A space whose jobs run in the lab has no schedules of its own, and an
empty folder is what says so.

`--to` names the engine's commit, never the control repository's branch: the take always lands
on the repository's own default branch (on a personal account, often `master`, and the lab's
broker expects that branch), and the command says which.

**Switching it on: `--switch-on`.** Until the kill switch is on, no tick runs: nothing reaches the
lab's broker, and the space's status feed stays empty. `--switch-on` is the last step of a
space's setup, in the same command: once the default branch carries the engine (a first take
just pushed, or there was nothing left to take), it sets `AGENTS_ENABLED` to `true`, starts one
tick on the default branch (`gh workflow run tick.yml`), waits for that run (`--wait SECONDS`,
default 900; `0` starts it and returns) and says how it ended, with the tick's step that leaves
the status feed with the lab's broker. A take that opened a pull request switches nothing on:
the default branch carries that engine only once it is merged, so merge it and run the command
again. A default branch without `.github/workflows/tick.yml` is refused with nothing changed.
When GitHub refuses the dispatch, the switch stays on and GitHub's own schedule starts the tick
within ten minutes. Exit 1 when it was not switched on, or the tick it started failed or left
no feed with the broker.

```bash
bromigos business engine take personal --to main --switch-on   # the personal space, from empty to ticking
```

**A company id instead of FILE.** `bromigos business engine take personal --to main` reads
`business/manifests/personal.yaml` from the lab repository (bromigos's own copy, fetched newest;
`--lab-repo PATH` for a checkout of yours).

**No App.** `github.agent_app` may be left out: the control repository's jobs then act with the
workflow's own token, which reaches that repository alone, as `github-actions[bot]`. The render
writes `bot_login: "github-actions[bot]"` and the variable `AGENT_APP=none` instead of
`AGENT_BOT_USER_ID`. It suits a space with no code of its own, such as the personal space
(`repos.exclude: ["*"]`). `lab.broker_url` names the business's own account broker
(`AGENT_BROKER_URL`) when it isn't the lab's first one.

## Owner steps

Some steps only an owner of the business's GitHub organisation (or, for a control repository on
a person's own account, that person) can take, on GitHub's own pages.
`bromigos business setup FILE STEP` guides each one: it says who it acts as (your `gh` login,
refused unless you are an owner of the organisation), checks what is there, opens the exact
page, waits for you, then reads GitHub again to see that it was done. Nothing is taken on trust.

**`control-repo`**: the business's control repository (`github.control_repo.name`, private, in
the organisation).

1. When `gh api repos/ORG/NAME` finds no repository, it prints the clicks and opens GitHub's
   new-repository page filled in (`https://github.com/new?owner=ORG&name=NAME&visibility=private`):
   Owner ORG, the name, **Private**, no README, `.gitignore` or licence, **Create repository**.
2. It reads GitHub until the repository is there. A public one is refused, with the clicks that
   make it private; one owned by another account is refused too.
3. It adds the organisation's id (`github.org_id`), the repository's id
   (`github.control_repo.id`) and its default branch to the manifest where it lacks them, as
   strings. It says, and doesn't change, a value there that differs. A manifest that lacks only
   those two ids is accepted for this step. Then `bromigos business engine take FILE --to REF`
   fills the repository with the engine as a pull request.

Without a manifest: `bromigos business setup control-repo --repo OWNER/NAME [--check] [--json]`,
the same guided steps, then it prints the repository's id, its owner's id and its default
branch (with `--json`, one object on stdout: `ok`, `repository`, `id`, `owner_id`,
`default_branch`, `private`; the guided words go to stderr), for the lab's pull request to
name.

### A control repository on your own account

The personal space's control repository is on its owner's own GitHub account, not in a
company's organisation: nothing personal goes in a company's organisation. It is made the same
way, without a manifest, by that person (`gh` signed in as the account itself):

```bash
bromigos business setup control-repo --repo you/personal-ghosts
```

1. `Acting as you (the repository's owner: your own account) with your own gh login.` A
   repository on someone else's account is refused: only that account can make it.
2. A repository that is already there goes straight to its checks (private, owned by the
   account). One that isn't opens `https://github.com/new?owner=you&name=personal-ghosts&visibility=private`,
   as above.
3. An account has no organisation-level runners, so the repository has its own: the lab's lane
   registers them with a **runner App on your account**, installed on that one repository. A
   company's App can't serve it: such an App is private to its organisation, and a public one
   would put a company's App on a person's account. The step reads your account's installed Apps
   (`gh api user/installations`); when the App isn't there it opens GitHub's new-App page on your
   account (`https://github.com/settings/apps/new?...`), filled in: private, no webhook, exactly
   **Administration: read and write** and **Metadata: read** (what a repository's runners need
   and nothing else), named `<login>-<company>-runners` (`--app` for another name). You press
   **Create GitHub App** and generate a private key. Then it opens the App's install page with your
   account and the repository picked
   (`https://github.com/apps/SLUG/installations/new/permissions?suggested_target_id=ACCOUNT_ID&repository_ids[]=REPO_ID`):
   **Only select repositories**, that one, **Install**.
4. It reads the installation back: both permissions, and that one repository alone. An App on
   **All repositories** is refused, with the clicks that narrow it: its administration
   permission is for the one repository. When GitHub won't list the installations for your gh
   login, it asks for the App ID and the installation's number as GitHub showed them.
5. The App's id, installation and key go to Vault as for `runner-app`
   (`secret/homelab/arc/<company>`, `--vault-path` for another; `--company`, default `personal`),
   with your own Vault login, the key as a file argument, never printed.
6. It prints what the lab's lane names: `githubConfigUrl: https://github.com/you/personal-ghosts`
   (a repository-level scale set) and `githubApp.vaultPath`, beside the repository's ids for its
   broker. `--json` adds `runner_app` (`slug`, `app_id`, `installation_id`, `vault_path`).

`--check` reads all of it and changes nothing (exit 1 while something is missing). The
personal space's mail and schedules stay in the lab; the repository holds the engine and its
settings only.

**`runner-app`**: the App the business's runner lane registers with (`github.runner_app`, when
it isn't the lab's shared one).

1. When no App of that slug (default `<id>-runners`) is installed on the organisation, it opens
   GitHub's new-App page filled in: private, no webhook, and exactly two permissions,
   self-hosted runners: write and metadata: read. You press Create, generate a private key (your
   browser saves the `.pem`), and install the App on the organisation.
2. It reads the organisation's installations until the App is there with both permissions. One
   it lacks goes through `app-permission` (below).
3. It finds the key GitHub offered in your downloads folder (`--from DIR`), newest first and
   only one saved during this run, and writes the App's id, installation and key to the Vault path
   `github.runner_app.secret` names (`vault kv put`, with your own Vault login; the key goes as
   a file argument, never printed), as the three keys the lane reads (`github_app_id`,
   `github_app_installation_id`, `github_app_private_key`). A path that has a version already is
   replaced only on your yes. Then it reads the path's metadata to see the new version, and offers
   to delete the downloaded key.
4. It adds the App's `slug`, `app_id` and `installation_id` to the manifest where it lacks them.
   It says, and doesn't change, a value there that differs. A manifest that lacks only those three
   is accepted for this step. Then `render --target lab --diff` and the lab's pull request.

**`app-permission`**: an App of the organisation lacks a permission (`--app SLUG`, default the
runner App; `--permission NAME=LEVEL`, repeatable, default
`organization_self_hosted_runners=write`). It opens the App's permissions page, then the
organisation's installation page, where the change must be accepted, and reads the
installation until GitHub reports it.

`--check` says what is there and what isn't, and changes nothing (exit 1 when something is
missing). Exit 0 done, 1 missing (with `--check`) or a manifest value that differs, 2 a bad
manifest, 3 refused or stopped (run it again to carry on), 4 GitHub or Vault didn't answer.

## Adopt

`adopt` reads a business that was set up by hand, and writes its manifest. It reads:

- **The control repository**, through `gh api` and your own gh login. GET requests only:
  the repository (its ids and default branch), `business.yml` and `policy.yml` on that
  branch, the repository variables, the environments' names, and the organisation's App
  installations, to find the agents' App ids. Listing installations needs an org owner's
  login. Without one, adopt says which ids to fill in.
- **The lab repository**, from the checkout you name: the lane's values, its Argo CD
  application and the broker's entry (and, from that entry, where the Plane token is).
- **The secret store's metadata**, never a value. For each `vault:` reference it asks
  KV version 2's metadata endpoint whether the path exists, its version and when it
  changed. `--secrets auto` uses this machine's Vault connection if it has one, and the
  `vault` command with your login otherwise. `cli`, `store` and `off` choose one, or
  none. `secretstore.ref_metadata()` does the asking. It never reads a `data/` path.

Without `--control-repo`, adopt reads only the lab half, and writes a manifest with
`form: external`.

A hand-made business never wrote some facts down, such as its owners or its engine's
version. Adopt fills them with defaults and lists each one at the top of the manifest.
Read that list before you trust the manifest. Then prove it:

```bash
bromigos business render example-co.yaml --diff --control-repo example-org/agents --lab-repo ~/src/lab
```

## Diff

`render --diff` reads what's live the way `adopt` does, renders the manifest, and prints
one unified diff per file. It compares meaning, not layout:

- both sides are parsed, and written out again with sorted keys and no comments;
- `business.yml` gets the engine's defaults filled in on both sides, so a live file that
  spells out a default and a render that leaves it out are equal;
- only this business's entry in the broker's values is compared;
- variables are compared as `NAME=value` lines. The run-time ones are shown but never
  count.

Lines starting `-` are live, and lines starting `+` are what rendering would make.

## The code

| File | What it does |
|---|---|
| `homelab/bin/bromigos-business` | The command. `bromigos business …` runs it. |
| `business/manifest.py` | Loads and checks a manifest, and fills in its defaults |
| `business/manifest.schema.json` | The JSON Schema |
| `business/render_github.py` | The GitHub half. Pure: no input or output. |
| `business/render_lab.py` | The lab half. Pure, except `read_site()`, which reads a lab repository's conventions. |
| `business/adopt.py` | Reads a live business |
| `business/diff.py` | Compares a render with what's live |
| `business/provision.py` | What a business's trackers need in its lab (`provision tickets`). Pure, except writing the block into a checkout. |
| `business/yamltext.py` | Strict YAML reading, and a writer that both PyYAML and the control repository's reader accept |
| `business/cli.py` | The subcommands |

The files under `business/` are in `homelab/lib/bromigos_homelab/`. The tests are in
`homelab/tests/test_business.py`. Their expected renders are in
`homelab/tests/golden/business/`. A stand-in `gh` and a fixture lab repository are in
`homelab/tests/fixtures/business/`. To rewrite the expected renders after a deliberate
change:

```bash
cd homelab
BROMIGOS_UPDATE_GOLDEN=1 PYTHONPATH=lib python -m unittest tests.test_business
```

`adopt` reads `tickets` from the control repository's `business.yml`, and the Plane token's
place from the broker's entry. Where Linear's key is, and what to provision, aren't recorded
there: adopt guesses and notes them.

> **Planned.** `bromigos business create` will set up a new business from its manifest:
> the GitHub half first, then the lab half, the accounts and the connections. It isn't
> built yet.
