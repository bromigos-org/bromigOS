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
    lab runner, and it counts only while the repository is private.
- **Back to the lab** says whether the job could run on the lab's runners again.
  - "when private": the line already reads a lab variable. The job goes back to the lab
    only if the repository becomes private again and the variable names a lab runner.
    While bromigOS is public, none can: the lab's runner group takes no public repository.
  - "no: fixed in the workflow": the runner is written into the workflow. Moving the job
    needs a change to the workflow. Many of these publish or release, and those stay on
    GitHub's runner by design.
- **Billed minutes** is "unavailable" in every row. This page read no usage records from
  GitHub or from the paid runner's provider, so it has no measured minutes. It doesn't
  estimate them either. GitHub's own hosted runners don't charge a public repository
  ([public.md](public.md#the-github-repositories)). The paid runner does, and its
  provider's usage records are the place to read those minutes.

## The table

<!-- ci-runners (tools/release/ci_runners.py; don't edit by hand) -->

82 jobs in 50 workflows:

- 34 ask for the paid runner.
- 21 ask for a lab runner, which they get only while the repository is private.
- 26 name a fixed runner in the workflow.
- 1 call another workflow, whose jobs are listed on their own.

| Where the runner is set | Job | Runner while the repository is public | Back to the lab | Billed minutes |
|---|---|---|---|---|
| `activity-tests.yml:61` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `alerts-tests.yml:52` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `asset-library-tests.yml:37` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `assets.yml:31` | `blocked` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `assets.yml:42` | `lab-only` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `board-image.yml:54` | `test` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `board-image.yml:73` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `board-tests.yml:67` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `board-tests.yml:92` | `integration` | the paid runner `CI_RUNNER` names, else `ubuntu-24.04` | when private | unavailable |
| `board-web.yml:55` | `web` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `board-web.yml:129` | `shapes` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-desktop.yml:37` | `check` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-desktop.yml:80` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `brodec-faces.yml:53` | `tests` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-faces.yml:69` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `brodec-lab.yml:60` | `chart-tests` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-lab.yml:75` | `check` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-lab.yml:130` | `image` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `brodec-lab.yml:184` | `chart` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `brodec-lab.yml:227` | `package` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `brodec-machine.yml:33` | `check` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `brodec-machine.yml:76` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `browser-tests.yml:37` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `core-python-tests.yml:77` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `core-tests.yml:55` | `cargo-test` | `ubuntu-latest` (`CI_RUNNER_PACKAGES` only when private) | when private | unavailable |
| `desktop-tests.yml:42` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `diagrams.yml:36` | `render` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `docs.yml:67` | `commands` | `ubuntu-24.04` (`CI_RUNNER_PACKAGES`, `CI_RUNNER` only when private) | when private | unavailable |
| `docs.yml:106` | `docs` | `ubuntu-24.04` (`CI_RUNNER_SMOKE`, `CI_RUNNER` only when private) | when private | unavailable |
| `every-test-runs.yml:26` | `check` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `ghost-package.yml:30` | `bump` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `ghost-setup-tests.yml:44` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `ghost-setup-tests.yml:60` | `package` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `ghosts-tests.yml:102` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `ghosts-tests.yml:128` | `builder-scopes` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `ghosts-tests.yml:153` | `site-browser` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `homelab-tests.yml:46` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `homelab-tests.yml:75` | `apps` | the paid runner `CI_RUNNER` names, else `ubuntu-24.04` | when private | unavailable |
| `homelab-tests.yml:103` | `databases` | the paid runner `CI_RUNNER` names, else `ubuntu-24.04` | when private | unavailable |
| `image-pulls.yml:43` | `lint` | `ubuntu-24.04` | no: fixed in the workflow | unavailable |
| `image-pulls.yml:53` | `pull` | `ubuntu-24.04` | no: fixed in the workflow | unavailable |
| `image-pulls.yml:64` | `pull-paid` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `install-smoke.yml:40` | `smoke` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `iso-check.yml:37` | `check` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `iso.yml:80` | `plan` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `iso.yml:167` | `build` | `ubuntu-latest` (`CI_RUNNER_ISO` only when private) | when private | unavailable |
| `iso.yml:371` | `import` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `iso.yml:427` | `finish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `jetson.yml:28` | `build` | `ubuntu-24.04` (`CI_RUNNER` only when private) | when private | unavailable |
| `jetson.yml:67` | `release` | `ubuntu-24.04` (`CI_RUNNER` only when private) | when private | unavailable |
| `koji-pins.yml:42` | `check` | `ubuntu-24.04` | no: fixed in the workflow | unavailable |
| `lab-catalog.yml:58` | `refresh` | `ubuntu-latest` (`CI_RUNNER_PACKAGES` only when private) | when private | unavailable |
| `launcher.yml:67` | `entries` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `live-tests.yml:34` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `main-watch.yml:27` | `watch` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `manual.yml:43` | `manual` | `ubuntu-24.04` (`CI_RUNNER_PACKAGES`, `CI_RUNNER` only when private) | when private | unavailable |
| `mcp-image.yml:45` | `test` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `mcp-image.yml:70` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `mcp-standalone.yml:50` | `linux` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `mcp-standalone.yml:69` | `build` | `macos-latest` | no: fixed in the workflow | unavailable |
| `mcp-standalone.yml:96` | `install` | `macos-latest`, `macos-15` | no: fixed in the workflow | unavailable |
| `mcp-standalone.yml:150` | `release` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `media.yml:28` | `manifest` | `ubuntu-24.04` (`CI_RUNNER` only when private) | when private | unavailable |
| `package-builds.yml:56` | `makepkg` | `ubuntu-24.04` (`CI_RUNNER` only when private) | when private | unavailable |
| `package-checks.yml:85` | `check` | `ubuntu-24.04` (`CI_RUNNER` only when private) | when private | unavailable |
| `package-imports.yml:39` | `imports` | `ubuntu-24.04` (`CI_RUNNER_LIGHT`, `CI_RUNNER` only when private) | when private | unavailable |
| `packages.yml:112` | `build` | `ubuntu-latest` (`CI_RUNNER_PACKAGES` only when private) | when private | unavailable |
| `packages.yml:197` | `publish` | `ubuntu-latest` (`CI_RUNNER_PACKAGES` only when private) | when private | unavailable |
| `packages.yml:269` | `aur-bootstrap` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `pkgver.yml:33` | `width` | `ubuntu-24.04` | no: fixed in the workflow | unavailable |
| `release-lab.yml:29` | `publish` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `release-prepare.yml:53` | `prepare` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `release-promote.yml:47` | `promote` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `release-schedule.yml:49` | `rc` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `release-schedule.yml:125` | `stable` | `ubuntu-latest` | no: fixed in the workflow | unavailable |
| `release-tools.yml:35` | `test` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `release.yml:58` | `release` | `ubuntu-latest` (`CI_RUNNER_SMOKE` only when private) | when private | unavailable |
| `release.yml:153` | `aur-lab` | the jobs of `./.github/workflows/release-lab.yml` | as that workflow's jobs | unavailable |
| `rerun-stopped.yml:77` | `test` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `rerun-stopped.yml:96` | `rerun` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `traces-tests.yml:37` | `unit` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |
| `x11-session.yml:34` | `starts` | the paid runner `CI_RUNNER` names, else `ubuntu-latest` | when private | unavailable |

<!-- /ci-runners -->

## Making it again

After you change a workflow's jobs or runners, regenerate the table:

```bash
python3 tools/release/ci_runners.py --write docs/ci-runners.md
```

`python3 tools/release/ci_runners.py` prints the table without changing the page.
`--check docs/ci-runners.md` exits 1 when the page is stale. The test
`tools/release/test_ci_runners.py` runs that check in the `release-tools` workflow, on
every change to a workflow. Change the date at the top when you regenerate it.
