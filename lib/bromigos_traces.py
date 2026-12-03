"""`bromigos traces` (package bromigos-core): the lab's trace store, Langfuse
(manual/src/traces.md).

  bromigos traces sign-in [--namespace NS] [--no-open] [--clear-after SECONDS]

The store's one account is its first admin, made at its first start with a
password generated in the cluster. Everything this needs is read from the
cluster with your own kube access (kubectl, your kubeconfig), from the
store's web deployment: its address (NEXTAUTH_URL), the admin's e-mail
(LANGFUSE_INIT_USER_EMAIL) and the Secret its first password is in
(LANGFUSE_INIT_USER_PASSWORD's secretKeyRef). No lab name is in this file.
It puts the password on the clipboard (wl-copy, else xclip or xsel), clears
it again after a while if it is still there, prints the address and the
account, and opens the address in your browser. The password is never
printed, never written to a file and never on a command line.
"""
from __future__ import annotations

import argparse
import base64
import shutil
import subprocess
import sys
import time

NAMESPACE = "traces"
DEPLOYMENT = "langfuse-web"     # Langfuse's chart names its web deployment so
CLEAR_AFTER = 45


class Failed(Exception):
    pass


def _kubectl(args: list, run) -> str:
    if not shutil.which("kubectl"):
        raise Failed("kubectl isn't installed here, so the lab's cluster can't be asked")
    done = run(["kubectl", *args], capture_output=True, text=True, timeout=30)
    if done.returncode != 0:
        why = (done.stderr or "").strip().splitlines()[-1:] or ["no answer"]
        raise Failed(f"the cluster didn't answer ({why[0][:200]}); is your kube access to the lab set up?")
    return done.stdout


def find_store(namespace: str = NAMESPACE, run=subprocess.run) -> dict:
    """{url, account, secret, key}: where the store is and who its admin is,
    from its web deployment's own settings."""
    import json
    try:
        deployment = json.loads(_kubectl(["-n", namespace, "get", "deployment", DEPLOYMENT, "-o", "json"], run))
        containers = deployment["spec"]["template"]["spec"]["containers"]
    except (ValueError, KeyError, TypeError) as error:
        raise Failed(f"no trace store in namespace {namespace} (its deployment {DEPLOYMENT} wasn't readable)") from error
    env = {e.get("name"): e for c in containers for e in c.get("env") or [] if isinstance(e, dict)}
    url = (env.get("NEXTAUTH_URL") or {}).get("value", "")
    account = (env.get("LANGFUSE_INIT_USER_EMAIL") or {}).get("value", "")
    ref = ((env.get("LANGFUSE_INIT_USER_PASSWORD") or {}).get("valueFrom") or {}).get("secretKeyRef") or {}
    if not url.startswith(("https://", "http://")) or not account or not ref.get("name") or not ref.get("key"):
        raise Failed("the trace store's deployment doesn't say its address, its admin and where the admin's password is")
    return {"url": url, "account": account, "secret": ref["name"], "key": ref["key"]}


def read_password(namespace: str, secret: str, key: str, run=subprocess.run) -> str:
    """The admin's password from the cluster, with the user's own kube access."""
    if not all(c.isalnum() or c in "-._" for c in secret + key):
        raise Failed("the deployment names a Secret or key of an unexpected shape")
    out = _kubectl(["-n", namespace, "get", "secret", secret, "-o", f"jsonpath={{.data.{key}}}"], run)
    try:
        value = base64.b64decode(out.strip(), validate=True).decode()
    except (ValueError, UnicodeDecodeError) as error:
        raise Failed("the cluster's answer wasn't a password") from error
    if not value:
        raise Failed(f"Secret {secret} in {namespace} has no {key} yet: the trace store may still be starting")
    return value


def clipboard() -> tuple[list, list] | None:
    """(copy command, read-back command) for this session's clipboard, or None."""
    if shutil.which("wl-copy") and shutil.which("wl-paste"):
        return ["wl-copy"], ["wl-paste", "--no-newline"]
    if shutil.which("xclip"):
        return ["xclip", "-selection", "clipboard", "-in"], ["xclip", "-selection", "clipboard", "-out"]
    if shutil.which("xsel"):
        return ["xsel", "--clipboard", "--input"], ["xsel", "--clipboard", "--output"]
    return None


def copy(value: str, tools: tuple[list, list], clear_after: int, run=subprocess.run, spawn=subprocess.Popen) -> None:
    """The value on the clipboard (through stdin, never argv), and a detached
    clearer that empties it after `clear_after` seconds if it still holds it."""
    put, read = tools
    run(put, input=value, text=True, check=True, timeout=10)
    if clear_after <= 0:
        return
    script = ('sleep "$1"; shift; now=$("$@" 2>/dev/null); '
              'if [ "$now" = "$BROMIGOS_TRACES_CLEAR" ]; then printf "" | ' + " ".join(put) + '; fi')
    spawn(["sh", "-c", script, "bromigos-traces-clear", str(int(clear_after)), *read],
          env={"PATH": "/usr/bin:/bin:/usr/local/bin", "BROMIGOS_TRACES_CLEAR": value, **_display_env()},
          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _display_env() -> dict:
    import os
    return {k: os.environ[k] for k in ("WAYLAND_DISPLAY", "DISPLAY", "XDG_RUNTIME_DIR", "XAUTHORITY") if k in os.environ}


def sign_in(namespace: str = NAMESPACE, open_browser: bool = True, clear_after: int = CLEAR_AFTER, run=subprocess.run, spawn=subprocess.Popen,
            out=print) -> int:
    try:
        store = find_store(namespace, run=run)
        password = read_password(namespace, store["secret"], store["key"], run=run)
    except Failed as error:
        out(f"bromigos traces: {error}.", file=sys.stderr)
        return 1
    tools = clipboard()
    if tools is None:
        out("bromigos traces: no clipboard here (wl-copy, xclip or xsel); the password stays in the cluster: "
            f"kubectl -n {namespace} get secret {store['secret']} -o jsonpath='{{.data.{store['key']}}}' | base64 -d", file=sys.stderr)
        return 1
    try:
        copy(password, tools, clear_after, run=run, spawn=spawn)
    except (subprocess.SubprocessError, OSError) as error:
        out(f"bromigos traces: the clipboard refused it ({type(error).__name__}).", file=sys.stderr)
        return 1
    out(f"The trace store: {store['url']}")
    out(f"Sign in as {store['account']}; the password is on your clipboard"
        + (f" for {clear_after} seconds." if clear_after > 0 else "."))
    out("Change it in Langfuse after you sign in (Settings > your account); the first one stays in the cluster's Secret.")
    if open_browser and shutil.which("xdg-open"):
        spawn(["xdg-open", store["url"]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="bromigos traces", description="The lab's trace store (docs/traces.md).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sign = sub.add_parser("sign-in", help="open the trace store and put its admin password on your clipboard")
    sign.add_argument("--namespace", default=NAMESPACE, help=f"the store's namespace in your lab's cluster (default {NAMESPACE})")
    sign.add_argument("--no-open", action="store_true", help="don't open the browser")
    sign.add_argument("--clear-after", type=int, default=CLEAR_AFTER, metavar="SECONDS",
                      help=f"clear the clipboard after this many seconds (default {CLEAR_AFTER}; 0 keeps it)")
    args = parser.parse_args(argv)
    if args.cmd == "sign-in":
        return sign_in(args.namespace, open_browser=not args.no_open, clear_after=max(0, args.clear_after))
    return 2
