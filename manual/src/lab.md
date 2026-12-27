# The lab console

`bromigos lab` is the console for [your homelab](homelab.md). It shows what the lab is
doing and what its graphics cards hold, runs AI jobs on them, and checks the lab for
problems. It reads the services you connected. Anything your lab doesn't have is simply
not shown.

Connect a homelab first with `bromigos-lab connect`, or `bromigos setup homelab` on bromigOS.

## Install on plain Arch

The `bromigos-lab` AUR package runs without the bromigOS desktop. It includes the
terminal dashboard, service adapters, model catalog and provisioning.
With an AUR helper, run `paru -S bromigos-lab`. Without one:

```bash
sudo pacman -S --needed base-devel git
git clone https://aur.archlinux.org/bromigos-lab.git
cd bromigos-lab
less PKGBUILD
makepkg -si
```

Read the recipe before building it. It uses a pinned source release and a SHA-256
checksum. It installs the console without changing your desktop or system settings.
Connect your services and check them:

```bash
bromigos-lab connect
bromigos-lab doctor
bromigos-lab
```

Replace `bromigos lab` with `bromigos-lab` in the commands on this page. Both use
`~/.config/bromigos/homelab.toml` and the same lab state. Provisioning asks for an
explicit `yes` before changing machines. Install the optional tools listed by
`pacman -Qi bromigos-lab` for the services and providers you choose.

On bromigOS, `bromigos-homelab` pulls in this package and keeps `bromigos lab` working.
Its desktop panels, live decks and VECTOR plugins are separate integrations.
Desktop target commands, art jobs and the Den TV media screen need the optional
`bromigos-core` package. The main console, adapters and provisioning run without it.

## Rack maintenance

Use `bromigos lab maintenance` when you need to shut the lab down for rack work and
bring it back afterwards. **Do not unplug a running NAS or a machine writing database
files.** A machine that stops answering the network is not proof of a clean shutdown.
Keep power connected until its own management screen or physical indicators confirm
that shutdown finished.

You can read the configured health checks first:

```bash
bromigos lab maintenance check
```

These checks report service problems. They do not verify backups or prove that
equipment is powered off. Start by saving a plan. Planning does not power anything off:

```bash
bromigos lab maintenance plan shutdown
bromigos lab maintenance status
```

Read the plan and keep its ID. To follow it interactively, replace `<plan-id>`
with that ID:

```bash
bromigos lab maintenance run <plan-id>
```

The default plan is a guided checklist. Read each instruction, complete it yourself,
then type `done` followed by the displayed step ID. Any other answer pauses the run.
The run asks for `yes` before it starts. `--yes` can skip that initial question,
but cannot acknowledge manual steps or make them work without a terminal.
Acknowledging a manual step records your check; it does
not turn it into a machine-verified result. Keep recovery instructions and credentials
available somewhere that remains accessible while the lab is off.

Shutdown follows dependencies. First check backups and recovery access, then finish
any operator-controlled services. Stop jobs, games and other writers before compute
workers. Stop the cluster’s control plane before its hypervisor, then the NAS. Keep
network equipment available until everything that needs it is safely off.

Startup brings the network and storage back first. Wait for storage to be ready before
starting hypervisors, the cluster, workers and applications. Check each dependency
before continuing. Restart services that need the operator’s approval yourself.

If you stop partway through, use the run ID to continue from its journal:

```bash
bromigos lab maintenance resume <run-id>
```

When the rack is reconnected, create and follow a new startup plan:

```bash
bromigos lab maintenance plan startup
bromigos lab maintenance run <plan-id>
```

