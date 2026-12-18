# Worlds

A *world* is a theme whose wallpaper is a living scene. Everything that moves in it shows
something real: your AI coding agents at work, your network traffic, your notifications,
your homelab's health, and whether you're at the keyboard. The *live layer*, the program
that draws the animated background, draws it behind your windows.

bromigOS ships four worlds: Mire, Tidewell, Rime and Sunder. The default theme, the Wick,
has the den instead: a painted radio room with live screens. This page says what each thing
in them shows, describes the worlds planned next, and is the playbook for building one.

- To build a world, start with [Building a world](#building-a-world) below. The format
  is in [theming.md, "Make a world"](theming.md#make-a-world), and the art tooling in
  [art.md](art.md).
- Every element of the live layer, with its data and settings, is in
  [live/docs/ELEMENTS.md](../live/docs/ELEMENTS.md).
- For users, the manual's [Themes and worlds](../manual/src/themes-and-worlds.md) page.
- The [glossary](../manual/src/glossary.md) defines bromigOS's terms.

In the Bromigos stories, each world is the view from a *post*: one of the relay stations
on the worlds of the Drift. The post's *keeper* is in the scene. The stories themselves
are in the Bromigos world bible, `agents/LORE.md` in the platform repository, which is
private. The sections of three shipped worlds are copied here, under
[The worlds' stories](#the-worlds-stories). The rest of this page is the product side.
Which creature shows which reading is product design, not canon, so it lives here and
never in the world bible. If a keeper or post is renamed there, rename
it here too.

<!-- site:worlds-rules -->
## What every world does

- **Every moving thing shows real data.** If a source isn't available, what it drives
  isn't drawn. Nothing moves for decoration.
- **"Needs you" always looks the same.** Something turns to face you and signals: a
  machine turns and flashes its eyes, a leviathan breaches. Learn the gesture once and
  you can read it in every world.
- **The keeper mirrors you.** The keeper works while you work, dozes when you're idle and
  sleeps when the screen locks.
- **The ambient creatures follow you too.** They're busy while you work, settle when
  you're idle, and sleep or vanish when the screen locks.
- **The real clock drives day and night.** The moon shows its real phase.
- **VECTOR appears as something carrying his line.** VECTOR is the desktop's AI assistant.
  In the stories he never leaves his own post, so in each world he's a drone or a lamp,
  never VECTOR in person.
- **Login wakes the world.** At login, the world's lights come on one by one: the roll
  call.
- **The emblem keeps to its rules.** A world's version of the burn-in emblem carries a
  motto, never a callsign or a frequency ([theming.md](theming.md#the-emblem)).
- **Reduced motion is respected.** Under the `reduced` setting, a world keeps its look
  and its life at 0.4 of the pace, with no parallax, flicker, flashes or craft. Under
  `still`, it holds one picture and draws it again only when what it shows changes
  ([accessibility.md](accessibility.md)).

> **Planned.** These are designed but not built yet:
>
> - real weather from your location, as an opt-in;
> - a spoken roll call at login, where the post checks in and signs off with
>   **STILL LIT.**;
> - a screensaver of each world's own. Today every theme shares the Drift screensaver, in
>   its own colours. A world can have its own lock screen, as Rime does.

<!-- site:worlds-sources -->
## Where the data comes from

| Source | What it is | Comes from |
|---|---|---|
| Agents | AI coding agents run by herdr: working, needs you, finished | herdr |
| Agents working | herdr's working agents, plus busy Claude Code sessions outside herdr | herdr, the process list |
| Network | Throughput, split into download and upload | this machine |
| Notifications | Desktop notifications, with critical ones flagged | this machine |
| CPU | This machine's load | this machine |
| Activity | Whether you're working, idle or locked | this machine |
| Lab health | Your homelab's services: up, degraded or down | `bromigos-homelab` |
| Local models | How hard your homelab's local models are working | `bromigos-homelab` |
| Fills | A personal plugin's fill events: a win, a loss or an opening | a personal plugin |
| Clock | Local time; the moon's phase is computed from it | this machine |

herdr is the terminal workspace manager for AI coding agents that bromigOS can install.
On a desktop without herdr, a homelab or the personal plugin, what those sources drive
simply isn't there, and the world is quieter. That's the first rule at work, not a
fallback to fake data.

<!-- site:world:mire -->
## Mire

![Mire: a stilt shack with a lantern-lit porch over black water, a sunken gunship
overgrown with moss, and fireflies under huge trees](images/world-mire.webp)

**Feel.** A bayou at night that swallowed a war. It's humid, slow and watchful, and kind to
whoever is on the porch.

**Look.** Black water, green mist, huge twisted trees hung with moss, lily pads and
firefly light. The palette sits close to the Wick's greens. The lantern on the shack is
the one warm light.

**Scene.** The stilt shack is the focus. Hollis sits in his rocking chair under the porch
lantern, with his boat tied below and the relay mast above. Across the water, a crashed
gunship from the Ledger Wars lies half-sunk, overgrown, its engine still glowing faintly.
Wreckage breaks the lily pads. Old war machines, the Sleepers, wade among the wrecks. The
designs are all original.

**Keeper.** Hollis Crane, fishing off the porch.

| What you see | What it shows |
|---|---|
| A half-sunk Sleeper's head, hand, shoulder and crown, in the foreground water | Your first four agents |
| Sleepers wading among the wrecks | Up to eight more agents |
| Hollis in his rocking chair | You: working, idle or locked |
| Rain, mist and lightning | Agents working, local models and the CPU |
| Fireflies | Network throughput |
| Craft crossing the sky now and then | Network traffic |
| Herons | Notifications |
| Frogs and crickets | Whether you're working |
| The light on the relay mast | Your homelab, all green |
| Two eyes, then a long shape by the stilts | Trouble in your homelab |
| A small drone by the porch lantern | VECTOR |
| Hollis's fishing line | A personal plugin's fills |
| The tube set on the porch | Den TV, when a channel is on. Hollis hosts its guide. |

How they behave:

- **The Sleepers.** When an agent starts, bubbles rise and a piece of the Sleeper breaks
  the surface, its eyes flickering on. While the agent works, the eyes glow steadily and
  light the water. When it needs you, the piece rises a little, turns to you and its eyes
  flash amber, or red on an error. When it finishes, it sinks back and rings spread.
- **Hollis** works the line and rocks while you work. His hat tips down when you're idle,
  and he dozes in his chair when the screen locks.
- **The rain** is a drizzle while agents work, harder with more of them. It's heavier while
  your homelab's local models generate, and a downpour with thunder when the CPU runs high.
  It eases in over seconds and off over a minute, back to mist and fireflies. The
  fireflies go to ground in the rain.
- **The craft** are a Drift long-hauler, Pip Arro's Petrel on a parts run, and a Picket, a
  sentry drone still flying its patrol. One crosses behind the far trees every few
  minutes, sooner with more traffic. `bromigos anim off ships` turns them off.
- **A heron** lifts from the reeds for each notification. For a critical one, a heron
  flies straight at the glass.
- **The frogs** croak and hop between the pads while you work, and sit still when you're
  idle or locked. **The crickets** chirp often while you work, less when you're idle, and
  not at all when locked.
- **The thing in the water** shows as two eyes by the stilts when your homelab is
  degraded, and a long shape too when something is down. It's never shown whole.
- **The drone** turns to you when VECTOR speaks.
- **The fishing line** goes taut on a fill. Hollis lands a fish for a win, and a boot comes
  up for a loss.

> **Planned for Mire.** The lock screen: moss grows over the emblem while the lantern
> stays lit. More sounds: water lapping the stilts, the rocking chair's creak, Hollis's
> radio, a Sleeper's servos waking.

<!-- site:world:tidewell -->
## Tidewell

![Tidewell: a lighthouse on a rock above a night sea, trawlers at the surface, and
glowing creatures, fish and jellyfish below the waterline](images/world-tidewell.webp)

**Feel.** An ocean world at the edge of a storm: vast, cold and full of song.

**Look.** Slate water and sky, rust-red hulls, and the cyan of the Choir's light under the
swell. The lighthouse beam is the brightest thing in the scene.

**Scene.** Mostly underwater. The waterline sits high, about a fifth of the way down. Above
it is a strip of night sky and sea, with Greywater Light small in the corner on its rock,
the Sliver. Below is the sea itself: kelp on rock shelves, clouds of small glowing fish
(lampfry), jellyfish rising through the moonlight, and the dark deep where the Choir
glide.

**Keeper.** Maren Holt, in the lamp room, logging the Choir's songs.

| What you see | What it shows |
|---|---|
| The Choir, great glowing leviathans | Your agents, one each |
| Maren in the lamp room | You: working, idle or locked |
| Trawlers at the surface | Network traffic: downloads come in, uploads head out |
| Craft crossing the sky now and then | Network traffic |
| The swell, and the light patterns under it | The CPU |
| Greywater Light's beam | Your homelab's health and its traffic |
| The linebloom, a glowing reef down the rock | Your homelab's health |
| A storm with lightning | Something in your homelab is down |
| Jellyfish blooms | Notifications |
| Lampfry and seabirds | Whether you're working |
| Resident jellyfish | Nothing: they're the water's own life |
| A lamp-drone circling the gallery rail | VECTOR |
| Veilwings and burrs | A personal plugin's fills |
| A salvaged monitor on the kelp shelf | Den TV, when a channel is on. STATIC hosts its guide. |

How they behave:

- **The Choir** glide through the open water with a cyan glow while their agents work.
  Some swim far off, behind the kelp. When an agent needs you, its leviathan rises and
  breaches with light and spray, then waits glowing under the surface and breaches again
  now and then. When an agent finishes, it dives, leaving a glowing trail.
- **Maren** writes at her desk while you work, sits back when you're idle, and sleeps on
  the logbook when the screen locks.
- **The trawlers** coming in are downloads, and those heading out are uploads.
- **The craft** are rig-hoppers with a container slung under them, a trawler's
  fish-spotter, Pip Arro's Petrel and a Drift long-hauler far up. They fly above the
  trawlers' masts. `bromigos anim off ships` turns them off.
- **The beam's colour** shows your homelab's health. It turns faster with more incoming
  requests. With no homelab data, the lamp is dark.
- **The linebloom** breathes calmly in its own colours, violet, pink, orange, gold and
  cyan, while every node and service is up. It turns amber on a warning, and pulses slowly
  red on an alert.
- **A jellyfish bloom** rises through the water for each notification. It's red when the
  notification is critical.
- **The lampfry** drift in slow clouds under the moonlight while you work. They're dim and
  nearly still when you're idle, and gone when locked. **The seabirds** wheel round the
  light while you work, settle on the islet when you're idle, and are gone when locked.
- **The fills:** a pair of green veilwings sweeps in low for a win, and one smaller, paler
  veilwing for an opening. Two burrs with coal-red lights rise out of the deep for a
  loss.
- **The tide** follows the real moon.

> **Planned for Tidewell.** Rain and fog from the real weather. A screensaver that dives
> slowly into the deep among the Choir. The lock screen: the beam turning over the emblem.
> Sounds: waves, a buoy bell, a foghorn, and a song phrase for each agent, so you can tell
> which one is calling.

<!-- site:world:rime -->
## Rime

![Rime: Station Nine, a corrugated hut half-buried in a glacier, its dish and mast against
the aurora, a lit window onto the radio bench, and clear blue ice in front](images/world-rime.webp)

**Feel.** An ice moon that kept calling for ten years with nobody answering: lonely,
stubborn and bright.

**Look.** White snow and black rock, sharp clear ice, the aurora's green and cyan, and the
warm orange of the window and the door lamp. It reads white and black, never the ocean's
blue.

**Scene.** Station Nine on the glacier at night: a corrugated hut with a long-range dish and
a lattice mast, the flame cut into its steel door and frosted white. Through the lit window
is the radio bench with its small monitor. Mountains ring the plain, the dead colony's
workings are out on it, and clear blue ice breaks through the snow in front.

**Keeper.** Juno Varga, at the radio bench.

| What you see | What it shows |
|---|---|
| Ice-crawlers, floodlit walkers from the dead workings | Your agents, one each |
| Juno at the radio bench | You: working, idle or locked |
| The aurora | Network throughput |
| A signal flare from a wildcat camp | Notifications |
| The blizzard | The CPU |
| A Frostback's shadow under the clear ice | Trouble in your homelab |
| The light on the mast | Your homelab, all green |
| A small heated drone at the window | VECTOR |
| Ice-foxes by the door | Whether you're working |
| Craft crossing the sky now and then | Network traffic |
| The monitor on the radio bench | Den TV, when a channel is on. Juno hosts its guide. |

How they behave:

- **The crawlers** walk the plain with their floodlights on while their agents work. One
  that needs you stops, turns to the hut and flashes its lights. A finished one parks and
  its lights go out.
- **Juno** talks into the mike while you work, sits back with a mug when you're idle, and
  sleeps on her folded arms at the bench when the screen locks.
- **The aurora** brightens and dims with your network's throughput.
- **A flare** goes up from a camp at the dead workings for each notification, two red ones
  for a critical one.
- **The blizzard** is still air while the CPU is quiet, then flurries, then a whiteout.
- **The Frostback** is a shadow passing under the clear ice when your homelab is degraded,
  larger and nearer when something is down. It's never seen whole.
- **The foxes** play in the lee of the hut while you work, curl up when you're idle, and go
  to their den when the screen locks.

Every asset of Rime was made on the lab ([Lab only](#lab-only)). Its recipes are in
`themes/rime/art.toml`.

- **Juno, the aurora and the flares** are video loops made on the lab: Juno talks, sips
  and breathes in the window, the curtains of the aurora ripple, and a flare burns as it
  rises.
- **Craft** cross the sky now and then, for network traffic: a Drift long-hauler, Pip
  Arro's Petrel on a parts run, and a wildcat crew's ore lifter. `bromigos anim off ships`
  turns them off.
- **Sounds:** the wind over the glacier, Juno's radio, the dish slewing, a crawler's tracks
  far off, and the ice settling. They're synthesised in code (`theme/tools/synth.py`) until
  the lab has a sound-effects model.
- **The lock screen:** Rime's own plate, its scene through a frozen window, and frost that
  creeps over the burn-in after the screen locks ([theming.md, "A world's lock
  screen"](theming.md#a-worlds-lock-screen)).

> **Planned for Rime.** A drill rig for a personal plugin's fills. Loops for the crawlers
> and the foxes, which need a matte the lab's video model doesn't make yet.

<!-- site:world:sunder -->
## Sunder

![Sunder: the Spine at night, a relay mast welded on a fallen cruiser half sunk in the dunes,
Tamsin sorting salvage under it, and fallen Drift craft with their clans' lamps](images/world-sunder.webp)

A salvage desert of wrecks and clans: hot, bright and resourceful. Ochre dunes, the hulls
of fallen dreadnoughts, a white sun and a small red one, and patched sailcloth.

**Scene.** The Spine at night: the relay mast welded to a fallen cruiser's spine, half sunk
in the dunes, its flame a weld bead worn bright. Beyond it lie other wrecks, a Drift
long-hauler and an ore hauler come down long ago, with the clans' lamps in their hulls,
and the small red sun's last glow on the horizon.

**Keeper.** Tamsin Rook, sorting salvage on the Spine with her toolbag and lantern. She works
while you work, rests against the mast when you're idle, and sleeps under a tarp when the
screen locks.

- **Agents:** salvage rovers (a working name), small tracked machines crawling the dunes.
  One that needs you turns toward the Spine and flashes its lamp. A finished one parks in the
  Spine's lee.
- **Network:** night caravans of armoured cargo-beasts, longer with more traffic.
- **Notifications:** a heliograph flash from another wreck.
- **CPU:** a sandstorm, from clear air to a full storm.
- **Lab health:** the sky, from clear to hazy orange to a red storm-wall.
- **VECTOR:** a scout drone with a wind-vane, hovering off the spine.
- **Activity:** scrap lizards sun on the plating while you work, and hide when you're
  idle.
- **Craft overhead:** the Drift fleet that crosses Rime's sky passes here too, for network
  traffic.
- **Clock:** the scene's light follows the real time.
- **Sound:** wind over sand, sailcloth snapping, metal ticking as it heats and cools,
  crane cable creaking.
- **Lock screen:** its own plate, the scene through a wreck's sand-pitted cockpit window, and
  sand that drifts over the burn-in after the screen locks.

> **Planned for Sunder.** A salvage crane for a personal plugin's fills: it lifts a hull plate
> cleanly for a win, or drops it for a loss. The twin suns in the sky, following the real
> time. The agents' name, salvage rovers, is a working one: the world bible's owner settles it.

<!-- site:world:wick -->
## The Wick's den

The den is the default theme's live background. It isn't a world in the format sense:
the live layer draws it directly, with no `world.toml`. Its main elements:

| What you see | What it shows |
|---|---|
| The oscilloscope by the desk | Network throughput over the last 48 seconds |
| The big monitor's relay map | Your homelab's nodes and links |
| The two meters on the desk | CPU and GPU load |
| The rain of glyphs | CPU load |
| Bursts in the rain | Notifications and homelab alerts |
| Pulses on the floor grid | Download (toward you) and upload (away) |
| Ships and debris outside | Network traffic |
| The relay station's beam | Your homelab, all green |
| An amber or red tint | Running hot, or something down |
| A sweep across the screen | This machine's parts, with live readings |

The full list, with each element's data, code and settings, is in
[live/docs/ELEMENTS.md](../live/docs/ELEMENTS.md).

The den doesn't show your agents. The Swarm deck (**Super+Shift+S**) does, as starships.

> **Planned for the den.** Agents as craft in the den, with the same "needs you" gesture
> as the worlds.

## The worlds' stories

These are the stories of Mire, Tidewell and Rime, copied word for word from the Bromigos
world bible. Read a world's story before you design or paint anything for it. What each
thing on screen shows is in that world's section above.

Don't edit a story here. A change starts in the world bible and is copied over. Sunder's
story isn't here yet, because its names and lore are still being reviewed.

### Mire's story

**The bayou that swallowed a war.** Mire was a Ledger Wars jungle front, fought
over for reasons kept in a ledger somewhere else. When the money moved on, the
front was simply left. There was no withdrawal and no burial detail. The
cartels stopped paying, the transports stopped coming, and over the years the
black swamp water rose over the trenches, the gun pits and the landing grounds
alike. What stands above it now are trees, huge and twisted, their roots
arched like ribs and their branches hung with moss to the waterline. Lily pads
cover the still channels. Mist lies on the water most mornings, and fireflies
fill it most nights. The front's last gunships came down in the final weeks, when nobody
was paying for fuel or recovery, and they lie where they fell: hulls half-sunk at
angles in the channels, canopies cracked, the swamp growing through them. Torn
nacelles, wing fins and rusted turrets break the lily pads all across the water.

**The Sleepers.** The front's exo-frames are still out there. They were the
kind the war made best, frames that learned their pilots so well the pilot
became optional, and nobody came back for them. Moss grows thick on their
shoulders and herons nest in their hatches. Mostly they stand in the water like
trees. Then, for no reason anyone can give, one wakes. Its eye-lamps come up
and it wades off across the bayou with nobody aboard, on some errand that ended
decades ago. Locals call them **the Sleepers** and steer round them. The war
left its weapons alive, self-aware and unemployed everywhere it went. Mire is
where some of them stand in the water and think about it.

**The post.** A stilt shack stands on the water at the edge of the old front.
It has a tin roof, a porch lantern, a rocking chair and a radio mast taller
than the trees around it. The relay is bolted to the mast, and the flame is
scorched into its housing just above the flood line.

**The mark.** Mire signs with that housing as it looks at night: the black flame
standing on the flood line, its reflection broken by the ripples, and two eye-lamps low
in the water beside it, one of the Sleepers watching. Reeds fill the tuning gap, with
a cattail at twelve o'clock. The ring is firefly green on black water, and its motto
is Hollis's answer to anyone who asks why he stayed:
`NOTHING HERE IS FORGOTTEN · ONLY SLEEPING ·`

**The keeper.** **Hollis Crane** fishes from the porch. He was Relay Corps, a
signals man posted to keep the front's garrisons talking, and when the war
moved on he stayed. Ask him why and he'll talk about the fishing. He is the
oldest Lamplighter, and the one the others call when a part has no drawing
left: he fixes what nobody else remembers how to fix, mostly by remembering. He
talks to the war machines. The Sleepers wade past his porch like neighbours out
for the evening, and he tells them the news. He is also the only keeper who
claims to have met BLACKFLAME, once. He won't say where.

**What lives there.** Herons stand in the reeds and lift off together when
something moves. Frogs and crickets keep up the night. And there is something
big in the water. People have seen the eyes, low and wide apart, and a long
shape near the stilts that leaves no wake. The locals don't name it. Some
nights Hollis leaves a fish on the bottom step, and he doesn't name it either.

**Over the trees.** The war's machines don't only stand in the water. The front's
**Pickets**, unmanned sentry drones, still fly their patrol circuits over the
channels decades on: lean armoured wings in scorched olive paint, one amber optic
sweeping for an enemy that left, swamp moss trailing from their empty hardpoints
where they roost on the wrecks. Hollis waves at them. Higher up, now and then, a
Drift **long-hauler** crosses the stars on its way somewhere that pays, and when
there are drawings to carry, Pip Arro's **Petrel** comes in low over the cypresses
and blinks its lamps at the porch.

### Tidewell's story

**The ocean world.** Tidewell is ninety-nine parts ocean and one part rust.
Its colonies stand on sea platforms, the old drilling and survey rigs of the
migration years, lashed together over generations by catwalk and cable.
Trawlers work the shallows and cargo haulers run between platforms. Jellyfish
blooms light whole bays, and storms come in from three horizons at once.

**The Choir.** Down in the deep live **the Choir**: vast bioluminescent
leviathans, seen from the surface only as slow light moving under the swell.
Their songs travel on the old analog bands, and every trawler radio on Tidewell
picks them up as long tones under the static. Sailors swear that sometimes
they hear a song before it's sung: the radio carries a phrase, and seconds
later the same phrase comes up through the hull. Nobody has proved it, and
nobody on Tidewell is trying to. Nobody hunts the Choir either. Ask a trawler
crew why and every crew gives the same answer: *they're listening.*

**The post.** **Greywater Light** stands on **the Sliver**, a knife of black rock
that breaks the surface a few hundred metres from the oldest platform: the only
land on Tidewell anyone has charted. The lighthouse is small, older than the
platforms, and nobody agrees who built it. Its lamp was the colony's weather and
distress beacon; it went dark in the Switch-Off and came back with a relay in its
lamp room. The flame is painted on the bell buoy that rides off the rock's lee.
Below the Sliver the rock drops away into kelp shelves and then the deep, and most
of what matters on Tidewell happens down there.

**The mark.** Greywater Light signs with the flame riding the swell, as it rides on
the bell buoy, and under the swell the long back of one of the Choir passing as a line
of light. The tuning gap is a stretch of song from Maren's log, with the loudest note at
twelve o'clock. The ring is the Choir's cyan on deep water, and its motto is the
post's whole job:
`THE DEEP SINGS FIRST · SOMEONE WRITES IT DOWN ·`

**The keeper.** **Maren Holt** keeps the light, and she logs the Choir's songs:
time, bearing, depth and the shape of every phrase. She is the network's ears.
She hears trouble first, as a change in the Choir or a change in the static,
and the other posts have learned to take her calls before anyone else's. Her
logs are the best record of the Echo that anyone in the network keeps. They
are a record, not a proof, and she has never called them more. One song in
them sounds like the sign-off on 142.59. She logged it the way she logs the
others.

**What lives there.** Besides the Choir, there are seabirds on every rail and
jellyfish blooms that drift in on the tide, and under the platforms the water is
never dark for long. **Lampfry**, finger-long drifters that each carry a warm lamp
of their own, travel in loose slow clouds that light the kelp like a town seen from
the air. The trawlers net them by the ton, and a platform can live or starve on a
season's run. **Veilwings** glide through the kelp shelves on wide wings like glass
silk, veined with green light, and a crew that sees one cross the bow counts on a
good haul. And now and then a **burr** drifts up out of the deep: a dark knot of
needle spines with a coal-red light smouldering inside. Nobody eats a burr and
nobody nets one on purpose. Crews call them bad luck, and when one fouls a net they
cut the net loose rather than touch it.
Down the Sliver's flank, where the relay's old sea cable runs from the lamp room
into the deep, grows **linebloom**: a reef of glass-stalked polyps that took to the
cable for its warmth and now covers the rock along its whole length. Its light is the
line's: a calm cyan while the relay is sound, amber when it labours, a slow red pulse
when it fails. Maren reads it like a barometer, and so does every crew coming home
past the Sliver after dark.

**Over the water.** Between the platforms the sky has its own traffic.
**Rig-hoppers**, squat rust-orange rotor lifters, run supplies from rig to rig with
a container slung beneath them on four cables, and every trawler crew that can
afford one flies a **fish-spotter**, a little float-footed autogyro that goes ahead
of the boat to find the shoals. Long-haulers pass far up, and Pip Arro's
**Petrel** comes in past the Sliver when Greywater Light has a part on order.

### Rime's story

**The ice moon.** Rime was a mining moon, and in the Switch-Off it was switched
off. Its ore contracts went to a receiver, and its relay found no buyer. The
crews were shipped out on the last paid transport and the colony went quiet.

**The post.** **Station Nine** is a relay hut on the glacier, half-buried by
now, with a long-range dish on its roof. For ten years after the Switch-Off it
transmitted into the blizzards and nobody answered. The flame is cut into the
hut's steel door. Every night frost fills it white, and every morning it is
scraped black again.

**The keeper.** **Juno Varga** was a miner who refused to leave. She kept the
dish turning and the hut warm for ten years of unanswered calls. She will tell
you she doesn't know who cut the flame into the door. Now, when anyone on any
band calls out and nobody else hears, Juno is the first to answer. She once
answered a roll-call from a post that doesn't exist yet. She logged its name.
Nobody has built a post by that name.

**What lives there.** The old ice-crawlers still run: tracked, floodlit walkers
that wildcat crews brought back from the dead workings. Ice-foxes den in the
lee of the hut, and the aurora hangs over the glacier most nights. Under the
glacier, something colossal moves. Crews call them **Frostbacks**, and nobody
has seen more of one than a shadow passing under the ice.

## Building a world

This is the playbook for turning a colour theme into a world. It comes from how Mire and
Tidewell were built, and from what they lacked at first. The format reference is
[theming.md, "Make a world"](theming.md#make-a-world). The art tooling is
[art.md](art.md). What may ship is [ASSETS.md](ASSETS.md).

### Lab only

**Every asset of a world is made on the lab's own models, through its ComfyUI and its
tools.** That covers the concept boards, the scene, the creatures and the keeper, the
loops, the TV's art, the emblem and the previews. No asset of a new world goes to a cloud
model.

- A new world's `art.toml` says `lab_only = true`. `bromigos art init <world>` writes it
  that way. With it, `bromigos art` refuses a model that isn't a lab workflow
  (`homelab:<workflow>`) or a provider that isn't a ComfyUI. An asset that names neither
  never falls through to the cloud, whatever `create.toml` says.
- `tools/assets/check-lab-only.py` runs on every pull request. It fails when a world's
  `art.toml` lacks `lab_only = true` or names a cloud model, or when its `art.log.jsonl`
  records a cloud job or credits.
- **If the lab can't make something well, that's a lab ticket, not a cloud call.** Say
  what's missing, such as a model to add to the lab or a workflow to build, and file it.
  The asset waits for it.
- Mire and Tidewell were made before this rule, partly on a cloud service. They are the
  only exceptions. Their recipes stay as the record of how they were made.

The lab's models and their licences are in [art.md](art.md#art-made-on-a-comfyui). Use
only models whose licence lets the art ship: Qwen-Image-2512, Qwen-Image-Edit-2511, Wan
2.2, SeedVR2, Lucida and BiRefNet are Apache-2.0 or MIT. Qwen-Image 2.1 is
non-commercial, so it never makes a shipped asset. Each job's licence is in the log.

### What a finished world contains

| Part | What it is | Where |
|---|---|---|
| Lore | The post, its keeper, what lives there, its mark and motto, as a short public blurb | `theme.toml` `canon`; the world bible holds the rest |
| Concept boards | Three genuinely different takes on the post, and the one picked | `art/boards/` (not in Git); the pick noted in `art.toml` |
| Scene | The painting at night, 2560×1440, split into layers back to front | `backgrounds/layers/NN-name.webp`, `backgrounds/comp.webp` |
| Living backdrop | Optional: a seamless loop of the whole scene | `live/loops/backdrop.mp4` |
| Creatures | One kind for agents, and kinds for the network, notifications, lab health, fills and your activity | `live/actors/`, `live/loops/` |
| Keeper | Three states: working, dozing and asleep, plus a pose for an event | `live/actors/`, `live/loops/` |
| Craft | Ships crossing the sky now and then, for network traffic | `live/actors/craft-*.webp` |
| Live layer | Every element bound to a real signal | `live/world.toml` |
| TV | Optional: a screen in the scene that plays Den TV | `[tv]` in `live/world.toml` |
| Sounds | Optional: ambient cues by your activity | `live/sounds/*.wav` |
| Emblem | The burn-in in the post's colours, with its motto, gap and sigil | `emblem/emblem.toml` and the built kit |
| Colours | The colour roles, kept equal to its `wick-<world>` twin if it has one | `colors.toml` |
| Panels | Keep-clear areas over the scene's focal points, and a layout made for it | `widgets/layout.toml` |
| Holograms | The post and its creatures for VECTOR's gallery | `holo/` |
| Intercept | The static at login and unlock | `theme.toml` `[intercept]` |
| Previews | The switcher's card, and the docs' and site's pictures | drawn by `bromigos theme previews` |
| Tests | The checks below, passing | |
| Docs | Its section on this page, its rows in ASSETS.md, the manual and the site | |

The lock screen and the screensaver are shared by every theme for now (see
[What every world does](#what-every-world-does)).

### Stages

Build a world in this order. Each stage ends with something you can look at.

1. **Lore.** Read the post's entry in the world bible. Write the scene, the keeper's three
   states, which creature shows which reading, the mark and the motto. Keep to the bible's
   tone and use original names only. Its design goes in [Planned worlds](#planned-worlds)
   first, in the same shape as the others, so the worlds can be compared. Only a finished,
   public-safe blurb goes into this repository. A second model reviews the lore against
   the bible before anything is painted.
2. **Three concept boards.** Paint three takes on the post that genuinely differ: a
   different viewpoint, time, composition or palette, not three crops of one idea. Make
   them from a grey blockout of the layout with Qwen-Image-Edit-2511, or from text with
   Qwen-Image-2512, on the lab. Put each next to Mire and Tidewell, and next to the
   shipped holograms of the post, so the comparison is fair.
3. **Pick.** A vision judge from a different model family than the one that wrote the
   prompts scores the boards against the brief: the universe's kitbashed, used look,
   bright and varied colour, a clear focal point, room for panels, and space for every
   creature the mapping needs. A person or a lead makes the final call (see
   [Who decides](#who-decides)).
4. **The scene.** Paint the chosen board up to 2560×1440 at night, with masked edits for
   each piece the mapping needs: where agents appear, where the keeper sits, the TV. Paint
   the moving things *out* of the plate, so the live layer can draw them. Split it into
   layers back to front, and write fixes back into the layers with
   `theme/tools/plate-patch.py`.
5. **Creatures and the keeper.** Paint each on a plain ground, in the scene's light. Cut
   it out with Lucida. Animate it with Wan 2.2 and loop it with `theme/tools/glow-loop.py`.
   The keeper needs working, dozing and asleep. A creature for agents needs a `front` view
   for "needs you".
6. **The live layer.** Write `live/world.toml`: layers, water, clock, effects and actors,
   each bound to a real signal. Try every state on a desktop with
   `bromigos-live world set` and `bromigos-live world event`. Write the rendered states to
   a folder for review.
7. **The TV.** If the world has one, paint the set into the scene on the lab, cut it out,
   and give its glass to `[tv]` ([A world's TV](#a-worlds-tv)). Not every world needs a
   TV.
8. **Panels and the emblem.** Mark the focal points as keep-clear areas, and make the
   layout for the scene. Write `emblem/emblem.toml` and build the kit. A new gap or sigil
   needs drawing code in the emblem builder first.
9. **Previews and tests.** Draw the switcher's previews and the docs' pictures, and run
   every check below.
10. **Docs and the site.** Move the world from "Planned" to its own section here, add its
    rows to ASSETS.md, update the manual's
    [Themes and worlds](../manual/src/themes-and-worlds.md) page, and the site.

Mire and Tidewell's first comps were painted from text, then fixed with masked edits:
Mire took four more edits for the gunship, the stars, the Sleeper's pieces and an empty
porch. Painting from a blockout first saves most of those edits.

### How the art is made and logged

Every asset is a recipe in `themes/<world>/art.toml`, and every job is a line in
`art.log.jsonl` ([art.md](art.md)).

```bash
bromigos art init rime          # a new world's art.toml, lab-only
bromigos art status rime        # what's made, missing, stale or new
bromigos art plan rime          # what a run would make (0 credits on the lab)
bromigos art run rime           # make it, and log each job
```

- Pin each asset to a lab workflow: `model = "homelab:qwen-image-edit-2511"`.
- Keep prompts in `art/prompts/` with `prompt_file`, or inline. The log holds only the
  prompt's hash.
- A local step, such as a layer split or a resize, is a `command` asset, so the chain
  from board to shipped file is all in one file.
- Art made by hand, or by a script outside `bromigos art`, is recorded with
  `bromigos art mark`, with `--by` saying what made it.
- Run one GPU job at a time on the lab, and check that the voice service stays healthy
  while it runs.

Holograms and STATIC's art use their own logs (`holo/generations.jsonl`,
`mascot/provenance.jsonl`) with the same fields: the model, its licence, the seed, the
prompt and the credits.

**The layer split** runs on the lab too ([art.md, "Split a plate into
layers"](art.md#split-a-plate-into-layers)). Mire's and Tidewell's layers were split
outside this repository, before it existed.

### A world's TV

Den TV is the den's television: your own videos as channels, on the clock. A world can
host it on a screen that belongs in its scene, such as a tube set on a porch or a salvaged
monitor on a dock. The screen is optional, per world.

![Den TV on Mire's porch set and Tidewell's drowned monitor, each playing one of STATIC's
bumps](images/world-tvs.webp)

How a world hosts it:

- **The set belongs to the scene.** It's painted into the plate on the lab, with a masked
  edit, and cut back out as its own sprite (`theme/tools/set-patch.py`). It sits among the
  layers at its depth, lit by the hour like them.
- **The glass is a quad.** Its four corners, in plate pixels, are where the live layer
  maps the picture, in perspective, through a tube's curve or a flat panel.
- **It's Den TV's big monitor.** The same channels, controller, hover menu, remote, CLI
  and guide. The den's two small screens play nothing in a world, and keep their tuning
  for when you're back in the den.
- **It has a host.** STATIC hosts the guide, as in the den, or the world's keeper does,
  with a still of the keeper for each state.
- **Switched off, it's the painting.** On its own channel, nothing is drawn on the glass.
- **It's optional.** A world without `[tv]` has no TV. A TV should fit the post, so not
  every world gets one.

The format is in [theming.md, "A world's TV"](theming.md#a-worlds-tv).

### The checks

| Check | What it proves |
|---|---|
| `python3 tools/assets/check-lab-only.py` | The world's art is all made on the lab |
| `bromigos lab models check` | Every model that made a shipped asset has a clean licence, or a decision in ASSETS.md |
| `python3 tools/assets/check-blocked.py` | No blocked file is committed |
| `bromigos theme previews <world> --force` | The world draws in the real desktop, headless |
| `tools/theme-switcher/render.sh <outdir> --theme <world>` | Its switcher card draws offscreen |
| `tools/theme-switcher/check.py --previews <dir>` | Its preview exists, isn't blank, differs from the others, and every part of the switcher has a hover hint |
| `python -m unittest discover -s live/tests` | The live layer still loads every world, and its TV is whole |
| `python3 live/tests/offscreen_world_tv.py` | Its TV plays a test pattern, shows nothing when off, and leaves the rest of the scene alone (by hand, on a GPU) |
| `bromigos accessibility check <world>` | Its colours meet the contrast targets, normal and high |

Every render is headless. Nothing opens a window on a screen, reads the screen or plays
sound.

### Who decides

These stay a person's call, or a lead's, never a builder's alone:

- the pick between the concept boards;
- a new keeper, post or creature name, since the world bible owns names;
- shipping an asset: its row in ASSETS.md says who decided, and when;
- adding a model to the lab, since its licence decides what the art may be used for.

### How others document this

Two outside practices shaped this page:

- **The Diátaxis framework** splits docs into tutorials, how-to guides, reference and
  explanation. Here, this playbook is the how-to guide. theming.md and art.md are the
  reference. The world bible is the explanation.
- **A game studio's art bible** fixes the look before production: style frames, palette,
  silhouettes and what's off-limits. Here, that's the concept boards and the pick, done
  before the scene is painted.

## Planned worlds

> **Planned.** None of these worlds is built, apart from Sunder. Cinder has its live layer
> (stage 6) but not yet its panels, emblem and previews. Lowtown, Highwind and Deepvein
> ship today as colour themes, with the den behind them. Cradle has no theme
> yet. The order of work is Cinder, then Lowtown, Highwind, Deepvein and Cradle. Rime and
> Sunder were the first to be built ([above](#rime)). Sunder's design is here too, marked
> provisional, because its names and its lore review aren't settled yet.

Each design below follows the same data mapping, so you can compare them.

<!-- site:world:cinder -->
### Cinder

Foundries that never stopped: heat, noise and sparks, with something patient underneath.
Black iron, molten orange, an orange sky and steam. The orders for the war's exo-frames
were never cancelled, because the cartels that could cancel them are gone, so the lines
still pour.

**Scene.** From the crane cab, the cab of a dead forge crane, looking down over the
foundry halls, the gantries and the lava rivers under an orange sky, with the stacks
beyond. The relay hangs from the crane, and the flame is cast into its counterweight.

**Keeper.** Brask, at a workbench in the crane cab. He works on a housing for another
post while you work, leans back when you're idle, and sleeps with his boots on the bench
when the screen locks.

- **Agents:** forge-golems, half-built, walking the gantries. One that needs you turns
  toward the cab and raises a glowing arm. A finished one comes down from Brask's crane,
  retooled: it carries a mast, not a gun mount.
- **Network:** molten crucibles pouring, more often with more traffic.
- **Notifications:** an ember burst.
- **CPU:** the furnace glow, from a low glow to a shower of sparks.
- **Lab health:** the lava rivers. They run bright when everything is up, crust over
  when something is degraded, and a river goes dark when something is down.
- **Fills:** an ingot is stamped clean for a win, or scrapped for a loss.
- **VECTOR:** the relay hanging from the crane. Its signal lamp lights when he speaks.
- **Activity:** cinder-crows wheel over the stacks while you work, and roost when you're
  idle.
- **Sound:** furnace roar, hammers, chain and cable, crows.
- **Lock screen:** the emblem is cast in molten metal and cools. The flame cools to true
  black, as the emblem's rules require.
- **TV:** none. A monitor of the foundry floor in the cab was weighed, but the scene
  already looks down on that floor, so the set would only repeat the view, and the lore
  puts no screen in the cab. So Cinder gets no `[tv]` ([A world's TV](#a-worlds-tv)).

The scene is painted (stage 4): the foundry floor at night from beside the lava river, the
crane on the right with its cab lit and empty for Brask, the relay hanging under the hook,
and the flame cast dark into the counterweight. Its layers are in `themes/cinder/backgrounds/`
(sky, its glow, the foundry, the lava river and the crane), and its recipes in
`themes/cinder/art.toml`. Every asset was made on the lab ([Lab only](#lab-only)).

Brask and the creatures are painted too (stage 5): Brask's four poses as patches of the
cab's window, with loops for working, dozing and asleep; the forge-golem walking, facing
you and finished with a mast on its back; the crows flying and roosting; the ingot stamped
and scrapped; and the pour, the ember burst, the furnace, the smoking ground and the
relay's lamp as glows on black. They are in `themes/cinder/live/`.

The live layer is written (stage 6): `themes/cinder/live/world.toml` places them and binds
each to its reading. Brask's loops play in the cab's window and follow you. The golems walk
the floor in front of the halls, and the far gantry when there are many. Each crucible
starts pouring at its own level of network traffic, so a busy network pours from all three.
The furnace glows in four steps with the CPU. An ember burst marks a notification, red for
a critical one, and Brask stands up at the window with his radio. The lava dims and cools
red as the lab's health drops. An ingot slides out of the hall's crucible for each fill.
The relay's lamp lights when VECTOR speaks. The crows wheel over two stacks while you work
and roost on their rims when you're idle. Four synthesised sounds (furnace, hammers, chain,
crow) play by your activity. The smoking-ground loop isn't used yet: its smoke reaches the
top of its frame, so it draws a hard-edged band. `live/tests/offscreen_cinder.py` draws
every state headless and checks each one shows.

<!-- site:world:lowtown -->
### Lowtown

A rain city at night: neon, jazz and bounty boards. Stylish, lonely and awake. Wet
streets, neon in pinks, blues and greens, elevated rails and fogged glass. The city sits
under cloud that never lifts, so no moon shows here.

**Scene.** From inside the Low Note, a basement jazz bar, looking up through a
rain-streaked window at the street. The bar's neon sign is in frame, and it hides the
relay. Its second O is a green ring with a black glass flame inside, and the flame never
lights.

**Keeper.** Della Ash. She owns the bar and plays its piano, and she remembers everything
said in it. She plays while you work. When you're idle she sits at the end of the bar with
a glass, listening to the room. When the screen locks she closes the piano's lid and
rests her head on it.

- **Agents:** hover-cabs weaving between the towers. One that needs you pulls up at the
  window with its hazards blinking. A finished one lands and goes dark.
- **Network:** elevated trains, more and longer with more traffic.
- **Notifications:** a bounty board across the street flips to a new notice.
- **CPU:** street traffic, from sparse to gridlock.
- **Lab health:** the city's power flickers when something is degraded. A district blacks
  out when something is down.
- **Fills:** a ticker crawling round a tower, each fill in green or red.
- **VECTOR:** the line he keeps open runs through the relay in the sign. When he speaks,
  the green ring brightens and buzzes. The flame stays black.
- **Activity:** feet and umbrellas crowd past the window while you work, and thin out when
  you're idle. When the screen locks the street empties. A stray cat sleeps on the warm
  sign.
- **Sound:** rain, piano, a bar's murmur, trains overhead, wet tyres.
- **Lock screen:** rain runs down the window over the neon emblem.
- **TV:** yes, a small set on the shelf behind the bar. A bar is a natural place for a
  set, and it sits in the scene's light without covering the window or the sign. STATIC
  hosts the guide, as in the den, because Della is at the piano across the room
  ([A world's TV](#a-worlds-tv)).

Della Ash and the Low Note are working names. The public lore export marks both as
proposed. The post's mark and motto aren't part of this design. They are settled outside
this repository.

<!-- site:world:highwind -->
### Highwind

A cloud city in a gas giant's storm bands: airy, vast and gentle. Banded cloud in ambers
and creams, airships moored at the station's rings, and the dark bulk of those rings
above. Its names are working names: they are settled when the world ships.

**Scene.** From the kite-mast gondola, looking across the cloud bands. The relay trails
beneath the station on the kite-mast, and the gondola hangs at the end of its cable. The
kite's canvas, with the flame painted on it, flies overhead. The Petrel, Pip's courier
craft, is moored to the gondola, with its cargo pod and ribbon pennant in frame.

**Keeper.** Pip Arro, a sky courier who flies parts between the posts in the Petrel and
never stays long anywhere. The gondola is Pip's stop between runs, with the Petrel moored.
While you work, Pip checks cargo manifests and the cable. When you're idle, Pip hangs a
leg over the side. When the screen locks, Pip sleeps in a hammock.

- **Agents:** airships crossing the bands. One that needs you circles the gondola,
  flashing its signal lamp. A finished one moors at the station's rings.
- **Network:** sky-whales far out in the bands, more of them with more traffic. They
  never come close to the station.
- **Notifications:** lightning in the clouds.
- **CPU:** wind and cloud bands, from still to racing.
- **Lab health:** a storm-eye forms and darkens as things get worse.
- **Fills:** cargo nets of glowing gas canisters, hauled up for a win or cut loose for a
  loss.
- **VECTOR:** a lantern weather-balloon bobbing by the gondola.
- **Activity:** kite-birds ride the updrafts while you work, and perch on the cable when
  you're idle.
- **Sound:** wind, cable hum, distant airship engines, the sky-whales' low calls.
- **Lock screen:** the clouds part to show the emblem.
- **TV:** none. The gondola hangs in the open sky, with no natural place for a set, so
  Highwind gets no `[tv]` ([A world's TV](#a-worlds-tv)).

Pip and the creatures are painted (stage 5) ahead of the scene (stage 4), in the light the
design gives it: dusk, the cloud bands glowing amber below. Pip's four poses are stills
for now. A loop of a cut-out figure needs a matte the lab's video model doesn't make yet,
and once the scene is painted, Pip sits in the gondola, where a crop of the plate can loop.
The glows (the lantern balloon, lightning, the storm-eye and the wind bands) loop. Their
recipes are in `themes/highwind/art.toml`. If the painted scene's light differs, the
stills are edited to match it.

<!-- site:world:deepvein -->
### Deepvein

Caverns miles down that sing: dark, glittering and close. Black rock, crystals in cold
blues and violets, warm headlamp light, and the soft glow of crab shells.

**Scene.** The resonance chamber, with the relay among crystal formations taller than the
lift towers. The lift head is at the edge of the frame, with the flame carved into the
stone. Near Ora's instruments, a cluster of crystals glows steadily while the rest of the
chamber flickers: that's where she keeps the network's deep archive. The scene shows where
the archive is, and never how it's kept.

**Keeper.** Ora Slate at her instruments among the crystals. She works while you work,
sits listening to the crystals when you're idle, and sleeps on a cot by the lift when the
screen locks.

- **Agents:** miners' headlamps moving through the tunnels. One that needs you swings its
  lamp toward you. A finished miner rides the lift up.
- **Network:** the crystals ring and light in sequence as the relay transmits, faster with
  more traffic.
- **Notifications:** a chime, and a crystal flaring.
- **CPU:** from a slow drip to falling dust.
- **Lab health:** dust and loose stone when degraded. When something is down, a tunnel
  caves in, the lamps fail, and the miners follow the cave crabs' glowing shells out.
- **Fills:** an ore vein glints for a win, or shows a dull seam for a loss.
- **VECTOR:** a glowing probe drifting among the crystals.
- **Activity:** cave crabs crawl the walls while you work, and keep still when you're
  idle.
- **Sound:** the crystals' resonance when the relay transmits, dripping water, the lift's
  chain, distant picks, the click of crab legs.
- **Lock screen:** the emblem grows in crystal.
- **TV:** none. The crystals carry the network and notification readings by lighting up
  in the dark. A lit screen in the chamber would compete with them for the eye, so
  Deepvein gets no `[tv]` ([A world's TV](#a-worlds-tv)).

When the relay transmits, the crystals resonate, and the miners say the caves sing back.
That's all the singing is in this scene: the relay on air. Nothing in the scene ties it to
the Echo.

### Sunder (provisional)

> **Provisional.** Sunder's painted world ships today ([above](#sunder)). This is its
> design, in the same shape as the others, and it stays provisional. Its names aren't
> cleared and its lore isn't reviewed against the world bible yet. What's still owed is
> listed at the end of this entry.

A salvage desert of wrecks and clans: hot, bright and resourceful. Ochre dunes, the hulls
of fallen dreadnoughts, patched sailcloth, and two suns, a white one and a small red one.

**Scene.** From the open dunes at night, looking at the Spine. The Spine is a fallen
cruiser's spine, half sunk in the sand, with the relay mast welded to it. Its flame is a
weld bead worn bright. Beyond it lie other wrecks: a Drift long-hauler and an ore hauler
that came down long ago, with the clans' lamps in their hulls. The small red sun's last
glow sits on the horizon.

**Keeper.** Tamsin Rook, sorting salvage on the Spine with her toolbag and lantern. She
works while you work, rests against the mast when you're idle, and sleeps under a tarp
when the screen locks.

- **Agents:** salvage rovers, small tracked machines crawling the dunes with work lamps.
  One that needs you turns toward the Spine and flashes its lamp. A finished one parks in
  the Spine's lee and its lamp goes out.
- **Network:** a night caravan of armoured cargo-beasts towing laden sledges, longer with
  more traffic. Drift craft cross the sky now and then too.
- **Notifications:** a heliograph flash from another wreck, and an answer from a second
  one. A critical one is red, from every wreck at once.
- **CPU:** a sandstorm, from clear air to a full storm.
- **Lab health:** the sky. It's clear when everything is up, hazy orange when something is
  degraded, and a red storm-wall rolls in when something is down.
- **Fills:** a salvage crane lifts a hull plate cleanly for a win, or drops it for a loss.
- **VECTOR:** a scout drone with a wind-vane, hovering off the Spine.
- **Activity:** scrap lizards sun on the warm plating while you work, and hide when you're
  idle.
- **Sound:** wind over sand, sailcloth snapping, metal ticking as it heats and cools,
  crane cable creaking.
- **Lock screen:** the scene through a wreck's sand-pitted cockpit window, and sand that
  drifts over the emblem after the screen locks.
- **Mark:** the flame welded on hull plate, with the seam's weld bead under it and the
  dune line below. The ring is the white sun off hull plate. The tuning gap is a
  heliograph's flashes, short and long, with the mirror at twelve. The flame is black and
  gives no light, as at every post.
- **Motto:** "ONE WRECK'S END · ANOTHER POST'S PART ·", a working motto.
- **TV:** none. Tamsin works in the open on the Spine's plating, with no shelter where a
  set would sit. The heliographs already carry the notifications as flashes of light, and
  a lit screen would compete with them. So Sunder has no `[tv]`
  ([A world's TV](#a-worlds-tv)).

**Canon blurb.** This is the only lore text the repository holds for Sunder. It's
Sunder's `canon` in `themes/sunder/theme.toml`, and it's public:

> Sunder has two suns, the white one and the small red one the clans call the Debtor. The
> cartels' dreadnoughts came down over the dunes one by one when nobody paid to keep them
> up, and the clans live inside the wrecks now, flashing heliographs between them by day.
> Tamsin Rook keeps the Spine. These are hot metal and sand, with the Debtor for an alarm.

**Still owed.** The design stays provisional until both of these are done. The world
bible's owner decides them ([Who decides](#who-decides)), not a builder.

- **Name clearance.** Each name below is a working name until the world bible's owner
  clears it:
  - Sunder, the world;
  - the Spine, the post;
  - Tamsin Rook, the keeper;
  - the Debtor, the small red sun;
  - salvage rovers, the agents' machines;
  - the Drift, whose long-hauler lies among the wrecks and whose craft cross the sky;
  - the motto, "ONE WRECK'S END · ANOTHER POST'S PART ·".
- **Lore review.** A second model reviews this design and the canon blurb against the
  world bible itself, `agents/LORE.md` in the platform repository. A review of the public
  lore export doesn't count. The review checks three of the bible's sections:
  - the tone pillars, for the scene, the keeper and the creatures;
  - the IP boundary, so the desert, its two suns and its wrecks stay clear of any famous
    franchise;
  - the established canon, so the Spine, Tamsin, the Debtor, the dreadnoughts, the clans
    and the Drift craft overhead agree with it.

If a name changes when it's cleared, rename it here, in the [Sunder](#sunder) section
above, and in `themes/sunder/`. The fills' crane and the twin suns in the sky are still to
be built.

### Cradle

Earth, now: a suburban garage at night, a kid with old radio gear, listening to the bands
everyone else filters out. Real and small, with only the signal strange. A bare bulb,
pegboard, a workbench of second-hand radio gear, a CRT TV and a porch light outside. The
ring and flame are drawn on the radio's case in green marker.

**Scene.** The garage from the workbench, with the door half up onto the driveway, the
street and a streetlight beyond.

**Keeper.** The kid at the ham radio with headphones on, never named. The kid tunes and
scribbles while you work, leans back when you're idle, and falls asleep on the bench when
the screen locks.

- **Agents:** cars passing on the street. One that needs you pulls into the driveway with
  its headlights on the garage door. A finished one parks and its lights go out.
- **Network:** traffic as signal on the radio's waterfall display.
- **Notifications:** the wall phone rings.
- **CPU:** the VCR clock and the TV's static, from steady to heavy.
- **Lab health:** the streetlight, steady, then flickering, then out.
- **Fills:** a pager on the bench buzzes with each fill.
- **VECTOR:** a voice on the CB radio, which crackles when he speaks.
- **Activity:** a cat watches from the window and moths circle the porch light while you
  work. Both settle when you're idle.
- **Sound:** radio hiss and squelch, the TV, the fridge's hum, crickets outside, the
  phone's bell.
- **Lock screen:** the TV switches off to a dot, and the emblem shows in its afterglow.

In the stories, Earth can receive but never be heard. So nothing in this scene shows the
kid's answers being heard. At login the kid hears the roll call and answers it, and no
reply comes.
