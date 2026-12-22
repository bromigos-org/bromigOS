"""`bromigos lab package-keys`: put the publish-credentials exchange on Cloudflare, or give it a
private forge's new signing keys.

The exchange (the bromigOS repository's tools/pkgs-oidc) is a small Worker that gives a
publishing job a key for the public package bucket that lasts hours, in return for the job's own
identity token. No stored key is left for a pull request to steal. It runs in your Cloudflare
account, so putting it there is yours. In order:

  1. the bromigOS repository: bromigos's own copy, fetched newest from GitHub each run;
  2. with a private Forgejo: its address and the public keys it signs its jobs' tokens with, read
     from the forge itself. The Worker can't reach a forge inside your network, so it carries
     these; when the forge gets a new key, run this again with --keys;
  3. what it would put there;
  4. with --apply: a key from R2 with the token and ID you gave, for 15 minutes and thrown away,
     so that a wrong one stops this before anything changes; then the Worker, by Cloudflare's own
     tool (wrangler, a fixed version, from npm into its cache), then the token it asks R2 with,
     then one request to it with no identity token, which it must refuse.

    bromigos lab package-keys [--forge URL | --no-forge] [--keys] [--apply] [--bromigos PATH]

  --forge URL       the private forge's address (else endpoints.forge in your overlay)
  --no-forge        GitHub's jobs only
  --keys            the Worker is there, with its token: put it there again, as the repository has
                    it now, with the forge's address and keys; its account, key ID and token stay
  --apply           do it (else say what it would do, changing nothing)
  --bromigos PATH   use this folder for the bromigOS repository, as it is

It asks for what it needs, and shows, saves and logs none of it (docs/public.md, "Switching it
on", says where each is made). Or set them:

  CLOUDFLARE_API_TOKEN      may edit Workers scripts: puts the Worker there, and isn't kept
  CLOUDFLARE_ACCOUNT_ID     the account's ID
  PKGS_PARENT_ACCESS_KEY_ID the Access Key ID of an R2 token for the package bucket alone
  PKGS_R2_API_TOKEN         may edit R2 storage: the Worker keeps it as its secret

Exit status: 0 done (or, without --apply, ready), 1 a step failed, 2 a bad option, 3 something it
needs is missing (npx, a terminal to ask in, the forge's answer).
"""
from __future__ import annotations

import base64
import binascii
import getpass
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request

from . import labidentity, labvault

WRANGLER = "wrangler@4.176.2"
FOLDER = os.path.join("tools", "pkgs-oidc")
FILES = ("worker.js", "wrangler.toml")
ADDRESS = re.compile(r"https://pkgs-oidc\.[a-z0-9-]+\.workers\.dev\b")
FORGE = re.compile(r"https://[A-Za-z0-9.-]+(:[0-9]+)?")
ID = re.compile(r"[0-9a-f]{32}")
GIVEN = ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "PKGS_PARENT_ACCESS_KEY_ID", "PKGS_R2_API_TOKEN")
SECRET = "CF_API_TOKEN"                                          # what the Worker calls its token
USAGE = "bromigos lab package-keys [--forge URL | --no-forge] [--keys] [--apply] [--bromigos PATH]"
OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop


def say(words):
    print(f"bromigos lab package-keys: {words}")


class World:
    """Everything outside this file, so that a test can stand in for it."""

    def get(self, url):
        """The JSON at an address in the lab, the lab's CA trusted."""
        ca = os.path.join(os.path.expanduser("~"), ".config/homelab/homelab-ca.crt")
        ctx = ssl.create_default_context()
        if os.path.isfile(ca):
            ctx.load_verify_locations(cafile=ca)
        with urllib.request.urlopen(url, timeout=15, context=ctx) as answer:
            return json.loads(answer.read(1 << 20))

    def refused(self, url):
        """The status of a request with no identity token."""
        req = urllib.request.Request(url, method="POST", data=b"{}", headers={"User-Agent": "bromigos"})
        try:
            with urllib.request.urlopen(req, timeout=15) as answer:
                return answer.status
        except urllib.error.HTTPError as error:
            return error.code
        except OSError:
            return 0

    def r2_gives(self, account, bucket, parent, token):
        """"" when R2 gives a key for the bucket with these, as the Worker asks it, else what it said. The key is dropped."""
        ask = {"bucket": bucket, "parentAccessKeyId": parent, "permission": "object-read-write", "ttlSeconds": 900}
        req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{account}/r2/temp-access-credentials", method="POST",
                                     data=json.dumps(ask).encode(), headers={"authorization": f"Bearer {token}", "content-type": "application/json", "User-Agent": "bromigos"})
        try:
            with urllib.request.urlopen(req, timeout=30) as answer:
                said = json.loads(answer.read(1 << 20))
            return "" if said.get("success") is True and said["result"]["accessKeyId"] else "no key in the answer"
        except urllib.error.HTTPError as error:
            return f"HTTP {error.code}"
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            return type(error).__name__

    def run(self, args, cwd, env, words=""):
        """(status, what it printed). `words` goes in on standard input, never on the command line."""
        done = subprocess.run(args, cwd=cwd, env=env, input=words, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    def ask(self, prompt, hidden):
        if not sys.stdin.isatty():
            raise Stop("this asks for keys: run it in a terminal, or set the variables `--help` names")
        return (getpass.getpass if hidden else input)(prompt).strip()

    def which(self, tool):
        return shutil.which(tool)


def _number(text):
    """The number a key's field holds (base64url), or 0 when it holds none."""
    try:
        return int.from_bytes(base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True), "big") if isinstance(text, str) else 0
    except (binascii.Error, ValueError):
        return 0