An optional private profile supplies instructions and reviewed Ansible playbooks
for your own hardware. Select a configured profile with `--profile <name>`, or use
`--profile-file <path>` when planning. Keep machine names, addresses and credentials
out of shared configuration. [The contributor reference](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#maintenance-profiles)
explains the profile format.

Plans and run journals stay in `~/.local/state/bromigos/lab/maintenance/`. A completed
checklist records your confirmations. It does not certify that every device is off.
If a runbook fails or is interrupted, inspect the hardware before doing anything else.
Resume refuses to repeat a step whose result is uncertain. Create a new reviewed
plan after inspecting that state.

### A lab change in one reviewed step

Your profile can also name lab changes, such as the play that writes new tokens into
Vault. Use one when a change runs a playbook you want to see before it runs, and then
check that it left the right secrets behind. Commit your lab repository first. A plan
refuses uncommitted changes.

Plan one by its name, read it, then run it:

```bash
bromigos lab maintenance plan vault-tokens
bromigos lab maintenance run <plan-id>
```

**The preview.** Planning runs each playbook in check mode, which changes nothing. The
plan keeps only which tasks would change on which machines, never a value. It prints them
under the step:

```text
plan-1a2b3c4d5e6f7a8b · vault-tokens · planned
1. [ansible] The Vault play (vault-play)
   Writes the receiver's and broker's tokens and policies.
   Preview (ansible --check): 2 change(s) on host-a
     - Write the receiver's token (host-a)
     - Write the broker's token (host-a)
   Then checks Vault has 2 path(s) written by this step: secret/team/receiver, secret/team/broker
```

`nothing would change` means the playbook found everything as it should be. The first line
starts with the plan's ID. `run` shows the same plan again and asks you to type `yes`, so you
say yes once to exactly what you read.

**The check afterwards.** After a step runs, the command checks Vault for each secret the
step must leave behind. It uses your own Vault login and reads only whether each one is
there, never its value. When all are there, it prints `Vault has all 2 path(s) (metadata
only)`. The run ends with `Change completed and verified.`

If something goes wrong, it starts with `Maintenance stopped:` and says what:

- **Choose shutdown, startup or a lab change your profile names.** Your profile has no
  change by that name. Check the name, or `--profile` and `--profile-file`.
- **The preview failed.** `The preview (ansible --check) of vault-play failed on host-a; no
  plan was saved.` Run the playbook in check mode yourself, from your lab repository, to see
  why. Fix it, then plan again.
- **Commit or save changes in the reviewed repository.** Commit your lab repository, then
  plan again.
- **The profile or reviewed repository changed.** Something changed since you planned. Make
  a new plan and read it again.
- **Verify failed.** It names each secret it couldn't find, and why:
  - `not in Vault (or your Vault login may not read its metadata)`. Check that you're signed
    in with `vault login`, as someone who may read it.
  - `no live version`. The secret was deleted.
  - `not written by this step`. The secret is there, but the playbook didn't write it.

  The step is recorded as unverified, and resume won't repeat it. Find out why, then make a
  new plan and run it. A step you do yourself, such as pasting a token, pauses the run
  instead. Put the secret in place, then `bromigos lab maintenance resume <run-id>`.
- **The runbook failed.** Its result is unknown. Look at what it changed, then make a new
  plan.

`bromigos lab maintenance status` lists your plans and runs, and how each one ended.
[The contributor reference](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#lab-changes-preview-then-verify)
explains the two profile fields, `preview` and `verify`.

## PDU power

A power distribution unit (PDU) can report and switch individual rack outlets.
`bromigos lab power status` shows the labels, outlet states and electrical readings
available from your configured controller, including the reported total load:

```bash
bromigos lab power status
```

Missing watt, volt or amp readings show as **unknown**. They do not mean the connected
equipment uses no electricity. An outlet shared by several devices measures their
combined load. A new PDU needs to be installed, adopted and configured
before these readings are available.

There are two places the readings can come from. Pick one in the `[power]` table of
`~/.config/bromigos/homelab.toml`:

- **Your metrics.** If your lab already exports its UniFi network to Prometheus with
  unpoller, the PDU's readings are there, and bromigOS needs no key for the controller:

  ```toml
  [power]
  readings = "metrics"
  # device = "Rack PDU"    # only when your metrics hold more than one PDU: its name
  ```

  The readings are what the controller last reported, so they can be a few minutes
  old, and they don't say whether an outlet is switched on. USB outlets show as
  **not metered**.
- **The controller.** Set `endpoint` and an API key reference, as described in the
  developer notes (`docs/lab.md`). This also shows each outlet's switch state.

**Shut the operating system down cleanly before switching its outlet off.** An outlet
turning on supplies electricity; the machine only boots automatically if its firmware
is configured to do so. Outlet numbers do not establish a safe shutdown or startup
order. Use the [rack maintenance flow](#rack-maintenance) for work on the whole rack.

Power changes require a named target connected to a private maintenance profile.
To preview an outlet change, replace `<target>` with that configured name:

```bash
bromigos lab power plan <target> off
```

Read the plan, verify its outlet and connected equipment, and complete its shutdown
checkpoints before running it. Replace `<plan-id>` with the displayed plan ID:

```bash
bromigos lab power run <plan-id>
```

Use `plan <target> on` for a startup plan. A paused run can continue with
`bromigos lab power resume <run-id>`. Plans and runs use the same confirmations and
journals as maintenance. Planning alone never switches power.

## Look at your lab

Run `bromigos lab` for the live dashboard. It refreshes every 15 seconds.

You can quit while a refresh is running. Queued and running jobs continue after the
dashboard closes; use the Jobs tab to cancel a job explicitly.

![The lab console's Status tab: a card for each part of the lab, and the machines in detail](images/lab-console.webp)

| Key | What it does |
|---|---|
| <kbd>1</kbd> | Status: a card for each part of the lab, such as machines, graphics cards, services, storage and alerts. |
| <kbd>2</kbd> | Models: the AI models each machine holds, and their memory. |
| <kbd>3</kbd> | Jobs: the queue of AI jobs. |
| <kbd>7</kbd>, <kbd>S</kbd> | Shift: what your company's AI workers are doing. See [The shift](#the-shift). |
| <kbd>4</kbd> | Doctor: problems, and how to fix them. |
| <kbd>n</kbd> | Start a new job. |
| <kbd>c</kbd> | Review cancellation of the selected job. |
| <kbd>R</kbd> | Run the job under the cursor again. |
| <kbd>d</kbd> | Run the doctor's checks now. |
| <kbd>r</kbd> | Read the lab again now. |
| <kbd>q</kbd>, <kbd>Ctrl+C</kbd> | Quit from the main screen. |
| <kbd>?</kbd> | Show keyboard help. |

To move around, use the arrow keys or Vim's keys:

| Keys | What they do |
|---|---|
| <kbd>↓</kbd> <kbd>↑</kbd> or <kbd>j</kbd> <kbd>k</kbd> | Move down or up a list: the cards on Status, or a table's rows. On Status, each card shows as you reach it. |
| <kbd>→</kbd> <kbd>←</kbd> or <kbd>l</kbd> <kbd>h</kbd> | On Status, move between the cards and the card's detail. |
| <kbd>g</kbd> <kbd>G</kbd> | Go to the first or last item. |
| <kbd>Ctrl</kbd>+<kbd>D</kbd> <kbd>Ctrl</kbd>+<kbd>U</kbd> | Move a page down or up in a table. |
| <kbd>]</kbd> <kbd>[</kbd> or <kbd>L</kbd> <kbd>H</kbd> | Go to the next or previous tab. |

The focused list or control has a highlighted border. The buttons and footer show
actions for the current tab. Use `Tab` or `Shift+Tab` to move between controls.
At the tab bar, `h` and `l` switch tabs; `Down` or `j` enters the list. At the
first row, `Up` or `k` returns to the tab bar.

To cancel a job, press `c` on Jobs and read the question. **Keep job** is selected
first. Choose **Cancel job** only if you want it stopped. In any dialog, `Escape`
or `Ctrl+C` closes an unconfirmed dialog without applying the pending change. Arrow keys move between
controls and Enter activates the selected button. Background tabs stay inactive.
Letters such as `q` can still be typed into a form.

![The job cancellation question names the selected job and focuses Keep job](images/lab-job-cancel.webp)

Hover over anything for what it is.

Or print the same information:

```bash
bromigos lab status           # one line for each part of the lab
bromigos lab models           # what each graphics card and model server holds
bromigos lab doctor           # what's wrong, and how to fix it
```

### As a hologram

Press <kbd>Super</kbd>+<kbd>Shift</kbd>+<kbd>H</kbd> for the lab deck: your lab as a
server rack, lit by the same readings. See [Holograms](holograms.md#lab-deck).

### In Settings

**Settings › Lab** shows the same summary, your models, recent jobs, the doctor, and where
AI runs.
Its **Your Bromigos lab** row opens the welcome tour's Your lab step, to make this
computer a lab or get a hosted lab ([The welcome tour](welcome-tour.md)).

## Make things on your lab

Send a job to your lab's graphics cards:

```bash
bromigos lab run image --prompt "a lighthouse at dusk"
bromigos lab run cutout --input ~/Pictures/robot.png
bromigos lab run upscale --input ~/Pictures/robot.png --scale 2
bromigos lab run hologram --prompt "a brass telescope"
bromigos lab run voice --text "The relays are lit."
bromigos lab run transcribe --input ~/Downloads/talk.m4a
```

| Job | What it makes |
|---|---|
| `image` | A picture from your description. |
| `image-edit` | A changed copy of a picture. |
| `cutout` | A picture with its background removed. |
| `upscale` | A bigger, sharper copy of a picture or a short video clip. Twice the size, or up to four times with `--scale`. |
| `3d` | A 3D model, from a picture of an object. |
| `hologram` | A hologram, from a description or a picture. To show it in the gallery, copy it into `~/.config/bromigos/vector/holo/`. |
| `voice` | Spoken audio of your text. |
| `transcribe` | Text from a recording. |
| `video` | A short looping video, from a picture and a description of how it moves. |
| `batch-llm` | Answers from a language model, for many prompts at once. |

`bromigos lab run --kinds` lists what your lab can do, and says why when it can't do
something.

When a job is done, a notification tells you. The result goes in
`~/Pictures/bromigos/lab/`, in a folder for each kind of job.

You can also ask [VECTOR](vector.md) for a picture, a hologram or a voice line "on the
lab". His jobs show in the queue as his.

### The job queue

```bash
bromigos lab jobs              # what's queued, running and done
bromigos lab jobs watch        # follow the queue until it settles
bromigos lab jobs cancel ID    # cancel a job
bromigos lab jobs retry ID     # run a job again
```

Jobs take turns. One heavy job runs at a time, and only when a graphics card has room for
it. VECTOR's voice always keeps its share. A job that has to wait says why.

### It's free unless you say otherwise

Jobs run on your lab, which costs nothing. A paid cloud service is only used for a job if
you add `--cloud` to it.

Each job shows a label that says where its data may go:

- **Lab only**: it runs on your lab's own models. What you gave it isn't sent to a paid
  cloud service.
- **Cloud allowed**: you added `--cloud`, so what you gave it may be sent to a paid cloud
  service.

You see the label in `bromigos lab jobs`, in the dashboard's Jobs tab, in Settings › Lab
under Recent jobs, and on the LAB JOBS widget. `bromigos lab jobs list --json` gives it to
scripts as each job's `trust` (`level` is `lab` or `cloud`).

## The Creation studio

The Creation studio makes pictures, edits, cutouts, video loops and 3D models on your own
graphics card. It's ComfyUI, set up for you with the best open models that fit the card,
the same way our own lab runs it. bromigOS's art tools and VECTOR use it, and each picture
costs nothing.

To set it up, choose one of these:

- On a desktop: **Settings › Lab › Creation studio**, then **Set up**. The first-run
  questions (`bromigos setup create`) offer it too.
- In the Server installer, tick **Creation studio** under AI.
- On the Lab board's Supply page, find **Images, video and 3D** and choose **Add**.
- In a terminal: `sudo bromigos lab apps add comfyui`.

It needs an NVIDIA or AMD card with 8 GB or more. It asks one thing: which models. The
recommended choice keeps to models whose licence lets you sell what you make. The other
adds research models, which are often stronger but only for personal use.

Then it downloads the models that fit your card. That's a few GB on a small card and about
80 GB on a 24 GB one, so the first setup takes a while. Every file is checked before it's
used. Its page is at `http://<your machine>:8188`. The page has no sign-in, so it's for your
own network only: a Server's firewall lets it in from your home network and your lab's private
network and nowhere else, and on a desktop only that desktop reaches it. Nothing can be
installed from the page.

Settings › Lab shows what it makes, in plain words. If a model file goes missing, or a
download stopped, it says so and shows **Fix**, which fetches it again and checks it. If its
page ever could install something (an update changed how it starts), Fix locks it again. If
ComfyUI stops answering, **Restart** starts it again.

### Creative apps

The first-run questions also offer two apps for making things yourself, from Arch's own
repositories. They update with the system.

- **Blender**: 3D modelling, sculpting, animation and rendering. It opens the 3D models
  the studio makes.
- **Godot**: a game engine, for making your own games and interactive scenes.

Pick none, one or both. Later, `sudo pacman -S blender godot` installs them.

### For power users

```bash
bromigos lab studio                    # what it makes now, and what's missing
bromigos lab studio plan               # what fits this card, and why
sudo bromigos lab studio apply         # fetch anything missing again (checked)
sudo bromigos lab models upgrades --apply   # move to better models, by your upgrade policy
sudo bromigos lab studio rollback video.loop   # go back to the model an upgrade replaced
```

The studio keeps everything in `/srv/apps/comfyui`, and writes your
`~/.config/bromigos/create.toml` so `bromigos art` uses it first. An upgrade keeps the
model it replaced for 14 days. How it picks, the files, the licences and every option are
in [the developer docs](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#the-creation-studio).

## Models

```bash
bromigos lab models                   # what each machine holds
bromigos lab models load NAME         # load an Ollama model
bromigos lab models unload comfyui    # free what ComfyUI holds
bromigos lab models recommend         # better models that fit your graphics cards
```

## YouTube downloads

For finding, downloading and watching media, start with [Your media](media.md).

If your lab runs [Pinchflat](homelab.md), it downloads YouTube channels and playlists into
your media library. Then they play in Jellyfin or Plex, like your other shows. You can run
it from here without opening its web page.

### Add a channel or a playlist

```bash
bromigos lab youtube add https://www.youtube.com/playlist?list=PLCFE9837C2F7EB8AA
bromigos lab youtube add https://www.youtube.com/@NASAGoddard --since 2025-01-01
```

It says what it will download. A playlist keeps its order. A channel gets every upload.

- It works out from the address whether it's a playlist or a channel. If it can't, add
  `--playlist` or `--channel`.
- `--since 2025-01-01` skips videos uploaded before that date. It's worth it for a big
  channel.
- `--name NAME` sets its name in Pinchflat, on disk and in your media server.
- `--quality` sets the most it downloads. See below.

In the dashboard (`bromigos lab`), the **YouTube downloads** card has an **Add a channel or
playlist…** button. It does the same thing. The key is `a`.

### Look after them

```bash
bromigos lab youtube list                      # each one: kind, quality, videos, last check, newest video
bromigos lab youtube status                    # the download queue, failures, recent downloads
bromigos lab youtube refresh "Little SDO"      # check for new videos now (leave out the name: all of them)
bromigos lab youtube pause "Little SDO"        # stop checking and downloading; resume starts it again
bromigos lab youtube remove "Little SDO"       # stop downloading it; the videos stay
bromigos lab youtube remove "Little SDO" --delete-files   # and delete its videos too
```

`remove` asks before it does anything. Your videos stay on disk unless you add
`--delete-files`. After a removal, the playlist in Jellyfin and Plex goes at the next sync.

Every command takes `--json`.

### Quality and disk space

Videos download at up to 1080p unless you say otherwise. Higher quality costs disk space.
As a rough guide, for an hour of video:

| Quality | About |
|---|---|
| `480p` | 0.3 GB |
| `720p` | 0.5 to 1 GB |
| `1080p` | 1 to 2 GB |
| `1440p` | 2 to 3.5 GB |
| `2160p` (4K) | 5 to 10 GB |
| `audio` | 0.06 GB (sound only) |

These come from the sizes YouTube offers for each quality, in the formats Pinchflat picks.
Fast-moving or 60-frames-a-second video sits at the top of each range. Talking heads and
slides sit at the bottom. `best` takes the highest a video has, up to 8K.

- `add --quality 2160p` downloads a new source in 4K.
- `bromigos lab youtube quality "Little SDO" 2160p` changes an existing one. Only new
  downloads change. The videos you already have stay as they are.
- To change the default for everything you add, set it in `homelab.toml`:

  ```toml
  [youtube]
  quality = "1440p"
  ```

### If YouTube asks Pinchflat to sign in

Sometimes YouTube stops a lab's downloads with "Sign in to confirm you're not a bot".
Pinchflat can then use a browser's YouTube cookies.

1. Sign in to YouTube with a **spare Google account**. Never use your main one: YouTube
   can block an account whose cookies a downloader uses.
2. Export its cookies in the `cookies.txt` format, with an exporter add-on for your
   browser.
3. Give them to your lab:

   ```bash
   bromigos lab youtube cookies set ~/Downloads/cookies.txt
   ```

4. Delete the exported file. Your lab keeps its own copy.

`set` checks the file and never shows the cookies. It turns on **When Needed** cookies for
every channel and playlist, so Pinchflat only uses them when YouTube asks.

- `bromigos lab youtube cookies status` says whether there are cookies and how old they
  are. After about 30 days it reminds you to export fresh ones.
- `bromigos lab youtube cookies clear` removes them and turns their use off.

Where the cookies go depends on your lab. See [Homelab](homelab.md#youtube-downloads-with-pinchflat).

### Playlists in Jellyfin and Plex

- `bromigos lab youtube` shows the **YouTube downloads** card: how many videos are
  waiting, any that failed, and the newest video from each channel and playlist. The
  dashboard's Status tab has the same card. Hover over a row for more.
- `bromigos lab youtube sync` makes each downloaded YouTube playlist a playlist in Jellyfin
  or Plex, in the same order as on YouTube. Run it as often as you like: it only changes
  what's different. To see what it would do first, add `--dry-run`.

The Status tab's **Storage** card shows each share on your NAS that the lab uses, which
NAS it's on, and how much space is free.

ComfyUI keeps the last job's models in memory until something frees them.
`bromigos lab models unload comfyui` frees them now. To find the best open models for your
graphics cards, see [Lab models](lab-models.md).

## Media requests

[Your media](media.md) walks through requests, tracking, deletion and playback.

If your lab runs a media stack, you can ask it for a film, a show, an anime or music by
name. It gets the best quality your lab's profiles allow, in your languages, and puts it in
your media library, where Jellyfin, Plex or your music server plays it. The stack is
Seerr, Sonarr for TV, Radarr for films and Lidarr for music.

### Find it

```bash
bromigos lab media search "cowboy bebop"
bromigos lab media search dune --movie            # or --tv, --anime, --music
```

Each result has an id, then its year and kind, and the profile it would get. It also says
how much disk space it needs, and whether Jellyfin or Plex has it already. A film that
isn't out yet shows its dates, such as "in cinemas 2026-12-18, digital TBA".

### Get it

```bash
bromigos lab media get "Cowboy Bebop"
bromigos lab media get tv:tvdb:76885 --specials    # by its id from search
```

Before it asks for anything, it shows what it will do:

- which profile it picked, and why;
- the audio you'll get;
- what it fetches now, and whether new episodes come later;
- about how much space it takes, and how much is free.

Then it asks you. Add `--yes` to skip the question.

If several titles have that name, such as the US and UK versions of a show, it lists them.
Then give the id instead.

**Which seasons.** You choose with `--seasons`:

| You want | Add |
|---|---|
| The whole show, and new episodes as they come (the default) | nothing |
| Seasons 1 and 3, or 2 to 4 | `--seasons 1,3`, or `--seasons 2-4` |
| Just the latest season | `--seasons latest` |
| Nothing now, only new episodes from here on | `--seasons future` |
| A few episodes | `--episodes S02E05,S03E01` |
| The specials too | `--specials` |
| Not new episodes and seasons | `--new no` |

A show you already have keeps what it has. `bromigos lab media get "Show" --seasons 4`
adds season 4 to it. To stop new episodes of a show, run
`bromigos lab media get "Show" --seasons none --new no`.

**Films that aren't out yet.** Ask for them now. Your lab watches for the release and
fetches the film when it's out at home, on digital or disc. It never fetches a camera copy
from a cinema. `bromigos lab media upcoming` lists what's coming and when.

**Music.** Search with `--music`, then get an artist (all their albums) or one album. If
your lab's usual sources find nothing for an album, it tries Soulseek next, if your lab
has it. It tells you which it used.

**YouTube.** A YouTube channel's or playlist's address goes to Pinchflat, the same as
`bromigos lab youtube add` (above).

### Quality

Your lab's profiles decide the quality, and `get` takes the best one for each kind:

- **Films:** a 4K remux or 4K web release when your lab has a 4K profile, else 1080p.
- **TV:** 4K web releases.
- **Anime:** the anime profile, usually 1080p Blu-ray, because most anime isn't made in 4K.
- **Music:** lossless (FLAC).

`--quality 1080p` caps it for one request.

### Your languages

```bash
bromigos lab media language                  # what's set
bromigos lab media language set en ja        # English, with Japanese welcome as a second track
bromigos lab media language anime ja         # anime in Japanese (with subtitles)
bromigos lab media language anime same       # anime like everything else
bromigos lab media language subtitles en     # the subtitles your lab fetches
bromigos lab media language required no      # the first language is only preferred
```

The first audio language is required. A release without it isn't downloaded. A release
with both tracks, such as an anime with English and Japanese audio, ranks first. Until you
set them, your languages follow your desktop's language. You can also set them in
**Settings › Lab**. `--audio ja` changes the audio for one request.

### Your media library

```bash
bromigos media              # or: bromigos lab media
```

This opens your media library in the terminal. It has a tab for TV, films, music, YouTube,
downloads, what's coming up, Search, and Channels. The top line says how much you have
and how much space is free.

![The media library in a terminal: the TV tab, a show's seasons beside it](images/media-library.webp)

Move with the arrow keys or Vim's (`j`, `k`, `h`, `l`). Pick a show, an artist or a film,
then press a key. Request forms show the plan automatically. **Request** becomes
available when the current preview is ready. Once confirmed, the form shows
**Requesting…** and waits for the result with its controls locked. Errors stay visible
in the form.

| Key | Does |
|---|---|
| `Ctrl+C`, `q` | Quit from the main screen; `q` types normally in inputs |
| `Escape`, `Ctrl+C` in a dialog | Cancel an unconfirmed dialog and return to the library |
| `?` | Show keyboard help |
| `Down`, `j` on the tab bar | Focus the active tab's first table |
| `Up`, `k` at a table's first row | Return to the tab bar |
| `Up`, `Down`, `j`, `k` | Move through rows |
| `g`, `G` | First or last row |
| `Ctrl+D`, `Ctrl+U` | Page down or up |
| `Enter` | Open the selected item |
| `Left`, `Right`, `h`, `l` | Select tabs on the tab bar; switch between the title list and its side table |
| `[`, `]`, `H`, `L` | Previous or next tab from the main screen |
| `7`, `a`, `Ctrl+F` | Search for media, including titles outside your library |
| `8`, `c` | Channels tab; add or remove a selected title from a channel |
| `m` | Monitor it, or stop. On a season or an album, just that one |
| `n` | Pick up new episodes and seasons, or stop |
| `P` | Change its quality profile |
| `f` | Search for it now |
| `o`, `O` | Open it in Jellyfin, or in Seerr |
| `t` | Play it full screen. A show plays its next unwatched episode |
| `e` | List a season's episode files |
| `D` | Delete it |
| `/`, `s` | Filter by name, and change the sort: newest, size, name, missing, profile |

**Add to channel… (c)** below the list puts the selected title in a picked channel.
Choose the channel’s **Add to** entry, then **Apply channel choice**. The selected title’s
channel names stay visible beside the button and in the row’s hover hint. A diamond
marks a title already in a channel.

Hover over anything to see what it does. The [media guide](media.md#make-channels-for-the-den-tv)
covers Channels, its keys and CLI commands.

**Deleting** removes the files from the disk, and frees the space. First it shows what goes
and how much space that frees. Choose **Delete** or **Cancel**; Cancel is selected first.
Use `Left`/`Right` to choose a button and Enter to activate it.
`Tab` and `Shift+Tab` also move between controls. `Escape` or `Ctrl+C` cancels.
`Up`/`Down` moves to or from the exclusion checkbox; Enter or Space toggles it.
On a season, an
episode file or an album, only that goes, and it stops being monitored. You can tick
"Don't fetch it again", so your lab doesn't add it back from a list.

![The delete question shows what goes, how much space it frees, and Delete and Cancel buttons](images/media-delete.webp)

The same changes work as commands:

```bash
bromigos lab media library tv                     # or movies, music
bromigos lab media monitor "Paper Moon" --season 2 --off
bromigos lab media profile "Paper Moon" WEB-1080p
bromigos lab media delete "Paper Moon" --season 1  # asks you to type the name
```

### What's happening

```bash
bromigos lab media status                    # everything downloading, stuck or requested
bromigos lab media status "Cowboy Bebop"     # one title in detail
bromigos lab media recent                    # what arrived today
```

`status` shows each download's progress and time left. When something is stuck, it says
why. For one title, it also shows:

- which seasons are monitored and on disk;
- whether new episodes are picked up;
- the audio languages of the files;
- the subtitles.

If nothing has turned up, it says what your lab's indexers found when it asked them.

The dashboard's **Requests** card shows the same thing. The **Calendar** panel can show new
episodes and film releases too: turn on "Your media server's releases" in its settings.

VECTOR does all this when you ask him: "download Cowboy Bebop", "get season 2 of …",
"what's coming up?". He tells you what he found and asks before he requests, unless you
plainly asked him to download one thing. When it's in your library, he tells you.

## Tasks from your coding agents

A *fleet* is a set of coding agents that work through your repositories' issues by
themselves. If you run one, the lab console shows what it's doing.

> **What's public, and what isn't yet.** bromigOS ships the parts that *read* a fleet:
> this Tasks card, `bromigos lab tasks`, the Lab board's view of the tasks and
> [`bromigos business`](business.md). The fleet itself is not published yet: the engine
> that runs the agents (the control repository's workflows), its status mirror and its
> account broker. Without a fleet, these have nothing to show. A fleet you build yourself
> only has to keep the `Status` issue in the format the
> [developer docs](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#where-the-tasks-come-from)
> describe.

A fleet has a *control repository*, and its scheduled job keeps an issue there titled
`Status`. bromigOS reads that issue through `gh`, GitHub's command, with your own login.
It only reads.

Add the control repository to `~/.config/bromigos/homelab.toml`:

```toml
[[source]]
name = "tasks"
type = "fleet"
repo = "my-org/agents"
```

Put your own repository in place of `my-org/agents`. You need `gh` installed and signed
in. To sign in, run `gh auth login`.

A **Tasks** card then appears in `bromigos lab status`, in the dashboard and in
**Settings › Lab**. It leads with one sentence, such as "2 need you · 3 working · 1 waiting
· 4 merged today". Under it come the tasks that need you, then the ones being worked on.
Hover over a task for its link.

To see every task with its links:

```bash
bromigos lab tasks
```

Each task is in one of five groups:

| Group | What it means |
|---|---|
| Needs you | Only you can move it on. "Stuck" means the agents gave up. "Blocked" means the task can't be done as asked. Other lines say what to do. |
| Proposed | A ticket the fleet filed that waits for your yes. |
| Working | An agent is on it: writing, running checks, reviewing, fixing or merging. |
| Waiting | It's queued. The reason is beside it. |
| Done | It was merged. A change a reviewer turned down shows as "Not merged". |

**"No update for 1 h 40 min"** means the fleet's job hasn't written its status for that
long. The fleet is switched off, or its job is disabled or failing. The tasks you see are
the last ones it wrote. **"SWITCHED OFF"** means the status says so itself.

If the card says *unreachable*, it also says why: `gh` isn't installed or signed in, your
login can't read the repository, or the fleet hasn't written its first status yet.

For several businesses, add one source for each control repository. Give each its own
`name`.

If your lab runs a session store, [`bromigos ghosts`](ghosts.md) shows the same tasks as
sessions: each one's attempts, reviews and events, and a live view of one.

On a bromigOS Server, [the Lab board](lab-board.md) shows the same tasks on its Activity
page ([Activity](activity.md#your-coding-agents-tasks)).

For power users: `bromigos lab tasks --json` prints the same picture as JSON, `--all` lists
every finished task, and `--repo my-org/agents` reads a repository that isn't in
`homelab.toml`. [The developer
docs](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#tasks) have the
status's format and every option.

## The shift

The *shift* is your company's AI workers and their work. Each worker is a *ghost*. Each
piece of work is a *session*, which keeps its runs, links and events together. The
dashboard's **Shift** tab shows them. Open it with <kbd>7</kbd> or <kbd>S</kbd>, or run:

```bash
bromigos lab shift
```

> **What you need.** The Shift tab reads a *session store*, a small service that collects
> your fleet's work. bromigOS ships only the reader. Until your lab runs a session store,
> the tab says that none is set up, and shows nothing else.

To set it up, give bromigOS your session store's address and sign in, as
[The shift](shift.md#what-you-need) describes.

The top of the tab is a band with the [Command Center](command-center.md), one line for
each of its four parts. That page says what they show and when the band appears. Press
<kbd>c</kbd> to open it wider (a few items each, and the rest of today's jobs) or close it. A
session store that has no Command Center yet shows only the sessions.

On the left are the sessions, grouped by who moves next:

| Group | What it means |
|---|---|
| Needs you | Only you can move it on. |
| Working | A ghost is on it. |
| Waiting | It's queued, scheduled or waiting on something outside. |
| Finished | It's done. |

A ghost can ask you to decide something, such as which address an email goes out from.
These *requests* head **Needs you**, marked **?** with a short id like `Q-41`, the kind of
decision and when it expires. Select one to read it: who asked on which session, the
question, exactly what would be done, what it costs, who it reaches, and the options. Press
<kbd>a</kbd> to answer. If nobody answers in time, the work waits; nothing is approved
because time ran out.

Money, arming, funds, legal terms, secrets and anything sent in your name are *reserved*.
Only the company's owner answers them, and no option approves them: you choose to do it
yourself, an alternative, or no. To answer one, type its short id first. If someone answered
first, on the phone or the watch, you're told who answered where.

A dot beside a session means it has news you haven't read. Opening a session marks it read
on every device you use, so your phone stops telling you about it. Under the list are your
company's accounts. Each one says whether it's available or resting, and when it resets.
If the fleet's report doesn't know, it says how old the report is.

On the right is the session under the cursor: its plan, the latest finding, and what you
can see of it. Each line says it in the store's own words, such as "Screen isn't recorded
for fleet runs." An arrow (↗) means it's in another place.

| Key | What it does |
|---|---|
| <kbd>Space</kbd> | Peek: open the session beside the list. In a narrow terminal it fills the screen. |
| <kbd>Enter</kbd> | Attach: open it where it lives, such as its Herdr pane, BRODEC or GitHub. On a question: answer it. |
| <kbd>s</kbd> | Steer: open the place where the session is steered. |
| <kbd>q</kbd> | Queue a note for the session, or an ask. |
| <kbd>a</kbd> | On a question: answer it. On a session: attach. |
| <kbd>m</kbd> | Mail: on your own registered session, choose its mailbox, off, preview or on. |
| <kbd>p</kbd> | Profile: the ghost on the session, with its role and its other work. |
| <kbd>n</kbd> | Go to the next session with news. |
| <kbd>Tab</kbd> | Switch between the session's events and the raw stream. |
| <kbd>e</kbd> | The session's proof shelf: preview, seal or revoke an edition you cut (an owner can do this for any edition). |
| <kbd>/</kbd> | Show only sessions with these words. |
| <kbd>c</kbd> | Open or close the Command Center at the top. |
| <kbd>Esc</kbd> | Go back to the list. |

A note is information for the session, never an instruction, and it never answers a request.
It reaches the session between turns, if its mailbox takes notes. For your own Claude Code
sessions, see [Let ghosts leave notes](ghosts.md#let-ghosts-leave-notes-in-your-claude-code-session).
The proof shelf is the run's files cut for the people you choose; see [Share the
proof](ghosts.md#share-the-proof).

The Shift tab writes only your answers, how far you've read, your notes, your sessions'
mailboxes and your editions. You answer and leave notes right here. To take over a session or
stop it, attach and use the place it lives in. See [Steer a ghost](steering.md). Each ghost shows by its job and name, such as Security · Kai; a
ghost that isn't in the cast shows as `◇`.

### On the desktop

The same shift is on the desktop: a pill on the bar, Peek, BRODEC and the
Shift panel. Every way in opens the same session. See [The shift](shift.md) for each of them,
[The Command Center](command-center.md) for the view BRODEC opens on, and
[Steer a ghost](steering.md) for what you can change from where.

## Shortcuts to other commands

- `bromigos lab connect` is the same as `bromigos setup homelab`.
- `bromigos lab link` links this computer to your Bromigos account as a lab: approve the
  short code it shows on bromigos.org/link, and it pairs BRODEC's lab bridge and starts it.
  Then verify VECTOR in BRODEC on your phone with the seven emoji.
- `bromigos lab target` is the same as `bromigos target`. See
  [Creating with AI](where-ai-runs.md).

## If something's wrong

- **"The queue's service isn't running."** `bromigos lab run` tries to start it. If it
  still isn't running, run `systemctl --user start bromigos-lab.service`. To keep it
  running, run `systemctl --user enable --now bromigos-lab.service`.
- **A job waits for memory.** Something else is using the graphics card: another job, or a
  model someone loaded. The job starts by itself when there's room. `bromigos lab models`
  shows what's using it.
- **A card says "unreachable".** That service didn't answer. `bromigos lab doctor` says what
  to check.

## Setting up a lab

`bromigos lab provision` turns a spare Linux box into your lab. It installs a start page,
live graphs, daily backups and monitoring, and connects the lab console to them. Run it
with no arguments and it walks you through each step. Each step checks first and asks
before it changes anything.

You need:

- a spare box running Debian, Ubuntu, Fedora or Arch Linux, on your network, with SSH on;
- your user account on that box, with its password and the right to use sudo.

```bash
bromigos lab provision
```

### What the guided setup asks

1. **Tools on this desktop.** It checks for Ansible, sops, age, Git and SSH. If some are
   missing, it shows a `sudo pacman -S --needed …` command. Run it yourself in another
   terminal, then press Enter. The setup never runs sudo on your desktop.
2. **Your age key.** Your lab's passwords are encrypted with an age key. If you don't have
   one, it offers to create one in `~/.config/sops/age/keys.txt`. Keep that file safe, and
   keep a copy in your password manager. Without it, you can't apply your lab again.
3. **The box.** It offers to look for the box, the way
   [Find my lab](homelab.md#find-my-lab) does, and says what it would read. If you type
   `yes`, it lists the machines it found that answer SSH. Pick one by number, or choose
   **Type an address**. Then give your user name on the box and its SSH port.
4. **SSH.** The first time, it shows the box's SSH host key fingerprint. To check it, run
   `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` at the box's own screen and
   keyboard. Type `yes` only if the two match. Then it offers to run `ssh-copy-id`, which
   asks for your password on the box once. If you're
   [signed in to your Bromigos account](bromigos-account.md), it first offers to add the
   SSH keys on your account instead. See
   [Your account's SSH keys on the box](#your-accounts-ssh-keys-on-the-box).
5. **Python and sudo on the box.** Provisioning needs Python 3 and sudo without a
   password on the box. If either is missing, it shows the command or the `visudo` line
   to add on the box, and waits for you.
6. **The hardware check.** It reads the box and lists what it found. It only reads, and
   never changes a disk. For example:

   ```text
   GPU: NVIDIA GeForce RTX 3090, 24 GB, driver loaded
   Spare disk: 4 TB HDD, empty, not mounted
   Wired network: enp5s0, 2.5 Gb/s, connected
   USB: Coral Edge TPU. Could be used for fast object detection in Frigate
   ```

7. **What to install.** Core is a start page (Homepage), live graphs (Netdata), daily
   backups (restic), a web server in front (Caddy) and monitoring. Advanced adds
   Kubernetes, Argo CD and Vault. The setup recommends one for your box. Start with Core
   if you're not sure. You can move to Advanced later.
8. **Where backups go.** It lists other disks and NAS shares already mounted on the box,
   and the system disk as a last choice. Backups are safest off the system disk. An
   empty disk can hold backups once you format and mount it on the box yourself.
   Provisioning never formats or mounts disks.
9. **The plan.** Choose a folder for your lab's Git repository, such as `~/lab`. The
   setup writes the plan there and offers to commit it. Then it shows the services,
   ports, sizes and hardware, and waits for you to type `yes`.

If you stop at any step, with `q` or Ctrl+C, run `bromigos lab provision` again. It
skips the steps already done and carries on. To set up a different box instead, run
`bromigos lab provision --start-over`.

### Your account's SSH keys on the box

When this computer is signed in to your [Bromigos account](bromigos-account.md),
provisioning offers to add the SSH keys on your account to the box. Then any computer
with one of those keys can log in to the box, as the user you set it up with.

It lists each key that isn't on the box yet, with its fingerprint, and adds them only after
you type `yes`:

```text
  You're signed in to your Bromigos account as sam. These SSH keys on it aren't on the box yet:
    SHA256:2pE7Yq0Jm5bYJ8Gk0lO2f2kxq5qkqHq3Lr1QeW7hS1M  ed25519  laptop
  bromigOS can add them to ~/.ssh/authorized_keys for sam on the box, so these keys can log in.
  It only adds lines. The keys already there stay as they are.
  Add this key? Type yes:
```

- It only adds keys. It never removes or changes a key already on the box.
- If the box doesn't accept your key yet, adding them asks for your password on the box
  once. When your own key is one of them, you don't need `ssh-copy-id` as well.
- If you say no, it doesn't ask about those keys for that box again.
- Signed out, it offers nothing. If your account can't be read, setup carries on without
  it.

`bromigos lab provision --ssh …` asks the same question when it runs in a terminal. Add
`--no-account-keys` to skip it. To manage the keys on your account, go to
account.bromigos.org › SSH keys.

### What you get

Apply starts Caddy, Netdata, restic backups and Homepage, plus Prometheus, Grafana, Loki
and Alertmanager.
Caddy listens on the box itself at first. Forward it to your desktop, then open
`http://localhost:8080` in your browser. Netdata is under `/netdata/`.

```bash
ssh -L 8080:127.0.0.1:80 <user>@<host>
```

After health checks pass, provisioning connects the lab console and runs the doctor.
Run `bromigos lab` to see it, or `bromigos lab doctor` to check it again.
Monitoring is connected automatically. Grafana has starter dashboards for nodes,
Kubernetes, GPUs and apps. Its admin password is encrypted with your other credentials.
GPU drivers and new storage arrays still need an administrator.

### Set it up by hand

The guided setup runs the same commands you can run yourself. Install Ansible, sops and
age on your desktop first. The box needs Python 3, an SSH key login and passwordless
sudo. Check the SSH host key before you accept it.

```bash
ssh-copy-id <user>@<host>
ssh <user>@<host>
age-keygen -o <age-key-file>
```

Keep the age key file safe. Use the public key printed by `age-keygen` below. Choose an
existing backup destination on the box. A second disk or a mounted NAS share is better
than the disk being backed up.

```bash
bromigos lab provision --repo <lab-folder> --ssh <user>@<host> \
  --preset core --backup-path <backup-folder> --age-recipient <age-public-key>
```

The command reads the box and generates your own lab Git repository. It lists services,
ports, RAM and disk needs, and the hardware it found. Notes below the list warn about a
missing GPU driver or backups on the system disk. Review and commit the files before you
apply them.

```bash
bromigos lab provision apply --repo <lab-folder>
```

Apply waits for you to type `yes`.

To let other machines on your local network reach it, add
`--listen-address <local-network-address>` to the plan. Public addresses are refused. Add
`--domain <lab-dns-name>` to the plan for local HTTPS. Point that name at the box and
trust Caddy's local certificate authority on machines that open it.

### Kubernetes, Argo CD and Vault

To add Kubernetes, Helm, Argo CD and Vault, commit the current repository, then generate
an Advanced plan. Supply the Git URL where you will publish this repository.

```bash
bromigos lab provision --repo <lab-folder> --ssh <user>@<host> \
  --preset advanced --backup-path <backup-folder> --age-recipient <age-public-key> \
  --git-url <your-lab-git-url>
```

Review, commit and publish the new files at that URL. Then run apply again. Monitoring
moves to Kubernetes. The old monitoring containers stop, and their volumes stay for
recovery; historical data is not copied into the new volumes. Argo CD keeps
its applications in sync with the repository. You can reach its web page with a
Kubernetes port forward; its service stays inside the cluster.

Vault shows five recovery shares once, directly in your terminal. Save all five in your
password manager before you type `stored`. Any three can unseal it. You also choose an
operator password. Generated service passwords go into Vault. Its initial root token is
revoked after setup. Without Vault, passwords are encrypted with sops and age in your
lab repository.

Automatic unseal is a separate choice. Type `yes` only if you want three recovery shares
stored in a Kubernetes Secret. Cluster administrators can read them. Keep all five in
your password manager even if you choose this option.

### An existing cluster

For an existing cluster, install Helm and kubectl on the desktop too. Replace `--ssh`
with `--kubeconfig <file> --context <context>`. Choose the context explicitly. Vault needs
a default storage class. Core needs an existing backup volume claim in `lab-core`, named
by `--backup-path`. Its web services stay inside the cluster. The plan lists the GPUs
that the cluster's node labels report.

### Change the selection

Use `--custom` for the terminal checklist. The dashboard's **Provision** tab has the same
service tree and gives you the command for your selection. To change one service:

```bash
bromigos lab provision add vault --repo <lab-folder>
bromigos lab provision remove restic --repo <lab-folder>
```

Commit the repository before changing its plan. These commands only prepare a new plan.
Apply still needs your `yes`. Removing a selection leaves its running service and data
in place. Repeating apply preserves backup passwords and Vault's recovery shares.

## Choosing what a server runs

A bromigOS Server can set itself up. When you install it, you pick its jobs (the roles:
Lab node, Storage, Home services, Media, Game server, or Just a server), and the installer
ticks the items each job needs. You can untick anything, or tick more. The server installs
them the first time it starts, and the welcome tour shows the progress.

The items come in groups:

| Group | What's in it |
|---|---|
| Lab core | Kubernetes (k3s), Argo CD, Vault (OpenBao), External Secrets, monitoring (Prometheus and Grafana), backups, Caddy, the Lab board (this server's own page) |
| AI | VECTOR's lab bridge, the LiteLLM gateway, model serving (Ollama or vLLM) with the models for your graphics card, voice, the Creation studio (ComfyUI: images, video loops and 3D models) |
| Network | Your lab's private network, ad blocking (AdGuard Home) |
| Storage | Windows and Mac shares, Linux shares, an S3 bucket server, a backup place for other machines |
| Games | Pelican's panel, a Wings game node, a Minecraft server |
| Home apps | Photos (Immich), passwords (Vaultwarden), documents (Paperless-ngx), home automation (Home Assistant), file sync (Syncthing), uptime checks (Uptime Kuma) |
| Media | Your media library, Jellyfin, Plex, Navidrome, Audiobookshelf, requests (Seerr), the library automation, downloaders, a VPN for downloads, YouTube, the Den TV hookup |
| BRODEC | This server on BRODEC, on your phone |

Each item shows what it does when you hover over it, what it downloads, the ports it
opens and the memory and disk it needs. The list adds up the memory and disk for you and
says plainly when something won't fit, such as model serving on a server with no graphics
card. When an item needs another one, that one is ticked too, and the list says why.

Most items download something. Without a network, the server installs what it can and
waits for the rest. Nothing is lost if it restarts in the middle: it carries on.

Most apps don't update by themselves yet. The ones that run as containers (photos,
documents, home automation, the media apps) stay at the version they were installed with.
The few that are system packages, such as passwords (Vaultwarden) and file sync
(Syncthing), update with the server's nightly update. Each app keeps its data in
`/srv/apps`, on the server's data disks when it has them
([bromigOS Server](server.md#where-your-apps-keep-their-data)).

To change what a server runs later, run the same command on the server (below).

### Media

The Media items are tools for media you own or have rights to. bromigOS doesn't set up any
sources: no indexers, trackers or sites are configured, anywhere. You add the ones you have
access to in Prowlarr ("Open Prowlarr" in the setup).

The Media role ticks Jellyfin, requests (Seerr), the library automation (Sonarr, Radarr,
Lidarr, Bazarr, Prowlarr, Recyclarr, Unpackerr, Autoscan) and the Den TV hookup. The
downloaders and the VPN are never ticked for you.

- **The media library** is one folder tree every media app shares: on this server (under
  `/srv/media`, on its data disks when it has them) or on a NAS share. Its audio language (English unless you change it) and
  "Prefer dual audio" set the quality rules in Sonarr and Radarr.
- **Jellyfin** is recommended: it's free and needs no account. **Plex** needs a Plex account.
  Its basic use is free; some features need a paid Plex Pass.
- **Downloads.** SABnzbd downloads from a Usenet provider, qBittorrent is a torrent client,
  and slskd is a Soulseek client. Downloads are filed by category for Sonarr, Radarr and
  Lidarr, in the library's `downloads` folder.
- **The VPN for downloads** (Gluetun) sends the downloaders' traffic through your VPN
  provider, and only through it: if the VPN drops, they go offline.

Some items need an account with a company. bromigOS isn't linked to any of them, and their
prices change; at the time of writing, roughly:

| Account | What it's for | Roughly |
|---|---|---|
| A VPN provider (Private Internet Access, Proton VPN, Mullvad, …) | Hides your downloads behind the VPN's address | $2 to $12 a month |
| A Usenet provider | The servers SABnzbd downloads from | $3 to $15 a month |
| Plex | Signing in to Plex; Plex Pass for its paid features | Free, or a few dollars a month for Plex Pass |
| Soulseek | slskd's network | Free |

Private Internet Access and Proton VPN support port forwarding, which works better for
torrents. Mullvad stopped offering port forwarding in 2023.

**Den TV.** With the Den TV hookup, this server announces its Jellyfin and Plex on your
local network, so your bromigOS desktops can add them to Den TV and cast from them.

### Where your keys live

Servers need passwords and keys: your VPN login, your Usenet provider's, the backup
password, the keys the media apps use to talk to each other. You never manage them by hand.
The ones nobody needs to type are made for you, each one random and different. The ones you
type, such as your VPN password, are saved the moment you type them. None of them is ever
written into a settings file, a log or the installer's answer file.

The installer asks where to keep them:

- **On this server.** Encrypted with the server's TPM chip and its own key. You get a
  recovery key, as text and a QR code, and a recovery bundle to download. Keep the recovery
  key in your password manager or on paper: with it, a new or repaired server gets every key
  back.
- **In your lab's Vault.** An existing Vault or OpenBao. This server gets its own policy and
  its own folder there, and can read nothing else.
- **In a new Vault on this server**, when you start a new lab with the Vault item. It's
  OpenBao, compatible with HashiCorp Vault. The welcome tour shows its unseal keys once: save
  them.
- **In your lab repository**, encrypted with sops and your age key, for labs kept in Git.

The last screen says how many keys were stored and where, and how to get them back.

### For power users

**The command.** The installer and the welcome tour call this on the server; you can too:

```bash
bromigos lab provision --local --roles media,storage --plan
bromigos lab provision --local --select jellyfin,seerr,backups --plan --json
sudo bromigos lab provision --local --from-answers /var/log/bromigos/install-answers.toml --apply
bromigos lab provision --check gluetun
```

- `--plan` shows what each item installs, its services, ports, memory, disk and downloads,
  and which items need the internet. Nothing changes. `--json` gives the same as data.
- `--apply` installs. It prints progress lines: `::stage PCT words`, `::item ID STATE`
  (`waiting`, `downloading`, `installing`, `done`, `failed`, `skipped-offline`),
  `::note ID words` and `::error ID words`. It waits for a network for the items that need
  one; `--no-wait` stops instead, with exit code 75. Running it again changes only what's
  new.
- `--select` names items; without it, `--roles` (or the answer file's roles) choose.
  `--lab new|join|none` says whether this server starts a lab, joins one, or stands alone.
  `--preset core|advanced` is the remote setup's Core or Advanced, as items.
- `--set ITEM.FIELD=VALUE` sets a setup field, such as `--set gluetun.provider=mullvad`.
- `--check ITEM` tests one item live: the VPN's connection, the Usenet server's sign-in, or
  that the item's services run.

**The answer file.** The installer writes `/var/log/bromigos/install-answers.toml`:

```toml
[server]
roles = ["media", "storage"]
lab = "join"                         # new | join | none
lab_join = { bundle = "/path/to/join-bundle" }    # or { pair = true }
provision = ["jellyfin", "seerr", "gluetun", "qbittorrent"]
models = []                          # ids from the plan's model suggestions

[server.settings.gluetun]
provider = "pia"
username = "p1234567"
password = { secret = "vault:kv/bromigos/servers/media-box/gluetun/password#value" }
```

A secret field is always a reference, never the value: `local:NAME`,
`vault:MOUNT/PATH#FIELD`, `sops:NAME` or `bitwarden:ITEM#FIELD`. A plain value is refused.
Without `provision`, the roles choose.

**The keys.** `bromigos lab secrets` manages them: `status`, `list`, `set NAME` (reads the
value from standard input), `generate NAME`, `rotate NAME` (a new value, and the services
using it restart), `recovery`, `test`, `policy`, `scan FOLDER` and `import-bitwarden`.
Keys are named `ITEM/FIELD`, such as `gluetun/password`.

**The lab's Vault policies.** A change to the lab's Vault policies, such as a company joining
the connections receiver, is merged in the lab repository first and then applied by an owner
with `bromigos lab vault apply TAG` (`connections`, for example). It runs the lab's own
playbook with your Vault login: its check first, then, with `--apply`, the playbook and the
check again. The tag must be one of the playbook's own. The token is never shown.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#the-labs-vault-policies)

**A company's egress CA.** A company's egress proxy needs its CA and proxy token in Vault
(`secret/homelab/arc/egress/COMPANY`). An owner makes them with
`bromigos lab egress-ca COMPANY --apply`, or adds names with `--recertify --apply`. It runs
the lab repository's own script with your Vault login. Without `--apply`, it says what it
would write. It never shows a key or a token, and never replaces an entry with a new key.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#a-companys-egress-ca)

**The key to the lab's backups.** An encrypted backup is for the day the lab and its Vault
are gone, so its key can't live in either. The lab's owner makes it once, with
`bromigos lab recovery-key`, in a terminal of their own. It shows the key once. Save it in
your password manager and on paper, then type its last characters back to show you have it.
The command keeps no copy. It prints a public key, which goes into the lab repository:
anyone may see that one. `--second` makes another key for the same backups, to keep in
another place, so a lost key isn't a lost backup. It never replaces a key unless you ask
twice.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md)

**The key for a frozen machine's outlet.** When a lab machine freezes or stays off after a
power cut, the lab's gateway can switch its outlet off and on. For that it needs the network
controller's key. The lab's owner puts it there once with `bromigos lab power-key --apply`,
and again when that key changes. It goes from the lab's Vault to the gateway and is never
shown. Without `--apply` it only checks.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md)

**An app's earlier version, by hand.** When an app's newest version is broken and you can't
repair it through your lab's repository, `bromigos lab rollback APP` lists the earlier versions
your cluster still has. With `--apply` it runs the last different one again, and Argo CD leaves
the app alone meanwhile. No update reaches the app until you hand it back with
`--resume --apply`, so do that once the repair is in the repository. The lab doctor reminds you.
For an app made of several parts, such as your own Git server, `--all` puts every part back at
once to what ran before its newest commit came, reading only the cluster, so it works while that
server is down. A database's program always stays as it is. While your own Git server can't be
used, `bromigos lab argo-source github --apply` has every app read GitHub's copy at the commit it
last ran, and `bromigos lab argo-source back --apply` returns them once the server is there again.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#an-apps-earlier-version-by-hand)

**Your computer as a lab worker.** When your workstation is a node of your lab's cluster, the
lab may run its work on it. `bromigos lab worker off` stops new work coming to it (`--drain`
also moves what runs there now), `bromigos lab worker on` lets work in again, and
`bromigos lab worker toggle` flips it. `bromigos lab worker` alone says which it is, read from
the cluster.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#this-computer-as-a-worker)

**Jobs only you can do.** Some changes in your lab need your own sign-in, such as making a
backup key. Your lab's repository can keep them as a list, and `bromigos owner-steps NAME`
goes through it with you:

- It shows every step first, with what it's for, and signs you in once.
- Each step then shows what it would change, and asks. Nothing changes without your yes.
- A step that fails, or that you say no to, doesn't stop the others.
- Ctrl+C stops at any point. Steps that aren't done yet stay as they are.

At the end it says what is done, what isn't, and why. Type the same command again to go on with
what is left.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#the-owners-steps)

**The gateway's keys.** A new key for the lab's model gateway, named in the lab repository's
`helm/litellm-wrapper/files/managed-keys.yaml`, is made by an owner with
`bromigos lab gateway-keys --apply`. It runs the lab's own playbook with your Vault login,
from the lab repository's current master. The new key's value goes into Vault first, and
the key is made with it, so a run that stops halfway is finished by running it again. Without
`--apply`, it lists which keys it would make or update. With it, it checks again that every
key is there by its alias. It never shows a key.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#the-gateways-keys)

To replace a key your own computer uses, such as ghost's, run
`bromigos lab gateway-keys --rotate NAME --apply`, put the new one to use
(`bromigos ghost setup --no-tickets`, then `ghost run "Say ok"`), then `bromigos lab gateway-keys --retire NAME --apply`.
The old key works until that last step.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#a-new-value-for-a-key)

**The gateway's LAN names.** A new LAN name for a lab app, in the lab repository's
`ansible/inventory/group_vars/gateway.yml` (`nginx_services:`), reaches the gateway when an
owner runs `bromigos lab router --apply`. It runs the lab's own playbook with your Vault login
and the lab's kubeconfig, and puts the names and the wildcard certificates on the gateway.
Without `--apply`, it lists which LAN names it would add or change. With it, it checks again
and asks the gateway's DNS for every name. It never shows a key.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#the-gateways-lan-names)

**A provider's key.** A key only a person can get, from an outside provider's sign-up (the
GIF provider BRODEC uses, for one), goes into the lab's Vault with
`bromigos lab keys set NAME --apply`. It asks for the key without showing it, stores it
where the lab's service reads it, with your Vault login, and reads it back. `bromigos lab
keys` lists the ones the lab names. Without `--apply`, it only checks.
[docs/lab.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab.md#a-providers-key)

- On this server, they're systemd credentials in `/etc/credstore.encrypted/`, encrypted
  with `systemd-creds` and its default key (the TPM2 chip and the host key). Host services
  read them with `LoadCredentialEncrypted=`. Containers read them as files in
  `/run/secrets/`, through Podman's shell secret driver, which decrypts the same way.
- With a Vault, they're under `kv/bromigos/servers/<hostname>/` (or the lab's own layout
  when it has one), and the server signs in with its own AppRole.
- The Gluetun container gets `VPN_SERVICE_PROVIDER`, `VPN_TYPE`, `OPENVPN_USER` and the
  password as `/run/secrets/openvpn_password` (Mullvad: the WireGuard key as
  `/run/secrets/wireguard_private_key` and `WIREGUARD_ADDRESSES`).
- The media apps' ports: Jellyfin 8096, Seerr 5055, Sonarr 8989, Radarr 7878, Lidarr 8686,
  Bazarr 6767, Prowlarr 9696, SABnzbd 8085, qBittorrent 8081 (torrents on 6881), slskd 5030.

**The catalogue.** The items are in `/usr/share/bromigos/lab/provision-catalogue.toml`, and
their Podman Quadlet templates in `/usr/share/bromigos/lab/quadlet/`. To add an item, add an
`[[item]]` with its group, name, one-line description, hover hint, icon, needs, ports,
requirements and how it installs (`pacman`, `quadlet` or `step`), pin its images by digest,
and add its template folder. The file's header describes every key.
[docs/lab-provision.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab-provision.md#the-local-target)
has the details.

## Creating a cluster

Prepare a cloud-init template on Proxmox, or a qcow2 cloud image and an existing
file-backed pool on a libvirt host. Include Python and the QEMU guest agent. Libvirt
also needs its Python bindings, `qemu-img` and `cloud-localds`. Local libvirt access
must already work; the provisioner never runs desktop sudo.

Allow TCP 6443 from nodes to servers, UDP 8472 between nodes, and TCP 10250
between nodes for metrics. Three-server clusters also need TCP 2379–2380 between
the servers. Keep these ports inside your lab network. See the upstream
[k3s network requirements](https://docs.k3s.io/installation/requirements#networking).

Write a cluster specification. It names the provider, storage pool, bridge or network,
VM CPU, RAM, disk, static address, public SSH key, and node role. Choose one or three
`server` nodes and any `worker` or `gpu` nodes. GPU images need prepared NVIDIA drivers
and the container runtime. The full format and bounded Proxmox token permissions are
in the [infrastructure reference](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab-infrastructure.md).

```bash
bromigos lab provision cluster --repo <lab-folder> --spec <cluster-json>
bromigos lab provision apply --repo <lab-folder>
```

The first command reads storage and generates the plan. Enter provider credentials
only in its hidden prompt. Review the VM sizes, free space and RAID health, then commit
the lab repository. Apply refreshes inventory and waits for `yes`. It creates only
named VMs owned by this plan. It joins the cluster and checks that its nodes are Ready.
Three control planes on one hypervisor still share that host's failure risk.

`storage_class` chooses Kubernetes volumes. `volume_path` chooses the local-path
folder. `nas` can name an existing NFS export for other workloads. Monitoring needs
local or block storage. No command creates RAID arrays, ZFS pools or NAS shares.
Unknown redundancy is shown as a warning.

To grow or shrink the cluster:

```bash
bromigos lab provision add-node --repo <lab-folder> --role worker --on <provider>
bromigos lab provision add-node --repo <lab-folder> --role gpu --node-spec <node-json>
bromigos lab provision remove-node <worker-name> --repo <lab-folder>
```

Adding a node prompts for its resources or reads the node file. It shows the new plan
and requires `yes` before allocating anything. Removal drains the worker first.
Workload protection or local pod data can block the drain. Deleting the VM disk needs
a second answer naming it. Control-plane removal is refused.

To inspect storage and manage an owned VM:

```bash
bromigos lab provision storage list --repo <lab-folder>
bromigos lab provision vm list --repo <lab-folder> --on <provider>
bromigos lab provision vm console --repo <lab-folder> --on <provider> --name <vm-id-or-name>
bromigos lab provision vm snapshot --repo <lab-folder> --on <provider> \
  --name <vm-id-or-name> --snapshot-name <snapshot>
```

The VM command also accepts `start`, `stop` and `delete`. Changes ask for its ID or
name. Shutdown is graceful. Console info returns a link or command. It opens no window.
KVM snapshots need a stopped VM. Pool support determines Proxmox snapshot support.
For a VM still listed as a cluster node, use `remove-node` before deletion. The VM
command refuses to bypass its drain.

The Provision tab has repository and specification fields, a plan view, node actions,
storage inventory and owned VM commands.
Commands keep their prompts in your terminal. The capacity card proposes a worker or
GPU node after fifteen minutes of pressure or resource-starved pending pods. VECTOR,
the desktop AI assistant, can read the same proposal. Neither creates a VM automatically.

Every plan includes monitoring. Kubernetes uses kube-prometheus-stack and Loki.
A single box uses Prometheus and node_exporter, Grafana, Loki and Alertmanager.
Health probes cover the installed web services. Starter alerts cover node loss, disk
space, crashloops, certificate expiry and stale backups. Monitoring stays private.
Use SSH forwarding for box endpoints, or Kubernetes port forwarding for cluster services.
Grafana listens on port 3001 on a box and port 3000 inside the cluster.

## Setting up agents

To set up Hermes Agent or OpenClaw, choose them in the Provision tree or terminal
checklist. They use an existing LiteLLM, Ollama or vLLM endpoint. The URL must be reachable
from your target and include `/v1`. For Hermes or OpenClaw on the same Linux box as
the model server, use `http://lab-model-host:<port>/v1`. You need an age public key to encrypt credentials
collected during planning. Keep its private identity available for apply.

```bash
bromigos lab provision --services hermes openclaw --ssh <user>@<host> \
  --repo <folder> --age-recipient <age-public-key> --llm-url <model-url>
```

The prompts let you choose a model, profile, memory tools, messaging channels and
connectors. Enter the model ID served by your endpoint. API keys and bot tokens use hidden
prompts. Telegram and Discord are off unless you choose them. Each needs numeric allowed
user IDs. Shell and file tools stay disabled.

Review and commit the generated repository, then apply it:

```bash
bromigos lab provision apply --repo <folder>
```

Apply installs containers, keeps their memory and session disks, stores credentials in
Vault when present, and checks their health. Without Vault, credentials stay encrypted
with sops and age in your repository. The Agents card in `bromigos lab` shows health,
model, gateways, connectors and activity metadata. It never shows message text or tokens.
Host API ports bind to loopback. Cluster services stay inside the cluster.

NVIDIA NemoClaw has an experimental host plan in the picker. It creates an OpenClaw sandbox on a Linux Docker
host through NVIDIA OpenShell. This slice keeps its messaging off and refuses a
cluster-only target. It never recreates an existing sandbox. See the
[agent installer notes](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab-agents.md#nemoclaw-boundaries) for these limits.

In the media library, `p` opens **Play on den TV**; `P` changes the quality profile.
Pick a screen, show, season and episode, a movie or a downloaded YouTube video.
See [Play something on a den screen](media.md#play-something-on-a-den-screen).

### Services your agents could use

bromigOS comes with a catalogue of outside services an agent could use, such as Stripe,
Notion or GitHub. It tells you what each one needs before you set anything up.

```bash
bromigos lab connectors                  # what's on offer, by category
bromigos lab connectors search stripe    # find a service by name
bromigos lab connectors show printify    # what one service needs
```

There are two kinds. A *one-click connector* has a server of its own that an agent
connects to. `show` prints its address and whether it needs nothing, an API key or a
sign-in in your browser. A *key platform* is reached through its API with a key you make
on its site. `show` prints the name of the variable the key goes in, a link to its
documentation, and notes on using it.

`bromigos lab connectors list --all` adds the services bromigOS can't offer yet, and says
why. Each command takes `--json`.

The file's format and how it's made are in
[the connector catalogue](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab-connectors.md).

### Give an agent a service

Hermes Agent and OpenClaw can use the one-click connectors that need nothing or an API
key. Hermes Agent can also use Notion, which you sign in to (see below). Name them when you set the agent up, by the ids `bromigos lab connectors` prints:

```bash
bromigos lab provision --services hermes --ssh <user>@<host> \
  --repo <folder> --age-recipient <age-public-key> --llm-url <model-url> \
  --connectors context7 tavily
```

If you leave `--connectors` out, the prompts ask for them. For a connector that needs a
key, a hidden prompt asks for the key. It's encrypted with your other credentials and
reaches the agent the same way. Then review, commit and apply as above.

The agent gets those services' tools and nothing else new. `bromigos lab connectors show
<id>` says whether an agent can be given a service, and whether your lab's plan already
gives it to one. You can choose up to eight.

Some services can spend money or contact people. Stripe can take payments and issue
refunds. Zapier and Composio can send email and messages from the apps you connect to
them. Planning refuses such a service and says what it can do. To give it to the agent
anyway, name it again:

```bash
bromigos lab provision … --connectors zapier --allow-acting zapier
```

Hermes Agent asks before a service's tool changes anything. In Telegram or Discord, the
chat gets an approval prompt, and the tool doesn't run if nobody answers within five
minutes. Tools that only read run without asking. To let one service's tools run without
asking, add `--trust-connector <id>`. OpenClaw can't ask first: it runs a chosen service's
tools without asking.

To change an agent's services later, plan again with a new `--connectors` list. To take
them all away, pass `--connectors` with nothing after it.

#### Services you sign in to

Hermes Agent can also use Notion, which needs you to sign in:

```bash
bromigos lab provision … --services hermes --connectors notion
```

While you plan, your browser opens Notion's sign-in page. Sign in with your own account
and allow access. The browser then says you can go back to the terminal. Nobody else's
account is used, and bromigOS never sees your password. The sign-in is encrypted with your
other credentials and reaches the agent the same way. The agent keeps it fresh by itself.

If you take access away at Notion, or the agent's data is wiped, sign in again:

```bash
bromigos lab provision … --connectors notion --sign-in-again notion
```

More services that need a sign-in join one at a time, as each is tested.

> **Planned.** Services reached with an API key alone can't be given to an agent yet.
> OpenClaw can't be given a service you sign in to yet. NVIDIA NemoClaw is given none.

What the agent's settings get, and where a key is kept, are in the
[agent installer notes](https://github.com/bromigos-org/bromigOS/blob/main/docs/lab-agents.md#connectors).
