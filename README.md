<div align="center">

<img src="themes/wick/emblem/emblem-512.png" width="132" alt="The bromigOS emblem: a flame inside a ring of text">

# bromigOS

**A desktop based on Arch Linux and Hyprland. The wallpaper is alive, the widgets show
real readings, your homelab is on screen, and an AI with a voice lives on your desk.**

[![packages](https://github.com/bromigos-org/bromigOS/actions/workflows/packages.yml/badge.svg?branch=main)](https://github.com/bromigos-org/bromigOS/actions/workflows/packages.yml)
[![docs](https://github.com/bromigos-org/bromigOS/actions/workflows/docs.yml/badge.svg?branch=main)](https://github.com/bromigos-org/bromigOS/actions/workflows/docs.yml)
[![manual](https://github.com/bromigos-org/bromigOS/actions/workflows/manual.yml/badge.svg?branch=main)](https://github.com/bromigos-org/bromigOS/actions/workflows/manual.yml)
[![install-smoke](https://github.com/bromigos-org/bromigOS/actions/workflows/install-smoke.yml/badge.svg?branch=main)](https://github.com/bromigos-org/bromigOS/actions/workflows/install-smoke.yml)
[![iso-check](https://github.com/bromigos-org/bromigOS/actions/workflows/iso-check.yml/badge.svg?branch=main)](https://github.com/bromigos-org/bromigOS/actions/workflows/iso-check.yml)

[Install](#install) · [Manual](https://pkgs.bromigos.org/bromigos/manual/index.html) · [Docs](docs/README.md) ·
[What stays free](docs/free.md) · [Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) ·
[Website](https://bromigos.org/os)

</div>

![Tidewell, moving: glowing creatures swim below the waterline and a trawler crosses the
surface, behind the widgets and a terminal](docs/images/tidewell-loop.webp)

*Tidewell is one of bromigOS's two worlds: themes whose wallpaper is a living scene. Its
glowing creatures are your AI coding agents at work, and its trawlers carry your network
traffic.*

bromigOS turns a fresh Arch Linux install into a complete desktop. It installs as a set
of signed packages, with one command to theme, update and undo an update. It's in early
access.

![The bromigOS desktop in the Wick theme: widgets for the system, network, weather,
storage, the homelab, recent projects and notes on the left, a terminal on the right, and
the den's live console behind them](docs/images/hero-wick.webp)

*The Wick, the default theme, with the widgets and a terminal.*

## What you get

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/images/mire-desktop.webp" alt="The desktop in Mire: a stilt shack on a night bayou behind the widgets and a terminal">
<h3>Living worlds</h3>
<p>A world is a theme whose wallpaper is a living scene. In Mire, a night bayou, old
machines rise from the water as your AI coding agents work, fireflies follow your network
traffic, and a heron takes off when a notification arrives.</p>
</td>
<td width="50%" valign="top">
<img src="docs/images/cinder-desktop.webp" alt="The desktop in Cinder: the den, the widgets and a terminal, all in ember orange">
<h3>One theme for every app</h3>
<p>A theme recolours the bar, terminal, notifications, lock screen, GTK and Qt apps,
Neovim, tmux, btop and the browser at once. In a colour theme like Cinder, even the
den's painting changes colour.</p>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/images/vector.webp" alt="VECTOR on the desk: a glowing construct above the console, answering a question about the homelab">
<h3>VECTOR, your assistant</h3>
<p>VECTOR is the desktop's AI assistant. Type to him or talk to him. He opens apps,
arranges windows, takes notes, reads your homelab, and makes images and 3D holograms.
<b>Super+Ctrl+Escape</b> switches him off at once.</p>
</td>
<td width="50%" valign="top">
<img src="docs/images/holo-deck.webp" alt="The holo deck: CPU, GPU and memory as glowing rings, a map of the homelab, and a 3D hologram of the workstation">
<h3>Holograms</h3>
<p>Decks are full-screen holographic views you open with a key. <b>Super+H</b> shows this
machine, <b>Super+T</b> the last 72 hours, and <b>Super+M</b> a star chart of the
Bromigos universe.</p>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/images/widgets.webp" alt="The widgets: CPU and memory, the homelab's nodes and services, network traffic, recent projects and the weather">
<h3>Widgets with real readings</h3>
<p>Small dashboards sit between the wallpaper and your windows. bromigOS calls them
panels. They show your system, network, storage, homelab, recent projects, notes and
shortcuts. Every number is a live reading. Customize lets you save named widget
layouts, update them and override the supplied presets.</p>
</td>
<td width="50%" valign="top">
<img src="docs/images/menu.webp" alt="The menu over the desktop, with a search for themes typed and every theme listed">
<h3>One menu for everything</h3>
<p>Press <b>Super+Space</b> and type. Apps, settings, commands, themes and toggles are
all in one list.</p>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/images/settings-theme.webp" alt="The Settings window on its Theme page, with a picture of the desktop in each theme">
<h3>Settings in one window</h3>
<p>Displays, graphics cards, sound, network, Bluetooth, games, power, idle and lock,
themes, shortcuts, accessibility and updates, in one searchable window. You can undo every change.</p>
</td>
<td width="50%" valign="top">
<img src="docs/images/boot-snapshots.webp" alt="The boot menu's list of snapshots taken before and after an update">
<h3>Updates you can undo</h3>
<p>bromigOS takes a snapshot before and after every update. One command undoes an
update, and the boot menu can start the system as it was before.
<a href="#updating-and-undoing-an-update">How it works</a>.</p>
</td>
</tr>
</table>

### Your homelab on the desktop

If you run servers at home, bromigOS can show them on the desktop and to VECTOR.
`bromigos setup homelab` finds your services and writes one config file. It works with
Prometheus, Kubernetes, Argo CD, Docker, Proxmox, Vault, LiteLLM, Ollama and more.
`bromigos lab` adds a dashboard, a model manager, a queue for GPU jobs and a health
check. Media and Lab show actions for the current tab, with keyboard help on `?`.
Dialogs support arrows and Enter, with Cancel selected before destructive changes.
Its provisioner creates reviewed VM and Kubernetes plans, with monitoring.
`bromigos lab maintenance` guides an ordered shutdown and startup for rack work.
`bromigos lab power` reads supported PDU outlets and plans reviewed power changes.
On a bromigOS Server, the **Lab board** shows the lab in a browser on your home network:
each machine, your drives and backups, your apps and what your lab is making
([the Lab board](https://pkgs.bromigos.org/bromigos/manual/lab-board.html)). If a fleet of coding agents works through your
repositories, `bromigos lab tasks` and a Tasks card show what needs you and what's being
worked on. `bromigos lab connectors` lists the outside services an agent in your lab could
use and what each one needs.
All of it stays off until you set it up.

![bromigos lab in a terminal: cards for nodes, GPUs, services, models, GitOps apps,
storage, alerts and jobs, with the nodes' CPU, memory and disk in a
table](docs/images/lab-console.webp)

### Your ghosts at work

Ghosts are AI coding agents that work for you, and VECTOR runs their shift. The shift sits
on the bar: how many need you, how many are working. Click it for Peek, or open the shift
window. It opens on the Command Center: every company's ghosts on one screen, what needs
you first with answers in place, a calendar of what's coming up, and what finished since
you last looked. `bromigos ghosts` and the lab console's SHIFT tab show the same from a
terminal. See [docs/shift.md](docs/shift.md).

![A short tour: the Wick desktop, the shift on the bar with Peek and a ghost's notice, the
Command Center, the themes, and Tidewell](docs/images/desktop-tour.webp)

### Games, graphics cards and controllers

**Settings › Playing games** sets up Steam and the drivers your graphics cards need. Then
press Play. bromigOS installs a current GE-Proton and keeps it up to date. It repairs what
would stop a game from starting, after each update and whenever you quit Steam, and says
**Games are ready** or what needs you, with a **Fix** button. On NVIDIA, DLSS works in
Proton games with nothing to set per game. **Settings › Graphics** shows every graphics
card and what it's for: the one that draws the desktop, the one games run on, and one
kept for virtual machines (GPU passthrough). **Settings › Bluetooth** pairs controllers,
headphones and keyboards step by step. It has a controller tester that reads each pad by
its real layout, and one button for an Xbox controller's rumble and battery.

For power users, every button is a command, and each command takes `--json`:
`bromigos game setup|check|maintain|proton`, `bromigos hw graphics|display|games|run|vfio`
and `bromigos bluetooth` (with `bromigos bluetooth tui` in the terminal). See
[Playing games](manual/src/games.md#for-power-users),
[Hardware](manual/src/hardware.md#for-power-users) and
[Bluetooth](manual/src/bluetooth.md#for-power-users).

### Dictation

Hold the Menu key to dictate into the selected app. A panel at the top centre shows
microphone activity and your words. Release to insert the text and dismiss the panel.
See [Dictation](manual/src/dictation.md).

### Den TV controls

Skip advances the channel's saved schedule; switching away and back keeps its progress.

Control each den screen with its hover menu, the MEDIA remote or your number pad.
Use **SKIP** in the hover menu or MEDIA widget to play the next item.
The TV viewer has a volume slider that opens when you hover its speaker.
Choose an episode, movie or YouTube video from Den TV, the media library or VECTOR.
See [the den controls](manual/src/themes-and-worlds.md#den-tv-controls).

## Nineteen themes

![The eleven themes as the theme switcher previews them, in a grid of three across: the
Wick, Wick · Mire, Wick · Tidewell, Mire, Tidewell, Cinder, Deepvein, Highwind, Lowtown,
Rime and Sunder](docs/images/themes-grid.webp)

bromigOS comes with nineteen themes (the picture shows the first eleven):

- **The Wick**, phosphor green on black. It's the default.
- **Four worlds**, Mire (a night bayou), Tidewell (the sea at night), Rime (an ice moon
  at night) and Sunder (a salvage desert at night).
- **Fourteen colour themes**: Cinder, Lowtown, Highwind, Deepvein, Catppuccin Mocha, Nord,
  Everforest, Rosé Pine, Dracula, Gruvbox, Tokyo Night and Kanagawa, and the den in two
  worlds' colours, Wick · Tidewell and Wick · Mire.

To switch, press **Super+Ctrl+Shift+Space**, or run `bromigos theme set <name>`. You can
make your own, or install one from a Git repository.

`bromigos storage` plans a separate data drive and verified file migrations. It keeps
the original data until you review the switch, groups shared filesystem capacity,
shows terminal-aware usage bars, and cleans selected caches or explicitly planned
originals and local snapshots.
See [Storage](manual/src/storage.md).

Text consoles have a [branded login](manual/src/console-login.md), their own
[font settings](manual/src/shell.md#make-text-consoles-readable), and a keyboard
[power menu](manual/src/power-menu.md). mehshell adapts its symbols and colours when
you log in there.

The prompt shows bromigOS branding, adapts to narrow terminals and identifies Git
worktrees and remote sessions. `bromigos shell doctor` checks its configuration;
`bromigos shell preview` tries a layout without changing your shell.

## How it fits together

```mermaid
flowchart TB
  subgraph pc ["Your PC"]
    desktop["The desktop<br/>Hyprland, the bar, panels,<br/>a living wallpaper"]
    vector["VECTOR<br/>the AI assistant, typed or spoken"]
    shift["The shift<br/>your ghosts on the bar"]
    console["bromigos lab<br/>the lab console"]
    cmd["bromigos command<br/>install, theme, update"]
    snaps[("Snapshots<br/>before and after each update")]
  end
  subgraph lab ["Your lab, optional"]
    servers["Your servers and services<br/>Prometheus, Kubernetes, Proxmox, ..."]
    ghosts["Ghosts<br/>AI coding agents"]
    store[("Session store")]
  end
  repo[("bromigOS packages<br/>signed, by channel")]
  models["A model<br/>on your GPU, or an<br/>OpenAI-compatible service"]

  desktop --- vector
  desktop --- shift
  vector -->|thinks with| models
  vector -->|reads| servers
  vector -->|runs the shift of| ghosts
  console -->|reads| servers
  ghosts -->|record their work in| store
  shift -->|reads| store
  cmd -->|bromigos update| repo
  cmd -->|takes| snaps
  snaps -.->|rollback: undo an update| desktop
```

The desktop is what you see: Hyprland, the bar, the panels (widgets) and a living
wallpaper. VECTOR lives on it. He thinks with a model on your GPU or any
OpenAI-compatible service, and he can read your homelab. `bromigos lab` shows your lab
in a terminal. Ghosts are AI coding agents, and VECTOR runs their shift. They record
their work in a session store in your lab, and the shift on the bar reads it.
`bromigos update` installs signed packages from the bromigOS repository and takes a
snapshot before and after. Then `bromigos update --rollback` or the boot menu can undo
the update. The lab and the ghosts stay off until you set them up.
[The docs](docs/README.md#the-pictures) have four more detailed diagrams.

## What you need

- **A 64-bit x86 PC.** The packages are built for `x86_64`.
- **A graphics card that runs Hyprland and OpenGL 3.3.** NVIDIA cards from the GTX 16
  and RTX 20 series onwards get NVIDIA's open driver. Older NVIDIA cards use nouveau.
  AMD and Intel use Mesa. The installer picks the drivers for you.
- **Arch Linux,** freshly installed, with a user who can use `sudo` and a working
  network. archinstall's minimal profile is enough. Or start from the ISO, below.
- **No AUR.** Everything comes from Arch's repositories and bromigOS's own. bromigOS does
  install paru, an AUR helper, for software only the AUR has. You can leave it out.
- **A btrfs root filesystem,** recommended. Without it, updates work but can't be rolled
  back.
- **No GPU needed for VECTOR.** Without one, he speaks with a voice that runs on the CPU
  and thinks with any OpenAI-compatible service. With a GPU of 8 GB or more, he can run
  a model locally.

## Just the lab console

The lab console also runs on plain Arch Linux. Install `bromigos-lab` from the AUR
and run `bromigos-lab`. It includes the terminal dashboard, adapters, model catalog
and provisioning. The bromigOS desktop is optional.
See [installing the standalone console](manual/src/lab.md#install-on-plain-arch).

## Install

If you already use the AUR, you can [install the keyring and mirrorlist first](manual/src/install.md#start-from-the-aur).

On a fresh Arch install, signed in as your own user, download the installer and read it.
It's about eighty lines.

```bash
curl -fsSLO https://pkgs.bromigos.org/bromigos/install.sh
less install.sh
```

Then run it:

```bash
bash install.sh
```

The script adds the bromigOS repository and checks its signing key against a fingerprint
written into the script. Then `bromigos install` takes over. It installs the desktop,
sets up your graphics drivers and update snapshots, and asks a few questions: your
monitors, a theme, where VECTOR runs, and your homelab. When it's done, reboot and sign
in.

The installer also adds paru, a helper for the AUR. The AUR (Arch User Repository) is
where Arch users share build recipes for software Arch doesn't carry. bromigOS itself
never needs it. To leave paru out, run `bash install.sh -- --no-aur`, or
choose "Off" on the setup's AUR page.

**From the ISO.** The ISO boots straight into a live bromigOS desktop, so you can try it
first. Its installer is a few plain steps, graphical or in text mode: install
**alongside Windows** (it makes room for you, and you pick which system at every start)
or **erase the whole disk**, as the **desktop** or as **bromigOS Server**. The disk is
encrypted by default, and no network is needed. Download it from the
[Download page](https://bromigos.org/download), which also says how to make the USB stick
and start from it. Each release has two ISOs, each one signed file at
`https://pkgs.bromigos.org/iso/<version>/`: the desktop (about 3.2 GB) and Field Kit
(about 1.7 GB), built and tested by CI
([docs/iso.md](docs/iso.md#a-releases-iso)). It starts with Secure Boot on, and so does
the installed system: each asks you to approve bromigOS once, at its first start
([docs/secureboot.md](docs/secureboot.md)).

![The ISO's boot menu: BROMIGOS // RELAY MEDIUM over the den, the burn-in emblem, and the
entries Start bromigOS (try it first), Install bromigOS, Install bromigOS Server, Field Kit
(repair, lab and tools), Start with basic graphics and More options](docs/images/iso-menu.webp)

**Field Kit: Repair. Recon. Deploy.** Fix any computer, run your lab, install a server.
No internet needed. A smaller ISO for repair, the lab and servers, on the same
[Download page](https://bromigos.org/download). It boots to a themed text console with a
menu: fix a bromigOS install that won't start (a black screen, a broken boot menu, a bad
update), image or erase disks, run the lab console, or install **bromigOS Server**, the
headless edition, with no network. Every bromigOS install also has it in its boot menu,
and the desktop ISO's menu has a **Field Kit (repair, lab and tools)** entry. See the manual's [Field Kit](https://pkgs.bromigos.org/bromigos/manual/fieldkit.html) and
[bromigOS Server](https://pkgs.bromigos.org/bromigos/manual/server.html) pages.

More detail: the manual's [Install](manual/src/install.md) page, and
[docs/install.md](docs/install.md) and [docs/iso.md](docs/iso.md) for what each step does.

## First steps

| Keys | What they do |
|---|---|
| Super+Space | Open the menu. Type to search apps, settings and commands. |
| Super+E | Open VECTOR. Hold Super+V to talk instead of typing. |
| Super+W | Show or hide the widgets. |
| Super+H | Open the holo deck: this machine's readings as holograms. |
| Super+Ctrl+Shift+Space | Open the theme switcher. |
| Super+, | Open Settings. |
| Super+K | List every shortcut. |
| Alt+Shift+Enter | Open a terminal. |

Window management uses **Alt**. Alt+1 to Alt+0 switch workspaces, and Alt+C closes a
window. The manual's [Keys](manual/src/keys.md) page lists them all.

Most things also have a command. To change the theme from a terminal:

```bash
bromigos theme set mire
```

Every app changes colour within a second. `bromigos --help` lists the commands, and the
manual's [Commands](manual/src/commands.md) page describes each one.

## Updating and undoing an update

```bash
bromigos update               # update the packages and everything that depends on them
bromigos update --check       # show what an update would do, without doing it
bromigos update --rollback    # undo the last update
```

bromigOS takes a snapshot before and after every update. If an update breaks something,
`bromigos update --rollback` undoes it. If the machine won't boot, choose an earlier
snapshot from the boot menu. Snapshots need a btrfs root filesystem, and the boot menu
lists them when the machine boots with GRUB.

`bromigos update` also updates the packages you installed from the AUR. It does that after
the others, between the same two snapshots, so `--rollback` undoes those too. paru shows
you each recipe's changes before it builds. `bromigos update --no-aur` leaves the AUR
out.

Each machine follows a *channel*. The default, `stable`, gets tagged releases.
`bromigos channel edge` follows every change as it lands. The manual's
[Updating and rolling back](manual/src/update-and-rollback.md) page has the details.

## Read more

- **[The manual](https://pkgs.bromigos.org/bromigos/manual/index.html)** explains how to use bromigOS (its source is in
  [manual/src](manual/src/index.md)). Start with
  [Getting around](manual/src/desktop.md) and [Common tasks](manual/src/common-tasks.md).
  Its [glossary](manual/src/glossary.md) defines every bromigOS term.
- **[docs/](docs/README.md)** explains how bromigOS is built and how to extend it with
  themes, widgets, decks and tools.
- **[CONTRIBUTING.md](CONTRIBUTING.md)** covers building, testing and the repository's
  layout.
- **[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)** is the code of conduct everyone here
  follows.
- **[bromigos.org/os](https://bromigos.org/os)** has more pictures and the roadmap.

## Status

bromigOS is in early access. Installing on Arch, the ISO, updates with rollback, the
themes and worlds, VECTOR, the widgets, Settings and the homelab console all work today.
So do bromigOS Server and the Field Kit ISO, the Lab board, the Creation studio, your
server's apps from the command line, and backups with test restores and a Go Bag copy.
Lab provisioning includes Proxmox and KVM VMs, cluster growth and monitoring.
What changed in each release is in [What's new](https://pkgs.bromigos.org/bromigos/manual/whats-new.html). The decisions
are in [docs/PLAN.md](docs/PLAN.md).

## The story behind it

bromigOS comes from the Bromigos universe. There, the Wick is a relay station at the
edge of a region of space called the Drift, and bromigOS is the software on its console.
That's where the names come from. The *den* is the Wick's radio room, and each world is
another outpost in the Drift.

## Licence and Arch Linux

The code is licensed `MIT OR Apache-2.0` ([LICENSE-MIT](LICENSE-MIT),
[LICENSE-APACHE](LICENSE-APACHE)). The Bromigos brand assets are all rights reserved.
That covers the emblem, logos, art, voices and sounds. [docs/ASSETS.md](docs/ASSETS.md)
records where each one comes from and whether it may ship.

bromigOS is based on Arch Linux. It is not affiliated with or endorsed by the Arch Linux
project.
