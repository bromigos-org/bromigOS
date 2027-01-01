"""The lab's Ansible playbooks, run by a bromigos command and told in a few plain lines.

Ansible's own screen (cowsay's cows, a timing table per task from the lab's profile_tasks,
a banner per task and a recap) is not shown. A run prints only:
  - each task that adds or changes something, by name ("would change" in a --check);
  - the messages a playbook prints on purpose (its debug tasks' msg);
  - any failure: the task, the host and Ansible's own message, or Ansible's error.
A task that loops says the same for each of its items, with the item's label. Every failed item is
said; of the others the first few, then how many more, and items "(no change)" are only counted.
Each line comes when its task is over, not at the end of the run. After a minute without a line
it says which task it is at. Anything that looks like a key is hidden, whatever the line.

The run has ANSIBLE_NOCOWS=1 and no callbacks but the default one, so the lab's
ansible.cfg (callbacks_enabled = profile_tasks, a YAML result format) changes nothing here.
(The list is "ansible.builtin.default", not empty: ansible-core 2.19 stops on an empty name.)
"""
from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import threading
import time

QUIET_ENV = {
    "ANSIBLE_NOCOWS": "1",
    "ANSIBLE_CALLBACKS_ENABLED": "ansible.builtin.default",
    "ANSIBLE_LOCALHOST_WARNING": "false",
    "ANSIBLE_STDOUT_CALLBACK": "default",
    "ANSIBLE_CALLBACK_RESULT_FORMAT": "json",
    "ANSIBLE_NOCOLOR": "1",
    "ANSIBLE_FORCE_COLOR": "0",
    "ANSIBLE_DISPLAY_SKIPPED_HOSTS": "true",  # "false" keeps back a task's name until the task is over
    "PYTHONUNBUFFERED": "1",  # else a waiting task's lines all come at its end
    "ANSIBLE_SHOW_PER_HOST_START": "false",
    "ANSIBLE_DEPRECATION_WARNINGS": "false",
    "ANSIBLE_SYSTEM_WARNINGS": "false",
}

_TASK = re.compile(r"^TASK \[(.{1,300}?)\] \**\s*$")
# One host's result, or one item's of a loop: "failed: [host] (item=LABEL) => {…}" and
# "ok: [host] => (item=LABEL) => {…}". The host may be "host -> where it was delegated to".
_RESULT = re.compile(r"^(ok|changed|fatal|failed): \[([^\]\s]{1,200})(?: -> [^\]\s]{1,200})?\](?:(?: =>)? \(item=(.*?)\))?"
                     r"(?:: (UNREACHABLE!|FAILED!))?(?: => (.*))?$")
# A task that looks again and again (until, retries), each time it didn't find what it waits for.
_RETRY = re.compile(r"^FAILED - RETRYING: \[[^\]]{1,300}\]: .* \(([0-9]{1,6}) retries left\)\.\s*$")
WAITING_EVERY = 60  # seconds without a line before it says what it is at
_RECAP = re.compile(r"^\S{1,200}\s+: ok=[0-9]")
_HIDDEN_ITEM = "(censored due to no_log"  # Ansible's label for an item of a no_log task
CUT_OFF = "(its answer was cut off)"
ITEMS_SAID = 8  # of one task's items that didn't fail
_PRINTABLE = re.compile(r"[^ -~]")
# What a key looks like (LiteLLM's sk-..., Vault's hvs./s. tokens), and the body of a certificate or a key.
_KEYLIKE = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{6,}|hvs\.[A-Za-z0-9_-]{6,}|s\.[A-Za-z0-9]{20,})")
_PEM_BODY = re.compile(r"^[A-Za-z0-9+/]{40,}={0,2}$")


def hide(line):
    """The line with nothing key-like in it."""
    if "PRIVATE KEY" in line or _PEM_BODY.match(line.strip().lstrip("+- ")):
        return "[hidden]"
    return _KEYLIKE.sub("[hidden]", line)


def env(base=None):
    out = dict(os.environ if base is None else base)
    out.update(QUIET_ENV)
    return out


def _clean(text, limit=400):
    return _PRINTABLE.sub(" ", str(text)).strip()[:limit]


def _message(body):
    """A result's own message (msg, else stderr's last line), uncut, from its JSON body."""
    try:
        data = json.loads(body)
    except ValueError:
        # A broken answer is never shown as it is: it may hold anything the task was given.
        return CUT_OFF if body.lstrip().startswith("{") else _clean(body)
    if not isinstance(data, dict):
        return ""
    msg = data.get("msg")
    if isinstance(msg, list):
        msg = "; ".join(str(m) for m in msg)
    if not msg and data.get("stderr"):
        msg = str(data["stderr"]).strip().splitlines()[-1] if str(data["stderr"]).strip() else ""
    return _clean(msg, None) if msg else ""


