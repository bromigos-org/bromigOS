# What's new

This page lists what each release of bromigOS brings, newest first. Each release says
what's new, what works better, what's fixed, and anything to know before you update.

To read the newest release's notes on your computer, run:

```bash
bromigos whats-new
```

The notes come with bromigOS, so this works offline. `bromigos whats-new --all` shows
every release. After an update that brings a new release, `bromigos update` tells you so
on its last line.

A release candidate, with a version such as `0.1.2-rc1`, comes to the `rc` channel first.
When it's ready, the same build becomes the stable release, and its notes stay as they
are. To change the channel you follow, see [Channels](update-and-rollback.md#channels).

Developers can read every change in the repository's `CHANGELOG.md`.






**Still planned.** The first provisioning implementation has merged. Its AI, media and
game installers, NAS share discovery and public DNS setup are not built yet. See the
[provisioning limits](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab-provision.md).

<!-- releases: tools/release/release.py adds each release below this line, newest first -->

## 0.1.10
<!-- release: 0.1.10-rc3 -->

*28 December 2026 · Release candidate 0.1.10-rc3, on the rc channel. When it's ready, this same build becomes the stable release.*

This release candidate brings VECTOR into the login session, makes coding-agent and builder work easier to start and continue, and fixes several update, notice, and lab board problems.

### Before you update

- If you have the old script checker or document converter, the update replaces them with smaller builds and removes the large language packages they needed; the commands keep working for apps that use them.
- Old bromigOS notice banners are closed and their separate sender stops during the update.
- VECTOR starts at login by default. Turn this off in Settings › Startup if you do not want it.
- During `bromigos update`, VECTOR and, if installed, the builder host may restart. If a builder is working, the update waits and tells you.
- If you previously ran `bromigos ghost setup coordinator`, the update adds a read-only tool to its saved setup; you do not need to run it again.

### New

- VECTOR starts at login and runs as a background service, coming back after a crash. Settings › Startup shows it and can turn it off.
- The coding agent can be started from the app launcher, the desktop menu, Super+Enter, or `bromigos code` in the current project. After `bromigos ghost setup coordinator`, sessions can be continued on another computer, and `ghost --sandbox` can run a session in a box with keys kept outside.
- `bromigos fleet setup` guides the fleet steps in the terminal, can resume, and works over SSH.
- `bromigos connect site` signs the agents' account into a website from a fresh browser profile; `--check` and `--remove` manage it.
- `bromigos builders install` lets VECTOR start, steer, stop, and queue builders; each builder runs in its own isolated area.
- `bromigos lead` keeps the Lead's coding session running and lets scripts leave messages in it. `bromigos ghosts answer --recommended` confirms settled questions at once, and `bromigos ghosts yes` lists, gives, or takes back standing approvals.
- `bromigos lab recovery-key` makes the key for encrypted lab backups in one step. `bromigos lab gateway-keys` rotates gateway keys, and `bromigos lab rollback` helps bring lab apps back when the source is down.
- The shift opens in the main app, and bromigOS no longer sends its own notice banners. Settings can also pause all notifications for a while or turn an app off.

### Improved

- `bromigos connect gcloud --company NAME` needs no other options, can create missing alert rules, and opens the pull request after a yes.
- Ticket lists say how old they are, and `bromigos ghosts tracker` says when a list is stale; one ticket can be read whole.
- The Lab board's Flow view shows the merge queue line, with each repository's track, agent faces, verdicts, and timing.
- The coding agent's tools are added automatically to other coding sessions, so they can work together.
- The TV viewer opens in a window or full screen as last used; F, double-click, or the corners button switches, and Escape leaves full screen first.

### Fixed

- `bromigos update` no longer fails when restarting VECTOR; it stops him cleanly and gives more time before forcing a stop.
- The Lab board no longer stays at never read after a power cut or data-source outage; it keeps retrying and says how old its data is.
- The TV player no longer goes black or closes on some graphics drivers; if it ends unexpectedly, it tries once more in safe mode.
- The builder host no longer shows as failed after a normal stop, and `bromigos update` restarts it while keeping running builders.
- `bromigos connect token` no longer waits past its limit; it says when a value is stored but not yet in use.

### VECTOR

VECTOR now starts automatically at login, can show sessions and tickets, and handles memory corrections and drafts more carefully.

#### New

- VECTOR starts automatically when you log in and comes back after a crash. Use `bromigos-holo status` to see whether it is running.
- You can ask VECTOR to show a session on your screen. It opens the session without changing anything.
- A nightly view shows memory notes that were corrected in the last day.
- You can ask VECTOR's desktop console to file tracker items.
- During a call, VECTOR's holo projector shows the ticket being discussed, with its status and related link.

#### Improved

- When a memory note is corrected, VECTOR recalls the correction instead of the old note. The original note is kept and linked to the correction.
- VECTOR asks you to confirm paraphrased or multi-part drafts and keeps draft checks within the request you made. Extra draft content is moved to suggestions instead of being filed.
- When many alarms arrive at once, VECTOR gives one explanation. It does not repeat an alarm it has already explained recently.

### Known issues

- Inside `ghost --sandbox`, permission prompts are not a security boundary.

## 0.1.9
<!-- release: 0.1.9 -->

*14 December 2026 · On the stable channel.*

This release brings ghost, the coding agent, to every desktop, a delegation that lets your own VECTOR act as you, one command to take your instructions and skills to other tools and back, and a Flow view of your companies' work. The installer no longer fails when the disk's old partitions were still being read.

### Before you update

- Have your password ready: on an older desktop, `bromigos update` installs the `bromigos` package and ghost with it.
- VECTOR's background services restart after the update, so an open connection to VECTOR's tools may drop.
- VECTOR: if you reach the local tool server directly and a secure gateway is set up, connect through the gateway after the update.

### New

- **ghost, the coding agent**, comes with every desktop and is a choice in the server installer. `bromigos ghost setup` connects it to your company's tickets with nothing to fill in.
- **Your own VECTOR acts as you.** `bromigos vector connect` lets VECTOR act with exactly your own access in each company; `bromigos vector status` and `bromigos vector disconnect` check or end it.
- **`bromigos context export` and `import`** carry your instructions, Agent Skills and company pages as one Agent Plugin, a format other coding tools can install as is, and bring one back. Secrets are masked and a skill that breaks the rules is left out.
- **Flow.** The Lab board (Shift › Flow) and a desktop panel show each company's work as a line from queued to live, with its checks running and stuck work set aside.
- **`bromigos connect github --schedule` and `--merge-queue`** give a company's scheduled jobs and the lab's merge queue their own GitHub App, in two clicks, so they no longer share one hourly allowance.
- **VECTOR's desk:** `bromigos desk sign-in` signs VECTOR's seat in with one command, `bromigos desk sso` sets up sign-in with no password once per company, and `bromigos desk doctor` lists what's healthy and how to fix what isn't.
- **Mail:** `bromigos mail triage` lists what needs you, what was done for you and each mailbox's last pass. `bromigos mail switch`, `sends` and `send` set what may be sent for you per mailbox and send the drafts waiting.
- **`bromigos import claude-export`** brings a Claude Team export into your lab, masked, one conversation at a time.
- **More of the lab in one step:** `bromigos lab router` (the lab's names and certificates on the gateway), `lab keys` (an outside provider's key into the lab's Vault), `lab nas shares`, `lab identity client` and `lab vault apply`.
- **Local models with llama.cpp.** `bromigos setup` picks llama.cpp when it suits your graphics (CPU, Vulkan or CUDA), installs and starts it.
- **The lab's names on a joined computer.** Settings › Network checks that this computer resolves the lab's names, with one Fix.

### Improved

- **This computer's pages look like the account pages.** The pages your browser opens for `bromigos login`, `connect google`, `connect github` and VECTOR's sign-in now have the Bromigos look, load nothing from outside, and say clearly when something failed.
- **`bromigos vector status`** names each part (VECTOR on this computer, then in your companies) and, when a company refuses VECTOR's grant, says that it is VECTOR's grant and not your own sign-in, with the step to reconnect.
- ghost can run several jobs at once across your own computers' models, and finds your recent Claude Code and Codex sessions so you can continue them.
- Ghosts use the new cast everywhere ("Builder · Max"), each with its own portrait on the desktop.
- niri's borders and focus ring take the active theme's colours, and the theme pictures are drawn again.
- `bromigos connect` sign-ins fall back to this computer when the lab's sign-in is slow, and ask each setup question once.

### Fixed

- **Installing from the ISO** no longer fails when the kernel was still reading the disk's old partitions: the installer waits and makes the partitions again.
- The terminal is restored after setup screens, and Ctrl-C ends long waits in `bromigos connect`. Opening a web page from a command no longer prints browser messages.
- `bromigos desk sign-in` never waits silently: a failed or stalled start is said in one line, and running it again carries on.

### VECTOR

This release makes updates restart background services automatically, lets the local tool server work behind a secure gateway, and gives tool clients clearer safety hints.

#### New

- `bromigos update` now restarts VECTOR's background services after an upgrade, so updated tools take effect without a manual restart.
- The local tool server can run behind a secure gateway. When a gateway is known, direct connections are blocked.

#### Improved

- Tool listings now include clearer safety hints, so apps that use VECTOR's tools can tell which actions are read-only, destructive, repeatable, or reach outside VECTOR.

### Known issues

- Some USB writing tools may refuse to write the bromigOS ISO; use another USB writer.

## 0.1.8
<!-- release: 0.1.8 -->

*6 December 2026 · On the stable channel.*

This release adds Fleet setup: create your own company and run coding workers with your own GitHub and model accounts. It also brings more themes, a lighter look for slow machines, an X11 session option, and a fix for erasing disks that held old LVM volumes.

### Before you update

Nothing to do: `bromigos update` takes care of everything.

### New

- Eight new colour themes—Catppuccin Mocha, Nord, Everforest, Rosé Pine, Dracula, Gruvbox, Tokyo Night, and Kanagawa—appear in the theme switcher. New worlds such as Deepvein, Highwind, Cinder, and Lowtown are also available.
- More apps follow the active theme, including WezTerm, starship, fastfetch, lazygit, and yazi when they are installed.
- `bromigos theme lite` turns off animations, blur, shadows, and rounded corners while keeping theme colours. The change applies live, and slow hardware gets an offer in the first run and Settings > Accessibility.
- A bromigOS-styled X11 session is available at the login screen for hardware or apps that need X11. `bromigos session doctor` and `bromigos session fix` can recommend and set it up.
- Fleet setup runs coding workers for your own company, with your own GitHub organisation and model accounts. Choose **Fleet** in the installer's lab choices to open it after the first login, or open **Settings → Lab → Fleet setup**, or use `bromigos fleet` in a terminal or on a server. The installer saves only that choice: it asks for no credentials and starts nothing. See [Fleet setup](fleet.md).
- `bromigos connect token` can test a Slack or Discord webhook and show which notice kinds will be sent. `bromigos shift notify set` chooses your own kinds.
- `bromigos connect github` can set up read-only, events, and pin-bot GitHub Apps in a guided flow.
- `bromigos connect google` can include a mailbox, and `bromigos connect google setup` can create a company's Google sign-in from scratch.
- `bromigos connect gcloud` can set up a company's Google Cloud identity, service accounts, roles, and event routing. `--check` previews changes.
- `bromigos connect claude` can add, rotate, or label Claude subscription tokens. The command also shows the shared pool.
- `bromigos assets` can index and sync a company's art files without deleting anything. `bromigos assets icon` can set or remove the company's icon.
- `bromigos ghosts pages` lists company pages. `bromigos ghosts page` prints one page as plain lines.
- `bromigos lab models` can list, load, and unload local lab models. Loading and unloading does not restart the lab.
- `bromigos company setup` can create or check a company's generated secrets. The command reports what happened for each secret.

### Improved

- The graphical installer now uses rounded cards, pill buttons, and Ghost UI colours. High contrast gives solid edges and keeps the round shapes.
- `bromigos ghosts status` now shows fleet information. The status output no longer says that information is not visible.
- The lab board shows work waiting on VECTOR under With VECTOR. It no longer puts that work under Needs you.

### Fixed

- Erasing a disk that still holds unused LVM volumes from an earlier Linux install no longer fails. The installer releases only volumes on the disk you chose, and refuses if any are mounted or in use.

### VECTOR

This release adds a way to save VECTOR's memory as a new version and return to an earlier one.

#### New

- VECTOR's memory can be consolidated into a new version with `memory consolidate`; `memory use N` returns to an earlier version.

### Known issues

- A fleet needs at least one Claude or GPT account for its writers. Local models can join as extra lanes, but a fleet with local models only is not supported yet.
- Fleet setup needs an x86-64 computer with hardware virtualization turned on.

## 0.1.7
<!-- release: 0.1.7-rc2 -->

*1 December 2026 · Release candidate 0.1.7-rc2, on the rc channel. When it's ready, this same build becomes the stable release.*

This release candidate brings a new Shift view for AI coding agents, a clearer rounded interface, more stable sign-ins, and a new world theme with its own lock screen.

### Before you update

Nothing to do: `bromigos update` takes care of everything.

### New

- The new Shift view shows what your AI coding agents are doing: what needs you, what is working, what is waiting, and what finished. It appears in the bar, a dedicated window, the lab console, and the Lab board after you set it up in Settings › Lab › Shift.
- `bromigos ghosts` gives a command-line view of agent sessions, requests, answers, schedules, calendars, crew, and feedback. Use `bromigos ghosts status` to see what needs attention.
- `bromigos connect` shows which external tools your agents can use and helps connect accounts. The Lab board's Accounts tab lists the same connections.
- The Shift window offers a first-run tour, and a Peek popup from the bar can show the most important session before you open anything.
- You can leave notes in a session's mailbox and see sealed proof of completed work in the Shift window, the lab console, and the Lab board.
- A new glacier world theme is available, with its own lock screen, moving scene, ambient sounds, and a Den TV set. Other world themes can also show a lock-screen overlay when they ask for one.
- The Lab board can sign in with your bromigOS account using a code or QR, and it shows the command that works where the board runs.
- The Lab board's Shift view shows all companies, a Station view of agents at work, and lets an owner answer questions or choose next steps from cards.

### Improved

- Settings, theme cards, popups, the lab console, and the Lab board use a new rounded interface with a clearer reading font and agent faces.
- Terminal and launcher apps follow the active world theme more closely.
- The lab console's status line is quieter, and the Shift tab uses a compact key line for peeking, attaching, steering, answering, and moving between sessions.
- Ticket cards on the Lab board explain work in plain sentences and open a full ticket page with checks, reviews, and history.

### Fixed

- Installing bromigOS Server online no longer fails because it tries to download a package that is only on the install medium.
- A sign-in no longer silently ends when several programs renew it at once; expired sign-ins now say 'Sign in again'.
- Lock screen backgrounds fill the screen without stretching, especially on wide monitors.
- The lab dashboard no longer errors when it closes while updating its job list.

### VECTOR

VECTOR 0.1.7-rc2 is a release candidate that adds shift-aware answers and controls, so you can ask what is running, what needs attention, and whether something was requested.

#### New

- VECTOR can answer questions about running tasks, stuck work, what needs your attention, and what you asked for. You can also control tasks by voice or chat, ask for new work, or ask whether a specific request was made.
- VECTOR sends the same new request only once.
- VECTOR can read requests waiting for you. Requests involving money, security, legal terms, secrets, or acting as you are sent to your phone instead, and VECTOR will not answer them for you.

### Known issues

None known.

## 0.1.6
<!-- release: 0.1.6-rc1 -->

*28 November 2026 · Release candidate 0.1.6-rc1, on the rc channel. When it's ready, this same build becomes the stable release.*

bromigOS 0.1.6-rc1 is a release candidate for people who run their own home lab. It brings the Lab board, Creation studio, and many tools for apps, backups, alerts, and activity.

### Before you update

- The update installs extra packages for new lab tools, so keep the computer connected.

### New

- **The Creation studio.** One choice sets up ComfyUI on your own NVIDIA or AMD card, with the best open models that fit it and bromigOS's workflows: pictures, edits, cutouts, video loops and 3D models, at no cost per picture. Every model file is checked before it's used, and upgrades keep the model they replace for 14 days. Tick it in the Server installer, Add it on the Lab board, or see The Creation studio.
- `bromigos lab power status` can read a rack PDU from your lab's metrics. If your lab already exports its UniFi network to Prometheus with unpoller, set `readings = "metrics"` under `[power]` and it shows every outlet's watts, amps and volts and the total, with no controller key on your computer. See PDU power.
- `bromigos activity` shows what your lab's ComfyUI is making, beside the computer's own jobs: each generation with its workflow, its stage and the queue behind it, and the runs of tools that make assets in several steps. `bromigos activity watch` follows them live, with the picture as it's made in kitty.
- `bromigos lab connectors` lists outside services an agent in your lab could use, and what each one needs: 74 with a server of their own, such as Stripe, Notion and GitHub, and 38 reached with an API key, such as Etsy, Printify and Shopify. See Services your agents could use.
- Hermes Agent and OpenClaw can use services from that catalogue: the ones with a server of their own that need nothing or an API key, such as Context7 and Tavily. Name them with `--connectors` when you set the agent up. A service that can spend money or contact people, such as Stripe or Zapier, is refused until you allow it by name. Hermes Agent asks you before a service's tool changes anything. See Give an agent a service.
- **The Lab board in a container.** A lab that is a Kubernetes cluster can run the Lab board as a workload behind its own ingress: the image `ghcr.io/bromigos-org/bromigos-board`. Activity and the post show the lab's creation jobs there. The pages about one server's drives and apps stay empty for now. A server behind your own reverse proxy can use the same setting, `[board] address`. See the board's notes.
- **The post, on the Lab board's Activity page.** Your lab's jobs are drawn as a small space station at work. A crew member walks to each job that is running and works there: at the server rack for a picture or a clip, at the press for a backup, at the print bench for an app. A ring of light under them fills as the job goes. Every room has its name on a plate, which lights while a job runs there. Press a crew member, a machine or a room to open its job. It shows only what your jobs really say, and the list of jobs is still under it.
- `bromigos activity` and the Lab board say which AI agent asked for a job, when one did: "by agent ledger". A tool names its agent as it starts the job, with `bromigos activity run --agent <name>`. `<name>` is the agent's short name, such as `ledger`. See the activity reference.
- **The Lab board's pages.** Open `https://<server>.local` on your home network to see Home, each machine, Activity, your drives and backups, Supply and Settings. Before you sign in, it shows your household's apps to open. To see the rest, sign in with a one-time code from `sudo bromigos server board code`. See The Lab board.
- **Your coding agents' tasks.** If a fleet of coding agents works through your repositories' issues, a Tasks card in `bromigos lab status`, the dashboard and Settings › Lab shows what needs you and what's being worked on. `bromigos lab tasks` lists every task with its links. The Lab board shows the tasks on Activity, on the post and under "what needs you" on Home. See Tasks from your coding agents.
- `bromigos business` checks a business manifest: one file with a fleet's settings. It renders the files the fleet needs and compares them with what's live. It only reads. See Business manifests.
- **Your server's apps from the command line.** `bromigos lab apps` lists each app with its state, memory and data, and adds, removes, restarts and shows the logs of one. Removing an app keeps its data. See Your apps.
- **Get your files back.** `bromigos lab backups` says in one line whether your server's backups are healthy. `restore` brings files back into a new folder and replaces nothing, and `test` does a test restore. See Get your files back.
- **A Go Bag.** A USB drive that holds a copy of your server's backup, to keep somewhere else. Plug it in and the copy starts by itself; the server says when it's safe to unplug, and reminds you after 30 days without a copy. See A Go Bag.
- `bromigos hw salvage` says what an old PC can do as a home server, before you install or buy anything. It changes nothing. See Check the computer first.
- **Alerts on Discord, or anywhere else.** `bromigos alerts channels add discord` or `add webhook` sends your alerts there too, with their own severities, sources and quiet hours. A webhook's messages are signed. See On Discord, or anywhere else.
- **VECTOR's local voice.** Settings › VECTOR › His voice has a **Local voice** switch, and **Speaking from** says where his voice comes from right now: this computer, the lab or the processor. It's on by itself with an NVIDIA card of 8 GB or more.
- Long jobs started with `bromigos activity run` keep running after the terminal closes and record named steps. `bromigos activity answer`, `cancel`, and `retry` let you respond to a job, stop it when safe, or start a failed one again.
- Each app has a page on the Lab board showing its state, memory, data, backups, and update status. Restart and Remove appear when the server allows them.
- People › Ways in on the Lab board lists signed-in browsers and lets you sign one out.
- `bromigos lab models review` lists model candidates with a recommendation to adopt, watch, or ignore.

### Improved

- **The holograms are remade.** The Lab board draws storage servers, small nodes, routers and battery backups as holograms of their own, and the server rack is rebuilt. The installers' turning rack is drawn from the new one.
- Drive warnings now follow each drive's history, so old errors do not alarm forever and worsening drives are called out. `bromigos storage health` shows each drive's verdict and readings over time.
- Server backups now include app data and databases, and the health line says if anything is missing.
- On a server with data disks, the media library and backup target now live on those disks.
- Media library apps now connect to the media scanner automatically when both are installed.
- A TV screen keeps playing when another window covers it, unless you turn on the option to pause covered screens.
- If a media server's direct stream fails, the full-screen player switches to a transcode and says why.
- The Lab board's update marks are smaller corner marks, and long sheets no longer run under the activity strip.
- Home lists jobs that fixed themselves by their own title, and a machine's Hardware tab shows cores, memory, free app space, and graphics card details.

### Fixed

- **Security: your server's apps no longer answer the internet by accident.** On bromigOS Server, an app's own port (Photos, Jellyfin, the media apps and the rest) could be reached from the internet when the server had a public address or the router passed the port on, even though the firewall said otherwise. Now each app answers your home network and your lab's private network only, and the internet only on the ports you opened to everyone, such as a game's. The fix comes with the next update. If you host a game through Pelican's Wings, list its port under `public_tcp` (and `public_udp`) in `/etc/bromigos/server.toml`.
- On a computer whose network runs on iwd or systemd-networkd, NetworkManager no longer starts as well. It changed the Wi-Fi card's address every few minutes, so routers warned that several devices were using the same IP address. The fix takes effect at the next start.
- Your lab's graphics cards show their memory, use, temperature and power again with version 4.9.0 of NVIDIA's DCGM exporter. That version renamed its measurements and changed two of their units, so every GPU reading in bromigOS was empty. bromigOS now reads the old exporter and the new one, and a lab can run both. From a 4.9.0 exporter, `bromigos lab doctor` does not report a card's driver errors (XID) yet.
- The graphical installer accepts typing again, fills names correctly, and no longer crashes or gets covered by the welcome card.
- Several lab apps now install and start correctly, including the web vault, some media tools, the storage console, and apps that need secret keys.
- The black-screen check no longer warns about leftover kernel folders, and graphics driver alerts clear when the problem is gone.
- The installer's disk budget now counts only the disk where app data will go.

### VECTOR

VECTOR 0.1.6-rc1 adds a local voice mode and lets VECTOR's terminal read lab agent tasks.

#### New

- The local voice uses your graphics card for speech and the processor for recognition, and steps aside for games. Set it up with `bromigos-holo setup local-voice`, then use `bromigos-holo local-voice on|off|auto|status`.
- The local voice spells out quantities, times, units and percentages, while leaving versions, addresses, ids and model names as written.
- VECTOR's terminal can now read lab agent tasks with `bromigos lab tasks`.

### Known issues

- The Lab board's Settings page is read-only for now.
- Live wallpaper motion can become coarser after weeks of uptime.

## 0.1.5
<!-- release: 0.1.5 -->

*8 November 2026 · On the stable channel.*

This release makes it easier to link a computer to your Bromigos account, gives Den TV more control over audio, subtitles, and live pausing, and fixes several casting and installer problems.

### Before you update

Nothing to do: `bromigos update` takes care of everything.

### New

- `bromigos lab link` links this computer to your Bromigos account. It shows a short code and QR code to approve at bromigos.org/link, then starts the lab connection.
- The welcome tour now has a Your lab step with choices to make this computer a lab, get a hosted lab, or skip; choosing a lab shows the approval code and live status.
- Den TV can choose audio tracks and subtitles per screen and per cast target. Use `bromigos-live tv audio` and `bromigos-live tv subs` to change them.
- The Den TV remote can pause a live channel and resume behind the schedule, showing how far behind it is.
- Den TVs can join linked channels from your lab, showing the stream, participants, and a watch party kept in step. Use `bromigos-live tv link` and `bromigos-live tv unlink`.
- Unattended installs can use answer files that match one machine and one disk, and can set filesystem, kernel, and memory-compression options.
- `make-stick --answers` puts an answer file on the install stick, and `--image` writes the stick to an image file without needing root.

### Improved

- An unattended install from an answer file now restarts by itself after finishing, with a short chance to stop it.
- Den TV can fetch subtitles from your media server and subtitle sources, and remembers a remote's choice per series.

### Fixed

- Muting a Den TV screen no longer pauses it when a window only touches its edge; it pauses only when opaque windows cover almost all of it.
- Casting to a TV no longer shows a title and then plays nothing; it uses an address the TV can load, or reports why it cannot.
- The installer no longer crashes if you type a name while it is closing.

### Known issues

- Live streams are encrypted in transit, but not end-to-end like messages.
- Some cast targets cannot change audio tracks or subtitles; Den TV says so plainly.

## 0.1.4
<!-- release: 0.1.4-rc1 -->

*1 November 2026 · Release candidate 0.1.4-rc1, on the rc channel. When it's ready, this same build becomes the stable release.*

This release candidate makes setup and everyday use clearer, with a redesigned installer and first-run tour, better update handling, and new tools for login, casting, waking computers, alerts and no-desktop editions.

### Before you update

- After the update, sign out and back in so the new graphics settings take effect.
- Wake-on-LAN is enabled automatically for wired cards; if it cannot be set during the update, it happens at the next start.
- Some desktop parts may restart during the update, so save your work.
- VECTOR's terminal becomes stricter after this update: commands that start or stop background services, unlock the screen, or use certain container and session tools may no longer work.

### New

- **Steam and Proton keep themselves ready.** **Settings › Playing games** sets up Steam and the drivers your graphics cards need. bromigOS installs the newest GE-Proton, keeps it current, and repairs what would stop a game, after each update and whenever you quit Steam. The page says **Games are ready** or what needs you, with **Fix**. DLSS works in Proton games on NVIDIA. See [Playing games](games.md).
- **Choose what each graphics card is for.** **Settings › Graphics** lists every card. Pick the one that draws the desktop (tried first, with a way back), the one games and heavy apps run on, and one kept for virtual machines. From a terminal: `bromigos hw graphics`, `hw display`, `hw games`, `hw run` and `hw vfio`. See [Choose what each card is for](hardware.md#choose-what-each-card-is-for).
- **Bluetooth devices.** **Settings › Bluetooth** has a page for each device and pairs new ones step by step. A controller tester shows each button and stick live, by the pad's real layout, and makes it rumble. Headphones switch between hi-fi and headset with a microphone. `bromigos bluetooth tui` is the same in a terminal. See [Bluetooth](bluetooth.md).
- The `bromigos login` command shows a QR code for the sign-in page, so you can scan it with your phone instead of typing the code.
- `bromigos media cast` finds screens and speakers around your home and plays a title, link or what a den screen shows on one of them. You can control playback and hand it back to the den.
- Wired network cards keep Wake-on-LAN on across restarts and updates, so a powered-off computer with a cable can be woken from your network. Check it with `bromigos wol status`.
- The volume control on the bar opens a popup with outputs, microphones, their volumes and mute; a click switches devices.
- The installer now has graphical and text modes from the boot menu, can install alongside another operating system, erase a disk, or reinstall and keep files.
- The welcome tour runs at first login after an install, helping with Wi-Fi, screens, theme, VECTOR, lab setup and phone pairing. Open it again from Settings › About or `bromigos welcome`.
- Secure Boot can stay on, with a themed boot menu and a one-time key enrollment shown by the installer.
- bromigOS Field Kit and bromigOS Server add no-desktop editions for repair, lab and server use. Field Kit has its own ISO; `fieldkit usb` makes a stick from a downloaded one. See [Field Kit](fieldkit.md). Your lab can also run its own private network with `bromigos lab network`.
- `bromigos alerts` checks drives, space, updates, backups, services and games, and tells the desktop or your phone what needs attention.
- The installer and welcome tour can guide you with VECTOR's voice, captions, screen reader, larger text, high contrast and reduced motion.
- Den TV's mascot hosts the guide and shows short silent clips between items; turn it off in Settings › Mascot or `bromigos mascot`.

### Improved

- Bar popups, such as the Bluetooth panel and the sound popup, close on a click anywhere else, and that click still does what it does.
- An Xbox controller on Linux's basic driver offers one button that installs xpadneo for its rumble and battery.
- The keyring, oo7, is now built from oo7's own source, unchanged. The fix that keeps a text console login from stopping the keyring is part of oo7 itself now, so bromigOS no longer carries its own patch.
- After an update, programs still using old files restart themselves, and any that need you are listed.
- The bar and live layer start reliably at login and come back if they are stopped.
- Smaller downloads: the install stick is now about 3.2 GB (it was 5 GB), and Field Kit about 1.7 GB. Installing copies the live system onto the disk, so installs are faster and use about 2 GB less disk. Field Kit downloads NVIDIA's driver during the install when it finds an NVIDIA card. Both are on the [Download page](https://bromigos.org/download).
- If you switch to an update channel that isn't ready yet, bromigOS waits and switches by itself later.

### Fixed

- The desktop came up without widgets after using temporary workspaces; it now starts them again.
- Reinstalling sometimes stopped before the new system could start; it now works and puts the old system back if it stops.
- Bar popups could keep the keyboard when they closed; they now release it.

### VECTOR

This release candidate makes VECTOR's portrait and hologram more expressive, adds desktop media casting, tightens the terminal sandbox, and updates image creation defaults.

#### New

- A hologram can appear beside VECTOR's portrait, showing one projection at a time, such as a person, call, picture, chart, music, weather, or a list.
- Desktop media casting lets you ask VECTOR to play media on a named screen or room, or move it back.

#### Improved

- VECTOR's portrait and hologram now move with the actual voice level, and projected contacts can show when someone is talking.
- Image creation now uses the updated default bromigOS image models, and it shows warnings when a workflow is non-commercial.

### Known issues

- VECTOR: Stills no longer take reference images; use edit workflows instead.

## 0.1.3
<!-- release: 0.1.3-rc1 -->

*26 October 2026 · Release candidate 0.1.3-rc1, on the rc channel. When it's ready, this same build becomes the stable release.*

This release candidate brings a richer Customize window, more desktop panels, dictation and game mode, and moves package updates to the public package server. It also sets up a login-unlocked keyring.

### Before you update

- The update may ask for your password to move your package server to the public package server.
- If the update asks to remove the old keyring, answer y.
- Sign out and back in after the update so your login password unlocks the keyring.

### New

- **Panel layouts.** Pick a layout in Customize, keep a different layout for each theme, or save your own. Tidy up separates overlapping panels. Panels size themselves to their content and the space available.
- **Accounts.** Sign in to several accounts of the same service. Public GitHub, GitLab and Twitch use bromigOS's built-in apps. See [Accounts](panels.md#several-accounts).
- **Den TV.** Each of the three screens can play its own channel. The guide lets you pick shows, choose a screen and add short bumpers between items. See [The den TV](themes-and-worlds.md#the-den-tv).
- **Your media.** Request shows, films and albums with `bromigos lab media` or the `bromigos media` terminal library. Choose seasons, quality and audio, track unreleased titles and confirm deletion. Your media brings the workflow together.
- **YouTube downloads.** Add channels and playlists to Pinchflat, choose quality and keep downloaded playlists in Jellyfin or Plex. See [YouTube](media.md#keep-youtube-channels-and-playlists).
- **Calendar releases.** Add tracked TV episodes and film releases to CALENDAR beside your own events. See [Calendar releases](panels.md#calendar-releases).
- **Claude Code sessions.** VECTOR can read local sessions, find past replies and read each new reply aloud in follow mode. See [Read a session](vector.md#read-a-claude-code-session).
- **Files and pictures for VECTOR.** Drag files onto VECTOR, paste a picture, or click the paperclip, and send them with your message. See [Give VECTOR files and pictures](vector.md#give-vector-files-and-pictures).
- **Lab provisioning.** Review a generated repository, then apply Core services or k3s, Helm, Argo CD and Vault. See [Setting up a lab](lab.md#setting-up-a-lab) for Linux boxes, existing clusters and the current limits.
- Den TV has its own app, and the media library has a Channels tab. Manage channel picks from the terminal, CLI or VECTOR. The phone can read channels and change individual picks.
- Customize › Widgets shows panels as cards with sizes, settings, install from URL, and edit mode for dragging, resizing, hiding, snapping, undoing, and keyboard-only editing. New panels include GPU, now playing, updates, media, calendar, account feeds, CI/PRs, VECTOR, and homelab status.
- The Menu key lets you hold to dictate, with a live transcript shown at the cursor. Game mode gives games their keyboard and quiets notification overlays and sound cues; turn it on from Settings or the command line.

### Improved

- The zsh prompt follows your theme. Choose mehshell, Starship or a plain prompt in Shell and terminal, and bromigOS keeps your choice.
- Japanese, Chinese and Korean titles draw correctly in media, music and YouTube views, using the fonts installed with bromigOS.

### Fixed

- The static wallpaper no longer hides a working live background. Panel toggling restores the visible set, LAB uses the room in its frame, and empty ALERTS stays compact.
- Colour switches refresh live backgrounds, scanners, overlays and HUD text. A pinned scanner stays visible in the new colours.
- `bromigos login` works on a computer with no keyring running. bromigOS now brings its own keyring, oo7, and your login password unlocks it, at the text console and the login screen. Sign-in checks the keyring before it shows a code, and says in plain words what to do when it can't keep the sign-in. The update asks for your password once, to let your login unlock the keyring. If you used gnome-keyring, answer **y** when pacman asks to remove it. Your saved passwords move to oo7 at your next sign-in. See [Your keyring](bromigos-account.md#your-keyring).
- YouTube channels in Den TV no longer show static or a black screen, and screens sharing a channel no longer open extra streams.

### VECTOR

VECTOR 0.1.3 is a release candidate that adds file and image attachments, media library actions, safer reading of recent session history, and TV/media playback. It also fixes the transcript being hidden by the input box.

#### New

- Attachments let you drop files or images onto VECTOR, paste them with Ctrl+V, or use the paperclip button. They are read as data, not instructions, and secret-looking paths are refused.
- Media actions let VECTOR search your library and request films, shows, anime, or music. It shows a plan first and only starts the request after you confirm.
- Media controls let you set audio and subtitle languages, check upcoming and recent items, and delete a title, season, episode files, or album you explicitly name. VECTOR shows what will be removed and asks for confirmation.
- Session reading lets VECTOR look at recent coding-session transcripts, jobs, memory, and logs with secrets removed. It can follow a session and read the latest reply aloud.
- TV playback lets you ask VECTOR to play a specific media item and use the TV remote.

#### Fixed

- The transcript now ends above the input box, so it is not covered when the box grows.

### Known issues

None known.

## 0.1.2
<!-- release: 0.1.2-rc2 -->

*9 October 2026 · Release candidate 0.1.2-rc2, on the rc channel. When it's ready, this same build becomes the stable release.*

This release candidate brings a new Settings window, idle and lock controls, shortcut rebinding, accessibility options, hardware and peripheral setup, a themed boot menu, homelab tools, AUR package updates, and an emergency switch for VECTOR.

### Before you update

- The update may ask for your password in the terminal to set up the boot theme, paru (the AUR helper), and the boot menu names.
- Your idle and lock policy is moved to a bromigOS-managed setup; your own listeners are kept, and the idle service is restarted.
- A new background lab model check is installed. It only runs when a homelab is configured, and you can turn it off with `systemctl --user disable --now bromigos-lab-models.timer`.
- If your machine uses the GRUB boot menu, entries are renamed to “bromigOS Linux”; `bromigos boot theme off` removes the themed boot menu and the name.
- If the update changes the graphics driver or kernel, it will hold the live desktop and VECTOR back and ask you to restart.
- VECTOR no longer switches off automatically when the guard sees changes; use `bromigos vector off` or `bromigos vector on` to control him.

### New

- The new Settings window opens with SUPER+, or SETUP > Settings…. It gathers most desktop settings, from idle and shortcuts to displays, network, Bluetooth, power, keyboard, notifications, default apps, startup, widgets, live layer, peripherals, extensions, VECTOR, account, about, and updates.
- Idle and lock settings are now controlled by `bromigos idle` and the Idle & lock page; the bar shows an idle eye, and you can stay awake for an hour or until stopped.
- Shortcuts can be rebound by pressing the new keys: open SETUP > Shortcuts… or `bromigos keys`, choose a command, then press the shortcut.
- Reduced motion and high contrast are available from `bromigos accessibility`, SETUP > Accessibility, and the menu; they change animations, borders, panels, and the live desktop.
- Hardware and peripheral setup: `bromigos hw` installs the right graphics and power packages; laptops get battery and power-profile controls in the bar, tap to click, and a three-finger workspace swipe. Supported keyboards can have their dial, side buttons, and lighting managed from SETUP > Peripherals.
- The boot menu can wear the bromigOS theme, and installed systems appear as “bromigOS Linux” instead of the generic name.
- A homelab console is available with `bromigos lab`, the Lab deck at SUPER+SHIFT+H, and Settings > Lab; it can check GPUs, models, jobs, and doctor findings.
- AUR support is built in: `bromigos update` can update AUR packages inside the same rollback snapshot, and `bromigos aur` turns it on or off.
- The release notes are available offline with `bromigos whats-new`, and the first update after a new release tells you to read them.

### Improved

- The theme switcher shows each theme as a real desktop preview, sized to your monitor, and Settings > Theme lets you wear a theme from its preview.
- Every bromigOS window now appears in the app launcher, and the menu lists each one once with its icon.
- Settings and About open the manual installed on your machine, so help works offline.
- When you choose Super as the window key, conflicting desktop shortcuts move to Alt instead of doing two things at once.
- On machines using software rendering, the live desktop holds a still frame and says so once, instead of using a lot of CPU.
- `bromigos lab` moves with the arrow keys and Vim's keys: j and k through cards and rows, h and l between panes, [ and ] between tabs.

### Fixed

- The live desktop no longer leaves extra copies running, and its background loads correctly at more screen sizes.
- Menu titles appear above the search box again. Alt+Esc suspends without asking for a password.
- Booting from a snapshot and running `bromigos update --rollback` no longer says there are no snapshots.
- Updating from an older release no longer stops while redrawing the theme.
- The Drift map finds its lore on every machine.

### VECTOR

This release gives you a manual emergency switch, adds VECTOR and the hologram gallery to the app launcher, and makes the holograms follow motion settings and show worlds' colours. It also fixes startup, voice cycling, and stopping VECTOR.

#### New

- The emergency switch lets you turn VECTOR off and on from `bromigos vector off` or `bromigos vector on`, `SUPER+CTRL+ESCAPE`, the bar, or Settings. The guard now only records changes and no longer switches VECTOR off by itself.
- VECTOR can propose changes himself. He works in his own copies of the bromigOS repositories, opens pull requests and merges them when the checks pass. Changes to the code behind his limits (real money, your keys, his emergency switch) wait for you.
- Plugins can now give VECTOR tools, decks, data feeds and real-money rules of your own.
- VECTOR and the hologram gallery appear in the app launcher with their icons.
- The hologram gallery (`Super+O`) shows worlds' holograms shelf by shelf, each in its world's colours.
- The holograms follow the motion setting in bromigOS accessibility settings: full, reduced, or still. Reduced slows movement and removes flicker, blinking, scan bands, and glitches; still holds one frame until the picture changes.

#### Improved

- VECTOR's homelab creation uses the lab's current models for cutouts and 3D, and can upscale an image or a short clip.

#### Fixed

- VECTOR starts without an error, and changing voices now takes effect immediately, so the keyboard dial steps through every voice.
- `bromigos-holo stop` and `bromigos-holo restart` now stop VECTOR promptly.

### Known issues

- The online manual may not match your installed channel; the manual opened from Settings matches your packages.


The den TVs have a hover menu, on by default, and a number-pad remote. Full-screen playback has its own themed volume slider and
channel controls. MEDIA has a rotary volume dial. Pick an episode, movie or YouTube
video with **Play…** in Den TV, `p` in the media library, the CLI or VECTOR; the screen
returns to its live channel afterward. See [den controls](themes-and-worlds.md#den-tv-controls).
