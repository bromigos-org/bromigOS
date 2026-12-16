# Where each CI job runs

This page lists every job in bromigOS's CI: the workflow line that picks its runner, the
runner that line configures, and whether the job could go back to the lab's runners. It's
for whoever decides where CI should run and what it should cost.

Checked against the workflows on 2026-12-16. `tools/release/test_ci_runners_table.py`
fails when a row no longer matches its workflow.

A few terms first:

- **A runner** is the machine that runs a CI job. A job's `runs-on` line picks it.
- **GitHub's runner** is a machine GitHub hosts, named `ubuntu-latest` or `ubuntu-24.04`.
  GitHub's hosted runners are free for public repositories ([public.md](public.md)).
- **The paid hosted runner** is the one the repository variable `CI_RUNNER` names. It's
  billed by its provider, so the test and check jobs don't wait in GitHub's queue
  ([packaging/README.md](../packaging/README.md#what-ci-needs)).
- **The lab's runners** are self-hosted runners in the homelab, named by the variables
  `CI_RUNNER_PACKAGES`, `CI_RUNNER_SMOKE`, `CI_RUNNER_ISO` and `CI_RUNNER_LIGHT`, or by a
  `homelab-` label in `CI_RUNNER`.

## What the table can't say

The workflows say where a job may run. They don't say where each attempt ran or what it
cost. So the **Billed minutes** column says "unavailable" on every row, and the page
gives no estimate. Measured minutes need the providers' own usage exports: GitHub's
billing usage for its runners, and the paid runner's provider for `CI_RUNNER`. This
repository has neither.

## Which jobs could go back to the lab

While bromigOS is public, no job can run on the lab. The lab's runner group takes no
public repository, and a fork's pull request must never reach a self-hosted runner
([packaging/README.md](../packaging/README.md#what-ci-needs)). The **Lab candidate**
column says what it would take, from each job's `runs-on` line alone:

- **Yes, once private**: the line already names a lab runner's variable. The job goes back
  when the repository is private and those variables are set again:
  `tools/release/go-public.sh --ci --private` sets `CI_RUNNER_PACKAGES` and
  `CI_RUNNER_SMOKE` ([public.md](public.md)). `CI_RUNNER_ISO` and `CI_RUNNER_LIGHT` are
  set by hand. No workflow changes.
- **Yes, once private and `CI_RUNNER` names a lab runner**: the line reads only
  `CI_RUNNER`, which names the paid hosted runner today. The job goes back only if the
  repository is private and `CI_RUNNER` is changed to a `homelab-` label. No workflow
  changes.
- **No: a fixed GitHub label**: the line names GitHub's runner itself. Moving the job
  would take a workflow change. Most of these publish, sign or release with the
  repository's secrets.

## The table

Each **Configured at** cell is the line that sets the job's runner. To print the table
again after a workflow changes, run
`python3 tools/release/test_ci_runners_table.py --table` and paste it here.

| Workflow | Job | Configured at | Configured runner | Lab candidate | Billed minutes |
|---|---|---|---|---|---|
| `activity-tests.yml` | `unit`: Activity unit tests | `.github/workflows/activity-tests.yml:61` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `alerts-tests.yml` | `unit`: Alerts and Field Kit unit tests | `.github/workflows/alerts-tests.yml:52` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `asset-library-tests.yml` | `unit`: Asset library unit tests | `.github/workflows/asset-library-tests.yml:37` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `assets.yml` | `blocked`: No blocked file is committed | `.github/workflows/assets.yml:25` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `assets.yml` | `lab-only`: Every world's art is made on the lab | `.github/workflows/assets.yml:36` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `board-image.yml` | `test`: The board in a container | `.github/workflows/board-image.yml:53` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `board-image.yml` | `publish`: Build, test and publish | `.github/workflows/board-image.yml:74` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `board-tests.yml` | `unit`: Board unit tests | `.github/workflows/board-tests.yml:67` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `board-tests.yml` | `integration`: Board on a Server (systemd) | `.github/workflows/board-tests.yml:92` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-24.04`; GitHub's `ubuntu-24.04` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `board-web.yml` | `web`: Build and test the page | `.github/workflows/board-web.yml:47` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `board-web.yml` | `shapes`: The service's shapes are the ones the page's tests hold | `.github/workflows/board-web.yml:116` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `brodec-desktop.yml` | `check`: Look for a new build | `.github/workflows/brodec-desktop.yml:37` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `brodec-desktop.yml` | `publish`: Check, sign and publish | `.github/workflows/brodec-desktop.yml:77` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `brodec-faces.yml` | `tests`: Tests | `.github/workflows/brodec-faces.yml:53` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `brodec-faces.yml` | `publish`: Publish a new release | `.github/workflows/brodec-faces.yml:66` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `brodec-lab.yml` | `chart-tests`: Chart tests | `.github/workflows/brodec-lab.yml:60` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `brodec-lab.yml` | `check`: Look for a new build | `.github/workflows/brodec-lab.yml:75` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `brodec-lab.yml` | `image`: Image | `.github/workflows/brodec-lab.yml:130` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `brodec-lab.yml` | `chart`: Chart | `.github/workflows/brodec-lab.yml:184` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `brodec-lab.yml` | `package`: Package | `.github/workflows/brodec-lab.yml:224` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `brodec-machine.yml` | `check`: Look for a new build | `.github/workflows/brodec-machine.yml:33` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `brodec-machine.yml` | `publish`: Check, sign and publish | `.github/workflows/brodec-machine.yml:73` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `browser-tests.yml` | `unit`: Quiet browser opener unit tests | `.github/workflows/browser-tests.yml:37` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `core-tests.yml` | `cargo-test`: bromigos-core cargo test | `.github/workflows/core-tests.yml:55` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_PACKAGES` once private, never for a pull request | Yes, once private | unavailable |
| `desktop-tests.yml` | `unit`: Desktop unit tests | `.github/workflows/desktop-tests.yml:36` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `diagrams.yml` | `render`: The diagrams render | `.github/workflows/diagrams.yml:30` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `docs.yml` | `commands`: The command reference is current | `.github/workflows/docs.yml:61` | GitHub's `ubuntu-24.04` while public; `CI_RUNNER_PACKAGES` or `CI_RUNNER` once private, never for a fork's pull request | Yes, once private | unavailable |
| `docs.yml` | `docs`: Keys and packages, manual, links | `.github/workflows/docs.yml:100` | GitHub's `ubuntu-24.04` while public; `CI_RUNNER_SMOKE` or `CI_RUNNER` once private, never for a fork's pull request | Yes, once private | unavailable |
| `ghost-setup-tests.yml` | `unit`: bromigos ghost setup against a stand-in Vault | `.github/workflows/ghost-setup-tests.yml:42` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `ghost-setup-tests.yml` | `package`: The bromigos-ghost package builds, passes ghost's tests and runs | `.github/workflows/ghost-setup-tests.yml:58` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `ghosts-tests.yml` | `unit`: Ghosts client tests | `.github/workflows/ghosts-tests.yml:135` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `homelab-tests.yml` | `unit`: Homelab unit tests | `.github/workflows/homelab-tests.yml:40` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `homelab-tests.yml` | `apps`: Apps on a Server (Podman) | `.github/workflows/homelab-tests.yml:69` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-24.04`; GitHub's `ubuntu-24.04` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `homelab-tests.yml` | `databases`: App databases on a Server (Podman) | `.github/workflows/homelab-tests.yml:97` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-24.04`; GitHub's `ubuntu-24.04` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `install-smoke.yml` | `smoke` | `.github/workflows/install-smoke.yml:34` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_SMOKE` once private, never for a pull request | Yes, once private | unavailable |
| `iso-check.yml` | `check` | `.github/workflows/iso-check.yml:31` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_SMOKE` once private, never for a pull request | Yes, once private | unavailable |
| `iso.yml` | `plan`: What to build | `.github/workflows/iso.yml:80` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `iso.yml` | `build`: ISO (${{ matrix.profile.dir }}) | `.github/workflows/iso.yml:164` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_ISO` once private | Yes, once private | unavailable |
| `iso.yml` | `import`: Move a Release's ISO parts to the bucket | `.github/workflows/iso.yml:360` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `iso.yml` | `finish`: Pointers, retention, the Release's text | `.github/workflows/iso.yml:408` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `jetson.yml` | `build`: Test and build ARM64 package | `.github/workflows/jetson.yml:28` | GitHub's `ubuntu-24.04` while public; `CI_RUNNER` once private, never for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `jetson.yml` | `release`: Publish experimental Jetson download | `.github/workflows/jetson.yml:67` | GitHub's `ubuntu-24.04` while public; `CI_RUNNER` once private | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `koji-pins.yml` | `check` | `.github/workflows/koji-pins.yml:36` | GitHub's `ubuntu-24.04` | No: a fixed GitHub label | unavailable |
| `lab-catalog.yml` | `refresh`: Refresh the lab model catalog | `.github/workflows/lab-catalog.yml:58` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_PACKAGES` once private | Yes, once private | unavailable |
| `launcher.yml` | `entries`: Launcher entries | `.github/workflows/launcher.yml:61` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_SMOKE` once private, never for a pull request | Yes, once private | unavailable |
| `live-tests.yml` | `unit`: Live unit tests | `.github/workflows/live-tests.yml:34` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `main-watch.yml` | `watch`: The default branch's workflows | `.github/workflows/main-watch.yml:27` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `manual.yml` | `manual`: Build and publish | `.github/workflows/manual.yml:34` | GitHub's `ubuntu-24.04` while public; `CI_RUNNER_PACKAGES` or `CI_RUNNER` once private, never for a fork's pull request | Yes, once private | unavailable |
| `mcp-image.yml` | `test`: The reads in a container | `.github/workflows/mcp-image.yml:44` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `mcp-image.yml` | `publish`: Build, test and publish | `.github/workflows/mcp-image.yml:62` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `media.yml` | `manifest`: Media list is whole | `.github/workflows/media.yml:22` | GitHub's `ubuntu-24.04` while public; `CI_RUNNER` once private, never for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `package-builds.yml` | `makepkg`: makepkg and check() of ${{ matrix.package }} | `.github/workflows/package-builds.yml:56` | GitHub's `ubuntu-24.04` while public; `CI_RUNNER` once private, never for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `package-checks.yml` | `check`: check() of ${{ matrix.package }} | `.github/workflows/package-checks.yml:75` | GitHub's `ubuntu-24.04` while public; `CI_RUNNER` once private, never for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `package-imports.yml` | `imports`: Python imports of ${{ matrix.package }} are in its depends | `.github/workflows/package-imports.yml:33` | GitHub's `ubuntu-24.04` while public; `CI_RUNNER_LIGHT` or `CI_RUNNER` once private, never for a fork's pull request | Yes, once private | unavailable |
| `packages.yml` | `build`: Build and check the changed packages (nothing signed or published) | `.github/workflows/packages.yml:112` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_PACKAGES` once private | Yes, once private | unavailable |
| `packages.yml` | `publish`: Build, sign and publish | `.github/workflows/packages.yml:194` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_PACKAGES` once private | Yes, once private | unavailable |
| `packages.yml` | `aur-bootstrap`: Test and publish the AUR bootstrap packages | `.github/workflows/packages.yml:259` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `pkgver.yml` | `width` | `.github/workflows/pkgver.yml:27` | GitHub's `ubuntu-24.04` | No: a fixed GitHub label | unavailable |
| `release-lab.yml` | `publish`: Test standalone Arch install and publish to AUR | `.github/workflows/release-lab.yml:29` | GitHub's `ubuntu-latest` | No: a fixed GitHub label, and it uses the repository's secrets | unavailable |
| `release-prepare.yml` | `prepare`: Notes, changelog, version, the release PRs | `.github/workflows/release-prepare.yml:53` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_SMOKE` once private | Yes, once private | unavailable |
| `release-promote.yml` | `promote`: rc to stable | `.github/workflows/release-promote.yml:37` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_SMOKE` once private | Yes, once private | unavailable |
| `release-tools.yml` | `test` | `.github/workflows/release-tools.yml:28` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_SMOKE` once private, never for a pull request | Yes, once private | unavailable |
| `release.yml` | `release`: Tag, publish, GitHub Releases | `.github/workflows/release.yml:53` | GitHub's `ubuntu-latest` while public; `CI_RUNNER_SMOKE` once private | Yes, once private | unavailable |
| `release.yml` | `aur-lab`: Standalone lab AUR release | `.github/workflows/release.yml:141` | Calls `release-lab.yml`; its own row says where | As the called workflow's row | unavailable |
| `rerun-stopped.yml` | `test`: Re-run helper tests | `.github/workflows/rerun-stopped.yml:73` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest` | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `rerun-stopped.yml` | `rerun`: Re-run a job whose runner was stopped | `.github/workflows/rerun-stopped.yml:87` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest` | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `traces-tests.yml` | `unit`: Trace store sign-in unit tests | `.github/workflows/traces-tests.yml:37` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
| `x11-session.yml` | `starts`: The X11 session starts (Xvfb) | `.github/workflows/x11-session.yml:28` | The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request | Yes, once private and `CI_RUNNER` names a lab runner | unavailable |
