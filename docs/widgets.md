# Panels (widgets)

The panels, which most people call widgets, are small dashboards on the desktop. They sit
above the animated background and below your windows. They start on the primary monitor,
and you can drag each one onto any monitor. Each shows real readings only, and every part
you can hover over explains what it is and what a click does.

This page covers what each panel shows and how to configure it. The manual's
[Panels](../manual/src/panels.md) page is the user's guide. The code is described in
[widgets/README.md](../widgets/README.md), and the package is `bromigos-widgets`.

<img src="images/panels-cinder.webp" width="600" alt="The panels in the Cinder colour
theme: CPU and memory, network traffic, disk usage, recent projects, the weather and a
list of shortcuts, in ember orange">

<!-- site:panels -->
## The panels

| Panel | Shows | On by default |
|---|---|---|
| `system` | CPU and threads, a load waterfall, memory, video memory, the GPU, uptime | Yes |
| `network` | The interface, a traffic scope, and a latency radar to the hosts you list | Yes |
| `storage` | The mounted filesystems and how full they are | Yes |
| `workbench` | Your recent Git repositories and most-visited folders | Yes |
| `notes` | Field notes, a notepad that saves as you type | Yes |
| `shortcuts` | Every key binding, read from Hyprland | Yes |
| `weather` | The forecast for a place you choose ([below](#weather)) | No |
| `connections` | Network connections, Wi-Fi and VPNs ([below](#connections)) | No |
| `lab` | Your homelab at a glance, and any panels you declare ([homelab.md](homelab.md)) | With `bromigos-homelab` and a configured homelab |
| `gpu` | The graphics card: load, video memory, temperature, power, and which programs use it ([below](#gpu)) | No |
| `updates` | Updates waiting, what needs a restart, and your last updates with their snapshots ([below](#updates)) | No |
| `ghost` | ghost, the coding agent: whether it's installed, its version, and your recent projects to start it in ([below](#ghost)) | No |
| `vector` | VECTOR's state, his emergency switch, his recent actions and his pull requests ([below](#vector)) | No |
| `ci` | CI & PRs: the build-status board for the repositories you list ([below](#ci--prs)) | No |
| `shift` | The shift: a company's sessions by who moves next, from the session store ([shift.md](shift.md#on-the-desktop)) | No |
| `flow` | Flow: every company's work on its line, queued to live, with the checks running now and the runner sets ([shift.md](shift.md#flow)) | No |
| `github` | Your GitHub feed: notifications, reviews, your repositories ([below](#github)) | No |
| `gitlab` | Your GitLab merge requests, to-dos and pipelines ([below](#gitlab)) | No |
| `calendars` | Today's and the coming days' events from ICS calendars ([below](#calendar)) | No |
| `nowplaying` | What a media player plays, with its cover, the controls and a visualizer ([below](#now-playing)) | No |
| `spotify` | Your Spotify account: what plays on any device, the queue and recent tracks ([below](#spotify)) | No |
| `twitch` | Your Twitch channel, and the channels you follow that are live ([below](#twitch)) | No |
| `youtube` | A channel's latest videos, and whether it's live ([below](#youtube)) | No |
| `discord` | Who's online in a Discord server ([below](#discord)) | No |
| `labjobs` | The lab job queue: what runs, what waits and why ([below](#the-homelabs-widgets)) | No. Offered with `bromigos-homelab` and a configured homelab |
| `solar` | Solar now: what the roof makes, what the house uses, the grid and batteries ([below](#the-homelabs-widgets)) | No. Offered when a homelab source provides energy |
| `games` | Your homelab's game servers: up or down, and who's playing ([below](#the-homelabs-widgets)) | No. Offered when a homelab source provides games |
| `photos` | Photo backup: "Last photo backed up:" and when, from Immich ([below](#the-homelabs-widgets)) | No. Offered when a homelab source provides photos |
| `alerts` | The homelab's firing and pending alerts, worst first ([below](#the-homelabs-widgets)) | No. Offered when a homelab source provides alerts |
| `media` | The den TV's now and next, and a media server's continue watching and recently added ([below](#media)) | No. Offered with a Jellyfin or Plex source, or a den TV channel |

## Show or hide a panel

Each panel has a key. Super+W hides and restores the visible set. Super+S, Super+N, Super+D,
Super+B and Super+F toggle the system, network, storage, workbench and notes panels. The
manual's [Keys](../manual/src/keys.md) page has the full list.

From a terminal:

```bash
bromigos-widgets toggle <name>     # show or hide one panel, or all
bromigos-widgets show <name>       # show one panel, or all; never hides
```

`show` and `notes` start the panels first if they aren't running. The app launcher's
Desktop Panels entry runs `show all`.

A panel's key shows or hides it until you log out. To choose which panels start with
your session, use edit mode, Settings › Widgets or `bromigos panels show|hide <name>`.

To look at a panel without the desktop, draw it offscreen:

```bash
bromigos-widgets render <name> out.png
```

## Edit mode

Edit mode lets you arrange the panels on the desktop itself. To start it, do any of
these:

- press Super+Alt+W;
- right-click a panel (FIELD NOTES: its header);
- choose **Edit widgets** in the menu (Super+Space);
- click **Edit on the desktop** in Settings › Widgets;
- run `bromigos panels edit`.

<img src="images/edit-mode.webp" width="600" alt="Edit mode: the panels framed on the
desktop, NETWORK picked with its size and place on its frame, and the tray with the widget
gallery on the right">

The panels come up above your windows and keep updating. A frame and a name mark each
one, on every monitor, and the widget gallery opens beside them in a tray you can drag
aside. The tray opens on the monitor you're using.

| To | Do this |
|---|---|
| Move a panel | Drag it. It snaps to an 8 px grid and to the other panels' edges, and a guide line shows what it lined up with. Hold Ctrl to place it freely. |
| Put a panel on another monitor | Drag it over the monitor's edge, or pick it and choose the monitor in the tray's **Monitor** list. |
| Resize a panel | Drag a corner. Each panel has its own smallest and largest size. |
| Hide a panel | Click its ×, or pick it and press H. |
| Show a hidden panel | Flip its switch in the tray. It goes back where it was, or to a free spot if that's taken. **Add to desktop** always finds it a free spot. |
| Pick a panel | Click it, or press Tab and Shift+Tab. |
| Nudge the picked panel | The arrow keys move it 1 px, or 10 px with Shift. Ctrl and an arrow resizes it. |
| Move between the panels and the tray | F6 |
| Undo or redo | Ctrl+Z, Ctrl+Shift+Z, or the tray's buttons |
| Go back to bromigOS's layout | **Reset…** in the tray, then **Reset**. Ctrl+Z undoes it. |
| Save and leave | Esc, **Done**, or Super+Alt+W again |
| Leave without saving | **Cancel**. Everything goes back as it was. |

Saving writes `layout.json` (see [below](#place-the-panels)) with every panel's place,
size and whether it's on. A panel that a bigger monitor left off the screen comes onto it
when edit mode starts, so you can reach it.

Why not just Alt and a drag? Hyprland uses Alt+drag (or Super+drag) to move windows, and
catches the drag before a panel sees it. A panel also never learns that a key is held
while it doesn't have the keyboard. Edit mode takes the pointer and the keyboard for as
long as it's on, so a plain drag works.

### More than one monitor

Each panel can sit on any monitor. Drag it over a monitor's edge and it goes onto that
monitor. The tray's **Monitor** list, shown when there's more than one, does the same for
the picked panel.

A panel remembers its monitor by the monitor's make, model and serial number, so it finds
the monitor again on another port. When a monitor doesn't report those, the panel goes by
the port's name, such as `DP-1`.

When you unplug a monitor, its panels move to the primary monitor. Each goes to its own
place there if that's free, and to a free spot if not. Its place on the unplugged monitor
is kept, even if you save in edit mode meanwhile, and it goes back when you plug the
monitor in again. If you move it by hand while it's on the primary, it stays where you put
it.

Switching off the primary monitor works the same way, even when it's your only one. While
it's off, Hyprland puts a stand-in output in its place, which is often smaller. The panels
show inside the stand-in for the time being, and `layout.json` keeps their real places,
even if you save in edit mode meanwhile. When the monitor comes back it's the primary
again, and every panel goes back exactly where it was. If you plug in a different monitor
instead, each panel keeps its place when that fits, and moves in from the edge just enough
when it doesn't.

A panel you never put on another monitor goes on the primary monitor
([desktop.md](desktop.md#what-goes-on-which-monitor)). `bromigos panels monitor <name>`
puts every panel on one monitor and forgets each one's own.

## The widget gallery

The widget gallery lists every panel there is, including hidden ones. It's in three
places: edit mode's tray, the Widgets tab of the Customize window (`bromigos customize
--tab widgets`, or Ctrl+Tab from the theme switcher), and Settings › Widgets. Its sections
are:

- **On your desktop:** the panels that are on;
- **Built in:** bromigOS's panels that are off, and the homelab's;
- **Installed extensions:** panels from extensions you installed with `bromigos ext`;
- **Your own:** panels from your plugin folder.

Each card shows a picture of the panel, its name, what it shows, who made it and what it
reads. It has an on/off switch, **Add to desktop**, and **Settings…** for a panel with
settings of its own, such as the weather's place. Search finds a panel by any of those
words, and the category buttons narrow the list. There's a button for each category the
widgets declare: bromigOS's System, Network, Homelab, Media, Notes and Fun when a widget is
in them, then any other a widget names. Each button's hint says how many widgets it holds.
`gallery.categories()` in `widgets/gallery.py` makes the list for all three galleries.

**Install from URL** installs a widget from any git repository, or a folder on this
machine. It shows the widget's name, its maker and licence, what it reads, whether it runs
code and what it may reach, before anything is installed. **Install** is your approval
([extensions.md](extensions.md#trust-and-approval) says how it's recorded). In edit mode,
the tray's **Install from URL…** saves, leaves edit mode and opens it in Settings.

**Get more widgets** browses the community catalog, which `bromigos ext search --kind
widget` reads. Each entry shows its author, its licence, a link to its repository, and
whether it runs code. A widget always runs code. So **Install…** opens a terminal, where
`bromigos ext install` shows what the widget can do and asks you first.
[extensions.md](extensions.md) has the rules. **Uninstall** removes an installed one.

A panel tells the gallery about itself through a few class attributes. Writing your own
is in [plugins.md](plugins.md#what-the-gallery-shows).

<img src="images/customize-widgets.webp" width="600" alt="The Customize window on its
Widgets tab: a card for each panel with its picture, switch and size, under the category
buttons">

The Customize window shows the gallery as cards, like the themes beside it. **Arrange on
the desktop** closes it and starts edit mode. A widget you installed or made has
**Remove**: an extension's goes with `bromigos ext remove`, and your own plugin file goes
to the trash. bromigOS's own widgets can only be switched off.

From a terminal:

```bash
bromigos panels gallery           # every panel, with its words and where it sits
bromigos panels add weather       # turn one on, in a free spot
```

## Adding a widget

A new widget is one Python file. Where it goes says who it's for:

| For | Put the file in |
|---|---|
| bromigOS itself, built in | `widgets/plugins/<name>.py` in this repository. The package installs every file there. |
| Everyone, from the catalog | An extension (`bromigos ext new widget <name>`, [extensions.md](extensions.md)) |
| You alone | `~/.config/bromigos/plugins/widgets/<name>.py` |

The steps:

1. Write a `panels.Panel` subclass with `name` and `title`, and set `PANEL` to it.
   `tick()` reads the data every `interval` seconds, and `draw(cr, w, h)` paints it with
   the helpers in `widgets/draw.py`. Give each part a hover hint with `region()`.
2. Fill in what the gallery shows: `description`, `category`, `reads`, `min_size` and
   `max_size` ([plugins.md](plugins.md#what-the-gallery-shows)). Lay the panel out from
   the `w` and `h` that `draw()` gets, so any size in its range looks right.
3. If it needs something that may not be there, such as a configured source, give it an
   `available()` class method that says so. The gallery won't offer it until it is.
4. Set `LAYOUT = {"width": …, "height": …, "visible": False}` if it shouldn't appear
   until someone switches it on. Without a position, it finds a free spot.
5. Read real data only. When there's nothing to read, say so in the panel. For pictures,
   give `demo.py` steady made-up readings for it.
6. Draw it offscreen with `bromigos-widgets render <name> out.png` and look at it at its
   smallest and largest sizes.

To make bigger sizes worth having, give it [size classes](#size-classes).

The panels pick the file up within 2 seconds. It appears in the widget gallery under its
category, with its own picture, and edit mode can place and size it. Nothing else needs
to change: no list to add it to, no key, no layout entry.

## Size classes

A panel can have several sizes, each with a layout of its own: a compact readout, the
standard panel, and wider, taller or larger ones that show more. These sizes are its
*size classes*.

| Class | Meant for |
|---|---|
| `compact` | One reading at a glance |
| `standard` | The panel as it's usually seen |
| `wide` | More across: a longer history, a strip of hours |
| `tall` | More down: a longer list |
| `large` | More of everything, and room for bigger pictures |

In edit mode, a panel resizes freely inside a class. Between two classes it snaps to the
nearest one, so it's never at a size it has no layout for. The gallery's cards have a
size picker, and **Add to desktop** uses the panel's default class. A panel that fits its
content takes the height its content needs in that class (below).

bromigOS's panels have these:

| Panel | Sizes | What the bigger sizes add |
|---|---|---|
| `system` | compact, standard, large | Compact is one CPU ring with memory and the GPU. Large adds each thread's history, the whole CPU over time, every temperature and the busiest processes. |
| `network` | compact, standard, wide, large | Wide adds the last hour of traffic. Large adds who this machine is talking to, and every interface. |
| `storage` | compact, standard, tall, large | Tall lists every filesystem with its device, and the disks' reads and writes over time. Large puts rings across the top. |
| `workbench` | compact, standard, tall, large | Tall and large add each project's last commit and a fortnight of commits. |
| `shortcuts` | standard, wide | Wide sets the sections out in columns. |
| `weather` | compact, standard, wide, large | Wide is a strip of the next hours. Large adds the week ahead. |
| `connections` | compact, standard, tall | Tall lists every network in reach and the saved ones. |
| `lab` | compact, standard, large | Large adds a turning hologram of the lab's nodes, the holo deck's constellation. Reduced motion holds it still. |

FIELD NOTES has one size: a bigger pad shows more of your notes.

The bigger sizes read more only while they're shown. For example, SYSTEM lists processes
only when it's large, and NETWORK reads its connections only then.

To give a panel size classes:

1. Set `sizes` on your `Panel` subclass. Each class has a smallest and a largest
   (width, height) in pixels, and may have a third, the size it starts at. Without that,
   it starts at its smallest. No size may be in two classes, so keep their ranges apart.
2. Set `default_size` to the class it starts in.
3. In `draw(cr, w, h)`, ask which class you're drawing with `self.size_class(w, h)`,
   and lay out for it. Inside a class, lay out from `w` and `h`, because the user can
   make it any size in the class's range.
4. Draw each class offscreen, at its smallest and largest:
   `bromigos-widgets render <name> out.png --size <w>x<h>`.

```python
class MoonPanel(Panel):
    name, title = "moon", "MOON"
    sizes = {
        "compact": ((240, 120), (360, 180)),
        "standard": ((380, 172), (560, 260), (380, 172)),
        "large": ((640, 400), (960, 720)),
    }
    default_size = "standard"

    def draw(self, cr, w, h):
        top = D.frame(cr, w, h, self.title)
        if self.size_class(w, h) == "compact":
            ...                                # the disc and the percentage
        elif self.size_class(w, h) == "large":
            ...                                # the month ahead as a row of discs
        else:
            ...
```

A panel that declares no `sizes` has one class, `standard`, from `min_size` to
`max_size`, and simply gets the size the user chose. `tick()` can read what the last
draw used, so a panel can sample more only while it's large.

## Fitting to content

Some panels show lists that grow and shrink: LAB's services, ALERTS, CI's builds. A
fixed size cuts a long list off, and leaves a short one in a mostly empty box. So these
panels fit their content.

A panel that fits its content sets `fit = "content"`. LAB, ALERTS, CI & PRs, LAB JOBS and
GAME SERVERS do. Its `natural_height(width)` says how tall its content is at that width,
from its data now. By default the panel is drawn offscreen at its class's tallest size,
and its last line's bottom is the answer. A panel can work it out itself instead, as LAB
does.

That height is used in four places, always kept inside the panel's size class:

- **Layouts** give the panel the height its content needs.
- **Tidy up** does the same for each panel it moves.
- **Add to desktop** and the **size picker** start the panel at that height.
- **On the desktop**, the panel's frame shrinks to its content inside the room it was
  given. ALERTS with four alerts is a short panel. When none are firing or pending,
  it shows a compact all-clear message. LAB unfolds whole sections when its frame has
  room, then removes unused space below them.

The frame doesn't jump with every reading. It changes only when the height needed moves
by more than one row (24 px), at most once every 30 seconds, and never in edit mode. In
edit mode every frame fills the room it was given, so you arrange what's really reserved.

The running panels measure each one's heights once a minute and publish them in their
health file (`natural`). `bromigos panels layout apply` and `tidy` read them from there.
The picture tools measure them from demo readings.

A layout can turn this off for one widget with `fit = "fixed"`: it then gets its class's
start height.

### Never cut off

When a panel's content needs more room than its size allows, the panel folds what it
shows. It never cuts a section or a row in half.

LAB folds its sections in this order:

1. SERVICES becomes "34/36 UP" and only the services that are down or slow.
2. The node map becomes one small chip per node. Each node's readings are in its hover
   hint.
3. STORAGE POOLS becomes one summary line.

If it still doesn't fit, the node map and then SERVICES are left out. The summary strip
at the top always shows. Node names show in full when they fit, and always in the hover
hint. The node boxes wrap into rows so that each name fits.

Other panels stop a list at the last whole row and say how many more there are
("+12 MORE"), or fold a section to one line. CONNECTIONS, for example, folds its VPNs to
"1 UP OF 3".

`widgets/tests/test_fit_content.py` checks every built-in and plugin panel. It draws each
one with a big fixture at each class's smallest and start sizes:

- LAB with six nodes, 36 services in five groups and three storage pools;
- every other list grown to 20 rows: alerts, builds, events, jobs, and so on.

Nothing may be drawn past the panel's edges, and no row may be cut by a clip, unless the
panel scrolls. `widgets/tests/fitcheck.py NAME` runs the same check and prints what it
found. `draw.record()` collects what a panel draws for the check, and for measuring.

## Storage display names

STORAGE declares `display_names` as a list of `mount path = name` strings. It uses the
same settings form and file as other widgets, `~/.config/bromigos/widgets/storage.toml`:

```toml
display_names = ["/ = System", "/mnt/Work = Work"]
```

Matching uses the complete mount path. The first matching entry with a non-empty name
wins; malformed entries are ignored. An unmatched mount keeps its path as its name.
Names collapse whitespace onto one line. Entries with other control characters are ignored.
Names are drawn within the available space at every size. The full mount path stays in
the tooltip and file-manager action. Readings, grouping and mount configuration are
unchanged. The [manual](../manual/src/panels.md#storage-names) covers the settings form
and command.

## A widget's settings

A widget can have settings of its own, such as a place, a list of hosts or an account to
sign in to. It declares them, and bromigOS draws the form: the card's **Settings…**
button, in edit mode's tray and in Settings › Widgets, opens it. The values are saved in
`~/.config/bromigos/widgets/<name>.toml`, and the widget reads them again as soon as the
file changes.

1. List the fields in `settings` on your `Panel` subclass. Each is a dict:

   | Key | What it is |
   |---|---|
   | `key` | The name the value is saved under |
   | `label` | What the form calls it |
   | `kind` | `text`, `list`, `number`, `bool`, `choice`, `secret-signin` or `link` |
   | `default` | Its value until the user sets one |
   | `hint` | One line under it, saying what it's for |
   | `choices` | For `choice`: a list of `[value, label]` pairs |
   | `min`, `max`, `step` | For `number`: its range |
   | `provider` | For `secret-signin`: `github`, `gitlab`, `twitch` or `spotify` |
   | `page` | For `link`: the Settings page it opens, as `bromigos settings PAGE` names it. A `link` holds no value. |

2. Read a value with `self.setting("<key>")`. It's the field's default, then the panel's
   key in `layout.json`, then the user's file, last one wins.

```python
class TidePanel(Panel):
    name, title = "tide", "TIDE"
    settings = [
        {"key": "harbour", "label": "Harbour", "kind": "text", "default": "", "hint": "As the tide table names it"},
        {"key": "every", "label": "Check every (minutes)", "kind": "number", "default": 30, "min": 5, "max": 720},
        {"key": "units", "label": "Heights in", "kind": "choice", "default": "metres",
         "choices": [["metres", "Metres"], ["feet", "Feet"]]},
    ]

    def draw(self, cr, w, h):
        D.frame(cr, w, h, self.title, self.setting("harbour").upper())
```

From a terminal, `bromigos panels settings <name>` shows the fields and their values,
`bromigos panels set <name> <key> <value>` changes one, and `bromigos panels unset <name>
<key>` puts it back to its default. A `list` takes several values.

The file is replaced in one step, and a symbolic link stays a link, as with `layout.json`.

### Accounts

A `secret-signin` field is a sign-in to an online account, through the shared helper
`lib/bromigos_account.py`. The form shows **Sign in**, then **Signed in as …** with
**Sign out**.

- **The sign-in.** For GitHub, GitLab and Twitch, the form shows a short code, large, with
  **Copy**, **Open the page** and how long the code still works. You type the code on the
  service's own page. For Spotify, **Open the sign-in page** opens it, and the form
  finishes by itself when you approve.
- **Connecting a service.** bromigOS has its own apps for GitHub, gitlab.com and Twitch,
  so those go straight to Sign in. Spotify needs your own app's client ID once. So does
  a GitLab or GitHub Enterprise server of your own, along with its address. When one is
  missing, the form asks for it under **Connect <service>**, with where to make the app.
  It's saved in `~/.config/bromigos/accounts.toml` and shared by every widget that uses
  that service.
- **GitHub through gh.** If you're signed in to the `gh` command, the form says **Signed
  in through gh as …**, and there's nothing to do.
- **A GitLab token.** **Paste a token…** stores a personal access token instead.

Tokens go to your login keyring, never to a file. The form never shows one, and nothing
logs one. A widget gets a usable token with `bromigos_account.token("<provider>")`.

#### Several accounts

A service can have more than one account. For example, you can be signed in to gitlab.com
and to your company's own GitLab at the same time. Or to GitHub and a GitHub Enterprise
server, or to two Twitch accounts.

- **The first account** is called `default`. It's the one you had before, and nothing
  about it changes.
- **Add another account…** in the form asks for a name, such as `work`. For GitLab and
  GitHub it also asks for the server's address. Leave the address empty for the public
  site, which uses bromigOS's own app. A server of your own needs its own app, so the
  form then asks for its client ID.
- **One widget shows them all.** When more than one account is signed in, each one has a
  tick box: whether this widget shows it. By default a widget shows every signed-in
  account. The widget merges their rows and sorts them as it would for one account. Each
  row is tagged with its account's short name, such as `gitlab.com` or `work`.
- **Each account is read on its own.** It has its own polling and its own rate limit.
- **Remove…** signs a named account out and forgets its settings, after you confirm. The
  `default` account can't be removed, only signed out.

The field's value in `<name>.toml` is the list of accounts the widget shows, by name,
such as `account = ["work"]`. An empty list, the default, means every signed-in account.
It's never a token: `bromigos panels set` accepts only names that exist.

In `accounts.toml`, the default account is the service's table, as before. Each named
account is a table under it, with its server, its client ID and a label:

```toml
[gitlab]                         # the default account: gitlab.com, bromigOS's own app

[gitlab.accounts.work]
base = "https://git.example.org"
client_id = "your-application-id"
label = "work"
```

A named account on the same server as the default one shares the default's client ID.
In the keyring, each account has its own item. The service is
`bromigos-account:<provider>` and the account is the account's name.

## Place the panels

The layout lives in `~/.config/bromigos/widgets/layout.json`. Edit mode, Settings and
`bromigos panels` write it for you. To edit it by hand, start from a copy of the
packaged default:

```bash
mkdir -p ~/.config/bromigos/widgets
cp /usr/share/bromigos/widgets/layout.json ~/.config/bromigos/widgets/
```

Your file replaces the default whole. Each panel's entry has `x`, `y`, `width`, `height`
and `visible`, plus that panel's own keys. Positions are in pixels from the top left of
the area under the bar, on the panel's monitor. After you edit it, run `bromigos-widgets
reload`.

A panel on a monitor of its own has an `output` key. Edit mode writes it:

```json
{ "name": "system", "x": 28, "y": 16, "width": 470, "height": 470,
  "output": { "make": "Dell Inc.", "model": "DELL U2723QE", "serial": "1A2B3C", "name": "DP-2" } }
```

A panel without `output` goes on the layout's `"monitor"`, or on the primary monitor when
that's `""`. The layout's `"version"` is 2. A layout from before each panel had its own
monitor has one `"monitor"` for every panel. When the panels start, they give each panel
that monitor as its `output` and write the file back, through a symbolic link if it is
one.

Panel plugins and the homelab's panels find free space on their own unless your layout
places them, clear of the panels shown and of the scene's focal points ([Layouts](#layouts)).
Once you move or switch one on, it gets an entry of its own.
[plugins.md](plugins.md) explains how to write a panel of your own.

Your `layout.json` can be a symbolic link, for example into a dotfiles repository. Every
writer replaces the file it points to in one step, and the link stays a link.
`bromigos panels reset` writes bromigOS's layout through the link instead of removing it.

## Layouts

A layout is a ready-made arrangement of the panels: which ones are on, their size classes
and where they sit. bromigOS ships seven, and each theme with a scene of its own ships one
more, made for that scene. People apply one from Customize › Widgets, edit mode's
**Layouts…** list, or `bromigos panels layout apply ID`. The manual's
[Panels page](../manual/src/panels.md#layouts) is the user's side. The code is
`widgets/layouts.py`, with no GTK, so it's tested on its own.

Customize's `LayoutsRow` in `desktop/lib/bromigos_widgetcards.py` exposes creation and
replacement through a keyboard-accessible sheet. `bromigos customize --save-layout`
opens that sheet on the Widgets tab. Edit mode saves its in-memory arrangement before
launching the sheet, through its existing `leave_then()` path. Settings links to the
same form and layout cards.

`bromigos panels layout save NAME` creates a named layout and refuses an existing ID,
including an ID whose name differs only in spacing or punctuation. The explicit
`layout save --replace ID` operation keeps the target's title and description unless
`--description` is supplied. A packaged preset is overridden in the user's directory.
The reserved `theme` layout can be saved under a new name. JSON results identify
whether a layout was replaced or a packaged preset was overridden. Neither save path
applies the target layout before capturing the current widgets.

| Layout | What it puts on |
|---|---|
| `minimal` | SYSTEM, WEATHER, NOW PLAYING |
| `developer` | SYSTEM, WORKBENCH, GITHUB or GITLAB, CI & PRS, GHOST, SHORTCUTS, UPDATES |
| `homelab` | LAB (large), ALERTS, LAB JOBS, STORAGE, NETWORK, GAME SERVERS |
| `streamer` | TWITCH, YOUTUBE, DISCORD, NOW PLAYING, SYSTEM (compact) |
| `media` | NOW PLAYING, MEDIA (the den TV and your library), SPOTIFY, YOUTUBE |
| `gamer` | GPU, SYSTEM, GAME SERVERS, DISCORD, NOW PLAYING |
| `everything` | every widget that can show something, packed tidily |
| `theme` | the theme's own: "Made for the Wick", "Made for Tidewell", "Made for Mire" |

### The file

A layout is a TOML file. bromigOS's are in `widgets/layouts/<id>.toml`, installed to
`/usr/share/bromigos/widgets/layouts/`. Yours go in `~/.config/bromigos/widgets/layouts/`,
and one of yours with the same id replaces bromigOS's.

```toml
title = "Homelab"
description = "Your servers at a glance"
archetype = "homelab"
budget = 0.33              # optional: the most of the screen it may cover (default a third)

[[widget]]
name = "lab"               # or a list, the first that can show something: ["github", "gitlab"]
size = "large"             # its size class
small = "standard"         # on a screen smaller than 1600x900
big = "large"              # on one at least 3200x1800
side = "left"              # left or right: a column. top or bottom: a row along that edge
lane = 1                   # a column's place from the edge: 1 by the edge, 2 beside it
from = "top"               # a column fills from the top or the bottom; a row from the left or right
priority = 1               # 1 matters most
fit = "content"            # optional: "fixed" keeps its class's start height (below)
```

A widget that fits its content gets the height its content needs, inside its size class
([Fitting to content](#fitting-to-content)). `fit = "fixed"` gives it its class's start
height instead.

A widget is placed by anchors, not pixels, so one file fits every screen. Each column
stacks its widgets in file order, and lane 2 starts where lane 1's widest widget ends. A
saved layout uses `at = [x, y]` instead: a place as fractions of the area, with the
widget's own `width` and `height`.

### Fitting a layout to a screen

`layouts.fit()` places each widget, then checks two limits:

- **Room.** A widget never overlaps another and never covers the scene's keep-clear
  areas. A column's widget with no room on its side tries the other side at the same
  size first.
- **The budget.** The widgets cover at most a third of the screen, so the scene shows.

When a widget doesn't fit, the lowest-priority widget in its way goes down a size: first
the same class a little smaller, then the next class down. When it's at its smallest, it
is left out. The result names every widget left out and why. These are the reasons:

- no room for it, even at its smallest size;
- the layout would cover more than the budget;
- nobody is signed in to its account (a widget with a `secret-signin` setting);
- its `available()` says no, for example a homelab widget with no source;
- it isn't installed.

`pack = true` (Everything) flows every widget that can show something into columns,
starting at compact size. It may cover more than the budget, and says so.

`tests/test_layout_templates.py` fits every layout, on every scene, to five screens:
1920x1080, 2560x1440, a 3440x1440 ultrawide, 3840x2160 and 1366x768. Nothing may overlap,
leave the area, cover a hard keep-clear area, or pass the budget.

### Keep-clear areas: a theme's `widgets/layout.toml`

The scene behind the panels is the point of the desktop. A theme says where its focal
points are in `<theme>/widgets/layout.toml`, as rects in fractions of the 2560x1440
picture (x, y, width, height). The same file holds the layout made for that scene.

```toml
scene_title = "Tidewell"

[[clear]]
name = "the Choir's swim zone"
rect = [0.04, 0.43, 0.71, 0.45]

[[clear]]
name = "the Choir's far band, behind the kelp"
rect = [0.2, 0.29, 0.58, 0.1]
soft = true                 # kept clear while there's room elsewhere

title = "Made for Tidewell"
description = "A column on the cliff, a row in the abyss"
[[widget]]
name = "system"
side = "right"
```

The scene is painted for 16:9 and drawn to cover the screen, centred on its `[view]
focus` (`live/live/cover.py`). The rects follow it onto a 21:9 or 16:10 screen.

| Scene | Kept clear |
|---|---|
| the Wick's den | the den's screens and TVs (the live layer's `DEN` rects in `live/live/scene.py`), the window and the station; the desk is soft |
| Tidewell | the waterline, the sky and the boats; Greywater Light; the Choir's swim zones (from `live/world.toml`); their far band is soft |
| Mire | the Sleeper; Hollis on the porch; the shack's roof, the porch and the mast are soft |

A colour theme, one with no scene of its own, draws the Wick's den recoloured. Without a
`widgets/layout.toml` of its own, it uses the Wick's file and shares the Wick's
remembered layout. Give it a file and it becomes a scene of its own, with no code change.
A world without a file keeps the middle of the screen clear.

Tidy up treats every keep-clear area as soft: the widgets on it are the ones you chose.
Adding a widget keeps off them where it can.

### Applying, remembering, undo

`bromigos panels layout apply ID` fits the layout to the panels' primary monitor, or to
`--monitor NAME`. It changes only which widgets are on, their size and their place, so
each widget keeps its own settings. It writes `layout.json` in one step, through its
symlink if it is one. Running panels read it again.

| File | What it holds |
|---|---|
| `~/.config/bromigos/widgets/scenes/<scene>.json` | the layout last used on each scene |
| `~/.local/state/bromigos/widgets/layout-scene.json` | the scene `layout.json` is arranged for, and a layout applied with `--all-themes` |
| `~/.local/state/bromigos/widgets/layout-undo.json` | the layout before the last apply, tidy or theme switch |

When the theme changes, the `widgets` theme-set hook runs `bromigos panels layout theme
NAME` in the background. It saves the layout in force for the old scene. Then it puts back
the new scene's saved layout. The first time, it fits the layout applied to every theme,
or else the new theme's own. Wick and a colour theme are one scene, so switching between
them changes nothing.

`bromigos panels layout undo` puts back the layout from before. Run it again to redo.

### Never on top of another

Every way of switching a widget on finds it a place clear of the widgets shown: the
switches in Customize and Settings (`bromigos panels show`), Add to desktop (`bromigos
panels add`), a bigger size class, edit mode's tray, and a plugin that starts shown
without a place. A hidden widget takes no room. When nothing is clear, the widget stays
off and bromigOS says "No room for X: hide something or try a smaller size".
`bromigos panels` reports any pair that overlaps (`overlapping`), and Settings › Widgets
offers Tidy up for them.

The scene's hard keep-clear areas are never given up to find room. When nothing else is
free, the widget stays off rather than go on the den's screens.

### Making a widget bigger

A widget made bigger keeps its place. This is the same for `bromigos panels size`, the
size picker, a corner dragged in edit mode and Ctrl+arrow keys:

1. It grows where it is. Any widget it now overlaps is pushed down, or to the side, into
   free space. A pushed widget can push the next one.
2. If the widgets in its way can't move, it moves to the nearest free spot. That spot is
   never on a hard keep-clear area. A soft one is used only when nothing else is free.
3. If there's no room anywhere, nothing changes and bromigOS says so: "No room to make
   LAB 900 tall here: move or hide something".

`arrange.make_room()` does this. Its tests use the Wick's keep-clear areas
(`widgets/tests/test_arrange.py`). Before, a bigger LAB could jump onto the den's window
to avoid SYSTEM below it.

This fixed a bug where switching on about ten widgets in a row stacked them all on
SYSTEM. Customize's switch turned each widget on without giving it a place. The panels
then searched for free space counting every widget, hidden ones too. On a full screen
they found none, used the top left, and remembered it. The fixture
`widgets/tests/fixtures/layout-stacked.json` is that layout. Tidy up must untangle it.

### Pictures

`tools/widgets/render-layouts.py OUTDIR THEME:LAYOUT…` draws a layout on a theme as the
real desktop, offscreen, with demo readings (the theme previews' renderer). It also writes
a copy with the keep-clear areas outlined, to check the scene shows.

LAYOUT can be a layout file's path, such as `wick:~/.config/bromigos/widgets/layouts/my-desk.toml`.
`--lab big` gives LAB a lab the size a real one grows to: six nodes and 36 services
(`widgets/demo_lab.py`, `BIG_LAB`).

## High contrast

With high contrast on ([accessibility.md](accessibility.md)), the panels take the theme's
high-contrast colours from `palette.json`, like everything else. They also draw their
plates opaque, their lines near solid, and their text without a glow. A plugin panel can
ask whether high contrast is on with `bromigos_theme.high_contrast()`.

## Weather

The weather panel shows:

- **now:** the temperature, the conditions in words, how it feels, humidity, wind, and
  rain in the last hour;
- **the next 24 hours:** temperature as a line and the chance of rain as bars;
- **the next three days:** conditions, low and high, and the chance of rain. Hover for
  sunrise and sunset.

The forecast comes from [Open-Meteo](https://open-meteo.com). It's free, needs no key,
and is licensed CC BY 4.0, which the header's hover credits. The panel fetches it every
10 minutes.

Nothing is fetched until you set a location. Put it in `~/.config/bromigos/weather.toml`,
or in the weather panel's entry in `layout.json`:

```toml
# ~/.config/bromigos/weather.toml
place = "San Diego"        # looked up once through Open-Meteo's geocoder
# lat = 32.72              # or give the coordinates instead
# lon = -117.16
name = "Home"              # the header's label; defaults to the place's name
units = "imperial"         # °F and mph; the default, "metric", is °C and km/h
```

Then turn the panel on by setting `"visible": true` on the `weather` entry in your
`layout.json`.

## Media

The media panel, `widgets/plugins/media.py`, is a remote for the den TV
([live/README.md](../live/README.md#the-den-tv)). It asks the live layer what's on through
`bromigos-live tv state`, and shows all three screens at once, which hovering one screen
can't: each one's channel, what's on, how far in and where the sound comes from. Click a
screen's row to choose it. The buttons act on that screen: the previous and next channel,
its sound, **SKIP** for the next item, the TV viewer (in a window or full screen), and the channel guide. When the den isn't drawn, it works out its
own channel's schedule from the same cache (`lib/bromigos_tv.py`).

| Size class | Shows |
|---|---|
| `compact` | A line for each screen, and the buttons |
| `wide` | Each screen with its poster and what's next, and the buttons |
| `large` | Continue watching and recently added too, with posters |

Continue watching and recently added come from the first Jellyfin or Plex source in
`homelab.toml`, or the one the panel's `source` names, every 5 minutes and only while the
panel is wide or large ([homelab.md](homelab.md#video-libraries)).

Its settings, in `~/.config/bromigos/widgets/media.toml`, describe one den TV channel:

| Key | What it sets |
|---|---|
| `source` | A Jellyfin or Plex source's name, or `youtube` |
| `play` | What to play: `library:<name>`, `collection:<name>` or `playlist:<name>`. The form lists what the servers last offered. |
| `youtube` | A YouTube playlist's or channel's address, with `source = "youtube"` |
| `order` | `shuffle` or `in order`. Empty: a playlist in order, the rest shuffled. |
| `screen` | `big`, `wave`, `emblem`, or `any` for every screen |
| `channel_name` | What the TV calls the channel |
| `keep`, `keep_all`, `keep_max_gb` | For YouTube: a folder to keep videos in, whether to keep every video, and a cap in GB |

Its form ends with a link to the channel guide (the Den TV app), where every other
channel is ([docs/settings.md](settings.md#den-tv)). The link is a `link` field, which holds
no value (see [A widget's settings](#a-widgets-settings)).

The panel is offered in the gallery only when there's something to show: a `video`
source in `homelab.toml`, or a den TV channel.

## Connections

The connections panel reads NetworkManager through `nmcli`. It shows:

- what's connected, with its name, kind and device;
- the Wi-Fi networks in reach, with signal strength and a lock for secured ones;
- your VPNs, including WireGuard;
- a switch for the Wi-Fi radio, in the header.

Click a Wi-Fi network to join it. A saved or open network connects straight away. A new
secured network opens `nmtui connect` in a terminal so you can type the password. Click a
VPN to bring it up or down.

The panel checks every 15 seconds. It says so when NetworkManager isn't running. To turn
it on, set `"visible": true` on the `connections` entry in your `layout.json`.

## The built-in widgets

bromigOS ships more widgets than it shows at first. They're all off until you add them
from the [widget gallery](#the-widget-gallery), or with `bromigos panels add <name>`. Each
one:

- has a layout for every [size class](#size-classes). A bigger size shows more, not the
  same thing larger;
- reads its source only while you can see it, and stops while it's hidden or covered;
- says what's missing when its source isn't set up, and how to set it up;
- keeps its own settings on its card's **Settings…**, saved in
  `~/.config/bromigos/widgets/<name>.toml` ([above](#a-widgets-settings)).

The widgets that read an online account sign in through Settings, or with `bromigos
account` ([Accounts](#accounts)).

### GPU

The GPU panel shows the graphics card's load, video memory, temperature, power draw,
clocks and fan. It also lists the programs that use the card, with each one's video
memory, and on NVIDIA its share of the card's work.

- **NVIDIA** cards are read through NVML, the library the driver installs. The panel
  reads it directly, every 2 seconds, without starting `nvidia-smi`.
- **AMD** cards are read from the kernel's files in `/sys/class/drm`. The kernel doesn't
  say which program uses an AMD card, so the panel says so.
- **Intel** cards give only their clock there. The panel says that the load needs
  `intel_gpu_top`.

Large and wide add ten minutes of history for the load, video memory, temperature and
power. With several cards, the first is shown and large lists the others.

### Updates

The updates panel shows what `bromigos update` would do: the upgrades waiting in the
repositories and the AUR, migrations, and anything that needs a restart or a reboot. It
also shows your last updates and the snapshots taken before and after each one.

- **Update** runs `bromigos update` in your terminal. It asks before it changes anything.
- **Check** checks now.

Checking syncs a throwaway copy of the package databases, so the panel checks at most
every 3 hours while it's on screen, and again when packages change. It keeps the answer
in `~/.cache/bromigos/widgets/updates.json`, so starting the panels again doesn't check
again. It uses `checkupdates` from `pacman-contrib`, which bromigos-widgets installs.

### Ghost

The ghost panel puts ghost, the coding agent, on the desktop. It shows:

- whether ghost is installed, and its version. The panel looks where `bromigos code`
  looks: `ghost` on your `PATH`, then the package's own copy in
  `/usr/lib/ghost-shift/harness`. The version comes from that package's `package.json`.
  When it can't be read, the panel says INSTALLED and no number;
- your recent projects, then the folders you visit most. It is the same list WORKBENCH and
  Start ghost show (`lib/bromigos_projects.py`).

A project's **Start**, or a click on its row, starts ghost there. It runs the same command
as the menu's LAUNCH › Start ghost, `bromigos-ghost-start <folder>`, which runs `bromigos
code` in your terminal. **Other folder** opens Start ghost's folder list, where you can
also type a path. **Home** starts ghost in your home folder. At the compact size, **Start**
opens the folder list, and the last project is one click away. Without
`bromigos-ghost-start` (it comes with bromigos-desktop), the panel runs `bromigos terminal
--keep -- bromigos code` in the folder, and **Other folder** opens a folder chooser
instead. Cancel it and nothing starts.

Without ghost, the panel says so. **Install** runs `sudo pacman -S bromigos-ghost` in a
terminal, which asks before it installs anything. Then connect ghost to your models with
`ghost setup`. The panel looks again every minute while it's on screen; a click on its
title looks now.

The Developer layout includes it. Add it to any layout with `bromigos panels add ghost`.

### VECTOR

The VECTOR panel shows:

- whether he's running. The panel asks his daemon on its socket every 5 seconds, the same
  question `bromigos vector status` asks. When nothing answers, he isn't running,
  whatever an old state file says. When his window is closed but the daemon runs, the
  panel says STANDING BY;
- what he's doing now, with his mood, voice and model, from his state file;
- his emergency switch. A click is the same as Super+Ctrl+Esc: off at once, and back on
  only after you answer YES;
- his recent actions from his audit log: each tool, whether it went through, and when.
  The values he passed are never shown, only their names, and anything that looks like a
  token is hidden;
- his open pull requests, through your own `gh` login, every 5 minutes. Click one to
  open it.

His GitHub account is the `account` setting. It's `bromigodev` unless you change it. When
VECTOR isn't installed, the gallery doesn't offer the panel.

### CI & PRs

The CI & PRs panel is the build-status board. For each repository you list, it shows
whether the default branch's latest commit passes its checks, and the last ten commits as
a strip of lights. Under them are the pull requests that ask for your review, and your own
open ones with their checks and review state.

It reads GitHub through your `gh` login, in one query every 3 minutes while it's on
screen. Its settings:

```toml
# ~/.config/bromigos/widgets/ci.toml
repos = ["owner/name", "owner/other"]
mine = true            # your own open pull requests too
```

With no repositories, it shows only the pull requests. The [GitHub](#github) panel is the
personal feed.

### GitHub

The GitHub panel is your personal feed:

- your notifications;
- pull requests that ask for your review, and issues or pull requests assigned to you;
- your repositories, newest push first, with their stars, and what happened on them
  lately, such as stars, forks and new issues.

Large adds your open pull requests and your contribution graph for the last year. Click
any row to open it on GitHub.

If you've signed in to the `gh` command, the panel uses that login. It asks `gh` for the
token each time and never stores it. Without `gh`, click **Sign in** in its
**Settings…** ([Accounts](#accounts)) and enter the code on GitHub's page. bromigOS has its
own GitHub app for this, so there's nothing to register. To use an app of your own, make an
OAuth app at github.com › Settings › Developer settings › OAuth Apps with **Enable Device
Flow** ticked and **Expire user access tokens** unticked, then run
`bromigos account configure github client_id=ID`.

For GitHub Enterprise Server, add it as another account: **Add another account…** with
its address, or `bromigos account add github work base=https://github.example.org`. Make
the same kind of OAuth app on that server, and give the account its client ID. The panel
then shows both accounts, each row tagged with its account, and adds up their
contribution graphs.

The panel reads GitHub every 4 minutes while you can see it. Each request carries the
last answer's ETag, so an unchanged answer doesn't count against GitHub's rate limit. It
reads the contribution graph once an hour, and only while large. Settings: `repos` (how
many repositories to list) and `activity_repos` (how many to read activity from).

### GitLab

The GitLab panel shows your work on gitlab.com or on your own GitLab:

- merge requests that ask for your review or are assigned to you, with their pipeline's
  state and any merge conflicts;
- your to-do list;
- the latest pipelines of the projects you were last active in. Wide, tall and large
  show each project's recent pipelines as a strip.

On gitlab.com, click **Sign in** in the panel's **Settings…** and enter the code on
GitLab's page; bromigOS has its own gitlab.com app. For your own GitLab server, add it as
another account with **Add another account…**, or from a terminal:
`bromigos account add gitlab work base=https://git.example.org`. One panel then shows
both, each row tagged with its account ([Several accounts](#several-accounts)). Then sign
in to your server one of two ways:

- **The device flow**, on GitLab 17.2 or later. In GitLab, User settings › Applications:
  add an application, untick **Confidential**, tick **Device authorization grant**,
  `read_api` and `read_user`, and give the redirect URI `http://localhost`. Give the panel
  its application ID.
- **A personal access token** with `read_api`: **Paste a token…** in the panel's
  settings, or `bromigos account set-token gitlab --as work`.

The panel reads GitLab every 4 minutes while you can see it. Setting: `projects`, how
many projects show their pipelines.

### Calendar

The calendar panel (`calendars`) shows today's events and the days ahead. It reads ICS
calendars, the format almost every calendar app can share. You don't sign in to anything.

| Size | Shows |
|---|---|
| Compact | The next event, and how long until it starts or ends |
| Standard | Today's events, then the next few |
| Wide | Three to five days side by side |
| Tall | The next seven days as a list |
| Large | A week as a grid of hours, with a line at the time now |

Hover over an event for its time, place and notes. If its place is a web address, or its
notes hold a video-call link, a click opens it.

```toml
# ~/.config/bromigos/widgets/calendars.toml
calendars = [
  "https://calendar.example.org/me/basic.ics",   # an address; webcal:// works too
  "~/Documents/holidays.ics",                    # a file
  "~/.local/share/calendars/home",               # a folder of .ics files (vdirsyncer)
]
week_start = "monday"     # the large grid's first day: "today" (the default), "monday" or "sunday"
```

To give a calendar a name or a colour, write it as a table instead:

```toml
[[calendars]]
source = "https://calendar.example.org/team.ics"
name = "Work"
colour = "#58a6ff"
```

A CalDAV server, such as Nextcloud, Radicale or Fastmail, gives each calendar an export
or subscription address. vdirsyncer syncs a CalDAV account to folders of `.ics` files.

The panel fetches each address every 15 minutes while you can see it, and asks first
whether anything changed. It keeps the last copy, so it still works offline. It reads
files again when they change. Repeating events, time zones, all-day events and moved or
cancelled meetings are handled, with `python-icalendar` and `python-dateutil`, which
bromigos-widgets installs.

**Your media server's releases.** With bromigos-homelab and a Sonarr or Radarr source in
`homelab.toml`, `media = true` adds two calendars:

- **TV**: new episodes of the shows you track, at their air time, as "Show S02E05 · Title".
- **Movies**: your tracked films on their digital and disc release days. The cinema date
  is left out, because the home release is what gets downloaded.

A ✓ before a title means it's already downloaded.

```toml
media = true                                   # in calendars.toml
media_colours = { tv = "cyan", movies = "amber" }   # optional
```

The panel reads Sonarr's and Radarr's own calendar feeds through `bromigos lab media
calendar tv|movies`. The apps' API keys stay in the lab's config, so they never reach this
panel's settings or its cache.

### Now playing

The now playing panel shows what a media player on this computer plays: Spotify,
Firefox, mpv, VLC, or any other player that speaks MPRIS, the desktop's standard way for
players to say what they play and take commands. It shows the title, artist, album and
cover, the position (click the bar to jump), previous, play or pause and next, and a
visualizer when [cava](https://github.com/karlstav/cava) is installed.

With several players open, it shows the one playing. Tall and large list every player;
click one to show it. Covers from the web are downloaded once and kept in
`~/.cache/bromigos/widgets/art/`. It reads players through `playerctl`, which
bromigos-widgets installs.

The visualizer runs cava only while something plays and the panel is on screen. It stops
when the music pauses, when the panel is hidden, and when motion is reduced
([accessibility.md](accessibility.md)). Settings: `player` (always show this player when
it's open) and `visualizer` (off for no visualizer).

### Spotify

The Spotify panel shows what your Spotify account plays on any device: a phone, a
speaker or this computer. It shows the track and cover, the device, its volume, shuffle
and repeat, and previous, play or pause and next. Tall and large add what's up next and
what you played recently.

It works with [now playing](#now-playing). When the Spotify app runs here, this panel's
clicks go to the app, which is instant and works with a free account. Without the app,
they go through Spotify's Web API, which allows them for Premium accounts only.

To set it up:

1. Create an app at [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard)
   with **Web API** ticked.
2. Add the redirect URI `http://127.0.0.1:8898/callback`, exactly as written.
3. Give the panel the app's client ID, then sign in ([Accounts](#accounts)). Your browser
   opens Spotify's page; approve it.

The panel listens on `127.0.0.1:8898` only while you sign in. To use another port, run
`bromigos account configure spotify port=NNNN` and change the redirect URI to match.

It asks Spotify what's playing every 5 seconds while something plays and the panel is on
screen, and every 20 seconds while paused. It reads the queue and the history once a
minute, and only while tall or large. Setting: `show_queue`.

The panel shows one account. If you have signed in to more than one Spotify account, it
shows the first one its `account` setting lists, or else the first one signed in.

### Twitch

The Twitch panel shows your own channel (live or offline, viewers, title, category) and
the channels you follow that are live now, busiest first. Click one to open it on
twitch.tv. Large adds the featured stream's picture and its chat activity, in messages a
minute. Chat activity comes from Twitch's read-only guest chat. The panel counts messages
and never keeps or shows what they say, and connects only while it's large, on screen and
the stream is live.

To set it up, open its **Settings…** and click **Sign in** ([Accounts](#accounts)).
Twitch's activation page opens; enter the code the panel shows. bromigOS has its own
Twitch app, so there's nothing to register.

To use an app of your own instead, register one at
[dev.twitch.tv/console/apps](https://dev.twitch.tv/console/apps) with **Client Type**
**Public** and the OAuth redirect URL `http://localhost` (Twitch asks for one; the sign-in
doesn't use it), then run `bromigos account configure twitch client_id=ID`.

The panel reads Twitch every minute while you can see it. Setting: `channels`, more
channels to watch, by their Twitch login.

With two Twitch accounts ([Several accounts](#several-accounts)), the panel merges the
live channels both follow, each tagged with the account that follows it. Your channel is
whichever of yours is live, or else the first account's.

### YouTube

The YouTube panel shows a channel's latest videos and whether it's live, with no account
and no API key. Set `channel` to an @handle or a channel ID (UC…). A handle is looked up
once and remembered. Set `shorts = false` to leave Shorts out.

- **The videos** come from the channel's public feed, every 15 minutes while the panel is
  on screen.
- **Live or not:** the feed doesn't say, so the panel opens the channel's `/live` page
  every 10 minutes. When it can't tell, it says the live status is unknown rather than
  guess.

Click a video to open it. Wide and tall add a chart of the latest videos' views. Large
shows each video's picture, fetched only while the panel is large.

### Discord

The Discord panel shows how many members of a Discord server are online, with no sign-in
and no token. It reads Discord's public invite and server widget:

```toml
# ~/.config/bromigos/widgets/discord.toml
invite = "abc123"          # an invite code, or a discord.gg/… link
server = "1234567890"      # a server ID whose widget is on
```

- **An invite** gives the server's name and icon, the members online and the members in
  all. Use one that doesn't expire.
- **A server ID** gives who's online by name, their status, and who's in each voice
  channel. The server's widget must be on: in Discord, **Server Settings › Widget ›
  Enable Server Widget**, which also shows the server ID.

The panel reads Discord every 3 minutes while you can see it, and draws the online count
over time. Discord's counts are approximate and can lag a few minutes.

### The homelab's widgets

`bromigos-homelab` adds five widgets. The gallery offers each one only when your
`homelab.toml` has a source for it ([homelab.md](homelab.md)).

- **LAB JOBS** reads the lab job queue, the same as `bromigos lab jobs`. It shows the job
  that runs and how far along it is, the jobs that wait and why, and the GPU's free
  memory, with what the next job needs outlined. Large adds the last 6 hours and each
  kind's count and time. Each job's row says LAB ONLY or, in amber, CLOUD ALLOWED: where
  its data may go ([lab.md](lab.md#jobs)). Click a finished job to open what it made, or
  another job to read its log. The × cancels a job after a second click.
- **SOLAR** reads an Enphase gateway (an `enphase` source): what the roof makes, what the
  house uses, what goes to or comes from the grid, and the batteries. Large draws them
  joined by lines as thick as the power on them, and today's curve. The gateway keeps no
  history on the network, so the curve is the panel's own samples, kept for a week in
  `~/.local/state/bromigos/widgets/`, unless the source's `history_metric` names one.
- **GAME SERVERS** shows each server (`minecraft` and `pelican` sources), whether it's up,
  and how many play. Minecraft servers also give their version and, when they list them,
  the players' names. Click a Minecraft server to copy its address.
- **ALERTS** shows what fires and what's pending, worst first, with how long each has
  lasted. Click one to open its page on the source that raised it.
- **PHOTO BACKUP** reads Immich (an `immich` source) and says when it last took in a
  photo: "Last photo backed up: 2026-12-25 14:03", in this computer's time. Under it, how
  long ago that was and the photo's file name. The line is green when the last photo came
  in during the last day. Click it to open that photo in Immich. When you back up a photo
  from the Immich app, the time changes within a minute.

They read every 3 seconds (LAB JOBS), 30 seconds (SOLAR, ALERTS) or a minute (GAME
SERVERS, PHOTO BACKUP), and stop while the panel is hidden.

### MEDIA volume dial

The den remote's rotary dial controls the screen with sound; its label names that
screen. Scroll or drag in a circle or up and down to change volume. Click to mute or
unmute. Each screen row has a speaker and percentage. Clicking the speaker moves sound
to that screen, or mutes it; scrolling over the row changes its volume. Compact uses a
small dial; wide and large use a larger one. All controls have hover hints and use the
active palette. Reduced motion has no animated sweep.
