"""The lab's Ansible playbooks, run by a bromigos command and told in a few plain lines.

Ansible's own screen (cowsay's cows, a timing table per task from the lab's profile_tasks,
a banner per task and a recap) is not shown. A run prints only:
  - each task that adds or changes something, by name ("would change" in a --check);
  - the messages a playbook prints on purpose (its debug tasks' msg);
  - any failure: the task, the host and Ansible's own message, or Ansible's error.

The run has ANSIBLE_NOCOWS=1 and no callbacks but the default one, so the lab's
ansible.cfg (callbacks_enabled = profile_tasks, a YAML result format) changes nothing here.
(The list is "ansible.builtin.default", not empty: ansible-core 2.19 stops on an empty name.)
"""
from __future__ import annotations

import json
import os
import re
import subprocess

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
_RESULT = re.compile(r"^(ok|changed|fatal|failed): \[([^\]\s]{1,200})\](?:: (UNREACHABLE!|FAILED!))?(?: => (.*))?$")
_PRINTABLE = re.compile(r"[^ -~]")


def env(base=None):
    out = dict(os.environ if base is None else base)
    out.update(QUIET_ENV)
    return out


def _clean(text, limit=400):
    return _PRINTABLE.sub(" ", str(text)).strip()[:limit]


def _message(body):
    """A result's own message (msg, else stderr's last line), from its JSON body."""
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
    return _clean(msg) if msg else ""


def summarize(output, check=False):
    """The lines worth saying from a playbook's output (QUIET_ENV's format)."""
    lines, out, task, i = (output or "").splitlines(), [], "", 0
    changed_word = "would change" if check else "changed"
    while i < len(lines):
        line = lines[i]
        i += 1
        m = _TASK.match(line)
        if m:
            task = _clean(m.group(1), 160)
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
        state, host, what, body = m.group(1), _clean(m.group(2), 100), m.group(3), m.group(4) or ""
        if body.strip() == "{":
            block = ["{"]
            while i < len(lines):
                block.append(lines[i])
                i += 1
                if lines[i - 1].startswith("}"):
                    break
            body = "\n".join(block)
        msg = _message(body) if body else ""
        if state in ("fatal", "failed"):
            reason = "couldn't reach it" if what == "UNREACHABLE!" else "failed"
            out.append(f"{reason}: {task or 'a task'} on {host}" + (f": {msg}" if msg else ""))
        elif state == "changed":
            out.append(f"{changed_word}: {task} ({host})" + (f": {msg}" if msg else ""))
        elif msg and msg != "All assertions passed" and body.lstrip().startswith("{") and '"msg"' in body:
            out.append(f"{task}: {msg}" if task else msg)
    return out


def run(argv, cwd, say=print, check=None, runner=subprocess.run):
    """Runs one ansible-playbook command quietly; says what summarize() keeps. Its exit code.
    A failure with nothing recognisable in it says the last lines Ansible printed."""
    check = ("--check" in argv) if check is None else check
    try:
        p = runner(argv, cwd=cwd, env=env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                   stderr=subprocess.STDOUT, text=True)
    except OSError as error:
        say(f"failed: couldn't start {argv[0]} ({type(error).__name__})")
        return 127
    output = p.stdout or ""
    said = summarize(output, check)
    for line in said:
        say(line)
    if p.returncode != 0 and not any(s.startswith(("failed", "couldn't reach")) for s in said):
        tail = [_clean(l) for l in output.splitlines() if l.strip() and not l.startswith("PLAY")][-8:]
        for line in tail:
            say(line)
    return p.returncode
