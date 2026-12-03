# The company asset library

`bromigos assets` keeps a company's art and files in one bucket on your lab's object
storage, with an index your ghosts and VECTOR can search. Logos, emblems, mascot art,
holograms, store listings, screenshots and renders stop being scattered across folders
nobody indexes.

This is different from [ASSETS.md](ASSETS.md), which covers the art bromigOS itself ships.

## What it does

You name **sources**: folders on this computer, each belonging to one company, such as
`~/Pictures/<company>`, a website's `public/` folder or an app's `assets/`. Then:

- `bromigos assets index` reads the sources and says what they hold: files, size and
  kinds. It sends nothing. `--json` prints the index lines instead.
- `bromigos assets sync` sends what the bucket lacks: a new file, or one whose content
  changed. Then it writes each company's index. `--check` says what it would send and
  sends nothing.

In the bucket:

```text
<bucket>/<company>/<source>/<path>     each file, as it was found
<bucket>/<company>/index.jsonl         one line per file
```

Each index line has these fields:

| Field | What it says |
|---|---|
| `key` | where the file is in the bucket |
| `path` | its path inside its source folder |
| `kind` | image, vector, video, audio, model, font, document, data, code or other |
| `size`, `sha256` | its size in bytes and its content's hash |
| `width`, `height` | the picture's size, read from the file's own header (PNG, JPEG, GIF, WebP, SVG); empty for other kinds |
| `company`, `source` | whose it is and which folder it came from |
| `tags` | the company, the source, and each folder it sits in with that folder's words: `brodec-store-assets-v2` gives `brodec-store-assets-v2`, `brodec`, `store` and `assets` |
| `public` | whether it may be shown in public (the source's setting) |
| `present` | false once the file is gone from its folder |
| `modified`, `synced` | when the file last changed, and when it was last sent |

## Nothing is deleted

The sync never deletes. A file that's gone from its folder keeps its object, and its
index line is marked `"present": false`. The sync's key can't delete either: its storage
policy allows put, get and list only. The bucket should keep versions, so an overwrite
leaves the earlier copy.

Some files are never sent, whatever folder they're in:

- hidden files and folders, `__pycache__`, `node_modules` and `.venv`;
- symbolic links;
- anything named like a key: `.env`, `*.pem`, `*.key`, or a name containing `secret`,
  `token` or `credential`.

Customers' material doesn't belong in the library.

## Settings

`~/.config/bromigos/assets.toml`, or another file with `--config`:

```toml
endpoint = "https://s3.lab.example"     # your lab's object storage (S3 API)
bucket = "bromigos-assets"
vault_addr = "https://vault.lab.example"
vault_path = "lab/assets/sync"          # s3_access_key, s3_secret_key (KV v2 under secret/)

[[source]]
company = "example-co"
name = "pictures"
path = "~/Pictures/example-co"

[[source]]
company = "example-co"
name = "website"
path = "~/src/example-co-site/public"
public = true      # may be shown in public
tracked = true     # a git checkout: only the files git tracks
```

Company and source names use lower-case letters, digits and dashes.

## The key

The sync reads its storage key from Vault, at `vault_path`, inside its own process. It
never prints the key and never writes it to a file. The Vault token comes from
`VAULT_TOKEN`, else `~/.vault-token`.

Your lab's owner makes the bucket, its sync user and that Vault entry. In the Bromigos
lab, the homelab repository does this.

## A company's icon

`bromigos assets icon COMPANY PATH` sets the company's icon from its library: `PATH` is the file's path under the company,
like `pictures/logo/mark-512.png` (as `bromigos assets index --json` lists it). It must be a PNG, WebP or JPEG of at most
256 KiB whose bytes match its type. An SVG or a larger file is refused before anything is sent. The file is read with the
library's key and sent to the company's session store (`POST /v1/t/{company}/icon`) with your own sign-in, which must be an
owner's with `ghosts:answer` (`bromigos login` asks for it). `bromigos assets icon COMPANY --letters` takes it off, and screens
draw the company's letter again. The desktop's company settings ("Change icon", "Use letters") do the same for anyone who
isn't at a terminal. VECTOR can make the first fill itself from the same library through the account broker.



| Status | Meaning |
|---|---|
| 0 | done |
| 1 | a failure, explained in plain words |
| 2 | a bad option |
