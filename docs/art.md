# Making a world's art

A world's art is data, like its colours. `themes/<world>/art.toml` lists every asset the
world is made from, with the recipe for each: concept paintings, edits, actor sprites,
video loops, cutouts and local steps. `bromigos art` prices what isn't made yet, makes
it, and logs every job. Running it again skips whatever is made and unchanged.

Art can be made in two places:

- **A ComfyUI** on your homelab or on this machine. It costs nothing, and the weights'
  licences apply.
- **nolgia**, a paid service that runs hosted image, video and 3D models, through its
  official Rust SDK ([`nolgia`](https://docs.rs/nolgia)). It costs credits.

Which one makes what is a setting, described [below](#creation-providers).

**Our own worlds are made on the lab only.** A world's `art.toml` with `lab_only = true`
never sends a job to nolgia. Every new world in this repository says so, and a check on
every pull request holds it to that ([worlds.md, "Lab only"](worlds.md#lab-only)).

**No ComfyUI yet?** The Creation studio sets one up on your machine, with the models that
fit its graphics card and these workflows: tick it in the Server installer, Add it on the
Lab board, or run `sudo bromigos lab apps add comfyui`. It writes your create.toml so
`bromigos art` uses it first. Its commands (`bromigos lab studio plan`, `apply`,
`rollback`) are in [lab.md](lab.md#the-creation-studio).

This page is for contributors who make a world's art. A *world* is a theme whose
wallpaper is a living scene. The theme format is in [theming.md](theming.md), and where
AI work runs is in [targets.md](targets.md). The [glossary](../manual/src/glossary.md)
defines bromigOS's terms.

<!-- site:art-commands -->
## Make the art

```bash
bromigos art init rime                # a new world's art.toml: lab-only, each stage sketched
bromigos art status mire              # what's made, missing, stale or new (no network)
bromigos art plan mire                # what a run would make, and the exact credits
bromigos art run mire                 # make it, and log each job
bromigos art run mire boot --force    # make one asset again
```

`status` also says which backends answer: nolgia's credentials, and the ComfyUI.

`--dir` names the world's theme folder. Without it, `bromigos art` looks for
`themes/<world>/` in the checkout you're in, then `~/.config/bromigos/themes/<world>/`,
then the shipped themes.

The code is the `bromigos-art` crate in `core/`. [core/README.md](../core/README.md) has
every option and the JSON documents.

## Where the files live

| Path | What it holds | In Git | Packaged |
|---|---|---|---|
| `themes/<world>/art.toml` | The recipes | yes | no |
| `themes/<world>/art.log.jsonl` | Every job and marked asset, appended | yes | no |
| `themes/<world>/art/` | Working sources: paintings, references, masks, raw clips | no | no |
| `themes/<world>/backgrounds/`, `live/` | What the world ships | yes | yes |

`themes/.gitignore` keeps `art/` out of Git. `bromigos theme set` never copies
`art.toml`, `art.log.jsonl` or `art/` into the rendered theme.

Sources under `art/` stay on the machine that made them. On another machine, their
assets show as `missing`. They're only made again if something that reads them has to
be.

### Local finishing tools

Two tools in `theme/tools/` finish what a ComfyUI or nolgia makes:

- **`glow-loop.py RAW OUT`** turns a raw clip of a glowing creature on black into a
  world's loop. It cuts at the frame most like the first, so the loop wraps. It crops to
  the creature, sizes it near how big it's drawn, and lifts near-black to black, so the
  creature leaves no box around it.
  - `--stacked LO HI [--fill R]` writes the stacked-alpha layout instead. Use it for a
    dark body that should hide the water behind it, like Tidewell's burrs.
  - `--mask [FEATHER]` also writes `OUT-mask.png`, a soft oval that thins a cloud or a
    reef out at its edge, like Tidewell's lampfry.
  - `--fade [SPAN]` fades the loop to black at each edge its glow runs off the raw clip,
    and only there, over SPAN of its height or width (0.15 if you leave SPAN out). Without
    it, smoke that rises out of the top of the clip ends at a hard line, like Cinder's
    smoking ground did.

  `bromigos art make video.loop --alpha luma|stacked|mask` runs it for you. The package
  installs it as `/usr/share/bromigos/tools/glow-loop.py`.
- **`plate-patch.py THEME FLAT EDITED MASK LAYER…`** writes an edit of the flattened
  layers back into the layers, inside the mask only. Each pixel goes to the front-most
  layer that covers it, so a swaying layer never uncovers a copy of itself. That's how
  the painted fish came out of Tidewell's water.

## `art.toml`

```toml
format = 1
lab_only = false           # true: every asset on a ComfyUI, never nolgia (see below)

[defaults]                 # request options every asset gets, unless it sets its own
aura = false
render_quality = "high"

[[assets]]
id = "comp-v3"             # unique: lowercase letters, digits, - _ .
version = 1                # bump it to make the asset again on purpose (default 1)
kind = "image"
model = "gpt-image-2.5-flare"
prompt = '''A night bayou…'''          # or prompt_file = "art/prompts/comp.txt"
inputs = ["art/refs/den-empty.jpg"]   # reference images
aspect = "16:9"
quality = "2k"             # the model's upscale tier; leave it out for the model's default
out = "art/comps/mire-comp-v3.png"
note = "free text, not part of the recipe"

[[assets]]
id = "comp-v4"
kind = "edit"
model = "gpt-image-2.5-flare"
input = "@comp-v3"         # another asset's output
mask = "art/masks/mire-edit-mask.png"   # a PNG: transparent means "may change"
prompt = '''Edit this painting…'''
out = "art/comps/mire-comp-v4.png"

[[assets]]
id = "water-loop"
kind = "video"
model = "seedance-2.5"
start = "@comp-v4"         # the first frame
loop = true                # end on the start frame (or end = "@other", or a file)
duration = 5               # seconds
resolution = "720p"        # the model's tier
audio = false
aspect = "16:9"
prompt = '''Locked-off camera; the water ripples…'''
out = "art/loops/water.mp4"

[[assets]]
id = "hollis-cut"
kind = "cutout"            # background removal
model = "remove-background"
input = "@hollis"
out = "art/actors/hollis-cut.png"

[[assets]]
id = "jelly-2x"
kind = "upscale"           # larger and sharper, on a ComfyUI (SeedVR2)
input = "live/loops/jelly-blue.mp4"
extra = { scale = 2 }
out = "art/loops/jelly-blue-2x.mp4"

[[assets]]
id = "water-lap"
kind = "sound"             # a sound effect from a prompt, on a ComfyUI (Stable Audio Open)
prompt = "slow water lapping at wooden stilts at night, close"
duration = 20              # seconds
out = "art/sounds/water-lap.flac"

[[assets]]
id = "layers"
kind = "command"           # a local step: no credits
run = ["layer-split", "{in}", "{outs}"]   # any program, on PATH or by path
inputs = ["@comp-v4"]
outs = ["backgrounds/layers/00-sky.webp", "backgrounds/layers/10-far.webp"]
```

The kinds are `image`, `edit`, `video`, `cutout`, `model3d` (a 3D model from a concept
image), `upscale` (a larger, sharper image or clip), `sound` (a sound effect from a
prompt) and `command`.

**`lab_only = true`** keeps the whole world on a ComfyUI. When the file is read, a model
that isn't `homelab:<workflow>`, or a provider that isn't `comfyui:<name>`, is an error.
An asset that names neither goes to create.toml's providers with nolgia left out. When no
ComfyUI answers, the job fails and says so, and never falls back to the cloud. The key
defaults to `false`, so a world of your own can still use nolgia. `bromigos art init`
writes `true`, and every world in this repository after Mire and Tidewell has it.

Paths are relative to the theme folder and must stay inside it. An input is a file there,
or `@id` for another asset's first output. Assets run in input order, and a cycle is an
error. Unknown keys are errors too, so a typo never passes silently.

| Key | Kinds | What it sets |
|---|---|---|
| `model` | all but `command` | The model or workflow. Required: there's no default model. |
| `provider` | all but `command` | Who makes it: `comfyui:<name>` or `nolgia` |
| `prompt`, `prompt_file` | `image`, `edit`, `video`, `sound` | The prompt, trimmed. Required for these kinds. |
| `inputs` | `image`, `command` | Reference images, or what `{in}` and `{ins}` read |
| `input` | `edit`, `cutout`, `model3d`, `upscale` | The one image or clip to work on. Required. |
| `mask` | `edit` | The edit's mask |
| `aspect` | `image`, `edit`, `video` | The aspect ratio |
| `quality` | `image`, `edit` | The upscale tier: `native`, `2k`, `4k`… per model |
| `render_quality` | `image`, `edit` | `auto` to `max`, for GPT Image models |
| `images` | `image` | How many. Outputs are lettered `-a`, `-b`… |
| `aura` | `image`, `edit` | nolgia's `aura` option |
| `start`, `end`, `loop` | `video` | The first frame (required), the last frame, or end on the first |
| `duration` | `video`, `sound` | Seconds. Required. A sound's is at most what its workflow makes: 47 for Stable Audio Open |
| `resolution` | `video` | The resolution tier: `720p`, `1080p`… |
| `audio` | `video` | Whether to generate sound |
| `extra` | all but `command` | A table merged into the request as it is |
| `run`, `outs` | `command` | The command and its outputs |
| `out` | all but `command` | Where the file goes. A sound's ends in its workflow's format: `.flac` for Stable Audio Open |

In a `command`'s `run`, `{dir}` is the theme folder, `{in}` and `{out}` are the first
input and output, and `{ins}` and `{outs}` are all of them, as whole arguments. The
command runs in the theme folder.

The house rule is the best-quality models, never a cheap tier by default. The format has
no default model and no default spending cap. A world names its models, and `plan` always
shows what they cost.

## Creation providers

`create.toml` says who makes each kind of art. Anyone can create with local tools, with
the paid service above, or with both. There are eight *capabilities*, each with a list of
*providers* in order.

| Capability | Makes | ComfyUI workflow | nolgia model |
|---|---|---|---|
| `image.generate` | A still from a prompt (nolgia also takes references) | `qwen-image-2512` | `gpt-image-2.5-flare` |
| `image.edit` | An edit of an image, masked or whole | `qwen-image-edit-2511` | `gpt-image-2.5-flare` |
| `image.cutout` | A transparent PNG of the subject alone | `lucida`, then `birefnet` | `remove-background` |
| `image.upscale` | A larger, sharper PNG of an image, alpha kept | `seedvr2-7b` | none |
| `video.loop` | A seamless loop from a still | `wan2.2-i2v-a14b`, `wan2.2-ti2v-5b` | `seedance-2.5` |
| `video.upscale` | A larger, sharper MP4 of a clip, frame rate and sound kept | `seedvr2-7b-video` | none |
| `model3d.generate` | A 3D model (GLB) from a concept image | `pixal3d`, then `hunyuan3d-2.1` | `trellis` |
| `sound.generate` | A sound effect (FLAC) from a prompt, up to 47 seconds | `stable-audio-open-1.0` | none |

These are the shipped defaults. The image models on a ComfyUI are Apache-2.0, so what they
make may ship in a product. Each has a faster Lightning workflow, and Qwen-Image 2.1 is
there only when you ask for it by name ([Check the licence first](#check-the-licence-first)).

The files merge key by key, and yours wins:

| File | What it is |
|---|---|
| `/usr/share/bromigos/default/create.toml` | Shipped: the workflow and model per capability, no provider lists |
| `~/.config/bromigos/create.toml` | Yours. `bromigos setup create` writes it. |
| `$BROMIGOS_CREATE_CONFIG` | Replaces yours, for tests and CI |

**Without a `providers` list, a capability follows `targets.toml`** ([targets.md](targets.md)).
Its targets come in your order: `homelab` is `comfyui:homelab`, `local` is
`comfyui:local`, and `cloud` is `nolgia`. Their ComfyUI addresses come from targets.toml,
unless a `[comfyui.<name>]` table here gives one. The shipped default lists no providers,
so `bromigos target local` moves every capability at once. A list here pins that
capability.

`bromigos art make` reports which target it ran on, with the provider and credits. When it
routes a world's asset, it skips a ComfyUI that doesn't answer.

```toml
format = 1

# ComfyUI instances. Each [comfyui.<name>] is the provider "comfyui:<name>".
[comfyui.local]
endpoint = "http://127.0.0.1:8188"
[comfyui.homelab]
endpoint = "@homelab:comfyui"          # the homelab.toml [[source]] named "comfyui"
# timeout_s = 900                      # optional, per job

# nolgia. Credentials never go in this file (see "Credentials").
[nolgia]
enabled = true
# max_credits_per_job = 80             # optional: skip nolgia for a pricier job

# Each capability: its providers in order, and what to run on each kind of provider.
[image.generate]
providers = ["comfyui:homelab", "nolgia"]
comfyui = "qwen-image-2512"            # a workflow, on any comfyui:* provider
nolgia = "gpt-image-2.5-flare"         # a nolgia model id

[video.loop]
providers = ["comfyui:homelab", "nolgia"]
comfyui = ["wan2.2-i2v-a14b", "wan2.2-ti2v-5b"]   # a list: tried in order on each ComfyUI
nolgia = "seedance-2.5"
```

**Providers.** A provider is `"comfyui:<name>"`, `"nolgia"` or `"none"`. The first
provider that is configured, reachable, and has the workflow or model makes the job. An
unreachable or unconfigured one is skipped. `"none"` stops the list, which turns the
capability off. Nothing falls through to a paid provider unless the list names it.

**Endpoints** are a URL or a reference, the same references `homelab.toml` uses. So the
file can live in a public dotfiles repository.

| Endpoint | Where the address comes from |
|---|---|
| `"http://127.0.0.1:8188"` | Written as it is |
| `"@env:BROMIGOS_COMFYUI_URL"` | An environment variable |
| `"@private:env.BROMIGOS_COMFYUI_URL"` | The private overlay (`~/.config/bromigos/private/config.json`), by dotted key |
| `"@file:~/path"` | A file's content |
| `"@vault:kv/path#field"` | Vault, through the `vault` command |
| `"@homelab:<source>"` | The endpoint of the `homelab.toml` `[[source]]` with that name |

**A ComfyUI in `homelab.toml`** is a source like any other. It needs `bromigos-homelab`.
Its `comfyui` adapter shows the queue and VRAM on the LAB panel, and provides the `media`
capability.

```toml
[[source]]
name = "comfyui"
type = "comfyui"
endpoint = "@private:env.BROMIGOS_COMFYUI_URL"
```

**Workflows** are ComfyUI graphs in API format. The shipped ones are in
`core/crates/bromigos-art/workflows/<name>.json`, installed in
`/usr/share/bromigos/art/workflows/`. Yours go in
`~/.config/bromigos/create/workflows/<name>.json`, and yours win over a shipped one with
the same name. Each declares the capabilities it serves and the model files it needs, so
`bromigos art status` can tell whether a ComfyUI has them.

**`art.toml` still wins for one asset.** You can pin it three ways:

- `model = "gpt-image-2.5-flare"`: a nolgia model.
- `model = "homelab:qwen-image-2512"`: that workflow on `comfyui:homelab`.
- `provider = "comfyui:local"` with `model = "<workflow>"`: any ComfyUI.

Without a pin, the asset's kind picks the capability, and `create.toml` picks the
provider.

### Make one thing, outside a world

`bromigos art make` runs a single job through the same providers. VECTOR's hologram
builder uses it.

```bash
bromigos art make image.generate --prompt "a brass telescope" --out telescope.png
bromigos art make image.cutout --input telescope.png --out telescope-cut.png
bromigos art make model3d.generate --input telescope-cut.png --out telescope.glb
bromigos art make sound.generate --prompt "wind over ice" --duration 12 --out wind.flac
```

Its options include `--input` (repeat for more), `--mask`, `--provider`, `--model` (needs
`--provider`), `--aspect`, `--duration`, `--resolution`, `--alpha`, `--max-credits` and
`--extra KEY=VALUE`. With `--json`, it prints the capability, the target, the provider,
the model, the output, the credits, the weights' licence, the job and the seconds it
took. A job on a non-commercial workflow also gets a `warning`. Every job, whichever way
it ran, is logged with its provider, credits and licence.

## Art made on a ComfyUI

An asset made by a ComfyUI costs no credits. `plan` prices it at 0 and checks it locally.
A run with only ComfyUI assets needs no nolgia login or catalog. `run` uploads the inputs,
queues the workflow, waits, and downloads the PNG, GLB, MP4 or FLAC. It logs the job with
`"credits": 0`, the backend (`comfyui:<name>`) and the weights' licence.

| Workflow | Capabilities | Weights | Licence |
|---|---|---|---|
| `qwen-image-2512` | `image.generate` | Qwen-Image-2512 fp8, with the Qwen2.5-VL-7B encoder. 50 steps | Apache-2.0 |
| `qwen-image-2512-lightning` | `image.generate` | The same, with lightx2v's 8-step Lightning LoRA. The fast option | Apache-2.0 |
| `qwen-image-edit-2511` | `image.edit` | Qwen-Image-Edit-2511 int8, with the same encoder. 40 steps | Apache-2.0 |
| `qwen-image-edit-2511-lightning` | `image.edit` | The same, with lightx2v's 8-step Lightning LoRA. The fast option | Apache-2.0 |
| `qwen-image-2.1` | `image.generate`, `image.edit` | Qwen-Image 2.1, with a Qwen3-VL-8B encoder. Only when a job names it | Qwen Research License: **non-commercial**, research and evaluation only |
| `lucida` | `image.cutout` | Lucida v7, a BiRefNet_HR fine-tune, on ComfyUI's own nodes | MIT |
| `birefnet` | `image.cutout` | BiRefNet-general, through the ComfyUI-RMBG node. The fallback without Lucida | MIT |
| `pixal3d` | `model3d.generate` | Pixal3D int8 on TRELLIS.2, with DINOv3, MoGe-2 and Lucida. Shape only | DINOv3 License (Meta); MoGe-2 and Lucida MIT |
| `hunyuan3d-2.1` | `model3d.generate` | Hunyuan3D 2.1, shape only. The fallback without Pixal3D | Tencent Hunyuan Community License: not in the EU, UK or South Korea |
| `seedvr2-7b` | `image.upscale` | SeedVR2 7B int8 and its VAE | Apache-2.0 |
| `seedvr2-7b-video` | `video.upscale` | The same, for clips | Apache-2.0 |
| `wan2.2-ti2v-5b` | `video.loop` | Wan 2.2 TI2V-5B with its VAE and the UMT5-XXL encoder | Apache-2.0 |
| `wan2.2-i2v-a14b` | `video.loop` | Wan 2.2 I2V-A14B's two fp8 experts, with the Wan 2.1 VAE | Apache-2.0 |
| `stable-audio-open-1.0` | `sound.generate` | Stable Audio Open 1.0 with the T5-base encoder, on ComfyUI's own audio nodes. 50 steps | Stability AI Community License: commercial use free under $1M annual revenue; T5-base Apache-2.0 |

Measured on a 32 GB GPU, with the voice models loaded alongside:

- `qwen-image-2512`: 130 seconds for a 1536-pixel still, 50 steps. Its 1328-pixel default
  is a quarter fewer pixels. Each model is bigger than what the card has free beside the
  voice models, so ComfyUI streams the rest of it from system memory.
- `qwen-image-2512-lightning`: 26 seconds for the same still, 8 steps.
- `qwen-image-edit-2511`: 81 seconds for an edit at about 1.6 megapixels, 40 steps.
- `qwen-image-edit-2511-lightning`: 26 seconds for the same edit, 8 steps.
- A job waits its turn behind others on a busy ComfyUI, so the time it takes can be
  much longer.
- `qwen-image-2.1`: 6 to 47 seconds an image.
- `lucida`: 2 seconds a cutout, using 1.0 GiB.
- `birefnet`: 4 to 6 seconds a cutout.
- `pixal3d`: 35 to 57 seconds a model, using 10.2 to 12.5 GiB.
- `hunyuan3d-2.1`: 18 to 27 seconds a model, peaking at 28.5 of 32.6 GiB.
- `seedvr2-7b`: 12 seconds to double a 640-pixel image, 16 seconds up to 8.4 megapixels,
  using 8.5 to 8.7 GiB.
- `seedvr2-7b-video`: 39 seconds for a 5-second 200x298 loop at 2x, and 116 seconds
  at 4x.
- `wan2.2-ti2v-5b`: 131 to 135 seconds for a 5-second loop at 720p. ComfyUI peaked at
  16.2 to 18.2 GiB.
- `wan2.2-i2v-a14b`: wired up but not measured yet. Its two experts are 28.6 GB on disk.
  Its graph is Comfy-Org's first-and-last-frame template.

**The 3D workflows make shape only.** VECTOR's hologram bake keeps geometry and edges,
never a texture, so that's enough.

- **Pixal3D** builds the shape lined up with the concept's pixels, so it follows the
  concept closely, down to a crane's lattice and cable. The graph remeshes the shape to a
  clean outer shell of at most 500,000 faces.
- Because Pixal3D follows the concept's *view*, a concept seen from above comes out
  leaning back. Its workflow sets `_meta.level`, and `bromigos art` stands the model
  upright afterwards. It records the angle in the GLB as
  `asset.extras.bromigos_levelled_deg`. A shape with nothing square keeps its pose.
- **Hunyuan3D 2.1** is the fallback for a ComfyUI without Pixal3D. Its outline is
  faithful, but its edges are noisier.

**Upscales** take one `input` and write a `.png` for an image or an `.mp4` for a clip.
`extra.scale` sets the factor: 2 by default, at most 4, and a whole number for a clip.
The factor is lowered, and the job says so, when the result would be bigger than the
workflow makes. That's 8.4 megapixels an image or a frame, and 120 megapixel-frames for a
whole clip. A 5-second loop at 24 fps can reach about 1 megapixel a frame. A longer or
larger clip is refused, with a suggestion to trim or split it. nolgia has no upscale
model, so upscales only run on a ComfyUI.

A clip is restored in short runs of frames, sized to the VRAM that's free when the job
starts. A model still loaded from an earlier job would leave room for one frame at a time,
and the frames would flicker. So the clip workflow sets `_meta.unload_first`: before the
job, `bromigos art make` asks an idle ComfyUI to unload its models (`POST /free`). When
ComfyUI is busy with someone else's work, nothing is unloaded, and the job says so.

**A workflow's `_meta`** declares its capabilities, its output (`png`, `glb` or `mp4`),
its `license`, the model files it `requires`, and where a job's values go. Those are in
`bind`: `image`, `prompt`, `seed`, `width` and `height`, `scale` and `prefix`, each a
`[node, input]` pair or a list of them. So a workflow of your own in
`~/.config/bromigos/create/workflows/` needs no code. A few more fields are optional:

| `_meta` field | What it does |
|---|---|
| `commercial` | `yes`, `conditional` or `no`: whether the licence allows commercial use. With `no`, every job warns |
| `resolution` | A new image's default size, as the edge of a square with the same pixel count (default 1536) |
| `features` | What it can do beyond its capabilities. `fast` marks a Lightning workflow |

A bound edit with a mask works on any model: after the edit, the original is laid back
over it everywhere the mask is opaque, before the picture is saved.

```toml
[[assets]]
id = "veilwing"
kind = "image"
model = "homelab:qwen-image-2512"
prompt = '''A single veilwing…'''
aspect = "16:9"
extra = { resolution = 1328 }                  # about 1328² pixels (512 to 2048; 2512's default)
out = "art/actors/veilwing.png"                # always one PNG

[[assets]]
id = "fish-out"
kind = "edit"
model = "homelab:qwen-image-edit-2511"
input = "@comp-v3"
mask = "art/masks/fish.png"                    # transparent may change; the rest is put back exactly
prompt = '''Remove the fish…'''
out = "art/comps/comp-v4.png"
```

The graph is filled in through the workflow's `bind`:

- the prompt;
- the size, from `aspect` and `extra.resolution`, on a 32-pixel grid;
- a seed from the asset's recipe, so the same recipe makes the same picture;
- for an edit, the image. Qwen-Image-Edit-2511 scales it to about 1.6 megapixels.

Qwen-Image-2512 draws from the prompt alone. A still with `inputs` is refused on it: make
an edit of the reference instead. Qwen-Image 2.1 reads up to ten references, but its
licence is non-commercial. `quality`, `render_quality` and `aura` are nolgia options.
They change nothing here, though they're still part of the recipe.

**For speed, use a Lightning workflow.** It takes 8 steps instead of 50 (a still) or 40
(an edit), for a little less detail. Pick it for one job, or make it your default:

```bash
bromigos art make image.generate --provider comfyui:homelab \
    --model qwen-image-2512-lightning --prompt "a brass telescope" --out telescope.png
```

```toml
# ~/.config/bromigos/create.toml
[image.generate]
comfyui = "qwen-image-2512-lightning"
[image.edit]
comfyui = "qwen-image-edit-2511-lightning"
```

**Watching a job.** Each prompt bromigos art queues asks ComfyUI for preview frames
(`preview_method: auto`), so `bromigos activity watch` and the Lab board can show the picture
as it's made ([lab jobs](activity.md#lab-jobs)).

**The ComfyUI's address** is `BROMIGOS_COMFYUI_URL`, or `comfyui_url = "…"` in
`~/.config/bromigos/art.toml`. The address is never in a theme or in this repository. A
private overlay can set the variable.

### Check the licence first

Art made with a model is bound by its weights' licence. The log records the licence for
each job, and `bromigos art make` prints it.

- **The defaults are Apache-2.0.** Qwen-Image-2512, Qwen-Image-Edit-2511 and their
  Lightning LoRAs allow commercial use. Keep the licence notice with what you ship.
- **Qwen-Image 2.1 is non-commercial: research and evaluation only.** It's under the Qwen
  Research License. It's built in so a job can still name it, such as to remake an old
  asset, but nothing picks it for you. Every job on it says
  `warning: qwen-image-2.1 is non-commercial…`, in `plan`, while it runs, and as
  `warning` in `bromigos art make --json`. What it makes isn't fine for anything sold, or
  shipped in a commercial product, without Qwen's commercial licence.
- **Sound effects are conditional.** Stable Audio Open 1.0 is under the Stability AI
  Community License: free for commercial use while the business makes under $1M a year,
  an enterprise licence above that. Every sound job logs it. The lab's survey found one
  open sound-effects model under Apache-2.0 (MOSS-SoundEffect v2.0), but no ComfyUI runs
  it yet, so it isn't a workflow here.

- **Look at the whole chain.** A model is only as clean as what it runs on. Pixal3D's
  weights are MIT, but it needs Meta's DINOv3 encoder, so its effective tier is
  conditional. `bromigos lab models pick mesh` says so, with the reason
  ([lab-models.md](lab-models.md#licence-lineage)).
- **Before art ships, run `bromigos lab models check`** in the checkout. It reads every
  provenance log and fails when something not clean made an asset that
  [ASSETS.md](ASSETS.md) has no decision for.

If an older `create.toml` of yours still says `comfyui = "qwen-image-2.1"`, change it to
the workflows above, or delete the line to use the defaults. Check
[ASSETS.md](ASSETS.md) before a file made on a ComfyUI ships in a package.

## Video loops on a ComfyUI

`video.loop` runs on a ComfyUI like the other capabilities. The default lists both Wan 2.2
workflows, so a loop goes to the first ComfyUI in your targets that has one of them. It
goes to nolgia only when the cloud is in your order, or when you ask with
`--provider nolgia`.

```bash
bromigos target probe video.loop     # each ComfyUI: whether it has Wan's files, and its VRAM
bromigos art make video.loop --input jelly.png --prompt "…how it moves…" \
    --duration 5 --alpha luma --out jelly.mp4
```

The second command also keeps the clip as made, as `jelly-raw.mp4`.

**A loop ends on its start frame,** so its last frame sits next to its first, and
`glow-loop.py` cuts at the wrap. How that works depends on the model:

- **Wan 2.2 I2V-A14B** takes an end frame natively.
- **Wan 2.2 TI2V-5B** has no end-frame input, so bromigOS gives it one through its latent.
  The end image is held for 5 frames and encoded. Its second latent frame, a whole
  4-frame chunk, replaces the clip's last latent frame. A noise mask keeps it and the first
  frame clean. The motion comes back to the start. The frames that chunk decodes to are
  dropped, because they come out washed grey. In testing, a jellyfish's last kept frame
  differed from its first by less than one frame's motion.
- **`extra.loop_mode = "crossfade"`** is the default for a model that can't end on a
  frame. It makes `seam` extra frames (half a second by default) and crossfades the
  clip's tail into its head. It suits a clip that drifts little. A free-swimming
  jellyfish over 5 seconds wanders too far for a crossfade to hide.

**Describe the motion in the prompt.** Wan 2.2's 5B model moves less than seedance, and
needs the motion spelled out. Prompts that make good seedance loops, such as "it stays
centred in the same position and size", make it nearly freeze once the end frame is
pinned. A jellyfish moved 0.31 between frames with such a prompt. With a prompt
describing the stroke, it moved 4.9: "its bell contracts strongly, squeezing inward, then
relaxes and opens wide again, about one pulse a second; its ribbon arms ripple and
trail". It also follows a light cue, such as "its glow brightens with each pulse", less
than seedance does.

**In a world's `art.toml`**, a ComfyUI loop is a `video` asset with a `homelab:` model,
followed by the same `command` step as a nolgia clip:

```toml
[[assets]]
id = "jellyfish-raw-wan"
kind = "video"
model = "homelab:wan2.2-ti2v-5b"
start = "@jellyfish"
loop = true
duration = 5
resolution = "720p"              # 5B's tiers: 720p (its default) and 480p
extra = { fps = 24 }             # optional: fps, seed, steps, cfg, negative, loop_mode, seam
prompt = '''A deep-sea jellyfish swimming in place against a pure black background. Its bell
contracts strongly, then relaxes and opens wide again…'''
out = "art/clips/jellyfish-raw-wan.mp4"

[[assets]]
id = "jellyfish-loop-wan"
kind = "command"
run = ["python3", "../../theme/tools/glow-loop.py", "{in}", "{out}", "--width", "540"]
inputs = ["@jellyfish-raw-wan"]
outs = ["live/loops/jellyfish.mp4"]
```

Without an `aspect`, the clip keeps the still's shape, at the tier's pixel count on the
model's grid. For TI2V-5B, that's 768×1152 for a 2:3 still and 1280×704 for 16:9.

The 5B model makes 24 frames a second, and the A14B makes 16. The A14B's default tier is
480p.
The frames a clip needs must stay under the workflow's `max_frames`, 193 and 121. So a
loop can be up to about 7 seconds on either.

**A video workflow is data,** so the lab's model catalog ([lab-models.md](lab-models.md))
can add or rank models without code. Its `_meta` has:

| Key | What it is |
|---|---|
| `fill` | `"video"` |
| `catalog` | The catalog's id, such as `wan2.2-ti2v-5b/fp16` |
| `vram_gib`, `seconds` | Its measured peak, and a typical job's time |
| `features` | `i2v`, `t2v` or `flf2v` |
| `requires`, `nodes` | The model files and node classes it needs |
| `video` | `fps`, `frame_step`, `max_frames`, `grid`, `sizes`, `resolution` and `end_frame` |
| `bind` | Where each value goes, as `[node, input]` |

`bromigos target probe` and `bromigos art make` skip a ComfyUI that lacks a required file
or node. In `video`, a clip has `1 + frame_step × k` frames, `sizes` gives each tier's
pixel count, and `end_frame` is `native`, `latent` or `none`. `bind` covers `image`,
`prompt`, `negative`, `seed`, `steps`, `cfg`, `width`, `height`, `length`, `fps`,
`prefix` and `end_input`. For a latent end frame it also names `vae`, `latent` with
`latent_input`, and `frames` with `frames_input`.

## Split a plate into layers

A world's plate is one painting. The live layer needs it as layers back to front, so the
pointer's parallax can move them, and so the creatures can walk between them. The lab
splits it, with Apache-2.0 models only, in three steps. Each step is an asset in the
world's `art.toml`, run by `theme/tools/plate.py` between the lab's jobs. Rime's recipes
are the example.

1. **A mask for each layer in front.** Use whichever tells that thing apart best:
   - **Lucida** for a thing that stands out, such as a hut with its dish and mast. Cut a
     box of the plate with `plate.py box`, cut it out, and place its alpha with
     `plate.py place`. `plate.py binarize --fill` makes it solid, a dark door included.
   - **Qwen-Image-Edit-2511 as a segmenter** for the land against the sky: "paint the sky
     black and the ground white". Run it on the plate with the nearer things already
     painted out. `plate.py binarize` removes the line art it draws, and `plate.py floor`
     fills each column from the skyline down, because the ground doesn't float.
   - **Colour** where neither model tells two things apart, such as clear blue ice on
     snow (`plate.py ice`).
2. **What each layer hides, painted in.** `plate.py hole` turns a mask into an edit mask
   for a box, grown a little. Qwen-Image-Edit-2511 paints only inside that hole, and
   `plate.py paste` lays it back. Nothing outside the hole changes, so the plates differ
   only where a layer was.
3. **The layers.** `plate.py layer` cuts each layer from the right plate with its mask. A
   sky with an aurora is split by light (`plate.py skyfrom`). Outside the land's mask it
   finds the bare sky's colour row by row, and the aurora is the light above that, on a
   layer of its own.

Two things don't work. Painting out "the nearest thing" with whole-box masks repaints each
box in its own light, and the seams end up in the layers. Asking the edit model for a mask
of ice on snow paints both white.

`plate.py` also builds the plate from a board (`box`, `mask`, `paste` around the lab's
masked edits) and sizes actors (`sprite`, `shadow`, `glow`). Its help lists every verb.

## Up to date, stale or missing

Each asset has a *spec*: the SHA-256 of its recipe, written as canonical JSON. The recipe
is its kind, version, model, prompt text, inputs, mask, end frame, every request option
and `extra`. An input asset counts by its own spec, and a file by its path. The `id`, the
`note` and the output paths aren't part of it, so renaming an output doesn't make it
stale. `status` compares each spec with the log:

| State | Meaning | What `run` does |
|---|---|---|
| `done` | Made with this spec, the outputs are here, and the file inputs haven't changed | Skips it |
| `missing` | Made with this spec, but an output isn't on this machine | Makes it only if something it feeds is made |
| `stale` | The spec changed, a file input changed, or an input asset was made again | Makes it |
| `pending` | Sent with this spec and not finished, for example after a timeout | Waits for that job, with no new charge |
| `new` | Never made | Makes it |

If you name assets, `run` makes them unless they're `done`, and `--force` makes them
anyway. It also makes any input asset that isn't `done`. A change to an asset makes
everything that reads it stale too, because their specs include its spec.

## Credits

`plan` prices each asset from the model's entry in nolgia's live catalog. That's what
`nolgia models get` shows.

- **Per image:** the `quality` tier's credits, or the model's, plus the
  `render_quality`'s `credits_added`, times `images`.
- **Per clip:** `ceil(rate × duration / baseline_seconds)`, where the rate is the
  `resolution` tier's, less its `audio_surcharge` when `audio = false`.
- **Per generation:** a flat price.
- **Input images:** where the model charges for them, add
  `max(0, input images − free_input_images) × input_image_credits` once per request.

`plan` also refuses what the catalog says the model can't do. That includes an aspect it
doesn't offer, a mask on a model without inpainting, a loop on a model without end
frames, a duration out of range, and too many references. So a run never pays for a
request the server would refuse.

Before each job, `run` asks nolgia for a quote of the exact request. Quotes are free. It
sends the quote's confirmation token with the job, so the charge is the quote. If the
quote differs from the plan, it says so.

`--max-credits N` refuses to start when the plan costs more than N, with exit status 3.
It also stops before any job that would take the run over N. There's no cap otherwise.

## The log

`themes/<world>/art.log.jsonl` gets one JSON object per line, appended:

```json
{"schema":1,"t":"2026-10-08T02:49:49-07:00","world":"mire","asset":"boot","version":1,"kind":"image","spec":"sha256:b61a…","status":"succeeded","model":"gpt-image-2.5-flare","prompt_sha256":"5c17…","credits":8,"planned":8,"job":"c58b87c1-…","outputs":["art/actors/boot.png"],"inputs":{"art/refs/mire-left-crop.png":"da16…"},"seconds":33,"error":null,"by":"bromigos art run"}
```

- **`status`** is `submitted` first. It's written before the wait, so an interrupted run
  leaves a record, and the next run waits for the job. Then it's `succeeded`, `failed` or
  `timeout`. An asset recorded by hand with `bromigos art mark` is `marked`.
- **`credits`** is what the job was charged: the quote it was sent with. It's 0 for a
  failed job that nolgia refunded, and `null` when unknown. Spending counts each `job`
  once, at its latest record.
- **`inputs`** holds the SHA-256 of each file input when the job ran.
- ComfyUI jobs also record `backend` and `license`. A still, an edit or a video also records
  its `seed`: the one the job ran with (from the recipe's spec, or a video's `extra.seed`), so
  the picture can be made again exactly.

The log never holds a URL, because signed URLs carry credentials. Errors are scrubbed of
them too. It never holds a token or the prompt. It holds only the prompt's hash, since the
prompt is in `art.toml`.

Each finished job is also appended to `~/.local/state/bromigos/nolgia-spend.jsonl`, the
desktop's record of nolgia spending.

## Credentials

Each user makes art with their own nolgia account. `bromigos art` looks for credentials in
this order:

1. **`NOLGIA_API_KEY`**, else **`NOLGIA_TOKEN`**: a personal access token (`nol_…`), from
   nolgia's API tokens page.
2. **The token file `bromigos setup` writes** for an unattended setup:
   `~/.local/share/bromigos/nolgia-token`, readable only by you.
3. **The nolgia CLI's login** (`nolgia auth login`). `nolgia auth status` renews it when
   it has expired, and `nolgia auth token` hands it over on a pipe. The CLI is
   `$NOLGIA_BIN`, else `nolgia` on `PATH`, else `~/.cargo/bin/nolgia`.

The token goes to the SDK only. It's never printed, logged or put on a command line.
`NOLGIA_BASE_URL`, or the CLI's `NOLGIA_API_URL`, points at another API, such as staging.
`status` and `mark` never need credentials, and nor does a plan with nothing to make.

## Recording art made elsewhere

```bash
bromigos art mark <world> <asset> [--job ID] [--credits N] [--at TIME] [--seconds S] [--by TEXT]
```

This records an asset whose outputs exist as made with its current recipe. Use it for art
made by hand or by an older script. `--at` takes an RFC 3339 time and defaults to now.
Mire and Tidewell were seeded this way from the first art pass's script log, with
`--by "gen.sh (bromigos-worlds)"`. The credits there are what that script recorded.

## Later: models and scenes

Making a world's 3D models and scenes is done with our own tools outside this repository
today. They may come here as `bromigos art model` and `bromigos art scene`. If they do, they
fit beside the commands on this page: their jobs route through create.toml's providers, run
on a ComfyUI such as the [Creation studio](lab.md#the-creation-studio), and are logged with
their licences. Nothing of them is built here yet.
