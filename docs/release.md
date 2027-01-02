# Releasing bromigOS

## Jetson previews

Jetson Server has a separate experimental ARM64 Debian package. After its source is
reviewed and merged, run **Jetson Server** (`jetson.yml`) on `main` with a version such
as `0.1.0~jetson2`. It tests and builds the package, records the source commit and
publishes a GitHub prerelease tagged `jetson-v0.1.0-preview2`. The assets are the `.deb`,
`SHA256SUMS`, `INSTALL.md` and `BUILD.txt`. A repeat release needs a new preview number;
published files are not overwritten. The regular OS release and latest tag stay intact.
The download filename uses a hyphen in place of the Debian version's tilde, which
GitHub rewrites in uploaded asset names. The package metadata keeps the Debian version.

Pull requests and main pushes build downloadable CI artifacts without publishing a
release. The [Jetson guide](../manual/src/server-jetson.md) describes the supported
vendor platform and installation. Physical GPU and camera qualification remains pending.

## Desktop and Arch Server releases

A release is a version number, a tag, notes for the people who use bromigOS, and the
packages of that tag on a channel. bromigOS and VECTOR are released together: the same
version, tagged in both repositories, published to the same channel, with VECTOR's notes as
a section of bromigOS's.

Four workflows do it, all started from GitHub Actions; nothing is tagged by hand. A fifth,
**release-schedule**, starts release-prepare and release-promote on a schedule, so nobody has to
(below, "The schedule").

