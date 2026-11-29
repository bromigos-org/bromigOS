"""`bromigos business provision tickets`: what a business's trackers need in its lab (docs/business.md,
"Provision tickets"). Pure, except write_block(), which edits one file of a lab checkout.

    plane_values(doc)               {"ghostsBot": {...}}: the lab's Plane chart values for the business
    render(doc, site)               {"files": {path: text}, "blocks": {path: (key, text)}, "notes": [...]}
    replace_block(text, key, block) a values file with one top-level key's block replaced (or added)

A business that tracks its work in Plane, in its own lab, needs three things there: the
workspace and its projects, the label that hands an item to a ghost (`ghost-ready`) and a
`repo:<name>` label per repository in each project, and a bot member, `ghosts`, whose API token
the account broker holds, so the fleet's comments show as the bot and not as a founder. The
lab's Plane chart does all three from one values block, `ghostsBot` (a Job after every sync,
from the token in the lab's secret store); this renders that block from the manifest's
`tickets.plane`. Nothing is applied to a cluster: the block goes into the lab's GitOps
repository, as files or a pull request, and the lab's own GitOps applies it.

Linear is the company's own service, outside the lab: nothing to provision there. The broker
needs only its key (`tickets.linear.token`) and a way out to Linear.
"""
import re
import textwrap

from . import yamltext

__all__ = ["plane_values", "render", "replace_block", "BLOCK_KEY"]

BLOCK_KEY = "ghostsBot"
# The first line of the block's comments: how a later run finds its own block's header.
MARK = "Provisioned by `bromigos business provision tickets`: change the business manifest, not this block."


def plane_values(doc):
    """The `ghostsBot` block of the lab's Plane chart for a manifest with tickets.plane, or None."""
    plane = (doc.get("tickets") or {}).get("plane")
    if not plane:
        return None
    prov = plane["provision"]
    return {BLOCK_KEY: {
        "enabled": True,
        "workspace": plane["workspace"],
        "username": prov["bot"],
        "displayName": prov["bot"],
        "projects": list(plane["projects"]),
        "readyLabel": plane["ready_label"],
        "repoLabels": list(prov["repo_labels"]),
    }}


def _header(doc):
    return [MARK] + textwrap.wrap(f"{doc['name']}'s tracker in this lab's Plane (schema bromigos.business/v1, "
                                  "tickets.plane): the bot member the fleet comments as, its projects and their labels.", 88)


def render(doc, site):
    """What provisioning a manifest's trackers writes to the lab repository, and what it can't."""
    notes = []
    tickets = doc.get("tickets") or {}
    files, blocks = {}, {}
    values = plane_values(doc)
    if values is not None:
        flow = lambda path: len(path) == 2 and path[1] in ("projects", "repoLabels")   # noqa: E731
        text = yamltext.dump(values, header=_header(doc), flow=flow)
        blocks[site.plane_values] = (BLOCK_KEY, text)
        files[f"helm/plane/{BLOCK_KEY}-{doc['id']}.yaml"] = text
        plane = tickets["plane"]
        notes.append(f"Plane: the workspace {plane['workspace']} and its projects ({', '.join(plane['projects'])}) are made in "
                     "Plane by a person first (the first sign-in); the chart then adds the bot, its memberships and the labels")
        notes.append(f"Plane: the bot's token goes in the lab's secret store where the Plane chart reads it, and the broker "
                     f"reads its copy at {plane['token']} (its entry: `bromigos business render --target lab`)")
    if "linear" in tickets:
        notes.append(f"Linear: hosted by Linear, nothing to provision in the lab; the broker reads the key at "
                     f"{tickets['linear']['token']} and needs a way out to api.linear.app (the control repository's "
                     "docs/linear.md, \"Running it\")")
    if not tickets:
        notes.append("the manifest has no tickets: nothing to provision")
    return {"files": files, "blocks": blocks, "notes": notes}


_TOP = re.compile(r"^\S")


def replace_block(text, key, block):
    """`text` (a YAML values file) with its top-level `key:` block replaced by `block` (the
    rendered block, comments on top included), or `block` added at the end when there is none.
    Everything else is left byte for byte: other keys, their comments, the file's own comments
    above `key`. Only a block at the left margin is recognised."""
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if re.match(rf"^{re.escape(key)}:(\s|$)", line)), None)
    body = [line for line in block.splitlines(keepends=True)]
    if start is None:
        sep = "" if not text or text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
        return text + sep + "".join(body)
    # Our own header from an earlier run sits right above the key: it is replaced with the
    # block's. Anyone else's comments there stay, and the block goes in without a header.
    first = start
    while first > 0 and lines[first - 1].startswith("#"):
        first -= 1
    mark = next((i for i in range(first, start) if lines[i].rstrip("\n") == f"# {MARK}"), None)
    first = start if mark is None else mark
    if mark is None:
        body = [line for line in body if not line.startswith("#")]
    end = start + 1
    while end < len(lines) and not _TOP.match(lines[end]):
        end += 1
    # Blank lines at the end of the block belong between it and the next key.
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return "".join(lines[:first] + body + lines[end:])
