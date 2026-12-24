"""`bromigos lab testflight-key`: try an App Store Connect API key, and put it where a
repository's TestFlight workflow reads it: three GitHub Actions secrets of that repository.

You make the key (App Store Connect > Users and Access > Integrations > App Store Connect API >
Team Keys, role Admin) and download its file, AuthKey_KEYID.p8, which Apple gives only once.
In order:

  1. the file: an unencrypted EC P-256 private key, the kind Apple gives; the key's ID is in its name;
  2. the issuer ID, asked for here (it's above the list of team keys);
  3. App Store Connect, asked with the key: whether it takes it, and whether the app's record
     is there. A wrong key or a missing app stops this before anything changes;
  4. with --apply: the three secrets, by the GitHub CLI with your own login, each on its
     standard input. A secret that is there already gets the new value.

    bromigos lab testflight-key FILE --repo OWNER/NAME --app BUNDLE_ID [--key-id ID] [--apply]

  --repo OWNER/NAME   the repository whose workflow uploads the app
  --app BUNDLE_ID     the app's bundle ID (org.example.app)
  --key-id ID         the key's ID, when the file has another name
  --apply             put the three secrets there (else only the checks, changing nothing)

It sets APP_STORE_CONNECT_KEY_ID, APP_STORE_CONNECT_ISSUER_ID and
APP_STORE_CONNECT_API_KEY_BASE64, shows none of them, and starts no workflow. The issuer ID can
also come from $APP_STORE_CONNECT_ISSUER_ID. The key's role can't be read from outside: that
it is Admin shows at the first upload.

Exit status: 0 done (or, without --apply, ready), 1 Apple or GitHub refused, 2 a bad option or a
file that is no such key, 3 something it needs is missing (openssl, gh, its login, a terminal).
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from . import labvault

API = "https://api.appstoreconnect.apple.com/v1/apps"
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
APP = re.compile(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
KEY_ID = re.compile(r"[A-Z0-9]{10}")
ISSUER = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
USAGE = "bromigos lab testflight-key FILE --repo OWNER/NAME --app BUNDLE_ID [--key-id ID] [--apply]"
OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop


def say(words):
    print(f"bromigos lab testflight-key: {words}")


class World:
    """Everything outside this file, so that a test can stand in for it."""

    def run(self, args, data=b""):
        """(status, output, errors). `data` goes in on standard input, never on the command line."""
        done = subprocess.run(args, input=data, capture_output=True)
        return done.returncode, done.stdout, done.stderr.decode(errors="replace")

    def apps(self, bundle, token):
        """(HTTP status, the answer) of App Store Connect for the apps with this bundle ID; 0 when it can't be reached."""
        url = API + "?" + urllib.parse.urlencode({"filter[bundleId]": bundle, "fields[apps]": "name,bundleId"})
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "User-Agent": "bromigos"})
        try:
            with urllib.request.urlopen(req, timeout=30) as answer:
                return answer.status, json.loads(answer.read(1 << 20))
        except urllib.error.HTTPError as error:
            return error.code, {}
        except (OSError, ValueError):
            return 0, {}

    def ask(self, prompt):
        if not sys.stdin.isatty():
            raise Stop("this asks for the issuer ID: run it in a terminal, or set APP_STORE_CONNECT_ISSUER_ID")
        return input(prompt)

    def which(self, tool):
        return shutil.which(tool)


def raw(der):
    """An ECDSA P-256 signature as openssl writes it (DER) in the 64 bytes a token carries."""
    if len(der) < 8 or der[0] != 0x30 or der[1] != len(der) - 2:
        raise ValueError("not a signature")
    out, at = b"", 2
    for _ in range(2):
        size = der[at + 1]
        number = der[at + 2:at + 2 + size].lstrip(b"\0")
        if der[at] != 2 or len(number) > 32:
            raise ValueError("not a P-256 signature")
        out, at = out + number.rjust(32, b"\0"), at + 2 + size
    return out


def token(world, path, key_id, issuer, now):
    """A token App Store Connect takes for five minutes, signed with the key in the file."""
    def part(what):
        return base64.urlsafe_b64encode(what).rstrip(b"=")
    text = b".".join(part(json.dumps(p).encode()) for p in (
        {"alg": "ES256", "kid": key_id, "typ": "JWT"},
        {"iss": issuer, "iat": int(now), "exp": int(now) + 300, "aud": "appstoreconnect-v1"}))
    status, signature, _ = world.run(["openssl", "dgst", "-sha256", "-sign", path], text)
    try:
        if status:
            raise ValueError
        return (text + b"." + part(raw(signature))).decode()
    except (ValueError, IndexError):
        raise Stop("the file is no EC P-256 key, the kind App Store Connect gives", BAD) from None


