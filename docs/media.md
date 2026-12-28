# Media: keeping the pictures in step

Every picture, clip and diagram in the README, `docs/` and the manual is listed in
[`media.toml`](../media.toml) at the top of the repository. Each entry says what makes the
picture, which source files it shows, and whether it may be shown. A small tool,
`tools/media/media.py`, reads that list. It tells you which pictures no longer match their
sources, and it makes them again, headlessly, from the same made-up data the tests use.

[ASSETS.md](ASSETS.md) still says what may ship and how each piece of art was made.
`media.toml` is the working list behind it: the command that draws each picture.

## Check what is out of date

```sh
tools/media/media.py status
```

Each picture gets one of these states:

| State | Meaning |
|---|---|
| fresh | None of its sources changed since it was made |
| stale | A source changed after it was made. The line names the files |
| missing | The picture isn't in the repository |
| unverified | The picture changed outside `media run`, so nobody knows what it shows |
| unlocked | It was never made by `media run` or locked |

`(by hand)` after a name means there is no command for it. A person makes it: a capture
from a virtual machine, a crop with callouts, or generated art.

`media check` also runs in CI (the `media` workflow). It fails when the list is wrong: an
image in `docs/images/` or `manual/src/images/` that no entry makes, an
entry with no sources, or a source path that matches nothing. It only reports stale
pictures, as a summary on the run. The lab's weekly media keeper turns them into re-shoot
tickets.

The same workflow runs `tools/media/test_manifest_status.py`. It checks that every entry in
`media.toml` has its line in `media.lock.json`, and that `status` gives each picture the state
its recorded digests say it has. The test works those states out a second way, on its own.

## Make pictures again

```sh
tools/media/media.py run --only settings-idle,theme-switcher
tools/media/media.py run --stale          # everything stale or missing that has a command
```

`run` groups the pictures by job and runs each job once, in a fresh folder. A job is one
of the repository's own headless renderers or tests, for example
`tools/screenshots/render.py` or `bromigos settings --render`. Nothing opens a window on
your desktop, captures your screen or plays sound. Jobs run under `nice -n 19 ionice -c3`.
A job marked `heavy` waits for the lock named in `MEDIA_HEAVY_LOCK`, when that is set, so
only one heavy job runs at a time.

After a job, `run` copies the file it names (`pick`) to each place the picture is shown,
resizes it as the entry says (`post`), and reads every public picture back with tesseract
(`tools/media/privacy_check.py`). A picture that shows a private word is refused, and
nothing is recorded. Then `run` writes `media.lock.json`.

Look at every picture before you commit it. The repository is public.

## How "stale" is decided

`media.lock.json` holds, for each picture, a digest of its sources at the time it was
made. The digest lists every file matching the entry's `sources`, with its git blob id,
sorted by path, and hashes the list with SHA-256. `status` computes the same digest now.
If the two differ, the picture is stale. This needs no git history, so it works in a
shallow clone, and the lab's keeper computes the same digest from GitHub's file tree.

`tools/media/media.py lock --from-history` writes the lock as of the commit that last
changed each picture. It was used once, to start the list.

## An entry

```toml
[[assets]]
id = "settings-idle"
out = ["docs/images/settings-idle.webp", "manual/src/images/settings-idle.webp"]
shows = "Settings › Idle & lock in the Wick, fixture data"
shown_in = ["docs/idle.md", "manual/src/idle.md"]
how = "render"            # render, test, vm, site, copy, diagram, clip, hand, generated
job = "settings"          # a [jobs.NAME] table: the command
make = "idle"             # what the job is asked for ({ids}); the id by default
pick = "idle.png"         # the file the job writes, in its folder ({out})
post = ["quality 86"]     # crop X Y W H, width W, max W, quality Q, lossless
sources = ["desktop/settings/bromigos_settings/", "desktop/lib/bromigos_ghostui.py"]
```

Optional keys: `licence` and `model` (generated art names its model and the model's
licence), `public` and `store`, `upstream` (a source in another repository, as
`repo:path`), `motion` and `note`.

A job:

```toml
[jobs.settings]
run = "for p in ${MEDIA_IDS//,/ }; do desktop/settings/bromigos-settings --render {out}/$p.png --page $p; done"
needs = ["weston"]
```

`{out}` is the job's folder, `{ids}` the requested names, comma separated, and `{root}`
the repository. The same values are in the environment as `MEDIA_OUT` and `MEDIA_IDS`.

`heavy = true` makes the job wait for `MEDIA_HEAVY_LOCK`. `shell = true` says the job runs
in a ghost's shell: it needs only Python, ffmpeg, Textual or headless Chrome, no compositor
and no GPU. The lab's weekly media doctor hands a stale picture whose job says so to a ghost,
which runs `media run --only ID` and opens the pull request. Other stale pictures become a
ticket for a person.

## Adding a picture

1. Make it with a command, not by hand, if you can. Put the command in a job.
2. Add an entry with its sources: the files whose change would change the picture.
3. Run `tools/media/media.py run --only ID`, look at the result, and commit the picture
   and `media.lock.json` together.
4. Give it a row in [ASSETS.md](ASSETS.md).
