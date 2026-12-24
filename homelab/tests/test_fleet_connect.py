"""`bromigos fleet provider login copilot|chatgpt --company ID`: the sign-in `bromigos connect
chatgpt` and `bromigos connect copilot` hand over to (bin/bromigos-connect). The gateway pod is
the stand-in here: `providerpod.kubectl` answers with the real chart's rendered pod where it
matters, and `providerpod.execute` records the command instead of running it in a cluster.
"""
import importlib.machinery
import importlib.util
import json
import shutil
import subprocess
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from bromigos_homelab.fleetsetup import cli, providerpod, providers
from bromigos_homelab.fleetsetup.config import SetupConfig, SetupError, save
from test_fleet_providers import cluster_documents, setup  # noqa: F401 (the fixture)


@pytest.fixture
def signing_in(setup: SetupConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[providerpod.PodCommand]:  # noqa: F811
    ran: list[providerpod.PodCommand] = []
    monkeypatch.setattr(providers, "CACHE", tmp_path / "receipts")
    monkeypatch.setattr(providers, "load", lambda path: setup)
    monkeypatch.setattr(providers.os, "geteuid", lambda: 0)
    terminal = types.SimpleNamespace(isatty=lambda: True)
    # The test's own output is captured; the sign-in sees a terminal, as `bromigos connect` hands it one.
    monkeypatch.setattr(providers, "sys", types.SimpleNamespace(stdin=terminal, stdout=terminal))
    monkeypatch.setattr(providerpod, "execute", lambda config, command: ran.append(command) or "")
    return ran


def test_copilot_sign_in_runs_litellms_copilot_sign_in_on_the_account_volume(signing_in, tmp_path, capsys) -> None:
    code = cli.main(["provider", "login", "copilot", str(tmp_path / "fleet.json"), "--company", "example-co"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "Fleet: configured" in out and "Copilot is signed in" in out
    [command] = signing_in
    assert command.interactive and command.token_dir == providerpod.COPILOT_TOKEN_DIR
    assert command.token_dir.startswith(providerpod.ACCOUNTS + "/")
    assert "from litellm.llms.github_copilot.authenticator import Authenticator" in command.source
    assert "auth.get_access_token()" in command.source and "auth.get_api_key()" in command.source
    assert f"os.environ['GITHUB_COPILOT_TOKEN_DIR'] = {providerpod.COPILOT_TOKEN_DIR!r}" in command.source
    compile(command.source, "copilot-login", "exec")


def test_chatgpt_sign_in_for_the_named_company_runs_as_before(signing_in, tmp_path, capsys) -> None:
    code = cli.main(["provider", "login", "chatgpt", str(tmp_path / "fleet.json"), "--company", "example-co"])
    assert code == 0, capsys.readouterr().out
    [command] = signing_in
    assert command.source == providers.LOGIN_SOURCE and command.token_dir == providerpod.TOKEN_DIR


@pytest.mark.parametrize("family", ["chatgpt", "copilot"])
def test_another_company_is_refused_before_anything_runs(signing_in, tmp_path, capsys, family) -> None:
    code = cli.main(["provider", "login", family, str(tmp_path / "fleet.json"), "--company", "other-co"])
    out = capsys.readouterr().out
    assert code == 1
    assert "set up for the company example-co, not other-co" in out
    assert signing_in == []


def test_copilot_has_one_account(signing_in, tmp_path, capsys) -> None:
    assert cli.main(["provider", "login", "copilot", str(tmp_path / "fleet.json"), "--account", "2"]) == 1
    assert "one Copilot account" in capsys.readouterr().out
    assert signing_in == []


def test_copilot_sign_in_needs_the_whole_account_volume(setup: SetupConfig, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    # A pod whose persistent volume holds only ChatGPT's folder would lose Copilot's sign-in on restart.
    docs = cluster_documents()
    monkeypatch.setattr(providerpod, "kubectl", lambda config, args: json.dumps(docs[args[1]]))
    assert providerpod.gateway_pod(setup).name == "gateway-pod"
    with pytest.raises(SetupError, match="persistent"):
        providerpod.gateway_pod(setup, providerpod.COPILOT_TOKEN_DIR)


def test_the_real_gateway_chart_keeps_copilots_sign_in(setup: SetupConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    if not shutil.which("helm"):
        pytest.fail("helm is needed to render the gateway chart")
    chart = Path(__file__).parents[1] / "share/fleet-runtime/charts/gateway"
    values = tmp_path / "gateway-values.json"
    values.write_text(json.dumps({"workerNamespace": "fleet-example-co-workers", "modelList": [
        {"model_name": "own-writer", "litellm_params": {"model": "chatgpt/gpt-own"}}]}))
    result = subprocess.run(["helm", "template", "fleet-gateway", str(chart), "-n", "fleet-example-co", "-f", str(values)],
                            text=True, capture_output=True, timeout=30, check=True)
    deployment = next(doc for doc in yaml.safe_load_all(result.stdout) if doc["kind"] == "Deployment")
    env = {row["name"]: row.get("value") for row in deployment["spec"]["template"]["spec"]["containers"][0]["env"]}
    # LiteLLM's default Copilot folder is under HOME; the chart's HOME is the account volume.
    assert env["HOME"] == providerpod.ACCOUNTS
    docs = cluster_documents()
    deployment["metadata"]["uid"] = "deployment-1"
    docs["deployment"] = deployment
    docs["pods"]["items"][0]["spec"] = deployment["spec"]["template"]["spec"]
    monkeypatch.setattr(providerpod, "kubectl", lambda config, args: json.dumps(docs[args[1]]))
    assert providerpod.gateway_pod(setup, providerpod.COPILOT_TOKEN_DIR).name == "gateway-pod"


def load_connect():
    path = Path(__file__).parents[2] / "bin" / "bromigos-connect"
    loader = importlib.machinery.SourceFileLoader("connect_cli", str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("connect_cli", loader))
    loader.exec_module(module)
    return module


@pytest.mark.parametrize("family", ["chatgpt", "copilot"])
def test_bromigos_connect_hands_over_to_the_real_fleet_sign_in(signing_in, tmp_path, capsys, family) -> None:
    connect = load_connect()
    setup_file = tmp_path / "fleet.json"
    setup_file.write_text("{}\n")

    def fleet(command: list[str]) -> int:
        # What sudo would run: the fleet program's own command line, in this process.
        return cli.main(command[command.index("provider"):])

    assert connect.plan(family, ["--company", "example-co", "--file", str(setup_file)], run=fleet) == 0
    out = capsys.readouterr().out
    assert "Fleet: configured" in out and "plan is signed in to this computer's fleet" in out
    assert len(signing_in) == 1
    assert connect.plan(family, ["--company", "other-co", "--file", str(setup_file)], run=fleet) == 3
    assert len(signing_in) == 1


@pytest.mark.parametrize("family", ["chatgpt", "copilot"])
def test_bromigos_connects_command_is_one_the_real_fleet_program_takes(setup, tmp_path, capfd, family) -> None:  # noqa: F811
    # The real `bromigos fleet` program, in its own process, as sudo would start it: a command
    # line it couldn't parse would end in argparse's status 2, not in the refusals below.
    connect = load_connect()
    setup_file = tmp_path / "fleet.json"
    save(setup_file, setup)
    commands: list[list[str]] = []

    def fleet(command: list[str]) -> int:
        commands.append(command)
        program = command[command.index("provider") - 1]
        assert program.endswith("bromigos-fleet") and Path(program).is_file()
        return subprocess.run([sys.executable, program, *command[command.index("provider"):]], timeout=60).returncode

    with patch.object(connect.os, "geteuid", return_value=1000):
        assert connect.plan(family, ["--company", "other-co", "--file", str(setup_file)], run=fleet) == 3
        out, err = capfd.readouterr()
        assert "set up for the company example-co, not other-co" in out + err
        # The right company gets past that check; outside root the real program stops at sudo.
        assert connect.plan(family, ["--company", "example-co", "--file", str(setup_file)], run=fleet) == 3
        out, err = capfd.readouterr()
        assert "require sudo" in out + err and "not other-co" not in out + err
    assert [c[0] for c in commands] == ["sudo", "sudo"]
