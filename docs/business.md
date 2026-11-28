# Business manifests

A business manifest is one YAML file that describes one company whose coding agents run
as a fleet. `bromigos business` reads it and renders every other file that fleet needs.
This page covers the file's format, what each command does and what gets rendered. The
manual's [Business manifests](../manual/src/business.md) page explains how to use it.

This first version only reads. It checks manifests, renders files to the screen or to a
local folder, reads a business that was set up by hand, and compares. Nothing writes to
GitHub, a lab repository or a secret store.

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

**What's public.** The manifest, its schema, the loader, the renderers and the
`bromigos business` command are all in this repository. The things the rendered files
configure are not published yet: the fleet engine (the control repository's workflows),
the lane chart, and the account broker chart with its status mirror. `validate` and `render`
work without them. `adopt` and `render --diff` need a business that already runs on them.
The rendered files' formats below are those the engine and charts read today.

The same facts, such as the GitHub organisation, the lane's name and the control
repository's id, appear in several of those files. A business manifest holds each fact
once. The rendered files follow from it.

## The commands

| Command | What it does |
|---|---|
| `bromigos business validate FILE` | Check a manifest. Lists every problem at once, each with its path and line. |
| `bromigos business render FILE` | Print the files the manifest renders. `--out DIR` writes them under `DIR` instead. |
| `bromigos business render FILE --diff --control-repo OWNER/NAME --lab-repo PATH` | Compare the rendered files with what's live. Exit 0 when nothing would change. |
| `bromigos business adopt ID --control-repo OWNER/NAME --lab-repo PATH` | Read a business set up by hand and write its manifest. `--out FILE` writes it to a file. |

Every command takes `--json`. `render` takes `--target github`, `--target lab` or
`--target all` (the default). `--lab-repo PATH` is a local checkout of the lab
repository. It also tells `render` how that lab names and places things
([below](#what-belongs-to-the-lab)).

Exit codes are the same for all of them:

| Code | Meaning |
|---|---|
| 0 | Valid, rendered, or equal |
| 1 | Invalid, or different from what's live |
| 2 | Something couldn't be read, or the arguments were wrong |

The command needs PyYAML and jsonschema, which are optional parts of the `bromigos-lab`
package:

```bash
sudo pacman -S --needed python-yaml python-jsonschema
```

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
| `engine` | The fleet's engine. `form: engine` is ours; `form: external` is the business's own, and only the lab half is rendered. | `form` only |
| `lab` | Where its jobs run. Leave it out for a business without a lab. `profile: hosted` is planned, and renders nothing yet. | `lane`, `timer`, `broker` |
| `accounts` | Which subscription accounts the fleet uses | no |
| `models` | The model gateway, the reviewers and the agents' model. `gate` lists the gate model first, then up to three fallbacks. | yes |
| `review` | High-risk paths (the engine's defaults, plus `add`), whether AI approvals count, outside checks that must pass | `high_risk_paths` |
| `limits` | Agent runs at once, and the heartbeat's interval in minutes | yes |
| `policy` | Any mapping. Rendered as it is, to the control repository's `policy.yml`. | yes |
| `commits`, `connections`, `records`, `data`, `budgets` | Commit attribution, outside services, the business's own storage, where customer data may go, spending limits | no |
| `brodec` | The business's colour and machines in the optional messenger app | no |
| `desktop` | Where the desktop reads the fleet's status: `github` or the lab's `mirror` | no |

"No" means the key is checked but nothing is rendered from it yet. Later versions render
those keys too.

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

## What gets rendered

### The GitHub half

For `form: engine`, three things:

- **`business.yml`**, in the control repository's format. Its reader is strict and takes
  a subset of YAML: mappings, lists of plain values, strings, whole numbers, `true` and
  `false`, two spaces per level. The renderer writes only that subset. What the manifest
  doesn't hold, such as the other limits, the labels and the merge method, is left to the
  engine's own defaults.
- **`policy.yml`**, from `policy`, when it isn't empty. Written in the same subset, so a
  policy can't hold lists of mappings or empty values.
- **Repository variables and environments.** `AGENT_BOT_USER_ID`, and with a lab
  `AGENT_LANE`, `AGENT_TIMER` (with `lab.timer`) and `AGENT_BROKER_URL` (with
  `lab.broker`). The environment `agents`. `AGENTS_ENABLED`, `AGENT_ACCOUNT_COUNT` and the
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
| one entry under `businesses:` in `helm/agent-broker/values.yaml` | With `lab.broker`: which control repository's workflows the account broker answers, by numeric ids |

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

## Adopt

`adopt` reads a business that was set up by hand, and writes its manifest. It reads:

- **The control repository**, through `gh api` and your own gh login. GET requests only:
  the repository (its ids and default branch), `business.yml` and `policy.yml` on that
  branch, the repository variables, the environments' names, and the organisation's App
  installations, to find the agents' App ids. Listing installations needs an org owner's
  login. Without one, adopt says which ids to fill in.
- **The lab repository**, from the checkout you name: the lane's values, its Argo CD
  application and the broker's entry.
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

> **Planned.** `bromigos business create` will set up a new business from its manifest:
> the GitHub half first, then the lab half, the accounts and the connections. It isn't
> built yet.
