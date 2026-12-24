# Assets: what may ship

This is the checklist for every asset bromigOS ships or shows: art, icons, fonts, sounds,
voices, 3D models and the images in these docs. Nothing ships until it has a row here with
a clear answer.

The code is licensed `MIT OR Apache-2.0`. The Bromigos brand assets are all rights
reserved. The table gives each asset's answer in a few words. [How each was
made](#how-each-was-made) has the detail, and [Provenance](#provenance) has the terms of
the models used.

`bromigos lab models check` reads every provenance log in the repository and fails when a
model whose effective licence tier isn't clean made an asset whose folder no row here
names, in backticks, with an explicit decision: **yes** (who, date) or **no**
([lab-models.md](lab-models.md#shipped-assets-bromigos-lab-models-check)).

## The checklist

| Asset | Source | Ships? | Notes |
|---|---|---|---|
| Fleet setup UI, installer intent and command (`desktop/settings/pages/fleet.py`, `desktop/settings/pages/_fleet_company.py`, `desktop/settings/pages/_fleet_providers.py`, `desktop/settings/pages/_fleet_github.py`, `desktop/settings/pages/_fleet_cluster.py`, `desktop/bin/bromigos-fleet-setup`, `homelab/lib/bromigos_homelab/fleetintent.py`) | Written for bromigOS | yes | `MIT OR Apache-2.0`; native controls, no new art or bundled credentials |
| Den TV controller (`live/live/tvosc.lua`) and MEDIA rotary dial | Drawn and written for bromigOS | yes | `MIT OR Apache-2.0`; no vendored mpv scripts or art |
| STATIC's placeholder: the code-drawn rig and terminal pixel head (`lib/bromigos_static.py`, `lib/bromigos_static_term.py`) | Drawn in code for bromigOS, from lab concept sheets | yes, until his rendered art ships | No generated pixels. The concepts were Qwen-Image 2.1 (non-commercial); [see the notes](#static-the-mascot) |
| STATIC's painted shells hosting Den TV's guide (`mascot/static/`: five short looping WebPs and `manifest.json`) | Cut from the lab's clips of the locked scene boards: painted with Qwen-Image-Edit-2511, animated with Wan 2.2 I2V-A14B, upscaled with SeedVR2 7B, smoothed with RIFE 4.9 | **yes** (BLACKFLAME, 2026-11-01), from the locked boards | Apache-2.0 and MIT models only, made on the lab for 0 credits. Every clip's line is in `mascot/provenance.jsonl`. [See the notes](#static-the-mascot) |
| Den TV's bumps from STATIC's crew (`mascot/bumps/static/`: eight silent clips and `bumps.json`) | Made like the guide's loops, from the locked boards, with two first-and-last-frame transformations | **yes** (BLACKFLAME, 2026-11-01) | No sound and no text in any clip: the den draws the captions. Apache-2.0 and MIT models, 0 credits; `mascot/provenance.jsonl` |
| STATIC's crew cut-out `mascot/crew/owl.webp`: OWL on comms duty, listening | Painted on the lab from the shell's locked scene board with Qwen-Image-Edit-2511 (Apache-2.0), cut out with Lucida (MIT), resized to 300 px | **yes** (BLACKFLAME, 2026-11-10), from the locked boards | On the Lab board's station: OWL keeping the watch on the mast. Made on the lab for 0 credits; its three lines (paint, cut-out, resize) are the `crew/owl.webp` lines in `mascot/provenance.jsonl`. [See the notes](#static-the-mascot) |
| STATIC's crew cut-out `mascot/crew/owl-scan.webp`: OWL crouched, looking down intently | Painted on the lab from the shell's locked scene board with Qwen-Image-Edit-2511 (Apache-2.0), cut out with Lucida (MIT), resized to 300 px | **yes** (BLACKFLAME, 2026-11-10), from the locked boards | On the Lab board's station: OWL on the mast while something needs you. Made on the lab for 0 credits; its three lines (paint, cut-out, resize) are the `crew/owl-scan.webp` lines in `mascot/provenance.jsonl`. [See the notes](#static-the-mascot) |
| STATIC's crew cut-out `mascot/crew/lineman.webp`: LINEMAN in his harness, welding | Painted on the lab from the shell's locked scene board with Qwen-Image-Edit-2511 (Apache-2.0), cut out with Lucida (MIT), resized to 300 px | **yes** (BLACKFLAME, 2026-11-10), from the locked boards | On the Lab board's station and a machine's page: LINEMAN at the machine that needs you. Made on the lab for 0 credits; its three lines (paint, cut-out, resize) are the `crew/lineman.webp` lines in `mascot/provenance.jsonl`. [See the notes](#static-the-mascot) |
| STATIC's crew cut-out `mascot/crew/lineman-stand.webp`: LINEMAN kneeling at an open panel | Painted on the lab from the shell's locked scene board with Qwen-Image-Edit-2511 (Apache-2.0), cut out with Lucida (MIT), resized to 300 px | **yes** (BLACKFLAME, 2026-11-10), from the locked boards | On the Lab board's station: LINEMAN waiting in quarters. Made on the lab for 0 credits; its three lines (paint, cut-out, resize) are the `crew/lineman-stand.webp` lines in `mascot/provenance.jsonl`. [See the notes](#static-the-mascot) |
| STATIC's crew cut-out `mascot/crew/noir.webp`: NOIR in his pod, seen from behind | Painted on the lab from the shell's locked scene board with Qwen-Image-Edit-2511 (Apache-2.0), cut out with Lucida (MIT), resized to 300 px | **yes** (BLACKFLAME, 2026-11-10), from the locked boards | On the Lab board's station: NOIR in quarters, and in the booth when a show is on. Made on the lab for 0 credits; its three lines (paint, cut-out, resize) are the `crew/noir.webp` lines in `mascot/provenance.jsonl`. [See the notes](#static-the-mascot) |
| Dictation panel and `dictation.webp` | Drawn for bromigOS; nested render with synthetic speech | yes | No desktop capture, audio, private text or external art |
| Code: the core, widgets, live layer, VECTOR, scripts | Written for bromigOS, first on the operator's desktop | yes | `MIT OR Apache-2.0` |
| Lab console test snapshot (`homelab/tests/snapshots/lab-tui.svg`) | Textual render with recorded fake readings | yes | No real desktop or lab data |
| Lab job cancellation (`lab-job-cancel.webp`) | Offscreen Textual render of the fake job fixture | yes | Drawn from our code; made-up job, no desktop capture |
| Bromigos palette, emblem ("the burn-in") and lore | Bromigos original | yes, as brand assets | Licensed apart from the code |
| Bromigos logos, favicons, lockups and house palette (`brand/`) | Traced from the canon `bromigos-logo.png` | yes, as brand assets | Source only, not packaged. No likeness |
| The canonical burn-in (`theme/emblem/identity.json`, `flame.svg`) | Bromigos original | yes, as a brand asset | In `bromigos-core`. Every emblem kit is drawn from it |
| Geist and Geist Mono fonts | Vercel, SIL OFL | yes | Keep the licence file |
| Catppuccin Mocha's colours (`themes/catppuccin-mocha/`) | Catppuccin's Mocha palette (@catppuccin/palette 1.7.1), MIT, Copyright (c) 2021 Catppuccin | yes | Colour values only, no logo or art. Keep `LICENSE-catppuccin` beside them. Catppuccin's name is credit, never branding |
| Nord's colours (`themes/nord/`) | The Nord palette, nord0 to nord15 (https://www.nordtheme.com/docs/colors-and-palettes; the project's MIT licence) | yes | Colour values only, no logo, art or code. A few in-between shades are mixed from them. Nord's name is credit, never branding |
| Everforest's colours (`themes/everforest/`) | Everforest's dark palette at medium contrast (https://github.com/sainnhe/everforest, palette.md; the project's MIT licence) | yes | Colour values only, no logo, art or code. Everforest's name is credit, never branding |
| Rosé Pine's colours (`themes/rose-pine/`) | Rosé Pine's main palette (https://rosepinetheme.com/palette/ingredients; https://github.com/rose-pine/palette), MIT, Copyright (c) mvllow; checked against @rose-pine/palette 4.0.1 (npm, git 7d950f0) | yes | Colour values only, no logo, art or code. A few dark surfaces are mixed from them. Keep `LICENSE-rose-pine` beside them. Rosé Pine's name is credit, never branding |
| Dracula's colours (`themes/dracula/`) | Dracula's classic palette (https://draculatheme.com/spec; the project's MIT licence), checked against tailwind-dracula 1.1.1 (npm, git c64dfaa), Dracula's own Tailwind port | yes | Colour values only, no logo, art or code. A few surfaces and inks are mixed from them. Dracula's name is credit, never branding |
| Gruvbox's colours (`themes/gruvbox/`) | Gruvbox's palette, dark mode at medium contrast (https://github.com/morhetz/gruvbox, the palette in its README; the project's MIT licence); checked against the npm package gruvbox 1.1.2 and Pygments 2.21.0's port | yes | Colour values only, no logo, art or code. A few dark surfaces are mixed from them. Gruvbox's name is credit, never branding |
| Tokyo Night's colours (`themes/tokyo-night/`) | The Night palette from [Tokyo Night](https://github.com/folke/tokyonight.nvim), Apache-2.0 | yes | Colour values only, including four mixed shades. Tokyo Night's name credits the palette |
| Kanagawa's colours (`themes/kanagawa/`) | Kanagawa's Wave palette (https://github.com/rebelot/kanagawa.nvim, `lua/kanagawa/colors.lua` and the Wave terminal colours in `lua/kanagawa/themes.lua`; the project's MIT licence) | yes | Colour values only, no logo, art or code. Kanagawa's name is credit, never branding |
| The ghosts' portraits (`desktop/art/ghosts/faces/`, `<id>-64.webp` and `<id>-128.webp`; installed to `/usr/share/bromigos/ghosts/faces/`, with the cast, `cast.json`) | Cropped by `tools/ghost-faces/make.py` from each cast ghost's portrait as it is painted; VECTOR's from his hologram, `desktop/art/vector-idle.png`. Until a ghost has one, the screens show its job's icon or initials | yes, as brand assets | Bromigos originals, all rights reserved. Only ids of the cast (`lib/bromigos_ghostwords.py` CAST); the script refuses any other. The old lore characters' portraits stay in the universe, not here. [See the notes](#the-ghosts-faces) |
| The Lab board's icon family and device glyphs (`board/web/components/sprite.ts`) | Drawn for bromigOS as SVG on a 24 grid, in the Lab board's design | yes | `MIT OR Apache-2.0`; no outside logos. Geist Mono reaches the page as links to `ttf-geist-mono`'s files |
| Icons and cursor | Generated or recoloured from Breeze Dark (LGPL) | **yes** (operator, 2026-10-08) | Keep Breeze's attribution where derived |
| The bar's battery and power-profile icons (`theme/icons/{bat,power}*.svg`) | Drawn for bromigOS | yes | Recoloured per theme |
| The bar's idle and Settings icons (`theme/icons/{eye,cup,gear}*.svg`) | Drawn in code by `theme/tools/build-icons.py` | yes | Recoloured per theme |
| The bar's Bluetooth icons: the rune, the battery cells and the kinds of device (`theme/icons/{bt,btcell}*.svg`) | Drawn in code by `theme/tools/build-icons.py` | yes | Recoloured per theme |
| The Bluetooth panel's device holograms (`desktop/lib/bromigos_driftglass.py`) | Drawn in code, at run time | yes | Wireframes in the theme's colours; no image files |
| The app launcher's icons (`theme/app-icons/`) | Drawn in code by `theme/tools/build-app-icons.py` | yes | Brand style, no generated art |
| The GPU device table (`core/crates/bromigos-core/data/gpu-ids.tsv`) | Read from NVIDIA's and Mesa's lists by `tools/hw/gpu-tables.py` | yes | Facts only, none of their text |
| The connector catalogue (`homelab/share/lab/connectors.toml`) and its source rows (`tools/lab/connectors/starnet.json`) | Derived from StarNet's catalogue (github.com/androoAGI/starnet) by `tools/lab/connectors-import.py` | yes | MIT, Copyright (c) 2026 Andrew Sims: keep `LICENSE-starnet` beside each. Data only, no logos or art. StarNet's name is credit, never branding. [lab-connectors.md](lab-connectors.md#where-the-rows-come-from) |
| Den wallpaper with the chair empty, and its lock twin | Generated with nolgia, 2026-10-04 | **yes** (operator, 2026-10-08) | On bromigos.org |
| Den wallpaper, masked | Made from the likeness art, burn-in over the face | **yes** (operator, 2026-10-08) | The keeper's face is always under the burn-in |
| Den wallpaper with the operator's likeness | Personal | **no** | The bare face never ships or goes on the site |
| Mire and Tidewell placeholder art and sounds | Drawn and synthesised by code | yes | Replaced as the real art lands |
| Mire art: comp, plates and layers | Generated with nolgia; each job in `themes/mire/art.log.jsonl` | **yes** (operator, 2026-10-08) | On bromigos.org |
| Mire actors | Generated with nolgia, cut out locally | **yes** (operator, 2026-10-08) | No likeness of a real person |
| Mire loops and clips | Generated with nolgia, looped locally. The Sleeper's clips upscaled with SeedVR2 7B on the lab | **yes** (operator, 2026-10-08) | On bromigos.org |
| Tidewell art: comp, plates and layers | Generated with nolgia; each job in `themes/tidewell/art.log.jsonl` | **yes** (operator, 2026-10-08) | On bromigos.org |
| Tidewell actors and loops | Generated with nolgia, matted locally | **yes** (operator, 2026-10-08) | The Choir is an original creature |
| The worlds' TV sets: Mire's porch set and Tidewell's drowned monitor (`themes/{mire,tidewell}/live/actors/tv-set.webp`) | Painted on the lab into a crop of each world's plate with Qwen-Image-Edit-2511 (Apache-2.0); Tidewell's cut out with Lucida (MIT); finished locally by `theme/tools/set-patch.py` | **yes** (the coordinator, 2026-11-29, from the renders in bromigOS#218) | Apache-2.0 and MIT models only, made on the lab for 0 credits. Each job is in the world's `art.log.jsonl` (`tv-paint`, `tv-cutout`), with its recipe in `art.toml`. Original designs, no brand or likeness |
| Rime: board B, the plate, its layers, the keeper and the creatures (`themes/rime/backgrounds/`, `live/actors/`, `emblem/`) | Painted on the lab: board B with Qwen-Image-2512, picked by the vision judge; upscaled with SeedVR2 7B; every change, fill and keeper pose a masked edit with Qwen-Image-Edit-2511; cut-outs with Lucida; layers split by `theme/tools/plate.py` (the lab's layer split). The emblem kit is drawn in code from `emblem.toml` | **yes** (the coordinator, 2026-11-30, from the renders in bromigOS#229) | Apache-2.0 and MIT models only, 0 credits; every job is in `themes/rime/art.log.jsonl`, with its recipe in `art.toml` (`lab_only = true`). The vision judge (Qwen3.8-Flash-Next on the lab) picked the board and passed the plate. Original designs, no brand or likeness |
| Rime: the loops, the craft, the lock plate and the sounds (`themes/rime/live/loops/`, `live/actors/craft-*`, `lock/plate.webp`, `live/sounds/`) | Made on the lab: Juno's, the aurora's and the flare's loops with Wan2.2 I2V A14B from their stills, matted in code (`plate.py alphamask`, a luma key, `glow-loop.py`); the craft painted with Qwen-Image-2512 and cut out with Lucida; the lock plate a masked edit of the plate with Qwen-Image-Edit-2511. The sounds are synthesised in code (`theme/tools/synth.py`): the lab has no sound-effects model yet (BROMI-297) | **yes** (the coordinator, 2026-11-30, from the renders in bromigOS#240, for the site too) | Apache-2.0 models only, 0 credits; every job in `themes/rime/art.log.jsonl`. The craft are original designs, no brand or likeness |
| Sunder: the boards, the plate, its layers, the actors, the keeper and the sounds (`themes/sunder/backgrounds/`, `live/actors/`, `live/sounds/`) | Made on the lab: four boards with Qwen-Image-2512, the vision judge picking C and passing C2; upscaled with SeedVR2 7B; masked edits with Qwen-Image-Edit-2511 (the steel weld-bead flame, the salvage-built mast, the far wrecks weathered in, the caravan taken out, the land under the Spine repainted as plain dunes, Tamsin's resting and sleeping poses); the far wrecks are Rime's long-hauler and ore hauler cut-outs, kitbashed in (`plate.py wreck`); the rover, pack-beast, drone, lizard, heliograph flash and storm-wall painted with Qwen-Image-2512 and cut out with Lucida; the craft overhead are Rime's. The sun and the stones taken out, and the Spine and the beasts smeared out before the land's fill, in code (`plate.py erase`, `smear`); the sounds synthesised in code (`theme/tools/synth.py`) | **yes** (the coordinator, 2026-11-30, from the renders in bromigOS#252, for the site too) | Apache-2.0 and MIT models only, 0 credits; every job in `themes/sunder/art.log.jsonl`. The vision judge scored the painted scene 70 of 80. Original designs; the wrecks are the universe's own craft, painted to stay clear of a famous franchise's desert |
| Cinder: the boards, the plate and its layers (`themes/cinder/backgrounds/`) | Made on the lab: three boards with Qwen-Image-2512, the vision judge picking C; upscaled with SeedVR2 7B; edits with Qwen-Image-Edit-2511 (the pine forest made far foundry, the relay hung under the hook, the cab emptied for Brask, the flame cast into the counterweight, the pour taken out of the furnace door); the relay and the crane cut out with Lucida; the chain under the hook erased, the relay's slings drawn and the cast flame cooled to dull iron in code; the foundry and the lava river told apart by segmentations the edit model paints; layers split by `theme/tools/plate.py` | not yet: shipping is the coordinator's (board C picked by the coordinator, 2026-12-11) | Apache-2.0 and MIT models only, 0 credits; every job, with its seed, in `themes/cinder/art.log.jsonl`. Original designs, no brand or likeness |
| Cinder: the keeper, the creatures and the sounds (`themes/cinder/live/actors/`, `live/loops/`, `live/sounds/`) | Made on the lab: Brask's four poses (working, dozing, asleep, an event) masked edits of the cab's window on the plate with Qwen-Image-Edit-2511, cut out with Lucida and made patches by `theme/tools/set-patch.py`; his working, dozing and asleep loops Wan2.2 I2V A14B, cut to the window (`plate.py clip`); the forge-golem (side, front for "needs you", and finished carrying a mast), the cinder-crow (flying, roosting) and the ingot (stamped, scrapped) painted with Qwen-Image-2512 or edited with Qwen-Image-Edit-2511 and cut out with Lucida; the pour, the ember burst, the furnace and the smoking ground painted on black and looped with Wan2.2 I2V A14B and `theme/tools/glow-loop.py`; the relay's lamp painted on black; the smoking ground's edges faded to black in code (`glow-loop.py`'s fade). The furnace, hammer, chain and crow sounds are synthesised in code (`theme/tools/synth.py`) | not yet: the coordinator's (bromigOS PR for GS-101) | Apache-2.0 and MIT models only, 0 credits; every job, with its seed, in `themes/cinder/art.log.jsonl`. Original designs, no brand or likeness |
| Highwind: the keeper and the creatures (`themes/highwind/live/actors/`, `live/loops/`) | Made on the lab before Highwind's scene, in the light its design gives it (dusk, amber clouds below): Pip Arro's four poses (working, idle, asleep in a hammock, an event), the airship (crossing, and banking toward you for "needs you"), the sky-whale, the kite-bird (flying, perched), the cargo net (hauled up, cut loose) painted with Qwen-Image-2512 or edited with Qwen-Image-Edit-2511 and cut out with Lucida; the lantern weather-balloon, the lightning, the storm-eye and the wind bands painted on black and looped with Wan2.2 I2V A14B and `theme/tools/glow-loop.py` | not yet: the coordinator's (bromigOS PR for GS-74) | Apache-2.0 and MIT models only, 0 credits; every job, with its seed, in `themes/highwind/art.log.jsonl`. Original designs, no brand or likeness |
| Craft overhead in Mire and Tidewell | Generated with nolgia, cut locally | **yes** (operator, 2026-10-08) | Original designs |
| 3D holograms: the workstation and the Wick | nolgia concepts, image-to-3D | **yes** (operator, 2026-10-08) | On bromigos.org, without live readings. The rack made the same way (2026-10-04) was replaced by the remake below |
| The Lab board's workstation and station (`board/web/public/holo/`: `workstation.bin` with its part list, and the lighter bakes `lite/workstation.bin` and `lite/wick-cut.bin`, the station) | The same workstation and Wick as bromigos.org, in its `bromigos-holo-web/1` format. The lighter bakes are the same meshes with fewer faces. `wick-cut` is the Wick's mesh with the hull's front cut open and three deck trays added in code: on the board it is a relay station of the Wick's class, never the Wick itself | yes | Lit by the server's own readings. The manifest of what the board may draw is `board/web/lib/lamplight-assets.ts` |
| The rack hologram (`homelab/holo/`: `rack.holo.npz` from `src/rack.glb`; the board's `board/web/public/holo/rack.bin` and `lite/rack.bin`) | Built in Blender from a written spec, `homelab/holo/blender/SPEC.md` and `build.py`; baked with VECTOR's tools | **yes** (BLACKFLAME, 2026-11-11) | No image and no AI model went into it. It replaces the 2026-10-04 rack (Hunyuan3D v3 through nolgia). Lines in `homelab/holo/provenance.jsonl` and the board's `provenance.jsonl` |
| The installers' turning rack (`desktop/art/server-rack.png`, `lib/bromigos_rack.py`) and the server card (`desktop/art/kind-server.jpg`) | Offscreen renders of the rack above in VECTOR's gallery, with made-up readings (`tools/installer-art/render-rack.py`, `make.py`) | **yes** (BLACKFLAME, 2026-11-11) | Rendered again from the remade rack on 2026-11-11 |
| The Lab board's storage server (`board/web/public/holo/storage.bin`, `lite/storage.bin`) | A Qwen-Image-2512 concept, cut out with Lucida, made 3D with TRELLIS image-large (shape only), baked with VECTOR's tools | **yes** (BLACKFLAME, 2026-11-11) | Apache-2.0 and MIT models only. Made on the lab for 0 credits; its lines are in `board/web/public/holo/provenance.jsonl`. [See the notes](#3d-holograms) |
| The Lab board's small node (`board/web/public/holo/node.bin`, `lite/node.bin`) | A Qwen-Image-2512 concept, cut out with Lucida, made 3D with Step1X-3D (Geometry-Label, shape only), baked with VECTOR's tools | **yes** (BLACKFLAME, 2026-11-11) | Apache-2.0 and MIT models only. Made on the lab for 0 credits; its lines are in `board/web/public/holo/provenance.jsonl`. [See the notes](#3d-holograms) |
| The Lab board's router (`board/web/public/holo/router.bin`, `lite/router.bin`) | A Qwen-Image-2512 concept, cut out with Lucida, made 3D with Step1X-3D (Geometry-Label, shape only), baked with VECTOR's tools | **yes** (BLACKFLAME, 2026-11-11) | Apache-2.0 and MIT models only. Made on the lab for 0 credits; its lines are in `board/web/public/holo/provenance.jsonl`. [See the notes](#3d-holograms) |
| The Lab board's battery backup (`board/web/public/holo/lite/ups.bin`) | Built in Blender from a written spec (`homelab/holo/blender/SPEC.md`, `build.py`), baked with VECTOR's tools | **yes** (BLACKFLAME, 2026-11-11) | No image and no AI model went into it. One small bake: the board draws it on the station and on its page |
| The phone hologram (`board/web/public/holo/phone.bin`, `lite/phone.bin`) | A Qwen-Image-2512 concept, cut out with Lucida, made 3D with TRELLIS image-large (shape only), baked with VECTOR's tools | **yes** (BLACKFLAME, 2026-11-11) | In the board's folder for pages to come; no machine kind draws it yet. Made on the lab for 0 credits; its lines are in `board/web/public/holo/provenance.jsonl`. [See the notes](#3d-holograms) |
| The dish hologram, the lab's way out (`board/web/public/holo/dish.bin`, `lite/dish.bin`) | A Qwen-Image-2512 concept, cut out with Lucida, made 3D with Step1X-3D (Geometry-Label, shape only), baked with VECTOR's tools | **yes** (BLACKFLAME, 2026-11-11) | In the board's folder for pages to come; no machine kind draws it yet. Made on the lab for 0 credits; its lines are in `board/web/public/holo/provenance.jsonl`. [See the notes](#3d-holograms) |
| STATIC's OWL as a hologram (`board/web/public/holo/static-owl.bin`, `lite/static-owl.bin`) | A Qwen-Image-Edit-2511 redraw of OWL's identity concept, cut out with Lucida, made 3D with TRELLIS image-large (shape only), baked with VECTOR's tools | **yes** (BLACKFLAME, 2026-11-11) | In the board's folder for pages to come. The mesh and every model that touched it are Apache-2.0 or MIT, but the redraw's reference is OWL's identity concept, painted with Qwen-Image 2.1 (non-commercial): as with the rest of STATIC, [see the notes](#static-the-mascot) before a commercial use |
| The Lab board's post (`board/web/public/post/`: the corridors' painting `frame.webp`, six room paintings `pod-*.webp` each with three clips `pod-*-{idle,work,done}.mp4`, the lights' layers `glow-*.webp`, six machines `m-*-{idle,run,done}.webp`, the shuttle `ship-{idle,fly,fold}.webp` and its crate `crate.webp`, and the crew's loops `{lineman,owl,exo}-*.webp`) | Painted on the lab over grey blockouts with Qwen-Image-Edit-2511, one upscale with SeedVR2 7B, and every loop and clip animated with Wan 2.2 I2V-A14B and its Lightning LoRAs | **yes** (BLACKFLAME, 2026-11-18) | Apache-2.0 models only, made on the lab for 0 credits. Each file has its line in `board/web/public/post/provenance.jsonl`, and `post.json` beside it says where everything stands. The crew are STATIC's shells LINEMAN, OWL and EXO, redrawn from their cut-outs: as with the rest of STATIC, [see the notes](#static-the-mascot) before a commercial use |
| The station's ghosts' bodies (`board/web/public/post/g-*-*.webp`: each ghost's walking loops toward and away, standing, and the work loops its role needs; `station.json` lists them with their sizes and facing) | Each ghost's public portrait (bromigos.org/ghosts) redrawn whole on the lab with Qwen-Image-Edit-2511 (standing, at work, walking toward, walking away), every loop animated with Wan 2.2 I2V-A14B and its Lightning LoRAs (`post-kit` tools `ghostbody.py`, `ghostpack.py`) | yes, in review (made 2026-11-30; the owner hasn't looked at them yet) | Apache-2.0 models only, made on the lab for 0 credits. Each file has its line in `board/web/public/post/provenance.jsonl`. The ghosts are the public roster's characters, from their published portraits. The station's comms booth (`m-booth-{idle,run,done}.webp`) was painted the same way as the other machines |
| 3D holograms made on the homelab: the worlds' posts, creatures and craft | Open models on the homelab, no credits; each job in `themes/*/holo/generations.jsonl` and `theme/holo/generations.jsonl` | **yes** (operator, 2026-10-08) | Research and community licences. See [the notes](#3d-holograms) |
| 3D burn-in emblem | Extruded from the Wick's emblem | yes, as a brand asset | In `bromigos-vector` |
| The Drift map's lore catalogue (`live/lore/catalog.json`) | bromigos.org's public lore export, copied by `tools/lore/sync-catalog.py` | yes, as a brand asset | In `bromigos-live`. A user's `[driftmap] catalog` replaces it |
| Swarm starship model | Procedural, original design | yes | |
| VECTOR's avatar, the relay-light construct | Drawn in code | yes | Part of the code |
| Sound cues | nolgia sound effects (ElevenLabs) | **yes** (operator, 2026-10-08) | On bromigos.org |
| VECTOR's designed caretaker voices | Designed from text with Qwen3-TTS VoiceDesign | likely yes | Confirm the model card adds no terms on output |
| The voice guide's clips (`lib/guide/clips/`) | Spoken by Qwen3-TTS Base from the designed voice `vector-ref-A`, with VECTOR's shimmer | as the designed voices | Made by `tools/voice/make-clips.py`; no personal cast |
| The operator's personal voice cast | Designed in Fish Audio | **no** | A personal setting, for another product |
| Revolver Lynx voice | A copy of a Fish library voice | **no** | A third-party upload |
| Any cloned voice of a real person or character | | **never** | |
| Kokoro, Qwen3-TTS, Whisper and Qwen3 embedding models | Apache-2.0 or MIT | yes, downloaded at install | Never vendor the weights |
| VECTOR's local voice: Qwen3-TTS 12 Hz 0.6B Base as 8-bit GGUF | Qwen, Apache-2.0; converted with qwentts.cpp (MIT) | yes, downloaded on first use | Pinned by revision and sha256 into `~/.cache/bromigos/local-voice`, never vendored. [See the notes](#vectors-local-voice) |
| VECTOR's local hearing: NVIDIA Parakeet TDT 0.6B v2, int8 ONNX | NVIDIA, CC-BY-4.0 | yes, downloaded on first use, **with attribution** | Pinned the same way. The credit is below and in VECTOR's docs. [See the notes](#vectors-local-voice) |
| VECTOR's skills (`skills/*.md` in the vector repository) | Written for the desktop | yes, the generic ones | Anything naming a person's hosts stays in their dotfiles |
| Peripheral modules (`peripherals/`) | Written for the operator's desktop, generalised | yes, as code | Dependencies aren't vendored. No keymap file ships |
| The README's header emblem (`themes/wick/emblem/emblem-512.png`) | The Wick's emblem kit | yes, as a brand asset | Shown at the top of the README |
| README pictures from the render set (eleven files and an animated loop) | Offscreen renders by `tools/screenshots/render.py`, with demo readings | yes | No faces, no real hostnames. [List](#docs-and-readme-images) |
| Manual pictures (`manual/src/images/`) | Offscreen renders and bromigos.org stills, with demo readings | yes | bromigOS only, no likeness, no lab hosts. [List](#manual-pictures) |
| The built manual's page furniture (`bromigos-manual`, and the published manual) | mdBook's theme: Open Sans (Apache-2.0), Source Code Pro (OFL 1.1), Font Awesome Free icons (CC BY 4.0), highlight.js (BSD-3-Clause), clipboard.js, elasticlunr and mark.js (MIT), mdBook's own scripts and styles (MPL-2.0) | yes | Built by mdBook. The fonts' licence files ship beside them |
| bromigOS repository mirrorlist | bromigOS source, with a public package URL | yes | Text only |
| mehshell theme colour files and test fixtures | Generated from bromigOS theme colours by `lib/bromigos_prompt.py` | yes | Text only; no personal data |
| Docs images from bromigos.org (six files) | The site's published stills | yes | Offscreen renders with demo data. [List](#docs-and-readme-images) |
| Docs images rendered offscreen (twelve files) | bromigOS's own test tools | yes | No faces, no real hostnames. [List](#docs-and-readme-images) |
| Architecture diagrams (`docs/diagrams/`: each `NAME.mmd` and its `NAME.svg`) | Written as Mermaid text for bromigOS and rendered by Mermaid CLI 12.2.0 (MIT) with `docs/diagrams/render.sh` | yes | `MIT OR Apache-2.0`. Text only, no art. Sample names only (rig-a, denbox, sessions.example.com): no hostnames, addresses or lab names |

## How each was made

### The den wallpaper

- **Chair empty, and the lock twin**
  (`desktop/wallpaper/bromigos-{den,lock}-empty-2560x1440.jpg`). Generated with nolgia on
  2026-10-04 using gpt-image-2.5-flare. The den was made from text, then a masked edit
  took the figure out.
- **Masked.** Made from the likeness art with the burn-in over the face, using
  gpt-image-2.5-flare.
- **With the operator's likeness.** Personal and out of canon. It never ships.

### Mire

- **Comp, plates and layers** (`themes/mire/backgrounds/`). Made with gpt-image-2.5-flare
  through nolgia. Comp v3 used the den wallpaper as a style reference. Masked edits v4 to
  v6 added the sunk gunship and wreckage, the stars, the half-submerged Sleeper pieces and
  the frogs, and made the porch without Hollis. The layers were split locally with Depth
  Anything V2, SAM and LaMa. The painted fireflies and agent pieces were removed. The
  recipes are in `themes/mire/art.toml`.
- **Actors** (`themes/mire/live/actors/`). Hollis three times, the heron twice, three
  frogs, two Sleepers, and the four Sleeper pieces with their light masks. Made with
  gpt-image-2.5-flare, except the wading Sleeper, made with seedream-4.5. Cut out locally
  with BiRefNet. The pieces were cut from the comp with SAM.
- **Loops and clips** (`themes/mire/live/loops/`, `live/clips/`). The living backdrop,
  Hollis working, his head and hand idling, turning, and the Sleepers rising and
  submerging. The backdrop was made with minimax-h3 at 2K from the clean plate. The rest
  used seedance-1-5-pro with the start and end frames pinned. They were looped, masked and
  cut locally.
- **The Sleeper's clips, sharpened** (`sleeper-{head,hand}-{idle,turn}.mp4` in `loops/`,
  `sleeper-{head,hand}-{rise,submerge}.mp4` in `clips/`). On 2026-10-09 all eight were
  upscaled with SeedVR2 7B on the lab, with no credits. The hand was upscaled 2×, from
  640×360 to 1280×720. The head was upscaled 1.5×, from 960×540 to 1440×810. That is more
  than the 1.34× it is drawn at on a 3440-wide screen. Each clip ran as two overlapping
  segments, to stay inside the lab's limit for a clip job, and the segments were joined
  with a crossfade.
  The detail SeedVR2 added was then steadied where the scene holds still, and each frame
  keeps the original's colour and brightness. The rise clip's first and last frames take
  the detail of the frames they meet. The clips are H.264 at 24 fps as before, converted
  with the BT.709 matrix that the live layer uses for clips taller than 576 lines. Their
  masks are unchanged.

### Tidewell

- **Comp, plates and layers** (`themes/tidewell/backgrounds/`). Made with
  gpt-image-2.5-flare through nolgia. Comp v3 used the den wallpaper as a style reference.
  One masked edit removed the trawler and jellyfish. Another, on the layers' composite,
  painted out the silver fish, and `theme/tools/plate-patch.py` wrote it back. The layers
  were split locally with Depth Anything V2, SAM and LaMa. The recipes are in
  `themes/tidewell/art.toml`.
- **Actors and loops** (`themes/tidewell/live/`). Maren twice, the Choir leviathan, the
  jellyfish, and the trawler's hull and net. A masked edit took the net off the hull, and
  the net was cut from the first trawler and mirrored. The loops are the Choir, jellyfish,
  lampfry, veilwing, burr and linebloom. Stills were made with gpt-image-2.5-flare on
  black. Loops were made with seedance-1-5-pro and seedance-2.5, with the start and end
  frames pinned. They were looped, cropped and matted locally with
  `theme/tools/glow-loop.py`. The Choir isn't modelled on any film's creature.

### Rime

Every asset of Rime was made on the lab, with Apache-2.0 and MIT models only, for 0
credits. Every job is in `themes/rime/art.log.jsonl`, and every recipe in
`themes/rime/art.toml`. That includes the edits that didn't make the cut.

- **The board and the plate.** Three boards came from text with Qwen-Image-2512, and the
  vision judge, Qwen3.8-Flash-Next on the lab, picked board B. SeedVR2 7B upscaled it to
  2560×1440. Masked edits with Qwen-Image-Edit-2511, on crops, then made five changes. They
  took out three construction machines, two foxes and a person's shadow, opened a lit
  window onto the radio bench, and frosted the flame on the door. The judge passed the
  plate on its second look.
- **The layers.** Split on the lab ([art.md](art.md#split-a-plate-into-layers)):
  - The hut's mask is a Lucida cut-out. The land's mask is a segmentation painted by
    Qwen-Image-Edit-2511. The ice's mask is drawn from its colour.
  - Qwen-Image-Edit-2511 painted what the hut and the ice hide, inside tight holes.
  - The aurora is split from the sky by its light.
- **The keeper and the creatures.** Juno is painted into the window as masked edits of the
  plate and cut out by difference. The crawler, the foxes, the drone, the Frostback's
  shadow and the flare are Qwen-Image-2512 stills, each with a Qwen-Image-Edit-2511
  sibling pose where it has one. Lucida cut them out.
- **The loops, the craft and the lock screen.** Wan2.2 I2V A14B (Apache-2.0) made the loops
  from their stills, start and end on the same frame. Juno's are matted by her still's alpha,
  the aurora's by its light, and the flare's glow by its brightness. The
  flare's still came with a rod above it, painted out with Qwen-Image-Edit-2511. The three craft are
  Qwen-Image-2512 paintings, cut out with Lucida. The lock plate is a masked edit of the
  plate with Qwen-Image-Edit-2511: the scene through a frozen window pane. The frost over the
  burn-in is drawn in code by the emblem builder.
- **The sounds.** The lab has no sound-effects model yet, so Rime's five sounds are
  synthesised in code from noise, filters and envelopes (`theme/tools/synth.py`). Their
  levels were checked offline (`synth.py check`) and they were never played on the machine
  that made them.

### Craft overhead

The craft in `themes/{mire,tidewell}/live/actors/craft-*.webp`: the Drift long-hauler, Pip
Arro's Petrel and the Picket, plus the rig-hopper and the fish-spotter. They were made
with gpt-image-2.5-flare as two sheets on grey, with each world's painting as a style
reference. Backgrounds were removed with remove-background. Then they were cut, re-matted
and sized locally with `theme/tools/craft-sprites.py`. They're original designs, not
modelled on any film's or game's craft.

### Placeholders

The Mire and Tidewell placeholder art and sounds (`themes/{mire,tidewell}/backgrounds`,
`live/actors`, `live/sounds`) are drawn and synthesised by
`theme/tools/placeholder-worlds.py`. The real art replaces them as it lands, and that art
needs its own row.

### 3D holograms

- **The workstation and the Wick** are in the vector repository's `assets/holo/`, in
  `bromigos-vector`. Each started as a gpt-image-2.5-flare concept through nolgia, became 3D
  with hunyuan3d-v3 through fal, and was decimated and baked locally with VECTOR's
  `tools/holo/`. They're on bromigos.org without their live-reading bindings. A personal
  plugin's own model stays in that user's dotfiles.
- **The clean remakes** (2026-11-11; BLACKFLAME approved all eight that day). The rack in
  `homelab/holo/`, in `bromigos-homelab` (with its subtitle made generic and no lab name),
  and the Lab board's storage server, small node, router, battery backup, phone, dish and
  OWL in `board/web/public/holo/`.
  - **The rack and the battery backup** were built in Blender 5.2, headless, by
    `homelab/holo/blender/build.py` from the sizes written in `SPEC.md`: no image and no AI
    model. The script rebuilds the same `src/rack.glb`, byte for byte.
  - **The storage server, node, router, phone and dish** each started as a Qwen-Image-2512
    concept (Apache-2.0) made on the lab, cut out with Lucida (MIT). TRELLIS image-large
    (MIT, on DINOv2 and FlexiCubes, Apache-2.0) made the storage server and the phone, and
    Step1X-3D's Geometry-Label model (Apache-2.0) the node, the router and the dish. Both
    made the shape only: no texture pass, so nothing went through nvdiffrast.
  - **OWL** was made 3D the same way, with TRELLIS, from a Qwen-Image-Edit-2511 redraw
    (Apache-2.0). The redraw's reference is OWL's identity concept, which was painted with
    Qwen-Image 2.1 (Qwen Research License): the same lineage as every STATIC painting
    ([STATIC, the mascot](#static-the-mascot)).
  - All were baked with VECTOR's `tools/holo/` and packed in bromigos.org's
    `bromigos-holo-web/1` format; each lighter bake in `lite/` is the same source with
    fewer faces. Every step's line (model, licence, seed, prompt, settings, 0 credits) is in
    `board/web/public/holo/provenance.jsonl` and `homelab/holo/provenance.jsonl`.
  - They replace meshes made with Pixal3D, whose DINOv3 licence isn't cleared and which
    never shipped, and the hosted rack. `tools/assets/blocked.sha256` names those files,
    and `tools/assets/check-blocked.py` fails a pull request that commits one.
- **Made on the homelab** on 2026-10-08, with no credits. These are the worlds' posts and
  creatures in `themes/*/holo/`: the stilt shack and a Sleeper, Greywater Light and the
  Choir, Station Nine, the Spine, the crane cab, the Low Note, the Petrel and the resonance
  chamber. The shared ones in `theme/holo/` are the long-hauler and an unlisted relay.
  - Concepts came from Qwen-Image-2.1. The creatures and craft used the worlds' own art
    as a reference image.
  - BiRefNet cut them out, and Hunyuan3D 2.1 made the shapes.
  - The masters were decimated and baked locally with VECTOR's `tools/holo/`.
  - Each collection's `generations.jsonl` records every job's prompt, seed and licence.
  - The operator decided on 2026-10-08 to publish them under the site's terms.
    Qwen-Image-2.1 is under the Qwen Research License, for research or evaluation only.
    Hunyuan3D 2.1 is under the Tencent Hunyuan 3D 2.1 Community License, whose territory
    excludes the EU, the UK and South Korea. [Provenance](#provenance) links both.
  - They're on bromigos.org. `bromigos-core` ships the manifests and baked models, and
    the sources stay in this repository.
- **The hologram previews** are offscreen renders of VECTOR's hologram gallery with demo
  readings. They show no likeness, no lab's name and no host names. The lab's readout
  says `LAB`.
  - The worlds' previews, `holo-<model>.jpg` and `holo-<model>-exploded.jpg` in each
    `themes/*/holo/previews/` and `theme/holo/previews/`, are drawn on the world's own
    background colour. They were rendered again on 2026-10-09.
  - The rack's `homelab/holo/previews/holo-rack-isolated.jpg` (rendered again for the
    remake by `tools/installer-art/render-rack.py`) and the vector repository's
    `assets/holo/previews/holo-*.jpg` are drawn over the packaged empty den
    (`bromigos-den-empty`), with nobody in the chair. Screenshots taken before 2026-11-11
    (the README's and the manual's) may still show the old rack.
- **The 3D burn-in emblem** (`assets/holo/emblem.holo.npz` in the vector repository) is
  extruded from the Wick theme's emblem SVG by `tools/holo/emblem.py`.
- **The Swarm starship** is made procedurally by `live/tools/make-starship.py`.

### Sounds and voices

- **Sound cues**: blip, chirp, alert, hiss, sweep and signoff. Made with ElevenLabs sound
  effects through nolgia. On bromigos.org, you can click to play them.
- **VECTOR's designed caretaker voices** (`holo/voices/vector-ref-{A,B,C}.wav`). Designed
  from text with Qwen3-TTS VoiceDesign, which is Apache-2.0. No recording was used. They're
  the candidate default voice.
- **The operator's personal voice cast**: four voices designed in Fish Audio from text,
  with references rendered once by `make-refs.py`. They belong to another product, not
  bromigOS. Fish's terms would apply if that ever changed.

### VECTOR's local voice

VECTOR's local voice runs on the user's own NVIDIA card. Neither model ships in a package.
On first use, each file is fetched from one pinned revision and checked against its sha256
(`holo/local_models.py` in the vector repository). A file that doesn't match is deleted.

- **Speech: Qwen3-TTS 12 Hz 0.6B Base**, by the Qwen team, Apache-2.0
  (<https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base>). We converted Qwen's official
  safetensors to 8-bit GGUF with qwentts.cpp's own tools (MIT,
  <https://github.com/ServeurpersoCom/qwentts.cpp>). Our files matched the qwentts.cpp
  author's published conversion byte for byte, so that copy is fetched and checked against
  our hashes. The vector repository's `tools/convert-local-voice.sh` repeats the
  conversion. It speaks with the user's own reference voice.
- **Hearing: Parakeet TDT 0.6B v2**, by NVIDIA, licensed under
  [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/)
  (<https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2>). The int8 ONNX export is
  <https://huggingface.co/istupakov/parakeet-tdt-0.6b-v2-onnx>, CC-BY-4.0, used unchanged.
  The licence asks for credit: this note, VECTOR's `docs/configuration.md` and any About
  text that lists his models carry it.

### Other assets

- **The Bromigos logos in `brand/`** were traced locally from the canon
  `bromigos-logo.png` with potrace. Their text is set as outlines.
- **The app launcher's icons.** VECTOR's two live in the vector repository's
  `assets/icons/`. The menu's flame is the canonical `theme/emblem/flame.svg`. The others
  are glyphs in the burn-in's ring.
- **The bar's icons** use 1-pixel strokes, in the style of the rest of the bar's set.
- **The peripheral modules** need openrazer, python-evdev and xkeyboard-config's `fkeys`
  option. These are dependencies, not vendored ([peripherals.md](peripherals.md)).

### STATIC, the mascot

- **What ships now: a placeholder.** STATIC's code-drawn rig, faces, Den TV poses and loops,
  and the terminal's pixel head. Every shape is written in `lib/bromigos_static.py` and
  `lib/bromigos_static_term.py` and drawn at run time in the theme's colours. No image
  file or generated pixel ships.
- **What ships with it: the painted shells.** STATIC rides many machines ("shells"), and
  the guide's Tonight card casts them by what the guide is doing. NOIR hosts, STATIC's
  signal tunes in, OWL searches for a signal, NOIR powers down when the den is asleep, and
  LINEMAN fixes what broke. Each is a two-second loop cut from a clip of a locked scene
  board (`bromigos-mascot-art`, `/usr/share/bromigos/static/`). The apps load art by name
  and height from that folder's `manifest.json` (`lib/bromigos_static_art.py`; BRODEC's
  `assets/static/manifest.json` uses the same schema). Where a name has no art, or the
  picture would be smaller than its `min` height (a terminal's half-blocks), the
  placeholder draws. The pixel head (`head:*`) and the remote pose stay the placeholder's
  until the CORE shell's board is locked.
- **What ships with it: the station's crew.** Five cut-outs of the shells whose boards are
  locked (`mascot/crew/`: OWL twice, LINEMAN twice, NOIR), each a single figure on a clear
  background, 300 pixels high. The Lab board's station (Lamplight) stands them where a
  real event needs them: OWL on the mast, LINEMAN at the machine that needs you, the rest
  in quarters. The board's build copies them into its page (`board/web/scripts/art.mjs`);
  they are not in `bromigos-mascot-art`. Where a shell has no cut-out, the station falls
  back to a round portrait lifted from that shell's loop in the guide, and then to its
  name. SPARK, HERMIT and EXO have no cut-out there: their boards aren't locked, so on
  the station they are named in words.
- **What ships with it: the post's crew.** LINEMAN, OWL and EXO walk and work on the Lab
  board's post (`board/web/public/post/`, Activity's hero). Each has two walking loops and
  a standing loop for each kind of work, about 130 pixels high. Each view was redrawn from
  the shell's cut-out with Qwen-Image-Edit-2511 and animated with Wan 2.2 I2V-A14B, both
  Apache-2.0. These are the only paintings of EXO in this repository.
- **How the shells were made.** Scene boards were painted on the lab with
  Qwen-Image-Edit-2511 (Apache-2.0), using the approved concepts as identity references.
  BLACKFLAME locked them on 2026-10-31. The clips are Wan 2.2 I2V-A14B (Apache-2.0) from
  those panels, at 832x480 and 16 frames a second. The two transformations are
  first-and-last-frame clips between a panel and an edit of it. SeedVR2 7B (Apache-2.0)
  upscaled each clip to 1248x720, and RIFE 4.9 (MIT) doubled its frames. ffmpeg cut and
  looped them. No Qwen-Image 2.1 output is in any of them, and no text is painted in.
- **Where the design came from.** The character was designed from concept sheets made on
  the lab with Qwen-Image 2.1 (2026-10-30). The six screen faces BLACKFLAME approved
  (2026-10-31) were redrawn here as pixel grids. Those sheets are under the Qwen Research
  License (non-commercial). They are lab material and are not in this repository.
- **Before anything with STATIC is sold.** The rig is hand-written, but its look follows
  the non-commercial concepts closely. Before a commercial use, such as merchandise, a paid
  app or a store listing, have the character reviewed. If needed, redraw him from a brief
  rather than from the concepts.

### The Drift map's lore catalogue

`live/lore/catalog.json` holds the fields the Drift map reads from bromigos.org's
privacy-checked public lore export, `public/lore/data/lore.json`. It has only the lore
the site publishes, nothing the site leaves out. `tools/lore/sync-catalog.py` copies it.

### Docs and README images

These images in [`docs/images/`](images/) appear in the README and the docs. Each was
resized to WebP for the repository.

- **The render set** (`tools/screenshots/render.py`), drawn offscreen at 2560x1440 with
  demo readings and a made-up lab, resized to 1600 wide:
  - `hero-wick.webp`: the desktop in the Wick, with the bar, the panels and a terminal
  - `widgets.webp`: the panels, cropped from the hero's master
  - `themes-grid.webp`: all eleven themes as the theme switcher previews them, each named
  - `mire-desktop.webp`, `cinder-desktop.webp`: the desktop in Mire and in Cinder
  - `vector.webp`: VECTOR answering on the desk
  - `holo-deck.webp`: the holo deck
  - `menu.webp`: the menu, with a search typed
  - `settings-theme.webp`: Settings on its Theme page
  - `lab-console.webp`: `bromigos lab`, drawn on the tests' recorded lab, not a real one
  - `iso-menu.webp`: the install medium's boot menu, as GRUB draws it in a VM
  - `shift-desk.webp` (also in the manual's images): the shift on the desktop, the bar's
    island, Peek opened by a real click on it and a ghost's notice from the real dunst, on
    the made-up example-co shift (`shift-desk`). Its faces are the public roster's
  - `tidewell-loop.webp`: the desktop in Tidewell, moving. An animated WebP, re-encoded at
    960 wide to keep it under 2 MB
- **Published stills from bromigos.org** (`public/media/` on the site). They're offscreen
  renders of the live layer and the panels (widgets), with demo data.
  - `world-tidewell.webp`, from `world-tidewell`
  - `world-mire.webp`, from `world-mire`
  - `world-rime.webp`: not from the site. The desktop in Rime, rendered offscreen with demo
    readings (`tools/screenshots/render.py`, `world-rime`), 1600 wide
  - `world-sunder.webp`: not from the site. The desktop in Sunder, rendered offscreen with
    demo readings (`tools/screenshots/render.py`, `world-sunder`), 1600 wide
  - `timeline.webp`, from `deck-timeline`
  - `drift-map.webp`, from `map-drift`
  - `screensaver.webp`, from `overlay-screensaver`
  - `panels-cinder.webp`: not from the site. The six panels in Cinder's colours, drawn
    offscreen with demo readings (`tools/screenshots/panel-pictures.py`, `panels-cinder`)
- **Offscreen renders by bromigOS's own test tools.** No faces and no real hostnames, except
  the public roster's ghosts in the shift's pictures.
  - `shift-window.webp` (also in the manual's images): the shift window on REDLINE's session,
    drawn from the made-up example-co fixture in a private headless weston
    (`bromigos shift render window OUT --demo homelab/tests/fixtures/shift/example-co.json
    --route /c/example-co/s/GS-226/event/6`), 1600 wide. The faces are the public roster's
  - `shift-command-center.webp` (also in the manual's images) and `shift-calendar.webp`: the
    shift window's Command Center and its calendar's week, drawn from the made-up example-co
    and other-co fixture (`homelab/tests/fixtures/shift/example-co.command.json`) in a private
    headless weston (`bromigos shift render window OUT --demo
    homelab/tests/fixtures/shift/example-co.json --route command`, and `--route calendar`),
    1400 wide. The faces are the public roster's.
  - `shift-crew.webp`: the shift window's crew across example-co and other-co, drawn the same way
    (`--route crew`), 1400 wide. The faces are the public roster's.
  - `command-center-tour.webp` (also in the manual's images) and `desktop-tour.webp` (the README's
    tour of the desktop, the shift, the Command Center, the themes and Tidewell): short
    animated WebP loops cut from the pictures in this folder by `tools/media/clip.py`, from the
    storyboards in `tools/media/clips/` (a slow push in on each still, crossfades, no sound),
    under 2 MB each. They contain nothing the stills don't.
  - `theme-switcher.webp`: the Customize window on its Themes tab, with all nineteen
    themes' previews (each the whole 1920×1080 desktop, drawn in the nested desktop),
    Mire chosen, over the Wick (`tools/screenshots/render.py`, `theme-switcher`: the
    switcher's own renderer, `tools/theme-switcher/render.sh` with
    `BROMIGOS_PREVIEWS_HOLD=1`, in a headless weston), 1600 wide. Redrawn 2026-10-20,
    after kwin 6.8 had cut the previews to their top-left corner
  - `customize-widgets.webp`: the Customize window on its Widgets tab, every widget drawn
    with demo readings (`tools/screenshots/render.py`, `customize-widgets`), 1600 wide
  - `edit-mode.webp`: edit mode on the Wick desktop, NETWORK picked, with the tray
    (`tools/screenshots/render.py`, `edit-mode`: the nested desktop, demo readings),
    1600 wide
  - `settings-idle.webp`, `settings-accessibility.webp`, `settings-updates.webp`: the
    Settings window, with fixture data
  - `boot-menu.webp`, `boot-snapshots.webp`: GRUB's menu and its snapshot list, in QEMU
    (`boot-snapshots`: `tools/screenshots/manual-pictures.py`, `settings/grub/preview.py --menu snapshots` in Mire's theme,
    sample dates)
  - `den-colour-themes.webp`: the same strip of the den in the Wick, Cinder and Rime
    (`tools/screenshots/manual-pictures.py`, `den-colour-themes`: the live layer offscreen, demo readings), 1600 wide
  - `den-world-colours.webp`: the desktop in Wick · Tidewell and Wick · Mire, each beside
    its world, Tidewell and Mire (`tools/screenshots/manual-pictures.py`, `den-world-colours`: the nested desktop at
    2560x1440 with SYSTEM, NETWORK and a terminal, demo readings; four pictures in a
    two-by-two sheet), 1600 wide
  - `den-tv.webp`: the den TV playing a test pattern that ffmpeg generates, with its hint
    (`tools/screenshots/manual-pictures.py`, `den-tv`: `live/tools/offscreen.py bg` with `OFF_TV`, cut around the TV)
  - `world-tvs.webp`: Den TV on Mire's porch set and Tidewell's drowned monitor, each
    playing STATIC's `late-night` bump (`live/tools/offscreen.py world` with `OFF_TV`, at
    22:00, cropped and set side by side), 1600 wide
  - `den-tv-loop.webp`: the den's big monitor playing STATIC's `crew` bump, a three-second
    animated WebP cut from `live/tools/offscreen.py bg` with `OFF_DEMO=1` (sample readings from
    `live/live/demo.py`: a made-up machine, never the one drawing) and `OFF_TV`, by
    `tools/media/den-tv-clip.sh`; 840 wide, under 2 MB
  - `den-tv-guide.webp`: The standalone Den TV app, the channel guide, with made-up channels and
    generated stripe posters from a stand-in Jellyfin (`desktop/tests/test_den_tv_guide.py`
    with `BROMIGOS_TEST_SHOTS`, cropped)
- **The README's header emblem** is `themes/wick/emblem/emblem-512.png`, from the Wick's
  emblem kit. It's not copied into `docs/images/`.

### Manual pictures

These images in `manual/src/images/` illustrate the manual. Each shows bromigOS only, with
no likeness and no lab hosts.

- **`den-tv.webp`**, on the Themes and worlds page. The den TV playing a test pattern that
  ffmpeg generates, with its hint, rendered offscreen (`tools/screenshots/manual-pictures.py`, `den-tv`). The same picture
  as the docs'.
- **`den-tv-guide.webp`**, on the Themes and worlds page. The standalone Den TV channel guide with made-up channels and generated stripe posters from a stand-in Jellyfin, drawn in
  a headless weston (`desktop/tests/test_den_tv_guide.py`), cropped. The same picture as
  the docs'.
- **`shift-command-center.webp`**, on The Command Center page. The shift window's Command Center on
  the made-up example-co and other-co fixture (`bromigos shift render window --route command`, in
  a headless weston). The same picture as the docs'.
- **`command-center-tour.webp`**, on The Command Center page. The Command Center, the calendar's week,
  the crew and one session as a short animated loop, cut from the docs' pictures by
  `tools/media/clip.py` (`tools/media/clips/clip-command-center.json`). The same picture as the
  docs'.
- **`shift-window.webp`**, on The shift page. The shift window on the made-up example-co
  fixture (`bromigos shift render window`, in a headless weston). The same picture as the
  docs'.
- **`shift-desk.webp`**, on The shift page. The shift on the desktop: the bar's island,
  Peek and a ghost's notice, on the made-up example-co shift, over the Wick
  (`tools/screenshots/render.py`, `shift-desk`). The same picture as the docs'. The faces
  are the public roster's portraits, which are fictional ghosts.
- **`app-launcher.webp`**, on the Getting around page. The app launcher (Alt+P, rofi)
  listing bromigOS's own entries, in the nested desktop, cut to its window
  (`tools/screenshots/manual-pictures.py`, `app-launcher`).
- **`boot-menu-snapshots.webp`**, on The boot menu page. The installed system's GRUB
  snapshot list in Mire, drawn by GRUB in a VM with sample dates (`tools/screenshots/manual-pictures.py`,
  `boot-snapshots`). The same picture is `docs/images/boot-snapshots.webp`.
- **`boot-menu-stick.webp`**, on The boot menu page. The install stick's GRUB menu as
  GRUB draws it in a VM (`settings/grub/preview.py --menu medium --mode 1600x900`, the
  medium's theme from `build-grub-theme.py --medium`; `tools/screenshots/render.py`,
  `boot-menu`, makes it at 2560x1440). The entries are the desktop medium's first level,
  as of 2026-11-01. The same picture is `docs/images/iso-menu.webp`.
- **`desktop-tour.webp`**, on the Getting around page. The Wick desktop, rendered
  offscreen with demo readings (the `hero-wick` scene), with numbered callouts
  (`tools/screenshots/manual-pictures.py`, `desktop-tour`). The callouts are placed from
  where the nested desktop puts the bar, the panels and the terminal
  (`tools/screenshots/tour_callouts.py`); a run where one would point at nothing stops
  without writing the picture. Make it again with
  `tools/media/media.py run --only desktop-tour`.
- **`desktop.webp`**, on the Welcome page. The Wick desktop, rendered offscreen with demo
  readings (`tools/screenshots/render.py`, `hero-wick`).
- **`driftmap.webp`**, on the Holograms page. The Drift map, rendered offscreen with demo
  readings (`tools/screenshots/render.py`, `driftmap`).
- **`holodeck.webp`**, on the Holograms page. The holo deck, rendered offscreen with demo
  readings (`tools/screenshots/render.py`, `holodeck`); a made-up lab.
- **`hologram-gallery.webp`**, on the Holograms page. The hologram gallery on Mire's stilt
  shack, rendered offscreen; the lab's name in its corner painted out.
- **`lab-board-door.webp`**, **`lab-board-home.webp`**, **`lab-board-activity.webp`**,
  **`lab-board-machine.webp`**, **`lab-board-room.webp`** and **`lab-board-calendar.webp`**, on The Lab board page. The board's page in headless
  Chromium, from its test copy and fixtures (`SHOTS=DIR SHOTS_STATES=lab,post npx
  playwright test shots --project=desktop` in `board/web/`, after `npm run build:fixtures`), cropped to 1280 wide. The
  example server and its machines (`myserver`, `vault`, `node3`, `mydesk`) and every job
  are made up.
- **`lab-console.webp`** and **`lab-job-cancel.webp`**, on The lab console and Your media pages.
  Textual exports from the recorded fake lab (`homelab/tests/test_lab_tui.py`), rendered
  from SVG. The dashboard and the job cancellation question use made-up readings,
  never the operator's desktop or live lab data.
- **`dictation.webp`**, on Dictation. The real dictation panel in a nested Hyprland,
  cropped from `desktop/tests/e2e_dictation_nested.py --shots DIR`, with synthetic audio
  and a made-up transcript. The microphone and audio meter are drawn in code.
- **`media-library.webp`**, **`media-search.webp`**, **`media-channel-picker.webp`**, **`media-channel-membership.webp`** and **`media-delete.webp`**, on The lab console and Your media
  pages. `bromigos media`'s TV and Search tabs, channel picker, membership labels and Delete/Cancel question, exported by its tests
  (`homelab/tests/test_media_tui.py`, `MEDIA_SCREENSHOTS=DIR`) from a fake media stack with
  made-up titles, converted from SVG at 1600 wide.
- **`menu.webp`**, on The menu page. The menu with a search typed, rendered offscreen
  with demo readings (`tools/screenshots/render.py`, `menu`).
- **`screensaver.webp`**, on the Idle and lock page. The screensaver's still from
  bromigos.org (`public/media/overlay-screensaver`), rendered offscreen with demo
  readings.
- **`settings-accessibility.webp`**, on the Accessibility page. Settings › Accessibility
  in the Wick, rendered offscreen.
- **`settings-extensions.webp`**, on the Extensions page. Settings › Extensions in the
  Wick, rendered offscreen (the starter extensions).
- **`settings-idle.webp`**, on the Idle and lock page. Settings › Idle & lock in the Wick,
  rendered offscreen (`bromigos settings --render`).
- **`settings-peripherals.webp`**, on the Keyboards and peripherals page. Settings ›
  Peripherals in the Wick, rendered offscreen (a Razer keyboard's module).
- **`settings-search.webp`**, on the Settings page. Settings searching for "do not
  disturb", in the Wick, rendered offscreen.
- **`settings-shortcuts.webp`**, on the Your own shortcuts page. Settings › Shortcuts in
  the Wick, rendered offscreen.
- **`settings-targets.webp`**, on the Creating with AI page. Settings › Creation targets
  in the Wick, rendered offscreen.
- **`settings-updates.webp`**, on the Updating and rolling back page. Settings › Updates &
  recovery in the Wick, rendered offscreen (an example repository address).
- **`settings.webp`**, on the Settings page. Settings on its Theme page, rendered
  offscreen with demo readings (`tools/screenshots/render.py`, `settings`).
- **`theme-cinder.webp`**, on the Themes and worlds page. The desktop in Cinder, rendered
  offscreen with demo readings (`tools/screenshots/render.py`, `theme-cinder`).
- **`theme-switcher.webp`**, on the Themes and worlds page. The Customize window on its
  Themes tab over the Wick, with all nineteen themes' previews and Mire chosen, rendered
  offscreen with demo readings (`tools/screenshots/render.py`, `theme-switcher`). The
  same picture as the docs'.
- **`customize-widgets.webp`**, on the Themes and worlds page. The Customize window on its
  Widgets tab over the Wick, rendered offscreen with demo readings
  (`tools/screenshots/render.py`, `customize-widgets`). The same picture as the docs'.
- **`edit-mode.webp`**, on the Panels page. Edit mode on the Wick desktop, NETWORK picked,
  rendered offscreen in the nested desktop with demo readings
  (`tools/screenshots/render.py`, `edit-mode`). The same picture as the docs'.
- **`themes-grid.webp`**, on the Themes and worlds page. The eleven themes as the theme
  switcher previews them, rendered offscreen with demo readings
  (`tools/screenshots/render.py`, `themes-grid`).
- **`timeline.webp`**, on the Holograms page. The timeline deck, rendered offscreen with
  demo readings (`tools/screenshots/render.py`, `timeline`); demo history.
- **`vector.webp`**, on the VECTOR page. VECTOR answering on the desk, over the Wick,
  rendered offscreen with demo readings (`tools/screenshots/render.py`, `vector`); a
  made-up lab.
- **`world-mire.webp`**, on the Themes and worlds page. The desktop in Mire, rendered
  offscreen with demo readings (`tools/screenshots/render.py`, `world-mire`).
- **`world-tidewell.webp`**, on the Themes and worlds page. The desktop in Tidewell,
  rendered offscreen with demo readings (`tools/screenshots/render.py`, `world-tidewell`).
- **`world-rime.webp`**, on the Themes and worlds page. The desktop in Rime, rendered
  offscreen with demo readings (`tools/screenshots/render.py`, `world-rime`).
- **`world-sunder.webp`**, on the Themes and worlds page. The desktop in Sunder, rendered
  offscreen with demo readings (`tools/screenshots/render.py`, `world-sunder`).
- **The installer's pictures** (`installer-*.webp`), on the Install and The installer
  pages. These, the `server-*.webp` pictures and Field Kit's Home, Repair and VECTOR are
  made together by `tools/screenshots/install-pictures.sh`. The graphical installer's steps, drawn offscreen in a headless weston on the
  recorded disks with the fake back end (`iso/test/installer/render-gui.sh`), and the text
  installer's, exported by Textual (`iso/test/installer/tui-shots.py`, and the server
  steps from `test_server.TextSteps` with `BROMIGOS_INSTALLER_SHOTS`). Made-up person
  (Alex Rivera), example addresses (192.0.2.x) and example keys. 1280 wide; the text
  screens without the window frame.
- **`server-*.webp`**, on the Setting up bromigOS Server page. bromigOS Server's steps in
  the graphical installer (`render-gui.sh --probe fixtures/probe-server.json` with
  `BROMIGOS_INSTALLER_RENDER_ONLY=server-`), and the server's first-start tour
  (`bromigos welcome-console --render DIR --size 120x35`, its sample data). Example
  addresses and keys only.
- **`welcome-tour-lab.webp`** and **`welcome-tour-lab-link.webp`**, on The welcome tour
  page. The welcome tour's Your lab step (its three tiles) and its link code for a hosted
  lab, drawn offscreen in a headless weston with the tour's recorded events
  (`tools/welcome/render.sh`, `welcome-lab` and `welcome-lab-hosted`). Example code and
  card name only; the holograms are drawn in code.
- **`welcome-tour-phone.webp`**, on the Pair your phone page. The welcome tour's Pair your
  phone step, drawn the same way (`tools/welcome/render.sh`, `welcome-phone`). Example
  pairing code only; the QR codes are the tour's sample data.
- **`welcome-tour-ghosts.webp`**, on The welcome tour page. The tour's optional Your ghosts
  step, drawn the same way (`welcome-ghosts`): six of the public roster's faces with their
  roles, and the sample session store `https://sessions.example.com`. The welcome tour's
  pictures were redrawn on 2026-11-29 in the Ghost UI's shapes.
- **`live-welcome-card.webp`**, on the Install and The installer pages. The live desktop's
  welcome card, captured from the install stick in a VM (host `bromigos-live`).
- **`fieldkit-boot-menu.webp`**, on the Field Kit page. Field Kit's boot menu as GRUB draws
  it in a VM (`tools/screenshots/manual-pictures.py`, `fieldkit-boot-menu`: `settings/grub/preview.py --menu fieldkit`, the
  first level of `iso/fieldkit/grub/grub.cfg`, the Wick's medium theme). **`fieldkit-home.webp`**, **`fieldkit-repair.webp`** and
  **`fieldkit-vector.webp`**: `bromigos fieldkit` in kitty in a headless weston, against
  the stand-in engine of `iso/fieldkit/term-capture.sh` (a made-up QEMU computer, the
  install named `alex-pc`).

### The ghosts' faces

The Ghost UI shows each ghost as a round face ([DRIFTGLASS.md](DRIFTGLASS.md#shape-and-type)).
Every ghost is its job plus a short name, "Builder · Max" ([ghosts.md](ghosts.md), "Faces"); the
old lore characters stay in the universe and are no ghosts. Each cast ghost gets a new portrait;
`tools/ghost-faces/make.py` crops each 512 px portrait to its head and shoulders, lays it on the
hologram stage colour and writes it at 64 and 128 px. VECTOR has no portrait: his face is his
own hologram's ring and core, cut from `desktop/art/vector-idle.png`. A ghost whose portrait
isn't made yet shows its job's icon (the cast's `icon`, a Material Symbols name) or its job's
initials, beside its name: never a blank.

The cast's portraits were painted on 2026-12-09 on the owner's lab with free Apache-2.0 models
only (Qwen-Image-2512 and its Lightning LoRA on the lab's ComfyUI), by brodec's
`tools/bromigos/ghost_cast.py` from a written description of each character (no name in any
prompt, no real person's likeness, no reference picture), in the codec house style: phosphor
green with one glowing accent in the job's colour. Each job's prompt, seed and the model's
licence are logged with the run; the 512 px originals are brodec's `assets/ghosts/<id>.webp`.

The script reads the cast from `lib/bromigos_ghostwords.py`, writes nothing for any other
id, and stops if the privacy check (`tools/privacy/private_words.py`) finds a private name.
`desktop/tests/test_ghostui.py` checks the folder holds only the cast's portraits.

Beside them, `desktop/art/ghosts/cast.json` (installed to `/usr/share/bromigos/ghosts/`) is
data, not art: the agents repository's cast, each ghost's id, job, name, handle, icon, one line
and the role keys it covers, copied in by `tools/ghost-cast/sync.py`.

The Lab board shows the same faces: `board/web/scripts/art.mjs` copies the 128 px portraits into the
page's `public/ghosts/` and the cast into `lib/ghost-roster.gen.json` when the
page is built. Neither copy is committed.

## Provenance

On 2026-10-08 the operator cleared every bromigOS and brand asset to ship and to show on
bromigos.org, except the bare-face likeness art above. In his words: "all of our assets
should be totally fine. We did all of the correct ways to generate them."

The site doesn't caption the art as AI-generated. This file records how each piece was
made. For reference, here are the terms each provider published, as read on 2026-10-08:

| Model (route through nolgia) | Terms |
|---|---|
| gpt-image-2.5-flare (OpenAI API) | <https://openai.com/policies/services-agreement/> (updated 2025-12-01), <https://openai.com/policies/sharing-publication-policy/> (updated 2022-11-14) |
| minimax-h3 (MiniMax Open Platform API) | <https://platform.minimax.io/protocol/terms-of-service> (effective 2026-03-30) |
| remove-background (Bria, through fal) | <https://fal.ai/legal/terms-of-service> (updated 2026-09-08); Bria's background-removal terms (September 2026 v1.5, from Bria's Legal Lobby) |
| hunyuan3d-v3 (Tencent, through fal) | <https://www.tencentcloud.com/document/product/301/78149> (updated 2026-03-10), <https://www.tencentcloud.com/document/product/301/74049> |
| seedream-4.5, seedance-1-5-pro (BytePlus, through OpenRouter); seedance-2.5 (through SeeGen) | <https://openrouter.ai/terms> (updated 2026-08-31), <https://docs.byteplus.com/en/legal/docs/service-specific-terms>, <https://seegen.ai/terms-of-use> |
| Hunyuan3D 2.1 (local) | <https://huggingface.co/tencent/Hunyuan3D-2.1/blob/main/LICENSE> |
| Qwen-Image-2.1 (local) | <https://huggingface.co/Qwen/Qwen-Image-2.1/blob/main/LICENSE> |
| SeedVR2 7B (local, int8 weights from Comfy-Org/SeedVR2) | <https://huggingface.co/ByteDance-Seed/SeedVR2-7B> (Apache-2.0) |
| Qwen-Image-Edit-2511 (local) | <https://huggingface.co/Qwen/Qwen-Image-Edit-2511> (Apache-2.0) |
| Wan 2.2 I2V-A14B (local, fp8 weights from Comfy-Org) | <https://huggingface.co/Wan-AI/Wan2.2-I2V-A14B> (Apache-2.0) |
| RIFE 4.9 (local, through ComfyUI-Frame-Interpolation) | <https://github.com/hzwer/Practical-RIFE> (MIT) |
| ElevenLabs sound effects | <https://elevenlabs.io/terms-of-use> (2026-03-31), <https://elevenlabs.io/sound-effects-terms> (2026-02-12) |
| nolgia itself | <https://nolgia.ai/terms> (updated 2026-10-08) |

The local processing tools, Depth Anything V2, SAM, LaMa and BiRefNet, are open-weights
models used to split and cut the paintings.

- **Den TV launcher icon** (`theme/app-icons/*/apps/bromigos-den-tv.svg`): **yes**.
  Drawn in code by `theme/tools/build-app-icons.py`, like the other launcher icons.
  A TV outline and play glyph; no outside art.

- **Text console login banner** (`settings/console/60-bromigos.issue`): **yes**.
  Original ASCII text and frame, drawn for bromigOS. No outside art or patched font.

- **mehshell prompt wordmark and width data**: **yes**. The `bromigOS` wordmark is
  plain original text. Unicode 17 East Asian Width ranges use Unicode License V3;
  mehshell's package includes the upstream `LICENSE-UNICODE` notice.

- **Fleet runtime charts and compiler assets** (`homelab/share/fleet-runtime/`):
  **yes**. Control-plane and gateway templates are original code. The worker
  chart bundles unmodified GitHub Actions Runner Controller 0.14.2 charts under
  Apache 2.0, with upstream license and archive provenance beside them.
  The unmodified Kata Containers 4.4.0 deploy chart is Apache 2.0, with its
  license, pinned archive checksum, image digests and source URL alongside it.
- **Fleet company identity discovery** (`business/discovery.py`): **yes**.
  Original code. It reads the user's GitHub identity and grants without outside
  graphics, credentials or organisation data in the shipped files.
