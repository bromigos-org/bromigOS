# Business manifests

If your coding agents work for more than one business, each business has settings in
several places: its control repository on GitHub, and its lane in your lab. A business
manifest is one file that holds those settings once. `bromigos business` checks it,
renders the other files from it, and compares them with what's live.

A *fleet* is a set of coding agents that work through one business's issues by
themselves ([Tasks from your coding agents](lab.md#tasks-from-your-coding-agents)). Its
*control repository* holds the fleet's settings and workflows. Its *lane* is the pool of
runner machines in your lab that runs only that business's jobs.

> **What's public, and what isn't yet.** `bromigos business` is part of bromigOS, and
> `validate` and `render` work on any manifest. The fleet it describes is not published
> yet: the engine that runs the agents (the control repository's workflows), the lane
> chart and the account broker live in their owners' own repositories. `adopt` and
> `render --diff` read a business that already runs on them, so without one they have
> nothing to read.

> **It only reads, except for one command.** `provision tickets` writes to your lab
> repository: an edit of your copy of it, or a pull request. Nothing changes GitHub's
> settings or your secret store, and nothing is applied to your cluster until you merge.
> `--out` writes files to a folder on your computer, nothing more.

## What you need

- The `gh` command, signed in to GitHub (`gh auth login`), for anything that reads a
  control repository.
- A copy (checkout) of your lab repository, for anything that reads the lab.
- PyYAML and jsonschema:

  ```bash
  sudo pacman -S --needed python-yaml python-jsonschema
  ```

## Start from a business you already have

If you set a business up by hand, `adopt` reads it and writes its manifest:

```bash
bromigos business adopt example-co --control-repo example-org/agents --lab-repo ~/src/lab --out example-co.yaml
```

Replace `example-co` with the business's short name, `example-org/agents` with its
control repository, and `~/src/lab` with your lab repository's folder.

Some facts were never written down by hand, such as who owns the business. `adopt`
fills them in with defaults and lists each one at the top of the file. Read that list
and correct the file.

`adopt` also checks that the secrets the business uses are in your Vault. It asks only
whether each one is there, and when it changed. It never reads a secret.

## Check that nothing would change

```bash
bromigos business render example-co.yaml --diff --control-repo example-org/agents --lab-repo ~/src/lab
```

Each file gets a line. A green dot means the file already matches the manifest. A red
cross shows the difference: lines starting `-` are what's live, and lines starting `+`
are what the manifest would make. "Nothing would change." at the end means the manifest
describes the business exactly.

Comments and layout don't count. Only what the files say does.

## Check a manifest

```bash
bromigos business validate example-co.yaml
```

It lists every problem at once, with the line it's on:

```text
example-co.yaml: not a valid business manifest
  ✖ engine.channel: must be one of canary, stable (line 21)
  ✖ limit: unknown key (line 41)
```

## See the files a manifest makes

```bash
bromigos business render example-co.yaml --lab-repo ~/src/lab
```

This prints the control repository's `business.yml` and `policy.yml`, the repository
variables, and the lab's lane files. To keep them, add `--out rendered`, and they're
written to the `rendered` folder. `--target github` or `--target lab` shows one half
only.

## Hand work to ghosts from your tracker

Your founders can hand an item to the business's agents, its *ghosts*, from the tracker
they already use, without opening GitHub. They put the label `ghost-ready` on it, and a
`repo:<name>` label saying which repository. A ghost works on it, and the item hears back:
the pull request, the merge, or anything only a person can decide. The item stays where it
is: a Linear issue stays in Linear, a Plane work item in Plane.

Say which tracker in the manifest's `tickets` section:

```yaml
tickets:
  linear:
    workspace: example-co
    teams: { ENG: {} }
    token: "vault:secret/lab/linear/example-co#api_key"
```

`token` says where your lab keeps the tracker's key. The key itself never goes in the file,
or anywhere on GitHub.

## Set up the tracker in your lab

For Plane in your lab, one command sets up the bot member the agents comment as, its
projects and the labels, as a pull request to your lab repository:

```bash
bromigos business provision tickets example-co.yaml --lab-repo ~/src/lab --pr
```

Read the pull request, then merge it. Your lab applies it on its own. Without `--pr`, the
command only shows what it would write. Before the first run, make the workspace and its
projects in Plane, and store the bot's key where your lab keeps secrets. The command
reminds you.

[Plane in your lab](plane.md) walks through it from the first sign-in, and says what Plane's
licence (AGPL-3.0) asks of you if you change Plane or offer it to others.

Linear is hosted by Linear, so there's nothing to set up in your lab. Your lab only needs
the key.

## Take a newer engine

```bash
bromigos business engine take example-co.yaml --to main --check   # what would change
bromigos business engine take example-co.yaml --to main           # a pull request in its control repository
```

It fetches the engine at that commit and copies only the engine's files: your settings, jobs
and tests stay yours. Then it adds the settings your manifest has and your control
repository lacks, and keeps every setting already there. Both go in one pull request, whose
checks run everything. `--check` lists the settings it would add.

## For power users

- Every command takes `--json`.
- Exit codes: 0 when valid or equal, 1 when invalid or different, 2 when something
  couldn't be read.
- `adopt --secrets cli` asks Vault through the `vault` command and your login;
  `--secrets off` skips the check.
- Without `--control-repo`, `adopt` reads only the lab lane, for a business whose agents
  run on an engine of its own.
- `provision tickets --out DIR` writes the lab's values to a folder; `--write` edits your
  lab repository's copy without committing.

The file's format, every key and what each command reads are in the contributor docs:
[business manifests](https://github.com/bromigos-org/bromigOS/blob/main/docs/business.md).
All the options are on the [Commands](commands.md#bromigos-business) page.
