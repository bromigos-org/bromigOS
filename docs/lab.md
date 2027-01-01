# The lab console: bromigos lab

`bromigos lab` is your homelab's front door on the desktop. It shows what the lab is
doing, what its GPUs hold and what needs fixing, and it queues work on the lab's GPUs.
This page explains how it works, for someone extending it or debugging it. For using it,
read the manual's [The lab console](../manual/src/lab.md) page.

The console ships as standalone `bromigos-lab`. The desktop integration package
`bromigos-homelab` depends on it and reads the same sources as the rest of the
desktop ([homelab.md](homelab.md)). A *source* is one of your services, listed in
`homelab.toml`. Whatever your lab lacks is simply absent. A source that doesn't answer
shows *unreachable*, and nothing crashes.

## Everything it does

| Command or key | What it does |
|---|---|
| `bromigos lab` | Open the live dashboard in a terminal. |
| `bromigos lab status [--json] [--card ID]` | Show one card per part of the lab. |
| `bromigos lab models` | Show what's installed and loaded where, with VRAM. Load and unload models. |
| `bromigos lab models recommend`, `plan`, `upgrades` | Ask the model catalog ([lab-models.md](lab-models.md)). |
| `bromigos lab run KIND [PRESET] …` | Queue a job on the lab's GPUs. |
| `bromigos lab jobs` | List, follow, cancel and retry jobs. |
| `bromigos lab doctor [--json]` | Run checks. Each problem comes with a fix in plain words. |
| `bromigos lab tasks [--json]` | Show what your fleet of coding agents is doing, task by task ([below](#tasks)). |
| `bromigos lab youtube` | Show Pinchflat's YouTube downloads card ([below](#youtube-downloads)). |
| `bromigos lab youtube add`, `list`, `remove`, `pause`, `resume`, `refresh`, `status`, `quality`, `cookies` | Control Pinchflat without its web page ([below](#youtube-downloads)). |
| `bromigos lab youtube sync` | Turn Pinchflat's playlists into playlists in Jellyfin and Plex. |
| `bromigos lab media search`, `get`, `status`, `upcoming`, `recent`, `language` | Ask your media stack for films, shows, anime and music at the best quality, in your languages ([below](#media-requests)). |
| `bromigos media` | Your media library in a terminal: browse, monitor, change quality, play, delete ([below](#media-requests)). |
| `bromigos lab provision …` | Generate and apply Core or Advanced on your own target ([lab-provision.md](lab-provision.md)). |
| `bromigos lab network setup`, `join`, `connect`, `names`, `status`, `approve`, `remove`, `rotate` | Run the lab's own private network, Headscale, and join machines to it ([lab-network.md](lab-network.md)). |
| `bromigos lab power …` | Read supported PDU outlets and plan reviewed changes ([below](#pdu-power)). |
| `bromigos lab maintenance …` | Plan, follow and resume an ordered shutdown or startup, or a named lab change with its runbooks previewed and its Vault paths verified ([below](#rack-maintenance)). |
| `bromigos lab apps`, `show`, `add`, `remove`, `restart`, `logs`, `budget` | On bromigOS Server: the apps it runs, each one's state, memory, data and page; add and remove them ([below](#apps-on-a-server)). |
| `bromigos lab backups`, `list`, `show`, `restore`, `test` | On bromigOS Server: whether its backups are healthy, what's in them, getting files back, and a test restore ([server.md](server.md#backups)). |
| `bromigos lab backups go-bag`, `drives`, `setup`, `run`, `forget` | On bromigOS Server: the Go Bag, a copy of the backup on a USB drive you carry away ([server.md](server.md#the-go-bag)). |
| `bromigos lab connectors`, `list`, `search`, `show` | Browse the connector catalogue: outside services an agent could reach, and what each needs ([lab-connectors.md](lab-connectors.md)). |
| `bromigos lab connect …` | Run `bromigos setup homelab …`: find services and write `homelab.toml`. |
| `bromigos lab identity add NAME [--vault-tag TAG] [--apply]` | Get one of the platform's service identities ready in one step. In order, it puts the identity's password in Vault (only when there is none, never shown), seeds the identity with the platform's own seeder, and applies its Vault policy and role with the lab's own playbook, running the playbook's `--check` first. Without `--apply` it changes nothing: it checks what each step needs and says what it would do ([below](#a-service-identity)). |
| `bromigos lab identity client CLIENT_ID [--apply]` | Get one of the platform's sign-in clients whose secret lives in the lab's Vault ready in one step, such as `homelab-forgejo` for the lab forge. It puts a random secret in Vault where the client's `secret_in_vault` says (only when there is none, never shown), then creates or replaces the client in the account system with it, by the platform's own script. Without `--apply` it changes nothing ([below](#a-sign-in-client)). |
| `bromigos lab egress-ca COMPANY [--recertify] [--apply] [--homelab PATH]` | Make a company's lane egress CA and proxy token in Vault (`secret/homelab/arc/egress/COMPANY`), or recertify it with new names. It uses the lab repository's own `scripts/egress-ca.sh` and your own Vault login. It never shows a key, a token or a certificate's body. Without `--apply` it changes nothing: it says what it would write ([below](#a-companys-egress-ca)). |
| `bromigos lab nas shares [--apply] [--homelab PATH]` | Make the NAS shares the lab declares (the lab repository's `helm/nas-volumes/values.yaml`, `shares:`) and the NAS doesn't have yet: the lab repository's own playbook `ansible/playbooks/maintenance/nas-shares.yml`, with your own Vault login (it reads the NAS's admin login from Vault). It runs the playbook's `--check` first, which names the shares it would make; with `--apply` it makes each one with its snapshot schedule, exports it over NFS to the cluster's nodes, and checks again. It never changes or removes a share that exists. Without `--apply` it changes nothing. |
| `bromigos lab power-key [--apply] [--homelab PATH]` | Put the network controller's key where the gateway's own recovery job reads it, so that job can switch a frozen or dead machine's outlet off and on: the lab repository's own playbook `ansible/playbooks/maintenance/power-recovery-key.yml`, with your own Vault login. The key goes from Vault to the gateway, readable by root only, and is never shown. It checks first; with `--apply` it writes the key and checks again. Run it again when the controller's key was changed. Without `--apply` it changes nothing. |
| `bromigos lab rollback APP [--to N \| --all [--sync ID \| --before TIME] \| --resume] [--apply] [--deployment NAME] [--kubeconfig PATH]` | The last resort when an app's newest version is broken and its repair can't come through the lab repository. Argo CD leaves that one app alone, and an earlier version of it runs again. It uses your own cluster login, and no git. `--all` puts every part of the app back at once (your own Git server's app too, while it is down). `--resume` hands the app back to Argo CD. Without `--apply` it lists the versions the cluster still has and says what it would do ([below](#an-apps-earlier-version-by-hand)). |
| `bromigos lab argo-source [github [--copy URL] \| back] [--apply] [--kubeconfig PATH]` | Where Argo CD reads your lab repository from. `github` is the way back while your own Git server can't be used: every app reads GitHub's copy at the commit it last ran, with the root app held, so nothing in the lab changes. It uses your own cluster login and fetches nothing from your own Git server. `back` undoes it. Without `--apply` it says what it would do ([below](#argo-cd-without-your-own-git-server)). |
| `bromigos lab worker [status\|on\|off\|toggle] [--drain] [--node NAME] [--kubeconfig PATH] [--json]` | Whether this computer takes the lab's work. `on` lets the lab's cluster send work to it, `off` stops new work (`--drain` also moves what runs there now), `toggle` flips it and `status` reads it. It uses your own cluster login, and reads each change back from the cluster ([below](#this-computer-as-a-worker)). |
| `bromigos lab recovery-key [--second] [--replace] [--homelab PATH]` | Make the key that opens the lab's encrypted backups on the day the lab and its Vault are gone. The key is made in memory and shown once, on a screen that leaves nothing in the terminal's history. It's never written to a disk or a log. You type its last characters back from where you saved it, and only then does the command print the public key, which goes into the lab repository (`helm/k3s-datastore-backup/files/recipients.txt`; with `--homelab`, the command writes it into your checkout). It stops when there is a key already; `--replace` asks twice. `--second` makes another key that opens the same backups, so one lost key isn't every backup lost. In a terminal that an AI session or a recorder started, it warns and asks first. |
| `bromigos lab vault apply TAG [--apply] [--homelab PATH]` | Apply one part of the lab's Vault policies and roles: the lab repository's own playbook `ansible/playbooks/services/vault.yml --tags TAG`, with your own Vault login. TAG must be one of that playbook's tags. It runs the playbook's `--check` first; with `--apply` it runs the playbook, then the check again. Without `--apply` it changes nothing ([below](#the-labs-vault-policies)). |
| `bromigos lab sandbox setup [--apply] [--homelab PATH] [--gcloud-account NAME]` | The owner's steps for the sandbox VECTOR, the lab's test VECTOR whose one owner is the sandbox tester, in one command: the Vault tags `builders`, `vector-delegation` and `sandbox-vector-proof`, the gateway's keys, the sandbox VECTOR's Matrix account and the tester's BRODEC record, each with your own login. Without `--apply` it only checks and says. Again, it says what is already in place and changes nothing there ([below](#the-sandbox-vector)). |
| `bromigos lab gateway-keys [--apply] [--homelab PATH]` | Make the model gateway's missing keys and set every key's model list: the lab repository's own playbook `ansible/playbooks/services/litellm-keys.yml`, with your own Vault login, from the lab repository's current master. Without `--apply` it runs the playbook's `--check` and lists which keys it would make or update, by alias. With `--apply` it runs the playbook, then checks again that every key is there by its alias. It never shows a key ([below](#the-gateways-keys)). |
| `bromigos lab gateway-keys --rotate NAME \| --retire NAME [--now] [--apply] [--homelab PATH]` | Give one key a new value in two steps: `--rotate` makes it and puts it in Vault while the old key still works, `--retire` deletes the old one once nothing uses it. Without `--apply` each only says what it would do ([below](#a-new-value-for-a-key)). |
| `bromigos owner-steps NAME` | Go through one of the lab's lists of jobs only its owner can do. Each step shows what it would change and asks first ([below](#the-owners-steps)). |
| `bromigos lab router [--apply] [--homelab PATH] [--kubeconfig PATH]` | Put the lab's LAN names (the lab repository's `ansible/inventory/group_vars/gateway.yml`, `nginx_services:`) and its wildcard TLS certificates on the gateway: the lab repository's own playbook `ansible/playbooks/gateway/udm.yml`, with your own Vault login and the lab's kubeconfig. Without `--apply` it runs the playbook's `--check --diff` and lists the LAN names it would add, change or remove. With `--apply` it runs the playbook, checks again, and asks the gateway's DNS for every declared name. It never shows a key ([below](#the-gateways-lan-names)). |
| `bromigos lab link` | Link this computer to your Bromigos account as a lab, from bromigos.org/link ([below](#link-this-computer-to-your-account)). |
| `bromigos lab target …` | Run `bromigos target …`: choose where AI runs ([targets.md](targets.md)). |
| Super+Shift+H | Open the Lab deck, a hologram of the rack lit by the same readings. |
| Settings › Lab | See the status, models, recent jobs, the doctor and the targets in a window. Set your media languages. |

> **Planned.** Changing a lab through its repository is Phase 2: deploying, restarting, logs,
> machine waking, GPU power limits, and adding or replacing models. Those commands only say they are not built yet.
> On a bromigOS Server, `deploy`, `restart` and `logs` are built: they are the
> [apps](#apps-on-a-server) verbs.
> Setting up Core and Advanced is built in `lab provision`
> ([lab-provision.md](lab-provision.md)). Ordered rack shutdown and startup are built
> in `lab maintenance`. See [Planned: changing the lab](#planned-changing-the-lab).

## Rack maintenance

`maintenance.py` builds an ordered shutdown or startup plan and records completed
steps in a run journal. The default flow guides the operator through manual checks.
A private profile can connect reviewed Ansible playbooks for a particular lab.
Manual steps record an operator’s acknowledgement. An Ansible step records whether
its process exited successfully. Neither certifies equipment power or health.
See the manual’s [rack maintenance instructions](../manual/src/lab.md#rack-maintenance).

### Maintenance profiles

The command accepts `plan shutdown|startup|CHANGE [--profile NAME] [--profile-file PATH] [--json]`,
`check [--json]`, `status [--json]`, `run PLAN_ID [--yes]` and `resume RUN_ID [--yes]`.
`check` reads the configured doctor checks; it does not verify backups or power.
With no subcommand,
it shows status. Planning writes a local record; it does not execute a playbook.
`--yes` approves the saved plan but never supplies a manual checkpoint answer.

By default, the profile comes from `[maintenance.profile]` in `homelab.toml`. Named
profiles use `[maintenance.profiles.NAME]`. `[maintenance].profile_file` or the
`--profile-file` argument can select a separate private TOML file. Its top-level
fields are `name`, `repo`, `inventory`, `context` and `steps`. For example:

```toml
name = "rack work"
repo = "../infrastructure"
inventory = "inventory/hosts.yml"
context = "default"

[[steps.shutdown]]
id = "stop-writers"
title = "Stop application writes"
detail = "Use the reviewed procedure and confirm database writes have stopped."
kind = "manual"

[[steps.shutdown]]
id = "stop-workers"
title = "Shut down workers"
detail = "Run the reviewed worker shutdown playbook after writers have stopped."
kind = "ansible"
playbook = "maintenance/shutdown-workers.yml"
timeout = 600
```

This example is a format reference, not a complete shutdown plan. A custom mode’s
steps replace the built-in steps for that mode. Preserve the dependency order and
physical checks when adapting them. Backup, recovery and protected-workload checks
are added before the list. A final equipment-state acknowledgement follows it.

Relative `repo` paths in a profile file resolve beside that file. Inventory and
playbook paths must be files inside the repository. Ansible steps require a clean
Git repository and an explicit context. Plan creation binds the profile, repository
commit and referenced files. A changed binding requires a new plan. Use existing
Ansible authentication; never put credentials in profile fields or journal notes.
Runbook timeouts default to 600 seconds and must be between 1 and 7200 seconds.

### Lab changes: preview, then verify

A profile can also name lab changes beside `shutdown` and `startup`: any other list under
`steps` (such as `steps.vault-tokens`) is a plan of its own, `plan vault-tokens`, with only
its own steps (no rack checkpoints). Two step fields make such a change one reviewed yes:

```toml
[[steps.vault-tokens]]
id = "vault-play"
title = "The Vault play"
detail = "Writes the receiver's and broker's tokens and policies."
kind = "ansible"
playbook = "ansible/vault.yml"
preview = "check"
verify = { kind = "vault-metadata", paths = ["secret/team/receiver", "secret/team/broker"], fresh = true }
```

- `preview = "check"` (runbook steps): `plan` runs the playbook with `--check` and keeps
  only which tasks would change on which hosts (`ANSIBLE_NO_LOG` stays on; no result, diff
  or value is read). They are saved in the plan, so its digest covers them, and shown
  before the one yes. A preview that fails or can't reach a host saves no plan.
- `verify = {kind = "vault-metadata", paths = [...]}` (any step): after the step, each path's
  metadata (`vault kv metadata get`, with your own Vault login; the mount first) must show a
  current version that is neither deleted nor destroyed. `fresh = true` also wants it written
  since the step started (a manual step: since the run started). Values are never read. A
  runbook whose verify fails is recorded `unverified` and the run stops; resume refuses to
  repeat it. A manual step's failed verify pauses the run.

Saved JSON plans and run journals use mode `0600` below
`$XDG_STATE_HOME/bromigos/lab/maintenance/` (the default is
`~/.local/state/bromigos/lab/maintenance/`). `BROMIGOS_LAB_STATE` overrides the lab
state directory. Journals record each step before and after a runbook. An interrupted
or failed runbook leaves an uncertain result; resume refuses to repeat it. The
operator must inspect the hardware and create a new reviewed plan. A paused manual
checklist can resume and skips its completed steps. A process lock prevents two
maintenance runs from executing at once.

## PDU power

`power.py` reads a power distribution unit (PDU) and creates named power plans.
`status [--json]` reads controller data without changing outlets.
`plan TARGET on|off [--json]` saves a reviewed maintenance plan for a configured target.
`run PLAN_ID` and `resume RUN_ID` use the maintenance runner and its checkpoints.
Planning does not switch an outlet.

UniFi status uses the controller’s legacy `stat/device` endpoint over HTTPS, with
certificate verification and an `X-API-Key` header. Labels, relay state and electrical
readings come from the controller response. Watts, volts and amps are unavailable
when the controller does not report them. An unavailable reading is not zero watts.
Controller API and firmware versions determine which outlet fields are available.
There is no built-in assumption that every controller exposes a stable outlet-control
API. Power changes use reviewed playbooks supplied by the private profile.

Configure the controller privately in `homelab.toml`:

```toml
[power]
endpoint = "https://console.example.org"
auth_ref = "@private:power-api-key"
site = "default"
device_id = "controller-device-id"
# tls_ca = "/path/to/private-controller-ca.pem"

[power.targets.compute]
profile_file = "/path/to/private-power-profile.toml"
```

`endpoint` is the HTTPS origin, without an API path. The request goes to
`/proxy/network/api/s/{site}/stat/device`. Redirects are refused. `tls_ca` selects a
trusted CA file for a private certificate. `auth_ref` uses the existing private
reference resolver. Never write an API key directly into shared configuration.
`device_id` selects a device explicitly. Without it, status requires exactly one
supported PDU. Initial support is limited to the USP-PDU-Pro model codes
`USPPDUP`, `USPED18` and `USP-PDU-Pro`; other models are not assumed compatible. Status parsing
uses recorded controller data in tests; physical hardware compatibility still needs
checking after installation.

### Readings from a metrics source

`readings = "metrics"` reads the outlets from the lab's `metrics` capability (the
Prometheus adapter) instead of the controller, so the computer needs no controller key
and no TLS trust for the console:

```toml
[power]
readings = "metrics"
# device = "Rack PDU"    # required only when the metrics hold more than one PDU
```

It uses unpoller's export of the controller's outlet table:
`unpoller_device_outlet_ac_power_consumption{type="pdu"}` picks the device and gives the
total; `unpoller_device_outlet_outlet_power`, `_outlet_current`, `_outlet_voltage` and
`_outlet_caps` (bit 1 relay, bit 2 metering) give each outlet, keyed by the
`outlet_index` and `outlet_name` labels; `unpoller_device_info` gives the model code. The
device name is quoted into the selectors with `json.dumps`. The result has
`source: "metrics"`, `relay_state: null` for every outlet (the export has no relay
state) and the same shape otherwise. Values are as old as the last scrape, at most the
metrics server's staleness window. `readings = "controller"` is the default, and any
other value is an error. Checked against a real USP-PDU-Pro (`USPPDUP`, 4 USB and 16 AC
outlets) on 2026-11-24. `plan`, `run` and `resume` are unchanged: they never read
measurements.

Each `[power.targets.NAME]` maps a named target to a private maintenance profile.
`profile_file` supplies both directions; `on_profile_file` and `off_profile_file`
can select separate files. The profile’s startup list is used for `on`, and shutdown
for `off`. Include a manual `power-target` step that names the target. An `off` plan
also requires a manual `power-clean-shutdown` step before cutting power. These
checkpoints make the operator check the outlet and clean shutdown; they do not
measure hardware state. Keep actual outlet switching in a reviewed Ansible step.
Power execution has no `--yes` option; pending manual checks require a terminal.
Changing the target mapping or profile requires a new reviewed plan.

Read the manual’s [PDU instructions](../manual/src/lab.md#pdu-power) before planning an
outlet change. Turning an outlet on supplies electricity. Whether the connected
machine boots depends on its firmware settings. Turning an outlet off requires a
clean operating-system shutdown first. The command does not infer a shutdown or
startup order from outlet numbers.

## The dashboard

`bromigos lab` with no arguments opens a terminal dashboard built with Textual. It has seven
tabs: STATUS, MODELS, JOBS, SHIFT, DOCTOR, PROVISION and NETWORK. It reads the lab again every 15 seconds. When the
output isn't a terminal, it prints the status instead. `bromigos lab shift` opens it on the SHIFT
tab. The SHIFT tab shows what a company's ghosts are doing, read from the session store.
[shift.md](shift.md) describes it.

| Key | What it does |
|---|---|
| 1, 2, 3, 4, 5, 6 | Switch to Status, Models, Jobs, Doctor, Provision or Network. |
| 7, S | Switch to Shift. On Shift: Enter opens a session, Tab switches events and the raw stream, n goes to the next unread, a attaches, / filters, Esc goes back. |
| r | Read the lab again now. |
| n | Queue a new job. |
| c | Review cancellation of the selected job. |
| R | Retry the job under the cursor. |
| d | Run the doctor now. |
| A | Network: make a join code for a machine, and show it with its QR code. |
| p | Network: approve a phone or laptop that shows a code. |
| x | Network: review removing the device under the cursor. **Keep it** is focused first. |
| q, Ctrl+C | Quit from the main screen. |
| ? | Show keyboard help. |
| ↓ ↑, j k | Move through the cards (each shows as you reach it) or a table's rows. |
| → ←, l h | On Status, move between the cards and the detail table. |
| g, G | The first or last item. |
| Ctrl+D, Ctrl+U | A page down or up in a table. |
| ], [ or L, H | The next or previous tab. Switching tabs puts the keyboard on that tab's list. |

`tuiux.py` provides dialog navigation, keyboard help and shortcut guards for the
Media and Lab apps.
Dialogs keep input and actions inside the modal screen. `Escape` and `Ctrl+C`
dismiss an unconfirmed dialog without applying the pending change. Letter keys
remain available in inputs.
Job cancellation opens a question with **Keep job** focused first.

Status, model, job and doctor reads post results to Textual's message queue.
The handler ignores cancelled reads and results received during shutdown, so a slow
response cannot replace a newer reading or update widgets after they are removed.

The dashboard needs `python-textual`. Without it, `bromigos lab` says so and prints the
status.

## Status

`bromigos lab status` asks every source at once. It prints one line per *card*. Cards that
need attention also list their items.

| Card | What it shows | From |
|---|---|---|
| Nodes | each machine: up, CPU, memory, root disk and load | `hosts` |
| GPUs | each GPU: VRAM used of total, busy %, temperature, power, and what uses it | `gpus`, else NVIDIA's DCGM exporter, else the media server |
| Services | ComfyUI, the voice service and each model server | `media`, `voice`, `models` |
| Models | the models the servers serve, with requests a minute and tokens a second | `models` |
| GitOps apps | Argo CD or Flux apps, with sync and health, problems first | `deployments` |
| Workloads | how many pods, containers and VMs run, and the ones that don't | `workloads` |
| Storage | each NAS share the lab uses, with its NAS and its free space; the NAS's pools; then every root disk; fullest first | `storage`, NFS and SMB mounts, `hosts` |
| YouTube downloads | Pinchflat: its download queue and failed jobs, then each channel and playlist with its newest video | `youtube-downloader` |
| Alerts | firing and pending alerts | `alerts` |
| Jobs | the lab's job queue | the queue's state |
| Vault | up or sealed, never a secret | `secrets` |
| Tasks | what a fleet of coding agents is doing: the tasks that need you, then the ones being worked on ([below](#tasks)) | `tasks` |
| others | every other capability a source provides gets a card of its own | the registry |

A few details:

- **Nodes** has one row per host, whichever sources know about it. Hosts come from
  node-exporter, Kubernetes, Proxmox, Netdata or a Lab API.
- **GPUs** lists every pod that asks for each GPU. A machine with unified memory, such as
  a DGX Spark, shows its memory as its node's. A model served across two GPUs is named on
  both.
- **Alerts** leaves out Prometheus's always-firing Watchdog alert.
- **YouTube downloads** has a hover hint on every row. Pinchflat's row lists the newest
  downloads. A playlist's row says that `bromigos lab youtube sync` turns it into a
  playlist on your media server. In the dashboard, the card has an **Add a channel or
  playlist…** button (key `a`), a form that runs the same code as `bromigos lab youtube
  add`.

Each card is `ok`, `warn`, `crit`, `unreachable` or `empty`. The console's own state is
its worst card's.

- `--card gpus` prints one card in full.
- `--json` prints the document every other view reads: the dashboard, the deck, Settings
  and VECTOR.
- `[console] hide = ["pattern", …]` in `homelab.toml` keeps items off every card, such as
  an internal app you don't want in a screenshot.

To add a card, see [Status cards](homelab.md#status-cards).

### YouTube downloads

[Pinchflat](homelab.md#youtube-downloads-pinchflat) downloads YouTube channels and
playlists into your media library. `bromigos lab youtube` shows its card in full. The other
commands control it. The manual's [Lab console](../manual/src/lab.md#youtube-downloads)
page shows how to use them.

| Command | What it does in Pinchflat |
|---|---|
| `add URL [--playlist\|--channel] [--since DATE] [--name NAME] [--quality Q]` | Creates a source. The URL says playlist or channel. A playlist gets the `Playlists (in order)` media profile, a channel `Channels (Media Center)`. |
| `list` | Every source: kind, quality, videos downloaded and waiting, last check, newest video. |
| `remove NAME\|URL [--delete-files] [--yes]` | Deletes the source after asking. The files stay unless `--delete-files`. |
| `pause NAME`, `resume NAME` | Turns the source's Enabled switch off or on. |
| `refresh [NAME]` | Force Index on one source, or on all. |
| `status` | The download queue and failed jobs (its metrics), active tasks, recent downloads. |
| `quality NAME Q` | Moves the source to the profile for that quality. New downloads only. |
| `cookies set FILE \| clear \| status` | Stores YouTube cookies, and turns Cookie Behaviour to When Needed on every source (or off). |

Each one takes `--json`. The code is `homelab/lib/bromigos_homelab/pinchflat.py`.

**How it talks to Pinchflat.** Pinchflat has no JSON API. It's a Phoenix app, so the code
drives its web pages the way a browser does:

1. It GETs the page with the form, such as `/sources/new`, with the basic auth.
2. It keeps the session cookie and reads the CSRF token from the page.
3. It POSTs the form back. A new source sends every field the form has, with Pinchflat's
   own defaults. An edit sends only the field it changes, with `_method=patch`.

Pinchflat answers a good form with a redirect. It answers a bad one with the form again,
and the command prints the form's errors. Delete, Force Index and the Enabled switch are
links and toggles in its pages. The code POSTs what those send.

It was built against Pinchflat v2025.9.26. Before it sends a form, it checks that the form
has every field it needs. If one is missing, Pinchflat has changed: the command stops,
sends nothing, and says so.

It lists sources through the media profiles' pages, because the Sources page shows ten at
a time and only to a browser. Each source's own page has its settings and its counts.

**Quality.** Pinchflat sets quality per media profile. Its choices are `4320p`, `2160p`,
`1440p`, `1080p`, `720p`, `480p`, `360p` and `audio`. `best` means `4320p`, its highest:
yt-dlp then takes the best a video has. For a quality other than the base profile's, the
code makes a copy of the base profile at that quality, named like `Playlists (in order) ·
2160p`. It makes it through Pinchflat's own "use as template" form, so every other setting,
the output template included, is the base's. It reuses the copy next time. A lab that
keeps the base profiles' templates in step should keep the copies' too.

**Configuration.** It reads the first `pinchflat` source in `homelab.toml`, or the one
`--source NAME` names:

```toml
[[source]]
name = "pinchflat"
type = "pinchflat"
endpoint = "https://pinchflat.lab.example"
auth_ref = "@file:~/.local/share/bromigos/pinchflat-login"   # "user:password"
# or: user_ref = "@file:…/pinchflat-user", and auth_ref holds only the password
cookies_store = "vault:secret/lab/pinchflat#cookies"   # or "file:/path/to/extras/cookies.txt"

[youtube]
quality = "1080p"                                 # the default for add
channel_profile = "Channels (Media Center)"      # the profile a channel gets
playlist_profile = "Playlists (in order)"        # and a playlist
```

When neither profile name exists and Pinchflat has only one profile, that one is used.
`PINCHFLAT_URL` and `PINCHFLAT_AUTH` replace the endpoint and the login.

**Cookies.** `cookies set` checks that the file is a Netscape `cookies.txt` with
youtube.com cookies. It never prints a value. Then it writes the file to the store:

- `vault:PATH#FIELD` writes the field, and `FIELD_set_at` beside it, with the `vault` CLI
  and its login. The rest of the path is kept. `clear` empties the field rather than
  deleting it. A lab that copies the field into Pinchflat's `extras/cookies.txt`, for
  example with an ExternalSecret, gets the change at its next refresh.
- `file:PATH` writes the file itself, mode 0600.

`cookies status` reads the store and warns when the cookies are over 30 days old.

**Sizes.** The manual's table of disk space per hour comes from yt-dlp's format lists for
35 recent NASA videos, read in October 2026 with Pinchflat's own format choice (H.264 up to
1080p, VP9 above it). The medians were about 1.1 GB an hour at 1080p and 5.8 GB at 4K. The
highest were 2 GB and 9 GB, for 60-frames-a-second video.

**Tests.** `homelab/tests/test_lab_youtube_cli.py` runs every command against a fake
Pinchflat (`homelab/tests/pinchflatfake.py`). The fake serves pages recorded from a real
Pinchflat v2025.9.26 (`homelab/tests/fixtures/pinchflat/`), with the host and tokens
replaced. It checks the CSRF token and the session cookie as Phoenix does.

### Playlists in your media server

`bromigos lab youtube sync` turns each downloaded YouTube playlist into a playlist in
Jellyfin, Plex, or both, in the playlist's order. It's safe to run again. Add `--dry-run`
to see what it would change first.

### Media requests

`bromigos lab media` asks your lab's media stack for a film, a show, an anime or music, at
the best quality its profiles allow and in your languages. The manual's
[Lab console](../manual/src/lab.md#media-requests) page shows how to use it. The code is
`homelab/lib/bromigos_homelab/mediareq.py`, and the adapters it reads through are in
`adapters/labrequests.py` (Seerr, qBittorrent, SABnzbd, slskd) and `adapters/labmedia.py`
(the `arr` type, Jellyfin, Plex).

| Command | What it does |
|---|---|
| `search NAME [--movie\|--tv\|--anime\|--music]` | Titles with their year, kind, release dates, the profile each would get, the estimated size, and whether Jellyfin, Plex, Sonarr, Radarr or Seerr already has it |
| `get ID\|NAME\|URL [options] [--yes]` | Prints the plan, asks, then requests. Without a terminal it needs `--yes`, and exits 2 with the plan otherwise |
| `status [NAME] [--why]` | What's downloading, stuck, imported or failed, and why. With a name: that title's seasons, monitoring, audio and subtitles |
| `upcoming [--days N]` | What you track and when it comes out (Sonarr's and Radarr's calendars) |
| `recent [--hours N]` | What Sonarr, Radarr and Lidarr imported lately |
| `language [show\|set\|anime\|subtitles\|required] …` | Your languages: `[media]` in `homelab.toml` |
| `calendar tv\|movies` | Sonarr's or Radarr's iCal feed, for the Calendar widget |

Each takes `--json`. `bromigos lab media` alone shows the Requests card. Exit codes: 0 done,
1 an error, 2 asked and not confirmed, 3 the name matches several titles (the JSON lists
them), 4 nothing found.

`get`'s options:

| Option | Meaning |
|---|---|
| `--quality best\|2160p\|1080p\|720p` | best (the default), or a ceiling: a profile that allows more is skipped |
| `--audio en\|ja\|any` | This request's audio, instead of your setting |
| `--seasons all\|latest\|future\|none\|1,3\|2-4` | What to fetch now. `future` fetches nothing now and only new episodes from here on |
| `--episodes S02E05,S03E01` | Just these episodes |
| `--specials` | Season 0 too |
| `--new yes\|no` | Pick up new episodes and seasons (Sonarr's `monitorNewItems`). Default yes |
| `--when announced\|cinemas\|released` | Films: Radarr's minimum availability. Default `released`, the home release, so never a cam copy |

**Where a request goes.**

- **TV and films** go through Seerr when a `seerr` source exists and has a non-4K server.
  The request carries the profile, the root folder and the seasons, so it shows in Seerr.
  Afterwards the code sets what Seerr can't in Sonarr: the anime series type, specials, and
  new-item monitoring. `future`, `none` and `--episodes` go straight to Sonarr.
- **A show already in Sonarr** never goes through Seerr. Its monitoring changes in Sonarr:
  the seasons asked for are added to what's monitored, so "also get season 4" leaves 1–3 as
  they were. Its profile changes only with `--quality` or `--audio`.
- **Monitoring** uses Sonarr's own operations. `all`, `latest` and `future` are its season
  pass monitor options. Season numbers set each season's monitored flag, and the episodes
  follow it. Episodes use `episode/monitor`. Then it searches what's wanted now.
- **Music** goes to Lidarr: an artist with all its albums, or one album (its artist is added
  unmonitored). When Lidarr's album search finishes with nothing in its queue, slskd searches
  Soulseek. It picks the folder that's complete (80% of the album's tracks or more), then
  lossless, a free upload slot, a short queue and speed. The download is recorded in
  `~/.local/state/bromigos/media-requests.json`. When slskd has it, the next `status` asks
  Lidarr to import that folder (`DownloadedAlbumsScan` on the slskd source's `import_path`).
  Lidarr then moves it into the music library, where a music server such as Navidrome reads
  it.
- **A YouTube link** goes to Pinchflat, through the same code as `bromigos lab youtube add`.

**The profile.** `pick_profile()` reads the profiles that exist and their custom-format
scores. It never goes by a profile's name alone.

1. Anime goes to the anime profiles: a name with "Anime", or anime custom formats with
   scores. Other titles avoid them. A Recyclarr (TRaSH) profile, one with custom-format
   scores, beats a built-in one.
2. The audio rule decides among those (below).
3. Then the best quality it allows: resolution first, then remux, Blu-ray, web and TV.
4. Music takes the profile whose best is lossless, preferring one with nothing lossy.

It says which profile and why ("Remux + WEB 2160p: the best profile here, up to
Remux-2160p, a TRaSH profile; English audio required"). When nothing fits, it says that
too, for example "no anime profile here".

**Anime** is TMDB's anime keyword (Seerr's own test), TVDB's Anime genre or Sonarr's series
type, or animation whose original language is Japanese. Western animation isn't anime.

**Languages.** `[media]` in `homelab.toml` holds them, and `language` writes them. It edits
the `[media]` table in place, through a symlink if there is one, keeping comments. It
checks that the new file reads back before it replaces the old one.

```toml
[media]
audio = ["en", "ja"]       # best first, ISO 639-1; default: the desktop's language
audio_required = true      # the first must be there (default); false: only preferred
anime_audio = ["en", "ja"] # anime's own (default: audio)
subtitles = ["en"]         # what Bazarr fetches (default: the first audio language)
quality = "best"
seerr = true               # false: straight to the *arr apps
```

How they map onto Sonarr's and Radarr's profiles. A release's score is the sum of the custom
formats it matches, and a release under the profile's minimum score is never grabbed.
`profile_audio()` reads these scores:

| Your first audio language | The profile it takes | What the profile's scores do |
|---|---|---|
| English, required | `Remux-1080p - Anime (English audio)` | "Anime Dual Audio" +5000 and "Dubs Only" +4000, and a minimum of 3000. TRaSH's other formats can't reach 3000 without them, so a release with no English track is rejected |
| English, preferred | `Remux-1080p - Anime (English preferred)` | The same scores, no such minimum |
| Japanese or the original | `Remux-1080p - Anime` | TRaSH as published: "Dubs Only" -10000 |
| any | the one without a language rule | |

Live-action profiles with "Language: Not English" at -10000 count as English-required. The
homelab repository's Recyclarr config makes these profiles (its docs/arr-stack-setup.md,
"Audio language"). A lab without them gets the closest match, and the plan says the
language doesn't match.

**Subtitles.** `language subtitles` and `get` make a Bazarr language profile for your
subtitle languages when there's none, and make it the default for new series and films.
`get` gives the requested title that profile. `status` reads Bazarr's subtitles and missing
subtitles per episode. It says when Bazarr has no subtitle providers turned on, because then
it finds none.

**Status.** It joins Sonarr's, Radarr's and Lidarr's queues with the download clients, by
download id (a torrent's hash, SABnzbd's `nzo_id`). The progress, speed and time left come
from qBittorrent and SABnzbd, because the *arr queues lag behind them. Size and bytes
left also come from the client when available. A title’s totals count each download
id once; the item count and episode list still include every queue row. Stalled,
paused and waiting-for-details torrents are shown as such, while import errors
keep the app’s own state. The audio languages
come from the release names while downloading, and from the files' media info once they're
imported. With a name, it adds that title's seasons, monitoring, files below the profile's
target, failed downloads and why, and Bazarr's subtitles. If something is monitored, missing
and not downloading, it asks Prowlarr's indexers for the title (read-only). It says which
indexers answered with results, which with nothing, and which Prowlarr has paused for
failing.

**Is it there already?** Jellyfin and Plex are searched by title and matched on their TMDB,
TVDB or IMDb ids. Jellyfin also gives the resolution, the seasons, the episodes and the
audio languages.

**Size and space.** The estimate is the runtime times the profile's best quality's size per
minute, from the app's quality definitions (Recyclarr sets TRaSH's). It uses the preferred
size, else the middle of the minimum and maximum, else twice the minimum. The free space is
the root folder's, as the app reports it.

**Configuration.** One source per app. Every one is optional:

```toml
[[source]]
name = "seerr"
type = "seerr"
endpoint = "https://seerr.lab.example"
auth_ref = "@file:~/.local/share/bromigos/seerr-key"

[[source]]
name = "sonarr"            # also radarr, lidarr, prowlarr, bazarr: the name says which app
type = "arr"               # (or app = "sonarr"; else it asks the app)
endpoint = "https://sonarr.lab.example"
auth_ref = "@file:~/.local/share/bromigos/sonarr-key"

[[source]]
name = "qbittorrent"
type = "qbittorrent"
endpoint = "https://qbittorrent.lab.example"
auth_ref = "@file:~/.local/share/bromigos/qbittorrent-key"   # a WebUI API key (5.2+); or
                                                            # user_ref + auth_ref the password
[[source]]
name = "sabnzbd"
type = "sabnzbd"
endpoint = "https://sabnzbd.lab.example"
auth_ref = "@file:~/.local/share/bromigos/sabnzbd-key"

[[source]]
name = "slskd"
type = "slskd"
endpoint = "https://slskd.lab.example"
auth_ref = "@file:~/.local/share/bromigos/slskd-password"   # user_ref: its user, "slskd" by default
import_path = "/media/downloads/slskd"                     # its downloads folder, as Lidarr sees it
```

Jellyfin, Plex and Pinchflat are the sources the console already reads.

**The media library, `bromigos media`.** A terminal UI (Textual,
`homelab/lib/bromigos_homelab/mediatui.py`) over the same functions. `bromigos media` is
`homelab/bin/bromigos-media`; `bromigos lab media` with nothing after it opens it too, in a
terminal. Without a terminal, both print the Requests card instead.

- Tabs: TV (Sonarr), MOVIES (Radarr), MUSIC (Lidarr), YOUTUBE (Pinchflat), DOWNLOADS,
  UPCOMING, SEARCH (search, then the `get` form) and CHANNELS (the den TV). The header has the library's totals and
  the free space.
- Search (`7`, `a` or `Ctrl+F`) looks up titles in the connected services, including
  titles outside the library. Enter or the Search button runs the lookup; selecting
  a result opens the request form. It previews the plan automatically after each
  option change. Request stays disabled until the displayed plan matches
  the selected options. Confirmation locks the form while the request runs. Success
  dismisses it; an error restores the controls and remains visible. The media-type
  picker narrows the lookup, and
  the Have it column shows existing library matches. `/` filters tracked titles.
- A title's side table lists its seasons, its albums, or a season's episode files (`e`).
- Keys act on the row under the cursor: `m` monitor, `n` new episodes, `P` profile, `p` den playback, `f`
  search now, `o` and `O` open in Jellyfin and Seerr, `t` play (Jellyfin to mpv full
  screen, as the den TV opens a channel), `D` delete, `/` filter, `s` sort. Vim keys work
  beside the arrows, and every key, tab, row and button has a hint.
- Delete dialogs bind `Left`/`Right` to their buttons and Enter to the focused
  button or checkbox. `Up`/`Down` follows the focus order, skipping disabled controls.
  Cancel starts focused.
- `Ctrl+C` quits from the main screen. In an unconfirmed dialog, it cancels alongside `Escape`.
  `q` quits only outside text inputs and dialogs. Modal screens block background
  actions and tab changes. Confirmed changes run synchronously to completion.
- `Left`/`Right` and `h`/`l` select tabs while the tab bar has focus.
  `Down`/`j` enters the active tab's first table from the tab bar. `Up`/`k` at row zero
  returns to the tab bar. The tables share the lab's `HintTable` Vim bindings:
  `j`/`k`, `g`/`G`, `Ctrl+D`/`Ctrl+U`, and `h`/`l` or arrows between panes.
  `[`/`]` and `H`/`L` switch tabs from the main screen.
  The footer and action buttons follow the active tab; `?` opens keyboard help.
- The lab console's `M` opens it, and returns to the console when it closes.

- Channels use `bromigos_tvchannels.Store`, shared with the standalone GTK guide and
  live CLI. **Add to channel… (c)** below the active title tab opens add/remove/new
  choices; `c` opens the same picker. Choose an **Add to** entry, then **Apply channel choice**.
  The button retains table focus before opening, so a selected album stays selected.
  A diamond marks channel membership. Each row’s hover hint includes the channel
  names, and the selected row’s names stay visible beside the Add button. Membership
  hints update when channel contents change. The picker lists current memberships
  and replaces duplicate Add choices with **Already in … — remove**. The Channels tab shows contents, order, bumpers, screens and now/next;
  its controls edit picks, reorder, tune, rename and confirm deletion, with undo.
  A cache-only poll updates screens and now/next every five seconds without cancelling
  slower content fetches. Reordering keeps the selected channel or pick.
- STATIC, the mascot (`lib/bromigos_static_term.py`; his art from the art folder's
  manifest, `lib/bromigos_static_art.py`, else the code-drawn placeholder), hosts CHANNELS
  and the den play picker. The big figure shows snow while the list loads and the antenna when there are no
  channels. Beside the selected channel, his head watches when it's on air and whacks the
  set when it can't play. The picker's status line starts with his face, for example
  `[▒▒▒]` while reading. In kitty he's a picture: the kitty graphics protocol's Unicode
  placeholders, sent once per frame. Elsewhere he's half-block pixel art in the theme's
  colours, and on a 16-colour console or with `BROMIGOS_ICONS=ascii` he's plain text.
  `BROMIGOS_STATIC_TERM=kitty|blocks|text` picks one look. Frames are drawn in a worker
  thread at about 4 a second, never under reduced motion. `bromigos mascot off` removes
  him.
  All channel tests use sandbox config and stub control sockets.

The same changes are CLI verbs too: `library`, `monitor`, `profile`, `refresh` and `delete`.

**Deleting.** `delete_plan()` says exactly what goes and how much space it frees. `delete()`
then does it:

- a whole title: the app's own delete, with `deleteFiles` and, when asked, an import
  exclusion. Its Seerr entry and requests go too;
- a season, episode files or an album: just those files. A season or those episodes then
  stop being monitored, so they aren't fetched again;
- then Jellyfin and Plex rescan.

The TUI shows a Delete/Cancel dialog with Cancel focused first. The CLI asks you to type the title,
or takes `--yes`. VECTOR's `media_delete` deletes only when your latest words ask for it and
name the title. His terminal can't run `delete` at all.

**Tests.** `homelab/tests/test_lab_media.py` covers the profile picker, anime detection, the
languages, seasons and episodes, and every command. `homelab/tests/test_media_tui.py` drives
the TUI with Textual's pilot: every tab, the delete dialog (default Cancel, Delete and
a season), quitting from every tab, cancelling modals, arrows and Vim keys between tabs
and content, monitor, profile, open, search and request, and filter and sort. With
`MEDIA_SCREENSHOTS=DIR` it writes each tab as an SVG; the manual's pictures come from those. It runs them against a fake stack
(`homelab/tests/mediafake.py`): one local server that answers like Seerr, Sonarr, Radarr,
Lidarr, Prowlarr, Bazarr, Jellyfin, Plex, qBittorrent, SABnzbd and slskd. It uses the apps'
recorded answer shapes, with made-up titles and values.

## Tasks

A *fleet* is a set of coding agents that work through the issues of one business's
repositories by themselves. The Tasks card and `bromigos lab tasks` show what a fleet is
doing: which *tasks* need you, which are being worked on, which wait and which are done.
Both only read. The manual's [Lab console](../manual/src/lab.md#tasks-from-your-coding-agents)
page shows how to use them.

`fleet.py` holds the reading, the words and the picture. `adapters/labfleet.py` is the
source type.

### Where the tasks come from

A fleet has a *control repository*: the repository that holds its settings and its
scheduled job. That job keeps one issue there, titled exactly `Status`, with the label
`agent-state`. The issue's body is Markdown for people, then a `<details>` block with one
fenced `json` block. That block is the *feed*. bromigOS reads the feed and nothing else.

Name the control repository in `homelab.toml`:

```toml
[[source]]
name = "tasks"
type = "fleet"
repo = "my-org/agents"
```

| Option | What it does |
|---|---|
| `repo` | The control repository, as `owner/name`. |
| `label` | The label the Status issue carries. The default is `agent-state`. |
| `name` | The source's name. Give each `fleet` source its own. |

bromigOS asks GitHub through `gh`, with the login `gh` already has. It runs one `gh api`
call, which lists the repository's issues that carry the label. It takes the issue titled
`Status` that the job opened, as `github-actions[bot]`. bromigOS never stores a token and
never passes one. It keeps each answer for a minute, so the dashboard's 15-second refresh
doesn't ask GitHub that often.

For several businesses, add one source per control repository. The card then has a section
for each business, and `bromigos lab tasks` prints them one after another.

When the feed can't be read, the card is *unreachable* and says why in plain words:

- `gh` isn't installed. Install `github-cli`.
- `gh` isn't signed in. Run `gh auth login`.
- Your login can't read the repository, or the repository doesn't exist.
- The repository has no Status issue yet. The fleet's job writes it on its first run.
- The feed has a newer `schema` than this bromigOS reads. Update bromigOS.

### The words

Every surface uses the same words. The noun is *task*. A task sits in one of six
*lanes*, in this order, and its *phrase* says where it is: Needs you, With VECTOR, Proposed,
Working, Waiting, Done. With VECTOR holds work that stopped for a person but isn't yours to
decide (the fleet's lead, VECTOR, decides it): it is never shown, counted or told as Needs
you. A feed from before that lane says the same with a Needs-you task whose `owner_level` is
false, and bromigOS puts that task under With VECTOR too.

**The words are the fleet's own.** A feed gives each task its `lane` and its `phrase`, the
lanes' titles and counts, and a `headline`. bromigOS shows them as given and maps nothing
again. So a task of the feed's `waiting` list can stand under Needs you ("Not started ·
re-apply agent-ready yourself"), and new wording shows without a new bromigOS. A lane
bromigOS doesn't know goes after the six.

Three rules bromigOS adds:

- In the feed's `recent` list, only a merge is finished work ("Merged"). Work that ended
  without one ("Not merged · *why*": stuck, blocked, or turned down by a reviewer) is an
  *event*. It shows as a line under Done, and isn't a task of its own.
- A task whose `lane` is null is one the fleet leaves alone. It stands in no lane. The
  picture counts it (`ignored`).
- A reason is said once. When a phrase ends in the task's `why`, the row's own `why` is
  empty.

**A feed without those words.** A feed written before it carried lanes and phrases gets
them from `fleet.py`, and nowhere else. Each task stands in the lane of its list:

| The feed's list | Lane | Phrase |
|---|---|---|
| `needs_person` | Needs you | "Stuck · *why*" or "Blocked · *why*" |
| `proposed` | Proposed | "Proposed" |
| `working` | Working | by its stage, in the next table |
| `waiting` | Waiting | "Queued · *why*" for the kind `queued`, else "Waiting · *why*" |
| `recent` | Done | "Merged", or "Not merged · *why*" as an event |

| `stage` | Phrase |
|---|---|
| `agent` | By its `step`: "Starting" (`queued`, `prepare`), "Writing" (`agent`), "Checking the change" (`verify`), "Reviewing" (`review`), "Second review" (`second_review`), "Opening the pull request" (`finish`). "Working" when the step isn't known. |
| `checks` | "Checks running". "Waiting for checks" when no check has reported yet. |
| `review` | "Reviewing". "Second review" when `step` is `second_review`. |
| `fixing` | "Fixing". The round is the fleet's to count, so only the feed's own phrase says "Fixing · round 2". |
| `merging` | "Merging" |

The *headline* is one sentence, such as "2 need you · 3 working · 1 waiting · 4 merged
today". For a fresh feed it is the feed's own. Without one it is made the same way:
proposals only when there are any, and the merges left out when their count isn't known.
It says "Nothing needs you" only when the feed was read and is fresh. An account the
agents work through reads "Available" or "Resting until 15:45". Times are in the feed's
`timezone`.

### Fresh, stale and switched off

The feed says when it was written (`generated_at`) and when it goes stale (`stale_after`,
90 minutes later). `fleet.check` compares that with the clock:

| State | When | Headline |
|---|---|---|
| fresh | the clock is before `stale_after` | the counts |
| stale | the clock is past `stale_after` | "No update for 1 h 40 min" |
| off | the feed says `enabled` is false | "SWITCHED OFF" |

*Stale* means the fleet's job hasn't written for longer than it ever would while it runs.
Either someone switched the fleet off, or its job is disabled, or it's failing. A
switched-off fleet's job doesn't run, so it can't say so itself. From here, switched off
looks stale. A stale card still lists the last tasks the job wrote, and it's `warn`.

### What the card shows

For each business, the card has:

1. one row for the business, with its headline, when the feed was written and its accounts;
2. the tasks that need you, then the proposed ones, then the ones being worked on, at most
   eight in all;
3. a "+N more" row for the rest, the waiting ones included.

Each task row has `repo#number`, the phrase, the title and since when. Every row has a
hover hint with the task's link. The card is `warn` while a task needs you, or while a feed
is stale or switched off. `[console] hide` patterns match a task's `repo#number`.

The card needs no code of its own in the other views. The dashboard's STATUS tab, the Lab
deck and Settings › Lab draw every card of `bromigos lab status --json`, so they show
Tasks too.

### The command

`bromigos lab tasks` prints every task, lane by lane, with its links, 80 columns wide:

```text
EXAMPLE · 2 need you · 3 working · 1 waiting · 4 merged today
Updated 12:40 (Europe/Berlin) · my-org/agents
Accounts: 1 Available · 2 Resting until 15:45

NEEDS YOU (2)
  app#41  Stuck · 3 fix rounds and a clean restart did not make it green
      Checkout: totals are wrong when a coupon is applied
      since 09:12
      https://github.com/my-org/app/issues/41
      PR #44: https://github.com/my-org/app/pull/44
```

| Option | What it does |
|---|---|
| `--json` | Print the document below instead. |
| `--all` | List every finished task and each schedule's run with their links. Without it, Done is a count and a line each for the newest. |
| `--width N` | Wrap at N columns instead of 80. |
| `--repo OWNER/NAME` | Read this control repository, whatever `homelab.toml` says. |
| `--url URL` | Read [your lab's status mirror](#your-labs-status-mirror) at this address, whatever `homelab.toml` says. |

It exits 0 when every feed was read, is fresh and nothing needs you. It exits 1 when a task
needs you, a feed is stale or switched off, or one couldn't be read. With `--json` it exits
0 and the document says the rest, as `bromigos lab status --json` does.

`--json` prints `{"schema", "generatedAt", "configured", "state", "fleets", "errors"}`.
`state` is `ok`, `warn`, `unreachable` or `empty`. `errors` maps a source to why it
couldn't be read. The Lab board answers the same document at `GET /api/fleet`
([board.md](board.md#a-fleets-tasks)). Each entry of `fleets` is one business's picture,
from `fleet.view`:

```json
{"source": "tasks", "business": "Example", "control_repo": "my-org/agents",
 "state": "fresh | stale | off", "fresh": true,
 "headline": "2 need you · 3 working · 1 waiting · 4 merged today",
 "generated_at": "2026-11-28T11:40:03Z", "updated": "12:40", "timezone": "Europe/Berlin",
 "lanes": [{"id": "needs_you", "title": "Needs you", "count": 2, "omitted": 0,
            "rows": [{"label": "app#41", "repo": "app", "number": 41, "title": "…",
                      "phrase": "Stuck · …", "why": "", "when": "09:12", "today": true,
                      "url": "https://…", "links": [{"text": "PR #44", "url": "https://…"}]}],
            "events": []}],
 "counts": {"needs_you": 2, "working": 3, "today": {"merged": 4}, "seven_days": {"merged": 9}},
 "accounts": [{"number": 2, "state": "resting", "phrase": "Resting until 15:45"}],
 "schedules": [{"id": "weekly-review", "name": "Weekly review", "when": "mondays 07:00",
                "next": "Mon 30 Nov 07:00", "last": "Mon 23 Nov 07:00",
                "last_words": "filed a digest and 1 ticket", "url": "https://…",
                "tickets": [{"label": "site#20", "url": "https://…"}]}],
 "ignored": 1, "driver": "heartbeat", "warnings": ["…"]}
```

A lane's `count` is the feed's own count of its tasks, the ones it left out for room
(`omitted`) included. Done's `rows` are the merged tasks, and its `events` are the work
that ended without a merge. A merged row also says, when the feed knows, the run's
`account`, `turns`, `minutes` and `reviewers`. `schedules` are the fleet's scheduled jobs:
when each runs next, and what its last run did. `driver` says what started the run that
wrote the feed: `heartbeat` (the fleet's own clock), `schedule`, or null.

### The feed

The feed is one JSON object with `"schema": 1`. The fleet's own documentation is its
contract; this is what bromigOS reads of it. `fleet.parse_body` takes it out of the
issue's body, and refuses a body that doesn't hold exactly one line reading `` ```json ``.
It never searches a body for JSON, and it never reads the Markdown part. It also refuses
JSON that isn't an object, and any other `schema` number.

These are the fields bromigOS reads:

| Field | What it holds |
|---|---|
| `generated_at`, `stale_after` | when the feed was written and when it goes stale, in UTC |
| `business`, `control_repo`, `timezone` | the business's name, its control repository and its time zone |
| `enabled` | false when the fleet is switched off |
| `headline`, `lanes` | the fleet's own sentence, and each lane's `id`, `title` and `count` |
| `accounts` | each account's `number`, `state` (available or resting) and `until` |
| `working` | tasks on their way: `stage`, `step`, `attempt`, `account`, `started_at` |
| `waiting` | tasks left where they are, with `why` |
| `needs_person` | tasks that stopped: `kind` (stuck or blocked), `why`, `since` |
| `recent` | what ended in the last seven days: `outcome`, `at`, `why`, and the run's `account`, `turns`, `minutes` and `reviewers` |
| `proposed` | tasks that wait for your yes, with `filed_at` |
| `schedules` | the scheduled jobs: `id`, `name`, `when`, `next_at`, `last_run_at`, `last_words`, `tickets` and their addresses |
| `ignored`, `driver` | how many tasks the fleet leaves alone, and what started the run that wrote the feed |
| `counts` | `today` and `seven_days`: started, merged, stuck, blocked, rejected |
| `warnings`, `omitted` | what the job couldn't read, and how many rows each list left out for room |

Every task has `repo`, `issue`, `pr`, `title` and its addresses (`url`, `issue_url`,
`pr_url`, `run_url`), and its `lane` and `phrase`. A feed from before those words has
neither, and reads as [The words](#the-words) says.

bromigOS ignores a field it doesn't know. When an expected field is missing, the picture
leaves that part out and says so under `warnings`. Nothing crashes.

### Text other people wrote

A task's title, a reason and a warning are text someone else wrote. Before any of it
reaches a terminal or a card, `fleet.clean` does four things:

- it removes terminal escape sequences and control characters;
- it removes invisible characters, such as zero-width ones and the controls that reverse
  the direction of text;
- it puts the text on one line;
- it cuts it to a fixed length, with "…" where it was cut.

Nothing reads that text as markup. The dashboard shows a card's cells and row hints as
plain text, so `[bold]` stays `[bold]`. An address is shown only when it's a plain `http`
or `https` one.

### Your lab's status mirror

This part is optional. A fleet can leave a copy of its feed with a *status mirror*: a
small service of the fleet's own, inside your lab, that holds each business's newest
feed. A screen in the lab can then show the tasks with no GitHub login. bromigOS doesn't
ship a mirror. A `fleet` source with `url` reads one instead of a repository:

```toml
[[source]]
name = "tasks"
type = "fleet"
url = "http://status-mirror.mylab.example:8082/v1/feed"
```

The mirror answers a GET with `{"schema": 1, "feeds": [{"business", "received_at",
"feed"}, …]}`, where each `feed` is a feed as above and `business` is the mirror's name
for it. The card gets one section per business. `business = "example"` keeps one of them.
`auth_ref` and `tls_ca` work as for any [source](homelab.md#a-source).

A mirror holds nothing for up to ten minutes after its own restart, until the fleet's next
run. The card then says "no report yet". `fleet.fetch_url` sends an earlier answer's `ETag`
back, and an unchanged answer costs a 304.

The [Lab board](board.md#a-fleets-tasks) reads the same mirror through its job follower,
with a `[[fleet]]` table in `labjobs.toml`, and keeps the last report it got.

### Tests for tasks

`homelab/tests/test_lab_fleet.py` reads two recorded feeds with made-up names: an issue
body from before the feed carried lanes and phrases (`tests/fixtures/fleet-status-body.txt`),
and a status mirror's answer with them (`tests/fixtures/fleet-mirror.json`). It runs a
stand-in `gh` and a stand-in mirror on this machine, so it needs no network and no GitHub
login. It covers:

- the refusals: no fence, two fences, JSON that isn't an object, another schema;
- fresh, stale and switched off;
- the phrase of every stage, and `lane`, `phrase`, lane counts and `headline` given by the
  feed;
- events under Done, tasks the fleet leaves alone, and the schedules;
- the mirror: its answer, an unchanged one (304), an empty one, and what isn't one;
- missing fields, one at a time;
- hostile titles: escape sequences, line breaks, direction controls, very long ones;
- the card through the console, and the command's text (`tests/golden/lab-tasks.txt`) and
  JSON.

## Models

```bash
bromigos lab models                    # the GPUs, then each server: what's loaded, files on disk
bromigos lab models --all              # every model file ComfyUI has, by folder
bromigos lab models load NAME          # load an Ollama model
bromigos lab models unload NAME        # unload an Ollama model
bromigos lab models unload comfyui     # free what ComfyUI holds
```

`load` keeps an Ollama model loaded for 30 minutes after its last use. When a name is on
several servers, `--source` picks one.

Unloading goes through each server's own API. It never restarts anything:

- For ComfyUI, it calls `POST /free`. ComfyUI applies it between prompts, so a running job
  finishes first. This is the same call ComfyUI's idle-unload sidecar makes after a few
  quiet minutes.
- For Ollama, it sets `keep_alive` to zero.
- The voice service's models are never unloaded from here, because VECTOR speaks through
  them.
- A vLLM server serves its model for as long as it runs.

ComfyUI loads what a job needs by itself. Loading ahead of time buys little, because a
cold start reads from fast local storage.

For the catalog's `recommend`, `plan`, `pick`, `tiers`, `upgrades`, `refresh` and `check`,
see [lab-models.md](lab-models.md).

## Jobs

A *job* is a piece of work the lab's GPUs do for you, such as an image or a voice line.

```bash
bromigos lab run image --prompt "a lighthouse at dusk" --aspect 16:9
bromigos lab run image world-painting --prompt "Tidewell at low tide"
bromigos lab run image-edit --input pic.png --prompt "make the sky stormy" --mask m.png
bromigos lab run cutout --input pic.png
bromigos lab run 3d --input cutout.png
bromigos lab run upscale --input pic.png --scale 2
bromigos lab run hologram --prompt "a brass telescope"
bromigos lab run voice --text "The relays are lit."
bromigos lab run transcribe --input talk.m4a
bromigos lab run batch-llm --input prompts.txt
bromigos lab run creature-loop --input creature.png --prompt "a veilwing drifting, fins rippling"
```

To see what can run on your lab, and why something can't:

```bash
bromigos lab run --kinds
bromigos lab run --presets
```

To follow the queue:

```bash
bromigos lab jobs                 # newest first; --all for every job
bromigos lab jobs watch           # follow the queue until it settles
bromigos lab jobs logs ID         # one job's log
bromigos lab jobs cancel ID
bromigos lab jobs retry ID
```

### Job kinds

The VRAM column is the peak each job adds on its GPU. It was measured on a 32 GB card on
2026-10-08 and 2026-10-09.

| Kind | Runs on | Peak VRAM it adds |
|---|---|---|
| `image`, `image-edit` | ComfyUI with Qwen-Image-2512 (stills) and Qwen-Image-Edit-2511 (edits), both Apache-2.0, through `bromigos art make` | 15.1 GiB for a 1024-pixel still, measured with the older Qwen-Image 2.1. The queue raises it as it sees the new models' jobs |
| `cutout` | ComfyUI with Lucida | 1.0 GiB for a 1536-pixel image |
| `3d` | ComfyUI with Pixal3D, shape only | 10.2 to 12.5 GiB |
| `hologram` | the three above, then VECTOR's bake into a hologram | its largest step |
| `voice` | the voice service | none: its models stay loaded |
| `transcribe` | the voice service's Whisper | none |
| `batch-llm` | the lab's LLM server, the homelab `llm` in targets.toml | none: the server holds its memory |
| `video` | ComfyUI with Wan 2.2 TI2V-5B, through `bromigos art make video.loop` | 17.4 GiB for a 5-second 720p loop |
| `upscale` | ComfyUI with SeedVR2 7B, through `bromigos art make` | 8.5 to 8.7 GiB for an image at 2x |

Some details:

- A `cutout` takes about 2 seconds. A `3d` job takes 35 to 57 seconds. If the concept was
  seen from above, the mesh is stood upright afterwards.
- An `upscale` job makes an image or a short clip twice as large by default. `--scale`
  sets the factor, up to 4. The factor is lowered when the result would be bigger than
  the workflow makes: 8.4 megapixels a frame, or 120 megapixel-frames for a whole clip.
  An image at 2x takes 12 to 16 seconds, and a 5-second loop about 39 seconds.
- A `hologram` job goes from concept to cutout to 3D mesh, then VECTOR's `make-holo.py`
  bakes it into `~/Pictures/bromigos/lab/hologram/<name>/`.
- `voice` uses `/v1/audio/speech`, or `/v1/tts/stream` with a stored voice (`--voice ID`).
- `transcribe` uses `/v1/stt`. ffmpeg converts the audio first.
- A `video` job makes a seamless loop from a still in about 146 seconds. With
  `--alpha luma`, it's matted for a world.
- With an `ocr` source, there's also an `ocr` kind ([homelab.md](homelab.md#the-ocr-job-kind)).
- With the catalog's bench turned on, there's also `catalog-bench`
  ([lab-models.md](lab-models.md#measured-on-your-lab)).

### Presets

A *preset* is a job kind with ready-made options. Name it after its kind, as in
`bromigos lab run image world-painting`, or on its own, as in
`bromigos lab run creature-loop`.

| Preset | Kind | What it makes |
|---|---|---|
| `world-painting` | `image` | a wide 16:9 painted scene at 2048 pixels, for a world's background |
| `hologram` | `hologram` | a new hologram of a subject, made and baked on the lab |
| `voice-line` | `voice` | one short line in the voice service's default voice |
| `creature-loop` | `video` | a creature on black as a matted 5-second loop, for a world's live layer |

Measured numbers that jobs share live in `homelab/share/lab/jobs.toml`
([homelab.md](homelab.md#measured-kinds-jobstoml)).

### The queue

The queue is a user service, `bromigos-lab.service`, which runs `bromigos lab serve`.
`bromigos lab run` starts it when it isn't running. To keep it running:

```bash
systemctl --user enable --now bromigos-lab.service
```

Its state lives in `~/.local/state/bromigos/lab/`: a JSON file and a log per job.

**Heavy jobs** are the GPU kinds. They run one at a time, in the order they came. One
starts only when its GPU has room:

- the free VRAM, plus what an idle ComfyUI holds and would give back, must cover the
  kind's peak;
- on top of that, `[lab] voice_reserve_mib` stays free for the voice service, 1024 MiB by
  default;
- while ComfyUI is busy with someone else's prompts, the job waits.

A waiting job says why, for example: `waiting for VRAM: needs 15.1 GiB, 12.0 GiB can be
had, 1.0 GiB stays free for the voice service`. A job that could never fit fails at once.

ComfyUI doesn't report all the VRAM its loaded models use. So when a heavy job is short
of VRAM and ComfyUI is idle, the queue asks ComfyUI to unload its models (`POST /free`),
at most once every two minutes. The job then starts within seconds, instead of waiting
for the idle-unload sidecar.

**Light jobs** are voice lines, transcriptions and LLM batches. They run beside the heavy
ones, one at a time per backend, so a long batch never crowds the voice service.

The queue measures each heavy job: the most free VRAM its GPU lost while it ran. It keeps
the largest per kind in `vram.json`. The gate uses the larger of that and the kind's
measured number.

The queue never stops, restarts or reconfigures anything on the lab.

Results land in `~/Pictures/bromigos/lab/<kind>/`, and a notification says when a job
finishes or fails. Cancelling a running image job also removes its prompt from ComfyUI.

**Homelab first.** No job uses a paid provider unless you pass `--cloud` for that job.

**Each job's trust label.** Every job says where its data may go:

| Label | Means |
|---|---|
| Lab only | It runs on your lab's own models. Its prompt, text and files are not sent to a paid cloud provider. |
| Cloud allowed | It was started with `--cloud`, so its prompt, text and files may be sent to a paid cloud provider. |

The label shows in `bromigos lab jobs`, in the console's Jobs tab (its `data` column), in
Settings › Lab › Recent jobs and on the LAB JOBS widget. It comes from the job's own
`cloud` flag. A job file older than the flag counts as Lab only, because it ran in the lab.

For scripts, `bromigos lab jobs list --json` gives each job a `trust` object. The queue
works it out each time it reads a job, and never stores it in the job's file:

```json
"trust": {"level": "cloud", "label": "Cloud allowed", "hint": "Cloud allowed: it was started with --cloud, …"}
```

`level` is `lab` or `cloud`.

## The doctor

`bromigos lab doctor` runs every check in parallel and prints what's wrong, each with a
fix. It only reads.

| Option | What it does |
|---|---|
| `--all` | Show the checks that passed too. |
| `--check ID` | Run one check. |
| `--json` | Print the findings as JSON. |

| Check | What it looks at |
|---|---|
| `sources` | every source answers for every capability it provides |
| `dns` | each source's host name resolves here |
| `names` | on your lab's private network: this computer resolves the network's names to the machines' own addresses, never the router's. The fix is one action, `bromigos lab network names --fix` ([lab-network.md](lab-network.md#the-labs-names)) |
| `tls` | each HTTPS source's certificate is trusted here: amber under 21 days left, red under 7 |
| `gpu` | the driver sees each GPU, and the media server sees CUDA |
| `disk` | root disks, NFS and SMB shares, and storage pools: amber from 85% full, red from 95% |
| `backups` | the last good backup of each `backups` source |
| `argo` | GitOps apps out of sync, or degraded |
| `tokens` | your Vault login's expiry, and each `[console] tokens` entry's `expires` metadata |
| `targets` | `targets.toml` points at services that answer |
| `ghosts.names` | with a `ghosts.toml`: the session store's name resolves here, and so does this computer's own name on your lab's private network (Tailscale or Headscale). When the private network is up but its names don't resolve, the fix is the same one action, `bromigos lab network names --fix` |
| `ghosts.status` | each of your companies, as `bromigos ghosts status` sees it with your own sign-in: a connection that needs signing in again, one connected but not picked up by the lab within the time it promises, Google with no customer-material marking, jobs on the lab's models with no gateway key, every Claude account resting, a broker that went quiet ([ghosts.md](ghosts.md#is-everything-on)) |
| an adapter's own | anything a source checks about itself, such as certificates, the NAS or dynamic DNS |

The `tokens` check reads Vault *metadata* only, never a secret's value. An entry looks like
`[console] tokens = [{ name = "…", vault = "kv/path" }]`, with an `expires` date in the
secret's custom metadata.

To add a check, see [Doctor checks](homelab.md#doctor-checks).

## The Lab deck

A *deck* is a full-screen holographic view drawn by the live layer, the program that
draws bromigOS's animated background. The Lab deck is the console as a hologram. Open it
with **Super+Shift+H**, from the menu's HOLOGRAMS group, or with `bromigos-live lab`.

```bash
bromigos-live lab                 # toggle it, as the key does
bromigos-live lab open
bromigos-live lab close
bromigos-live lab focus gpus      # drill into a card or a node
bromigos-live lab clear
```

A hologram of a server rack stands in the middle. Its parts light up from the console's
cards:

| Part | Lit by |
|---|---|
| SWITCH | the services: red when one is down |
| NODES | the nodes: red when one is down or its disk is nearly full |
| GPU SERVER | the GPUs: amber when hot, pulsing while one works |
| STORAGE | disks and NAS shares, fullest first |
| POWER | what the GPUs draw |
| FRAME | GitOps apps and firing alerts |

The nodes orbit the rack. Each GPU node has a ring for its VRAM, which spins while the GPU
works, with the pods using it named underneath. Two GPUs serving one model together are
joined by a beam.

Along the bottom are dials and the job queue. The dials show nodes up, the biggest GPU's
VRAM, healthy GitOps apps, the fullest disk and firing alerts. The queue shows the media
GPU's VRAM, split into what others hold, what ComfyUI holds, what's kept for the voice
service and what's free, and then the jobs.

Hover anything for what it is. Click a rack part, a node, a dial or a card on the right
to list its items, as `--card` prints them. Backspace goes back.

The deck reads the cards every 10 seconds and the queue every 2 seconds, only while it's
open. Without VECTOR's hologram renderer, the rack is a wireframe, lit the same way. Under
reduced motion, nothing pulses or spins.

## Settings › Lab

The Lab page in Settings shows the same things in a window: the status, the GPUs and
models, the model planner, recent jobs with their results, the doctor's findings and where
AI runs. It reads `bromigos lab … --json` in the background, so the window never blocks.
From there you can free what ComfyUI holds. It doesn't change the lab otherwise.

## Link this computer to your account

`bromigos lab link` makes this computer a lab on your Bromigos account without a phone at
hand. It works in any terminal, over SSH too.

1. It runs BRODEC's lab bridge, `sudo brodec-lab connect` (install it first with
   `sudo pacman -S brodec-lab`). The bridge prints a short code like `KX7-42Q`, the
   address `https://bromigos.org/link` and a QR code of it.
2. On any phone or computer, open that page (or scan the QR code), sign in to your
   Bromigos account, check the computer's name and system, and approve it as your lab.
3. The bridge pairs with your account and `bromigos lab link` starts its service, so
   VECTOR answers from this computer.

The lab's keys are made on this computer and never leave it. The website never vouches
for them: open BRODEC on your phone afterwards and verify VECTOR with the seven emoji.

For power users:

- `bromigos lab link --intent hosted` links your account for a lab Bromigos hosts instead.
  You choose and pay for it on the website, and nothing is paired here.
- `--name NAME` names the lab (by default the bridge's `BRODEC_LAB_NAME`, or the host
  name), `--timeout S` gives up after S seconds, and `--no-start` leaves the service alone.
- `--json` prints one JSON event per line for a setup screen: `code` (`user_code`,
  `verification_uri`, `qr`, `qr_svg`, `qr_text`, `fingerprint`), `expired`, `approved`,
  `paired`, `hosted`, `failed` (with a `code`: `denied`, `timeout`, `already_paired`,
  `rate_limited`, ...), then `service`. `brodec-lab connect --json` prints the same
  without the `service` event; the welcome tours call it through `lab_link_argv()` in
  `lib/bromigos_firstrun.py`.
- The desktop's welcome tour does the same on its Your lab step, in the window: **Make
  this computer a lab** or **Get a hosted lab** (**Host this**, under its tile, goes
  straight to it), then the QR code and the short code. It
  runs the bridge through pkexec and stops it when you cancel, and starts the service
  after pairing. Settings › Lab › **Your Bromigos lab** opens that step again
  (`bromigos welcome --step lab`).
- Exit codes: 0 linked (or approved for a hosted lab), 1 not linked, 3 the bridge isn't
  installed, 130 cancelled.

## A service identity

The platform keeps a few accounts that belong to no person. One example is a company's desk check (`desk-check-<company>`), which drives the desk's live page before a call. Each account is defined in the platform repository at `identity/kratos/service-identities/<name>.json`, and its password lives in Vault. `bromigos lab identity add <name>` gets one ready on a computer that has your Vault login (`vault login`) and a gcloud sign-in as a project owner.

It needs no checkouts of yours. It fetches the platform and lab repositories itself, into its own copies under `~/.cache/bromigos/repos/`, and brings them to the newest commit on GitHub every run. It uses the same access your own `git pull` does. Offline, it uses the copy it has and says how old it is. Your own checkouts are never touched, so work in them is safe. A clone you make at `~/.cache/bromigos/repos/<name>` yourself is used as it is and kept up to date. `--platform PATH` and `--homelab PATH` use a folder of yours instead, as it is.

```
bromigos lab identity add desk-check-example-co --vault-tag desk-check            # checks and says, changes nothing
bromigos lab identity add desk-check-example-co --vault-tag desk-check --apply    # does the three steps
```

1. **The password.** A random one goes into Vault where the definition's `password_in_vault` says. It is written only when there is none. An entry that holds other fields but not this one is left untouched, and the command says so. The password is never shown.
2. **The identity.** The platform's seeder (`identity/deploy/gcp/seed-vault-identity.sh`) makes or updates the identity. It prints the identity's uid, which is what the lab names it by, for example in a company's members.
3. **Its Vault policy and role.** The lab's playbook `ansible/playbooks/services/vault.yml` runs with `--tags <tag>`: first `--check`, then for real. The tag comes from `--vault-tag`, else from `vault_tag` in the definition's `metadata_public`. With neither, this step is left out and the command says so.

Before any step, it checks that every step can run (the seeder, `node`, `npm`, `gcloud`, `vault`, `ansible-playbook` and the playbook). With `--apply` it also checks your gcloud sign-in, for the account the platform's own deploy settings name. When the sign-in has expired, it runs `gcloud auth login` in your terminal first, then goes on. It stops at the first step that fails. Each step is safe to run again, so after a fix you run the same command. A password already in Vault says "already there, kept" and is never replaced.

The playbook's own screen is cut down to plain lines: each task that adds or changes something, the playbook's own messages, and any failure with Ansible's reason. There are no cows and no timing tables.

## A sign-in client

Some of the platform's sign-in clients belong to a service in the lab, such as the lab forge (`homelab-forgejo`). Their secret must be the same in the account system and in the lab, so it lives in the lab's Vault, where the client's file says (`identity/hydra/clients/<client>.json`, `metadata.secret_in_vault`). `bromigos lab identity client <client>` gets one ready, with your Vault login and a gcloud sign-in as a project owner, using its own up-to-date copy of the platform repository as `identity add` does.

```
bromigos lab identity client homelab-forgejo            # checks and says, changes nothing
bromigos lab identity client homelab-forgejo --apply    # does the two steps
```

1. **The secret.** A random one goes into Vault, only when there is none. It is never shown.
2. **The client.** The platform's script `identity/deploy/gcp/seed-vault-client.sh` creates or replaces the client in the account system with that secret.

Both steps are safe to run again: an existing secret is kept, and the client is replaced with the same one. The lab's service reads the secret from Vault by itself.

## The lab's Vault policies

Some changes to the lab are Vault policies and sign-in roles, and the lab's own playbook applies them with the root login of the person who runs it. One example: a company joins the connections receiver (the lab repository's `ansible/roles/vault/defaults/main.yml`, `connections_receiver_businesses`), so `bromigos company setup` and `bromigos connect` may write its entries. The change is merged in the lab repository first. Then an owner applies it:

```
bromigos lab vault apply connections            # the playbook's check: what it would add or change, changes nothing
bromigos lab vault apply connections --apply    # the check, the playbook, then the check again
```

- **The lab repository.** The command fetches its own copy, into `~/.cache/bromigos/repos/homelab`, newest from GitHub on every run, the same as `bromigos lab identity add`. Your own checkouts are never touched. `--homelab PATH` uses a folder of yours instead, as it is.
- **The tag.** It must be one of the playbook's own tags: the playbook and its roles' tasks are read for them, and Ansible's special tags (`always`, `never`) are left out. Any other tag is refused, and the command lists the tags there are.
- **Your Vault login.** The playbook uses yours: `$VAULT_TOKEN` when it is set, else `~/.vault-token` (`vault login`). With `BROMIGOS_BUILDER` set (a builder's session) it uses the builders' token, `~/.config/bromigos/builders.vault-token`, instead of `~/.vault-token`, and the command says so; that token can't make keys. The command says which one, and never shows the token. Without one, it stops before anything runs.
- **What it shows.** Only each task that adds or changes something, the playbook's own messages, and any failure with Ansible's reason. Each line comes as soon as its task is over. After a minute without a line it says which task it is at. Anything that looks like a key is hidden. After `--apply`, the second check should show nothing left to change.

Exit status: 0 done (or, without `--apply`, the check passed), 1 the playbook failed, 2 a bad option or a tag the playbook doesn't have, 3 something it needs is missing (`ansible-playbook`, a Vault login, the lab repository).

## A company's egress CA

A company's egress proxy (the lab repository's `helm/egress-proxy`) needs one Vault entry, `secret/homelab/arc/egress/COMPANY`:
- its CA (`ca_crt`, `ca_key`), which may sign certificates only for the hosts the proxy reads (X.509 name constraints);
- its proxy token (`proxy_token`), which the company's account broker also reads.

The builders' Vault login can't write there, so the step is yours:

```
bromigos lab egress-ca sandbox                       # says what it would write, changes nothing
bromigos lab egress-ca sandbox --apply               # a new CA and proxy token
bromigos lab egress-ca bromigos --recertify --apply  # the same key, a new certificate with the list's names now
```

- **The names.** They are the lab repository's own `scripts/egress-ca.sh` `permitted` list, from the command's own copy of the repository (fetched newest each run, as `bromigos lab vault apply` does).
- **An entry that is there.** It is never replaced by a new key here, because that would break every running shell. `--recertify` adds names, keeping the key and the proxy token. A rotation is the lab repository's own runbook (`docs/egress-proxy.md`, "The lane's CA").
- **What it shows.** Whether the entry is there (from its metadata, never a value), what it would write, and the names. With `--apply` it also shows the script's own lines: the certificate's subject, names, end date and fingerprint. A line that looks like a key or token is never shown.

Exit status:
- 0: done (or, without `--apply`, ready);
- 1: the script failed;
- 2: a bad option or company name;
- 3: something it needs is missing (`vault`, `openssl`, a Vault login, or the entry for `--recertify`).

## The gateway's keys

The lab's model gateway (LiteLLM) gives each app and company a key of its own. The keys whose model lists are code are named in the lab repository's `helm/litellm-wrapper/files/managed-keys.yaml`. A merged change to a key that is already there applies itself (the chart's `litellm-keys-reconcile` job). A new key is made by the lab's own playbook, `ansible/playbooks/services/litellm-keys.yml`: it reads the gateway's master key from Vault, writes a new value into the Vault field the file names first, and only then makes the key in the gateway with exactly that value. A run that stops halfway is finished by running the command again: the gateway never has a key whose value Vault doesn't hold. That needs your Vault login (the builders' can't, by design), so the step is yours:

```
bromigos lab gateway-keys            # the playbook's check: which keys it would make or update, changes nothing
bromigos lab gateway-keys --apply    # the check, the playbook, then the check again: every key there by its alias
```

- **The lab repository.** The command fetches its own copy, into `~/.cache/bromigos/repos/homelab`, newest from GitHub on every run, as `bromigos lab vault apply` does. The playbook runs only from the current `master` with no changes to tracked files (its `checkout_current` role stops it otherwise, so an old copy can't set keys back to old lists). The command checks that first. `--homelab PATH` uses a folder of yours instead, which must be the current `master` too.
- **What it lists.** Each key by its alias: *would make* (LiteLLM has no key with that alias; the playbook makes it, its value in Vault first, or with the value Vault already holds), *would set the model list of* (the key is there with other models), or *already right* (the key is there with its model list, and the value in its Vault field opens it). After `--apply`, the second check must find every key there, with its model list. Otherwise the command says which ones aren't and exits 1. A key the gateway has whose Vault field is empty or holds another value is never *already right*: the check stops on it before anything changes, naming the alias and the Vault path and field (the lab repository's `docs/SERVICES.md`, "A key whose value is lost").
- **Your Vault login.** The playbook uses yours: `$VAULT_TOKEN` when it is set, else `~/.vault-token` (`vault login`). With `BROMIGOS_BUILDER` set (a builder's session) it uses the builders' token, `~/.config/bromigos/builders.vault-token`, instead of `~/.vault-token`, and the command says so; that token can't make keys. The command says which one, and never shows the token. Without one, it stops before anything runs.
- **What it never shows.** A key's value. It shows aliases, model lists and the Vault path and field a new key goes to. The playbook hides every task that handles a key, and a line that looks like a key or a token is never shown.

Exit status: 0 done (or, without `--apply`, the check passed), 1 the playbook failed or a key isn't there after it, 2 a bad option, 3 something it needs is missing (`ansible-playbook`, a Vault login, the lab repository or its current `master`).

### A new value for a key

When a key may have been read by something it wasn't meant for, give it a new value. This is for the keys a person's own computer uses; the lab's playbook (`ansible/playbooks/services/litellm-key-rotate.yml`) lists them. `NAME` is the key's alias there. For the key your own `ghost` uses:

```
bromigos lab gateway-keys --rotate NAME            # what it would do, changes nothing
bromigos lab gateway-keys --rotate NAME --apply    # the new key, its value straight into Vault
bromigos ghost setup --no-tickets                  # ghost takes it from Vault, trying it first
ghost run "Say ok"                                 # ghost answers on it; then restart its open sessions
bromigos lab gateway-keys --retire NAME            # when the old key was last used
bromigos lab gateway-keys --retire NAME --apply    # the old key is deleted
```

- **Nothing is cut off in between.** `--rotate` renames the old key to `NAME-old`, and it works until `--retire`. If a step stops halfway, run the same command again: it goes on from there. Vault holds a working key throughout.
- **`--retire` checks first.** It refuses while Vault doesn't hold the new key, until the new key has answered a model call (a setup that failed is easy to miss), and while the old one was used in the last ten minutes: something still runs on it. `--now` skips the last two checks, for a key somebody is misusing.
- **Neither shows a value.**

## The owner's steps

Some jobs in a lab need its owner's own sign-in: making a key only Vault and the owner hold, or changing who may publish. The lab repository keeps them as short lists, and one command goes through a list:

```
bromigos owner-steps NAME
```

It shows the list, signs you in to Vault and Google once when a step needs it, then does each step: a dry run, your yes, and the change. The code is `homelab/lib/bromigos_homelab/ownersteps.py`.

**The list** is `owner-steps/NAME.json` in the lab repository:

```json
{
  "title": "Set up the backups",
  "google_account": "you@example.com",
  "steps": [
    {
      "title": "Make the backup key",
      "why": "Without it nobody can read the backups when the lab is gone.",
      "repo": "homelab",
      "script": "scripts/backup-key.sh",
      "needs": ["vault"]
    }
  ]
}
```

| Field | What it is |
|---|---|
| `title`, `why` | What the owner reads. One plain sentence each. |
| `repo`, `script` | The repository, and the script's path in it. The script is executable. |
| `needs` | The sign-ins the step uses: `vault`, `google`, both, or left out. |
| `google_account` | The Google account to sign in as. Left out, it's the active one. |

**A script** keeps to this:

- **With no arguments, it's a dry run.** It says what is there and what would change. It changes nothing and asks nothing, and its input is closed. It exits 0. When there is nothing to do, it prints a line that starts with `Already as wanted`. When it can't tell, it exits with another status, and its last line says why.
- **With `--apply`, it makes the change.** It has the terminal to itself, so it may ask, and reads the answer from its standard input. It reads the change back, prints the command that undoes it, and exits 0 only when the change is there. When it fails, its last line on stderr says why: the end of the run repeats it. When the change was sent but can't be seen yet, it exits 75 with a last line that says so, and the end lists it under "Check again". It's safe to run twice.
- **It never prints a secret, starts a sign-in or writes into its own checkout.** That checkout is deleted after the step, so the undo command must work from any folder.

**What runs is merged code only.** Each step gets a fresh copy of its repository's default branch at its newest commit, made for that step. A branch, or a changed file in bromigos's own copy, is never used. When the repository's server can't be reached, the step is refused rather than run from an old copy. A copy that changes between the dry run and your yes is refused too. A script that isn't merged yet is "not ready yet", and the other steps go on.

Which commit each step ran, and how it ended, is in `~/.local/state/bromigos/owner-steps.log`.

Without a terminal it does the dry runs only. Exit status: 0 everything is done, 1 something isn't, 2 a wrong name or list, 3 the list couldn't be fetched.

### Where the repositories come from

Every `bromigos lab` command that fetches a repository of the lab's asks one place for its address (`homelab/lib/bromigos_homelab/managedrepos.py`). It's GitHub unless your private overlay (`bromigos-private edit`) says otherwise:

```yaml
repos:
  default: https://git.example.net/my-lab    # every repository, from this server
  platform: https://git.example.org/me/platform.git    # one with an address of its own
```

A lab that moves its repositories to its own Git server changes `repos.default`. The copies already on this computer follow on the next run.

## The sandbox VECTOR

The lab proves VECTOR end to end with nobody real: a second VECTOR, `@vector-sandbox:brodec.ai`,
whose one owner is the sandbox tester, a test person, driven every hour and after every change by
the lab's own proof (the lab repository's `docs/sandbox.md`, "The sandbox's lead and VECTOR" and
"The VECTOR proof"). What it needs that only you may do is one command:

```
bromigos lab sandbox setup            # checks each step and says what it would do, changing nothing
bromigos lab sandbox setup --apply    # does each step that isn't in place yet, and says what it did
```

In order, each with your own login:

1. **Vault.** The lab's Vault playbook for the tags `builders`, `vector-delegation` and
   `sandbox-vector-proof`, as `bromigos lab vault apply TAG` does (its check, the playbook, the
   check again), with your Vault login.
2. **The gateway's keys**, as `bromigos lab gateway-keys` does: among them the sandbox lead's
   `sandbox-lead`, the lab's own models only.
3. **The sandbox's secrets that nobody chooses**, made when missing, with your Vault login: the
   sandbox VECTOR's entry (`homelab/arc/sandbox/vector`: its Matrix password, its identity's and
   store's keys, its stub brain's key, its switch) and the tester's Matrix recovery key. Each is 32
   random bytes made in memory and written to Vault on stdin, never shown, never in a command's
   arguments, never logged. A field that is there is kept, never replaced. The builders'
   `scripts/sandbox-secrets.sh` stays only as the fallback for a lost one.
4. **The sandbox VECTOR's Matrix account**, with that password from Vault (read into memory, never shown). Sign-up on the homeserver is closed, so it is
   made the way an admin makes an account there: `!admin users create-user`, sent into the admin
   room `#admins:brodec.ai` as you. You type your Matrix password once; it is kept nowhere, and
   your session is signed out after. The command and the server's answer are redacted from the
   room at once, so the password doesn't stay in its history. Then it signs in once as the
   account, to prove the password and set its display name. If the admin room were encrypted, the
   server couldn't read the command: then it says so and gives the one paste,
   `bromigos lab sandbox setup --admin-command | wl-copy` (to a pipe only).
5. **The tester's BRODEC record.** The platform's `brodecMatrixToken` gives a Matrix sign-in only to
   an account with a `users/<account id>` document (or an `admins/` entry). The command writes the
   tester's with your gcloud login. That's the one `--gcloud-account` names, else the first
   signed-in account bromigos-org lets read (the active one first; it never switches which is
   active), and it says which it used. It writes it with
   one field, `sandboxTester: true`. No callsign: a public profile (`profiles/<callsign>`, the page
   at bromigos.org/u/…) is made only by claiming a username, so there is none. The platform's own
   trigger adds the signed-in-only card `operatives/<id>` with the id alone.

**Running it again is safe.** Each step checks first: the playbook's check finds nothing to change,
the secrets are kept, the account already signs in with Vault's password, the record is already there. It says so and
changes nothing.

**One run.** `bromigos lab sandbox setup --apply` does every step in one go. After it, the tester (a
builder signed in as it) runs `bromigos company setup sandbox`, and then the lab repository's
switch-on pull request merges.

Exit status: 0 done (or, without `--apply`, ready), 1 a step failed (it says which and why),
2 a bad option, 3 something it needs is missing.

## The gateway's LAN names

The lab's web apps are reached on the LAN by a name of their own, `NAME.<lab domain>`. The gateway answers for those names and its own proxy sends each one on to its app, with the lab's wildcard certificates. The names are the lab repository's `ansible/inventory/group_vars/gateway.yml` `nginx_services:` list. A merged new name reaches the gateway only through the lab's own playbook, `ansible/playbooks/gateway/udm.yml`. That playbook reads the wildcard certificates from the cluster's cert-manager Secrets and its other secrets from Vault, so it needs your logins, and the step is yours:

```
bromigos lab router            # the playbook's check: which LAN names it would add or change, changes nothing
bromigos lab router --apply    # the check, the playbook, the check again, then every name asked of the gateway's DNS
```

- **The lab repository.** The command fetches its own copy, into `~/.cache/bromigos/repos/homelab`, newest from GitHub on every run, as `bromigos lab vault apply` does. `--homelab PATH` uses a folder of yours instead, as it is.
- **The lab's kubeconfig.** The playbook reads the cluster through the lab repository's `ansible/kubeconfig.yml`, which is never in git. The command links yours into its copy: `--kubeconfig PATH`, else `$BROMIGOS_LAB_KUBECONFIG`, else the one in your own checkout of the lab repository (`~/github.com/bromigos-org/homelab/ansible/kubeconfig.yml`). It never reads the file. A folder given with `--homelab` must have its own.
- **What it lists.** The playbook's `--check --diff` of the gateway's proxy file, read as names: the LAN names it *would add*, *would change* (a different app behind the name) and *would remove*. Every other task the playbook would change is said by its name, such as a new certificate. After `--apply`, the second check must find no name left to add, change or remove.
- **The names' check.** After `--apply`, it asks the gateway's own DNS (`dig`) for every declared name. Each must answer with the gateway's LAN address (the lab repository's `udm_lan_ip`). Without `dig` it asks this computer's resolver (`getent`) and says so. A name that doesn't answer, or answers another address, is listed, and the command exits 1.
- **Your Vault login.** The playbook uses yours: `$VAULT_TOKEN` when it is set, else `~/.vault-token` (`vault login`). With `BROMIGOS_BUILDER` set (a builder's session) it uses the builders' token, `~/.config/bromigos/builders.vault-token`, instead of `~/.vault-token`, and the command says so; that token can't make keys. The command says which one, and never shows the token. Without one, it stops before anything runs. Vault's CA is `$VAULT_CACERT`, else `~/.config/homelab/homelab-ca.crt` when it is there.
- **What it never shows.** A key, a token or a certificate's body. The playbook hides the tasks that write the keys, and a line that looks like a key or a certificate is never shown.

Exit status: 0 done (or, without `--apply`, the check passed), 1 the playbook failed or a name isn't on the gateway after it, 2 a bad option, 3 something it needs is missing (`ansible-playbook`, a Vault login, the lab's kubeconfig, the lab repository or its playbook).

## An app's earlier version, by hand

Argo CD keeps every app as the lab repository says. A broken version is normally repaired
there. Sometimes that can't work: the broken app may be the very thing that merges changes, or
the repository may be out of reach. `bromigos lab rollback` needs only the cluster and your own
login to it:

```bash
bromigos lab rollback APP                    # the versions the cluster still has, and what it would do
bromigos lab rollback APP --apply            # an earlier version runs again
bromigos lab rollback APP --resume --apply   # the repair is in the repository: Argo CD looks after it again
```

With `--apply` it does three things, in this order:

1. It tells Argo CD to leave this one app alone (the annotation
   `argocd.argoproj.io/skip-reconcile` on its Application) and switches the app's automatic
   sync off (`automated.enabled: false`; the old value is noted on the app and comes back with
   `--resume`). Argo CD reads that annotation only when it queues work, so work it had queued
   before, a sync, its retries or a refresh, would still sync the app without the switch. A
   sync under way is stopped, and the command waits until it has ended before it changes
   anything else.
2. It puts the earlier version's settings and pod template back.
3. It waits up to five minutes until that version runs.

It picks the newest version whose program or settings differ from today's. `--to N` picks
another from the list. The list is the Deployment's own ReplicaSets, normally the last ten.

**Settings.** A ConfigMap isn't part of a version in Kubernetes, so only the program goes back
unless the app keeps its settings with each version. An app does that with an annotation on
its pod template: `bromigos.org/config`, holding
`{"CONFIGMAP": {"KEY": "TEXT"}}` as JSON. It must hold every key of that ConfigMap, because the
command puts the ConfigMap back whole. If a key would be lost that neither today's version nor
the earlier one carries, the command names it and changes nothing. Never put a secret there.

**Hand it back.** Until `--resume --apply`, no update reaches the app. `--resume --apply` says
done only once Argo CD has compared the app again with its automatic sync as it was; else it ends
with exit status 1 after three minutes. `bromigos lab doctor`
lists every app that Argo CD leaves alone. Database changes that a newer version made aren't
undone.

**An app of several parts, your own Git server among them.** `--all` puts every Deployment and
StatefulSet of the app back at once, each to the version that ran before Argo CD first synced the
app's newest commit. Later syncs of a commit already in place, such as Argo CD's self-heals,
change nothing, so they don't count. When Argo CD reads the lab repository from your own Git server and that server is the
broken app, nothing can be fetched from it: `--all` reads only the cluster (Argo CD's record of
its syncs, the ReplicaSets and the StatefulSets' revisions), so it works with the server down.

```bash
bromigos lab rollback forgejo-bromigos --all             # what it would put back, part by part
bromigos lab rollback forgejo-bromigos --all --apply     # every part runs its earlier version
bromigos lab rollback forgejo-bromigos --all --sync 41 --apply   # back to how it was after sync 41
```

`--sync ID` goes back to how the app was after an earlier sync (the ids are in Argo CD's history
of the app); `--before TIME` (UTC, `2026-12-31T08:00:00Z`) to what ran just before then. A
database's program is never put back, since its data may already be newer than the older
version can read: the list names it and leaves it as it is. A part with no version from before
then stays too.

The kubeconfig is `--kubeconfig PATH`, else `$BROMIGOS_LAB_KUBECONFIG`, else
`ansible/kubeconfig.yml` in your checkout of the lab repository, else kubectl's own.

## Argo CD without your own Git server

When Argo CD reads your lab repository from your own Git server, and that server can't be used,
no app gets updates, and a repair can't reach the lab through it. Two commands get you through,
with your own cluster login and nothing fetched from that server:

```bash
bromigos lab rollback forgejo-bromigos --all --apply   # the server itself broken: its earlier version runs again
bromigos lab argo-source                               # each app's source, and the commit it last ran
bromigos lab argo-source github                        # what the way back would change
bromigos lab argo-source github --apply                # every app reads GitHub's copy instead
bromigos lab argo-source back --apply                  # your own Git server is there again
```

`argo-source github --apply` first holds the root app (the app that makes the other apps) the way
`bromigos lab rollback` holds an app, with its automatic sync off, so it can't put the old sources
back, also not once your server answers again.
A sync of the root app that Argo CD had queued or is running is stopped too, and so is each moved
app's own (it may name your own Git server or a branch, not the commit the app is pinned to);
the moved apps themselves aren't held. The root app's own source stays. Then each app that reads
from your own Git server reads GitHub's copy of the same repository, pinned to the commit it last
ran, so nothing in the lab changes and nothing is pruned. Each app keeps a note of its old source
(`bromigos.org/source-was`).

**One commit per app.** An app may read the lab repository more than once, a vendored chart and
its values for example, and Argo CD refuses an app that reads one repository at two commits. So
every moved source of an app gets the same commit, taken from the first of these that names one
commit for all of them, and only from a record whose own sources are the app's present ones (an
older record may speak of a chart that has moved since, and the commit it names may not have the
app's present paths):

1. Argo CD's newest sync of the app: what last ran.
2. Its comparison, when it says Synced: an app whose sources changed without changing what it
   renders isn't synced again, so its newest sync may be older than its sources.
3. The commit the root app last ran: it put the app's present sources there. With your own Git
   server down, Argo CD's comparison may name no commit at all.

The copy must have that commit and every path the app names there (its chart's folder, its values
files), asked of the copy itself with git and your own sign-in to it. An app is named and left as
it is, with nothing written, when Argo CD sees it OutOfSync or its last sync failed (no commit it
ran is sure to be the right one then), when no record names one commit for all its sources, when
the copy lacks the commit or a path, when it would still read one repository at two commits, or
when its Argo CD project doesn't list the copy among its sources. With the copy somewhere else
than GitHub, say where: `--copy https://git.example.org` (the same owner and repository name
there).

While on GitHub's copy, apps stay at that commit, and an app that breaks meanwhile goes back with
`bromigos lab rollback`. `argo-source back --apply` puts
every noted source back and hands the root app back to Argo CD, its automatic sync as it was.
It says done only once the root app is looked after again: not held, its automatic sync on, and
compared by Argo CD since. A root app that never had automatic sync is said to have none, and
isn't given one. Otherwise it ends with exit status 1 after three minutes and says what
is missing: a root app without automatic sync takes nothing you land, though Argo CD may still
show it Synced. Until then `bromigos lab argo-source` alone says so first and ends with exit
status 1 too. Argo CD then brings every app to
what your own Git server says.

## This computer as a worker

Your workstation can lend its CPU and GPU to the lab: once it is a node of the lab's cluster
(`bromigos lab provision add-node` joins one), the cluster may run the lab's work on it. You
decide when, with one switch:

```bash
bromigos lab worker            # on or off, read from the cluster
bromigos lab worker on         # the lab may send work to this computer
bromigos lab worker off        # no new work; what runs now goes on until it ends
bromigos lab worker off --drain  # no new work, and what runs now moves to the lab's other nodes
bromigos lab worker toggle     # on when it is off, off when it is on (handy on a key)
```

**What it changes.** Two things on this computer's node, and nothing else: the label
`bromigos.org/lab-worker` (`on` or `off`), and whether the node takes new work. `off` cordons
the node, as `kubectl cordon` does (`spec.unschedulable: true`); `on` uncordons it. `--drain`
runs `kubectl drain --ignore-daemonsets --delete-emptydir-data` with a five-minute limit, so
the lab's own per-node services stay. After a change the command reads the node back, and
prints what the cluster holds. If the cluster didn't take it, it says so and ends 1.

A node nobody switched yet reads as on, because k3s sends work to every node it has. Say
`off` once to keep it out until you say `on`.

**Power-user layer.** `--node NAME` names the node (else this computer's hostname, the name k3s
gives a node). `--json` prints `{"node", "on", "label", "takes_new_work"}`. The same state with
kubectl:

```bash
kubectl get node "$(hostname)" -L bromigos.org/lab-worker   # SchedulingDisabled in STATUS when off
```

The kubeconfig is `--kubeconfig PATH`, else `$BROMIGOS_LAB_KUBECONFIG`, else
`ansible/kubeconfig.yml` in your checkout of the lab repository, else kubectl's own.

Exit status: 0 done, 1 the cluster refused or didn't take the change, 2 a bad option, 3
something it needs is missing (kubectl, the cluster, or this computer as a node of it).

## A provider's key

Some lab services need a key that only a person can get: one from an outside provider's sign-up, such as the GIF provider BRODEC's GIF relay uses. The lab repository's `vault/typed-keys.json` names each one: its name, the Vault path and field the service reads, what it is, where it comes from, which service reads it and, when known, its shape. An owner stores one with their own Vault login:

```
bromigos lab keys                                  # the keys the lab names, what each is and where it comes from
bromigos lab keys set gif-provider                 # checks only: your login may write it, and whether it's there
bromigos lab keys set gif-provider --apply         # asks for the key without showing it, stores it, reads it back
bromigos lab keys set gif-provider --apply --replace   # a new key over the one that's there
```

- **Only the keys the lab names.** Any other name is refused, with the names there are. The command fetches its own copy of the lab repository, as `bromigos lab vault apply` does; `--homelab PATH` uses a folder of yours.
- **Your Vault login.** `$VAULT_TOKEN`, else `~/.vault-token`. Before asking for anything it asks Vault whether that login may write the key's path, and says so if not.
- **The key** is asked for without showing it, or read as one line from a pipe; it is never an argument (it would land in your shell's history). Spaces and line breaks from a wrapped paste are dropped, and the key is checked against its shape before anything is written.
- **Nothing else is lost.** Other fields of the Vault entry are kept, and the write is check-and-set on the version it read, so a change in between is refused, not overwritten. A key that is there is kept unless `--replace` is given.
- **What it shows.** The Vault path and field, and how the key ends (its last four characters). Never the key.

Exit status: 0 done (or, without `--apply`, ready), 1 Vault refused the write or the key isn't there after it, 2 a bad option, a name the lab doesn't list or a key of the wrong shape, 3 something it needs is missing (the lab repository, a Vault login, the right to write the path).

## VECTOR and the lab

VECTOR reads the console and makes things on the lab through the same queue. His tools
are `lab_console`, `lab_jobs`, `lab_job_submit` and `lab_job_cancel`, in the vector
repository's `holo/vector/lab.py`. His media tools (`media_search`, `media_get`,
`media_status`, `media_upcoming`, `media_recent`, `media_language`, in
`holo/vector/media.py`) run `bromigos lab media`. He plans a request, tells you, and requests
on your go-ahead. His terminal may read `bromigos lab media`, but requests go through his
tools.

- His jobs are recorded as his.
- He never uses `--cloud`.
- He cancels only his own jobs.
- His terminal may read `bromigos lab`. It refuses anything that changes the lab or where
  AI runs: target switches, `connect`, model load and unload, and every Phase 2 verb.
- The queue's state folder is read-only to him.

## Extending the console

A `homelab-adapter` extension, or a file in `~/.config/bromigos/plugins/homelab/`, can add
cards, doctor checks and job kinds. It uses the same calls bromigOS does
([homelab.md](homelab.md#the-lab-console-cards-doctor-checks-and-job-kinds)). For example:

```python
# my_ups.py, part of a homelab-adapter extension
from bromigos_homelab import Adapter, register, console, doctor, jobs

@register
class Ups(Adapter):
    type = "nut"
    provides = ()
    default_ports = (3493,)

    def cards(self):                         # a card of its own
        return [{"title": "UPS", "summary": "on mains · 82 %", "items": [...]}]

    def doctor(self):                        # a check about itself
        return [doctor.finding("ups.battery", "UPS battery", "warn", "62 %",
                               "Replace the battery soon.")]

jobs.register_kind(jobs.Kind("ocr", "OCR", "text from a scan", run=run_ocr, needs=("ocr",),
                             takes=("input",), ext=".txt"))
```

Then:

1. Install it with `bromigos ext install <git url>`. It asks first, because it runs code.
2. Add a `[[source]]` of its type to `homelab.toml`.

It now appears on the console, in the doctor and in `bromigos lab run --kinds`.

## Apps on a Server

`bromigos lab apps` lists, adds and removes the apps a bromigOS Server runs: Photos,
Passwords, the media apps and every other item in the provisioning catalogue
([lab-provision.md](lab-provision.md#the-catalogue)). It is the engine under the Lab board's
Supply page. The page, the phone and the desktop read its `--json` and run its verbs, so
none of them knows more than the command line. The code is
`homelab/lib/bromigos_homelab/labapps.py`. The manual's
[Your apps](../manual/src/server.md#your-apps) is the plain path.

| Command | What it does |
|---|---|
| `bromigos lab apps [list] [--all] [--json]` | Each installed app: its state, memory, data and page. `--all` adds the apps that can be added. |
| `bromigos lab apps show ID [--json]` | One app in full: its units, data folders with their sizes, health check, key names, needs. |
| `sudo bromigos lab apps add ID… [--plan] [--set ITEM.FIELD=VALUE]` | Add apps, with what they need. `--plan` says what it would add and what it asks of the server, and changes nothing. |
| `sudo bromigos lab apps remove ID [--plan]` | Remove an app and keep its data. |
| `sudo bromigos lab apps remove ID --delete-data [--yes]` | Remove it and delete its data. It asks you to type the app's id, or takes `--yes`. |
| `sudo bromigos lab apps restart ID` | Restart its services. |
| `bromigos lab apps logs ID [-f] [-n N]` | Its services' journal. |
| `bromigos lab apps budget [ID…] [--json]` | What the installed apps ask of the server, with these added, and what they use now. |

`ID` is the catalogue's item id (`photos`, `jellyfin`). `list --all` shows them all.

### What the server is meant to run

`/etc/bromigos/lab/apps.toml` is the desired state: the apps this server is meant to run,
the install's roles and lab answer, and the apps' setup fields. A secret field is a
reference to the secret store (`{ secret = "local:gluetun/password" }`), never a value.

```toml
format = 1
seeded_from = "/var/log/bromigos/install-answers.toml"
lab = "none"
roles = ["home-services"]
apps = ["caddy", "photos", "passwords"]
```

When the file is missing it is seeded once. The seed is the install answers' selection
with what it needs (or what the answers' roles tick), plus anything
`/var/lib/bromigos/lab/provision-local.json` shows was set up since. Reading never writes
it: `add`, `remove` and `provision --local --apply` do. After that the file is what counts.
`provision --local --apply` adds what it set up.

### What each app reports

Every number comes from the machine. None is a guess.

| Field | Where it comes from |
|---|---|
| `state`, `state_word`, `since` | The service manager: one `systemctl show` for every installed app's units (`ActiveState`, `LoadState`, `ActiveEnterTimestamp`), then the recipe's `health` check. |
| `measured.ram_bytes` | Each unit's cgroup, `memory.current`, added up. A container's processes are in its unit's cgroup. Null when any unit has no reading. |
| `measured.disk_bytes` | Each of the item's `[[item.data]]` folders, walked on its own disk and counted as `du` counts. Null when an item has no `[[item.data]]`, or when any part can't be read. A part is never counted as the whole. |
| `version` | The recipe's `app_version` when it has one. For a package, what pacman has installed. For a container, the tag its first image was pinned at when it was installed (`latest` is no version). |
| `recipe` | The recipe's revision when it was installed (`version` in the catalogue). |
| `open` | The item's `web`: `https://<name>-<server>.local` when Caddy runs here, else `http://<server>.local:<port>`. |
| `needed_by` | The installed apps that can't run without it. An `a\|b` need met by another app doesn't count. |

The states, each a shape and a word:

| `state` | `state_word` | Means |
|---|---|---|
| `ok` | Running | Every unit is active and the health check answers. |
| `ok` | Set up | An item with no service of its own, such as the media library folder, that was set up. |
| `starting` | Starting | A unit is starting, an add job for it is running, or it doesn't answer yet within its recipe's `within_s` (60 s when none). |
| `updating` | Updating | An `app.update` job for it is running (no such job exists yet). |
| `degraded` | Degraded | Some units are active and some aren't, or all are and it doesn't answer. |
| `down` | Down | No unit is active, or its units aren't there. |
| `unknown` | Unknown | The service manager didn't answer. |

The health check is the recipe's own: a GET to `127.0.0.1:<port><http>` with nothing
signed in, no redirect followed and no proxy, or `podman exec CONTAINER COMMAND`. It runs
only when every unit is active, three seconds at most, for all apps at once.

Walking a large library takes time, so the data folders' sizes are kept for ten minutes in
`/run/bromigos/lab/apps-measured.json`. Root writes it. Anyone may read it, because sizes
aren't secret. So a person without root sees the numbers root measured last. Adding or
removing an app forgets its sizes.

### Add

`add` checks the plan as you, then hands over to an activity job
([activity.md](activity.md)):

```text
bromigos activity run --kind app.install --title "Adding Photos" --subject app:photos:Photos \
    --lock apps -- bromigos-lab apps add photos
```

The job runs in its own unit, so closing the terminal changes nothing. Inside it, the same
command does the work, in these steps:

1. `plan`: the desired set plus the new apps, through the engine's `build_plan`. A problem,
   such as two apps that conflict, stops it here.
2. One step per catalogue item: the engine applies the whole set, as
   `provision --local --apply` does. Items that didn't change are left as they are.
3. `record`: the new apps that installed go into `apps.toml`. One that failed doesn't.
4. `answers`: each new app is asked whether it answers, every two seconds, until its
   `within_s` (60 s when none). If it never does, the step fails with the check and the
   command that shows its logs. The app stays recorded: it is installed, and its tile says
   it doesn't answer.

### Remove

Removing an app and deleting its data are two decisions. `remove` never deletes data
without `--delete-data`. Before it acts, it says:

- what stops and leaves: the app's units, and its name on the network;
- what stays: its folder `/srv/apps/<id>` with its measured size, each data folder, and its
  keys' names. Adding the app again picks them up;
- what is never touched: the media library, shared folders, other apps' data.

It refuses, with exit code 3:

- an app that other installed apps need. Remove those first;
- an item set up by a step that changes more than its own service: Caddy, the cluster,
  Vault, ad blocking (it changes DNS), the backups, the media library, the lab network,
  Wings. Removing those isn't built yet. Passwords, File sync and Shares (SMB) can be
  removed: their step installs a package and starts one service.

The job is `app.remove`, with the lock `apps`, in these steps:

1. `check`: what needs it.
2. `stop`: its units stop. A package's units are disabled too.
3. `units`: a container app's Quadlet files leave `/etc/containers/systemd/`. The shared
   `bromigos-lab.network` stays. A package app's packages are removed with `pacman -R`.
   If something else needs a package, it stays and a note says so. Its line leaves
   `provision-local.json`.
4. `data`: `skipped`, with a note saying where the data stays and its size. With
   `--delete-data` the folder `/srv/apps/<id>` is deleted.
5. `record`: it leaves `apps.toml`.
6. `others`: the engine applies the rest again, so Caddy's names, the start page's links
   and units that named the app follow.

The app's images stay in Podman's store, because another app may use the same one.
`sudo podman image prune` removes the ones nothing uses. Its keys stay in the secret
store either way.

Not built yet: the seven-day snapshot before `--delete-data` deletes. That comes with each
app's data in a subvolume of its own, in the update path.

### Two app jobs at once

Every add and remove holds the lock `apps`. A second app job waits for the first, with
`waiting_for: "another job"` in its record, in the order they started
([activity.md](activity.md#jobs-that-touch-the-same-thing)). Where `bromigos activity`
isn't installed, the command runs in place, as root, with no record, and says so.

### The tile JSON

`list --json` prints a JSON array with one tile per catalogue item, installed or not, in
the catalogue's order. This is the Lab board's tile contract. A tile has exactly these keys.
Here are two, from the unit tests' stand-in server:

```json
[
 {"id": "photos", "job": "Photos", "app": "Immich", "holo": "photos", "group": "home",
  "installed": true, "version": "v3.3.5", "recipe": 1, "household": null,
  "state": "ok", "state_word": "Running", "since": 1794200000000, "reading": null,
  "open": {"url": "https://photos-myserver.local", "port": 2283}, "update": null,
  "measured": {"ram_bytes": 1000000000, "disk_bytes": 356352},
  "requires": {"cpu": 2, "ram_gb": 4, "disk_gb": 20},
  "can": ["open", "restart", "logs", "remove"], "needed_by": []},
 {"id": "jellyfin", "job": "Films and shows", "app": "Jellyfin", "holo": "films", "group": "media",
  "installed": false, "version": "12.4ubu2604-ls57", "recipe": 1, "household": null,
  "state": null, "state_word": null, "since": null, "reading": null, "open": null,
  "update": null, "measured": null, "requires": {"cpu": 2, "ram_gb": 2, "disk_gb": 10},
  "can": ["add"], "needed_by": []}
]
```

Times are milliseconds since the epoch, UTC. An app that isn't installed has `state`,
`state_word`, `since`, `open` and `measured` null, and `can` is `["add"]`.

Three fields are always null for now, because nothing can fill them honestly yet:

- `reading` needs an app adapter that reads the app's own API on the server. None is wired
  to tiles yet. The health check sets `state`. It isn't a reading.
- `update` needs the update path, which isn't built.
- `household` needs a `household` key in the catalogue, which no item has yet.

`can` lists `open` when it has a page, `restart` and `logs` when it has a service, and
`remove` when it can be removed and nothing needs it. `update` and `rollback` aren't
offered, because they aren't built.

`show --json` is `{schema, app, recipe, units, data, health, keys, needs, record,
snapshots}`. `app` is the tile. `health` is `{ok, ms, how, status, at}`. `snapshots` is
null until the update path keeps them. `add --plan --json` and `remove --plan --json` say
what would happen. `budget --json` is below.

### The budget

`budget [ID…]` is the meter's numbers. `provcatalog.budget(ids, hw, installed=…)` counts the
installed apps plus the picked ones:

- Memory and the processor count both.
- Only the picked apps' disk must fit in the free space. That free space is measured where
  `/srv/apps` is, and the installed apps have already taken theirs from it.
- `cpu_max` is the hungriest app's cores. The processor is shared, so the hungriest one
  decides whether it fits, not the sum.
- `installed` and `picked` are `{ids, cpu, cpu_max, ram_gb, disk_gb}` each, from the recipes.
- `measured` is what the installed apps use now: `ram_bytes` and `disk_bytes`, added up
  over the apps that have a reading. `ram_apps` and `disk_apps` say how many had one.

Without `installed`, `budget()` returns what it always did. The installer and the salvage
scan still call it that way.

### The stubs on a Server

On a bromigOS Server, `bromigos lab deploy ID` is `apps add ID`. `bromigos lab restart ID`
and `bromigos lab logs ID` are `apps restart` and `apps logs`. `bromigos lab update` says
updating apps is planned and exits 3. A machine counts as a Server when it has
`/etc/bromigos/server.toml`, the `bromigos-server` command, or the local target's record.
Elsewhere the four commands keep their Phase 2 message.

### Exit codes

| Code | Means |
|---|---|
| 0 | Done, or every installed app is running. |
| 1 | A problem found: an app is down or doesn't answer, or a job failed. |
| 2 | The command line was wrong. |
| 3 | Refused: no such app, it isn't installed, others need it, it can't be removed yet, it needs root, or deleting needs a yes. |
| 4 | It couldn't check: the service manager didn't answer, or `apps.toml` can't be read. |

### Its tests

- `homelab/tests/test_lab_apps.py` runs the tiles, the desired state, add and remove
  through the engine, and the commands' jobs. It uses the `Host` stand-ins: `provfake.FakeMachine`
  answers `systemctl show`, and cgroup files sit under a stand-in root. Under a stand-in
  root no command reaches the machine the tests run on. Two app jobs queue through the
  real `bromigos activity run`.
- `homelab/tests/apps-integration.sh` runs in CI (`homelab-tests.yml`, "Apps on a Server")
  on a throwaway VM with Podman, Quadlet and systemd. A tiny recipe
  (`tests/fixtures/apps-integration`: BusyBox's web server) is added, listed, removed
  keeping a note in its data, added again with `bromigos lab deploy` (the note is there),
  and removed with `--delete-data`. Each add and remove is a job in a unit of its own.

## The Creation studio

The Creation studio is ComfyUI on your own machine, set up with the models that fit its
graphics card and bromigOS's own workflows. It makes pictures, edits, cutouts, larger
pictures and clips, video loops and 3D models, for `bromigos art`, VECTOR's create tool
and your worlds' art, at no cost per picture. It's the same stack our own lab runs. The
manual's [Creation studio](../manual/src/lab.md#the-creation-studio) is the plain path.

It is one app of the provisioning catalogue, `comfyui` (job "Images, video and 3D"), so
it's added like any other:

- in the Server installer's checklist, or the Lab board's Supply page (Add);
- on any machine with `sudo bromigos lab apps add comfyui`.

Adding it runs ComfyUI in a container ([lab-provision.md](lab-provision.md#quadlet-templates))
and then the studio's own step: it picks the models, fetches them, checks each one, and
installs the workflows. The code is `homelab/lib/bromigos_homelab/studio.py`.

### Who can reach it

ComfyUI's page has no sign-in. Anyone who can reach it can make things on your card, so it's
for your own network only. bromigOS keeps it there in three ways:

- **On a Server, the firewall.** The page is on port 8188. Like every app's port, it answers
  the local network and your lab's private network, and is dropped from anywhere else, even
  if your router forwards it ([server.md](server.md#who-can-reach-an-app)), unless you list
  8188 in `public_tcp` yourself. The catalogue's `ports` open nothing by themselves.
- **On a desktop, this machine only.** A machine that isn't a Server has no such firewall, so
  there the page listens on `127.0.0.1:8188` alone.
- **Nothing can be installed from the page.** The image's own start runs ComfyUI-Manager,
  whose page installs node packs, which are code. The studio starts ComfyUI with its own
  launcher instead (`/srv/apps/comfyui/launch.sh`), without the Manager, and writes the
  Manager's settings locked (`security_level = strong`, `network_mode = private`, no git-URL
  or pip installs) in `user/__manager/config.ini` and `user/default/ComfyUI-Manager/config.ini`,
  in case a later image starts it anyway. The node packs the studio needs it installs itself,
  pinned to a commit.

Every `apply` writes the launcher and the settings again and restarts ComfyUI if they had
changed, so an image update can't quietly reopen installs. `bromigos lab studio` checks all of
it, and also asks the page whether a Manager answers; anything wrong shows in `status` (exit
1) and as **Fix** in Settings › Lab.

Signing in to the page with the Lab board's sign-in, through Caddy, is planned.

### Watching it work

The Lab board's Activity page, `bromigos activity watch` and the desktop start page show what
the studio is making, with the picture as it's made ([lab jobs](activity.md#lab-jobs)).
ComfyUI sends a prompt's progress and pictures only to whoever queued it, so the studio
installs the relay node, which copies them to the watchers that know its token:

- The node is `/srv/apps/comfyui/custom_nodes/bromigos-relay/`, copied from bromigos-core's
  `/usr/share/bromigos/art/comfyui-relay/`.
- Its token is `token` beside it: 48 random hex digits, made once, and kept. The file is
  root's, mode 0640, group `bromigos-labjobs` (the Lab board's follower) on a Server, or the
  person's own group on a desktop. Nobody else can read it.
- `/etc/bromigos/labjobs.toml` names the studio for the board, written when the studio was set
  up and yours after that. Its studio entry reads the token by reference,
  `relay_token = "@file:/srv/apps/comfyui/custom_nodes/bromigos-relay/token"`, never the
  token itself.

Every `apply` (and every set-up) puts the node, the token and that reference back, and
restarts ComfyUI when the node or the token changed. To make a new token, delete the file and
run `sudo bromigos lab studio apply`.

### What it picks

For each kind of art (create.toml's capabilities), the studio looks at the shipped
workflows that make it (`core/crates/bromigos-art/workflows/`). Each workflow names its
catalog variant in `_meta.catalog`. The studio keeps the workflows whose variant the
[model catalog](lab-models.md) says fits this machine's card, within your licence filter
and region, and takes the best by the catalog's own score. A workflow's fast sibling, such
as `qwen-image-2512-lightning`, comes with it.

| Card | What it makes (licences that let you sell what you make, in the US) |
|---|---|
| 8 GB | cutouts (Lucida), video loops (Wan 2.2 TI2V 5B) |
| 12 GB | the same, and 3D models (Hunyuan3D 2.1; not in the EU, the UK or South Korea) |
| 16 GB | the same, and larger pictures and clips (SeedVR2 7B) |
| 24 GB and up | everything: pictures (Qwen-Image-2512), edits (Qwen-Image-Edit-2511), cutouts, larger pictures and clips, video loops (Wan 2.2 I2V A14B), 3D models (Pixal3D) |

A desktop's card keeps 1.5 GB for its screen, so a 24 GB desktop card still fits all of
these. ComfyUI uses the machine's first GPU, and the studio plans for the largest one. On
a smaller card, `plan` says what the catalog would pick there and that bromigOS has no
workflow for it yet.

The licence filter is the app's setup field, "Models": `commercial` (the default: only
models whose licence allows commercial use) or `any` (research and non-commercial models
too, such as Qwen-Image 2.1). The region comes from the machine's time zone.

### Commands

```bash
bromigos lab studio                     # what it has: each kind of art, ready or missing files
bromigos lab studio plan                # what it would install on this card, and why
bromigos lab studio plan --vram 12 --vendor amd --licence any   # for a card you name
sudo bromigos lab studio apply          # fetch what's missing, checked; nodes; workflows
sudo bromigos lab studio rollback video.loop    # put back the model an upgrade replaced
bromigos lab studio upgrade             # what the upgrade policy would change
sudo bromigos lab studio upgrade --apply        # change it (= bromigos lab models upgrades --apply)
```

| Option | For |
|---|---|
| `--licence any\|commercial\|permissive` | the licence filter, in place of the setup field |
| `--region US\|EU\|UK\|KR\|any` | the region, in place of the time zone's |
| `--goal quality\|balanced\|speed` | the catalog's goal (`balanced` by default) |
| `--vram GiB`, `--vendor nvidia\|amd` | `plan` for a card this machine doesn't have |
| `--only WORKFLOW,…` | these workflows only |
| `--json` | the same, for scripts and Settings |

`apply`, `rollback` and `upgrade --apply` are activity jobs ([activity.md](activity.md)),
under the `apps` lock, so they queue behind an app being added. They need root: the job
asks with `sudo` or `pkexec`. Exit codes: 0 done, 1 something is missing or didn't
download, 2 a usage mistake, 3 refused (not set up, or no root), 4 the catalog couldn't
be read.

### How a file is fetched

Every file comes from a `[[model.variant.file]]` row of the catalog: a Hugging Face
repository at a pinned commit, the file's path, its size and its sha256
([lab-models.md](lab-models.md#files-and-node-packs)).

1. Before anything downloads, the studio adds up what's missing. When that and 10 GB
   more don't fit on the disk, it leaves out the last kinds of art in the list (3D models
   first) and says so.
2. Each file downloads to `<file>.part`. A download that stops is resumed from there.
3. Only a file whose size and sha256 are right moves into place. One that doesn't match is
   thrown away, and that kind of art isn't wired up.
4. A file already there at the right size is read once, to check its sha256, then kept.

`HF_TOKEN`, when set, is sent to Hugging Face. Every file the studio fetches today is
public.

### Node packs and workflows

A workflow that needs a node class ComfyUI doesn't have gets its node pack, from the
catalog's `[node_pack.*]`: cloned inside the container at its pinned commit, with its
Python packages, then ComfyUI restarts. Every shipped workflow but `birefnet` (ComfyUI-RMBG,
GPL-3.0) runs on ComfyUI's own nodes.

The chosen workflows are copied to `/srv/apps/comfyui/user/default/workflows/bromigos/`,
so they appear in ComfyUI's own workflow list.

### create.toml

When a person asked (with `sudo`, `pkexec` or from Settings), the studio wires itself into
their `~/.config/bromigos/create.toml` ([art.md](art.md#creation-providers)):

- `[comfyui.local]` at `http://127.0.0.1:8188`, unless the file names one;
- each capability's `comfyui` list led by what the studio installed, then the model it
  replaced, then the shipped defaults, so other ComfyUIs keep working.

Everything else in the file stays as it is. A Server set up at first boot has nobody's
file to write; a desktop reaches it through `homelab.toml` ([art.md](art.md)).

### Upgrades and rollback

`bromigos lab studio upgrade` applies the catalog's [upgrade policy](lab-models.md#upgrades)
to the studio: `[upgrade]` in the asking person's `~/.config/bromigos/lab.toml`. A kind of
art moves to a new model only when upgrades are on, its policy allows the change (`safe`:
the same family, newer or better quantised; `any`: any model 3 quality points better), and
it fits. A kind of art the studio didn't make yet is simply added.

- The new model is fetched and checked, then create.toml points at it.
- The model it replaced stays installed for 14 days, second in create.toml's list.
- A file replaced at the same path is kept in `models/.previous/`.
- `rollback [CAPABILITY]` swaps them back. After 14 days the next `apply` removes what no
  kept workflow needs.

### Where it keeps things

| Path | What |
|---|---|
| `/srv/apps/comfyui/models/` | the model files, by ComfyUI's folder (`diffusion_models/`, `vae/`, …) |
| `/srv/apps/comfyui/models/.previous/` | files an upgrade replaced at the same path |
| `/srv/apps/comfyui/custom_nodes/`, `local/` | node packs and their Python packages |
| `/srv/apps/comfyui/user/default/workflows/bromigos/` | bromigOS's workflows, for ComfyUI's list |
| `/srv/apps/comfyui/output/` | what it made |
| `/srv/apps/comfyui/studio.json` | the studio's record: files and their sha256, each kind of art's workflow, the previous ones, node packs |

### Its tests

`homelab/tests/test_studio.py` runs on the real catalog and the shipped workflows. It
checks every pinned file and that every workflow's files are pinned, what each card size
gets, and applying a plan under a stand-in root with a fake downloader: the checksum, the
resumed download, the disk gate, node packs, an upgrade, a rollback, the 14 days, and
create.toml. Nothing downloads.

## Planned: changing the lab

> **Planned.** These commands exist, but they only say they aren't built yet. The design
> is in [PLAN.md](PLAN.md).

Phase 2 will change the lab through your homelab's Git repository, never by hand on a
server. Every change will be a commit or a pull request that Argo CD, Flux or Ansible
applies, and each command will ask you first.

On a bromigOS Server, `deploy`, `logs` and `restart` are built: they are
[`lab apps`](#apps-on-a-server). The table is the planned path for a lab with a repository.

| Command | What it will do |
|---|---|
| `lab deploy <app> [--set k=v]` | Write the change in the repository, commit and push, then follow the sync and the rollout. `--pr` opens a pull request instead. |
| `lab logs <app>` | Show an app's logs from Loki, or else from the cluster. |
| `lab restart <app>` | Restart a Kubernetes rollout, through the repository or the API. |
| Machine waking and GPU power limits | These power features remain planned; PDU status and reviewed outlet plans are built. |
| `lab models add`, `remove`, `replace` | Change the model set in ComfyUI's or vLLM's values. |

`lab provision` has its first slice built ([lab-provision.md](lab-provision.md)).
`lab maintenance` provides a separate ordered shutdown and startup flow
([above](#rack-maintenance)). `lab backups` is built for bromigOS Server's own backups:
status, list, show, restore and a test restore ([server.md](server.md#backups)). Backups
of the rest of a lab, through its repository, remain planned. `lab update` remains planned:
on a Server it says so, and the apps' update path is in
[lab-provision.md](lab-provision.md#updates).

## Tests

The unit tests run against answers recorded from a real lab and scrubbed
(`homelab/tests/fixtures/lab.json`, `labfake.py`):

- `test_lab_console.py`, `test_lab_doctor.py` and `test_lab_queue.py` cover the cards, the
  checks and the queue. That includes generic cards, unreachable sources, Vault read for
  metadata only, the VRAM gate with the voice reserve, heavy jobs in order, light jobs not
  blocked, cancel, retry, recovery, measured peaks and notifications.
- `test_lab_fleet.py` covers the Tasks card and `bromigos lab tasks` ([above](#tests-for-tasks)).
- `test_lab_tui.py` drives the dashboard with Textual's pilot. It compares the first
  screen with `tests/snapshots/lab-tui.svg`, on the Textual version it was made with.

To render the deck and the Settings page offscreen:

```bash
live/tools/offscreen.py lab OUT.png 5
tools/settings/render.sh OUT --page lab --path DIR
```

For the Settings page, `--path` is a folder with a `bromigos-lab` that answers from
recorded JSON.

`homelab/tests/e2e_lab.py` runs against a real lab, under `dbus-run-session`. It reads the
lab, then sends one voice line and one image through the queue. It checks their
notifications on the private bus, and that what the image loaded is unloaded again.

The last run, on 2026-10-09 against a real homelab:

- the status: 12 cards in 12.4 seconds;
- the doctor: 35 checks passed and 2 to look at, in 15.8 seconds;
- a 4.6-second voice line, made in 2 seconds;
- a 1024-pixel image in 17 seconds, for no credits, peaking at 15.1 GiB of VRAM;
- both notifications, and ComfyUI back to 64 MiB after the unload.

## VM and cluster provisioning

The Provision tab can review a generated repository, plan a cluster specification,
apply a plan, add a node, drain a worker or run an owned VM command. Resource changes run in the terminal and
keep their explicit approval prompts. Capacity and VM cards use read-only adapter data.
[Infrastructure](lab-infrastructure.md) describes providers, storage and monitoring.

The [standalone package](lab-package.md) runs without desktop dependencies and publishes
to the AUR after a clean Arch install test.
