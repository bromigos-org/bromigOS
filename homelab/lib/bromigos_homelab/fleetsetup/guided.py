"""`bromigos fleet setup` in a terminal: the desktop Fleet setup page's steps, one at a time.

Each step runs the same `bromigos fleet …` and `bromigos business …` commands, with the same
arguments, as the Settings page (desktop/settings/pages/fleet.py and its _fleet_*.py forms).
Commands that page runs through pkexec run here through sudo. A step shows its plan, asks
yes or no, and passes the plan's fingerprint to the command that applies it, so nobody
copies a fingerprint by hand. Finished steps and the answers given are kept in a state file
(no secrets: paths, names and slugs only), so a second run resumes where the first stopped.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

PRIVILEGED = "/usr/lib/bromigos/bin/bromigos-fleet"
STEPS = (
    ("cluster", "Prepare this computer"),
    ("company", "Your company and GitHub Apps"),
    ("runner-key", "Runner App key"),
    ("runtime", "Public runtime"),
    ("request", "Save the setup request"),
    ("apply", "Review and apply the plan"),
    ("publish", "Publish to your control repository"),
    ("agent-key", "Agent App keys"),
    ("providers", "Your provider accounts"),
    ("activate", "Activate scheduler"),
)


def state_path() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(base) / "bromigos/fleet-setup.json"


class Stop(Exception):
    """The walk pauses here; the next run starts again at this step."""


@dataclass
class Walk:
    """One guided run: the answers so far, how commands run, and how questions are asked."""

    state: Path
    run: Callable[..., dict]
    ask: Callable[[str], str] = input
    say: Callable[[str], None] = print
    done: list[str] = field(default_factory=list)
    values: dict[str, str] = field(default_factory=dict)

    # ── the state file ──────────────────────────────────────────────────────────────
    def load(self) -> None:
        try:
            doc = json.loads(self.state.read_text())
        except (OSError, ValueError):
            return
        if isinstance(doc, dict) and doc.get("schema") == 1:
            self.done = [s for s in doc.get("done", []) if isinstance(s, str)]
            self.values = {k: v for k, v in doc.get("values", {}).items() if isinstance(v, str)}

    def save(self) -> None:
        self.state.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.NamedTemporaryFile("w", dir=self.state.parent, delete=False, encoding="utf-8") as stream:
            json.dump({"schema": 1, "done": self.done, "values": self.values}, stream, indent=2)
            temporary = Path(stream.name)
        temporary.chmod(0o600)
        temporary.replace(self.state)

    # ── questions ───────────────────────────────────────────────────────────────────
    def text(self, key: str, question: str, default: str = "") -> str:
        default = self.values.get(key, default)
        answer = self.ask(f"{question}{f' [{default}]' if default else ''}: ").strip() or default
        self.values[key] = answer
        return answer

    def yes(self, question: str, default: bool = False) -> bool:
        answer = self.ask(f"{question} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
        return default if not answer else answer in ("y", "yes")

    def show(self, doc: dict) -> None:
        if doc.get("control_repo"):
            self.say(f"  Repository: {doc['control_repo']}")
        for line in [*doc.get("blockers", []), *doc.get("actions", []), *doc.get("missing", []),
                     *[f"{p.get('path')}: {p.get('message')}" for p in doc.get("problems", [])],
                     *([doc["error"]] if doc.get("error") else [])]:
            self.say(f"  {line}")
        for service in doc.get("services", []):
            self.say(f"  {service.get('name')}: {service.get('state')}")

    def blocked(self, doc: dict, why: str) -> None:
        self.show(doc)
        raise Stop(why)

    def open_url(self, url: str) -> None:
        self.say(f"  {url}")
        if (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", url], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # ── the walk ────────────────────────────────────────────────────────────────────
    def go(self, start: str = "") -> int:
        self.load()
        if start:
            names = [name for name, _ in STEPS]
            self.done = [name for name in self.done if name in names[:names.index(start)]]
        for number, (name, title) in enumerate(STEPS, 1):
            if name in self.done:
                continue
            self.say(f"\nStep {number} of {len(STEPS)}: {title}")
            try:
                getattr(self, "step_" + name.replace("-", "_"))()
            except Stop as stop:
                self.save()
                self.say(f"\nPaused: {stop}\nRun bromigos fleet setup again to continue from this step.")
                return 1
            self.done.append(name)
            self.save()
        self.say("\nFleet setup is complete. bromigos fleet status shows its readiness.")
        return 0

    def step_cluster(self) -> None:
        doc = self.run(["cluster", "plan"])
        if doc.get("ok") and doc.get("state") == "configured":
            self.show(doc)
            return
        if not (doc.get("ok") and doc.get("state") == "planned" and doc.get("fingerprint")):
            self.blocked(doc, "the local cluster has blockers.")
        self.show(doc)
        if not self.yes("Install the local cluster now? Administrator authorization is requested"):
            raise Stop("the local cluster is not installed yet.")
        doc = self.run(["cluster", "apply", "--expected-plan", doc["fingerprint"]], admin=True, timeout=1500)
        if not doc.get("ok"):
            self.blocked(doc, "the local cluster did not install.")
        self.show(doc)

    def step_company(self) -> None:
        path = self.text("company", "Company file", str(Path.home() / ".config/bromigos/company.yaml"))
        if Path(path).expanduser().is_file():
            self.say(f"  Using {path}.")
            return
        org = self.text("org", "Your GitHub organisation")
        repo = self.text("repo", "Control repository name")
        app = self.text("app_slug", "Agent GitHub App slug")
        runner = self.text("runner_slug", "Runner GitHub App slug (the agent App slug to reuse it)")
        for role, slug in (("runner", runner), ("agent", app)):
            doc = self.run(["repository", "app-links", "--org", org, "--slug", slug, "--role", role])
            if not doc.get("ok"):
                self.blocked(doc, "the GitHub App details need correcting.")
            if self.yes(f"Create or install the {role} App {slug} in GitHub now?"):
                self.say(f"  Create the {role} App, generate its private key, then install it:")
                for url in doc["actions"][:2]:
                    self.open_url(url)
                self.ask("Press Enter when the App is installed on your organisation. ")
        if self.yes("Sign in to GitHub now? GitHub's own sign-in runs here"):
            self.run(["gh", "auth", "login", "--hostname", "github.com", "--web"], tool=True, interactive=True)
        identity = self.run(["business", "discover", "--org", org, "--control-repo", repo, "--app", app,
                             "--runner-app", runner], tool=True, timeout=240)
        self.show({"blockers": identity.get("blockers", []), "actions": identity.get("setup_urls", [])})
        found = identity.get("identity", {})
        releases = self.run(["releases"]).get("versions", [])
        if releases:
            self.say("  Available public runtimes: " + ", ".join(releases))
        doc = company_document(
            {"id": self.text("id", "Company ID (lowercase letters, digits and dashes)"),
             "name": self.text("name", "Company name"),
             "owner": self.text("owner", "Owner's GitHub login", str(found.get("owner", ""))),
             "timezone": self.text("timezone", "Time zone", "UTC"),
             "engine": self.text("engine", "Engine version", releases[0] if releases else ""),
             "writers": self.text("writers", "Writers (claude, gpt, local; comma separated)", "claude"),
             "gpt_model": self.text("gpt_model", "GPT writer model (if GPT writes)"),
             "local_model": self.text("local_model", "Local writer model (if a local model writes)"),
             "gate": self.text("gate", "Gate model alias"),
             "reviewers": self.text("reviewers", "Reviewer aliases (comma separated)"),
             "families": self.text("families", "Reviewer families (alias=gpt or lab, comma separated)"),
             "org": org, "repo": repo, "app_slug": app, "runner_slug": runner}, found)
        self.save()
        saved = self.run(["business", "init", str(Path(path).expanduser()), "--replace-draft"], tool=True,
                         stdin=json.dumps(doc))
        if not (saved.get("ok") and saved.get("status") == "ready"):
            self.blocked(saved, "the company is saved as a draft until its GitHub identity is verified.")
        self.values["company"] = saved["path"]
        self.say(f"  Company file ready: {saved['path']}")

    def key(self, role: str) -> None:
        company = self.values["company"]
        pem = self.text(f"{role}_key", f"Your {role} App private-key PEM file")
        check = ["github-app", "check", company, "--key-file", str(Path(pem).expanduser()), "--role", role]
        doc = self.run(check, timeout=180)
        if not (doc.get("ok") and doc.get("fingerprint")):
            self.blocked(doc, f"the {role} App key could not be verified.")
        self.show(doc)
        where = "into this computer's encrypted store" if role == "runner" else "to the protected agents and agents-write environments"
        if not self.yes(f"Save this verified {role} key {where}?"):
            raise Stop(f"the {role} App key is not saved yet.")
        operation = "import-runner" if role == "runner" else "publish-agent"
        doc = self.run(["github-app", operation, *check[2:], "--expected-plan", doc["fingerprint"]],
                       admin=role == "runner", timeout=180)
        if not doc.get("ok"):
            self.blocked(doc, f"the {role} App key was not saved.")
        self.show(doc)

    def step_runner_key(self) -> None:
        self.key("runner")

    def step_runtime(self) -> None:
        endpoint = self.text("local_endpoint", "Local model server API URL (optional; reachable from the gateway pod)")
        out = self.text("runtime", "Prepared runtime directory", str(Path.home() / ".local/share/bromigos/fleet-runtime"))
        doc = self.run(["prepare", self.values["company"], "--out", str(Path(out).expanduser()),
                        "--local-endpoint", endpoint], timeout=600)
        if not (doc.get("ok") and doc.get("bundle_path")):
            self.blocked(doc, "the public runtime could not be prepared.")
        self.show(doc)
        self.values["bundle"] = doc["bundle_path"]

    def step_request(self) -> None:
        request = self.text("request", "Setup request file", str(Path.home() / ".config/bromigos/fleet.json"))
        if Path(request).expanduser().is_file() and self.yes(f"{request} exists. Use it as it is?", True):
            return
        doc = self.run(["init", str(Path(request).expanduser()), "--company-manifest", self.values["company"],
                        "--runtime-bundle", self.values["bundle"],
                        "--kubeconfig", self.text("kubeconfig", "Kubeconfig", "/etc/rancher/k3s/k3s.yaml"),
                        "--context", self.text("context", "Kubernetes context", "default")])
        if not doc.get("ok"):
            self.blocked(doc, "the setup request was not saved.")

    def step_apply(self) -> None:
        request = str(Path(self.values["request"]).expanduser())
        self.say("  Review the company settings and the prepared runtime before trusting it, "
                 "including a runtime prepared from the public catalog.")
        if not self.yes("Trust this reviewed company runtime bundle?"):
            raise Stop("the runtime bundle is not trusted yet.")
        doc = self.run(["plan", request, "--trust-local-bundle"], timeout=180)
        if not (doc.get("ok") and doc.get("state") == "planned" and doc.get("fingerprint") and not doc.get("blockers")):
            self.blocked(doc, "the plan has blockers.")
        self.show(doc)
        if not self.yes("Apply this plan? It starts services but leaves scheduling disabled"):
            raise Stop("the plan is not applied yet.")
        doc = self.run(["apply", request, "--expected-plan", doc["fingerprint"], "--trust-local-bundle"],
                       admin=True, timeout=3660)
        if not (doc.get("ok") or doc.get("installed_config")):
            self.blocked(doc, "applying the plan did not finish.")
        self.show(doc)
        if doc.get("installed_config"):
            self.values["installed"] = doc["installed_config"]

    def installed(self) -> str:
        return self.values.get("installed") or str(Path(self.values["request"]).expanduser())

    def step_publish(self) -> None:
        doc = self.run(["repository", "plan", self.installed()], timeout=600)
        if not (doc.get("ok") and doc.get("fingerprint")):
            self.blocked(doc, "publication to your control repository has blockers.")
        self.show(doc)
        if not self.yes("Publish the reviewed engine as a pull request in this repository? It does not merge"):
            raise Stop("the engine is not published yet.")
        doc = self.run(["repository", "publish", self.installed(), "--expected-plan", doc["fingerprint"]], timeout=600)
        if not doc.get("ok"):
            self.blocked(doc, "publication did not finish.")
        self.show(doc)
        pulls = [url for url in doc.get("actions", []) if "/pull/" in url]
        for url in pulls:
            self.open_url(url)
        if not self.yes("Have you reviewed and merged the pull request in GitHub?"):
            raise Stop("merge the pull request in GitHub, then continue.")

    def step_agent_key(self) -> None:
        self.key("agent")

    def step_providers(self) -> None:
        config = self.installed()
        for family, label in (("chatgpt", "ChatGPT"), ("claude", "Claude")):
            if self.yes(f"Sign in to {label} for this fleet now?"):
                self.run(["provider", "login", family, config], admin=True, interactive=True)
        doc = self.run(["provider", "keys", config], admin=True, timeout=700)
        if not doc.get("ok"):
            self.blocked(doc, "model keys for authors and reviewers were not prepared.")
        self.show(doc)
        alias = self.text("probe_model", "A model alias to probe (sends a small request; empty to skip)")
        if alias:
            self.show(self.run(["provider", "probe", config, "--family", "gateway", "--model", alias], admin=True, timeout=700))
        self.show(self.run(["provider", "status", config], timeout=700))

    def step_activate(self) -> None:
        config = self.installed()
        self.run(["status", config, "--refresh-cluster"], admin=True, timeout=180)
        doc = self.run(["status", config], timeout=180)
        if doc.get("state") == "ready":
            self.show(doc)
            return
        if not (doc.get("can_activate") and doc.get("control_repo") and doc.get("fingerprint")):
            self.blocked(doc, "the scheduler is not ready to activate.")
        self.show(doc)
        if not self.yes(f"Start autonomous work in {doc['control_repo']}?"):
            raise Stop("the scheduler is not active yet.")
        doc = self.run(["activate", config, "--expected-plan", doc["fingerprint"]], timeout=180)
        if not doc.get("ok"):
            self.blocked(doc, "the scheduler did not activate.")
        self.show(doc)


def company_document(values: dict[str, str], found: dict) -> dict:
    """The company the desktop form's Save company sends to `bromigos business init`."""
    writers = [w.strip() for w in values["writers"].split(",") if w.strip()]
    split = lambda text: [v.strip() for v in text.split(",") if v.strip()]  # noqa: E731
    families = dict(item.partition("=")[::2] for item in split(values["families"]))
    models = {"author": writers, "gateway": f"http://fleet-gateway.fleet-{values['id']}.svc.cluster.local:4000",
              "gate": split(values["gate"]), "second_reviewer": "gateway", "second_models": split(values["reviewers"]),
              "model_families": {k.strip(): v.strip() for k, v in families.items()}}
    for family in ("gpt", "local"):
        if family in writers:
            models[f"work_{family}"] = {"model": values[f"{family}_model"], "merge": "after_review"}
    control = {"name": values["repo"], "default_branch": found.get("control_repo", {}).get("default_branch") or "main"}
    if "id" in found.get("control_repo", {}):
        control["id"] = found["control_repo"]["id"]
    github = {"org": values["org"], "control_repo": control}
    if "org_id" in found:
        github["org_id"] = found["org_id"]
    app = {"permissions": "default", "slug": values["app_slug"]}
    app.update({k: int(v) for k, v in found.get("agent_app", {}).items() if k in ("app_id", "installation_id", "bot_user_id")})
    github["agent_app"] = app
    runner = {"secret": f"local:fleet/{values['id']}-runner-app", "slug": values["runner_slug"]}
    runner.update({k: int(v) for k, v in found.get("runner_app", {}).items() if k in ("app_id", "installation_id")})
    github["runner_app"] = runner
    return {"schema": "bromigos.business/v1", "id": values["id"], "name": values["name"], "timezone": values["timezone"],
            "people": {"owners": [values["owner"]], "start_work": [values["owner"]]}, "github": github,
            "engine": {"version": values["engine"], "form": "engine"}, "models": models,
            "lab": {"profile": "lab", "broker": True, "timer": True, "lane": {"runners": 1, "memory_per_runner": "12Gi"}}}


