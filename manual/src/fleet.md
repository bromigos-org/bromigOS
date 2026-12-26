# Fleet setup

A fleet runs coding workers for your company using your own GitHub and model
provider accounts. Open **Settings → Lab → Fleet setup**, or run
`bromigos fleet setup`. The Welcome tour opens the same page. On a server, or
over SSH, `bromigos fleet setup` walks the same steps in the terminal. See
[Set up in the terminal](#set-up-in-the-terminal).

## Prepare the computer and company

Choose **Review cluster setup**, then **Install local cluster**. Installation
needs administrator authorization. It uses the existing lab provisioner to
install K3s, Helm and the GitHub CLI. The runtime requires an x86-64 Linux
computer with hardware virtualization enabled. It installs Kata to isolate
workers in virtual machines. A computer already joined to another cluster is
not replaced.

Create your company with your own GitHub organisation, control repository and
App slugs. **Create App**, **Install App** and **App settings** open GitHub for
the selected organisation and role. The control repository holds the fleet's settings and workflows.
Sign in to GitHub, then choose **Check GitHub identity**. This reads your own
account and fills verified IDs. Choose a separate runner App, or explicitly
reuse an App that has both required permission sets. Missing identity details
produce a draft. A draft cannot start workers.

Select an available public runtime version. The installed catalog includes
Ghost Shift 0.1.0. The company keeps that explicit version.
**Prepare public runtime** verifies the source archive against the
operating system's release catalog, then compiles it for your company. It
starts no services. If the catalog has no matching release, setup stops and
explains that nothing was downloaded.

The fleet gateway address is derived from your company ID. For a local model,
enter its server's OpenAI-compatible API URL separately under **Public runtime**.
That URL must be reachable from the gateway container. Host loopback addresses
such as `127.0.0.1` cannot reach a server on the host from that container.
Reviewer aliases need an explicit GPT or local model family. GPT routes use your
ChatGPT account. Local routes use the server you selected, with no paid API
fallback added by setup.

The current engine needs at least one Claude or GPT author. Local models can
join those writers, but a local-only author configuration is unsupported.
These are coding workers using the engine's supported workflows. Selecting a
provider is not a guarantee that every engine recovery path uses only that
provider.

## Install and connect your accounts

Under **Your GitHub App keys**, select your own runner App private-key PEM and
verify it. Import the runner key into this computer's encrypted store before
applying the runtime. The runner controller needs this key during installation.

Save the setup request and choose **Review plan**. Resolve its blockers before
applying. The plan identifies the company, local cluster and services. Applying
requires the exact reviewed fingerprint. Changed files require a new review.
Every compiled bundle requires explicit trust after review, including one
prepared from the verified public catalog. Its company settings are local
inputs. The advanced bundle command is a separate path for reviewed local
source and image pins.

Applying starts persistent services but leaves scheduling disabled. Publish the
prepared engine to your own control repository through the repository setup
step. Review and merge its pull request. The `agents` environment must allow
only that repository's default branch before agent App keys are published.
Existing broader environment policies need your review.

Return to **Your GitHub App keys**, select the agent App and verify its PEM.
Publish its key only to the protected `agents` environment. Setup verifies the App,
installation and repository before saving a key. It does not copy someone
else's credentials.

Under **Your provider accounts**, open ChatGPT or Claude sign-in in a terminal.
The gateway must be installed before ChatGPT sign-in. Claude accounts are
numbered consecutively from 1. **Prepare keys** gives authors and reviewers
separate model-restricted gateway keys. **Probe model** sends a small request
using your account quota and records the result. **Refresh providers** reads
cached results without making model calls.

**Refresh cluster** performs administrator-only cluster checks.
**Refresh status** combines those checks with your GitHub identity, repository,
runner registration and provider receipts. Old or missing checks do not count
as ready. Setup also requires both agent App secrets in the default-branch-only
`agents` environment. **Activate scheduler** becomes available only when prerequisites
pass. It names the exact repository where autonomous work will start. Readiness
then requires a recent successful heartbeat on your company's runner.

## Walls around the ghost shells

Your fleet's shells are the virtual machines where its workers write and test code. They
reach the internet through the fleet's egress proxy. They can't reach your home network,
the computer they run on or the cluster's API. They can reach your fleet's own gateway and
GitHub.

A new fleet starts in **observe** mode. The proxy logs every host that isn't on its list
and still lets it through. To refuse those hosts instead, set `egress: enforce` under
`lab` in your company file. Then prepare, plan and apply the runtime again. Set it back to
`observe` the same way.

To check the walls, run this job in your control repository on the shell pool:

```yaml
jobs:
  walls:
    runs-on: YOUR_COMPANY_ID-agents-shell
    steps:
      - run: bash /etc/bromigos/fleet/shell-check.sh
```

Each line starts with `ok`, `FAIL` or `note`. The job fails if anything private answers,
or if GitHub or the gateway doesn't.

## Set up in the terminal

`bromigos fleet setup` walks the page's steps in order, in the terminal. It
runs when there's no desktop session, for example over SSH. On a desktop, add
`--terminal`. The server's welcome tour offers it under **What's here**.

1. Prepare this computer (the local cluster)
2. Your company and GitHub Apps
3. Runner App key
4. Public runtime
5. Save the setup request
6. Review and apply the plan
7. Publish to your control repository
8. Agent App keys
9. Your provider accounts
10. Activate scheduler

Each step runs the same command as the page's button. It shows the plan and
asks yes or no before changing anything. It hands the plan's fingerprint to the
next command, so you never copy one. Steps that need administrator rights ask
for your password through `sudo`. GitHub pages are printed, and they open in
your browser when there's a desktop.

Answer **no**, or press Ctrl+C, and setup stops. Run `bromigos fleet setup`
again and it continues at the same step. Your earlier answers are offered as
defaults. Progress is kept in `~/.local/state/bromigos/fleet-setup.json`. That
file holds paths, names and App slugs only, never keys or tokens. To redo a
step and those after it, use `--from STEP`, for example
`bromigos fleet setup --from runtime`. `--restart` starts from the first step.

Setup stops at a step that has blockers, and lists them. Fix them and run it
again. Merging the engine's pull request in GitHub is still your step. Setup
waits for you to say it's merged.

## Terminal commands

The guided setup runs these commands for you. You can also run them one at a
time:

```bash
bromigos fleet cluster plan --json
sudo bromigos fleet cluster apply --expected-plan REVIEWED_DIGEST --json
bromigos fleet releases --json
bromigos fleet repository app-links --org YOUR_ORG --slug YOUR_RUNNER_APP --role runner --json
bromigos fleet prepare company.yaml --out runtime --json
bromigos fleet github-app check company.yaml --key-file own-runner.pem --role runner --json
sudo bromigos fleet github-app import-runner company.yaml --key-file own-runner.pem --role runner --expected-plan REVIEWED_DIGEST --json
bromigos fleet init fleet.json --company-manifest company.yaml --runtime-bundle runtime
bromigos fleet plan fleet.json --trust-local-bundle --json
sudo bromigos fleet apply fleet.json --trust-local-bundle --expected-plan REVIEWED_DIGEST --json
```

Use `--local-endpoint URL` with `prepare` when selecting local models. Replace
`REVIEWED_DIGEST` with the fingerprint from the corresponding plan. After apply,
use the installed company request reported by the command:

```bash
sudo bromigos fleet provider login chatgpt /etc/bromigos/fleets/example-co.json
sudo bromigos fleet provider login claude /etc/bromigos/fleets/example-co.json
sudo bromigos fleet provider login copilot /etc/bromigos/fleets/example-co.json
sudo bromigos fleet provider keys /etc/bromigos/fleets/example-co.json --json
sudo bromigos fleet provider probe /etc/bromigos/fleets/example-co.json --family gateway --model your-alias --json
bromigos fleet status /etc/bromigos/fleets/example-co.json --json
bromigos fleet activate /etc/bromigos/fleets/example-co.json --expected-plan REVIEWED_DIGEST --json
```

`bromigos connect chatgpt --company example-co` and `bromigos connect copilot
--company example-co` run the same ChatGPT or Copilot sign-in. They pick the
company's installed request, ask for sudo, and refuse a company this computer's
fleet isn't set up for. The sign-in is kept on the gateway's account storage.
The Copilot sign-in also asks GitHub for Copilot's own key, so it fails for an
account without a Copilot plan. The company manifest doesn't send work to
Copilot yet.

Publish the prepared engine with a separately reviewed repository plan:

```bash
bromigos fleet repository plan /etc/bromigos/fleets/example-co.json --json
bromigos fleet repository publish /etc/bromigos/fleets/example-co.json --expected-plan REVIEWED_DIGEST --json
```

Review and merge the returned pull request in GitHub, then refresh fleet status.
Publication keeps scheduling disabled. It does not merge the pull request.

Use your own company ID in the installed path. App keys use `bromigos fleet
github-app check`, followed by `import-runner` or `publish-agent`, with the
reviewed fingerprint. Each command's `--help` lists its required inputs.

## Your own events relay

An events relay is a small web service that GitHub, Plane and Linear send
their events to. Your fleet's broker collects events from it, so the planner
wakes within seconds of a change. Without a relay, the fleet only moves on its
heartbeat clock.

If you run a relay in your lab, point the fleet at it:

```bash
sudo bromigos fleet setup --relay-url https://events.example.com
```

This asks no questions. It writes the relay into the setup request,
`/etc/bromigos/fleet.json` unless you name another with `--request FILE`.
Then review and apply the plan as usual (`bromigos fleet plan`, then
`sudo bromigos fleet apply` with the plan's fingerprint). The new plan has a new
fingerprint, so a changed relay is always reviewed before it is used.

`bromigos fleet status --json` then shows the relay and whether it answers:

```json
"relay": {"url": "https://events.example.com", "state": "connected"}
```

`connected` means the relay answers its pull route at that address. `unreachable`
means it doesn't: check the address, and that this computer can reach it. A
relay that is down doesn't stop the fleet. Without a relay, `relay` is `null`.

For power users:

- The address must be `https://` and a host name, with nothing after it: no
  path, port or query. The broker refuses anything else, so setup does too.
  Capitals and a trailing `/` are dropped.
- The request's key is `events_relay`. `bromigos fleet init` takes the same
  address with `--relay-url URL`.
- Apply gives the broker `/config/events.json`, `{"relay": "<address>",
  "businesses": {}}`, in the `fleet-service-config` ConfigMap. The relay
  protocol is Ghost Shift's (its `docs/events.md`, "The relay").
- A runtime prepared before this release has an older control-plane chart,
  and a runtime may have no control-plane chart at all. Either way the plan
  stops and asks you to prepare the runtime again.
- Status asks `GET <relay>/pull/<company>?after=0&wait=0` with no token. A
  relay refuses that with 401 or 403, which counts as `connected`. A 404, a
  page that isn't the relay, a redirect (it is never followed), an answer
  that isn't HTTP, or no answer counts as `unreachable`. Status never sends
  a key.
- The relay's sources (which events it keeps, its key, and the events App's
  webhook address) are not set by this command yet.

## Installer and later changes

Select **Fleet** in the installer's lab setup choices. This saves setup intent.
After login, the desktop opens the same setup page.
Credentials are supplied after installation. On a server, run
`bromigos fleet setup`.

Each company gets separate services, storage and secret names. Adding another
company reuses the verified shared Kata installation. A different Kata version,
configuration or an older container runtime needs a separately reviewed cluster
update. Setup does not restart the shared runtime just to add a company.

The local setup uses your operating-system account. It does not require an
external identity provider. The session service's person API is disabled by
default. Saving a request, a healthy pod or a successful provider probe alone
never means that a fleet is ready.
