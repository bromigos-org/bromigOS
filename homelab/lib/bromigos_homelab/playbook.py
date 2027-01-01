"""The lab's Ansible playbooks, run by a bromigos command and told in a few plain lines.

Ansible's own screen (cowsay's cows, a timing table per task from the lab's profile_tasks,
a banner per task and a recap) is not shown. A run prints only:
  - each task that adds or changes something, by name ("would change" in a --check);
  - the messages a playbook prints on purpose (its debug tasks' msg);
  - any failure: the task, the host and Ansible's own message, or Ansible's error.
A task that loops says the same for each of its items, with the item's label. Every failed item is
said; of the others the first few, then how many more, and items "(no change)" are only counted.
Each line comes when its task is over, not at the end of the run, and a task that waits for
something says once a minute that it still does.

The run has ANSIBLE_NOCOWS=1 and no callbacks but the default one, so the lab's
ansible.cfg (callbacks_enabled = profile_tasks, a YAML result format) changes nothing here.
(The list is "ansible.builtin.default", not empty: ansible-core 2.19 stops on an empty name.)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time

QUIET_ENV = {
    "ANSIBLE_NOCOWS": "1",
    "ANSIBLE_CALLBACKS_ENABLED": "ansible.builtin.default",
    "ANSIBLE_LOCALHOST_WARNING": "false",
    "ANSIBLE_STDOUT_CALLBACK": "default",
    "ANSIBLE_CALLBACK_RESULT_FORMAT": "json",
    "ANSIBLE_NOCOLOR": "1",
    "ANSIBLE_FORCE_COLOR": "0",
    "ANSIBLE_DISPLAY_SKIPPED_HOSTS": "false",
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
_RETRY = re.compile(r"^FAILED - RETRYING: \[[^\]]{1,300}\]: .{1,400} \(([0-9]{1,6}) retries left\)\.\s*$")
WAITING_EVERY = 60  # seconds between two "still waiting"
_HIDDEN_ITEM = "(censored due to no_log"  # Ansible's label for an item of a no_log task
ITEMS_SAID = 8  # of one task's items that didn't fail
_PRINTABLE = re.compile(r"[^ -~]")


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
        return _clean(body) if body.strip() not in ("", "{") else ""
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


def _stream(argv, cwd, say, check, clock):
    """Runs it and says each task's lines once the task is over. (exit code, the whole output)."""
    lines, told, waited = [], 0, None
    with subprocess.Popen(argv, cwd=cwd, env=env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace") as p:
        for line in p.stdout:
            lines.append(line)
            left = _RETRY.match(line)
            if left:
                now = clock()
                if waited is not None and now - waited >= WAITING_EVERY:
                    say(f"still waiting; it looks up to {left.group(1)} more times")
                    waited = now
                waited = now if waited is None else waited
            elif line.startswith(("TASK [", "PLAY RECAP")):
                # What stands before a new task is over: its lines don't change any more.
                waited = None
                said = summarize("".join(lines[:-1]), check)
                for words in said[told:]:
                    say(words)
                told = len(said)
    output = "".join(lines)
    for words in summarize(output, check)[told:]:
        say(words)
    return p.returncode, output


def run(argv, cwd, say=print, check=None, runner=None, clock=time.monotonic):
    """Runs one ansible-playbook command quietly; says what summarize() keeps, as it happens. Its exit code.
    A failure with nothing recognisable in it says the last lines Ansible printed.
    `runner`: a subprocess.run to use instead, whose output is said at the end."""
    check = ("--check" in argv) if check is None else check
    try:
        if runner is None:
            code, output = _stream(argv, cwd, say, check, clock)
        else:
            p = runner(argv, cwd=cwd, env=env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
            code, output = p.returncode, p.stdout or ""
            for line in summarize(output, check):
                say(line)
    except OSError as error:
        say(f"failed: couldn't start {argv[0]} ({type(error).__name__})")
        return 127
    if code != 0 and not any(s.startswith(("failed", "couldn't reach")) for s in summarize(output, check)):
        tail = [_clean(l) for l in output.splitlines() if l.strip() and not l.startswith("PLAY")][-8:]
        for line in tail:
            say(line)
    return code
