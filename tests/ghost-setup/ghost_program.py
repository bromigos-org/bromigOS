#!/usr/bin/env python3
"""Is the program behind ghost's control socket one BRODEC trusts?

Starts `ghost serve` from the installed packages, in a home and a runtime folder of its own, and
looks at the program that answers on its socket as BRODEC's machine side does (brodec
engine/crates/brodec-machine/src/ghost.rs and agent_panes.rs): run by this user, from a file under
/usr/lib/ghost-shift that root owns and only root may write, with nothing preloaded into it, on a
socket in a folder nobody else may open. It needs both packages installed, so CI runs it after
installing them (ghost-setup-tests.yml); it isn't one of the unit tests.
"""
import json
import os
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time

PLACE = "/usr/lib/ghost-shift/"
WAIT = 90


def problems(path):
    """What BRODEC would refuse about the socket at `path` and the program behind it."""
    mine, out = os.getuid(), []
    for what, kind, name in ((os.lstat(os.path.dirname(path)), stat.S_ISDIR, "folder"), (os.lstat(path), stat.S_ISSOCK, "socket")):
        if not kind(what.st_mode) or what.st_uid != mine or what.st_mode & 0o077:
            out.append(f"the {name} isn't this user's alone")
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(path)
        pid, uid, _ = struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    try:
        exe = os.readlink(f"/proc/{pid}/exe")
    except PermissionError:
        return out + [f"which program process {pid} runs can't be read: it closed its /proc entries to this user"]
    print(f"behind the socket: {exe}")
    if uid != mine:
        out.append("another user runs it")
    if not exe.startswith(PLACE):
        out.append(f"{exe} isn't under {PLACE}")
    for file in (f"/proc/{pid}/exe", os.path.dirname(exe)):
        what = os.stat(file)
        if what.st_uid != 0 or what.st_mode & 0o022:
            out.append(f"{file} isn't root's alone to write")
    with open(f"/proc/{pid}/environ", "rb") as f:
        env = dict(kv.split("=", 1) for kv in f.read().decode(errors="replace").split("\0") if "=" in kv)
    if env.get("LD_PRELOAD", "").strip() or env.get("LD_AUDIT", "").strip() or "-r" in (env.get("NODE_OPTIONS", "") + env.get("BUN_OPTIONS", "")):
        out.append("something is preloaded into it")
    return out


def main():
    with tempfile.TemporaryDirectory() as tmp:
        home, run, work = (os.path.join(tmp, name) for name in ("home", "run", "work"))
        for folder in (home, run, work):
            os.mkdir(folder, 0o700)
        os.makedirs(os.path.join(home, ".config/ghost-shift"))
        with open(os.path.join(home, ".config/ghost-shift/ghost.json"), "w") as f:
            json.dump({"mirror": False, "gateway": {"url": "http://127.0.0.1:9/v1", "key": "none"}, "models": {"chatgpt-main": "stand-in"}}, f)
        env = {"PATH": "/usr/bin:/bin", "HOME": home, "XDG_RUNTIME_DIR": run, "LANG": "C.UTF-8"}
        log = open(os.path.join(tmp, "log"), "w+")
        ghost = subprocess.Popen(["/usr/bin/ghost", "serve"], cwd=work, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            path, end = os.path.join(run, "ghost-shift/control.sock"), time.monotonic() + WAIT
            while not os.path.exists(path) and ghost.poll() is None and time.monotonic() < end:
                time.sleep(0.5)
            if not os.path.exists(path):
                log.seek(0)
                print(f"ghost made no control socket\n{log.read()[-3000:]}", file=sys.stderr)
                return 1
            found = problems(path)
            if os.path.exists(os.path.join(home, ".local/share/ghost-shift/hosts")):
                found.append("ghost fetched an OpenCode of its own into the home folder")
        finally:
            try:
                os.killpg(ghost.pid, signal.SIGTERM)
                ghost.wait(20)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass
    for problem in found:
        print(f"BRODEC wouldn't trust it: {problem}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
