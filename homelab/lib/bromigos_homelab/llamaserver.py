"""Run one local GGUF model on loopback through the systemd user manager."""
from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import subprocess


UNIT = "bromigos-llama-server.service"
HOST = "127.0.0.1"
PORT = "8080"


class Refused(Exception):
    pass


def selected(name, source):
    return source is None and name.lower().endswith(".gguf")


def _description(model):
    digest = hashlib.sha256(os.fsencode(model)).hexdigest()
    return f"Bromigos local GGUF {digest}"


@contextmanager
def _locked():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime or not Path(runtime).is_dir():
        raise Refused("local GGUF serving needs a systemd user session (XDG_RUNTIME_DIR)")
    with (Path(runtime) / "bromigos-llama-server.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _run(command, *args):
    try:
        result = subprocess.run([command, "--user", *args], capture_output=True,
                                text=True, timeout=120)
    except FileNotFoundError:
        raise Refused(f"{command} is required for local GGUF serving") from None
    except subprocess.TimeoutExpired:
        raise Refused(f"{command} timed out while managing {UNIT}") from None
    if result.returncode:
        raise Refused(result.stderr.strip() or f"{command} failed (exit {result.returncode})")
    return result.stdout.strip()


def load(name):
    model = Path(name).expanduser().resolve()
    if not model.is_file():
        raise Refused(f"GGUF file not found: {model}")
    binary = shutil.which("llama-server")
    if binary is None:
        raise Refused("llama-server is required for local GGUF serving (install llama.cpp)")
    with _locked():
        _run("systemd-run", "--unit", UNIT, "--description", _description(model),
             "--service-type=exec", "--collect", "--expand-environment=no", "--",
             os.path.abspath(binary), "--model", str(model), "--host", HOST, "--port", PORT)
    return f"Started {UNIT} for {model}. Check http://{HOST}:{PORT}/health for readiness."


def unload(name):
    model = Path(name).expanduser().resolve()
    with _locked():
        description = _run("systemctl", "show", "--property=Description", "--value", UNIT)
        if description != _description(model):
            raise Refused(f"No local llama-server service for {model}")
        _run("systemctl", "stop", UNIT)
    return f"Stopped {UNIT} for {model}"
