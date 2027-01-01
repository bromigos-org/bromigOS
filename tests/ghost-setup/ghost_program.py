#!/usr/bin/env python3
"""Is the program behind ghost's control socket one BRODEC trusts?

Starts `ghost serve` from the installed packages, in a home and a runtime folder of its own, and
looks at the program that answers on its socket as BRODEC's machine side does (brodec
engine/crates/brodec-machine/src/ghost_line.rs): run by this user, on a socket in a folder nobody
else may open, with the mark that only root's OpenCode gives (packaging/bromigos-ghost-opencode).
It needs both packages installed, so CI runs it after installing them (ghost-setup-tests.yml); it
isn't one of the unit tests.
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

PROGRAM = "/usr/lib/ghost-shift/opencode/bin/opencode"
WAIT = 90


def problems(path):
    """What BRODEC would refuse about the socket at `path` and the program that answers on it."""
    mine, out = os.getuid(), []
    for what, kind, name in ((os.lstat(os.path.dirname(path)), stat.S_ISDIR, "folder"), (os.lstat(path), stat.S_ISSOCK, "socket")):
        if not kind(what.st_mode) or what.st_uid != mine or what.st_mode & 0o077:
            out.append(f"the {name} isn't this user's alone")
    file = os.stat(PROGRAM)
    if file.st_uid != 0 or file.st_mode & 0o022 or not file.st_mode & stat.S_ISGID or file.st_gid in (0, os.getgid(), *os.getgroups()):
        out.append(f"{PROGRAM} has no mark: {stat.filemode(file.st_mode)} {file.st_uid}:{file.st_gid}")
    with socket.socket(socket.AF_UNIX) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        s.settimeout(30)
        s.connect(path)
        opened, _, _ = struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        s.sendall(b'{"id":1,"method":"hello","params":{}}\n')
        _, notes, _, _ = s.recvmsg(1 << 16, socket.CMSG_SPACE(12))
        pid, uid, _ = struct.unpack("3i", notes[0][2])
    if (pid, uid) != (opened, mine):
        out.append("another program answers than the one that opened the socket")
    with open(f"/proc/{pid}/status") as f:
        status = dict(line.rstrip("\n").split(":\t", 1) for line in f if ":\t" in line)
    real, effective, saved, _ = (int(n) for n in status["Gid"].split())
    print(f"behind the socket: process {pid}, groups {real} {effective} {saved}, the mark is {file.st_gid}")
    if saved != file.st_gid:
        out.append("it doesn't have the mark: it isn't root's OpenCode, or started where new privileges are off")
    if effective != real:
        out.append("it didn't take the person's own group back: what its jobs start has the mark too")
    if len(status["NSpid"].split()) != 1:
        out.append("it runs in a process space of its own")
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