def options(argv):
    opts, args = {"file": "", "repo": "", "app": "", "key-id": "", "apply": False}, list(argv)
    shapes = {"--repo": REPO, "--app": APP, "--key-id": KEY_ID}
    while args:
        a = args.pop(0)
        if a == "--apply":
            opts["apply"] = True
        elif a in shapes and args:
            opts[a[2:]] = args.pop(0)
            if not shapes[a].fullmatch(opts[a[2:]]):
                raise Stop(f"{a} isn't one: {USAGE}", BAD)
        elif not a.startswith("-") and not opts["file"]:
            opts["file"] = a
        else:
            raise Stop(f"unknown option {a[:40]}: {USAGE}", BAD)
    if not (opts["file"] and opts["repo"] and opts["app"]):
        raise Stop(f"it needs the key's file, --repo and --app: {USAGE}", BAD)
    return opts


def testflight_key(argv, world=None, environ=None, now=time.time):
    world, environ, opts = world or World(), os.environ if environ is None else environ, options(argv)
    for tool, what in (("openssl", "openssl"), ("gh", "the GitHub CLI (gh)")):
        if not world.which(tool):
            raise Stop(f"this needs {what} on this computer")
    path = os.path.abspath(os.path.expanduser(opts["file"]))
    named = re.fullmatch(r"AuthKey_([A-Z0-9]{10})\.p8", os.path.basename(path))
    key_id = opts["key-id"] or (named.group(1) if named else "")
    if not key_id:
        raise Stop("the file isn't named AuthKey_KEYID.p8, as Apple names it: give the key's ID with --key-id", BAD)
    try:
        with open(path, "rb") as handle:
            key = handle.read(1 << 14)
    except OSError as error:
        raise Stop(f"the key's file can't be read ({error.strerror})", BAD) from None
    if not key.startswith(b"-----BEGIN PRIVATE KEY-----"):      # openssl would ask for an encrypted one's password
        raise Stop("the file is no private key as App Store Connect gives it (AuthKey_KEYID.p8)", BAD)
    issuer = (environ.get("APP_STORE_CONNECT_ISSUER_ID") or world.ask("The issuer ID (above the list of team keys): ")).strip().lower()
    if not ISSUER.fullmatch(issuer):
        raise Stop("that is no issuer ID (8-4-4-4-12 letters and digits): nothing was changed", BAD)

    status, answer = world.apps(opts["app"], token(world, path, key_id, issuer, now()))
    if status == 401:
        raise Stop("App Store Connect doesn't take this key: the issuer ID, the key's ID and the file must belong together, "
                   "it must be a team key, and not revoked. Nothing was changed", FAILED)
    if status != 200:
        raise Stop(f"App Store Connect gave no answer to go by ({f'HTTP {status}' if status else 'not reached'}): nothing was changed", FAILED)
    # The filter also finds longer bundle IDs that begin the same way.
    if not any((app.get("attributes") or {}).get("bundleId") == opts["app"] for app in answer.get("data") or []):
        raise Stop(f"App Store Connect takes the key, but shows it no app {opts['app']}: make the app's record first "
                   "(Apps > + > New App). Nothing was changed", FAILED)
    say(f"App Store Connect takes the key, and the app {opts['app']} is there")

    secrets = {"APP_STORE_CONNECT_KEY_ID": key_id.encode(), "APP_STORE_CONNECT_ISSUER_ID": issuer.encode(),
               "APP_STORE_CONNECT_API_KEY_BASE64": base64.b64encode(key)}
    status, listed, said = world.run(["gh", "secret", "list", "--repo", opts["repo"], "--json", "name", "--jq", ".[].name"])
    if status:
        raise Stop(f"your GitHub login can't see the secrets of {opts['repo']} (gh auth login; it needs admin rights there): "
                   f"{said.strip()[:200]}. Nothing was changed")
    there = [name for name in secrets if name in listed.decode(errors="replace").split()]
    say(f"{'puts' if opts['apply'] else 'would put'} three secrets into {opts['repo']}: {', '.join(secrets)}"
        + (f"; there already, and replaced: {', '.join(there)}" if there else ""))
    if not opts["apply"]:
        say("ready: run it again with --apply")
        return OK
    done = []
    for name, value in secrets.items():
        status, _, said = world.run(["gh", "secret", "set", name, "--repo", opts["repo"]], value)
        if status:
            raise Stop(f"GitHub refused {name}: {said.strip()[:200]}. Set before it: {', '.join(done) or 'none'}. Run this again", FAILED)
        done.append(name)
    say("done. Keep the file somewhere safe or delete it: Apple doesn't give it again, but you can always make a new key")
    return OK


def main(argv):
    if "-h" in argv or "--help" in argv or argv[:1] == ["help"]:
        print(__doc__.strip())
        return OK
    try:
        return testflight_key(argv)
    except Stop as stop:
        print(f"bromigos lab testflight-key: {stop.words}", file=sys.stderr)
        return stop.code
