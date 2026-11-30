#!/usr/bin/env python3
"""Every world's art is made on the lab (docs/worlds.md, "Lab only").

For every theme folder under themes/ that is a world (it has live/world.toml) or has
recipes (art.toml):

- it has an art.toml, and that file says `lab_only = true`;
- no asset in it names a cloud model: a remote asset's model is `homelab:<workflow>`, or
  its provider is `comfyui:<name>`, or it names neither (create.toml decides, and
  `bromigos art` skips nolgia for a lab-only world);
- its art.log.jsonl records no job that ran on nolgia or cost credits.

Mire and Tidewell were made before the rule, partly on nolgia, and are the only
exceptions. Their recipes stay as the record of how they were made.

Exit 0 when every world keeps the rule, 1 with one line per problem otherwise.
"""
import json
import pathlib
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
BEFORE_THE_RULE = {"mire", "tidewell"}


def problems(theme):
    out = []
    art = theme / "art.toml"
    if not art.is_file():
        return [f"{theme.name}: a world with no art.toml (start one with `bromigos art init {theme.name}`)"]
    try:
        spec = tomllib.loads(art.read_text())
    except tomllib.TOMLDecodeError as e:
        return [f"{theme.name}/art.toml: {e}"]
    if spec.get("lab_only") is not True:
        out.append(f"{theme.name}/art.toml: lab_only = true is missing")
    defaults = spec.get("defaults") or {}
    for a in spec.get("assets") or []:
        if a.get("kind") == "command":
            continue
        model = a.get("model", defaults.get("model"))
        provider = a.get("provider", defaults.get("provider"))
        if provider is not None:
            if not str(provider).startswith("comfyui:"):
                out.append(f"{theme.name}/art.toml: asset {a.get('id')}: provider {provider!r} is not the lab")
        elif model is not None and not str(model).startswith("homelab:"):
            out.append(f"{theme.name}/art.toml: asset {a.get('id')}: model {model!r} is not a lab workflow")
    log = theme / "art.log.jsonl"
    if log.is_file():
        for n, line in enumerate(log.read_text().splitlines(), 1):
            if not line.strip():
                continue
            r = json.loads(line)
            backend = str(r.get("backend") or "")
            if r.get("status") == "marked":
                continue                      # recorded by hand; its asset's recipe is checked above
            if not backend.startswith("comfyui") and r.get("kind") != "command":
                out.append(f"{theme.name}/art.log.jsonl:{n}: {r.get('asset')} ran on {backend or 'nolgia'}")
            if (r.get("credits") or 0) > 0:
                out.append(f"{theme.name}/art.log.jsonl:{n}: {r.get('asset')} cost {r['credits']} credits")
    return out


def main(root=ROOT):
    bad = []
    for theme in sorted((root / "themes").iterdir()):
        if not theme.is_dir() or theme.name in BEFORE_THE_RULE:
            continue
        if (theme / "live" / "world.toml").is_file() or (theme / "art.toml").is_file():
            bad += problems(theme)
    for line in bad:
        print(line)
    if not bad:
        print("every world's art is made on the lab")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT))
