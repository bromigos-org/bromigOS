"""`bromigos fleet setup`: the desktop page's steps in order, fingerprints carried, resumable."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from bromigos_homelab.fleetsetup import guided

FOUND = {"owner": "octo-owner", "org_id": "11", "control_repo": {"id": "22", "default_branch": "trunk"},
         "agent_app": {"app_id": "33", "installation_id": "44", "bot_user_id": "55"},
         "runner_app": {"slug": "example-runner", "app_id": "66", "installation_id": "77"}}


class Fake:
    """The commands a run made, and each one's scripted answer."""

    def __init__(self, tmp: Path) -> None:
        self.calls: list[tuple[list[str], dict]] = []
        self.tmp = tmp

    def __call__(self, args: list[str], **options) -> dict:
        self.calls.append((args, options))
        key = " ".join(args[:2])
        if args[:2] == ["repository", "app-links"]:
            return {"ok": True, "actions": ["https://github.com/new-app", "https://github.com/install", "settings", "note"]}
        return {
            "cluster plan": {"ok": True, "state": "planned", "fingerprint": "cluster-fp", "actions": ["Install K3s."]},
            "cluster apply": {"ok": True, "state": "configured"},
            "business discover": {"ok": True, "identity": FOUND},
            "releases": {"ok": True, "versions": ["0.1.0"]},
            "business init": {"ok": True, "status": "ready", "path": str(self.tmp / "company.yaml")},
            "github-app check": {"ok": True, "fingerprint": f"{args[-1]}-key-fp", "control_repo": "example/control"},
            "github-app import-runner": {"ok": True},
            "github-app publish-agent": {"ok": True},
            "prepare " + str(self.tmp / "company.yaml"): {"ok": True, "bundle_path": str(self.tmp / "runtime")},
            "init " + str(self.tmp / "fleet.json"): {"ok": True, "state": "configured"},
            "plan " + str(self.tmp / "fleet.json"): {"ok": True, "state": "planned", "fingerprint": "plan-fp"},
            "apply " + str(self.tmp / "fleet.json"): {"ok": True, "state": "starting", "installed_config": "/etc/bromigos/fleets/example.json"},
            "repository plan": {"ok": True, "fingerprint": "repo-fp", "control_repo": "example/control"},
            "repository publish": {"ok": True, "actions": ["https://github.com/example/control/pull/1"]},
            "provider keys": {"ok": True},
            "provider status": {"ok": True},
            "status /etc/bromigos/fleets/example.json": {"ok": False, "state": "degraded", "can_activate": True,
                                                        "control_repo": "example/control", "fingerprint": "status-fp"},
            "activate /etc/bromigos/fleets/example.json": {"ok": True, "state": "starting"},
        }.get(key, {"ok": False, "error": f"unexpected {key}"})

    def find(self, *prefix: str) -> tuple[list[str], dict]:
        return next(call for call in self.calls if call[0][:len(prefix)] == list(prefix))


@pytest.fixture(autouse=True)
def no_screen(monkeypatch: pytest.MonkeyPatch) -> None:
    """GitHub pages are printed, never opened in a browser, during tests."""
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)


def walk(tmp: Path, answers: list[str]) -> tuple[guided.Walk, Fake, list[str]]:
    fake, said = Fake(tmp), []
    queue = iter(answers)
    return guided.Walk(tmp / "state.json", fake, ask=lambda _q: next(queue), say=said.append), fake, said


def answers(tmp: Path) -> list[str]:
    return [str(tmp / "company.yaml"), "example", "control", "example-agent", "example-runner",
            "n", "n",       # GitHub pages: already created and installed
            "n",            # GitHub sign-in: already signed in
            "example", "Example Co", "", "", "", "claude,gpt", "gpt-writer", "", "gate", "review", "gate=gpt,review=gpt"]


def full(tmp: Path) -> list[str]:
    return ["y",                                                         # install the cluster
            *answers(tmp),
            str(tmp / "runner.pem"), "y",                                # runner key
            "", str(tmp / "runtime-out"),                                # runtime
            str(tmp / "fleet.json"), "", "",                             # request, kubeconfig, context
            "y", "y",                                                    # trust, apply
            "y", "y",                                                    # publish, merged
            str(tmp / "agent.pem"), "y",                                 # agent keys
            "n", "n", "",                                                # provider sign-ins, no probe
            "y"]                                                         # activate


