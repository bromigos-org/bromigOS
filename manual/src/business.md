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

> **This version only reads.** It never changes GitHub, your lab repository or your
> secret store. `--out` writes files to a folder on your computer, nothing more.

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

## For power users

- Every command takes `--json`.
- Exit codes: 0 when valid or equal, 1 when invalid or different, 2 when something
  couldn't be read.
- `adopt --secrets cli` asks Vault through the `vault` command and your login;
  `--secrets off` skips the check.
- Without `--control-repo`, `adopt` reads only the lab lane, for a business whose agents
  run on an engine of its own.

The file's format, every key and what each command reads are in the contributor docs:
[business manifests](https://github.com/bromigos-org/bromigOS/blob/main/docs/business.md).
All the options are on the [Commands](commands.md#bromigos-business) page.