def signs(key):
    """Whether this is a public key the Worker can check a job's token with."""
    return (key.get("kty") == "RSA" and key.get("use", "sig") == "sig" and key.get("alg", "RS256") == "RS256"
            and "verify" in key.get("key_ops", ["verify"]) and isinstance(key.get("kid"), str) and key["kid"] != ""
            and _number(key.get("n")).bit_length() >= 2048 and _number(key.get("e")) >= 3 and _number(key["e"]) % 2 == 1)


def forge_keys(world, forge):
    """(issuer, public signing keys as one line of JSON), as the forge itself says them."""
    base = f"{forge}/api/actions"
    try:
        about = world.get(f"{base}/.well-known/openid-configuration")
        answer = world.get(f"{base}/.well-known/keys")
        issuer, found = about["issuer"], answer["keys"]
        # only the public half's fields, whatever else is in the answer
        keys = [{f: k[f] for f in ("kid", "kty", "n", "e")} for k in found if signs(k)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise Stop(f"the forge at {forge} didn't say its signing keys ({type(error).__name__})") from None
    if issuer != base:
        raise Stop(f"the forge at {forge} signs as another address: give the one in its own settings (ROOT_URL)")
    if not keys:
        raise Stop(f"the forge at {forge} has no RSA signing key of 2048 bits or more (RS256), the only kind the Worker reads")
    return issuer, json.dumps({"keys": keys}, separators=(",", ":"))


def options(argv):
    opts, args = {"apply": False, "keys": False, "forge": None, "bromigos": ""}, list(argv)
    while args:
        a = args.pop(0)
        if a in ("--apply", "--keys"):
            opts[a[2:]] = True
        elif a == "--no-forge" and opts["forge"] is None:
            opts["forge"] = ""
        elif a == "--forge" and args and opts["forge"] is None:
            opts["forge"] = args.pop(0).rstrip("/")
            if not FORGE.fullmatch(opts["forge"]):
                raise Stop("--forge is the forge's address alone: https://NAME", BAD)
        elif a == "--bromigos" and args:
            opts["bromigos"] = args.pop(0)
        else:
            raise Stop(f"unknown option {a[:40]}: {USAGE}", BAD)
    if opts["keys"] and opts["forge"] == "":
        raise Stop("--keys gives the Worker a forge's keys: leave out --no-forge", BAD)
    return opts


def package_keys(argv, world=None, fetch=None, environ=None, overlay=labidentity._overlay):
    world, environ, opts = world or World(), os.environ if environ is None else environ, options(argv)
    given = {name: environ.pop(name, "").strip() for name in GIVEN}         # git, gh and npx below don't inherit them
    if not world.which("npx"):
        raise Stop("this needs npx (the nodejs and npm packages) on this computer")
    repo = labvault.repo(opts["bromigos"], "BROMIGOS_REPO", "bromigOS", fetch, say=say)
    if not all(os.path.isfile(os.path.join(repo, FOLDER, name)) for name in FILES):
        raise Stop(f"the bromigOS repository has no {FOLDER}")
    forge = opts["forge"] if opts["forge"] is not None else overlay("endpoints.forge").rstrip("/")
    if forge and not FORGE.fullmatch(forge):
        raise Stop("endpoints.forge in your overlay is not an address alone: https://NAME")
    if not forge and opts["forge"] is None:
        raise Stop("no forge: --forge URL, endpoints.forge in your overlay, or --no-forge for GitHub's jobs only")
    settings = []
    if forge:
        issuer, keys = forge_keys(world, forge)
        settings = [f"FORGE_ISSUER:{issuer}", f"FORGE_KEYS:{keys}"]
        say(f"the forge signs its jobs' tokens as {issuer}, with {len(json.loads(keys)['keys'])} key(s)")
    if opts["keys"]:
        say("would put the Worker pkgs-oidc there again, as the bromigOS repository has it now, with this address and these keys; "
            "its account, key ID and token stay")
    else:
        say("would put the Worker pkgs-oidc on Cloudflare, for the jobs of "
            + ("GitHub and this forge" if forge else "GitHub only; a forge it knew before is dropped"))
    if not opts["apply"]:
        say("ready: run it again with --apply")
        return OK

    def need(name, prompt, hidden=False, shape=None):
        value = given[name] or world.ask(prompt + ": ", hidden)
        if not value or re.search(r"\s", value) or (shape and not shape.fullmatch(value)):
            raise Stop(f"{name} isn't one: nothing was changed")
        return value

    account = need("CLOUDFLARE_ACCOUNT_ID", "The Cloudflare account's ID", shape=ID)
    token = need("CLOUDFLARE_API_TOKEN", "A token that may edit Workers scripts (not shown)", hidden=True)
    secrets, kept = [token], ""
    if not opts["keys"]:
        parent = need("PKGS_PARENT_ACCESS_KEY_ID", "The Access Key ID of the package bucket's R2 token", shape=ID)
        kept = need("PKGS_R2_API_TOKEN", "The token that may edit R2 storage, for the Worker to keep (not shown)", hidden=True)
        settings += [f"ACCOUNT_ID:{account}", f"PARENT_ACCESS_KEY_ID:{parent}"]
        secrets.append(kept)
        with open(os.path.join(repo, FOLDER, "wrangler.toml"), "rb") as f:
            bucket = tomllib.load(f)["vars"]["BUCKET"]
        why = world.r2_gives(account, bucket, parent, kept)
        if why:
            raise Stop(f"R2 gave no key for the bucket {bucket} with that token and key ID ({why}): nothing was changed", FAILED)
        say(f"R2 gives keys for the bucket {bucket} with that token")
    with tempfile.TemporaryDirectory(prefix="bromigos-package-keys-") as folder:
        for name in FILES:                                       # apart, so the tool leaves nothing in the repository
            shutil.copyfile(os.path.join(repo, FOLDER, name), os.path.join(folder, name))
        # No package's install script runs, and the tool sees no other login of yours.
        env = {k: environ[k] for k in ("PATH", "HOME", "LANG", "HTTPS_PROXY", "https_proxy") if k in environ}
        env.update(CLOUDFLARE_API_TOKEN=token, CLOUDFLARE_ACCOUNT_ID=account, XDG_CONFIG_HOME=folder, CI="1",
                   npm_config_ignore_scripts="true", npm_config_update_notifier="false", WRANGLER_SEND_METRICS="false", NO_COLOR="1")

        def wrangler(what, args, words="", after="Nothing was changed."):
            status, said = world.run(["npx", "--yes", WRANGLER, *args], folder, env, words)
            if status:
                for value in secrets:
                    said = said.replace(value, "(hidden)")
                for line in [line for line in said.splitlines() if line.strip()][-12:]:
                    say("   " + line[:300])
                raise Stop(f"{what} failed; Cloudflare's own words are above. {after} Run this again once that is fixed", FAILED)
            return said

        if opts["keys"]:
            if not re.search(rf'"{SECRET}"', wrangler("reading which secrets the Worker has", ["secret", "list"])):
                raise Stop("the Worker pkgs-oidc has no token yet: put it there first, without --keys. Nothing was changed", FAILED)
        said = wrangler("putting the Worker there", ["deploy", *(["--keep-vars"] if opts["keys"] else []),
                                                     *(word for s in settings for word in ("--var", s))],
                        after="Whether the Worker changed isn't known.")
        if kept:
            wrangler("giving the Worker its token", ["secret", "put", SECRET], kept,
                     after="The Worker itself is already there with the new settings; it has its earlier token, or none, and then gives nobody a key.")
    found = ADDRESS.search(said)
    if not found:
        say("the Worker is there, but Cloudflare's tool named no workers.dev address: turn that on for pkgs-oidc in the dashboard")
        return FAILED
    status = world.refused(found.group(0))
    if status != 401:
        say(f"the Worker at {found.group(0)} answered {status or 'nothing'} to a request with no identity token, not 401. "
            "A new address can take a few minutes: run this again")
        return FAILED
    say(f"done: {found.group(0)} answers, and refuses a request with no identity token")
    say("not tried: a real job's token. The first job that publishes shows that")
    if not opts["keys"]:
        say("its jobs use it once the repository variable PKGS_OIDC_URL holds that address (docs/public.md, \"Switching it on\")")
    return OK


def main(argv):
    if "-h" in argv or "--help" in argv or argv[:1] == ["help"]:
        print(__doc__.strip())
        return OK
    try:
        return package_keys(argv)
    except Stop as stop:
        print(f"bromigos lab package-keys: {stop.words}", file=sys.stderr)
        return stop.code
