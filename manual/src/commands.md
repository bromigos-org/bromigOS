# Commands

Everything bromigOS does has a command, and they all start with `bromigos`. You rarely
need them: the [menu](menu.md) and [Settings](settings.md) run most of them for you. They
help when you'd rather type, when you write a script, or when something goes wrong.

- `bromigos --help` lists the main commands.
- `bromigos commands` lists every command on your machine, your own included.
- Add `--help` to any command to see what it takes, such as `bromigos idle --help`.
- Many commands take `--json`, which prints their answer in a fixed format for scripts.

This page lists the commands by task first, then each one in full.

<!-- generated:commands (tools/docs/generate.py; don't edit by hand) -->

## Commands by task

### Set up and change settings

| Command | What it does |
|---|---|
| [`bromigos settings`](#bromigos-settings) | Open [Settings](settings.md). `bromigos settings sound` opens one page; `--search wifi` finds a setting. |
| [`bromigos setup`](#bromigos-setup) | Ask the [first-run questions](first-run.md) again, all of them or one section: `bromigos setup voice`. |
| [`bromigos setup input`](#bromigos-setup-input) | Set the keyboard layout, key repeat, the mouse and the touchpad. |
| [`bromigos setup keybindings`](#bromigos-setup-keybindings) | List every key in a menu, and run the one you pick. |
| [`bromigos setup config`](#bromigos-setup-config) | Open one of your config files in your editor. When you close the Hyprland file, it's checked and reloaded safely. |
| [`bromigos keys`](#bromigos-keys) | Make [your own shortcuts](shortcuts.md): press new keys for anything. |
| [`bromigos display`](#bromigos-display) | Change your monitors' resolution, refresh rate, scale and layout. |
| [`bromigos dictate`](#bromigos-dictate) | [Dictate at your cursor](dictation.md): start, finish, cancel or check a recording. |
| [`bromigos sound`](#bromigos-sound) | Choose speakers and microphone, and set volumes. |
| [`bromigos net`](#bromigos-net) | Turn Wi-Fi on or off, join a network, or connect a VPN. |
| [`bromigos bluetooth`](#bromigos-bluetooth) | Turn [Bluetooth](bluetooth.md) on or off, pair or connect devices, and choose a headset's sound: hi-fi, or headset with the microphone. |
| [`bromigos bluetooth tui`](#bromigos-bluetooth-tui) | Bluetooth in the terminal: pair step by step, test a controller, switch a headset's sound. `--window` opens it in its own window. |
| [`bromigos power`](#bromigos-power) | Choose a power profile, see batteries, and set what closing the lid does. |
| [`bromigos power menu`](#bromigos-power-menu) | Open the keyboard [power menu](power-menu.md) in a terminal or text console. |
| [`bromigos clock`](#bromigos-clock) | Set the time zone and how the bar's clock looks. |
| [`bromigos notifications`](#bromigos-notifications) | Turn on do not disturb, and choose where notifications appear and how long they stay. |
| [`bromigos defaults`](#bromigos-defaults) | Choose the apps that open links, files, pictures and the rest. |
| [`bromigos startup`](#bromigos-startup) | Choose what starts when you log in. |
| [`bromigos idle`](#bromigos-idle) | Choose what happens when you leave the computer: the [screensaver, the lock and sleep](idle.md). |
| [`bromigos lock`](#bromigos-lock) | Lock the screen now. |
| [`bromigos windows`](#bromigos-windows) | See or forget where your floating windows go back to. |
| [`bromigos profile`](#bromigos-profile) | Set your name, and what VECTOR calls you. |
| [`bromigos avatar`](#bromigos-avatar) | Set your picture, saved as `~/.face`. Settings › Account shows it. |
| [`bromigos login`](#bromigos-login) | Sign in to [your Bromigos account](bromigos-account.md): with a code on the website, with `--ssh` and an SSH key on your account, or with `--with-token` and a personal access token. |
| [`bromigos whoami`](#bromigos-whoami) | Show which [Bromigos account](bromigos-account.md) this computer is signed in to, and how. |
| [`bromigos logout`](#bromigos-logout) | Sign out of your [Bromigos account](bromigos-account.md) on this computer. |
| [`bromigos keyring`](#bromigos-keyring) | Check [your keyring](bromigos-account.md#your-keyring), where sign-ins are kept, with `status`. `setup` makes your login unlock it. |
| [`bromigos private`](#bromigos-private) | Edit the private overlay: settings you keep encrypted in your dotfiles. Needs the `sops` and `age` packages. |
| [`bromigos hw`](#bromigos-hw) | See what [hardware](hardware.md) bromigOS found, or set up drivers with `bromigos hw setup`. `hw graphics`, `hw display`, `hw games`, `hw run` and `hw vfio` [choose what each graphics card is for](hardware.md#choose-what-each-card-is-for): the desktop, games, or virtual machines. |
| [`bromigos peripheral`](#bromigos-peripheral) | Turn on extra features for a [keyboard](peripherals.md), such as a Razer keyboard's macro keys, or an Xbox controller's driver: `bromigos peripheral enable xbox-controller`. |

### Change the look

| Command | What it does |
|---|---|
| [`bromigos theme`](#bromigos-theme) | List the [themes](themes-and-worlds.md), or switch: `bromigos theme set mire`. |
| [`bromigos console`](#bromigos-console) | Read or save a [text console font](shell.md#make-text-consoles-readable) for the next boot. |
| [`bromigos splash`](#bromigos-splash) | Check, enable or undo the [shutdown and restart splash](boot-menu.md#the-startup-and-shutdown-splash) on a GRUB system. |
| [`bromigos theme switcher`](#bromigos-theme-switcher) | Open the theme switcher, with a preview of each theme. |
| [`bromigos theme previews`](#bromigos-theme-previews) | Draw the theme switcher's previews again. |
| [`bromigos wallpaper`](#bromigos-wallpaper) | Switch between the den wallpapers you have. |
| [`bromigos accessibility`](#bromigos-accessibility) | Reduce motion or raise contrast. See [Accessibility](accessibility.md). |
| [`bromigos anim`](#bromigos-anim) | List the background's animations, and turn each one on or off. |
| [`bromigos scene`](#bromigos-scene) | Change the background's other settings: the world, the screensaver, the sound volume. |
| [`bromigos live`](#bromigos-live) | Turn the animated background on or off, or open a [hologram](holograms.md): `bromigos live timeline`. |
| [`bromigos tv guide`](#bromigos-tv-guide) | Open the den TV's [channel guide](themes-and-worlds.md#the-channel-guide): every channel, what's on now and next, and which screen shows it. Super+Alt+G does the same. |
| [`bromigos customize`](#bromigos-customize) | Preview themes and choose a panel layout in [Customize](themes-and-worlds.md#customize). |
| [`bromigos panels`](#bromigos-panels) | Show, hide or move the desktop [panels](panels.md), start edit mode, list every widget, and set the weather's place. |
| [`bromigos widgets`](#bromigos-widgets) | Show or hide one panel or all of them. |
| [`bromigos account`](#bromigos-account) | Sign a panel in to an online account, such as Twitch, GitHub, GitLab or Spotify. A service can have several accounts, such as gitlab.com and your company's GitLab. See [Panels that need an account](panels.md#panels-that-need-an-account). `bromigos account token` says how to make a Bromigos personal access token. |
| [`bromigos mute`](#bromigos-mute) | Mute or unmute the theme's sounds and VECTOR's voice together. |
| [`bromigos boot`](#bromigos-boot) | Turn the themed [boot menu](boot-menu.md) on or off. |
| [`bromigos secureboot`](#bromigos-secureboot) | Start bromigOS with Secure Boot on: `setup` signs it with a key of this computer's own, which you approve once at the next start. See [Secure Boot](install.md#secure-boot). |
| [`bromigos emblem`](#bromigos-emblem) | Draw a theme's emblem pictures. For people making themes. |

### VECTOR and AI

| Command | What it does |
|---|---|
| [`bromigos vector`](#bromigos-vector) | Talk to [VECTOR](vector.md) and control him: `bromigos vector ask "…"`, `bromigos vector status`, and his emergency switch, `bromigos vector off` and `on`. `bromigos vector connect` lets him [act as you in your companies](vector.md#let-vector-act-as-you-in-your-companies), with your own role in each; `disconnect` ends it. |
| [`bromigos delegation`](#bromigos-delegation) | The same as `bromigos vector connect`, `status` and `disconnect`: let [VECTOR act as you in your companies](vector.md#let-vector-act-as-you-in-your-companies). |
| [`bromigos memory`](#bromigos-memory) | See, export or clear what VECTOR remembers. |
| [`bromigos target`](#bromigos-target) | Choose [where AI work runs](where-ai-runs.md): your homelab, this machine or the cloud. |
| [`bromigos art`](#bromigos-art) | Make a world's artwork, on your homelab's ComfyUI or through nolgia, which costs money. `plan` prices it first. For people making worlds. |

### Your homelab

| Command | What it does |
|---|---|
| [`bromigos setup homelab`](#bromigos-setup-homelab) | Find [your homelab](homelab.md)'s services and connect them. |
| [`bromigos homelab`](#bromigos-homelab) | See what's connected from your homelab, and what doesn't answer. |
| [`bromigos media`](#bromigos-media) | Open [Your media](media.md) in the terminal: find and request media, see their channels and download progress, monitor, play or delete shows, films and albums. |
| [`bromigos lab`](#bromigos-lab) | Open [the lab console](lab.md): your homelab's status, its GPUs, and jobs to run on them. |
| [`bromigos ghosts`](#bromigos-ghosts) | See what [your ghosts](ghosts.md), your AI coding agents, are doing: every session, one in full with `show GS-12`, one live with `watch`, and the BRODEC jobs and Claude Code sessions on this computer with `local`. `tracker --mine` lists [your company's tickets](ghosts.md#the-tracker) that are yours, with due dates and cycles; `--ghost builder` shows one ghost's plate. `requests` lists what they've asked you and `answer Q-41 --choice ID` answers one; `inbox` is what needs you. `register` lets ghosts leave notes in your Claude Code session, `send` and `ask` leave one yourself, `mailbox accept` decides what reaches a session, and `edition` shares a run's proof. |
| [`bromigos connect`](#bromigos-connect) | What each of your companies has connected for [its ghosts](ghosts.md#connections): Google Workspace, mail, the tracker, GitHub, the model accounts (benched or not), its own tools, budgets and switches. A row that isn't connected says what it takes. `github --company example-co` makes [the company's GitHub App](ghosts.md#give-your-ghosts-read-access-to-your-code), which lets the lab read its private code: two clicks on GitHub. For a company's owners. `token --name notify_slack` stores the company's Slack webhook for [notices](ghosts.md#notices-in-slack-or-discord), and `--test` posts a test message to it. After `token` or `admin` stores a value, it waits for your lab to report it in use, never past the limit it prints. Ctrl-C stops the wait, and the value stays stored. If nothing in your lab uses the value yet, [it says so](ghosts.md#connections): `bromigos connect` lists it as "stored, not in use yet". |
| [`bromigos mail`](#bromigos-mail) | What [the lab's mail keeper](ghosts.md#your-mail) did in your mailboxes and your say over what it sends. `triage --company example-co` lists what needs you first, then the labels and filters it made for you and the rest it did, each with why and whether you can undo it. `switch ask --company example-co` makes each send wait for your Send; `switch auto --rule follow_ups` lets follow-ups go by themselves; `switch drafts` stops all sending. `sends` lists what waits for you, with the Gmail link to read each draft, and `send r-512` sends one. For a company's owners. |
| [`bromigos company`](#bromigos-company) | Have your lab make [a company's generated secrets](ghosts.md#make-a-companys-secrets), the ones nobody has to choose, and see what's still to do by hand. `setup example-co --check` only checks whether each could be made. For a company's owners. |
| [`bromigos import`](#bromigos-import) | Bring what you made with Claude into your lab: `claude-export ZIP --company example-co` takes [your own conversations in a Claude Team export](ghosts.md#bring-in-what-you-made-with-claude), and each becomes one of the company's documents, linked to its call, that its ghosts turn into tickets and work. Other members' are counted, never brought in. Run it with `--check` first. For a company's owners. |
| [`bromigos context`](#bromigos-context) | Take [your context](ghosts.md#take-your-context-with-you) to another AI tool or computer, and bring it back: `export --out ~/my-context.zip --company example-co` puts your instructions, Agent Skills and the company's pages in one Agent Plugin folder that Codex, Copilot, Cursor and other tools install as it is, and `--memories` adds VECTOR's memories; `import ~/my-context.zip --check` says what it would bring in. |
| [`bromigos builders`](#bromigos-builders) | VECTOR's [builders](coordinator-mcp.md) for work that needs this computer: `list` shows them with their card, state and pull request, `start PROJ-12 --kind lab` asks for one, `steer` and `stop` reach a running one, and `queue-pr org/repo#34` sends its pull request to review and the merge queue. `host` is the builder host on a computer with ghost, which starts each one in a worktree of its own and opens its pull request as your builders' GitHub account; `install` sets it up and turns it on. |
| [`bromigos desk`](#bromigos-desk) | Sign VECTOR's Google seat in on [its desk](ghosts.md#sign-vectors-seat-in), once: `sign-in --company example-co` starts a desk with no call, opens its live view with the keyboard and mouse, and says when the seat is signed in. `doctor --company example-co` checks the desk line by line, green or red, with a fix for each red line. `sso --company example-co` sets up [its sign-in with no password](ghosts.md#vectors-seat-signs-itself-in): your lab becomes the seat's single sign-on, and the desk signs it in by itself. For a company's owners. |
| [`bromigos owner steps`](#bromigos-owner-steps) | Do [the jobs in your lab only you can do](lab.md#for-power-users), one by one, from a list your lab's repository keeps. Each step shows what it would change, then asks. |
| [`bromigos traces`](#bromigos-traces) | Open [the lab's trace store](traces.md), where you see what every ghost, company, ticket and model spent: `sign-in` opens it and puts its admin password on your clipboard, read from the cluster with your own kube access. |
| [`bromigos ghost setup`](#bromigos-ghost-setup) | Connect [ghost](ghosts.md#ghost-the-coding-agent-you-drive), the coding agent in your terminal, to your lab's model gateway: your key from Vault with your own Vault login, into your keyring, never shown. When your lab has a ticket service, also [your company's tickets](ghosts.md#tickets-from-ghost), with nothing to fill in: your company map with your own GitHub login, and your own tickets key, made when you have none. Run `vault login` and `gh auth login` first. `coordinator` sets ghost up to [do the coordinator's job](ghosts.md#ghost-as-the-coordinator) in one folder: VECTOR's tools, the builders' rules, its sessions in BRODEC, and this machine's hand-off key pinned for the company's lead. |
| [`bromigos ghost tickets-key`](#bromigos-ghost-tickets-key) | Make your own key for [your company's ticket service](ghosts.md#tickets-from-ghost) in Vault, with your own Vault login, never shown. `--check` only says whether you have one. `bromigos ghost setup` does this too. |
| [`bromigos lead`](#bromigos-lead) | Open [the session that stays](ghosts.md#a-session-that-stays): your Lead in ghost, which keeps running when you leave and is where you left it when you come back. `tell` leaves a message in it from a script, shown as the script's and never taken for your word. |
| [`bromigos ghosts mcp`](#bromigos-ghosts-mcp) | The MCP server that lets a Claude Code or Codex session [talk to your ghosts](ghosts.md#let-claude-talk-to-your-ghosts): `send`, `ask` and `inbox`. Add it with `claude mcp add`. |
| [`bromigos mcp`](#bromigos-mcp) | The [coordinator's MCP server](coordinator-mcp.md): a Claude Code session that runs your build reads and acts on how work flows, runs, tickets, the lead's channel, Needs you, sessions, pages, usage and the shift doctor, as a service identity of its own, never your sign-in; every act is recorded with `by: coordinator`. `check` signs it in and says what it can read; `install --project DIR` adds it to that directory's Claude Code settings. |
| [`bromigos shift`](#bromigos-shift) | Open [the shift](lab.md#the-shift) on the desktop: BRODEC at its Command Center, or Peek with `peek`. `open /c/example-co/s/GS-226` opens one session in BRODEC, and `open --ref example-co/app#211` the session for an issue or pull request. `notify set` sets a company's quiet hours, how finished work is told, and which of your notices also go to its [Slack or Discord](ghosts.md#notices-in-slack-or-discord) (`--outside`). `doctor` shows the shift doctor's newest reports, and `doctor --run` asks the lab to run its checks now. |
| [`bromigos fleet`](#bromigos-fleet) | Set up and check a local AI worker fleet. `init` saves a request, `plan` lists prerequisites, `apply` installs a reviewed runtime bundle, and `status` checks service readiness. See [Fleet setup](fleet.md). |
| [`bromigos fleet setup`](#bromigos-fleet-setup) | Set up a fleet step by step: the [Fleet setup](fleet.md) page in Settings on a desktop, or [the same steps in the terminal](fleet.md#set-up-in-the-terminal) over SSH or with `--terminal`. It resumes where it stopped. |
| [`bromigos business`](#bromigos-business) | Check a [business manifest](business.md), render the files it makes, and compare them with what's live. `adopt` writes one for a business you set up by hand. `provision tickets` sets up its tracker in your lab, as a pull request to your lab repository. |
| [`bromigos hw salvage`](#bromigos-hw-salvage) | See what this computer could run as a home server, before you [install bromigOS Server](server-setup.md#check-the-computer-first) on it. It reads the hardware and changes nothing. |

### Apps, extensions and the menu

| Command | What it does |
|---|---|
| [`bromigos menu`](#bromigos-menu) | Open the [menu](menu.md). `--dump` prints everything in it. |
| [`bromigos webapp`](#bromigos-webapp) | Keep a website as an app of its own: [web apps](webapps.md). |
| [`bromigos apps setup`](#bromigos-apps-setup) | Put the [app bundle](apps.md)'s settings in place. |
| [`bromigos ext`](#bromigos-ext) | Find, install, update and remove [extensions](extensions.md). |
| [`bromigos extensions`](#bromigos-extensions) | Open the extensions window: what you have, and what you can add. |
| [`bromigos install extension`](#bromigos-install-extension) | Install an extension. The same as `bromigos ext install`. |
| [`bromigos remove extension`](#bromigos-remove-extension) | Remove an extension. The same as `bromigos ext remove`. |
| [`bromigos commands`](#bromigos-commands) | List every `bromigos` command on this machine, your own included. |

### Install, update and recover

| Command | What it does |
|---|---|
| [`bromigos install`](#bromigos-install) | [Install](install.md) bromigOS on an Arch Linux system. `install.sh` runs this for you. |
| [`bromigos update`](#bromigos-update) | [Update](update-and-rollback.md) everything. `--check` says what it would do; `--rollback` undoes the last update. |
| [`bromigos whats-new`](#bromigos-whats-new) | Read [what's new](whats-new.md) in this release, offline. `--all` shows every release. |
| [`bromigos channel`](#bromigos-channel) | See or change the [update channel](update-and-rollback.md#channels) you follow. |
| [`bromigos storage`](#bromigos-storage) | See each drive's [health](storage.md#check-your-drives-health), plan a [data drive](storage.md), copy and verify files, then review a path switch while keeping the originals. |
| [`bromigos rollback`](#bromigos-rollback) | See whether updates can be undone on this machine, and set that up. |
| [`bromigos aur`](#bromigos-aur) | See which [AUR](apps.md#install-an-app-from-the-aur) packages have updates waiting. `bromigos aur off` leaves the AUR out of updates and removes bromigOS's paru; `on` brings it back. |
| [`bromigos restart`](#bromigos-restart) | Restart the parts of the desktop that still run old code after an update. |
| [`bromigos status`](#bromigos-status) | Check that the background, VECTOR and the session are running. |
| [`bromigos doctor`](#bromigos-doctor) | [Check this computer](doctor.md): disks, services, updates, network, sound, graphics and sign-ins, each problem with its fix. `--fix` does the safe ones. What the doctors of your homelab, ghost and your company found is in the same list. |
| [`bromigos alerts`](#bromigos-alerts) | See what [needs you](alerts.md) on this computer: failing drives, full disks, updates, backups, stopped services. `check` looks again now. |
| [`bromigos activity`](#bromigos-activity) | See the [long jobs](activity.md) this computer is running or ran: their steps, and how each ended. `answer` replies to a job that asks you something, and `cancel` stops one when that is safe. `run` starts a command as a job that carries on when you close the terminal. |
| [`bromigos about`](#bromigos-about) | Show the version, the update channel, this machine's hardware and bromigOS's packages. |

### Screenshots and recordings

| Command | What it does |
|---|---|
| [`bromigos shot`](#bromigos-shot) | Take a screenshot: `bromigos shot region` or `bromigos shot screen`. |
| [`bromigos rec`](#bromigos-rec) | Start or stop a screen recording. |

### Used by the desktop itself

The desktop runs these for you. You don't need them day to day.

| Command | What it does |
|---|---|
| [`bromigos session`](#bromigos-session) | Connects programs to the running desktop session. |
| [`bromigos lock-run`](#bromigos-lock-run) | Starts the lock screen, and keeps the screen locked if the lock screen crashes. |
| [`bromigos banner`](#bromigos-banner) | Prints the login banner in a terminal. |
| [`bromigos secrets`](#bromigos-secrets) | Refreshes the desktop's secret files from Vault, if you keep secrets there. |

### Shell prompt

| Command | What it does |
|---|---|
| [`bromigos shell`](#bromigos-shell) | Choose the zsh prompt: mehshell, Starship or a plain prompt. See [Shell and terminal](shell.md). |

### Playing games

| Command | What it does |
|---|---|
| [`bromigos game`](#bromigos-game) | Give the game your keys and quiet the desktop. See [Playing games](games.md). |
| [`bromigos game setup`](#bromigos-game-setup) | Install Steam with your graphics cards' 32-bit drivers. See [Steam and Proton](games.md#steam-and-proton). |
| [`bromigos game proton`](#bromigos-game-proton) | List, install or remove Proton versions, such as GE-Proton. |
| [`bromigos game check`](#bromigos-game-check) | Find what stops games from starting. `--fix` repairs it now. |
| [`bromigos game maintain`](#bromigos-game-maintain) | Keep Steam and Proton ready. It runs by itself after each update and each time Steam exits. |

### Other commands

| Command | What it does |
|---|---|
| [`bromigos fieldkit`](#bromigos-fieldkit) | Field Kit (Repair. Recon. Deploy.): the menu (Repair, Lab, Tools, Install, Shell), or one job: why, black-screen, status, make-stick, remote, usb (docs/fieldkit.md) |
| [`bromigos code`](#bromigos-code) | Start ghost, the coding agent, in the current directory |
| [`bromigos assets`](#bromigos-assets) | The company asset library: read your companies' art folders, and send what the lab's library lacks with an index the ghosts search |
| [`bromigos bar`](#bromigos-bar) | The bar: start, restart or stop it (a user service that comes back by itself) |
| [`bromigos mascot`](#bromigos-mascot) | STATIC, the mascot: on, quiet (his face but no thought bubbles) or off everywhere |
| [`bromigos qr`](#bromigos-qr) | Themed QR codes: a world's colours, its emblem, an art mode for BRODEC; checked by decoding |
| [`bromigos server`](#bromigos-server) | bromigOS Server: its status (SSH, firewall, updates and their health, roles, backups, disks, the lab's cluster), its roles, backups and safe automatic updates |
| [`bromigos welcome`](#bromigos-welcome) | The welcome tour after an install: Wi-Fi, your screens, a world, VECTOR and his voice, your homelab, the keys; every step skippable |
| [`bromigos welcome console`](#bromigos-welcome-console) | The welcome tour in the terminal (bromigOS Server's first sign-in): the network, SSH, joining your lab, and what's here |
| [`bromigos wol`](#bromigos-wol) | Keep Wake-on-LAN on for wired network cards |

## Every command in full

Each command's own help, A to Z. Commands built into `bromigos` show their whole `--help`; the others show how to call them and an example or two, and their own `--help` says more.

### bromigos about

About this machine and bromigOS: the version and channel, the packages, the hardware, the licences, the last update.

```text
bromigos about [status] | text | last-update  [--json]
```

For example:

```text
bromigos about
bromigos about text
bromigos about --json
```

From the `bromigos-desktop` package.

### bromigos accessibility

```text
Reduced motion and high contrast: show them, set them (`bromigos accessibility motion reduced`, `contrast high`), measure a theme's colours (`check`)

Usage: bromigos accessibility [OPTIONS] [COMMAND]

Commands:
  status    The settings and how the current theme's colours measure (the default)
  motion    How much the desktop moves: full, reduced or still
  contrast  The colours' contrast: normal or high
  effects   The Lite look, for older or slower machines: full or lite
  check     Measure a theme's colours, normal and high contrast, against high contrast's targets
  help      Print this message or the help of the given subcommand(s)

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos accessibility status

```text
The settings and how the current theme's colours measure (the default)

Usage: bromigos accessibility status [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos accessibility motion

```text
How much the desktop moves: full, reduced or still

Usage: bromigos accessibility motion [OPTIONS] <LEVEL>

Arguments:
  <LEVEL>
          Possible values:
          - full:    Everything moves as designed
          - reduced: Calmer and slower: no parallax, flicker, flashes or static; window animations fade
          - still:   The live background holds a still frame; no window animations

Options:
      --no-reload
          Write the setting and render the theme, but tell no running app

      --json
          Print the JSON document (schema in core/README.md)

  -h, --help
          Print help (see a summary with '-h')
```

#### bromigos accessibility contrast

```text
The colours' contrast: normal or high

Usage: bromigos accessibility contrast [OPTIONS] <LEVEL>

Arguments:
  <LEVEL>
          Possible values:
          - normal: The theme's own colours
          - high:   Every colour the theme renders raised to WCAG AAA (text 7:1), panels opaque

Options:
      --no-reload
          Write the setting and render the theme, but tell no running app

      --json
          Print the JSON document (schema in core/README.md)

  -h, --help
          Print help (see a summary with '-h')
```

#### bromigos accessibility effects

```text
The Lite look, for older or slower machines: full or lite

Usage: bromigos accessibility effects [OPTIONS] <LEVEL>

Arguments:
  <LEVEL>
          Possible values:
          - full: Every effect as designed: animations, blur, shadows, the live background
          - lite: The Lite look: the theme's colours held still, no blur, shadows or rounded corners

Options:
      --no-reload
          Write the setting and render the theme, but tell no running app

      --json
          Print the JSON document (schema in core/README.md)

  -h, --help
          Print help (see a summary with '-h')
```

#### bromigos accessibility check

```text
Measure a theme's colours, normal and high contrast, against high contrast's targets

Usage: bromigos accessibility check [OPTIONS] [THEME]

Arguments:
  [THEME]  The theme (default: the current one)

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

### bromigos account

Sign in to the online accounts widgets use (Twitch, GitHub, GitLab, Spotify), several per service if you like; tokens stay in your keyring.

```text
bromigos account list [PROVIDER] | add PROVIDER NAME [base=URL] [client_id=ID] [label=TEXT] | remove PROVIDER NAME | status|login|logout|set-token|configure PROVIDER [--as NAME] [client_id=ID] [base=URL]
```

For example:

```text
bromigos account login twitch
bromigos account add gitlab work base=https://git.example.org
bromigos account configure gitlab --as work client_id=abc123
bromigos account login gitlab --as work
bromigos account list
```

From the `bromigos-core` package.

### bromigos activity

What this computer and its lab are doing: long jobs with named steps, that keep running when you close the terminal, can ask you a question, and can be read later; ComfyUI generations and pipeline runs beside them.

```text
bromigos activity [list [--all] [--limit N] [--lab|--server] [--json]] | show [ID] [--log N] [--json] | watch [ID] [--lab|--server] [--no-images] [--once] | answer ID CHOICE [--json] | cancel ID [--json] | retry ID [--via VIA] [--device NAME] [--agent NAME] [--detach] [--json] | run --kind KIND --title WORDS [--subject TYPE:ID[:NAME]] [--lock NAME]… [--parent ID] [--cancel-safe] [--retry-safe] [--via VIA] [--device NAME] [--agent NAME] [--detach] [--json] -- COMMAND… | emit RUN start --title WORDS [--kind KIND] [--subject TYPE:ID[:NAME]] [--pid PID] [--agent NAME] | emit RUN ::LINE… | emit RUN media PATH [--step ID] [--output] | emit RUN end [STATE] [WORDS…] | follow [--system] [--once] [--poll S] [--idle S --wanted FILE] [--allow-dropin PATH]
```

For example:

```text
bromigos activity
bromigos activity watch
bromigos activity show
bromigos activity list --lab --json
sudo bromigos activity answer drive.replace swapped
sudo bromigos activity cancel backup
bromigos activity emit ships start --title "Universe assets: ships"
bromigos activity emit ships ::step cutout running Cutting out ship-a
sudo bromigos activity run --kind backup.run --title "Backing up" --lock backup-repo -- bromigos server backup run
```

From the `bromigos-core` package.

### bromigos alerts

What on this computer needs you: failing drives, full disks, updates, backups, failed services, the UPS; the checks behind your phone's alerts.

```text
bromigos alerts [--json] | check [--system|--user] [--boot] [--only CHECK] [--json] | notify | checks [--json] | channels [list] [--json] | channels add discord|webhook [NAME] [--detail minimal|full] [--severity LIST] [--sources LIST] [--quiet HH:MM-HH:MM] [--critical-in-quiet] [--resolved] [--per-hour N] [--off] | channels remove NAME | channels test NAME [--json] | channels send [--json]
```

For example:

```text
bromigos alerts
bromigos alerts --json
sudo bromigos alerts check --system
bromigos alerts checks
bromigos alerts channels
sudo bromigos alerts channels add discord
sudo bromigos alerts channels test discord
```

From the `bromigos-core` package.

### bromigos anim

```text
Every wallpaper animation and whether it's on; turn them on, off or reset

Usage: bromigos anim [OPTIONS] [VERB] [NAMES]...

Arguments:
  [VERB]      Turn on, off, or back to the defaults (no verb: list them) [possible values: on, off, reset]
  [NAMES]...  Animation names, or "all" (reset with none: all)

Options:
      --json  Print the JSON document (after any change; schema in core/README.md)
  -h, --help  Print help
```

### bromigos apps setup

Seed the app bundle's user configs (neovim, tmux, lazygit, mise, Chromium) where you have none.

```text
bromigos apps setup [--check]
```

For example:

```text
bromigos apps setup
bromigos apps setup --check
```

From the `bromigos-apps` package.

### bromigos art

```text
A world's art: plan (price it), run (make it through nolgia), status, mark

Usage: bromigos art [OPTIONS] <COMMAND>

Commands:
  plan    What a run would make and the exact credits, from nolgia's live catalog
  run     Make what isn't produced (or ASSET…) through nolgia, and log each job
  status  What's produced, missing, stale or new, and which backends answer (nolgia's credentials, the homelab ComfyUI)
  make    Make one thing through create.toml's providers, outside any world (VECTOR's hologram builder and gen3d.py call this). CAPABILITY: image.generate, image.edit, image.cutout, image.upscale, video.loop, video.upscale, model3d.generate
  init    Start a new world's art.toml: lab-only (every asset made on the lab's own models, through its ComfyUI), with each stage's recipe commented out. Writes themes/WORLD/art.toml in the checkout you're in, or --dir; never overwrites
  mark    Record an asset made outside `art run` as produced with its current recipe
  help    Print this message or the help of the given subcommand(s)

Options:
      --json       Print the JSON document (schema in core/README.md)
      --dir <DIR>  The world's theme directory (default: themes/WORLD/ in the checkout you're in, then ~/.config/bromigos/themes/WORLD/, then the system's)
  -h, --help       Print help
```

#### bromigos art plan

```text
What a run would make and the exact credits, from nolgia's live catalog

Usage: bromigos art plan [OPTIONS] <WORLD> [ASSETS]...

Arguments:
  <WORLD>      
  [ASSETS]...  Only these assets (and the inputs they need that aren't produced)

Options:
      --force      Make the named assets again even if they're done
      --json       Print the JSON document (schema in core/README.md)
      --dir <DIR>  The world's theme directory (default: themes/WORLD/ in the checkout you're in, then ~/.config/bromigos/themes/WORLD/, then the system's)
  -h, --help       Print help
```

#### bromigos art run

```text
Make what isn't produced (or ASSET…) through nolgia, and log each job

Usage: bromigos art run [OPTIONS] <WORLD> [ASSETS]...

Arguments:
  <WORLD>      
  [ASSETS]...  

Options:
      --force                  
      --json                   Print the JSON document (schema in core/README.md)
      --dir <DIR>              The world's theme directory (default: themes/WORLD/ in the checkout you're in, then ~/.config/bromigos/themes/WORLD/, then the system's)
      --max-credits <CREDITS>  Refuse to start when the plan costs more (exit 3), and stop before a job that would take the run past it. No cap by default
  -h, --help                   Print help
```

#### bromigos art status

```text
What's produced, missing, stale or new, and which backends answer (nolgia's credentials, the homelab ComfyUI)

Usage: bromigos art status [OPTIONS] <WORLD>

Arguments:
  <WORLD>  

Options:
      --json       Print the JSON document (schema in core/README.md)
      --dir <DIR>  The world's theme directory (default: themes/WORLD/ in the checkout you're in, then ~/.config/bromigos/themes/WORLD/, then the system's)
  -h, --help       Print help
```

#### bromigos art make

```text
Make one thing through create.toml's providers, outside any world (VECTOR's hologram builder and gen3d.py call this). CAPABILITY: image.generate, image.edit, image.cutout, image.upscale, video.loop, video.upscale, model3d.generate

Usage: bromigos art make [OPTIONS] --out <FILE> <CAPABILITY>

Arguments:
  <CAPABILITY>  

Options:
      --json                     Print the JSON document (schema in core/README.md)
      --prompt <PROMPT>          The prompt (image.generate, image.edit, video.loop; optional otherwise)
      --dir <DIR>                The world's theme directory (default: themes/WORLD/ in the checkout you're in, then ~/.config/bromigos/themes/WORLD/, then the system's)
      --input <FILE>             An input image (the image to edit, cut out, upscale or model; the start frame; references for image.generate), or the clip to upscale; repeat for more
      --mask <FILE>              An edit's mask (transparent = may change)
      --provider <ID>            Use only this provider (comfyui:<name> or nolgia)
      --model <MODEL>            The workflow (ComfyUI) or model id (nolgia); needs --provider
      --aspect <ASPECT>          W:H for a new image or video
      --duration <DURATION>      A video's length in seconds (default 5)
      --resolution <RESOLUTION>  A video's resolution tier (nolgia's quality; a ComfyUI workflow's sizes, e.g. 720p or 480p)
      --alpha <MODE>             video.loop: make the world's loop from the raw clip with theme/tools/glow-loop.py (crop to the creature, cut at the wrap, matte): luma (glow on black, drawn additive), stacked (colour over its matte) or mask (also OUT-mask.png, a soft oval edge); the raw clip is kept as OUT-raw.mp4
      --post <ARG>               An argument for glow-loop.py with --alpha (repeat), e.g. --post=--width=960
      --out <FILE>               Where to write the result (.png, .mp4, .glb)
      --max-credits <CREDITS>    Skip a provider whose job would cost more
      --extra <KEY=VALUE>        A provider option, KEY=VALUE (VALUE as JSON when it parses, else text), e.g. texture=true for a textured nolgia mesh, scale=2 for an upscale; repeat for more
  -h, --help                     Print help
```

#### bromigos art init

```text
Start a new world's art.toml: lab-only (every asset made on the lab's own models, through its ComfyUI), with each stage's recipe commented out. Writes themes/WORLD/art.toml in the checkout you're in, or --dir; never overwrites

Usage: bromigos art init [OPTIONS] <WORLD>

Arguments:
  <WORLD>  

Options:
      --json       Print the JSON document (schema in core/README.md)
      --dir <DIR>  The world's theme directory (default: themes/WORLD/ in the checkout you're in, then ~/.config/bromigos/themes/WORLD/, then the system's)
  -h, --help       Print help
```

#### bromigos art mark

```text
Record an asset made outside `art run` as produced with its current recipe

Usage: bromigos art mark [OPTIONS] <WORLD> <ASSET>

Arguments:
  <WORLD>  
  <ASSET>  

Options:
      --job <JOB>          The nolgia job that made it
      --json               Print the JSON document (schema in core/README.md)
      --credits <CREDITS>  The credits it cost
      --dir <DIR>          The world's theme directory (default: themes/WORLD/ in the checkout you're in, then ~/.config/bromigos/themes/WORLD/, then the system's)
      --at <AT>            When it was made (RFC 3339; default now)
      --seconds <SECONDS>  
      --by <BY>            What made it [default: "bromigos art mark"]
  -h, --help               Print help
```

### bromigos assets

The company asset library: read your companies' art folders, and send what the lab's library lacks with an index the ghosts search.

```text
bromigos assets index [--config FILE] [--json] | sync [--config FILE] [--check] [--json] | icon COMPANY PATH [--config FILE] [--json] | icon COMPANY --letters [--json]
```

For example:

```text
bromigos assets index
bromigos assets sync --check
bromigos assets sync
bromigos assets icon bromigos pictures/logo/mark-512.png
```

From the `bromigos-core` package.

### bromigos aur

```text
The AUR (build recipes Arch users share; docs/aur.md): `status` (the helper here, whether bromigos update uses it, the AUR updates waiting), `on`, `off`, `ensure`

Usage: bromigos aur [OPTIONS] [COMMAND]

Commands:
  status  The helper here (bromigOS's paru, or your own paru or yay), whether bromigos update uses it, and the AUR updates waiting (paru -Qua) (the default)
  on      Use the AUR: bromigos update updates AUR packages, and bromigOS's paru is installed when there's no paru or yay here (sudo pacman -S paru)
  off     Leave the AUR alone: bromigos update doesn't touch AUR packages, and the paru bromigOS installed is removed (sudo pacman -R paru); a helper you installed stays
  ensure  bromigOS's paru, unless the AUR is off here or a helper is installed: what bromigos install and the update's migration run. Exit 75 when paru isn't in the repositories pacman has synced yet
  help    Print this message or the help of the given subcommand(s)

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help

The AUR (Arch User Repository) holds build recipes that Arch users share; anyone can submit one, so nobody vets them. bromigOS never needs it: an install comes from Arch's repositories and bromigOS's own, where its build of paru is too. With the AUR on (the default), bromigos update updates your AUR packages after the repositories', inside the same snapshot pair, and paru shows each recipe's changes for you to review first (--yes skips the review). The setting: ~/.config/bromigos/aur.toml. docs/aur.md.
```

#### bromigos aur status

```text
The helper here (bromigOS's paru, or your own paru or yay), whether bromigos update uses it, and the AUR updates waiting (paru -Qua) (the default)

Usage: bromigos aur status [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos aur on

```text
Use the AUR: bromigos update updates AUR packages, and bromigOS's paru is installed when there's no paru or yay here (sudo pacman -S paru)

Usage: bromigos aur on [OPTIONS]

Options:
      --yes      pacman doesn't ask
      --dry-run  Only say what it would do
      --json     Print the JSON document (schema in core/README.md)
  -h, --help     Print help
```

#### bromigos aur off

```text
Leave the AUR alone: bromigos update doesn't touch AUR packages, and the paru bromigOS installed is removed (sudo pacman -R paru); a helper you installed stays

Usage: bromigos aur off [OPTIONS]

Options:
      --yes      pacman doesn't ask
      --dry-run  Only say what it would do
      --json     Print the JSON document (schema in core/README.md)
  -h, --help     Print help
```

#### bromigos aur ensure

```text
bromigOS's paru, unless the AUR is off here or a helper is installed: what bromigos install and the update's migration run. Exit 75 when paru isn't in the repositories pacman has synced yet

Usage: bromigos aur ensure [OPTIONS]

Options:
      --yes      pacman doesn't ask
      --dry-run  Only say what it would do
      --json     Print the JSON document (schema in core/README.md)
  -h, --help     Print help
```

### bromigos avatar

Your picture (~/.face, which the login screen shows), and whether your profile may be shared (dotfiles, the private overlay).

```text
bromigos avatar [status] | set FILE | clear  [--json]
```

For example:

```text
bromigos avatar
bromigos avatar set ~/Pictures/me.png
bromigos avatar clear
```

From the `bromigos-desktop` package.

### bromigos banner

The login banner: the emblem beside live readings (kernel, uptime, load, memory, disk).

```text
bromigos banner
```

From the `bromigos-desktop` package.

### bromigos bar

The bar: start, restart or stop it (a user service that comes back by itself).

```text
bromigos bar start|restart|stop|status [--json]
```

For example:

```text
bromigos bar status
bromigos bar restart
```

From the `bromigos-desktop` package.

### bromigos bluetooth

Bluetooth: the adapter (on, off, visible), paired devices, pairing new ones, through bluez.

```text
bromigos bluetooth [status] | power on|off|toggle | discoverable on|off | scan [SECONDS] | pair MAC | connect MAC | disconnect MAC | trust MAC on|off | remove MAC | profile MAC hifi|headset | audio-default on|off | panel [pair MAC|scan] | menu | tui [--window] | session  [--json]
```

For example:

```text
bromigos bluetooth
bromigos bluetooth power on
bromigos bluetooth scan
bromigos bluetooth pair 00:00:5E:00:53:10
bromigos bluetooth profile 00:00:5E:00:53:10 headset
bromigos bluetooth panel
```

From the `bromigos-desktop` package.

### bromigos bluetooth tui

Bluetooth in the terminal: pair step by step, connect, test a controller, switch a headset's sound.

```text
bromigos bluetooth tui [--window]
```

For example:

```text
bromigos bluetooth tui
bromigos bluetooth tui --window
```

From the `bromigos-core` package.

### bromigos boot

```text
The boot menu: bromigOS's GRUB theme in your theme's colours (`bromigos boot theme status|on|off|apply`; docs/boot.md)

Usage: bromigos boot [COMMAND]

Commands:
  theme  GRUB's theme: status (default), on (turn it on, in the current theme's colours), off (GRUB's own menu, and it stays off here), apply (/boot on the current theme)
  help   Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### bromigos boot theme

```text
GRUB's theme: status (default), on (turn it on, in the current theme's colours), off (GRUB's own menu, and it stays off here), apply (/boot on the current theme)

Usage: bromigos boot theme [OPTIONS] [ACTION]

Arguments:
  [ACTION]  status, on, off or apply

Options:
      --no-prompt  on, apply: never ask sudo for a password (then the next bromigos update does it)
      --auto       on: not where `off` turned it off (bromigos install, setup, the migration)
      --dry-run    Only say what it would run
      --json       Print the JSON document (schema in core/README.md)
  -h, --help       Print help
```

### bromigos builders

VECTOR's builders on this computer: the host that starts, steers, stops and follows builder sessions, and queues their pull requests.

```text
bromigos builders
```

For example:

```text
bromigos builders list
bromigos builders start PROJ-12 --kind lab
bromigos builders queue-pr org/repo#34
bromigos builders host --once
```

From the `bromigos-core` package.

### bromigos business

Business manifests: one file per company for its coding agents, the files rendered from it, and what its trackers need in its lab.

```text
bromigos business discover --org ORG --control-repo NAME --app SLUG [--json] | validate FILE | render FILE [--target github|lab|all] [--out DIR] [--lab-repo PATH] | render FILE --diff --control-repo OWNER/NAME --lab-repo PATH | adopt ID --control-repo OWNER/NAME --lab-repo PATH [--out FILE] [--secrets auto|cli|store|off] | provision tickets FILE [--lab-repo PATH [--write | --pr]] [--out DIR] [--json] | engine take FILE|ID --to REF [--lab-repo PATH] [--engine OWNER/NAME] [--control-repo OWNER/NAME] [--switch-on [--wait SECONDS]] [--check] [--json] | setup FILE control-repo|runner-app|app-permission [--app SLUG] [--permission NAME=LEVEL] [--from DIR] [--check] | setup control-repo --repo OWNER/NAME [--company ID] [--app SLUG] [--vault-path MOUNT/PATH] [--from DIR] [--check] [--json]
```

For example:

```text
bromigos business validate example-co.yaml
bromigos business render example-co.yaml --out rendered
bromigos business adopt example-co --control-repo example-org/agents --lab-repo ~/src/lab --out example-co.yaml
bromigos business render example-co.yaml --diff --control-repo example-org/agents --lab-repo ~/src/lab
bromigos business provision tickets example-co.yaml --lab-repo ~/src/lab --pr
bromigos business engine take example-co.yaml --to main --check
bromigos business setup example-co.yaml runner-app
```

From the `bromigos-homelab` package.

### bromigos channel

```text
The update channel this machine follows (stable, rc, edge, dev): show it, or switch

Usage: bromigos channel [OPTIONS] [NAME]

Arguments:
  [NAME]  Switch to this channel (rewrites the [bromigos] Server line with sudo)

Options:
      --repo <URL>     The repository's base URL, when it isn't known (after dev) or changes
      --dev-dir <DIR>  dev: the local repository's directory (default ~/.local/share/bromigos/repo)
      --json           Print the JSON document (schema in core/README.md)
  -h, --help           Print help
```

### bromigos clock

Date and time: the time zone, network time, and the bar's clock (24 or 12 hour, seconds, the date).

```text
bromigos clock [status] | timezone ZONE | ntp on|off | format 24|12 | seconds on|off | date on|off | hook | zones | reset  [--json]
```

For example:

```text
bromigos clock
bromigos clock timezone Europe/Lisbon
bromigos clock format 12
bromigos clock date on
```

From the `bromigos-desktop` package.

### bromigos code

```text
Start ghost, the coding agent, in the current directory.

Install the bromigos-ghost package and run `ghost setup` to connect your models. Pass ghost arguments after `code`. Use `bromigos code -- --help` for ghost's own help.

Usage: bromigos code [GHOST_ARGS]...

Arguments:
  [GHOST_ARGS]...
          ghost's own arguments (none: a session here)

Options:
  -h, --help
          Print help (see a summary with '-h')
```

### bromigos commands

```text
Every command: the built-ins and the bromigos-<group>-<name> executables found

Usage: bromigos commands [OPTIONS]

Options:
      --json   
      --check  Report commands with no summary, and route collisions (exit 1 if any)
      --all    Include hidden commands
  -h, --help   Print help
```

### bromigos company

Have your lab make a company's generated secrets (the ones nobody has to choose), or check whether it could, and say what is still to do by hand.

```text
bromigos company setup COMPANY [--check] [--json]
```

For example:

```text
bromigos company setup example-co
bromigos company setup example-co --check
bromigos company setup example-co --json
```

From the `bromigos-core` package.

### bromigos connect

What each of your companies has connected for its agents (Google Workspace, mail, the tracker, GitHub, the model accounts, its own tools, budgets and switches, social accounts) and how each stands, from your lab's session store.

```text
bromigos connect [--company NAME] [--json] | github --company NAME [--events|--lab-pins|--schedule|--merge-queue] [--check] [--no-browser] | google --company NAME [--connection NAME [--use all|meeting] [--yes]] [--customer-data none|IDS] [--mail [--customer-mail none|LIST]] [--ask-again] [--no-browser] | google --company NAME --connection NAME --remove | google --company NAME --connection NAME --change-use all|meeting | google --clients FILE... --company NAME | google setup --company NAME [--account ADDRESS] [--project ID] [--mail] [--connection NAME [--use all|meeting]] [--from DIR] [--check] [--yes] [--no-browser] | admin --company NAME [--name CONNECTION] [--no-wait] | token --company NAME --name CONNECTION [--project ID] [--no-wait] | token --company NAME --name notify_slack|notify_discord --test | gcloud --company NAME [--project ID] [--lab-repo DIR] [--check] [--yes] [--show] [--adopt NAME] [--jwks FILE] [--no-pr] | site --company NAME --site SITE --account ADDRESS [--check] | site --company NAME --site SITE --remove | claude [--label NAME] | claude --rotate N [--label NAME] | claude --number N --label NAME | stripe --company NAME [--no-wait] | chatgpt --company NAME [--file PATH] | copilot --company NAME [--file PATH]
```

For example:

```text
bromigos connect
bromigos connect --company example-co
bromigos connect --json
bromigos connect github --company example-co
bromigos connect github --company example-co --check
bromigos connect github --company example-co --events
bromigos connect github --company example-co --lab-pins
bromigos connect github --company example-co --schedule
bromigos connect github --company example-co --merge-queue
bromigos connect google --company example-co --customer-data none
bromigos connect google --company example-co --customer-data none --mail --customer-mail none
bromigos connect google --company example-co --connection sam --use meeting
bromigos connect google --clients ~/Downloads/client_secret_web.json ~/Downloads/client_secret_desktop.json --company example-co
bromigos connect google setup --company example-co --account you@example.com
bromigos connect google setup --company example-co --account admin@example.com --mail --connection sam
bromigos connect google setup --company example-co --account admin@example.com --connection sam --use meeting
bromigos connect google setup --company personal --account you@gmail.com --mail
bromigos connect admin --company example-co --name funnel
bromigos connect token --company example-co --name studio --project drafts
bromigos connect token --company example-co --name notify_slack
bromigos connect token --company example-co --name notify_slack --test
bromigos connect gcloud --company example-co
bromigos connect gcloud --company example-co --check
bromigos connect gcloud --company example-co --show
bromigos connect site --company example-co --site forum --account agent@example.com
bromigos connect site --company example-co --site forum --account agent@example.com --check
bromigos connect site --company example-co --site forum --remove
bromigos connect claude --label personal
bromigos connect claude --rotate 2
bromigos connect claude --number 1 --label personal
bromigos connect stripe --company example-co
bromigos connect chatgpt --company example-co
bromigos connect copilot --company example-co
```

From the `bromigos-core` package.

### bromigos console

Read or save the text console font for the next boot.

```text
bromigos console status [--json] | font small|medium|large|default
```

For example:

```text
bromigos console status
sudo bromigos console font large
sudo bromigos console font default
```

From the `bromigos-core` package.

### bromigos context

Take your context with you, or bring it in: your instructions, Agent Skills, a company's pages and VECTOR's memories as one Agent Plugin folder other AI tools install.

```text
bromigos context export [--out DIR|FILE.zip] [--company NAME] [--skills DIR]... [--memories] [--json] | import BUNDLE [--company NAME] [--claude] [--force] [--check] [--json]
```

For example:

```text
bromigos context export
bromigos context export --out ~/my-context.zip --company example-co
bromigos context export --memories
bromigos context import ~/my-context.zip --check
bromigos context import ~/my-context --company example-co
```

From the `bromigos-core` package.

### bromigos customize

Customize: the themes and the widget gallery in one window, with tabs (SUPER+CTRL+SHIFT+SPACE).

```text
bromigos customize [--tab themes|widgets] [--save-layout]
```

For example:

```text
bromigos customize
bromigos customize --tab widgets
bromigos customize --save-layout
```

From the `bromigos-desktop` package.

### bromigos defaults

Default apps: the browser, file manager, editor, viewers and players (xdg-mime), the terminal and file manager bromigOS's keys start, your web apps.

```text
bromigos defaults [status] | set KIND APP | terminal APP|COMMAND | files APP|COMMAND | apps [KIND] | webapp-add NAME URL | webapp-catalog NAME | webapp-remove NAME | reset  [--json]
```

For example:

```text
bromigos defaults
bromigos defaults set browser firefox.desktop
bromigos defaults terminal foot.desktop
bromigos defaults apps editor
```

From the `bromigos-desktop` package.

### bromigos delegation

Let your own VECTOR act as you in each of your companies: connect, status, disconnect (also `bromigos vector connect`).

```text
bromigos delegation connect [--scope "..."] [--no-browser] | status [--json] | disconnect
```

For example:

```text
bromigos vector connect
bromigos vector status
bromigos vector disconnect
```

From the `bromigos-core` package.

### bromigos desk

VECTOR's desk in your lab: sign its Google seat in with one command, or set up its sign-in with no password.

```text
bromigos desk sign-in --company NAME [--no-browser] [--no-start] [--wait MINUTES] | doctor --company NAME [--meet-test] [--json] | sso --company NAME [--no-browser] [--out FILE] [--entity-id URL --acs URL]
```

For example:

```text
bromigos desk sign-in --company example-co
bromigos desk doctor --company example-co
bromigos desk doctor --company example-co --meet-test
bromigos desk sso --company example-co
bromigos desk sso --company example-co --entity-id https://accounts.google.com/samlrp/metadata?rpid=03abc --acs https://accounts.google.com/samlrp/acs?rpid=03abc
```

From the `bromigos-core` package.

### bromigos dictate

Hold to dictate into the focused app, with an audio meter and transcript preview.

```text
bromigos dictate on | off | cancel | status [--json]
```

For example:

```text
bromigos dictate status
bromigos dictate on
bromigos dictate off
bromigos dictate cancel
```

From the `bromigos-desktop` package.

### bromigos display

Displays: each output's resolution, refresh rate, scale, position, orientation and the primary, applied with a 15-second check that reverts by itself.

```text
bromigos display [status] | apply [--output NAME [--mode WxH@HZ] [--scale S] [--position XxY] [--transform 0-7] [--off|--on]]… [--primary NAME] [--confirm SECONDS] | keep | revert | reset [--confirm SECONDS]  [--json]
```

For example:

```text
bromigos display
bromigos display apply --output DP-1 --mode 2560x1440@144 --scale 1.25
bromigos display keep
bromigos display revert
```

From the `bromigos-desktop` package.

### bromigos doctor

Check this computer: disks, services, updates, network, sound, graphics and sign-ins, each problem with its fix.

```text
bromigos doctor [--fix] [--only CHECK] [--source computer|lab|ghost|fleet] [--company NAME] [--json]
```

For example:

```text
bromigos doctor
bromigos doctor --fix
bromigos doctor --only sound
bromigos doctor --source lab
bromigos doctor --json
```

From the `bromigos-core` package.

### bromigos emblem

Build a theme's emblem kit (SVGs, PNGs, banner braille, lock layers).

```text
bromigos emblem build --theme DIR
```

From the `bromigos-core` package.

### bromigos ext

```text
Extensions from git: themes, decks, widgets, VECTOR tools, homelab adapters, commands, hooks (install, list, info, update, remove, new, search)

Usage: bromigos ext [OPTIONS] [COMMAND]

Commands:
  install   Install from a git URL, a folder or a catalog name: SOURCE[@tag|@branch|@commit]
  list      The installed extensions (and themes of yours not from one)
  info      One extension: installed (its ledger entry, files checked), or what a source would install (fetched and checked; nothing installed)
  update    Update one extension (or --all): shows what changed and any new permissions first
  remove    Remove an extension: its links, its checkout (the ledger keeps a line)
  enable    Link a disabled extension's parts again (its files are checked first)
  disable   Unlink an extension's parts; its checkout stays
  new       A working starter of KIND in ./NAME: theme, live-deck, live-layer, widget, vector-tool, vector-memory, vector-skill, homelab-adapter, command, hook
  search    The catalogs' extensions (bromigOS's own, or catalogs = […] in ~/.config/bromigos/ext.toml)
  validate  Check an extension folder (default .): its manifest, parts and permissions
  migrate   Themes installed before extensions (copied into ~/.config/bromigos/themes): each one a catalog has, file for file, becomes an extension that updates
  help      Print this message or the help of the given subcommand(s)

Options:
      --json  Print the JSON document
  -h, --help  Print help

Sources: a git URL (https://, ssh://, git@host:path, file://) or a folder, with
@tag, @branch or @commit to pin it (or --ref); or a name from the catalogs
(bromigos ext search). A theme repository without a bromigos-ext.toml installs as a
theme. Installed: ~/.local/share/bromigos/ext/src/<name> (a git checkout), linked into
~/.local/share/bromigos/ext/active/; the ledger: ~/.local/state/bromigos/ext/ledger.json.

Themes install at once. Anything else (code, or something VECTOR uses) shows its
permissions and asks you at a terminal; an update shows what changed first.
```

#### bromigos ext install

```text
Install from a git URL, a folder or a catalog name: SOURCE[@tag|@branch|@commit]

Usage: bromigos ext install [OPTIONS] <SOURCE>

Arguments:
  <SOURCE>  

Options:
      --json         Print the JSON document
      --ref <REF>    A branch, tag or commit (instead of @ref)
      --path <DIR>   The extension's folder inside the repository
      --name <NAME>  A theme repository without a manifest: install it under this name
      --copy         A folder that's a git repository: install its files as they are (uncommitted changes too) instead of its last commit
      --adopt        A theme of yours with the same name (an old `theme install`): move it aside (kept in ~/.local/state/bromigos/ext/adopted) and install this one
  -h, --help         Print help
```

#### bromigos ext list

```text
The installed extensions (and themes of yours not from one)

Usage: bromigos ext list [OPTIONS]

Options:
      --json    Print the JSON document
      --verify  Also check every file against the ledger
  -h, --help    Print help
```

#### bromigos ext info

```text
One extension: installed (its ledger entry, files checked), or what a source would install (fetched and checked; nothing installed)

Usage: bromigos ext info [OPTIONS] <WHAT>

Arguments:
  <WHAT>  

Options:
      --json         Print the JSON document
      --ref <REF>    
      --path <DIR>   
      --name <NAME>  
  -h, --help         Print help
```

#### bromigos ext update

```text
Update one extension (or --all): shows what changed and any new permissions first

Usage: bromigos ext update [OPTIONS] [NAME]

Arguments:
  [NAME]  

Options:
      --all        Every installed extension
      --json       Print the JSON document
      --ref <REF>  Move to this branch, tag or commit
      --check      Only say what would change
  -h, --help       Print help
```

#### bromigos ext remove

```text
Remove an extension: its links, its checkout (the ledger keeps a line)

Usage: bromigos ext remove [OPTIONS] <NAME>

Arguments:
  <NAME>  

Options:
      --json  Print the JSON document
  -h, --help  Print help
```

#### bromigos ext enable

```text
Link a disabled extension's parts again (its files are checked first)

Usage: bromigos ext enable [OPTIONS] <NAME>

Arguments:
  <NAME>  

Options:
      --json  Print the JSON document
  -h, --help  Print help
```

#### bromigos ext disable

```text
Unlink an extension's parts; its checkout stays

Usage: bromigos ext disable [OPTIONS] <NAME>

Arguments:
  <NAME>  

Options:
      --json  Print the JSON document
  -h, --help  Print help
```

#### bromigos ext new

```text
A working starter of KIND in ./NAME: theme, live-deck, live-layer, widget, vector-tool, vector-memory, vector-skill, homelab-adapter, command, hook

Usage: bromigos ext new [OPTIONS] <KIND> <NAME>

Arguments:
  <KIND>  
  <NAME>  

Options:
      --dir <DIR>  Where (default ./NAME)
      --json       Print the JSON document
  -h, --help       Print help
```

#### bromigos ext search

```text
The catalogs' extensions (bromigOS's own, or catalogs = […] in ~/.config/bromigos/ext.toml)

Usage: bromigos ext search [OPTIONS] [TERM]

Arguments:
  [TERM]  

Options:
      --json         Print the JSON document
      --kind <KIND>  Only this kind (theme, live-deck, widget, …)
      --refresh      Fetch the catalogs now (they are kept six hours)
  -h, --help         Print help
```

#### bromigos ext validate

```text
Check an extension folder (default .): its manifest, parts and permissions

Usage: bromigos ext validate [OPTIONS] [DIR]

Arguments:
  [DIR]  

Options:
      --json  Print the JSON document
  -h, --help  Print help
```

#### bromigos ext migrate

```text
Themes installed before extensions (copied into ~/.config/bromigos/themes): each one a catalog has, file for file, becomes an extension that updates

Usage: bromigos ext migrate [OPTIONS]

Options:
      --dry-run  Only say which
      --json     Print the JSON document
  -h, --help     Print help
```

### bromigos extensions

Extensions in a window: what's installed and the catalog, with previews; pick one to install, update, turn off or remove.

```text
bromigos extensions [--list [--json]]
```

For example:

```text
bromigos extensions
bromigos extensions --list
```

From the `bromigos-desktop` package.

### bromigos fieldkit

```text
Field Kit (Repair. Recon. Deploy.): the menu (Repair, Lab, Tools, Install, Shell), or one job: why, black-screen, status, make-stick, remote, usb (docs/fieldkit.md)

Usage: bromigos fieldkit [ARGS]...

Arguments:
  [ARGS]...
```

### bromigos fleet

Set up and inspect your own local coding fleet.

```text
bromigos fleet setup [--from STEP] [--restart] | init FILE --company-manifest PATH --runtime-bundle PATH [--kubeconfig PATH --context NAME] [--json] | plan [FILE] [--trust-local-bundle] [--json] | apply [FILE] --expected-plan DIGEST [--trust-local-bundle] [--json] | status [FILE] [--refresh-cluster] [--json] | activate [FILE] --expected-plan DIGEST [--json] | prepare COMPANY --out DIR [--local-endpoint URL] [--json] | cluster {plan,apply} [--expected-plan DIGEST] [--json] | github-app {check,import-runner,publish-agent} COMPANY --key-file PATH --role {runner,agent} [--expected-plan DIGEST] [--json] | bundle COMPANY --settings FILE --out DIR [--json] | releases [--json] | repository plan FILE [--json] | repository publish FILE --expected-plan DIGEST [--json] | repository app-links --org ORG --slug SLUG --role {runner,agent} [--json] | provider {status,login,probe,keys} [FILE] [--json]
```

For example:

```text
bromigos fleet setup
bromigos fleet status --json
bromigos fleet plan fleet.json --json
```

From the `bromigos-homelab` package.

### bromigos fleet setup

Set up a fleet: the Settings page on a desktop, the same steps in this terminal without one.

```text
bromigos fleet setup [--if-pending] [--terminal [--from STEP] [--restart]]
```

From the `bromigos-desktop` package.

### bromigos game

Give games the keyboard, quiet the desktop, and restore it afterwards.

```text
bromigos game on|off|toggle|status | auto on|off [--json]
```

For example:

```text
bromigos game on
bromigos game off
bromigos game auto on
```

From the `bromigos-desktop` package.

### bromigos game check

Check Steam, Proton and the desktop for what stops games starting; --fix repairs it now.

```text
bromigos game check [--fix] [--json]
```

For example:

```text
bromigos game check
bromigos game check --fix
```

From the `bromigos-desktop` package.

### bromigos game maintain

Keep Steam and Proton ready by itself: the latest GE-Proton, games set to a removed Proton, broken runtimes.

```text
bromigos game maintain [--wait] [--refresh] [--no-download] [--dry-run] [--notify] [--json]
```

For example:

```text
bromigos game maintain --dry-run
bromigos game maintain
```

From the `bromigos-desktop` package.

### bromigos game proton

Proton versions for Steam: list them, install the latest GE-Proton (checksum verified), remove one.

```text
bromigos game proton [list] | install [VERSION] | remove VERSION [--force]  [--json]
```

For example:

```text
bromigos game proton
bromigos game proton install
bromigos game proton remove GE-Proton10-25
```

From the `bromigos-desktop` package.

### bromigos game setup

Install Steam with the 32-bit graphics drivers for this machine's GPUs, and GameMode.

```text
bromigos game setup [--dry-run] [--yes] [--json]
```

For example:

```text
bromigos game setup --dry-run
bromigos game setup
```

From the `bromigos-desktop` package.

### bromigos ghost setup

Connect ghost, the coding agent in your terminal, to your lab's model gateway and your company's tickets in one step.

```text
bromigos ghost setup [--gateway URL] [--vault PATH#FIELD] [--tickets URL] [--tickets-vault PATH#FIELD] [--companies OWNER/REPO] [--no-tickets] [--store keyring|file] [--no-doctor] | coordinator [--folder DIR] [--company NAME] [--wrapper PATH] [--vault-config PATH] [--also-read FILE]... [--lab-repo URL] [--pin-key ed25519:... [--machine-name NAME]] [--no-gateway|--keys-again] [--no-machine] [--no-handoff-key] [--no-check] [--print]
```

From the `bromigos-core` package.

### bromigos ghost tickets-key

Make your own key for your company's ticket service in Vault, with your own login, never shown.

```text
bromigos ghost tickets-key [--check] [--tickets-vault PATH#FIELD] [--companies OWNER/REPO]
```

From the `bromigos-core` package.

### bromigos ghosts

What your ghosts (AI coding agents) are doing and asking, across every company: the Command Center (what needs you, what's running, what's coming up, what finished), the calendar of scheduled jobs, the crew, the company's tracker, their sessions from your lab's session store, one in full, one live, their requests and your answers, and the BRODEC jobs and Claude Code sessions on this computer.

```text
bromigos ghosts [--company NAME] [--json] | status [--company NAME] [--json] | schedule [status] [--company NAME] [--json] | schedule run ID [--company NAME] [--no-wait] [--json] | schedule add [--title T --does TEXT --when W --model local|claude|gateway] [--yes] [--company NAME] [--json] | acts [status] [--company NAME] [--json] | acts stop|start --company NAME [--no-wait|--check] | yes [list] [--company NAME] [--json] | yes give|back ACTION [--for WHOM] [--yes] [--company NAME] [--json] | facts [list] [--company NAME] [--json] | facts allow COMPANY FACT... [--yes] [--company NAME] [--json] | facts back COMPANY [FACT...] [--company NAME] [--json] | calendar [--day|--week|--month] [--company NAME] [--json] | crew [--company NAME] [--json] | cast [--json] | tracker [--mine|--ghost ID|--assignee NAME] [--all] [--company NAME] [--json] | pages [WORDS] [--company NAME] [--json] | page WORDS [--company NAME] [--json] | feedback REF|--schedule ID|--ghost ID up|down|none [--comment TEXT] | direct TEXT [--company NAME] | list [--company NAME] [--limit N] [--all] [--json] | show REF [--company NAME] [--json] | watch REF [--after N] [--company NAME] [--json] | local [--limit N] [--json] | requests [show Q-n] [--state S] [--company NAME] [--json] | answer Q-n --choice ID [--note TEXT] [--company NAME] [--json] | answer --recommended [--company NAME] [--yes] [--json] | inbox [--company NAME] [--json] | seen REF [--seq N] [--company NAME] | notices [--follow] [--after N] [--json] | register [--engine claude|codex] [--session UUID] [--company NAME] [--again] [--no-hook] | send REF TEXT [--from REF|--as-me] [--reply-to MSG] [--expires 1h] | ask REF TEXT | messages REF | mailbox [REF] | mailbox accept off|preview|on [REF] [--from ghost,vector,person] | mailbox release|drop MSG | edition new|list|show|preview|seal|revoke|publish | take SOURCE [--into DIR] [--branch NAME] [--engine claude|codex] [--no-open] [--json] | accept DIR [--json]
```

For example:

```text
bromigos ghosts
bromigos ghosts status
bromigos ghosts status --company example-co
bromigos ghosts schedule
bromigos ghosts schedule run morning-brief --company example-co
bromigos ghosts schedule add --company example-co
bromigos ghosts acts
bromigos ghosts acts stop --company example-co
bromigos ghosts yes
bromigos ghosts yes give act:publish --for schedule:blog-writer --company example-co
bromigos ghosts yes back act:publish --company example-co
bromigos ghosts facts
bromigos ghosts facts allow other-co engine --company example-co
bromigos ghosts facts back other-co --company example-co
bromigos ghosts calendar
bromigos ghosts calendar --month --company example-co
bromigos ghosts crew
bromigos ghosts tracker
bromigos ghosts tracker --mine
bromigos ghosts tracker --ghost builder --all
bromigos ghosts pages
bromigos ghosts page money
bromigos ghosts feedback GS-12 down --comment "too long"
bromigos ghosts direct "pause the research job" --company example-co
bromigos ghosts list
bromigos ghosts show GS-12
bromigos ghosts show my-org/widgets#34
bromigos ghosts watch GS-12 --after 40
bromigos ghosts local
bromigos ghosts --company example-co --json
bromigos ghosts requests
bromigos ghosts requests show Q-41
bromigos ghosts answer Q-41 --choice house
bromigos ghosts answer --recommended --company example-co
bromigos ghosts inbox
bromigos ghosts seen GS-12
bromigos ghosts notices --follow
bromigos ghosts register
bromigos ghosts mailbox accept preview
bromigos ghosts send GS-214 "the API moved to v2"
bromigos ghosts edition new GS-214 --to owner,member
bromigos ghosts take ./branch.bundle
bromigos ghosts accept branch
```

From the `bromigos-core` package.

### bromigos ghosts mcp

An MCP server (stdio) for a Claude Code or Codex session to talk to your ghosts: send, ask and inbox.

```text
bromigos ghosts mcp
```

For example:

```text
claude mcp add --scope user bromigos-ghosts -- /usr/lib/bromigos/bin/bromigos-ghosts-mcp
```

From the `bromigos-core` package.

### bromigos homelab

The homelab connection: status (what provides what, what's unreachable), adapters, check &lt;capability&gt;.

```text
bromigos homelab
```

From the `bromigos-homelab` package.

### bromigos hw

```text
This machine's hardware: its GPUs and their drivers, a laptop's battery, backlight, touchpad and power profiles; `hw setup` sets them up (docs/hardware.md)

Usage: bromigos hw [OPTIONS] [COMMAND]

Commands:
  detect    What this machine is and what `bromigos hw setup` would do (the default)
  display   Which card draws the login screen and the desktop (read-only), or change it: `use CARD|auto`, `keep`, `cancel`, `reset` (Settings › Graphics)
  setup     Set this machine's hardware up: drivers, early KMS, a hybrid laptop's GPUs, power profiles, Hyprland's GPU environment (sudo for the system's part)
  graphics  Every graphics card and what it's for: the desktop, games and heavy apps, virtual machines (what Settings › Graphics shows)
  games     The card games and heavy apps use (Automatic: the strongest), or change it
  run       Run a program on the games card: bromigos hw run -- PROGRAM [ARGS] (a Steam game's launch options: bromigos hw run -- %command%)
  vfio      Virtual machines: each card's checks for VFIO passthrough, or `reserve CARD` and `release CARD|all` (by PCI address; sudo, then a restart)
  help      Print this message or the help of the given subcommand(s)

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help

What it reads: the PCI display devices (NVIDIA's own supported-chips list and Mesa's tables say which driver), the DMI chassis type, batteries, the lid, backlights, touchpads, the kernels, mkinitcpio's MODULES. What setup does, only where it differs: the GPU's packages (never swapping an installed NVIDIA driver), NVIDIA's early KMS, a hybrid laptop's render GPU (udev names, AQ_DRM_DEVICES for Hyprland), runtime power management for its NVIDIA GPU, and on a laptop brightnessctl and power-profiles-daemon. A driver only the AUR has (NVIDIA's 580.xx and 470.xx branches) is offered through paru, after a question. What each card is for (the desktop, games and heavy apps, virtual machines): hw graphics, hw display, hw games, hw run, hw vfio, and Settings › Graphics. What an old PC could run as a home server: hw salvage (the salvage scan; package bromigos-lab; docs/salvage.md). docs/hardware.md.
```

#### bromigos hw detect

```text
What this machine is and what `bromigos hw setup` would do (the default)

Usage: bromigos hw detect [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos hw display

```text
Which card draws the login screen and the desktop (read-only), or change it: `use CARD|auto`, `keep`, `cancel`, `reset` (Settings › Graphics)

Usage: bromigos hw display [OPTIONS] [COMMAND]

Commands:
  use     Draw the desktop on CARD (a PCI address such as 0000:03:00.0, or card1), or `auto`. A new card is tried first: log out and in, then `keep` it; a restart goes back
  keep    Keep the card being tried (after a login on it worked)
  cancel  Stop trying a card: the desktop stays where it was
  reset   Back to Automatic, from a text console too (sudo); then restart the login screen
  help    Print this message or the help of the given subcommand(s)

Options:
      --hyprland         Print the GPU order for Hyprland (the chosen card's, else the automatic one), or nothing when there is no clear choice
      --hyprland-chosen  Print "trial DEVICES" or "chosen DEVICES" for a card chosen in Settings, else nothing (Hyprland's startup asks this first)
      --json             Print the JSON document (schema in core/README.md)
  -h, --help             Print help
```

#### bromigos hw setup

```text
Set this machine's hardware up: drivers, early KMS, a hybrid laptop's GPUs, power profiles, Hyprland's GPU environment (sudo for the system's part)

Usage: bromigos hw setup [OPTIONS]

Options:
      --dry-run    Only say what it would do
      --yes        Answer pacman's questions with their defaults (unattended)
      --user-only  Only your own part: Hyprland's GPU environment (no sudo, no packages)
      --aur        Build a driver only the AUR has (NVIDIA's 580.xx or 470.xx) with paru without asking first; paru still shows its recipe for review unless --yes (docs/aur.md)
      --json       Print the JSON document (schema in core/README.md)
  -h, --help       Print help
```

#### bromigos hw graphics

```text
Every graphics card and what it's for: the desktop, games and heavy apps, virtual machines (what Settings › Graphics shows)

Usage: bromigos hw graphics [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos hw games

```text
The card games and heavy apps use (Automatic: the strongest), or change it

Usage: bromigos hw games [OPTIONS] [COMMAND]

Commands:
  use    Run games and heavy apps on CARD (a PCI address, or card1), or `auto` (the strongest)
  steam  Start Steam on the games card (your copy of Steam's launcher), or stop
  help   Print this message or the help of the given subcommand(s)

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos hw run

```text
Run a program on the games card: bromigos hw run -- PROGRAM [ARGS] (a Steam game's launch options: bromigos hw run -- %command%)

Usage: bromigos hw run [OPTIONS] [COMMAND]...

Arguments:
  [COMMAND]...  The program and its arguments, after `--`

Options:
      --print  Print the environment it sets (NAME=VALUE lines), and run nothing without a program
      --json   Print the JSON document (schema in core/README.md)
  -h, --help   Print help
```

#### bromigos hw vfio

```text
Virtual machines: each card's checks for VFIO passthrough, or `reserve CARD` and `release CARD|all` (by PCI address; sudo, then a restart)

Usage: bromigos hw vfio [OPTIONS] [COMMAND]

Commands:
  reserve  Reserve CARD for virtual machines (vfio-pci, by PCI address, from the next start): writes three files, makes the initramfs again (sudo)
  release  Give CARD (or `all`) back to its own driver, from the next start (sudo)
  help     Print this message or the help of the given subcommand(s)

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

### bromigos hw salvage

Salvage scan: what this computer can do as a home server, judged by bromigOS Server's own catalogue (read-only).

```text
bromigos hw salvage [--json] [--save FILE] [--answers FILE] [--identifiers]
```

For example:

```text
bromigos hw salvage
sudo bromigos hw salvage
bromigos hw salvage --json
bromigos hw salvage --save salvage-report.txt
bromigos hw salvage --answers salvage.toml
```

From the `bromigos-homelab` package.

### bromigos idle

```text
Idle and lock: when the screensaver starts, the screen locks, the displays go off and it suspends (status, set, preset, stay-awake, off, undo; docs/idle.md)

Usage: bromigos idle [OPTIONS] [COMMAND]

Commands:
  status      The policy in force, in plain words, with any warnings (the default)
  set         Change it: KEY VALUE pairs. screensaver|lock|displays|suspend on|off|MINUTES (a time also turns it on: 8, 90m, 1h), activity on|off|SECONDS, lock-before-sleep on|off, or any section.key of idle.toml
  preset      A preset: default (bromigOS's timers), screensaver-only (the screensaver at its time, nothing locks, dims or sleeps), presentation (nothing idles)
  stay-awake  Stay awake for a while: 1h, 2h, 30m, 90 (minutes) or until-off; `off` ends it; `toggle [TIME]` turns it off when on, else on (1 h)
  off         Stop staying awake (stay-awake off)
  undo        Put idle.toml back as it was before the last change (again: redo)
  apply       Render the policy and restart this session's hypridle
  hook        Point ~/.config/hypr/hypridle.conf at the rendered policy, keeping your own listeners (an update's migration runs it)
  render      Print the hypridle config the policy renders to
  start       Hyprland's autostart: render the policy, then run hypridle (--detach: start it in this session now, through the compositor, unless it runs already)
  help        Print this message or the help of the given subcommand(s)

Options:
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

#### bromigos idle status

```text
The policy in force, in plain words, with any warnings (the default)

Usage: bromigos idle status [OPTIONS]

Options:
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

#### bromigos idle set

```text
Change it: KEY VALUE pairs. screensaver|lock|displays|suspend on|off|MINUTES (a time also turns it on: 8, 90m, 1h), activity on|off|SECONDS, lock-before-sleep on|off, or any section.key of idle.toml

Usage: bromigos idle set [OPTIONS] <KEY VALUE> <KEY VALUE>...

Arguments:
  <KEY VALUE> <KEY VALUE>...  

Options:
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

#### bromigos idle preset

```text
A preset: default (bromigOS's timers), screensaver-only (the screensaver at its time, nothing locks, dims or sleeps), presentation (nothing idles)

Usage: bromigos idle preset [OPTIONS] <NAME>

Arguments:
  <NAME>  

Options:
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

#### bromigos idle stay-awake

```text
Stay awake for a while: 1h, 2h, 30m, 90 (minutes) or until-off; `off` ends it; `toggle [TIME]` turns it off when on, else on (1 h)

Usage: bromigos idle stay-awake [OPTIONS] <TIME|until-off|off|toggle> [TIME]

Arguments:
  <TIME|until-off|off|toggle>  
  [TIME]                       toggle: how long when it turns on (default 1h)

Options:
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

#### bromigos idle off

```text
Stop staying awake (stay-awake off)

Usage: bromigos idle off [OPTIONS]

Options:
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

#### bromigos idle undo

```text
Put idle.toml back as it was before the last change (again: redo)

Usage: bromigos idle undo [OPTIONS]

Options:
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

#### bromigos idle apply

```text
Render the policy and restart this session's hypridle

Usage: bromigos idle apply [OPTIONS]

Options:
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

#### bromigos idle hook

```text
Point ~/.config/hypr/hypridle.conf at the rendered policy, keeping your own listeners (an update's migration runs it)

Usage: bromigos idle hook [OPTIONS]

Options:
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

#### bromigos idle render

```text
Print the hypridle config the policy renders to

Usage: bromigos idle render [OPTIONS]

Options:
      --defaults    The packaged defaults' config instead of yours
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

#### bromigos idle start

```text
Hyprland's autostart: render the policy, then run hypridle (--detach: start it in this session now, through the compositor, unless it runs already)

Usage: bromigos idle start [OPTIONS]

Options:
      --detach      
      --json        Print the JSON document (schema in core/README.md)
      --no-restart  Write and render only: don't restart hypridle
  -h, --help        Print help
```

### bromigos import

Bring what you made with Claude (your own conversations in a Claude Team export, the pages Claude made in them and your artifacts list) into your lab, as your company's documents its ghosts turn into work.

```text
bromigos import claude-export ZIP... --company NAME [--member EMAIL] [--check] [--json]
```

For example:

```text
bromigos import claude-export ~/Downloads/data-*.zip --company example-co --check
bromigos import claude-export ~/Downloads/data-2026-12-08-batch-0000.zip --company example-co
bromigos import claude-export export.zip --company example-co --member you@example.com --json
```

From the `bromigos-core` package.

### bromigos install

```text
Install bromigOS on this machine (after install.sh): the packages, services, the hardware, your configs, the desktop settings and the theme, then the first-run setup

Usage: bromigos install [OPTIONS]

Options:
      --dry-run         Only say what it would do
      --with <PACKAGE>  Optional packages too (e.g. --with bromigos-homelab --with herdr)
      --yes             Answer pacman's questions with their defaults (unattended)
      --no-services     Leave services alone
      --force-dm        Enable SDDM even when another display manager is enabled
      --theme <THEME>   The theme when none is set yet [default: wick]
      --no-hardware     Leave the hardware alone (drivers, early KMS, power profiles: bromigos hw setup later)
      --no-aur          No AUR helper: paru isn't installed, and bromigos update leaves the AUR alone (bromigos aur on, any time; docs/aur.md)
      --no-setup        Don't run the first-run setup afterwards
      --answers <FILE>  Setup's answers from a file (TOML; docs/install.md) instead of asking
      --json            Print the JSON document (schema in core/README.md)
  -h, --help            Print help
```

### bromigos install extension

Install an extension from a git URL, a folder or a catalog name (bromigos ext install).

```text
bromigos install extension SOURCE[@tag|@branch]
```

For example:

```text
bromigos install extension https://github.com/you/thing@v1.0
bromigos install extension hello-deck
```

From the `bromigos-core` package.

### bromigos keyring

The keyring that keeps your sign-ins (oo7): whether it runs and your login unlocks it, and setting that up.

```text
bromigos keyring status [--json] | setup [--dry-run]
```

For example:

```text
bromigos keyring status
bromigos keyring setup
```

From the `bromigos-core` package.

### bromigos keys

Your shortcuts without editing Lua: press a key for a default, a menu item, an app, a web app or a command; list, unbind, reset.

```text
bromigos keys [bind [KEYS] [--default KEYS | --from KEYS | --menu ID | --webapp NAME | --exec CMD [--what TEXT]] [--swap | --replace] [--yes] | list [--all] [--json] | check KEYS [--json] | unbind KEYS [--yes] | reset [KEYS] [--yes] | undo]
```

For example:

```text
bromigos keys
bromigos keys bind --default "SUPER + SPACE"
bromigos keys bind "SUPER + M" --default "SUPER + SPACE" --swap
bromigos keys bind "SUPER + ALT + G" --webapp gmail
bromigos keys list
bromigos keys reset
```

From the `bromigos-desktop` package.

### bromigos lab

Your homelab's console: status, models, jobs, doctor and guided maintenance (no arguments: the live dashboard).

```text
bromigos lab [status [--json] | models [list|load|unload|recommend|plan|upgrades] … | run KIND [PRESET] [--prompt …] [--input FILE] [--text …] [--cloud] [--wait] | jobs [list|watch|logs|cancel|retry] [ID] | doctor [--json] | tasks [--json] [--all] [--repo OWNER/NAME] | shift [--demo FILE] | maintenance [check|status|plan shutdown|startup|CHANGE|run PLAN_ID|resume RUN_ID] … | power [status|plan TARGET on|off|run PLAN_ID|resume RUN_ID] … | network [setup|join|connect|status|approve|remove|rotate] … | media search|get|status|upcoming|language … | provision [--guided [--start-over] | --local … --plan|--apply | --check ITEM | plan|apply|cluster|add-node|remove-node|vm|storage|capacity|add SERVICE|remove SERVICE --repo PATH …] | secrets [status|set|generate|rotate|recovery] … | identity add NAME [--vault-tag TAG] [--apply] | identity client CLIENT_ID [--apply] | egress-ca COMPANY [--recertify] [--apply] | vault apply TAG [--apply] [--homelab PATH] | sandbox setup [--apply] [--homelab PATH] | nas shares [--apply] [--homelab PATH] | power-key [--apply] [--homelab PATH] | rollback APP [--to N | --all [--sync ID | --before TIME] | --resume] [--apply] [--deployment NAME] [--kubeconfig PATH] | argo-source [github [--copy URL] | back] [--apply] [--kubeconfig PATH] | worker [status|on|off|toggle] [--drain] [--node NAME] [--kubeconfig PATH] [--json] | recovery-key [--second] [--replace] [--homelab PATH] | gateway-keys [--rotate NAME | --retire NAME [--now]] [--apply] [--homelab PATH] | router [--apply] [--homelab PATH] [--kubeconfig PATH] | keys [list|set NAME [--apply] [--replace]] [--homelab PATH] | app-data [status|move [--dry-run]|remove-old] | studio [status | plan | apply | rollback [CAPABILITY] | upgrade [--apply]] [--licence L] [--json] | apps [list [--all] | show ID | add ID… [--plan] | remove ID [--delete-data] [--plan] | restart ID | logs ID [-f] | budget [ID…]] [--json] | deploy ID | restart ID | logs ID | backups [list | show [ID] [PATH] | restore [ID] [PATH…] [--to DIR | --in-place [--apply]] | test [--all] | run | check | go-bag [status | drives | setup [DRIVE] [--erase] | run | forget] | copy-databases | holds [PATH…] | job PATH…] [--from go-bag] [--json] | connectors [list [--kind one-click|key] [--category NAME] [--all] | search WORDS | show ID] [--json] | connect … | link [--intent self-hosted|hosted] [--json] | target …]
```

For example:

```text
bromigos lab
bromigos lab status
bromigos lab run image --prompt "a lighthouse at dusk"
bromigos lab run hologram --prompt "a brass telescope"
bromigos lab run voice --text "Lights are on."
bromigos lab jobs watch
bromigos lab doctor
bromigos lab tasks
bromigos lab provision
bromigos lab network setup --on quadlet --node you@labbox --endpoint lan --lan-address 192.0.2.20
bromigos lab network join
bromigos lab network names --fix
bromigos lab media get "Cowboy Bebop" --seasons all --specials
bromigos lab apps
sudo bromigos lab apps add photos
sudo bromigos lab apps remove photos
bromigos lab backups
bromigos lab backups restore /etc/fstab
bromigos lab connectors search stripe
bromigos lab link
```

From the `bromigos-homelab` package.

### bromigos lead

Open your Lead's own session in ghost: it keeps running when you leave, and is where you left it when you come back.

```text
bromigos lead [--folder DIR] | tell [--from NAME] [TEXT | -]
```

For example:

```text
bromigos lead
bromigos lead tell --from night-script "The backup failed twice."
```

From the `bromigos-core` package.

### bromigos live

```text
The whole animated background: on|off (runtime), or any bromigos-live command

Usage: bromigos live [ARGS]...

Arguments:
  [ARGS]...
```

```text
bromigos live start|stop|restart|status|open <deck>|tv <verb>|<deck> …
```

From the `bromigos-live` package.

### bromigos lock

```text
Lock the screen now (loginctl lock-session)

Usage: bromigos lock

Options:
  -h, --help  Print help
```

### bromigos lock-run

```text
The lock launcher hypridle runs: keeps the screen locked if the locker crashes

Usage: bromigos lock-run

Options:
  -h, --help  Print help
```

### bromigos login

Sign in to your Bromigos account: a code on the website, an SSH key, or a personal access token; the sign-in stays in your keyring.

```text
bromigos login [--ssh [--key PATH] | --with-token] [--no-browser]
```

For example:

```text
bromigos login
bromigos login --ssh
bromigos login --ssh --key ~/.ssh/id_ed25519
bromigos login --with-token < token.txt
```

From the `bromigos-core` package.

### bromigos logout

Sign out of your Bromigos account on this computer.

```text
bromigos logout [--json]
```

For example:

```text
bromigos logout
```

From the `bromigos-core` package.

### bromigos mail

What the lab's mail keeper did in your mailboxes and what needs you, and your say over what it sends: set each mailbox to drafts only, ask you first, or send by itself under your rules; list the sends waiting for you, and send or keep one.

```text
bromigos mail triage --company NAME [--json] | switch drafts|ask|auto --company NAME [--connection NAME] [--rule follow_ups|known_contacts ...] [--per-day N] [--no-wait] [--json] | sends --company NAME [--json] | send DRAFT --company NAME [--not-now] [--json]
```

For example:

```text
bromigos mail triage --company example-co
bromigos mail switch ask --company example-co
bromigos mail switch auto --company example-co --connection nick --rule follow_ups --per-day 5
bromigos mail switch drafts --company example-co
bromigos mail sends --company example-co
bromigos mail send r-512 --company example-co
bromigos mail send r-512 --company example-co --not-now
```

From the `bromigos-core` package.

### bromigos mascot

STATIC, the mascot: on, quiet (his face but no thought bubbles) or off everywhere.

```text
bromigos mascot [status] | on | quiet | off | set MODE  [--json]
```

For example:

```text
bromigos mascot
bromigos mascot quiet
bromigos mascot off
```

From the `bromigos-core` package.

### bromigos mcp

VECTOR's MCP server (stdio): read and act on flow, runs, tickets, the lead's channel, Needs you, sessions, pages, usage and the shift doctor, as VECTOR's own account.

```text
bromigos mcp
```

For example:

```text
bromigos mcp check
bromigos mcp tools
bromigos mcp install --project ~/work
bromigos mcp serve --seat vector
```

From the `bromigos-core` package.

### bromigos media

Your media library in a terminal: TV, films, music, YouTube, downloads, releases, search and den TV channels; request, monitor, change quality, play, cast or delete.

```text
bromigos media [tv|movies|music|youtube|downloads|upcoming|search|channels] | search|get|status|upcoming|recent|library|language|monitor|profile|refresh|delete|channel|cast …
```

For example:

```text
bromigos media
bromigos media movies
bromigos media get "Cowboy Bebop"
bromigos media status
bromigos media cast targets
```

From the `bromigos-homelab` package.

### bromigos memory

VECTOR's memory and conversation history: what's kept, export it, clear it (recoverably), undo the clear.

```text
bromigos memory [status] | export DIR | clear history|memory|all --yes | undo  [--json]
```

For example:

```text
bromigos memory
bromigos memory export ~/Documents
bromigos memory clear history --yes
bromigos memory undo
```

From the `bromigos-desktop` package.

### bromigos menu

The desktop menu (SUPER+SPACE): launch, install, setup, style, update, toggles, VECTOR, holograms.

```text
bromigos menu [--filter TEXT | --dump | --json]
```

For example:

```text
bromigos menu
bromigos menu --dump
```

From the `bromigos-desktop` package.

### bromigos mute

```text
The desktop's one mute: the theme's sounds and VECTOR's voice together (on, off, toggle, status; SUPER+SHIFT+M)

Usage: bromigos mute [OPTIONS] [VERB]

Arguments:
  [VERB]
          Possible values:
          - on:     Mute the theme's sounds and VECTOR's voice
          - off:    Unmute both
          - toggle: Anything unmuted: mute all; all muted: unmute all (the keys)
          - status: Say what is muted
          
          [default: toggle]

Options:
      --json
          Print the JSON document

  -h, --help
          Print help (see a summary with '-h')
```

### bromigos net

The network: Wi-Fi (on, off, scan, connect, forget), wired, VPNs, through NetworkManager.

```text
bromigos net [status] | wifi on|off | scan | connect SSID [--password-stdin] [--hidden] [--device DEV] | disconnect DEVICE | forget NAME|UUID | up NAME|UUID | down NAME|UUID | autoconnect NAME|UUID on|off | panel on|off  [--json]
```

For example:

```text
bromigos net
bromigos net wifi off
echo 'secret' | bromigos net connect HomeNet --password-stdin
bromigos net up work-vpn
```

From the `bromigos-desktop` package.

### bromigos notifications

Notifications (dunst): do not disturb, a pause that ends by itself, where they appear, how long they stay, each app's rule.

```text
bromigos notifications [status] | dnd on|off|toggle | pause 30m|1h|morning|open|off | position CORNER | offset X Y | timeout low|normal|critical SECONDS | app NAME banner|brief|quiet|off | clear-history | test | reset  [--json]
```

For example:

```text
bromigos notifications pause 1h
bromigos notifications dnd on
bromigos notifications position bottom-right
bromigos notifications timeout normal 12
bromigos notifications app Spotify quiet
```

From the `bromigos-desktop` package.

### bromigos owner steps

Do the jobs in your lab that only its owner can, one by one: each shows what it would change, then asks.

```text
bromigos owner steps NAME
```

For example:

```text
bromigos owner-steps NAME
```

From the `bromigos-homelab` package.

### bromigos panels

The desktop panels: which are on, where they sit, the monitor, the weather's place (your layout.json and weather.toml).

```text
bromigos panels [status] | edit | gallery [--previews DIR] | layouts | layout apply ID [--monitor NAME] [--all-themes] | layout save NAME [--description TEXT] [--monitor NAME] | layout save --replace ID [--description TEXT] [--monitor NAME] | layout undo | tidy [--monitor NAME] | show|hide|add NAME | settings NAME | set NAME KEY VALUE… | unset NAME KEY | inspect SOURCE [--path DIR] [--ref REF] | move NAME X Y | size NAME W H|CLASS | monitor NAME|"" | weather place PLACE | weather coords LAT LON | weather units metric|imperial | weather name TEXT | weather clear | reset  [--json]
```

For example:

```text
bromigos panels
bromigos panels edit
bromigos panels layouts
bromigos panels layout apply homelab
bromigos panels tidy
bromigos panels add weather
bromigos panels weather place "San Diego"
bromigos panels hide connections
```

From the `bromigos-desktop` package.

### bromigos peripheral

```text
Optional peripheral modules: a Razer keyboard's macro keys, its dial as VECTOR's voice dial, lighting that follows VECTOR (list, status, enable, disable, refresh)

Usage: bromigos peripheral [OPTIONS] [COMMAND]

Commands:
  list     Every module: whether its device is here, whether it's on, what it needs
  status   The modules that are on, as the desktop runs them: devices, keys, dial, lighting
  enable   Turn a module on: its packages, group and services, your choice recorded, the keys bound (a verified Hyprland reload) and the dial and lighting started
  disable  Turn a module off (its packages stay installed)
  follow   What a module's lighting follows: VECTOR (his voice and mood) or the theme (its primary, always); written to peripherals.toml, the daemon takes it within 10 s
  refresh  Write the keys again from peripherals.toml and the devices here (after an edit, or another keyboard plugged in); Hyprland reloads only when they changed
  help     Print this message or the help of the given subcommand(s)

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help

Modules: /usr/share/bromigos/peripherals/<id>/ (packaged), ~/.config/bromigos/peripherals/<id>/
(yours: a similar keyboard; docs/peripherals.md). Your choices and key changes:
~/.config/bromigos/peripherals.toml, e.g.

  [razer-keyboard]
  enabled = true
  rgb = "all"          # the lighting: all (every Razer device), device (the keyboard), off
  dial = true
  [razer-keyboard.keys]
  side1 = "bromigos-live timeline"   # "" leaves a key unbound

then `bromigos peripheral refresh`.
```

#### bromigos peripheral list

```text
Every module: whether its device is here, whether it's on, what it needs

Usage: bromigos peripheral list [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos peripheral status

```text
The modules that are on, as the desktop runs them: devices, keys, dial, lighting

Usage: bromigos peripheral status [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos peripheral enable

```text
Turn a module on: its packages, group and services, your choice recorded, the keys bound (a verified Hyprland reload) and the dial and lighting started

Usage: bromigos peripheral enable [OPTIONS] <ID>

Arguments:
  <ID>  

Options:
      --dry-run    Only say what it would do
      --json       Print the JSON document (schema in core/README.md)
      --yes        Answer pacman's questions with their defaults
      --force      Turn it on even when its device isn't connected now
      --no-reload  Don't reload Hyprland (it takes the keys at its next reload)
      --no-system  Don't install, join groups or start services (record the choice, write the keys)
  -h, --help       Print help
```

#### bromigos peripheral disable

```text
Turn a module off (its packages stay installed)

Usage: bromigos peripheral disable [OPTIONS] <ID>

Arguments:
  <ID>  

Options:
      --json       Print the JSON document (schema in core/README.md)
      --no-reload  Don't reload Hyprland
      --no-system  Leave the daemon alone
  -h, --help       Print help
```

#### bromigos peripheral follow

```text
What a module's lighting follows: VECTOR (his voice and mood) or the theme (its primary, always); written to peripherals.toml, the daemon takes it within 10 s

Usage: bromigos peripheral follow [OPTIONS] <ID> <FOLLOW>

Arguments:
  <ID>      
  <FOLLOW>  [possible values: vector, theme]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos peripheral refresh

```text
Write the keys again from peripherals.toml and the devices here (after an edit, or another keyboard plugged in); Hyprland reloads only when they changed

Usage: bromigos peripheral refresh [OPTIONS]

Options:
      --json       Print the JSON document (schema in core/README.md)
      --no-reload  Don't reload Hyprland
  -h, --help       Print help
```

### bromigos power

Power: the power profile, batteries, what closing the lid does, suspend.

```text
bromigos power [status] | profile NAME | lid ACTION [--on-power ACTION] [--docked ACTION] [--print] | suspend  [--json]
```

For example:

```text
bromigos power
bromigos power profile power-saver
bromigos power lid lock --on-power ignore
```

From the `bromigos-desktop` package.

### bromigos power menu

Choose and confirm a power action with the keyboard.

```text
bromigos power menu [--preview]
```

For example:

```text
bromigos power menu
bromigos power menu --preview
```

From the `bromigos-core` package.

### bromigos private

The private overlay: encrypted values in your dotfiles, decrypted at login.

```text
bromigos private decrypt|edit|status|seed-profile
```

From the `bromigos-core` package.

### bromigos profile

```text
Who you are and what VECTOR calls you (show, set, address, alias)

Usage: bromigos profile [OPTIONS] [COMMAND]

Commands:
  show     Show the profile (the default)
  set      Set name, full_name or pronouns ("" clears it)
  address  Forms of address, most preferred first: add, remove, or set the whole list
  alias    Other names you go by: add or remove
  help     Print this message or the help of the given subcommand(s)

Options:
      --json  Print the JSON document (after any change; schema in core/README.md)
  -h, --help  Print help
```

#### bromigos profile show

```text
Show the profile (the default)

Usage: bromigos profile show [OPTIONS]

Options:
      --json  Print the JSON document (after any change; schema in core/README.md)
  -h, --help  Print help
```

#### bromigos profile set

```text
Set name, full_name or pronouns ("" clears it)

Usage: bromigos profile set [OPTIONS] <FIELD> <VALUE>

Arguments:
  <FIELD>  [possible values: name, full_name, pronouns]
  <VALUE>  

Options:
      --json  Print the JSON document (after any change; schema in core/README.md)
  -h, --help  Print help
```

#### bromigos profile address

```text
Forms of address, most preferred first: add, remove, or set the whole list

Usage: bromigos profile address [OPTIONS] <VERB> [VALUE]...

Arguments:
  <VERB>      [possible values: add, remove, set]
  [VALUE]...  

Options:
      --json  Print the JSON document (after any change; schema in core/README.md)
  -h, --help  Print help
```

#### bromigos profile alias

```text
Other names you go by: add or remove

Usage: bromigos profile alias [OPTIONS] <VERB> <VALUE>...

Arguments:
  <VERB>      [possible values: add, remove]
  <VALUE>...  

Options:
      --json  Print the JSON document (after any change; schema in core/README.md)
  -h, --help  Print help
```

### bromigos qr

Themed QR codes: a world's colours, its emblem, an art mode for BRODEC; checked by decoding.

```text
bromigos qr show TEXT | png TEXT FILE | gallery DIR  [--style camera|brodec|art] [--world NAME]
```

For example:

```text
bromigos qr show https://bromigos.org
bromigos qr png https://bromigos.org code.png --style brodec
```

From the `bromigos-core` package.

### bromigos rec

Start/stop a screen recording to ~/Videos/recordings.

```text
bromigos rec [region|screen]
```

From the `bromigos-desktop` package.

### bromigos remove extension

Remove an installed extension: its links and its checkout (bromigos ext remove).

```text
bromigos remove extension NAME
```

For example:

```text
bromigos remove extension hello-deck
bromigos ext list
```

From the `bromigos-core` package.

### bromigos restart

```text
Restart what runs stale (its package is newer than the process), or the pieces named

Usage: bromigos restart [OPTIONS] [PIECES]...

Arguments:
  [PIECES]...  live, widgets, waybar, dunst, vector, hyprland (its config), osd, idle (hypridle), or a user unit a package's restart.d drop-in declares; none: whatever is stale. A named live, widgets, waybar or dunst that isn't running is started

Options:
      --check  Only say what would restart
      --json   Print the JSON document (schema in core/README.md)
  -h, --help   Print help
```

### bromigos rollback

```text
Rolling updates back: `status` (how this machine snapshots updates, what can be undone), `setup` (snapper's root configuration, snap-pac, grub-btrfs with its overlay hook or limine-snapper-sync, where / is btrfs), `allow` (wheel may list root's snapshots, so updates are recorded). Undoing one is `bromigos update --rollback`

Usage: bromigos rollback [OPTIONS] [ACTION]

Arguments:
  [ACTION]  status (default), setup or allow

Options:
      --dry-run  setup, allow: only say what it would run
      --yes      setup: pacman doesn't ask (unattended installs)
      --json     Print the JSON document (schema in core/README.md)
  -h, --help     Print help
```

### bromigos scene

The live layer's settings beyond the animation switches: the world, the screensaver's content, the sounds' volume, the codec's calls and den TV playback.

```text
bromigos scene [get [KEY…]] | set KEY VALUE | reset [KEY…] | keys  [--json]
```

For example:

```text
bromigos scene
bromigos scene set sounds.volume 0.2
bromigos scene set world.enabled off
```

From the `bromigos-desktop` package.

### bromigos secrets

Refresh the desktop's secret files from Vault (never prints values).

```text
bromigos secrets sync [--quiet]|status
```

From the `bromigos-core` package.

### bromigos secureboot

```text
Secure Boot (docs/secureboot.md): `status` (where it stands), `setup` (this computer's own key, GRUB and the kernels signed with it, shim first in the boot order, and the key's enrollment asked for at the next start, approved there with a code), `resign` (everything signed again: the pacman hooks do it after updates), `remove` (back as before setup). Needs the bromigos-secureboot package

Usage: bromigos secureboot [OPTIONS] [ACTION]

Arguments:
  [ACTION]  status (default), setup, resign or remove

Options:
      --dry-run      setup, resign, remove: only say what it would do
      --code <CODE>  setup: the 4 to 8 digits that approve the key at the next start (default: four made up, and shown)
      --json         status: print the JSON document
  -h, --help         Print help
```

### bromigos server

bromigOS Server: its status (SSH, firewall, updates and their health, roles, backups, disks, the lab's cluster), its roles, backups and safe automatic updates.

```text
bromigos server status [--json] | update [--now] | health | firewall [status|apply|allow NAME|deny NAME] | roles [--json] | role add|remove ROLE | backup [status|run|check|test|key] | ups [status|detect] | app-data [status|move [--dry-run]|remove-old] | board code|sessions [--end ID] | secrets … | setup
```

For example:

```text
bromigos server
bromigos server status --json
bromigos server roles
sudo bromigos server role add storage
sudo bromigos server update --now
sudo bromigos server firewall allow lab-cluster
sudo bromigos server board code
```

From the `bromigos-server` package.

### bromigos session

```text
The live Hyprland session (prints KEY=value; import, exec or adopt it; hold and release its config reloads around a package transaction)

Usage: bromigos session [OPTIONS] [COMMAND]

Commands:
  shell-env  Print missing or stale local shell display settings; leave SSH and working displays alone
  import     Also push WAYLAND_DISPLAY and HYPRLAND_INSTANCE_SIGNATURE to systemd --user and D-Bus
  exec       Import, then exec CMD with the session's values
  adopt      At login: import, and stop VECTOR's daemon if it belongs to another session
  doctor     Whether the X11 session would serve this computer better than Wayland, and why (docs/x11.md): NVIDIA's driver, a VM without 3D graphics, Hyprland's crash reports
  fix        Make the X11 session the one the login screen starts (--wayland: Hyprland again); asks for the password (sudo at a terminal, pkexec from Settings)
  hold       Hold Hyprland's config reloads: auto-reload off in every running Hyprland (as root, every user's), what it was remembered. pacman runs it before a transaction that changes the desktop's default config (docs/update.md)
  release    Let go of a hold: each held Hyprland's config verified (Hyprland --verify-config), reloaded once when it verifies, auto-reload back as it was. pacman runs it after the transaction
  help       Print this message or the help of the given subcommand(s)

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos session shell-env

```text
Print missing or stale local shell display settings; leave SSH and working displays alone

Usage: bromigos session shell-env [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos session import

```text
Also push WAYLAND_DISPLAY and HYPRLAND_INSTANCE_SIGNATURE to systemd --user and D-Bus

Usage: bromigos session import [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos session exec

```text
Import, then exec CMD with the session's values

Usage: bromigos session exec [OPTIONS] <CMD>...

Arguments:
  <CMD>...  

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos session adopt

```text
At login: import, and stop VECTOR's daemon if it belongs to another session

Usage: bromigos session adopt [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos session doctor

```text
Whether the X11 session would serve this computer better than Wayland, and why (docs/x11.md): NVIDIA's driver, a VM without 3D graphics, Hyprland's crash reports

Usage: bromigos session doctor [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos session fix

```text
Make the X11 session the one the login screen starts (--wayland: Hyprland again); asks for the password (sudo at a terminal, pkexec from Settings)

Usage: bromigos session fix [OPTIONS]

Options:
      --json     Print the JSON document (schema in core/README.md)
      --wayland  Back to the Wayland session (Hyprland)
      --yes      Even when the doctor finds no reason
  -h, --help     Print help
```

#### bromigos session hold

```text
Hold Hyprland's config reloads: auto-reload off in every running Hyprland (as root, every user's), what it was remembered. pacman runs it before a transaction that changes the desktop's default config (docs/update.md)

Usage: bromigos session hold [OPTIONS]

Options:
      --json    Print the JSON document (schema in core/README.md)
      --pacman  As pacman's hook: quiet when no Hyprland runs, and a watcher releases what is still held if pacman exits without running the release hook
  -h, --help    Print help
```

#### bromigos session release

```text
Let go of a hold: each held Hyprland's config verified (Hyprland --verify-config), reloaded once when it verifies, auto-reload back as it was. pacman runs it after the transaction

Usage: bromigos session release [OPTIONS]

Options:
      --json    Print the JSON document (schema in core/README.md)
      --pacman  As pacman's hook: every running Hyprland gets the verified reload, held or not; quiet when none runs
  -h, --help    Print help
```

### bromigos settings

Settings: displays, sound, network, power, input, the desktop, VECTOR, updates, your account (SUPER+,).

```text
bromigos settings [PAGE[#SETTING]] | --list [--json] | --search WORDS [--json] | --render OUT.png [--page PAGE] [--size WxH] [--search WORDS] [--advanced] | --audit [--page PAGE]
```

For example:

```text
bromigos settings
bromigos settings sound
bromigos settings --search wifi
bromigos settings --list
```

From the `bromigos-desktop` package.

### bromigos setup

```text
The first-run questions (monitors, the AUR, hardware, accessibility, theme, VECTOR's brain and voice, homelab, where AI runs, the creation tools, peripheral modules); run again any time, or one section: `bromigos setup voice`. `bromigos setup homelab` detects your homelab's services (bromigos-homelab; --hosts, --url, --yes, --print)

Usage: bromigos setup [OPTIONS] [SECTION]

Arguments:
  [SECTION]  One section: monitors, aur, hardware, accessibility, theme, vector, voice, homelab, targets, create, peripherals (none: all)

Options:
      --answers <FILE>                 The answers from a file (TOML; docs/install.md) instead of asking
      --monitors <MONITORS>            Unattended answers: monitors auto|skip
      --aur <AUR>                      Unattended answers: the AUR (an AUR helper, AUR packages in bromigos update; bromigos aur) on|off
      --hardware <HARDWARE>            Unattended answers: the hardware (drivers, power profiles; bromigos hw setup) auto|skip
      --primary <PRIMARY>              Unattended answers: the primary output (the live background and the panels go on it)
      --order <ORDER>                  Unattended answers: outputs left to right, comma-separated (e.g. DP-2,DP-1)
      --scale <OUTPUT=SCALE>           Unattended answers: an output's scale, OUTPUT=SCALE (repeat for more)
      --refresh <OUTPUT=HZ>            Unattended answers: an output's refresh rate, OUTPUT=HZ (repeat for more)
      --targets <TARGETS>              Unattended answers: where AI runs, the targets in order, comma-separated (e.g. homelab,local; the cloud costs money: leave it out to never use it)
      --cloud-for <SERVICE>            Unattended answers: a service that may also use the cloud, last (e.g. video.loop; repeat for more)
      --create <CAPABILITY=PROVIDERS>  Unattended answers: a capability's providers in order, CAPABILITY=P1,P2 (e.g. image.generate=comfyui:local,nolgia; none: off), or `none` for every capability
      --nolgia-token-file <FILE>       Unattended answers: sign in to nolgia with the personal access token in FILE (stored 0600 for bromigos art, never printed)
      --motion <LEVEL>                 Unattended answers: how much the desktop moves: full, reduced or still (bromigos accessibility)
      --contrast <LEVEL>               Unattended answers: the colours' contrast: normal or high
      --effects <LEVEL>                Unattended answers: the Lite look: lite or full
      --theme <THEME>                  Unattended answers: the theme
      --den <DEN>                      Unattended answers: the Wick's den variant
      --vector <VECTOR>                Unattended answers: VECTOR's brain: llamacpp, ollama, openai or none
      --base-url <BASE_URL>            Unattended answers: the OpenAI-compatible server's base URL
      --api-key-file <API_KEY_FILE>    Unattended answers: a file holding its API key
      --model <MODEL>                  Unattended answers: the model
      --voice <VOICE>                  Unattended answers: VECTOR's voice: gpu, cpu or off
      --homelab <HOMELAB>              Unattended answers: a homelab.toml to use
      --peripheral <MODULE>            Unattended answers: turn a peripheral module on (e.g. razer-keyboard; repeat for more; bromigos peripheral list)
      --replace                        Replace an existing homelab.toml
      --json                           Print the JSON document (schema in core/README.md)
  -h, --help                           Print help
```

### bromigos setup config

Open one of your config files in the editor (Hyprland reloads safely after).

```text
bromigos setup config [NAME]
```

For example:

```text
bromigos setup config
bromigos setup config hyprland
```

From the `bromigos-desktop` package.

### bromigos setup homelab

Find the homelab's services and write ~/.config/bromigos/homelab.toml (re-runnable).

```text
bromigos setup homelab [--find [--ssh-config]] [--hosts H,H] [--url URL …] [--yes] [--print] [--json] …
```

For example:

```text
bromigos setup homelab
bromigos setup homelab --find
bromigos setup homelab --hosts nas,gpu-box
bromigos setup homelab --find --print
```

From the `bromigos-homelab` package.

### bromigos setup input

Keyboard layout, key repeat, the mouse and the touchpad, written to your hyprland.lua (a marked block).

```text
bromigos setup input [--set KEY VALUE …] [--unset KEY …] [--reset] [--show] [--layouts] [--json]
```

For example:

```text
bromigos setup input
bromigos setup input --set kb_layout us --set repeat_rate 50
bromigos setup input --json
```

From the `bromigos-desktop` package.

### bromigos setup keybindings

Every keybind, described, in a menu that runs the chosen one; EDIT opens yours (safe reload after).

```text
bromigos setup keybindings [--list|--edit]
```

For example:

```text
bromigos setup keybindings
bromigos setup keybindings --list
```

From the `bromigos-desktop` package.

### bromigos shell

Choose, configure, preview and diagnose the shell prompt.

```text
bromigos shell [status] | prompt mehshell|starship|none [--json] | doctor [--json] [--timings] | preview [--width N] [--style STYLE] | configure KEY VALUE
```

For example:

```text
bromigos shell prompt mehshell
bromigos shell doctor
bromigos shell preview --width 40
bromigos shell configure brand bromigos
```

From the `bromigos-desktop` package.

### bromigos shift

The shift on the desktop: the bar item's reading and Peek, each opening BRODEC at the same route (its Command Center, calendar, crew or one session).

```text
bromigos shift [open [ROUTE | command | calendar[/day|/month] | crew | --ref REF]] | peek [pin|close] | bar | status [--json] | doctor [--company NAME] [--run [--no-wait]] [--events N] [--json] | notify [--json] | notify set COMPANY [--quiet FROM-TO|off] [--completions notify|digest|off] [--digest-at HH:MM] [--requests-in-quiet on|off] [--outside KINDS|all|off] [--outside-every now|hourly|digest] [--must-see money|stuck|alert on|off] | render peek OUT.png --demo FILE
```

For example:

```text
bromigos shift
bromigos shift open calendar
bromigos shift open crew
bromigos shift open /c/example-co/s/GS-226
bromigos shift open /c/example-co/s/GS-231/request/Q-41
bromigos shift open --ref example-co/app#211
bromigos shift peek
bromigos shift status --json
bromigos shift doctor
bromigos shift doctor --run --company example-co
bromigos shift notify set example-co --quiet 22:00-07:00 --completions digest
bromigos shift notify set example-co --outside reserved,lead_decided --outside-every now
```

From the `bromigos-desktop` package.

### bromigos shot

Screenshot to ~/Pictures/screenshots and the clipboard.

```text
bromigos shot [region|screen]
```

From the `bromigos-desktop` package.

### bromigos sound

Sound: the output and input device, their volumes, each app's volume, the theme's sounds and the desktop's mute.

```text
bromigos sound [status] | output|input DEVICE | volume output|input|DEVICE PERCENT | mute output|input on|off|toggle | app-volume ID PERCENT | app-mute ID on|off | app-output ID DEVICE | port output|input DEVICE PORT | all-mute on|off|toggle | sounds on|off | sounds-volume PERCENT | test [DEVICE] | popup [pin|hover X|leave|close]  [--json]
```

For example:

```text
bromigos sound
bromigos sound volume output 40
bromigos sound output alsa_output.usb-headset
bromigos sound app-volume 79 50
```

From the `bromigos-desktop` package.

### bromigos splash

Configure graphical shutdown and restart on GRUB systems.

```text
bromigos splash status [--json] | on | off
```

For example:

```text
bromigos splash status
sudo bromigos splash on
sudo bromigos splash off
```

From the `bromigos-core` package.

### bromigos startup

What starts at login: bromigOS's own, yours (a marked block in your hyprland.lua), and the floating windows put back where they were.

```text
bromigos startup [status] | add COMMAND… [--name NAME] | add --app APP | remove N|COMMAND | windows remember|forget-class CLASS | windows all on|off | windows clear [CLASS…] | windows restart | reset  [--json]
```

For example:

```text
bromigos startup
bromigos startup add --app org.keepassxc.KeePassXC.desktop
bromigos startup add syncthing --name Syncthing
bromigos startup windows remember pavucontrol
```

From the `bromigos-desktop` package.

### bromigos status

```text
The live layer, VECTOR, the session and the animations

Usage: bromigos status [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

### bromigos storage

Inspect drives and their health, migrate data and clean selected caches, originals or snapshots.

```text
bromigos storage status [--json] | health [DRIVE] [--all] [--json] | plan --device DEVICE --mount PATH [--roles LIST] [--json] | apply PLAN | migrate plan|run|resume|verify|status … | switch PLAN --writers-stopped | cleanup [--preview] [--json] | cleanup plan [--cache NAME] [--keep-versions N] [--migration PLAN] [--snapshot PATH] [--json] | cleanup apply PLAN [--yes] | cleanup status PLAN [--json]
```

For example:

```text
bromigos storage status
bromigos storage health
bromigos storage cleanup --preview
bromigos storage migrate plan --source /path/to/data --destination /mnt/Work/data --keep-path /path/to/data
```

From the `bromigos-core` package.

### bromigos target

```text
Where AI work runs: homelab, local or cloud, per service (art, VECTOR's voice and brain); show it, probe it, switch it (`bromigos target local`)

Usage: bromigos target [OPTIONS] [WORDS]...

Arguments:
  [WORDS]...  show, check, probe [SERVICE…], homelab, local, cloud, order T…, reset, resolve SERVICE

Options:
      --only <SERVICE>  Only these services (repeat), for homelab|local|cloud, order and reset
      --exclusive       With homelab|local|cloud: that target alone, no fallback
      --json            Print the JSON document
  -h, --help            Print help

Words:
  (none), show          each service, what it would use now, and whether that answers
  check                 every target of every service, probed
  probe [SERVICE…]      the same for these services (a ComfyUI: its workflow's models, its VRAM)
  homelab|local|cloud   put that target first (the cloud is never added by another one)
  order T [T…]          the exact order, e.g. `order homelab local`
  reset                 services follow the global order again
  resolve SERVICE       what SERVICE tries, in order (JSON; for VECTOR; no probing)

Services: image.generate image.edit image.cutout image.upscale video.loop video.upscale
model3d.generate voice.tts voice.stt llm. Your file: ~/.config/bromigos/targets.toml (docs/targets.md).
```

### bromigos theme

```text
The look: list the themes, show the current one, set one (renders every app's colours)

Usage: bromigos theme [OPTIONS] [COMMAND]

Commands:
  list     Every theme, first-party and the user's (the default verb)
  current  The theme in force (the default, wick, when none was set)
  set      Render NAME (default: the current theme) into ~/.local/state/bromigos/theme/current and tell the running apps
  install  Install a theme from a git URL, a folder or the catalog: `bromigos ext install` (a git checkout that `bromigos ext update` updates)
  remove   Remove a theme: an extension's (`bromigos ext remove`) or one of yours (never a first-party one, never the one in force)
  lite     The Lite look of every theme, for older or slower machines: the same colours and fonts, held still, with no blur, shadows or rounded corners (`on`, `off`; no word: say which). The same switch as `bromigos accessibility effects lite|full`
  new      A new theme to make your own, as an extension in ./NAME: from the starter, or a copy of an installed theme (--from)
  help     Print this message or the help of the given subcommand(s)

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos theme list

```text
Every theme, first-party and the user's (the default verb)

Usage: bromigos theme list [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos theme current

```text
The theme in force (the default, wick, when none was set)

Usage: bromigos theme current [OPTIONS]

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos theme set

```text
Render NAME (default: the current theme) into ~/.local/state/bromigos/theme/current and tell the running apps

Usage: bromigos theme set [OPTIONS] [NAME]

Arguments:
  [NAME]  

Options:
      --json       Print the JSON document (schema in core/README.md)
      --no-reload  Don't signal waybar, kitty, Hyprland or dunst
  -h, --help       Print help
```

#### bromigos theme install

```text
Install a theme from a git URL, a folder or the catalog: `bromigos ext install` (a git checkout that `bromigos ext update` updates)

Usage: bromigos theme install [OPTIONS] <SOURCE>

Arguments:
  <SOURCE>  

Options:
      --json         Print the JSON document (schema in core/README.md)
      --name <NAME>  A theme repository without a manifest: the name to install it as
      --force        A theme of yours with the same name: move it aside and install this one
  -h, --help         Print help
```

#### bromigos theme remove

```text
Remove a theme: an extension's (`bromigos ext remove`) or one of yours (never a first-party one, never the one in force)

Usage: bromigos theme remove [OPTIONS] <NAME>

Arguments:
  <NAME>  

Options:
      --json  Print the JSON document (schema in core/README.md)
  -h, --help  Print help
```

#### bromigos theme lite

```text
The Lite look of every theme, for older or slower machines: the same colours and fonts, held still, with no blur, shadows or rounded corners (`on`, `off`; no word: say which). The same switch as `bromigos accessibility effects lite|full`

Usage: bromigos theme lite [OPTIONS] [STATE]

Arguments:
  [STATE]  [possible values: on, off]

Options:
      --json       Print the JSON document (schema in core/README.md)
      --no-reload  Write the setting and render the theme, but tell no running app
  -h, --help       Print help
```

#### bromigos theme new

```text
A new theme to make your own, as an extension in ./NAME: from the starter, or a copy of an installed theme (--from)

Usage: bromigos theme new [OPTIONS] <NAME>

Arguments:
  <NAME>  

Options:
      --from <FROM>  The theme to start from (bromigos theme list)
      --json         Print the JSON document (schema in core/README.md)
      --dir <DIR>    Where (default ./NAME)
  -h, --help         Print help
```

### bromigos theme previews

Draw the theme switcher's previews: each theme as a miniature screenshot of the desktop wearing it.

```text
bromigos theme previews [NAME…] [--force] [--list] [--json] [--quiet] | [NAME | --dir DIR [--name NAME]] [--size WxH] [--panels LIST | --scene FILE] --out FILE
```

For example:

```text
bromigos theme previews
bromigos theme previews mire --force
bromigos theme previews --list
bromigos theme previews wick --size 2560x1440 --panels system,network,weather,lab --out wick.png
```

From the `bromigos-desktop` package.

### bromigos theme switcher

Customize: themes from previews of the desktop wearing them, and the widget gallery (SUPER+CTRL+SHIFT+SPACE).

```text
bromigos theme switcher [--tab themes|widgets] [--save-layout] [--list [--json]] [--render [NAME…]] [--screenshot OUT.png --size WxH [--tab TAB] [--select NAME] [--filter TEXT]]
```

For example:

```text
bromigos theme switcher
bromigos theme switcher --list
bromigos theme previews
```

From the `bromigos-desktop` package.

### bromigos traces

The lab's trace store: open it and put its admin password on your clipboard.

```text
bromigos traces sign-in [--namespace NS] [--no-open] [--clear-after SECONDS]
```

For example:

```text
bromigos traces sign-in
```

From the `bromigos-core` package.

### bromigos tv guide



```text
bromigos tv guide
```

From the `bromigos-desktop` package.

### bromigos update

```text
Update everything: packages (sudo pacman -Syu, then AUR packages with paru), then migrations, the theme, and restarts of whatever runs older code than is installed

Usage: bromigos update [OPTIONS]

Options:
      --check             Only say what it would do: upgrades waiting, migrations pending, restarts needed, how updates are snapshotted, the updates that can be rolled back
      --no-packages       Skip the package step (migrations, the theme and restarts only)
      --rollback [<PRE>]  Undo an update: every file / had before it comes back (snapper undochange on the pre/post pair around it), after a summary and a question. PRE picks an older one. In a snapshot started from the boot menu: that snapshot becomes the root
      --yes               Don't ask: pacman takes its defaults, the AUR step builds without paru's review of each recipe (docs/aur.md), and a rollback goes ahead without a question
      --no-aur            Leave AUR packages alone this time (`bromigos aur off`: every time)
      --downgrade         Allow downgrades (pacman -Syuu): after a move to an older channel
      --channel <NAME>    Follow this channel from now on (stable, rc, edge, dev), then update
      --json              Print the JSON document (schema in core/README.md)
  -h, --help              Print help
```

### bromigos vector

```text
VECTOR (any bromigos-holo command: off, on, vector, ask, status, mute, …; and connect, disconnect: let him act as you in your companies, bromigos-delegation)

Usage: bromigos vector [ARGS]...

Arguments:
  [ARGS]...
```

### bromigos wallpaper

```text
The den wallpaper (any bromigos-wallpaper command)

Usage: bromigos wallpaper [ARGS]...

Arguments:
  [ARGS]...
```

```text
bromigos wallpaper den|empty|masked|v1|next|previous|list [--json]|apply|outputs|status
```

From the `bromigos-desktop` package.

### bromigos webapp

Web apps: a site as its own frameless window, in the launcher, with a hotkey.

```text
bromigos webapp add NAME URL [--icon FILE|URL] [--hotkey "SUPER + SHIFT + X"] | add --from-catalog NAME | remove NAME | list | launch NAME | catalog
```

For example:

```text
bromigos webapp add gmail https://mail.google.com --hotkey "SUPER + SHIFT + G"
bromigos webapp list
```

From the `bromigos-desktop` package.

### bromigos welcome

The welcome tour after an install: Wi-Fi, your screens, a world, VECTOR and his voice, your homelab, the keys; every step skippable.

```text
bromigos welcome [--if-pending] [--step STEP] [--health] [--render DIR]
```

For example:

```text
bromigos welcome
bromigos welcome --step world
bromigos welcome --health
```

From the `bromigos-desktop` package.

### bromigos welcome console

The welcome tour in the terminal (bromigOS Server's first sign-in): the network, SSH, joining your lab, and what's here.

```text
bromigos welcome console [--if-pending] [--step STEP] [--render DIR [--size WxH]]
```

For example:

```text
bromigos welcome-console
```

From the `bromigos-core` package.

### bromigos whats-new

```text
What's new in this release of bromigOS: the release notes installed with it (they read offline; the manual's "What's new" page)

Usage: bromigos whats-new [OPTIONS] [RELEASE]

Arguments:
  [RELEASE]  A release's notes (e.g. 0.1.2); the newest by default

Options:
      --all   Every release's notes, newest first
  -h, --help  Print help
```

### bromigos whoami

Show who's signed in to a Bromigos account here, and how.

```text
bromigos whoami [--json]
```

For example:

```text
bromigos whoami
```

From the `bromigos-core` package.

### bromigos widgets

The desktop panels: run them (login does), show or hide one or all, edit mode, type in the notes.

```text
bromigos widgets [toggle NAME|all | show NAME|all | add NAME | edit [on|done|cancel] | notes | reload | gallery [--previews DIR]]
```

From the `bromigos-widgets` package.

### bromigos windows

Remember floating windows' positions per workspace and app, and put them back.

```text
bromigos windows [run | list | clear [CLASS…] | forget WORKSPACE CLASS]
```

For example:

```text
bromigos windows list
bromigos windows clear pavucontrol
bromigos windows clear
```

From the `bromigos-desktop` package.

### bromigos wol

Keep Wake-on-LAN on for wired network cards.

```text
bromigos wol status [--json] | apply [--quiet] [CARD...]
```

For example:

```text
bromigos wol status
sudo bromigos wol apply
```

From the `bromigos-core` package.

<!-- /generated:commands -->

## Your own commands

Any program named `bromigos-<group>-<name>` on your `PATH` becomes a `bromigos` command:
`bromigos <group> <name>`. It shows up in `bromigos commands` and in the menu's COMMANDS
group.

1. Make a file in a folder on your `PATH`, such as
   `~/.local/bin/bromigos-toggle-nightlight`.
2. Describe it in a comment block at the top:

   ```sh
   #!/bin/sh
   # bromigos:summary=Toggle the night light
   # bromigos:args=[on|off]
   # bromigos:examples=bromigos toggle nightlight on
   ```

3. Make it executable with `chmod +x`, and run it as `bromigos toggle nightlight`.

To share a command, make it an [extension](extensions.md#make-your-own).
