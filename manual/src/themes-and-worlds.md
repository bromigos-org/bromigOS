# Themes and worlds

A theme changes the look of the whole desktop at once: the colours of every app, the
bar's icons, the wallpaper, the lock screen and the [boot menu](boot-menu.md). Some themes
are [worlds](glossary.md#world): instead of a still wallpaper, they bring a living scene
that reacts to what your machine is doing.

## Change the theme

1. Press <kbd>Super</kbd>+<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Space</kbd>. The
   Customize window opens on its Themes tab, with a picture of your desktop wearing each
   theme.
2. Choose a theme with the arrow keys or the mouse. To narrow the list, type part of a
   name, or `world` or `colour`.
3. Press <kbd>Enter</kbd>, or click the theme. The desktop changes colour within a second.
   A few apps change the next time you open them.

![The Customize window on its Themes tab: all nineteen themes, each a preview of the whole desktop wearing it, with Mire chosen](images/theme-switcher.webp)

Press <kbd>Esc</kbd> to close the switcher without changing anything. Hover over a card to
read what the theme is.

## Lite: a lighter look for older computers

Turn on **Lite** in the theme switcher, above the themes, or run `bromigos theme lite on`.
Every theme keeps its colours and fonts, but nothing moves: no window animations, no blur,
no shadows, no rounded corners, and the live background holds a still picture. It takes
less work from the computer. It applies at once. On a slower computer, bromigOS suggests
it: the first-run setup offers it, and Settings › Accessibility says why, with a button
that turns it on. Turn it off the same way, or with
`bromigos theme lite off`.

## Apps the theme colours

These change as soon as you choose a theme:

- the bar, the window borders, notifications and the on-screen display;
- the terminal (kitty), tmux and Neovim;
- the panels (widgets), VECTOR and the decks;
- GTK apps, and Chromium or Chrome's window frame, if one is open;
- the shell prompt, at its next line.

These change the next time you open them:

- the app launcher and the lock screen;
- btop, Qt apps and libadwaita apps;
- Firefox and LibreWolf, in a profile set up for it ([theming.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/theming.md#hooks));
- Zettlr, the Markdown notes app.

### Zettlr

If you use [Zettlr](https://www.zettlr.com), every theme colours it, in the desktop's
font. Close Zettlr and open it again after you change the theme. It only reads its
colours when it starts.

bromigOS keeps its colours in a marked block in Zettlr's own custom CSS. To see that
file in Zettlr, choose **File › Preferences › Assets Manager**, then **Custom CSS**. Put your own rules below
the block, with `!important`, and they stay through every theme change. bromigOS also
switches Zettlr's dark mode to match the theme. It changes no other setting of Zettlr's.

## Customize

The window you choose themes in is called Customize. It has two tabs:

- **Themes**, the pictures above;
- **Widgets**, every [panel](panels.md) you can put on your desktop, with a switch for
  each, its sizes, and more to install.

Press <kbd>Ctrl</kbd>+<kbd>Tab</kbd> to change tab. In the menu, **STYLE** has an item for
each tab. The app launcher lists it as **Customize**.

![The Customize window on its Widgets tab: a card for each panel, with a picture of it, its switch and its size, under category buttons](images/customize-widgets.webp)

On the Themes tab:

- **Make your own…** copies the theme you've selected into a new theme of yours, to
  change as you like.
- **Remove** removes a theme you added. It can't remove bromigOS's own themes, or the one
  you're wearing.
- **Install from URL…** adds a theme someone shared as a link.
- **Wallpaper, sounds, lights…** opens Settings at what goes with any theme.

You can also choose a theme in **Settings › Theme**, or in the menu under **STYLE**. Or
from a terminal:

```bash
bromigos theme             # list the themes; the one in use is marked
bromigos theme set mire    # switch to Mire
bromigos theme set wick    # back to the default
```

The switcher draws its pictures in the background after an update, or when you add a
theme. A card that's still being drawn shows the theme's colours and the word **Drawing**.
To draw any missing pictures now, run `bromigos theme previews`.

A few things keep the Wick's look in every theme: the login screen and the splash screen
while the computer starts.

## The themes

bromigOS comes with nineteen themes. The picture shows eleven of them: Catppuccin Mocha,
Nord, Everforest, Rosé Pine, Dracula, Gruvbox, Tokyo Night and Kanagawa are newer than the
picture.

![All eleven themes, as the theme switcher previews them: Wick, Wick · Mire, Wick · Tidewell, Mire, Tidewell, Cinder, Deepvein, Highwind, Lowtown, Rime and Sunder](images/themes-grid.webp)

| Theme | Kind | Look |
|---|---|---|
| Wick | the default | Phosphor green on black, with the [den](glossary.md#den) behind your windows. |
| Mire | world | A night bayou: black water, moss, fireflies and a lantern on a stilt shack. |
| Tidewell | world | The sea at night, split at the waterline: a lighthouse above, glowing creatures below. |
| Rime | world | An ice moon at night: Station Nine, the aurora and clear ice. |
| Sunder | world | A salvage desert at night: the Spine, its keeper and the fallen Drift craft. |
| Cinder | colour | Ember orange on soot. |
| Lowtown | colour | Neon on wet asphalt. |
| Highwind | colour | Lantern gold on a dusk sky. |
| Deepvein | colour | Amethyst on cavern black. |
| Catppuccin Mocha | colour | [Catppuccin](https://catppuccin.com)'s dark Mocha palette: soft pastels on a deep blue-grey. |
| Nord | colour | [Nord](https://www.nordtheme.com)'s palette: frosty blues on a dark slate. |
| Everforest | colour | [Everforest](https://github.com/sainnhe/everforest)'s dark palette: soft greens on a forest grey. |
| Rosé Pine | colour | [Rosé Pine](https://rosepinetheme.com)'s main palette: rose and iris on a deep pine night. |
| Dracula | colour | [Dracula](https://draculatheme.com)'s classic palette: purple and pink on a dark night. |
| Gruvbox | colour | [Gruvbox](https://github.com/morhetz/gruvbox)'s dark palette: retro orange and yellow on warm charcoal. |
| Tokyo Night | colour | [Tokyo Night](https://github.com/folke/tokyonight.nvim)'s Night palette: blue and violet on deep navy. |
| Kanagawa | colour | [Kanagawa](https://github.com/rebelot/kanagawa.nvim)'s Wave palette: crystal blue and old ink on a deep night. |
| Wick · Tidewell | colour | The den in Tidewell's colours: cyan on deep water. |
| Wick · Mire | colour | The den in Mire's colours: firefly green and moss on black water. |

A colour theme shows the den in its own colours.

Wick · Tidewell and Wick · Mire are for when you like a world's colours but want the den
behind your windows. They're colour themes, not the worlds: the den keeps its screens,
its glyph rain and your Wick panel layout. To see the sea or the bayou, choose Tidewell
or Mire.

![The desktop in Cinder, a colour theme: the den, the bar, the panels and the terminal in ember orange](images/theme-cinder.webp)

## The worlds

In a world, everything that moves shows something real. Nothing moves just for
decoration. If bromigOS can't read something, such as a homelab you haven't connected,
the part of the scene it drives isn't drawn.

Each world has a [keeper](glossary.md#keeper), a figure who works while you work and
dozes when you leave the computer.

### Mire

A night bayou.

![The desktop in Mire: Hollis on the porch, a Sleeper in the water, rain and fireflies, behind the panels and a terminal](images/world-mire.webp)

| You see | It shows |
|---|---|
| Hollis rocking on the porch | You're working. He dozes when you're idle. |
| The Sleepers, old machines half-sunk in the water | Your [coding agents](glossary.md#coding-agent). One surfaces for each agent. Its eyes glow while it works, and it rises and signals when it needs you. |
| Rain | Your agents and your homelab's AI models at work. A downpour when the processor is busy. |
| Fireflies and passing ships | Your network traffic. |
| The heron taking off | A notification. |
| The tube set on the porch | Den TV: your channels, when you turn one on. |

### Tidewell

The sea at night, under a lighthouse called Greywater Light.

![The desktop in Tidewell: the lighthouse and trawlers above the waterline, the Choir below, behind the panels and a terminal](images/world-tidewell.webp)

| You see | It shows |
|---|---|
| The Choir, great glowing creatures | Your coding agents. |
| Small fish, the lampfry, drifting | You're working. |
| Trawlers coming and going | Your network traffic, in and out. |
| The lighthouse beam and the reef on the rock | Your homelab's health. |
| A storm | A machine or service in your homelab is down. |
| The monitor on the rock shelf | Den TV: your channels, when you turn one on. |

### Rime

An ice moon at night: Station Nine, a radio hut on a glacier.

![The desktop in Rime: the hut with its dish and lit window, the aurora, and clear blue ice in front](images/world-rime.webp)

| You see | It shows |
|---|---|
| Juno at the radio bench in the window | You're working. She dozes over a mug when you're idle. |
| Ice-crawlers walking the plain | Your coding agents. One stops and flashes its lights when it needs you. |
| The aurora | Your network traffic. |
| A flare from a distant camp | A notification. |
| The blizzard | How hard the processor is working. |
| A shadow under the clear ice | Something is wrong in your homelab. |
| The monitor on the bench | Den TV: your channels, when you turn one on. |

### Sunder

A salvage desert at night: the Spine, a relay mast welded on a fallen cruiser half sunk in the dunes.

![The desktop in Sunder: the Spine with its relay mast and Tamsin, fallen ships with their clans' lamps, and the dunes](images/world-sunder.webp)

| You see | It shows |
|---|---|
| Tamsin sorting salvage on the Spine | You're working. She rests against the mast when you're idle. |
| Salvage rovers on the sand | Your coding agents. One turns to the Spine and flashes its lamp when it needs you. |
| A caravan of pack-beasts and their sledges on the far track | Your network traffic: the busier, the longer. |
| A heliograph flashing from a far wreck | A notification. |
| The sandstorm | How hard the processor is working. |
| The red glow on the horizon, and a red storm-wall | Something is wrong in your homelab. |
| A scout drone off the Spine | VECTOR. |
| Scrap lizards on the plating | You're working. They hide when you're idle. |

Craft cross the sky now and then in Mire, Tidewell, Rime and Sunder.

### Make it calmer

Both worlds can move less, or hold still like a photograph. See
[Accessibility](accessibility.md).

## The den TV

The den's screens can show your own videos, like a TV that's always on. A TV channel plays
from your Jellyfin or Plex server, a YouTube playlist or channel, or a folder of videos.
Whenever you look, it's part-way through something, as if it had been on all along. It's
silent until you turn the sound on. (A TV channel has nothing to do with the update
[channel](glossary.md#channel) your machine follows.)

![The den's big monitor playing a test pattern, with the hint under it: what's on, the
channel buttons, the sound, the volume and the TV viewer](images/den-tv.webp)

Every channel can play on any of the den's three screens, and each screen plays its own
channel at the same time. Channel 1 is what the screen always shows, such as the relay map
on the big monitor. Your channels come after it. The hover menu appears when you point
at a TV; turning Den TV off leaves the scene unchanged. Two screens on the same
channel show the same moment, like real TV.

### Watch it

Point at a screen that has channels. A hint shows what's on.

| To | Do this |
|---|---|
| Change channel | Scroll over the screen, or click ◀ ▶ in the hint |
| Watch it in the TV viewer, with sound | Click the screen. It opens at the same moment, as you last had it. The hint's window and corners buttons choose a window or full screen. |
| Turn the sound on or off | The speaker in the hint, or <kbd>Super</kbd>+<kbd>Alt</kbd>+<kbd>M</kbd>. The sound comes from one screen at a time: turning it on for one turns it off on the others. |
| Change the volume | − and + in the hint, or scroll over its volume bar. Turning it up turns the sound on. |
| Open it in Jellyfin, Plex or YouTube | The button at the end of the hint |
| See every channel | **GUIDE** in the hint, or <kbd>Super</kbd>+<kbd>Alt</kbd>+<kbd>G</kbd> |

The TV viewer's window tiles like any other. Move the pointer over it for its controls:

| To | Do this |
|---|---|
| Go full screen, or back to the window | The corners button at the bottom right, <kbd>F</kbd>, or a double click. What plays isn't interrupted. |
| Pause | Click the picture |
| Leave full screen | <kbd>Escape</kbd> |
| Close it, and go back to the den | **BACK**, or <kbd>Escape</kbd> in the window |

To open it the same way every time, choose **Settings › Den TV › Open the TV viewer**. While
a TV plays in the viewer, the den shows its poster, marked **IN THE VIEWER**.

From the keyboard, <kbd>Super</kbd>+<kbd>Alt</kbd>+<kbd>P</kbd> opens what's on in the TV
viewer, and <kbd>Super</kbd>+<kbd>Alt</kbd>+<kbd>.</kbd> and
<kbd>Super</kbd>+<kbd>Alt</kbd>+<kbd>,</kbd> change channel. The keys act on the screen
under the pointer. Each screen remembers its channel, its sound and its volume.

If the sound is on but you hear nothing, the hint says why, such as "Your desktop is
muted".

The TV goes quiet when you lock the screen or the screensaver starts, and when you mute
everything with <kbd>Super</kbd>+<kbd>Shift</kbd>+<kbd>M</kbd>. It turns down while
VECTOR speaks. In the sound settings it's called **bromigOS den TV**.

It only plays while you can see it. With the screen locked, or behind a window while it's
silent, it pauses and costs nothing. A screen whose sound is on keeps playing behind
windows, so you can listen. When it shows again, it's where it would be by now.

### The channel guide

The channel guide shows every channel once, like a TV guide: what's on now and next, with
its poster and how far through it is. Under each one, **BIG**, **SCOPE** and **SMALL** put
that screen on it; the lit button shows where it's on air. Open the guide with **GUIDE** in
the hint, <kbd>Super</kbd>+<kbd>Alt</kbd>+<kbd>G</kbd>, or the **Den TV** app in the launcher.
`bromigos-live tv guide` and the MEDIA panel's guide button open the same app.
Settings keeps playback on/off, how many screens play at once, and when a window pauses
a silent screen. Its **Open Den TV…** button opens the guide.

![The channel guide: every channel as a card, with posters, what's on now and next, and a
lit button for each screen it's on air on](images/den-tv-guide.webp)

| To | Do this |
|---|---|
| Add a channel | **Add channel…**, then choose what it plays, its name, its order and its screens |
| Make a channel of shows you pick | **Add channel…**, then **Shows or movies you pick**. Search, click the posters, and choose the order. |
| Watch a channel now | **BIG**, **SCOPE** or **SMALL** on its card, or 1, 2 or 3 |
| Reorder | Drag a card onto another one, or Alt and an arrow key |
| Keep a channel off a screen | Its menu's screens. Every channel is on every screen until you say. |
| Open each item with a station card | **Bumpers** in its menu: a few seconds with the channel's name, what's on and the time |
| Rename | The card's menu, or F2 |
| Remove | The card's menu, or Delete. Confirm first; **Undo** brings it back. Media files stay. |

STATIC, the Bromigos mascot, hosts the guide. He rides many machines, and the card at the
top casts them by what the guide is doing:

- **Coming up next** on the screen with the sound: NOIR hosts the broadcast from his pod.
- **The channels are being read:** STATIC's signal races into the console.
- **No channels yet:** OWL searches the dark for a signal.
- **The live layer is off:** NOIR has powered down.
- **Something can't be read:** LINEMAN is fixing it, and the card says what's wrong.

Without `bromigos-mascot-art`, a simple drawn STATIC plays these parts. He moves only
while the guide is on screen, and he holds still under reduced motion. **Settings ›
Mascot** (or `bromigos mascot on|quiet|off`) turns him on, quiet or off.

### Bumps

Late at night the den plays short **bumps** between shows, like a TV network's
interstitials: a few seconds of STATIC's crew. LINEMAN fixes a junction box in a shower of
sparks, NOIR hosts from his pod, the crew works the ship, and OWL keeps watch on a cliff
for the night block's **STILL LIT**.

- **When:** in the night block, 10 PM to 4 AM, a few times a night at most. The first
  is the night's ident, and the first after 4 AM signs off.
- **Nothing is missed:** between shows, the channel waits for the bump, and the next show
  starts from its beginning. When you change channel, a short one may cover the tune.
- **Only where you can see it:** never while the screen is locked, the screensaver runs or
  VECTOR is speaking, and never on a screen hidden under a window.
- **Sound:** none. The screen is quiet while a bump plays.
- **Skip one:** change channel, or **SKIP** (6 on the number-pad remote).
- **Turn them off or on all the time:** **Settings › Den TV › Bumps** (in the night block,
  any time, or off). `bromigos mascot off` turns them off too.

They come from `bromigos-mascot-art`. You can add your own packs; see
[the live layer's notes on bumps](https://github.com/bromigos-org/bromigOS/blob/main/live/README.md#bumps).

Use a card's **Contents…** menu to see its titles, reorder picks, or add and remove
items. **Shuffle**, **In order** and **Alternate** choose its play order.

The den follows each change at once, without restarting. The
[media library and commands](media.md#make-channels-for-the-den-tv) edit these same
channels.

### Add a TV channel by hand

The guide is the easiest way. The MEDIA panel's settings make one channel too
([Panels](panels.md#media)).

The channels are kept in `~/.config/bromigos-live/config.toml`, and you can write them
there yourself:

```toml
[[tv.channel]]
name = "Saturday"
library = "TV Shows"          # or collection = "…" or playlist = "…"

[[tv.channel]]
name = "Lo-fi"
youtube = "https://www.youtube.com/playlist?list=<id>"
```

Replace `<id>` with the playlist's ID. The den TV reads the file when you save it.

- **Jellyfin or Plex** needs your server in [Your homelab](homelab.md), with a key: a
  Jellyfin API key or a Plex token. The MEDIA panel tells you if the key is missing.
- **YouTube:** a channel's address plays its
  videos. If it's live, a second channel follows it with the live stream.
- **Keep YouTube videos.** Add `keep = "~/Videos/YouTube"` to a YouTube channel. Each
  video it plays is saved there, in the layout Plex and Jellyfin read, and plays offline
  from then on. Any folder works, a NAS share included. `keep_max_gb = 50` caps it.
- **Videos on your disk.** `files = "~/Videos/Home"` plays a folder.
- **Shows you pick.** `shows = ["Example Show", "Another Show"]` plays those shows'
  episodes. Shuffled, they mix. With `order = "in order"`, they take turns, one episode of
  each, like an evening on a TV network. Each show goes on from where it left off, day
  after day. `items = [...]` picks movies, and `collections = [...]` collections.

A playlist plays in order, and anything else shuffled, the same way all day. Add
`order = "in order"` or `order = "shuffle"` to choose. Every channel plays on every screen.
To keep one to some screens, add `screens = ["wave"]` for the scope, or `"emblem"` for the
small monitor. `bumpers = true` opens each item with a station card.

To start each screen on its own channel, name them:

```toml
[tv.start]
big = "Saturday"
wave = "Lo-fi"
```

A screen starts there until you change its channel. Then it remembers yours.

The den TV's player (mpv) and YouTube support (yt-dlp) come with bromigOS. With the
background still or on a computer without a working graphics card, it shows posters
instead.

### A BRODEC channel on a den screen

With BRODEC's desktop app signed in on this computer, you can put a BRODEC channel on one of
the den's screens: tap **ON A DEN TV** in a faction's voice channel, a channel with a stream,
or a watch party, and pick the screen. It shows the stream (in step with a watch party), the
people in the channel as holograms that light up when they speak, and a badge with the
channel's name or **LIVE**. Their voices play through your speakers. The screen's microphone
stays off unless you turn it on in BRODEC, and everyone in the channel sees that your TV is
there. Change the screen's channel, or tap **Unlink** in BRODEC, to take it off. The stream
comes from your lab over your own network and is encrypted on the way, but it isn't
end-to-end encrypted like your messages. For power users: `bromigos-live tv link` and
`tv unlink` (live/README.md, "Linked channels").

### The worlds

A world can have a TV of its own, in its scene. Mire has a battered tube set on Hollis's
porch, Tidewell a salvaged monitor wedged on a rock shelf among the kelp, and Rime a small
monitor on Juno's radio bench. Each plays
Den TV with the same channels, hover menu, remote and guide as the den's big monitor.
Switched off, the set is just part of the painting.

In Mire, Hollis hosts the guide instead of STATIC, and in Rime, Juno does. In Tidewell, STATIC hosts, as in the
den. A world without a TV, or a colour theme's den, keeps the den TV as it is.

In a world with a TV, the channel guide names the set, such as the porch set in Mire, and shows
only its screen. In a world without one, it says the channels play in the den.

## Turn parts of the background on and off

The background is made of many small animations: rain, stars, passing ships, the flash on
an urgent notification, and more. Each one has a switch.

- In the menu, open **TOGGLE**. Each animation is listed with its state.
- Or in **Settings › Live layer & holograms**.
- Or from a terminal:

  ```bash
  bromigos anim                 # every animation, and whether it's on
  bromigos anim off ships       # turn one off
  bromigos anim on all          # turn them all on
  bromigos anim reset           # back to the defaults
  ```

To turn the whole background off, press <kbd>Super</kbd>+<kbd>Shift</kbd>+<kbd>B</kbd>.

## Theme sounds

Themes have sounds: short cues, the world's own sounds, and spoken
[codec calls](glossary.md#codec-call) for important events.

- To mute the theme's sounds and VECTOR's voice together, press
  <kbd>Super</kbd>+<kbd>Shift</kbd>+<kbd>M</kbd>. Press it again to hear them.
- To mute only the theme's sounds, turn off **Theme sounds** in **Settings › Theme**.
- `bromigos anim off sounds` also turns the theme's sounds off.

## The den wallpaper

The Wick's background is the den. bromigOS ships one den picture.
<kbd>Super</kbd>+<kbd>Ctrl</kbd>+<kbd>Space</kbd> steps through den pictures, so it only
changes something when you've added den pictures of your own to `~/.config/wallpaper`. A
world brings its own painting, so the key does nothing there.

## Get more themes

Themes that other people share are [extensions](extensions.md).

- The theme switcher lists the catalog's themes after yours. Choose one to install it and
  switch to it.
- Or open **Settings › Theme** and search the catalog under **Get more themes**, or paste
  a theme's git address.
- Or from a terminal:

  ```bash
  bromigos theme install https://github.com/someone/their-theme
  bromigos theme remove their-theme
  ```

`bromigos ext update --all` keeps installed themes up to date.

## Make your own theme

1. Run `bromigos theme new dusk --from wick`. This makes a folder called `dusk` with a
   copy of the Wick to change.
2. Edit its `colors.toml`.
3. Install it with `bromigos ext install --copy ./dusk`, then switch with
   `bromigos theme set dusk`.

A theme can also be a plain folder in `~/.config/bromigos/themes/`, with a `colors.toml`
in it. The full format, and how to make a world, are in the developer docs:
[theming.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/theming.md) and
[worlds.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/worlds.md).

## Den TV controls

Hover over a TV to open its menu for channels, sound, volume, the TV viewer, **SKIP**
and **GUIDE**. Point at a button to read what it does. **SKIP** advances the channel to its next item. Switching away and
back keeps that progress, including after restarting the live layer. The channel
continues playing while you watch another channel.
The menu is on by default. A change shows its volume, channel or crossed-out speaker
on the TV for about a second and a half. The same feedback appears for commands,
VECTOR, keys and the MEDIA widget. Reduced motion uses an immediate on/off change.

To hide the hover menu, turn **Floating controls** off in Settings › Den
TV or in the Den TV app, or run `bromigos-live tv hint off`. `tv hint on` brings it back.
The config setting is `[tv] hover_hint = false`. The MEDIA remote, number-pad remote
and Den TV app remain available.
Nothing is drawn when Den TV is disabled.

The MEDIA remote has a **SKIP** button for the selected screen and a rotary volume dial.
The dial’s label names the screen with sound.
Scroll it or drag around it or up and down. Click to mute or unmute. Each screen's row
shows a speaker and percentage: click the speaker to move the sound there, or mute it;
scroll over the row to change that screen's volume. Only one screen has sound at a time.

Full screen uses its own themed mpv controls. Hover the volume icon to unfold a slider
upward; scroll to change volume, or click the icon to mute. The channel buttons change
what is playing, and **BACK** returns to the den. Audio and subtitle menus are beside
the timeline. Your normal mpv settings stay separate. Volume follows you back to the
screen when you close the player.

### The number-pad remote

Press Super+KP 1, 2 or 3 to select BIG, SCOPE or SMALL. Its bezel lights up. While selected,
the number pad controls that TV. NumLock may be on or off. Super+KP 0, Escape or fifteen
seconds without a key returns the pad to its normal use. Super+KP 1/2/3 switches screens.

```text
           / Guide       * Sound here     − Volume down
       7              8 Channel up     9          + Volume up
       4 Previous     5 Mute           6 Skip
       1              2 Channel down   3          Enter Full screen
       0 Leave remote                  . Enter channel number
```

Press decimal, then the channel's digits. It tunes after a one-second pause; Enter tunes
immediately. While entering a channel, zero is a digit; Escape still leaves the remote.
These keys appear in SHORTCUTS, Super+K and Settings › Keys, where you can rebind them.
The [keys page](keys.md#den-tv-remote) has the defaults.

Commands use the same controls:

```bash
bromigos-live tv select big --json
bromigos-live tv remote volume-up --json
bromigos-live tv remote mute --screen scope --json
bromigos-live tv select none --json
```

An explicit `--screen` sends a single action without taking over your number pad.
To choose an episode, movie or YouTube video, use **Play…** in the app or
[Play on den TV](media.md#play-something-on-a-den-screen).