def command(args: list[str], *, admin: bool = False, tool: bool = False, interactive: bool = False,
            timeout: int = 180, stdin: str | None = None) -> dict:
    """Run one step's command as the desktop page does, with sudo where it uses pkexec."""
    if tool:
        argv = args if args[0] == "gh" else ["bromigos", *args]
    elif admin:
        argv = ([] if os.geteuid() == 0 else ["sudo"]) + [PRIVILEGED, *args]
    else:
        argv = ["bromigos", "fleet", *args]
    if interactive:
        return {"ok": subprocess.run(argv, check=False).returncode == 0}
    argv.append("--json")
    try:   # no timeout(1) here: it would take the terminal away from sudo's password prompt
        result = subprocess.run(argv, input=stdin, stdout=subprocess.PIPE, text=True, check=False, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"{' '.join(args[:2])} took longer than {timeout} seconds."}
    except OSError as error:
        return {"ok": False, "error": f"{argv[0]} could not run: {error.strerror}"}
    try:
        doc = json.loads(result.stdout.strip().splitlines()[-1])
        return doc if isinstance(doc, dict) else {"ok": False, "error": "The command returned no result."}
    except (ValueError, IndexError):
        return {"ok": False, "error": "The command returned no result; its own messages are above."}


def main(state: Path | None = None, start: str = "", restart: bool = False) -> int:
    if not sys.stdin.isatty():
        print("bromigos fleet setup asks questions; run it in a terminal. "
              "The single commands are in bromigos fleet --help.", file=sys.stderr)
        return 2
    walk = Walk(state or state_path(), command)
    print("Fleet setup walks the same steps as Settings → Lab → Fleet setup. "
          "It shows each plan and asks before changing anything. Ctrl+C stops; running it again resumes.")
    try:
        return walk.go("cluster" if restart else start)
    except (KeyboardInterrupt, EOFError):
        walk.save()
        print("\nStopped. Run bromigos fleet setup again to continue.")
        return 130