| Workflow | Started by | What it does |
|---|---|---|
| **release-prepare** | the schedule, or you (Run workflow) | picks the version, drafts the notes, opens the release PR |
| **release** | merging the release PR | checks the guard rails, tags both repositories, publishes, creates the GitHub Releases |
| **release-start** | a release that landed on our own git server | starts **release** for it ([below](#when-main-lives-on-our-own-git-server)) |
| **release-promote** | the schedule, or you (Run workflow) | makes a release candidate the stable release, without rebuilding |

The channels themselves (stable, rc, edge, dev) are in [update.md](update.md): every push to
main is on edge; a `vX.Y.Z-rcN` tag publishes the rc channel; a `vX.Y.Z` tag the stable one.

![How a change reaches a machine: the channels, the ISO and rollback](diagrams/release-channels.svg)

([diagrams/release-channels.mmd](diagrams/release-channels.mmd))

## The schedule

Releases go out by themselves (`.github/workflows/release-schedule.yml`, decided by
`tools/release/schedule.py`):

- **A release candidate every weekday morning** (Monday to Thursday at 7:00 Pacific
  standard time, 8:00 in summer; Friday at 13:00, after the stable step), when something
  merged to main in bromigOS or VECTOR since the last release and main is green in both
  (`release.py ci-green`, the release's own guard). It starts release-prepare with
  kind `rc` and the open candidate's version, else the next patch (both repositories' tags count): the next candidate of the
  coming version (`v0.1.10-rc2` after `-rc1`; `v0.2.0-rc2` after a `v0.2.0-rc1` started by
  hand; `v0.1.11-rc1` once 0.1.10 is stable). A run with dry run off goes from main only. The release PR lands through the merge
  line like any other pull request, and release.yml tags and publishes it as before.
- **Stable on Friday mornings** (10:30 Pacific standard time, 11:30 in summer): the newest
  candidate is promoted with release-promote once it has been out 48 hours (since its
  GitHub Release), and
  - it wasn't withdrawn (its GitHub Release's title doesn't say "withdrawn");
  - the rc channel wasn't rolled back since (packages.yml run by hand on an older tag, in
    either repository);
  - its own commit's CI is green, and main is green in both repositories;
  - the newest ISO build that publishes (the weekly edge ISO, or one started by hand) on
    main succeeded: the stable ISO is built by the same job, so a red one means a stable
    release without its installer;
  - no open issue in either repository is labelled `release-blocker` (one may name its own end, below);
  - no release workflow is running. release-promote, started by the schedule, checks all of
    this again just before it tags (its `recheck` input), so a blocker, a withdrawal or a
    rollback that comes while it waits still stops it.
- **Wednesday and Thursday hold the candidate for Friday.** One cut on Wednesday morning is published a few
  hours later, too young for Friday's 48 hours, and it would replace the one that is old enough. So from
  Wednesday on, no new one is cut when the newest candidate will have been out 48 hours by Friday's run. What
  merged meanwhile goes into Friday afternoon's candidate. When a check can't be read that day, it holds too.
  With no candidate Friday could promote, Wednesday and Thursday cut one as usual.

**To switch it off**, in one line each (`enable` switches it on again):

```bash
gh workflow disable release-schedule.yml -R bromigos-org/bromigOS   # no candidates and no stable by themselves
gh workflow disable ghost-package.yml -R bromigos-org/bromigOS      # bromigos-ghost stays where it is
```

A run that isn't due skips quietly: it passes, and says why in its summary and on the
**release schedule issue** (one open issue labelled `release-schedule`, kept up to date by
the workflow, with the latest candidate decision and the latest stable one; a stable
decision is also added as a comment). The reasons read like "nothing has merged since the
last release", "the release PR #730 is still open", "main isn't green: …" or "v0.1.10-rc2
has been out 30 hours; it needs 48". To hold the next stable release, open an issue
labelled `release-blocker`; close it to let the next Friday promote.

A blocker can end by itself. Put the end on a line of its own in the issue's text, in Pacific time:

```
Holds until: 2027-01-08 00:00 Pacific
```

From that moment it doesn't hold any more. The stable step says so in its decision and closes the
issue (in VECTOR's repository it stays open, without holding). The Wednesday and Thursday
runs already count with it: a blocker that ends before Friday's run doesn't stop the candidate from
being held for it. The issue holds until it is closed, as without the line, when the line can't be
read as one time, when there are two of them, or when the issue's author is neither a member of the
organisation nor a collaborator (anyone can write an issue here, and edit their own later).

Run it by hand from Actions, **release-schedule**, with **what** (`rc` or `stable`): a dry
run by default, it decides the same way, starts release-prepare or release-promote as their
own dry runs (release-prepare without PRs), and posts nothing. With dry run off it is the
scheduled run, on any day.

The lab's shift doctor watches the schedule too: when no release has come out for three
weekdays while merges wait, it files a ticket that says why, from this issue.

**bromigos-ghost follows ghost.** ghost releases itself on weekdays (its own
`release-schedule.yml`: it tags main's green head and publishes the GitHub Release). Here,
`.github/workflows/ghost-package.yml` looks every three hours on weekdays: when ghost's
newest release is newer than `packaging/bromigos-ghost/PKGBUILD`, it moves `_commit`,
`pkgver`, `pkgrel` and `sha256sums` to it (the archive's checksum taken twice) and opens
the pull request, with ghost's notes. When ghost pins another OpenCode, `bromigos-ghost-opencode`
moves to it in the same pull request. It is reviewed and lands through the merge line.

## Cutting a release candidate

By hand, when one shouldn't wait for the morning:


1. Make sure main is green (the release refuses otherwise).
2. Actions → **release-prepare** → Run workflow:
   - **version**: `patch`, `minor` or `major` (counted from the last stable release), or an
     exact `0.2.0`;
   - **kind**: `rc`;
   - **dry run**: off (leave it on to try the whole thing without a real PR: see "Dry runs").
3. A few minutes later there are two PRs: `release: v0.1.2-rc1` in bromigOS, and its VECTOR
   side in bromigos-org/vector. Read the bromigOS one: its description shows the notes as
   users will see them. Edit `manual/src/whats-new.md` on the PR's branch to change them.
   Leave the VECTOR PR alone: it lands by itself.
4. The bromigOS PR asks for its review itself (label `builder-review`): approved and green, it
   goes through the lab's merge queue. It can be merged by hand too. Both squash it, so its own
   release commit never reaches main; the release then tags the PR's squash-merge commit on
   main, provided that holds every file the PR changed exactly as the release commit has them
   (`tools/release/release.py` `squashed_release`). The same goes for the VECTOR PR.
5. The **release** workflow then tags `v0.1.2-rc1` in both repositories, waits for the rc
   channel to be published, and creates the two GitHub Releases (marked pre-release).

Anyone on the rc channel (`bromigos channel rc`) gets it with `bromigos update`.

A second candidate for the same version is the same steps: release-prepare with `patch` and
`rc` gives `v0.1.2-rc2`, and its notes replace rc1's (they always cover everything since the
last stable release).

### When main lives on our own git server

bromigOS's main is moving to our own git server, which copies it to GitHub. Everything that
publishes stays at GitHub. A release is as deliberate as before: landing its pull request is
the yes to it.

The schedule goes on. Our git server looks at GitHub every ten minutes for the newest
`release/v*` and `packaging/bromigos-ghost-*` branch, and opens a pull request for it there,
which is reviewed and lands like any other. It takes a branch only when it is one commit on
main that changes nothing but a release's five files (or the PKGBUILD), and is less than two
days old. Stable is as before, since a promotion changes nothing on main.

- **release-prepare** pushes the `release/v0.1.2-rc1` branch at GitHub and opens no bromigOS
  pull request there: merging one at GitHub would stop the copy. It tells the two cases apart
  by who made main's newest commit. The text it wrote is in the run's summary. Running it again
  for the same version puts the new commit in the pull request that is open there. VECTOR's
  side is as before.
- **ghost-package** pushes its branch and opens no pull request at GitHub either, and pushes
  the same change at most once a day.
- **release-start** (`release-start.yml`) runs when the landed release reaches GitHub's main.
  It starts **release** with the release's tag and commit. A release merged at GitHub starts
  **release** by itself, and then release-start does nothing.
- It fails and starts nothing when it can't tell which of the two it was, or when the commit
  isn't one that release-prepare makes: more files than the five a release changes, two
  release commits in one push, or a tag that exists. Read its reason. When the release is
  right, run **release** by hand with the tag, the release commit as **ref**, and dry run off.

## Promoting a release candidate to stable

Actions → **release-promote** → Run workflow, with the candidate (`v0.1.2-rc2`; empty means
the newest) and dry run off. It tags `v0.1.2` on the very commits `v0.1.2-rc2` tagged, in both
repositories. The stable channel's publish then copies the rc channel's packages, signatures
and all, instead of building them again (packaging/ci/publish.sh, `PKGS_REUSE`): stable gets
exactly what rc users tested. The GitHub Releases reuse the candidate's notes, with a line
saying it was promoted unchanged.

Nothing is committed, so the notes installed on machines are the candidate's, word for word:
their date line still says "Release candidate 0.1.2-rc2", which the page explains.

Only the newest candidate of a version can be promoted.

If a promotion stops after tagging (say the stable publish failed and you re-ran its failed
job until it went green), run **release-promote** again with the same candidate: a stable tag
already on the candidate's commits is kept, and it carries on from there, skipping any GitHub
Release that exists. A stable tag on any other commit still stops it.

## Releasing straight to stable

release-prepare with **kind** `stable` makes a `v0.1.2` PR; merging it publishes the stable
channel directly. Use it for small fixes that don't need a candidate. The stable channel
still takes the packages main already built (edge) where they're the same build, and builds
only what isn't.

## What the notes contain

**For users** (`manual/src/whats-new.md`, one section per release, newest first):

- a one- or two-sentence summary;
- **Before you update**: anything to know or do first (a password prompt from a migration,
  a log out, a reboot). Usually "Nothing to do";
- **New**, **Improved**, **Fixed**, in plain words;
- **VECTOR**: VECTOR's own New, Improved and Fixed;
- **Known issues**: those of the newest release on the page, word for word, the open issues
  labelled `known-issue` in either repository, and limitations a commit states. "None known."
  when there are none. One stays in every later release until you take its line out of the
  newest release's section in `manual/src/whats-new.md`. Do that in the change that solves it.

They're drafted by the homelab's local model (the `qwen3.8-flash-next` alias, through the
homelab's LiteLLM) from git-cliff's grouping of every commit since the last stable release,
the commit bodies, the new migrations and the open known issues. It's a draft: the PR is the
review. They show up:

- in the manual, as the What's new page;
- on every machine, offline: bromigos-core installs the page, `bromigos whats-new` prints
  the newest release (`--all` for every one), and the first `bromigos update` after a new
  release ends with `== what's new: bromigOS 0.1.2 (bromigos whats-new)`;
- in the GitHub Release, with how to update, the links, and the checksums.

### Keep shipped changes in the next notes

Between releases, put reviewed user changes in `manual/src/whats-new.md`, inside
`<!-- unreleased: v0.1.2 -->` and `<!-- /unreleased -->` markers. Use the stable release
that these changes follow. Bullets under `### New`, `### Improved` and `### Fixed` go
straight into the next release notes. Wrap continuation lines with two leading spaces.
Link to the task guide for the full instructions.

The model gets those highlights as facts and drafts the other changes from every commit.
The tool then includes the reviewed items, so an older feature cannot disappear from a
long draft. The no-model fallback keeps every user-facing commit subject too.

Preparing the release removes the consumed highlights block from the manual. The release
manifest, `tools/release/current.json`, carries those items through later candidates of
the same release. A new stable baseline does not repeat them. Planned work stays outside these sections. In
particular, add lab provisioning when its implementation merges, not when its design
or service catalogue changes.

**For developers** (`CHANGELOG.md`): every commit, grouped by area (Desktop, Core, Live
layer…; VECTOR's by Added, Changed, Fixed), with links. It's git-cliff's
(`tools/release/cliff.toml`), not edited by hand. VECTOR's repository keeps its own
CHANGELOG.md the same way.

**The version**: `core/Cargo.toml`'s workspace version (and `core/Cargo.lock`) becomes the
release's, so every bromigOS package's version starts with it (`0.1.2.r140.g…`); VECTOR's
`VERSION` file likewise for bromigos-vector. A release candidate already carries the final
version: `0.1.2` for `v0.1.2-rc1`, so the stable release is the same build.

### The privacy check

This repository is public, so every pull request and every push to main is read by
`tools/privacy/check_change.py` (`.github/workflows/privacy.yml`, the job "Nothing private in
the change"). It reads what the change adds, the new files' names, the commit messages, and the
pull request's title, text and branch name. It refuses private addresses, internal DNS names and token shapes, the hashed
words of `tools/privacy/private_words.py`, and the lab's own names from the `LAB_NAMES` secret.
Without that secret it fails rather than passes, except on a fork's pull request or
Dependabot's, which GitHub gives no secrets. It says where a finding is, never what it read.

CI reads a branch after it is already public. Before a push, run the same check yourself:

```sh
python3 tools/privacy/check_change.py origin/main HEAD --names <lab repository>/data/lab-names.txt
```

When it finds something, say it without the name, replace the branch with fresh commits on main
(a commit on top leaves the old one in view), and correct the pull request's text. A made-up
address in a test can end its line with `privacy: allow`; that never excuses a name.

### What the notes may not say

The generated text goes through the same privacy guard as the rest of our repositories
(`tools/release/privacy_guard.py`, VECTOR's copy of the dotfiles' guard: private addresses,
internal host names, token shapes, and the lab's own names from the `PRIVACY_PATTERNS`
secret), and through rules of its own (`tools/release/guard.py`): no internal project
names, no other distribution named, no names or e-mail addresses of the commits' authors,
no cluster service names. The model's input has those removed already; a
draft that still says one is sent back to the model, and after four tries the run stops.
The changelog keeps each commit, but a subject that breaks a rule reads "(withheld by the
privacy check)" with its link. The release workflow checks the GitHub Release's text again
before it creates it.

## Guard rails

- **No release from a red main.** release-prepare checks that every workflow's newest
  finished push run on main is green, in both repositories. For a workflow whose scheduled
  runs are the same checks as its push runs (`CLEARED_BY_SCHEDULE` in
  `tools/release/release.py`: image pulls), a red push run counts as cleared by a later
  scheduled run on that commit or one after it on main, in which every job that failed
  succeeded. Runs by hand never clear one. Until 2026-12-21 one rate-limited push run of
  image pulls (2026-12-16) held every release, behind a day of green scheduled runs. A red
  scheduled run blocks nothing; its own watchers report it. image pulls also tries a
  rate-limited pull again after 30, 60 and 120 seconds, five minutes at most per run. Release waits for the merge
  commit's own runs, not for a scheduled one that began on it, and checks again before tagging. While it waits, its log names each
  run it waits on, how long that run has been going and its link. When it refuses, the
  run's summary says which workflow, job and step failed, the package being built, and
  the failing tests with their first assertion, so nobody has to open a log to know why.
- **Resuming a release that was refused.** Fix main, wait for its package build to go
  green, then run release.yml by hand with the release's tag and `ref` set to the fix's
  merge commit. An empty `ref` tags the commit that last wrote `tools/release/current.json`,
  which doesn't have the fix.
- **Tags are on main.** The release commit has to be in main's history before it's
  tagged, and packages.yml (in both repositories) refuses to publish a tag that isn't on
  main, however it was pushed.
- **The package keys go to main's scripts only.** Every job that reads one runs on main, on
  a release tag whose commit is on main, or checks out main itself. A run by hand on another
  branch stops before the keys, since it would hand them to that branch's scripts.
  `tools/release/test_workflow_keys.py` holds every workflow to it. This doesn't stop a
  branch whose workflow file itself is changed; who may push one is GitHub's rule.
- **Nothing is tagged twice.** A version that exists in either repository can't be prepared
  or tagged again.
- **What was reviewed is what's tagged.** The tag goes on the PR's release commit, or on its
  squash-merge commit when that holds the PR's files (CHANGELOG.md, the version, the notes,
  `tools/release/current.json`) exactly as the release commit has them. A squash onto a main
  that moved since the release branch was cut also holds those later changes: the run's log
  names the merge commit it tagged (2026-12-21: v0.1.10-rc1, head 4c9f0f8, squashed as bed7c13
  on top of #718). Never whatever main has by the time it's merged; VECTOR's release commit has to be the one the
  PR names, on the commit its notes were drafted from.
- **The notes pass the privacy check** (above).
- **Stable isn't rebuilt from an rc.** A promotion copies the rc channel's signed packages;
  their signatures are checked on the way.

## How the two repositories move together

bromigOS's workflows drive both, with one fine-grained token (`RELEASE_TOKEN`); VECTOR's
repository needs no release workflow of its own.

1. release-prepare reads both histories, drafts both sets of notes, and pushes VECTOR's
   release commit (`VERSION`, its `CHANGELOG.md`) to a `release/vX.Y.Z` branch in vector,
   with a PR there for the record. bromigOS's release commit names that commit in
   `tools/release/current.json`.
2. When the bromigOS PR is merged, release lands VECTOR's commit on vector's main (a
   fast-forward, or a merge commit when vector's main moved on meanwhile), tags it, then
   tags bromigOS. Each tag starts that repository's own packages.yml, which publishes to the
   channel the tag names; the two share one repository database under its lease.
3. It waits for both publishes, then creates both GitHub Releases. VECTOR's release links to
   bromigOS's.

## Fixing a bad release

**Never move or reuse a tag that published.** Machines already have its packages, and a
version means one build. Fix forward instead:

- a bad **release candidate**: fix it on main and prepare the next candidate (`-rc2`), or
  simply don't promote it;
- a bad **stable release**: fix it on main and release a patch (`v0.1.3`), straight to
  stable when it's urgent.

**Withdrawing it** while the fix is on its way:

1. Say so on the GitHub Release: `gh release edit v0.1.2 --prerelease --title "bromigOS 0.1.2
   (withdrawn)"`, and add a line at the top of its notes saying what's wrong and what to do.
   Do the same on vector's release.
2. If people must not get it at all, put the channel back to the previous release: run
   packages.yml on the previous tag with a rebuild, in both repositories:

   ```text
   gh workflow run packages.yml -R bromigos-org/bromigOS --ref v0.1.1 -f channel=stable -f rebuild=true
   gh workflow run packages.yml -R bromigos-org/vector   --ref v0.1.1 -f channel=stable -f rebuild=true
   ```

   The database then names the older packages again. Machines that haven't updated stay as
   they are; machines that have keep the bad version until they downgrade (below).
3. Add a `known-issue` issue, so the next release's notes mention it if it isn't fixed yet.

**What to tell users**, in the withdrawn release's notes:

- `bromigos update --rollback` undoes the update: every file the update changed comes back
  from the snapshot taken before it ([update.md](update.md), "Rolling back");
- if the machine doesn't boot, pick the "before bromigos update" snapshot in the boot menu,
  then run `bromigos update --rollback` from there;
- once the channel is back on the previous release, `bromigos update --downgrade` brings a
  machine to it; or they wait for the fix, which arrives with a plain `bromigos update`.

## Dry runs

Every workflow has a **dry run** switch, on by default.

- **release-prepare**, dry: the same notes, changelog and version, but on
  `release-dryrun/vX.Y.Z` branches, as draft PRs. The release workflow ignores those
  branches, so merging one would tag nothing; close them when done. Without the model's key
  it drafts from the commit subjects instead, and says so.
- **release**, dry (Run workflow, with the tag and the dry-run branch as **ref**): every
  guard, reported rather than enforced; the GitHub Release's text and the current channel's
  checksums, signed, in the run's summary and artifact; the tags, pushes and releases it
  would make, printed as `would: …`.
- **release-promote**, dry: the same for a promotion.

## The ISO

Each stable release has two installer images, built, checked, tested, signed and published
by CI (`.github/workflows/iso.yml`), with nobody at a workstation:

| Image | File | Size (main, 2026-11-01) | What it is |
|---|---|---|---|
| The desktop medium | `bromigos-X.Y.Z-x86_64.iso` | about 3.2 GB | The live desktop and its installer (desktop or bromigOS Server) |
| Field Kit | `bromigos-fieldkit-X.Y.Z-x86_64.iso` | about 1.7 GB | Repair, the lab and tools, and the bromigOS Server installer ([fieldkit.md](fieldkit.md)) |

[iso.md](iso.md#a-releases-iso) has the details:

1. When `packages.yml` has published a `vX.Y.Z` tag's stable channel, the workflow builds
   both from the tag, side by side (one matrix job per profile under `iso/`: `profile`, the
   desktop, and `fieldkit`), from the public repository, which each medium names for
   updates, signed for Secure Boot ([secureboot.md](secureboot.md)).
2. Each is checked (`iso/check-medium.sh`: the repository it names, no keys or CA, no
   proprietary packages, the privacy guard, the pictures).
3. Each is tested in QEMU with KVM. The desktop: UEFI and BIOS, one of them with no
   network: the live session, an install, the first boot, the first update and its
   rollback, and the medium with Secure Boot on. Field Kit: its menu on UEFI and BIOS, then
   its own `iso/fieldkit/ci-test.sh`.
4. Each is signed with the package signing key (a detached, armoured `.sig`).
5. Each is published as one file to `https://pkgs.bromigos.org/iso/X.Y.Z/`, with its
   `.sha256`, `.sig` and `.json` (`iso/publish.sh upload`), then downloaded back as a
   stranger and checked against its checksum.
6. Once both builds are done, the `finish` job (`iso/publish.sh pointers`) writes each
   version's `index.json` (every ISO of the version), copies the newest one that has the
   desktop medium to `iso/latest.json`, keeps the newest three releases, and puts both
   ISOs' links, sizes and checksums on the GitHub Release's `ISO:` line
   (`iso/release-notes.py`). The [Download page](https://bromigos.org/download) follows
   `latest.json` and shows both.

**When one build fails.** Each build publishes its own ISO only after its own checks and
tests pass, so a build that fails before its Sign and publish step publishes nothing.
`finish` still runs as long as the desktop medium is published whole (it checks the
`.json`, and downloads the ISO again against that checksum). So a failed Field Kit build
moves `latest.json` to the new release with the desktop's ISO alone, and the run is marked
failed. A failed desktop build leaves `latest.json` on the release before, and the Download
page with it; even a later run, such as a backfill of an older release, won't point it at a
version with Field Kit alone. Fix the cause, then re-run the failed jobs
(`gh run rerun RUN -R bromigos-org/bromigOS --failed`): the build publishes its ISO and
`finish` runs again, listing both. Before 2026-11-01, `finish` needed every build to
succeed, so a failed Field Kit build held back `latest.json` for both.

A release candidate gets no ISO. The edge channel gets both every week. Building them
again, or from a fix made after the tag: `gh workflow run iso -f channel=stable -f
tag=vX.Y.Z -f ref=main`.

Downloading one is one file, checked against its checksum and `packaging/keys/bromigos.asc`:

```bash
sha256sum -c bromigos-0.1.4-x86_64.iso.sha256
gpg --verify bromigos-0.1.4-x86_64.iso.sig bromigos-0.1.4-x86_64.iso
sha256sum -c bromigos-fieldkit-0.1.4-x86_64.iso.sha256
gpg --verify bromigos-fieldkit-0.1.4-x86_64.iso.sig bromigos-fieldkit-0.1.4-x86_64.iso
```

`latest.json` lists both in `isos`, each with its `edition` (`bromigos` or
`bromigos-fieldkit`), `file`, `url`, `size`, `sha256`, `sha256_url` and `sig_url`:

```bash
curl -fsSL https://pkgs.bromigos.org/iso/latest.json | jq -r '.isos[] | "\(.edition) \(.url)"'
```

Installing needs no network: an install copies the medium's live system onto the disk and
adds the rest from a small offline store on it. An installed system updates from
`https://pkgs.bromigos.org`.

v0.1.2 was the first release with an ISO. The first one, attached on 2026-10-09, named the
bucket's r2.dev address. It was replaced on 2026-10-10 with one that names
`pkgs.bromigos.org`, and a migration moves machines installed from the first one
([public.md](public.md#the-r2dev-address)). [iso.md](iso.md#test-runs) has both runs.
Until v0.1.3 the ISO was made by hand and attached to the GitHub Release in parts, because
GitHub takes files under 2 GiB; v0.1.2's moved to the bucket on 2026-10-30. v0.1.3 and
older have the desktop medium only; Field Kit is published from the release after.

## The public repository

Every channel a release publishes is also copied to a Cloudflare R2 bucket, public at
`https://pkgs.bromigos.org` since 2026-10-09. `tools/release/go-public.sh` opened it, and
the GitHub repositories with it. [public.md](public.md) explains what it did, what it
costs, how to undo it, and when the bucket's r2.dev address can be turned off.

## Known limitations

- **One web manual for every channel.** CI publishes the manual from `main`
  (`.github/workflows/manual.yml`), so the copy at `<repo>/bromigos/manual/` describes
  `edge`, even to a machine on `stable`. A release doesn't publish one of its own, since
  `manual/publish.sh` has one destination. Each machine's installed copy (the
  `bromigos-manual` package) is built with its own packages and matches them, and Settings
  opens that copy first ([update.md](update.md#the-manual)).

## What CI needs

Besides what packages.yml already has (packaging/README.md, "What CI needs"):

| Setting | Kind | What |
|---|---|---|
| `RELEASE_TOKEN` | secret | a fine-grained token for bromigos-org/bromigOS and bromigos-org/vector: Contents, Pull requests and Actions read and write, and Issues read (the schedule's release blockers). It pushes the release branches and tags (a tag pushed with a workflow's own token starts no workflow, so packages.yml wouldn't run) and opens the PRs (the repositories don't let Actions open them), the bromigos-ghost one included. Without it the schedule skips, saying so |
| `LITELLM_API_KEY` | secret | a LiteLLM key that may use the `qwen3.8-flash-next` model |
| `LITELLM_BASE_URL` | secret | the LiteLLM address the runners reach: the in-cluster one from the homelab's runners, the public one from GitHub's. A secret, because a variable's value is printed in the run's log, which anyone can read once the repository is public. A variable of the same name still works, for a fork |
| `PRIVACY_PATTERNS` | secret | the lab's own names, one regular expression per line: the dotfiles' list, plus anything else the notes must never say |
| `LAB_NAMES` | secret | the lab's machine, domain and VM names, one regular expression per line, for the privacy check of every change. Its source is `data/lab-names.txt` in the private lab repository |

The release runs on the homelab runners (`CI_RUNNER_SMOKE` for preparing, `CI_RUNNER_PACKAGES`
for tagging and checksums, which reads the packages' bucket). Without those variables it runs
on GitHub's runners. The checksums then come from the R2 bucket, and the notes from the
model's public address. Every release workflow takes a `hosted` input to try that, and
release-prepare a `prs` input: off, a dry run puts the notes in the run's summary and opens
no PRs.

## Files

| File | What |
|---|---|
| `.github/workflows/release-prepare.yml`, `release.yml`, `release-promote.yml` | the three workflows |
| `.github/workflows/release-schedule.yml`, `tools/release/schedule.py` | the schedule: whether a candidate or a promotion is due, and the release schedule issue |
| `.github/workflows/ghost-package.yml` | bromigos-ghost moved to ghost's newest release |
| `.github/workflows/release-tools.yml` | the tool's tests, on every change to it |
| `tools/release/release.py` | the version, the notes, the files, the GitHub Release's text, the CI check |
| `tools/release/prompt.md` | what the model is told |
| `tools/release/cliff.toml` | git-cliff's grouping of our commit subjects |
| `tools/release/guard.py`, `privacy_guard.py` | the privacy check |
| `tools/release/checksums.sh` | SHA256SUMS from the channel's signed database, signed |
| `tools/release/go-public.sh`, `test_go_public.py` | making the package repository public ([public.md](public.md)), and its tests |
| `.github/workflows/iso.yml`, `iso/build.sh`, `iso/check-medium.sh`, `iso/ci-test.sh`, `iso/publish.sh` | a release's two ISOs (the desktop and Field Kit): built, checked, tested, signed and published by CI ([iso.md](iso.md#a-releases-iso)) |
| `tools/release/current.json` | written by each release PR: the release its commit prepares |
| `CHANGELOG.md`, `manual/src/whats-new.md` | the technical log, and the notes for users |

## Standalone lab AUR release

After a stable bromigOS release, the release workflow calls `release-lab.yml` with
that immutable tag. It renders a checksummed recipe, tests it in Arch without desktop
packages, then publishes `bromigos-lab` through the configured AUR account.
A component release tag, `bromigos-lab-vX.Y.Z`, runs the same gate without releasing
the desktop or VECTOR. See [the lab package](lab-package.md).
