#!/usr/bin/env python3
"""Ask for a version tag on our own git server (tools/release/tag.sh; docs/release.md, "Tags on our own git server").

    RELEASE_TAG_BROKER=https://... ask_tag.py OWNER/NAME TAG COMMIT

This job's identity token goes to the service that makes tags for release workflows, a new one for each ask, because
each counts once. The service answers `made`, or `there` when the tag was on that commit already, so an ask whose
answer was lost is asked again. What it refuses is final. No token is printed. Standard library only.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

WAITS = (0, 5, 15, 30, 60, 60)      # the service restarts in a minute or two
TIMEOUT = 90                        # one ask is up to five calls to the git server
WHY = {
    "another_commit": "the tag is there already, on another commit, and a tag is never moved",
    "not_on_main": "that commit is not on main",
    "not_allowed": "the git server's own rule for version tags said no",
    "not_at_home": "that repository doesn't live on our git server",
    "off": "tags are not switched on for this git server",
}


class NoTag(Exception):
    """There is none, and asking again changes nothing."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None                 # the token goes nowhere else


_open = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({})).open


def call(request) -> tuple:
    """(status, JSON object or {}); (0, {}) when nobody answered."""
    try:
        with _open(request, timeout=TIMEOUT) as answer:
            status, raw = answer.status, answer.read(65536)
    except urllib.error.HTTPError as error:
        with error:
            status, raw = error.code, error.read(65536)
    except OSError:
        return 0, {}
    try:
        found = json.loads(raw)
    except ValueError:
        found = {}
    return status, found if isinstance(found, dict) else {}


def address(name: str, missing: str) -> str:
    value = os.environ.get(name, "").strip().rstrip("/")
    if not value.startswith("https://"):
        raise NoTag(f"{name} is not an https address" if value else missing)
    return value


def identity(audience: str) -> str:
    """This job's identity token made out to `audience`; "" when the runner gave none."""
    url = address("ACTIONS_ID_TOKEN_REQUEST_URL", "this job has no identity token: it needs `permissions: id-token: write`")
    status, found = call(urllib.request.Request(
        f"{url}{'&' if '?' in url else '?'}audience={urllib.parse.quote(audience, safe='')}",
        headers={"Authorization": f"Bearer {os.environ.get('ACTIONS_ID_TOKEN_REQUEST_TOKEN', '')}"}))
    token = found.get("value")
    if status != 200 or not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_=-]+(?:\.[A-Za-z0-9_=-]+){2}", token):
        return ""
    print(f"::add-mask::{token}", flush=True)
    return token


def ask(repository: str, tag: str, commit: str) -> str:
    """"made" or "there"; NoTag when there is none."""
    broker, last = address("RELEASE_TAG_BROKER", "RELEASE_TAG_BROKER is not set"), ""
    wanted = {"repository": repository, "tag": tag, "commit": commit}
    for wait in WAITS:
        time.sleep(wait)
        token = identity(broker)
        if not token:
            last = "the runner gave this job no identity token"
            continue
        status, found = call(urllib.request.Request(
            f"{broker}/v1/forge/tag", method="POST", data=json.dumps({"schema": 1, **wanted}).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}))
        if status == 200:
            if {key: found.get(key) for key in wanted} != wanted or found.get("did") not in ("made", "there"):
                raise NoTag("the answer doesn't name this tag")
            return found["did"]
        if status == 409:
            raise NoTag(WHY.get(str(found.get("reason")), "refused"))
        if status in (400, 401, 403, 404):
            raise NoTag(f"this run may not ask for it (HTTP {status}): it has to be main's release workflow, started by the account that starts releases")
        last = f"no usable answer (HTTP {status})" if status else "nobody answered"
    raise NoTag(f"{last}, {len(WAITS)} times. Running the release again goes on from here")


def main(argv: list) -> int:
    repository, tag, commit = argv
    try:
        did = ask(repository, tag, commit)
    except NoTag as error:
        print(f"::error::{repository}: no tag {tag} on {commit[:7]}: {error}")
        return 1
    print(f"release: {repository}: {tag} is on {commit[:7]}" + (" already" if did == "there" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
