# CI jobs and their runners

This page lists every CI job in `.github/workflows/` and the runner each one asks for. It
is for whoever decides which jobs could move back to the lab's own runners. It was made on
2026-12-22, from the workflows on `main` that day. The table below stays in step with the
workflows, because a test fails when it doesn't.

## How to read the table

- **Where the runner is set** is the workflow file and the line of its `runs-on`. For a
  job that calls another workflow, it is the line of its `uses`.
- **Runner while the repository is public** is what that line gives a push to `main`
  today. bromigOS is public, so the lab's runners never count
  ([public.md](public.md#the-github-repositories)).
  - "The paid runner `CI_RUNNER` names" is the paid hosted runner the test and check
    jobs use. A pull request from a fork, or a repository without the variable, gets the
    runner after "else" ([packaging/README.md](../packaging/README.md)).
  - A runner followed by a variable in brackets is GitHub's runner. The variable names a
    lab runner, and it counts only while the repository is private. When the runner's
    label is not one of GitHub's own, the row says "a runner GitHub doesn't host" after
    it: a paid provider's runner or a self-hosted one.
- **Back to the lab** says whether the job could run on the lab's runners again.
  - "when private": the line already reads a lab variable. The job goes back to the lab
    only if the repository becomes private again and the variable names a lab runner.
    While bromigOS is public, none can: the lab's runner group takes no public repository.
  - "no: fixed in the workflow": the runner is written into the workflow. Moving the job
    needs a change to the workflow. Many of these publish or release, and those stay on
    GitHub's runner by design.
- **Billed minutes** is "unavailable" in every row. The table reads no usage records from
  GitHub or from the paid runner's provider, so it has no measured minutes. It doesn't
  estimate them either. One run's billed minutes, read from GitHub's record, are in
  [Billed minutes of one run](#billed-minutes-of-one-run). GitHub's own hosted runners don't charge a public repository
  ([public.md](public.md#the-github-repositories)). The paid runner does, and its
  provider's usage records are the place to read those minutes.

## The table

<!-- ci-runners (tools/release/ci_runners.py; don't edit by hand) -->

85 jobs in 51 workflows:

- 34 ask for the paid runner.
- 21 ask for a lab runner, which they get only while the repository is private.
- 29 name a fixed runner in the workflow.
- 1 call another workflow, whose jobs are listed on their own.

| Where the runner is set | Job | Runner while the repository is public | Back to the lab | Billed minutes |
|---|---|---|---|---|
| `activity-tests.yml:61` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `alerts-tests.yml:52` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `asset-library-tests.yml:37` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `assets.yml:31` | `blocked` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `assets.yml:42` | `lab-only` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `board-image.yml:55` | `test` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `board-image.yml:77` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `board-tests.yml:79` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `board-tests.yml:104` | `integration` | the paid runner `CI_RUNNER` names, else `ubuntu-24.04` | when private | unavailable |
| `board-web.yml:55` | `web` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `board-web.yml:129` | `shapes` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-desktop.yml:40` | `check` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-desktop.yml:86` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `brodec-faces.yml:53` | `tests` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-faces.yml:71` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `brodec-lab.yml:60` | `chart-tests` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-lab.yml:77` | `check` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-lab.yml:135` | `image` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `brodec-lab.yml:192` | `chart` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `brodec-lab.yml:235` | `package` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `brodec-machine.yml:36` | `check` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-machine.yml:82` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `browser-tests.yml:37` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `core-python-tests.yml:77` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `core-tests.yml:55` | `cargo-test` | `ubuntu-latest` (`CI_RUNNER_PACKAGES` only when private) | when private | unavailable |
| `desktop-tests.yml:46` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `diagrams.yml:36` | `render` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `docs.yml:67` | `commands` | `ubuntu-24.04` (`CI_RUNNER_PACKAGES`, `CI_RUNNER` only when private) | when private | unavailable |
| `docs.yml:106` | `docs` | `ubuntu-24.04` (`CI_RUNNER_SMOKE`, `CI_RUNNER` only when private) | when private | unavailable |
| `every-test-runs.yml:26` | `check` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `ghost-package.yml:32` | `bump` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `ghost-setup-tests.yml:48` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `ghost-setup-tests.yml:64` | `package` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `ghosts-tests.yml:106` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `ghosts-tests.yml:132` | `builder-scopes` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `ghosts-tests.yml:160` | `site-browser` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `homelab-tests.yml:168` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `homelab-tests.yml:197` | `apps` | the paid runner `CI_RUNNER` names, else `ubuntu-24.04` | when private | unavailable |
| `homelab-tests.yml:225` | `databases` | the paid runner `CI_RUNNER` names, else `ubuntu-24.04` | when private | unavailable |
| `image-pulls.yml:43` | `lint` | `ubuntu-24.04` | no: fixed in the workflow | unavailable |
| `image-pulls.yml:53` | `pull` | `ubuntu-24.04` | no: fixed in the workflow | unavailable |
| `image-pulls.yml:64` | `pull-paid` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `install-smoke.yml:40` | `smoke` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `iso-check.yml:37` | `check` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `iso.yml:80` | `plan` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `iso.yml:177` | `build` | `ubuntu-latest` (`CI_RUNNER_ISO` only when private) | when private | unavailable |
| `iso.yml:397` | `import` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `iso.yml:453` | `finish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `jetson.yml:28` | `build` | `ubuntu-24.04` (`CI_RUNNER` only when private) | when private | unavailable |
| `jetson.yml:67` | `release` | `ubuntu-24.04` (`CI_RUNNER` only when private) | when private | unavailable |
| `koji-pins.yml:42` | `check` | `ubuntu-24.04` | no: fixed in the workflow | unavailable |
| `lab-catalog.yml:50` | `refresh` | `ubuntu-latest` (`CI_RUNNER_PACKAGES` only when private) | when private | unavailable |
| `launcher.yml:67` | `entries` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `live-tests.yml:34` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `main-watch.yml:32` | `watch` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `manual.yml:45` | `manual` | `ubuntu-24.04` (`CI_RUNNER_PACKAGES`, `CI_RUNNER` only when private) | when private | unavailable |
| `mcp-image.yml:46` | `test` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `mcp-image.yml:74` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `mcp-standalone.yml:65` | `linux` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `mcp-standalone.yml:90` | `which` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `mcp-standalone.yml:115` | `build` | `macos-latest` | no: fixed in the workflow | unavailable |
| `mcp-standalone.yml:142` | `install` | `macos-latest`, `macos-15` | no: fixed in the workflow | unavailable |
| `mcp-standalone.yml:196` | `release` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `media.yml:28` | `manifest` | `ubuntu-24.04` (`CI_RUNNER` only when private) | when private | unavailable |
| `package-builds.yml:56` | `makepkg` | `ubuntu-24.04` (`CI_RUNNER` only when private) | when private | unavailable |
| `package-checks.yml:85` | `check` | `ubuntu-24.04` (`CI_RUNNER` only when private) | when private | unavailable |
| `package-imports.yml:39` | `imports` | `ubuntu-24.04` (`CI_RUNNER_LIGHT`, `CI_RUNNER` only when private) | when private | unavailable |
| `packages.yml:112` | `build` | `ubuntu-latest` (`CI_RUNNER_PACKAGES` only when private) | when private | unavailable |
| `packages.yml:193` | `machine-tests` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `packages.yml:225` | `publish` | `ubuntu-latest` (`CI_RUNNER_PACKAGES` only when private) | when private | unavailable |
| `packages.yml:300` | `aur-bootstrap` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `pkgver.yml:33` | `width` | `ubuntu-24.04` | no: fixed in the workflow | unavailable |
| `release-lab.yml:29` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `release-prepare.yml:53` | `prepare` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `release-promote.yml:47` | `promote` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `release-schedule.yml:49` | `rc` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `release-schedule.yml:126` | `stable` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `release-start.yml:25` | `start` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `release-tools.yml:35` | `test` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `release.yml:63` | `release` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `release.yml:158` | `aur-lab` | the jobs of `./.github/workflows/release-lab.yml` | as that workflow's jobs | unavailable |
| `rerun-stopped.yml:80` | `test` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `rerun-stopped.yml:101` | `rerun` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `traces-tests.yml:37` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `x11-session.yml:34` | `starts` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |

<!-- /ci-runners -->

## On our own git server

bromigOS's main is moving to our own git server. A change is checked there before it lands,
in `.forgejo/workflows/lab-checks.yml`. That file is made from the workflows above, with
the same steps:

```sh
python3 tools/ci/forge_checks.py write
```

Run it after you change a workflow that runs on pull requests, or when "Every test runs in
CI" says the file isn't current.

- **On which branches.** `builder/**` and `candidate/**`. The agents' branches (`agent/**`) join
  them when main has moved. Until then their changes are checked at GitHub, and a second time
  here would only keep the runners busy.
- **What runs.** The first job, "Which checks this needs", compares the change with where it
  left main. A check runs when the change touches a file it tests, or when the check itself
  changed. Three run on every change: that first job, "Every test runs in CI" and "Media
  list is whole". The others that aren't needed are named in the first job's log, and one
  line on the commit says how many there were.
- **When it can't tell, everything runs**: a file that no check names, a commit it can't
  compare with, or a change to `.forgejo/which.py`.
- **What a check tests** is its workflow's `paths`. To see what a change would start:
  `python3 .forgejo/which.py lib/bromigos_builders.py`.
- **What stays at GitHub** is in `LEFT` in `tools/ci/forge_checks.py`, each with its reason:
  what needs a Mac, the ISO's builds and installs, and the image pulls. They run when the
  change has reached GitHub's main. A failure there opens the `main-broken` issue. A new
  job that is in neither place fails "Every test runs in CI".
- **A machine of its own.** Seven checks start containers or a whole system with systemd.
  There are no such machines there yet, so those seven run at GitHub once the change has
  landed. The commit names each one the change needs: "not tested here, at GitHub / ...".
  Once there are machines, the server's Actions variable `LAB_MACHINES` is set to `true`.
  Each then gets an empty machine that is thrown away after it, on the commit that lands and
  not on a branch you are still working on.
  Every other check asks for such a machine then too: our server gives a repository's
  machines nothing while an ordinary runner could take its jobs.
- **What a check without a container finds** is Debian with Node 22, git, curl and Python 3,
  not GitHub's Ubuntu. `.forgejo/machine/brings.sh` installs sudo, jq, zstd, python3-venv and
  shellcheck where they are missing, and what `BRINGS` in `tools/ci/forge_checks.py` lists
  for that check.
- **Nothing there needs GitHub.** Arch's image comes from Docker Hub, where it is the same one.
  A pinned file from a GitHub release (shellcheck, the Geist fonts) is fetched with
  `tools/ci/fetch-pinned.sh`: on a machine it asks the lab's own store first, by the file's
  SHA-256, and says so when it had to go to GitHub. A new version goes into that store first.
  What is left: a package whose source is at GitHub fetches it when its recipe changes.
- **A lost machine is no failure.** On a commit that lands, each check writes `reached-end`
  on it twice: as it begins and as it ends. A check that failed and never reached its end has
  lost its machine, and the queue tests the change again. A check that ran to its end and
  failed is a failure.
- **Their short lists.** Five of the seven start only for the files they load, in `SHORT` in
  the same script. Each writes down which files its Python programs opened, and fails when
  one isn't on its list. A file that only a shell script reads isn't seen: add it by hand.
- **The MCP server's image** is tested before the landing only when a file of the image
  changed. A change of the server's code runs its own tests before the landing. After it,
  `mcp-image.yml` tests the code in the image and publishes nothing until that passed.

## Before a publish

`packages.yml` publishes what is on main. Before that, its job "The tests on a machine have
passed" waits for the five jobs that need a machine of their own: the board on a Server, the
builders' systemd test, the website sign-in, and the apps and their databases on a Server
(`tools/ci/machine_tests.py`). On our own git server they run after a change has landed, so
nothing else would stop a broken one from being published. A release's tag waits the same way.

- **Which run counts.** For each of their workflows, the newest one on main at this commit or
  before it. A publish carries everything that isn't published yet, so a landing that starts
  none of them still waits for an earlier one's.
- **When one is red** nothing is published, and nothing after it either, until a later run on
  main passes. A job that only lost its machine is started again by itself, and is waited for.
  If you ran a job again by hand, run `packages` again after it.
- **When GitHub lost a start:** a file has changed since a workflow's last run that should have
  started it, and six minutes later there is still no run. That is no pass. Start the workflow
  by hand on main (Actions, "Run workflow"), then run `packages` again. A release's tag doesn't
  ask this.
- **When one never ends**, this gives up after 100 minutes and the run is a failure. The
  `main-broken` issue opens for all three.
- **The board's and the MCP server's images** are built after `packages` has published. Each
  is tested in the same job that pushes it, before the push.
- **What doesn't wait:** a run by hand with `mirror_only`, or with a test's own `prefix`.

## Billed minutes of one run

The table above has no billed minutes. This section reads them for one finished run, job
attempt by job attempt, from GitHub's own billing record for that run. It was read on
2026-12-22, without a token: bromigOS is public, so GitHub's run records are open to anyone.

The run is `iso-check` run 51015950162, on a pull request. Its one job, `check`, failed on the
first attempt and passed when it was run again, so it has two job attempts.

<!-- run-minutes run-51015950162 (tools/release/run_minutes.py; don't edit by hand) -->
Run 51015950162 (`iso-check`, pull_request, 2 attempts, success):

| Attempt | Job | Job id | Runner label | Wall minutes | Billed minutes | Billable ms |
|---|---|---|---|---|---|---|
| 1 | `check` | 157503672040 | `ubuntu-latest` | 10.7 | 0 | 0 |
| 2 | `check` | 157527027133 | `ubuntu-latest` | 10.3 | 0 | 0 |
<!-- /run-minutes -->

How to read it:

- **Billed minutes** is what GitHub's record bills: whole minutes, rounded up from
  **Billable ms**. Both attempts ran on GitHub's own runner (`ubuntu-latest`), which doesn't
  charge a public repository, so GitHub billed 0 for each, though each ran about 10 minutes.
- **Wall minutes** is from the job's start to its end. It is shown so the two can be compared.
  It is never used as billed time.
- A job missing from GitHub's record shows "unreported", never 0. A job on the paid runner
  (`blacksmith-4vcpu-ubuntu-2404`) or a self-hosted one is billed outside GitHub, if at all.

What this did not read, and what reading it needs:

- **The paid runner's minutes.** No job in this run asked for the paid runner, so none of its
  minutes are missing here. For a run that has such a job, the minutes are in Blacksmith's usage
  records for the organisation. Reading them needs a sign-in to Blacksmith for the
  organisation. This run had none, so those minutes stay unreported.
- **GitHub's organisation-wide usage report.** It lists billed minutes by day and repository,
  not by job attempt. It is `GET /organizations/{org}/settings/billing/usage`, and it needs a
  token of an organisation owner or billing manager. This run had none, so it wasn't read.
  The run's own record, which needs no token, already gives each job attempt.
- **The company's agent identity.** The issue asked for the export to be checked with the
  company's agent identity, the account its agents sign in to GitHub and other services with.
  That identity wasn't available to this read: it had no GitHub token, no sign-in to the
  organisation and no sign-in to Blacksmith. So it is still unchecked whether that identity
  can read GitHub's organisation usage report or Blacksmith's usage records. Until someone
  checks with that identity, any minutes found only there stay unreported. The two job
  attempts above need neither: GitHub's run record for a public repository answers without
  signing in.

### Read another run

Save GitHub's three answers for the run in one folder, then print its table. `RUN` is the run's
number, from its page's address:

```bash
RUN=51015950162
API=https://api.github.com/repos/bromigos-org/bromigOS/actions/runs/$RUN
mkdir -p run-$RUN
curl -s "$API" > run-$RUN/run.json
curl -s "$API/jobs?filter=all&per_page=100" > run-$RUN/jobs.json
curl -s "$API/timing" > run-$RUN/timing.json
python3 tools/release/run_minutes.py run-$RUN
```

`filter=all` lists the jobs of every attempt, not only the last attempt's. The script refuses
answers that don't fit together, for example a run that hasn't finished, a missing page of
jobs, or a billed job that the jobs list doesn't have. It then exits 1 and says why. The test
`tools/release/test_run_minutes.py` reads the recorded answers in
`tools/release/fixtures/run-51015950162/` and checks that this table matches them.

## Making it again

After you change a workflow's jobs or runners, regenerate the table:

```bash
python3 tools/release/ci_runners.py --write docs/ci-runners.md
```

`python3 tools/release/ci_runners.py` prints the table without changing the page.
`--check docs/ci-runners.md` exits 1 when the page is stale. The test
`tools/release/test_ci_runners.py` runs that check in the `release-tools` workflow, on
every change to a workflow. Change the date at the top when you regenerate it.
