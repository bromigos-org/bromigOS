# bromigOS docs

These pages explain how bromigOS is built and how to extend it. They're for
contributors, and for anyone writing a theme, a panel, a deck or a homelab adapter.

- To **use** bromigOS, read [the manual](../manual/src/index.md).
- To **build, test and send a change**, read [CONTRIBUTING.md](../CONTRIBUTING.md),
  including the [pull request guidance](../CONTRIBUTING.md#send-a-change).
- To **write or edit these pages**, follow [WRITING.md](WRITING.md).
- The [manual coverage audit](manual-audit.md) lists checked commands, keys and fixed gaps.
- [Why the scene digests counted 0 of 3](scene-digests-2026-12.md) is a research note on goal O7's count, December 2026.

## The pictures

Four diagrams show how the parts fit together, as they were on 2026-12-18. Each is drawn
from a text file in [diagrams/](diagrams/). To change one, edit its `.mmd` file and run
`docs/diagrams/render.sh`. It redraws the SVG beside the file.

- [bromigOS at a glance](diagrams/system-map.svg): your desktop, your phone and watch, your
  lab (the model gateway, the ghosts, the merge queue, the forge and the roll-out) and what
  they reach ([source](diagrams/system-map.mmd)).
- [A ghost's ticket, end to end](diagrams/ticket-path.svg): from a call, a mail or your words
  to the tracker, the lead, the priority order, a ghost's run, review by another model family,
  the merge queue, the roll-out and the live check, and where you see it
  ([source](diagrams/ticket-path.mmd)).
- [Every surface of the shift](diagrams/shift-surfaces.svg): the bar, Peek, the window, the
  panels, the lab console, BRODEC on the desktop, phone and watch, the ghost CLI and the Lab
  board, all from one store ([source](diagrams/shift-surfaces.mmd)).
- [How a change reaches a machine](diagrams/release-channels.svg): the merge queue, the
  channels, the ISO and rollback ([source](diagrams/release-channels.mmd)).

![bromigOS at a glance: the desktop, the phone and watch, the lab, the package repository and the session store](diagrams/system-map.svg)

## Where files live

bromigOS keeps files in three places. Knowing which is which explains most of how it
works.

| Place | What's there | Who changes it |
|---|---|---|
| `/usr/share/bromigos/`, `/usr/lib/bromigos/` | The packages' defaults, themes, templates, tools and libraries | pacman, on every update |
| `~/.config/bromigos/`, plus small files in `~/.config/hypr/`, `waybar/` and others | Your settings, themes, hooks and plugins | You, Settings and `bromigos setup`. Updates never touch it |
| `~/.local/state/bromigos/` | Generated files: the rendered theme, the update log, setup's answers | The `bromigos` command |

Your config files for Hyprland, the bar and the other apps are thin. Each one includes
the packaged default and adds only your changes. So an update can improve the defaults
without overwriting your settings. [desktop.md](desktop.md) explains how, and the
manual's [Files and folders](../manual/src/files.md) lists them for users.

## The desktop

| Page | What it covers |
|---|---|
| [desktop.md](desktop.md) | The default configs and how yours sit on top, monitors, windows, keys and the start page |
| [settings.md](settings.md) | The Settings window, its pages, and how to add a page |
| [settings-audit.md](settings-audit.md) | The audit that shaped the Settings window |
| [bromigos-account.md](bromigos-account.md) | Signing in to a Bromigos account: `bromigos login`, SSH keys and tokens |
| [idle.md](idle.md) | The screensaver, lock and sleep timers, and `idle.toml` |
| [accessibility.md](accessibility.md) | Reduced motion and high contrast |
| [voice-guide.md](voice-guide.md) | VECTOR's spoken guide in the installers and tours: the line catalogue, its clips and the player |
| [menu.md](menu.md) | The desktop menu, and how a command adds itself to it |
| [webapps.md](webapps.md) | Web apps: a site in its own window, with a shortcut |
| [apps.md](apps.md) | The optional app bundle: LazyVim, tmux and others, themed |
| [storage.md](storage.md) | Local drives, migration journals, grouped capacity, snapshots and cleanup plans |
| [console.md](console.md) | The text console: kmscon, Geist Mono, DRIFTGLASS colours, font presets, and the notes when the desktop doesn't start |
| [tty-login.md](tty-login.md) | Branded text-console login through the ordinary getty prompt |
| [power-menu.md](power-menu.md) | Keyboard power menu, confirmation and offscreen tests |
| [hardware.md](hardware.md) | GPU drivers, laptops and touchpads, and `bromigos hw` |
| [peripherals.md](peripherals.md) | Peripheral modules, such as a Razer keyboard's macro keys and dial |

## Themes and worlds

| Page | What it covers |
|---|---|
| [DRIFTGLASS.md](DRIFTGLASS.md) | The design language: the levels (EMBER, GLOW, FLARE) and the building blocks every surface uses |
| [theming.md](theming.md) | How themes work: colours, templates, hooks, emblems, and making your own |
| [worlds.md](worlds.md) | The worlds, Mire and Tidewell: what each thing on screen shows |
| [art.md](art.md) | The art pipeline that makes a world's paintings and animations |

## Panels, decks and extensions

| Page | What it covers |
|---|---|
| [widgets.md](widgets.md) | The desktop panels (widgets) and their settings |
| [plugins.md](plugins.md) | Plugin folders for your own decks, shader layers and panels |
| [extensions.md](extensions.md) | Extensions: installing, writing and publishing them with `bromigos ext` |
| [live/README.md](../live/README.md) | The live layer: the animated background, the decks and the screensaver |
| [live/docs/ELEMENTS.md](../live/docs/ELEMENTS.md) | Every element of the animated background |

## Your homelab and AI

| Page | What it covers |
|---|---|
| [homelab.md](homelab.md) | Showing your homelab on the desktop: capabilities, adapters, `homelab.toml` |
| [lab.md](lab.md) | `bromigos lab`: status, models, GPU jobs and the health check |
| [lab-names-triage.md](lab-names-triage.md) | Triage: why the lab's private-network names might not resolve on a joined desktop, from the code |
| [shift.md](shift.md) | The shift: what a company's ghosts are doing, read from the session store, on every surface |
| [llama-cpp.md](llama-cpp.md) | llama.cpp as this computer's model server: where setup picks it, what it installs, loading models |
| [lab-models.md](lab-models.md) | The model catalog: the best open models for each task and GPU size |
| [lab-connectors.md](lab-connectors.md) | The connector catalogue: outside services an agent could reach, and what each needs |
| [lab-provision.md](lab-provision.md) | Setting up Core services, Kubernetes, Argo CD and Vault |
| [lab-infrastructure.md](lab-infrastructure.md) | VM providers, storage, cluster growth and monitoring |
| [business.md](business.md) | Business manifests: one file per company for its coding agents, and `bromigos business` |
| [ghosts.md](ghosts.md) | `bromigos ghosts`: the read-only client for a lab's session store (what the coding agents are doing, one session in full, live follow with resume) and the local view of BRODEC jobs and Claude Code sessions |
| [coordinator-mcp.md](coordinator-mcp.md) | `bromigos mcp`: the coordinator's MCP server (stdio), its tools over the session store, and the seat it signs in as (a service identity of its own, never the owner's sign-in) |
| [builders.md](builders.md) | `bromigos builders`: VECTOR's builder host, which starts, steers, stops and follows builder sessions for engine and lab work and queues their pull requests for review and the merge queue |
| [targets.md](targets.md) | Where AI work runs: your homelab, this machine or the cloud |
| [tinygrad.md](tinygrad.md) | A study of tinygrad: where it could help bromigOS, with a yes or no for each use |

VECTOR, the desktop's AI assistant, is documented in his own repository,
`bromigos-org/vector`.

## Installing, updating and booting

| Page | What it covers |
|---|---|
| [install.md](install.md) | `install.sh`, `bromigos install`, `bromigos setup`, the packages and the fresh-machine test |
| [update.md](update.md) | `bromigos update`, channels, snapshots and rollback, and publishing the manual |
| [aur.md](aur.md) | The AUR: bromigOS's paru, AUR packages in updates and their snapshots, turning it off, and drivers only the AUR has |
| [boot.md](boot.md) | The themed boot menu, its "More ways to start", help page and snapshot entries |
| [splash.md](splash.md) | Saved shutdown and restart splash settings, backups and rollback |
| [git-defaults.md](git-defaults.md) | git's system-wide default on every bromigOS computer (`safe.bareRepository = explicit`): what it hardens, what was tried, how to turn it off |
| [wake-on-lan.md](wake-on-lan.md) | Wake-on-LAN kept on for wired network cards: the NetworkManager default, the udev rule, `bromigos wol` |
| [iso.md](iso.md) | The live and install ISO, and its installer |
| [fieldkit.md](fieldkit.md) | Field Kit (Repair. Recon. Deploy.): fix any computer, run your lab, install a server |
| [fieldkit-packages.md](fieldkit-packages.md) | Every package on Field Kit, its size and why it's there |
| [qr.md](qr.md) | Themed QR codes: the styles, the decode test, and BRODEC's scanner settings |
| [server.md](server.md) | bromigOS Server, the headless edition: SSH, firewall, safe automatic updates, containers, backups and getting files back from them |
| [board.md](board.md) | The Lab board: bromigOS Server's own web page, its API, sign-in with a one-time code, and what it never shows |
| [salvage.md](salvage.md) | Salvage scan: what an old PC can do as a home server, judged by the catalogue's budget logic (`bromigos hw salvage`) |
| [doctor.md](doctor.md) | `bromigos doctor`: this computer's checks in plain words with a fix each, the lab's, ghost's and the shift doctor's findings in the same list, what `--fix` may run, and the `--json` document |
| [alerts.md](alerts.md) | `bromigos alerts`: the checks that find what needs you (drives, disk space, updates, backups, the UPS, services), the notification, and your own checks |
| [board.md](board.md) | The Lab board's page: the server's own web page, its routes, what it reads from the server, fixture mode, its tests and its package |
| [activity.md](activity.md) | `bromigos activity`: long jobs as records with named steps, each in a systemd unit of its own; jobs that ask a question, wait for a lock, and say when stopping is safe; the record's fields, and how to make a script a job |
| [iso-encryption.md](iso-encryption.md) | Full-disk encryption in the ISO's installer |
| [release.md](release.md) | Cutting a release: versions, release notes, tags and promoting a candidate to stable |
| [public.md](public.md) | Making the package repository public: the R2 mirror and `go-public.sh` |
| [ci-runners.md](ci-runners.md) | Every CI job and the runner it asks for, whether it could go back to the lab's runners, and one run's billed minutes per job attempt |

## The project

| Page | What it covers |
|---|---|
| [free.md](free.md) | What stays free in bromigOS: four promises to read before you install |
| [PLAN.md](PLAN.md) | Where bromigOS stands, its phases and the decisions behind it |
| [ASSETS.md](ASSETS.md) | Every shipped asset, where it came from, and whether it may ship |
| [media.md](media.md) | The list of every picture in the docs and the manual, what makes it, and how to make it again |
| [WRITING.md](WRITING.md) | How to write these docs |
| [CHANGELOG.md](../CHANGELOG.md) | What changed in each release |

## The code

Each folder has a README for anyone about to work in it:
[core](../core/README.md), [desktop](../desktop/README.md), [live](../live/README.md),
[widgets](../widgets/README.md), [homelab](../homelab/README.md),
[settings](../settings/README.md), [theme](../theme/README.md), [lib](../lib/README.md),
[packaging](../packaging/README.md) and [brand](../brand/README.md).
[CONTRIBUTING.md](../CONTRIBUTING.md#repository-layout) shows how they fit together.

## Generated sections

Some sections come from the code, so they can't drift: the manual's
[Commands](../manual/src/commands.md) and [Keys](../manual/src/keys.md) pages, and the
package tables in [install.md](install.md) and the manual's
[What gets installed](../manual/src/packages.md). Never edit them by hand.
[CONTRIBUTING.md](../CONTRIBUTING.md#docs) explains how to regenerate and check them.

## Pictures

The pictures of the desktop in the README and the manual are drawn offscreen, with demo
readings, by `tools/screenshots/render.py <outdir>`. Its scenes are in
`tools/screenshots/scenes/`, and `--list` names every picture. Before a picture is kept,
it's read back with tesseract and checked for words no picture may show.
[theming.md](theming.md#the-previews) explains the desktop it draws.

[Agents in your lab](lab-agents.md) records agent installation, settings and upstream sources.

The [standalone lab package](lab-package.md) documents package ownership, clean Arch
testing and the AUR release gate.
