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

> **It only reads, except for three commands.** `provision tickets` writes to your lab
> repository: an edit of your copy of it, or a pull request. `engine take` opens a pull
> request in the control repository. `setup` guides you through GitHub's own pages, then
> writes the App it made to your secret store and its ids to your manifest
> ([below](#the-github-steps-only-an-owner-can-take)). Nothing is applied to your cluster until
> you merge. `--out` writes files to a folder on your computer, nothing more.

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

A new, empty control repository (your own space's) gets its first commit straight on its
default branch instead. Add `--switch-on` to finish the setup in the same command: it turns
the space on, starts its first tick, waits for it and says whether its status reached your
lab.

```bash
bromigos business engine take personal --to main --switch-on
```

A control repository that's still empty, such as your personal space's just after you made
it, has nothing to open a pull request against. The first take puts your manifest's settings
and the engine in one commit on its default branch, sets the repository's variables, and makes
its `agents` environment. It says `… was empty: the first commit is on main`. Its kill switch
stays off.

Give a company id instead of a file to use its manifest from your lab repository:

```bash
bromigos business engine take personal --to main
```

## The GitHub steps only an owner can take

A few steps happen on GitHub's own pages, and only an owner of the business's GitHub
organisation can take them. `bromigos business setup` guides you through each one. It opens
the right page, waits while you work there, then reads GitHub again to see that it was done.

You need:

- `gh` signed in as an owner of the organisation (`gh auth login`), or as your own account for
  your personal space's repository.
- For `runner-app` and your personal space's repository, the `vault` command signed in to your
  lab's Vault (`vault login`). It writes with your own login.

### Make the control repository

A business's ghosts run from a private repository in its organisation, the *control
repository*, named by `github.control_repo.name` in the manifest. See whether it's there:

```bash
bromigos business setup example-co.yaml control-repo --check
```

Then make it:

```bash
bromigos business setup example-co.yaml control-repo
```

1. It prints `Acting as … (an owner of …) with your own gh login.`
2. If the repository isn't there, GitHub's new-repository page opens, filled in. Check that
   **Owner** is the organisation and the name is the manifest's, choose **Private**, leave the
   README, `.gitignore` and licence off, and press **Create repository**. Then press Enter. It
   reads GitHub until the repository is there.
3. A public repository is refused: make it private (**Settings**, **Danger Zone**,
   **Change visibility**, **Make private**), then run the step again.
4. It adds the repository's id, the organisation's id and the default branch to your manifest,
   then ends with `Done. Next:` and the `engine take` that fills the repository.

With no manifest, name the repository instead:

```bash
bromigos business setup control-repo --repo example-org/agents
```

It takes the same steps, then prints the repository's id, the organisation's id and the
default branch. `--json` prints them as one JSON object.

### A control repository on your own account

Your personal space keeps its control repository on your own GitHub account, not in a
company's organisation, so nothing personal sits with a company. Sign `gh` in as your own
account, then name the repository:

```bash
bromigos business setup control-repo --repo you/personal-ghosts
```

1. It prints `Acting as you (the repository's owner: your own account) with your own gh login.`
2. If the repository isn't there, GitHub's new-repository page opens with your account as
   **Owner**. Choose **Private**, leave the README, `.gitignore` and licence off, and press
   **Create repository**. If it's already there, it goes straight to its checks.
3. Your account has no organisation runners, so the repository gets its own runner App. GitHub's
   new-App page opens on your account, filled in: private, no webhook, **Administration: read
   and write** and **Metadata: read**. Press **Create GitHub App**, then under **Private keys**
   generate a private key (your browser saves a `.pem` file). Press Enter.
4. The App's install page opens with your account and the repository picked. Choose **Only
   select repositories**, keep just that one, and press **Install**. Press Enter.
5. It reads the App back. It must reach that one repository alone: **All repositories** is
   refused, with the clicks that narrow it.
6. It writes the App's id, installation and key to your lab's Vault (`secret/homelab/arc/personal`)
   with your own `vault` login, then offers to delete the downloaded key.
7. It prints the repository's ids and the lab's lane settings (`githubConfigUrl` and the Vault
   path), and ends with `Done. Next:`.

`--check` says what is there and changes nothing. `--app NAME` names the App if GitHub says its
name is taken.

### Make the runner App

Run this when a business's lane needs its own GitHub App to register its runners, instead
of the lab's shared one. See what is there first:

```bash
bromigos business setup example-co.yaml runner-app --check
```

It says who you are acting as, then marks each part: `●` when it's there, `○` when it
isn't. The parts are the App on the organisation, its two permissions, and its keys in
Vault. The last line is `Checked only: nothing was changed.`

Then run it for real:

```bash
bromigos business setup example-co.yaml runner-app
```

1. It prints `Acting as … (an owner of …) with your own gh login.`
2. If the App isn't there, GitHub's page to make it opens, filled in. Do three things there:
   - Press **Create GitHub App**.
   - Under **Private keys**, generate a private key. Your browser saves a `.pem` file.
   - **Install App** on the organisation.

   Then press Enter. It reads GitHub until the App is there.
3. If the App lacks a permission, it opens the page to add it, as `app-permission` does
   (below).
4. It finds the key file in your downloads folder and writes the App's id, installation and
   key to the place in Vault your manifest names. The key is never printed. If Vault already
   has something there, it asks before it replaces it. It reads Vault back and prints the new
   version.
5. It offers to delete the key file from your computer. Vault keeps the key.
6. It adds the App's name and ids to your manifest, then ends with `Done. Next:` and the
   `render --diff` to run. Make the lab's pull request from that, and merge it.

If your manifest says the lane uses the lab's own runner App, it says there's nothing to set
up.

### Give an App a permission it lacks

When an App of the organisation needs a permission it doesn't have:

```bash
bromigos business setup example-co.yaml app-permission
```

It checks the runner App for self-hosted runners: write. `--app` names another App, and
`--permission NAME=LEVEL` another permission. You can repeat `--permission`. It opens two
pages:

1. The App's permissions page. Set what it names, then **Save changes**.
2. The organisation's page for the App. Choose **Review request**, then **Accept new
   permissions**.

Press Enter. When GitHub reports the new permission, it prints it with a `●`.

### If a step stops

Each step says why it stopped. Run it again to carry on. It does only what is still missing.

- **gh isn't signed in.** Run `gh auth login`, then the step again.
- **You aren't an owner of the organisation.** Ask an owner to run the step.
- **GitHub doesn't show it yet.** Finish the step on GitHub's page, then press Enter again.
- **No private key in your downloads folder.** It prints the App's page. Generate a key there
  and press Enter. If your browser saves files elsewhere, add `--from` and that folder. When
  it has just made the App, it only takes a key saved during this run.
- **Vault refused the write.** Sign in with `vault login` as someone who may write that
  place, then run the step again.
- **The manifest says otherwise.** A `▲` line names a value in your manifest that differs
  from what GitHub says. It never changes that value. Correct it in the manifest yourself.
- **No App of that name is installed.** Make it with `runner-app` first, or check `--app`.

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
- `setup` exits 0 when done, 1 when something is missing (with `--check`) or the manifest
  says otherwise, 2 for a bad manifest, 3 when refused or stopped, and 4 when GitHub or
  Vault didn't answer.

The file's format, every key and what each command reads are in the contributor docs:
[business manifests](https://github.com/bromigos-org/bromigOS/blob/main/docs/business.md).
All the options are on the [Commands](commands.md#bromigos-business) page.