def test_walk_reaches_activate_carrying_each_fingerprint(tmp_path: Path) -> None:
    run, fake, said = walk(tmp_path, full(tmp_path))
    assert run.go() == 0
    assert fake.find("cluster", "apply") == (["cluster", "apply", "--expected-plan", "cluster-fp"], {"admin": True, "timeout": 1500})
    runner = fake.find("github-app", "import-runner")
    assert runner[0][-2:] == ["--expected-plan", "runner-key-fp"] and runner[1]["admin"]
    agent = fake.find("github-app", "publish-agent")
    assert agent[0][-2:] == ["--expected-plan", "agent-key-fp"] and not agent[1]["admin"]
    assert fake.find("init")[0][4:6] == ["--runtime-bundle", str(tmp_path / "runtime")]
    assert fake.find("apply")[0][2:4] == ["--expected-plan", "plan-fp"] and fake.find("apply")[1]["admin"]
    assert fake.find("repository", "publish")[0][2:] == ["/etc/bromigos/fleets/example.json", "--expected-plan", "repo-fp"]
    assert fake.find("activate")[0] == ["activate", "/etc/bromigos/fleets/example.json", "--expected-plan", "status-fp"]
    assert "Fleet setup is complete" in said[-1]
    saved = json.loads((tmp_path / "state.json").read_text())
    assert saved["done"] == [name for name, _ in guided.STEPS]
    assert (tmp_path / "state.json").stat().st_mode & 0o777 == 0o600


def test_declining_pauses_and_the_next_run_resumes_at_that_step(tmp_path: Path) -> None:
    first, fake, said = walk(tmp_path, full(tmp_path)[:28] + ["n"])     # trust yes, apply no
    assert first.go() == 1
    assert "the plan is not applied yet" in "\n".join(said)
    assert not any(call[0][0] == "apply" for call in fake.calls)
    second, fake, _ = walk(tmp_path, ["y", "y", *full(tmp_path)[29:]])
    assert second.go() == 0
    assert fake.calls[0][0][0] == "plan"                                 # earlier steps are not repeated
    assert second.values["company"] == str(tmp_path / "company.yaml")


def test_from_step_keeps_earlier_answers_as_defaults(tmp_path: Path) -> None:
    first, _, _ = walk(tmp_path, full(tmp_path))
    assert first.go() == 0
    again, fake, _ = walk(tmp_path, ["", "", "", "", "", "y", "y", "y", "y", "", "y", "n", "n", "", "y"])
    assert again.go("runtime") == 0
    assert fake.calls[0][0][:4] == ["prepare", str(tmp_path / "company.yaml"), "--out", str(tmp_path / "runtime-out")]
    assert fake.find("github-app", "check")[0][3:5] == ["--key-file", str(tmp_path / "agent.pem")]


def test_blocked_cluster_stops_before_any_change(tmp_path: Path) -> None:
    run, fake, said = walk(tmp_path, [])
    run.run = lambda args, **_: {"ok": False, "state": "blocked", "blockers": ["Enable hardware virtualization."]}
    assert run.go() == 1
    assert "  Enable hardware virtualization." in said
    assert json.loads((tmp_path / "state.json").read_text())["done"] == []


def test_company_document_is_the_desktop_form_shape() -> None:
    values = {"id": "example", "name": "Example Co", "owner": "octo-owner", "timezone": "UTC", "engine": "0.1.0",
              "writers": "claude, gpt", "gpt_model": "gpt-writer", "local_model": "", "gate": "gate",
              "reviewers": "review", "families": "gate=gpt, review=gpt", "org": "example", "repo": "control",
              "app_slug": "example-agent", "runner_slug": "example-runner"}
    doc = guided.company_document(values, FOUND)
    assert doc["github"]["agent_app"] == {"permissions": "default", "slug": "example-agent", "app_id": 33,
                                          "installation_id": 44, "bot_user_id": 55}
    assert doc["github"]["runner_app"] == {"secret": "local:fleet/example-runner-app", "slug": "example-runner",
                                           "app_id": 66, "installation_id": 77}
    assert doc["github"]["control_repo"] == {"name": "control", "default_branch": "trunk", "id": "22"}
    assert doc["models"]["gateway"] == "http://fleet-gateway.fleet-example.svc.cluster.local:4000"
    assert doc["models"]["model_families"] == {"gate": "gpt", "review": "gpt"}
    assert doc["models"]["work_gpt"] == {"model": "gpt-writer", "merge": "after_review"}
    assert "work_local" not in doc["models"]


def test_cli_setup_needs_a_terminal(tmp_path: Path) -> None:
    binary = Path(__file__).resolve().parents[1] / "bin" / "bromigos-fleet"
    result = subprocess.run([sys.executable, str(binary), "setup", "--state", str(tmp_path / "s.json")],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    assert result.returncode == 2 and "run it in a terminal" in result.stderr
    assert not (tmp_path / "s.json").exists()


def test_first_run_offers_it_only_with_the_fleet_tools(tmp_path: Path) -> None:
    import bromigos_firstrun as F
    tool, pending = tmp_path / "bromigos-fleet", tmp_path / "setup-pending"
    assert F.fleet_setup_offer(str(tool), str(pending)) is None
    tool.touch()
    command, words, _icon, asked = F.fleet_setup_offer(str(tool), str(pending))
    assert command == "bromigos fleet setup" and not asked
    pending.touch()
    assert F.fleet_setup_offer(str(tool), str(pending))[3] is True
