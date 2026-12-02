# Plane in your lab

Plane is an open-source project tracker made by Plane Software. It has work items, cycles,
modules, pages, a REST API and webhooks. You can run its free Community Edition in your lab.
Then your founders can hand work to your [ghosts](ghosts.md), your business's coding agents,
straight from Plane, without opening GitHub.

This page covers what bromigOS sets up in Plane and what you set up yourself. It also covers
the tracker's bot member, the path a work item takes to a ghost, and what Plane's licence
asks of you.

> **What bromigOS does, and what it doesn't.** bromigOS doesn't install Plane, and it
> doesn't ship any of Plane's code. You run Plane in your lab yourself, from Plane's own
> self-hosting instructions in [its repository](https://github.com/makeplane/plane).
> bromigOS sets up what your ghosts need inside Plane: a bot member, its projects and their
> labels. `bromigos business provision tickets` writes those settings into your lab
> repository, as a pull request. Your lab's Plane chart applies them. bromigOS doesn't
> publish that chart yet.

A *chart* here is the Helm package your lab deploys Plane from. Your *lab repository* is the
Git repository your lab deploys everything from: merge a change there, and the lab applies it
on its own.

## What you need

- Plane running in your lab, deployed from a chart in your lab repository at `helm/plane/`.
  The chart must carry a Job that reads the `ghostsBot` block in its `values.yaml`
  ([The bot member](#the-bot-member) says what that Job does).
- A [business manifest](business.md) for the business whose ghosts will take the work.
- Your lab's account broker. It's the service in your lab that holds the tracker's key for
  your ghosts, so the key is never on GitHub or on a machine that runs a model.
- A copy of your lab repository on your computer, and the `gh` command signed in to GitHub
  (`gh auth login`), to open the pull request.

## Make the workspace in Plane

bromigOS can't do this step. Plane makes its first account and workspace only through its
own sign-in.

1. Open Plane's instance admin page (`/god-mode` on your Plane's address) and create the
   admin account. Plane offers to collect anonymous usage data here. Untick it if you
   don't want that.
2. Sign in to Plane as that admin and create the workspace. Note its short name in the
   address, such as `example`. That's the workspace's *slug*.
3. Create the projects your ghosts will work in. Note each project's identifier, the
   capital letters before an item's number, such as `EXA` in `EXA-12`.
4. Invite your founders from the workspace's settings, under Members.

## Describe the tracker in the manifest

Add a `tickets` section to the business manifest:

```yaml
tickets:
  plane:
    workspace: example
    ready_label: ghost-ready
    projects:
      EXA:
        default_repo: ""
    token: "vault:<mount>/<path>#<field>"
    provision:
      bot: ghosts
      repo_labels: [app, site]
```

Replace:

- `example` with your workspace's slug.
- `EXA` with your project's identifier. List up to ten projects.
- `<mount>/<path>#<field>` with where your lab's secret store keeps the tracker's key: the
  mount, the path and the field. The key itself never goes in the file.
- `ghosts` with the bot member's name, if you want another. `ghosts` is the default.
- `app, site` with the short names of the repositories your ghosts may work in. Each one
  gets a `repo:<name>` label in every project.

`default_repo` is where an item without a `repo:` label goes. Leave it `""` to send such
items nowhere. The manifest needs `lab.broker: true` for any tracker.

Check the file before you go on:

```bash
bromigos business validate example-co.yaml
```

Every other key, such as how many items may be open at once and which state an item moves to
for each event, is in the contributor docs:
[tickets](https://github.com/bromigos-org/bromigOS/blob/main/docs/business.md#tickets).

## Set up the bot member

One command writes the bot member, its projects and the labels into your lab repository, as a
pull request:

```bash
bromigos business provision tickets example-co.yaml --lab-repo ~/src/lab --pr
```

Replace `example-co.yaml` with your manifest and `~/src/lab` with your lab repository's
folder. The folder must have no uncommitted changes.

The pull request changes one block of `helm/plane/values.yaml`, the `ghostsBot` block. Every
other line of the file stays as it was. For the manifest above, the block reads:

```yaml
ghostsBot:
  enabled: true
  workspace: example
  username: ghosts
  displayName: ghosts
  projects: [EXA]
  readyLabel: ghost-ready
  repoLabels: [app, site]
```

Read the pull request, then merge it. Your lab applies it on its own. Don't edit the block by
hand. Change the manifest and run the command again.

Other ways to run it:

| Command | What happens |
|---|---|
| `bromigos business provision tickets example-co.yaml` | Prints the block and what's left to do. Changes nothing. |
| `… --lab-repo ~/src/lab --write` | Edits your copy of the lab repository. You commit it. |
| `… --out rendered` | Writes the block to a file in the `rendered` folder. |

If your lab repository has no `helm/plane/values.yaml`, the command stops and says the lab
has no Plane chart there.

## The bot member

The bot member is the account your ghosts write in Plane as. Their comments, links and state
changes show under its name, not under a founder's.

After every sync, your lab's Plane chart runs a Job that reads the `ghostsBot` block. It:

- makes the bot member, a Plane bot user. A bot user can't sign in. It acts only through its
  API token.
- adds the bot to the workspace and to each project in the block, as a member.
- makes the `ghost-ready` label and a `repo:<name>` label for each repository in each
  project, when they're missing.
- gives the bot exactly one API token: the value in your lab's secret store.

The token is yours to make. Store it in your lab's secret store where the chart reads it. Give
the account broker the same value, at the place the manifest's `token` names. The
provisioning command reminds you of both.

To change the token, put a new value in both places. The old one stops working after the
chart's next sync.

## Hand a work item to a ghost

Once the bot member exists and the broker holds its token, a founder hands an item over in
Plane:

1. Write the item so that someone with no context could do it and tell when it's done.
2. Add one `repo:<name>` label for the repository the work is in. You can skip this in a
   project that has a `default_repo`.
3. Add the `ghost-ready` label.

Then:

1. The account broker reads the ready items for your ghosts. Only the broker uses the token.
2. A ghost takes the item as a GitHub issue in that repository, and works on it like any other
   issue.
3. The item hears back, as comments from the bot member: the pull request, the merge, or
   anything only a person can decide. Its state moves on as the work does.

The item stays in Plane. Your founders never need to open GitHub. In `bromigos ghosts`, the
session for a Plane item has an address such as `plane:EXA-12`
([Look at one session](ghosts.md#look-at-one-session)).

## Plane's licence (AGPL-3.0) and what it asks of you

> **This isn't legal advice.** It's a plain summary of a licence, to help you see when it
> applies. Read the licence itself, and ask a lawyer about your own case.

Plane's code belongs to Plane Software, Inc. and its contributors. They license it under the
GNU Affero General Public License, version 3 only (SPDX: `AGPL-3.0-only`). The full text is
[LICENSE.txt](https://github.com/makeplane/plane/blob/preview/LICENSE.txt) in Plane's
repository. This section is about Plane Community Edition, the edition in that repository.

bromigOS's own code is under `MIT OR Apache-2.0`. bromigOS doesn't include or ship any of
Plane's code. It writes settings into your lab repository, and your lab runs Plane. So Plane's
licence covers Plane, and bromigOS's licence covers bromigOS.

### Running Plane as it comes

The licence gives you unlimited permission to run Plane unmodified (section 2). You may make,
run and copy it for yourself without conditions, as long as you don't give copies to others.

Running the images Plane publishes, with only the settings Plane offers changed, doesn't
change Plane's code. That's the usual case in a lab, and the licence asks nothing more of
you.

### If you change Plane's code

Changing Plane's own code makes your copy a *modified version*. Patching its source counts,
and so does running an image built from patched source.

If people use your modified version over a network, you must offer every one of them its
source (section 13). In detail:

- Offer it prominently, to all users who interact with it remotely. The licence says *all*
  users, not only people outside your business.
- Give access to the source from a network server, at no charge, in an ordinary way to copy
  software, such as a public Git repository.
- Offer the *Corresponding Source*: all the source needed to build, install, run and change
  your version, including the scripts that control those steps (section 1).

### If you give Plane to someone else

Giving someone a copy, such as its source or a built image, is *conveying* it. Letting someone
use Plane over a network, with no copy changing hands, isn't (section 0). When you convey
Plane:

- Keep its copyright and licence notices, and give them a copy of the licence (section 4).
- If you changed it, mark your changes and the date, and license the whole work under the
  AGPL. If Plane's interface shows legal notices, your version must show them too
  (section 5).
- If you give a built form, such as a container image, give its Corresponding Source with it
  (section 6).

### Before you offer Plane to others

If your lab hosts Plane for people outside your own business, such as clients:

1. Run Plane unmodified if you can. Then the licence asks nothing more of you.
2. If you run a modified version, publish its full source, at the exact version you run.
3. Link that source from inside your Plane, where every user can find it.
4. If you also give anyone a copy, follow
   [If you give Plane to someone else](#if-you-give-plane-to-someone-else).

The licence comes with no warranty (section 15).
