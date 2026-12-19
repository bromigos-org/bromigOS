# DRIFTGLASS

DRIFTGLASS is the design language shared by bromigOS, BRODEC and the Bromigos
sites. In the canon, Earth only receives: everything on a screen is signal
coming in from the Drift, shown on glass. These are the words we use to talk
about it, so "make it more GLOW" or "that's FLARE, it should be EMBER" means
the same thing to everyone.

This is the vocabulary. The detailed tokens live with each product: bromigOS
themes ([theming.md](theming.md)), BRODEC's `DESIGN.md`. The rounded Ghost UI's
shapes, type and tokens are below, in [Shape and type](#shape-and-type).

## The three levels

Every surface sits at one level. The level decides how much light and motion
it may use.

| Level | Where | What it may do |
|---|---|---|
| **EMBER** | Bar and tray icons, status text, dense or text-heavy screens | No running motion. Colour and state only, plus a single short **Spark** when something changes. |
| **GLOW** | Pop-ups, panels, cards, settings pages, TUIs | Holograms and motion **inside the panel only**, and only in response to state (scanning, connecting, playing). Opens instantly. |
| **FLARE** | Hero moments: VECTOR's hologram, the FIELD OPS table, world wallpapers, the stage | Full effect. **One FLARE per screen.** |

Examples: the Bluetooth tray icon is EMBER; its pop-up is GLOW. VECTOR's
talking hologram is FLARE.

## The building blocks

- **Glass**: the translucent panel surface, in the world's colours.
- **Emitter**: the glowing base a hologram stands on.
- **Scanline**: the faint horizontal lines over glass and holograms.
- **Sweep**: the radar scan, shown while searching (devices, contacts, signal).
- **Pulse**: a slow breath while waiting or connecting.
- **Spark**: a one-time glow (about a second) when something succeeds or
  changes, then still.
- **Reading**: the rule that a glow always means something (a state, a level,
  a signal). Never decoration.
- **Hero**: the one FLARE element a screen may have.

### bromigOS Server's screens

The Server path in the installers and the server's first-start tour use the same blocks
around one recurring hologram: **the rack**, the vector gallery's own render, turning on its
Emitter (`desktop/art/server-rack.png`, 24 frames; `lib/bromigos_rack.py`, the same frames as
braille for the terminal; both made by `tools/installer-art/make.py rack`). Each step's hero
stands on a holo-table: Glass with the table's glow, a floor grid drifting toward you, the
Scanline passing down and lit corner brackets. The rack is this server in every picture: on
the network, with the way in seated on its front, taking its roles (each a module that lights
with a Spark), and while installing, a Sweep rises up it to the height done. The cards are
hologram tiles (a Scanline texture, the Emitter's light from the top). In the terminal the
rack turns beside each step's picture, lit by brightness with a Sweep row; the Linux console
and ASCII get a drawn rack with the same Sweep, and reduced motion holds one frame.

## Shape and type

The **Ghost UI** is DRIFTGLASS with friendlier shapes. It came from the approved Ghost
Shift design, and BRODEC's `docs/GHOST_UI.md` is its full spec. It keeps everything above:
the palette, the three levels, Scanlines on faces, the Emitter and VECTOR as the one FLARE.
What changes is geometry and type:

- **Rounded, borderless cards.** A card is a step lighter than the floor, with no frame.
  Rows are 16 px round, cards 20 to 22 px, sheets 26 px. Buttons and chips are pills.
- **Round ghost faces.** Each ghost shows its face in a circle, with a ring and a corner
  dot for its state. The face's motion is the state: a Sweep while it works, an amber Pulse
  when it needs you, one Spark when it's done, dimmed while it waits.
- **Sans for reading, mono for data.** Interface and body text is Geist, in sentence case,
  13 to 18 px. Geist Mono is only for ids, times, counts, paths and logs. Upper case is
  kept for VECTOR's name and small section captions.
- **Green is an accent and a state.** Text is the world's near-white ink. The world's
  primary colour marks the main action, a live value or a ghost at work.

The shift's desktop surfaces wear it (the window, Peek, the bar's island, notices, the Shift
panel and the tour), and so does all of Settings. Their windows get 14 px corners from a
Hyprland window rule. The graphical installer's desktop steps wear it inside the window
(rounded cards, buttons and progress bar, from its GTK stylesheet); the installer fills the
screen, and no window rule rounds its corners. bromigOS Server's steps, every other window,
the decks and the other panels keep the square DRIFTGLASS look for now.

### The tokens

Every renderer uses the same names, from BRODEC's `lib/src/design/ghost_tokens.dart`. On
bromigOS they're in `desktop/lib/bromigos_ghostui.py`: Python names as written below, and
`@ghost_<name>` colours in GTK's CSS.

| Group | Names |
|---|---|
| Surfaces | `canvas` (the floor), `side` (side panels and sheets), `s1` (cards, a selected row), `s2` (chips, the composer), `s3` (secondary pills, a chosen segment) |
| Ink | `ink` (text), `ink2` (secondary text), `ink3` (tertiary text and data) |
| Accent and states | `accent`, `accentText`, `onAccent`, `accentTint`, `done`, `amber`, `amberText`, `onAmber`, `amberTint`, `red`, `redText`, `redTint`, `info` |
| Lines and hints | `ring` (a card's hairline), `lineSoft` (a line pill's edge), `tipBg`, `tipFg`, `scrim`, `stage` (behind holograms) |
| Radii | `xs` 10, `sm` 12, `md` 14, `row` 16, `card` 20, `cardLarge` 22, `composer` 24, `sheet` 26, `pill` 999 |
| Type | `display`, `title`, `cardTitle`, `rowTitle`, `body`, `secondary`, `small`, `label`, `section`, `caption`, `callsign`, `micro`, `data` (the only mono role) |
| Motion | `sweep` 2.8 s, `pulse` 2.2 s, `spark` 1.3 s once, `fold` 150 ms, `hint` 120 ms, `sheet` 240 ms |

### How each world makes them

The Ghost Shift design was drawn in the Wick's green. bromigOS has eleven themes, so no
token is a fixed colour. Each one comes from the theme's own colour roles
([theming.md](theming.md#colorstoml)):

| Token | From the world's roles |
|---|---|
| `canvas`, `side` | `background` with 2.5% and 4% of the world's `white` |
| `s1`, `s2`, `s3` | `panel` with 5%, 9% and 15% of `white` |
| `ink`, `ink2`, `ink3` | `white`, `text` and `muted` (the static) |
| `accent`, `accentText`, `onAccent` | `primary`, `soft` and `background` |
| `accentTint` | `canvas` with 12% of `primary` |
| `done` | `primary` with 45% of `muted` |
| `amber`, `amberText`, `amberTint` | `warn`; `warn` with 35% of `white`; `canvas` with 10% of `warn` |
| `red`, `redText`, `redTint` | `danger`; `danger_text`; `canvas` with 12% of `danger` |
| `info` | `cyan` |
| `ring`, `lineSoft` | `soft` at 9%, `white` at 20% |

After mixing, text that would read below 4.5:1 on its surface is lifted toward white
until it reads, and so are the state colours below 3:1 on the floor. So a world can't
make an unreadable card. Under high contrast the roles are already the high-contrast
ones, and cards and pills get a solid 2 px edge.

## One source

Every renderer takes its colours, shapes, type, motion and company colours from one file,
`driftglass/tokens.json`, made by `tools/driftglass/export.py` from the worlds' roles with the
recipe above (the desktop's `bromigos_ghostui.py`; the board's `tokens.css` comes from the same
recipe). A copy in another product (BRODEC's Dart and Rust, the sites' CSS, the desk, the harness)
is generated from it and names the commit it came from; nobody types a token's value by hand. CI
fails when the file is stale (`--check`).

It also fixes what had drifted:
- **Company colours**: one set of eight, by the store's index, the board's (`--co-0` to `--co-7`),
  chosen apart from the states' colours. Colour is never alone: a company's chip says its name.
- **State by shape as well as colour**, so status reads in greyscale and at 7 px: needs you (a
  decision waits on a person) is an amber diamond, needs a look a triangle (red, or amber when only
  late), running or being fixed a dot with a halo (accent), not
  run yet a hollow ring (info), fine a dot (done), paused a short dash (static).

## Rules

1. **Readable first.** Plain labels and obvious controls; DRIFTGLASS is
   layered on top, never instead.
2. **Instant.** Nothing makes you wait for an animation: panels open in about
   120 ms or less, and motion never blocks input.
3. **Reduced motion** (`bromigos accessibility motion reduced`) turns every
   Pulse, Sweep, Spark and FLARE animation off; high contrast is respected.
4. **Every world.** It must read well in every world theme, the Wick included.
5. **Calm by default.** Nothing animates on the desktop or over other windows
   unless the user is looking at that surface.