def summarize(output, check=False):
    """The lines worth saying from a playbook's output (QUIET_ENV's format)."""
    lines, out, task, i = (output or "").splitlines(), [], "", 0
    changed_word = "would change" if check else "changed"
    items = more = same = 0  # of this task's items: said, left out, "(no change)"

    def rest():
        if more:
            out.append(f"{task or 'a task'}: and {more} more")
        if same:
            out.append(f"{task or 'a task'}: {same} with no change")
    while i < len(lines):
        line = lines[i]
        i += 1
        m = _TASK.match(line)
        if m:
            rest()
            task, items, more, same = _clean(m.group(1), 160), 0, 0, 0
            continue
        if line.startswith("ERROR!") or line.startswith("[ERROR]"):
            first = line.split(" ", 1)[-1] if line.startswith("[ERROR]") else line[len("ERROR!"):]
            if first.startswith("Task failed"):
                continue  # the task's fatal: line below says it, with the host
            words = [first]
            while i < len(lines) and lines[i].strip() and not lines[i].startswith(("TASK ", "PLAY ")):
                words.append(lines[i])
                i += 1
            out.append("failed: " + _clean(" ".join(w.strip() for w in words)))
            continue
        m = _RESULT.match(line)
        if not m:
            continue
        state, host, item, what, body = m.group(1), _clean(m.group(2), 100), m.group(3), m.group(4), m.group(5) or ""
        label = "" if item is None or item.startswith(_HIDDEN_ITEM) else _clean(item, 100)
        if body.strip() == "{":
            block = ["{"]
            while i < len(lines):
                if lines[i].startswith(("TASK [", "PLAY ")):
                    break  # the body was cut off: a whole one is indented
                block.append(lines[i])
                i += 1
                if lines[i - 1].startswith("}"):
                    break
            body = "\n".join(block)
        whole = _message(body) if body else ""
        msg = whole[:400]
        if state in ("fatal", "failed"):
            reason = "couldn't reach it" if what == "UNREACHABLE!" else "failed"
            out.append(f"{reason}: {task or 'a task'}" + (f" ({label})" if label else "") + f" on {host}" + (f": {msg}" if msg else ""))
            continue
        if state == "changed":
            said = f"{changed_word}: {task} ({host}" + (f", {label})" if label else ")") + (f": {msg}" if msg else "")
        elif msg and msg != "All assertions passed" and body.lstrip().startswith("{") and '"msg"' in body:
            said = f"{task}: {msg}" if task else msg
        else:
            continue
        if item is not None:
            if state == "ok" and whole.endswith("(no change)"):
                same += 1
                continue
            items += 1
            if items > ITEMS_SAID:
                more += 1
                continue
        out.append(said)
    rest()
    return out


def _last_words(output, most=8):
    """What Ansible printed besides its banners, its results and its recap: the last lines of it."""
    out, in_body = [], False
    for line in output.splitlines():
        if in_body and not line.startswith(("TASK [", "PLAY ")):
            in_body = not line.startswith("}")
            continue
        found = _RESULT.match(line)
        in_body = bool(found) and (found.group(5) or "").strip() == "{"
        if line.strip() and not found and not line.startswith(("PLAY ", "TASK [", "FAILED - RETRYING: ", "skipping: [")) and not _RECAP.match(line):
            out.append(_clean(line))
    return out[-most:]


def _pass_on(stream, came):
    try:
        for line in stream:
            came.put(line)
    except (OSError, ValueError):
        pass  # the pipe is gone: what came before counts, and the exit code
    finally:
        came.put(None)


def _stream(p, say, check, every):
    """Says each task's lines once the task is over, and after `every` seconds without a word what it is at. The whole output."""
    lines, told, task, left, quiet, came = [], 0, "", "", time.monotonic(), queue.Queue()
    threading.Thread(target=_pass_on, args=(p.stdout, came), daemon=True).start()
    while True:
        try:
            line = came.get(timeout=max(0.0, quiet + every - time.monotonic()))
        except queue.Empty:
            line = ""
        if line is None:
            break
        if line:
            lines.append(line)
        again, name = _RETRY.match(line), _TASK.match(line)
        left = again.group(1) if again else left
        if name or line.startswith("PLAY RECAP"):
            # What stands before a new task is over: its lines don't change any more.
            said = summarize("".join(lines[:-1]), check)
            for words in said[told:]:
                say(words)
                quiet = time.monotonic()
            told, task, left = len(said), _clean(name.group(1), 160) if name else "", ""
        if time.monotonic() - quiet >= every:
            say(f"still at it: {task or 'ansible'}" + (f" (it looks up to {left} more times)" if left else ""))
            quiet = time.monotonic()
    output = "".join(lines)
    for words in summarize(output, check)[told:]:
        say(words)
    return output


def run_kept(argv, cwd, say=print, check=None, runner=None, environ=None, every=WAITING_EVERY):
    """Runs one ansible-playbook command quietly; says what summarize() keeps, as it happens, with anything key-like
    hidden. (its exit code, its whole output): the output is never to be shown as it is.
    A failure with nothing recognisable in it says the last lines Ansible printed besides its results.
    `environ`: more of the environment. `runner`: a subprocess.run to use instead, whose output is said at the end."""
    check = ("--check" in argv) if check is None else check
    tell = lambda line: say(hide(line))  # noqa: E731
    how = {"cwd": cwd, "env": {**env(), **(environ or {})}, "stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "text": True}
    try:
        p = runner(argv, **how) if runner is not None else subprocess.Popen(argv, errors="replace", **how)
    except OSError as error:
        tell(f"failed: couldn't start {argv[0]} ({type(error).__name__})")
        return 127, ""
    if runner is not None:
        output = p.stdout or ""
        for line in summarize(output, check):
            tell(line)
    else:
        with p:
            output = _stream(p, tell, check, every)
    code = p.returncode
    if code != 0 and not any(s.startswith(("failed", "couldn't reach")) for s in summarize(output, check)):
        for line in _last_words(output) or [f"failed: {argv[0]} ended with {code} and gave no reason"]:
            tell(line)
    return code, output


def run(argv, cwd, say=print, **how):
    """`run_kept`, its exit code only."""
    return run_kept(argv, cwd, say, **how)[0]
