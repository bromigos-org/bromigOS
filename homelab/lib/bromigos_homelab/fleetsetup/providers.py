import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from ..business import manifest
from . import gatewaykeys, providerclaude, providerpod, providerprobe
from .binding import gateway
from .config import DEFAULT_CONFIG, SetupConfig, SetupError, load
from .result import Result, Service
from .snapshot import fingerprint

CACHE: Final = Path("/var/lib/bromigos/fleet/providers")
MAX_AGE: Final = 900
LOGIN_SOURCE: Final = """import logging, os, sys
logging.disable(logging.CRITICAL)
sys.excepthook = lambda *args: print('Account login failed; provider details omitted.', file=sys.stderr)
os.umask(0o077)
from litellm.llms.chatgpt.authenticator import Authenticator
auth = Authenticator()
auth.get_access_token()
os.chmod(auth.auth_file, 0o600)
"""
# LiteLLM's GitHub Copilot sign-in (the pinned image's litellm/llms/github_copilot/authenticator.py):
# get_access_token() keeps a token it already has or runs GitHub's device-code sign-in and
# writes access-token; get_api_key() trades it for Copilot's own key (api-key.json), which
# GitHub refuses for an account without a Copilot plan, so a finished run is a working plan.
COPILOT_LOGIN_SOURCE: Final = f"""import logging, os, sys
logging.disable(logging.CRITICAL)
sys.excepthook = lambda *args: print('Account login failed; provider details omitted.', file=sys.stderr)
os.umask(0o077)
os.environ['GITHUB_COPILOT_TOKEN_DIR'] = {providerpod.COPILOT_TOKEN_DIR!r}
from litellm.llms.github_copilot.authenticator import Authenticator
auth = Authenticator()
auth.get_access_token()
auth.get_api_key()
os.chmod(auth.access_token_file, 0o600)
os.chmod(auth.api_key_file, 0o600)
"""


@dataclass(frozen=True, slots=True)
class ProbeTarget:
    family: str
    model: str
    account: int = 1
    protocol: str = providerprobe.PROTOCOL
    role: str = "review"


def required(config: SetupConfig) -> tuple[ProbeTarget, ...]:
    company = manifest.load(config.company_manifest)
    models = company["models"]
    aliases = set(models["gate"]) | set(models.get("second_models", []))
    if models.get("prefilter"):
        aliases.add(models["prefilter"])
    result = {ProbeTarget("gateway", model) for model in aliases}
    for family, key in (("gpt", "work_gpt"), ("local", "work_local")):
        if family in models["author"]:
            protocol = providerprobe.RESPONSES if family == "gpt" else providerprobe.PROTOCOL
            for model in [models[key]["model"], *models[key].get("fallback_models", [])]:
                result.add(ProbeTarget("gateway", model, protocol=protocol, role="author"))
    if "claude" in models["author"] or models["second_reviewer"] == "claude":
        accounts = providerclaude.configured(company["id"]) or (1,)
        for number in accounts:
            if f"claude_{number}" not in company["accounts"]["exclude"]:
                result.add(ProbeTarget("claude", models["agent_model"] or "default", number, "claude-auth-v1"))
    return tuple(sorted(result, key=lambda target: (target.family, target.model, target.protocol, target.account, target.role)))


def identity(config: SetupConfig, target: ProbeTarget) -> dict[str, str | int]:
    endpoint = gateway(manifest.load(config.company_manifest))
    return {"fingerprint": fingerprint(config), "family": target.family, "model": target.model,
            "account": target.account, "endpoint": endpoint,
            "protocol": target.protocol, "role": target.role}


def receipt_path(identity: dict[str, str | int]) -> Path:
    return CACHE / (hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest() + ".json")


def record(config: SetupConfig, target: ProbeTarget) -> None:
    if os.geteuid() != 0:
        raise SetupError("Saving provider readiness requires administrator privileges.")
    values = identity(config, target)
    CACHE.mkdir(parents=True, exist_ok=True, mode=0o755)
    with tempfile.NamedTemporaryFile(mode="w", dir=CACHE, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump({**values, "checked_at": time.time(), "ok": True}, stream)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.chmod(0o644)
    temporary.replace(receipt_path(values))


def status(config: SetupConfig) -> Result:
    blockers = []
    company = manifest.load(config.company_manifest)
    accounts = providerclaude.configured(company['id'])
    if accounts and accounts != tuple(range(1, max(accounts) + 1)):
        blockers.append('Claude account numbers have a gap; configure consecutive accounts from 1 so the planner can use them.')
    services = []
    claude_states = []
    for target in required(config):
        values = identity(config, target)
        path = receipt_path(values)
        try:
            stat = path.stat()
            receipt = json.loads(path.read_text())
            ready = (not path.is_symlink() and stat.st_uid == 0 and not stat.st_mode & 0o022
                     and receipt.get("ok") is True and all(receipt.get(k) == v for k, v in values.items())
                     and 0 <= time.time() - receipt["checked_at"] <= MAX_AGE)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            ready = False
        services.append(Service(f"provider:{target.family}:{target.model}:{target.account}:{target.protocol}:{target.role}", "ready" if ready else "unknown"))
        if target.family == "claude":
            claude_states.append(ready)
        elif not ready:
            blockers.append(f"Probe {target.family} model {target.model} explicitly; no current verified receipt is available.")
    company_models = manifest.load(config.company_manifest)["models"]
    if ("claude" in company_models["author"] or company_models["second_reviewer"] == "claude") and not any(claude_states):
        blockers.append("Probe at least one configured Claude account; no current verified account is available.")
    return Result(not blockers, "degraded" if blockers else "ready", tuple(blockers), tuple(services))


def run(args: argparse.Namespace) -> Result:
    config = load(args.file)
    gateway(manifest.load(config.company_manifest))
    if args.operation == "keys":
        return gatewaykeys.reconcile(config)
    if args.operation == "status":
        return status(config)
    company = manifest.load(config.company_manifest)
    wanted = getattr(args, "company", "") or ""
    if wanted and wanted != company["id"]:
        raise SetupError(f"This machine's fleet is set up for the company {company['id']}, not {wanted}; nothing was signed in.")
    if os.geteuid() != 0:
        raise SetupError("Provider sign-in and explicit probes require sudo on this machine.")
    if (args.family != "claude" and args.account != 1) or not 1 <= args.account <= 99:
        raise SetupError("Choose Claude account 1–99; this gateway has exactly one ChatGPT account and one Copilot account (1).")
    if args.operation == "login":
        if args.family == "claude" and any(number not in providerclaude.configured(company["id"]) for number in range(1, args.account)):
            raise SetupError("Sign in to Claude accounts in order starting at 1; the planner uses consecutive account numbers.")
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise SetupError("Provider sign-in needs your interactive terminal; device codes are never captured in JSON or logs.")
        if args.family == "copilot":
            # No model of the company manifest uses Copilot yet, so there is no readiness check to clear.
            providerpod.execute(config, providerpod.PodCommand(COPILOT_LOGIN_SOURCE, interactive=True,
                                                               token_dir=providerpod.COPILOT_TOKEN_DIR))
            return Result(True, "configured", services=(Service("provider:copilot", "signed-in"),), actions=(
                "Copilot is signed in on the gateway's account storage; the company manifest does not route models to Copilot yet.",))
        family = "gateway" if args.family == "chatgpt" else "claude"
        for target in required(config):
            if target.family == family:
                receipt_path(identity(config, ProbeTarget(family, target.model, args.account, target.protocol, target.role))).unlink(missing_ok=True)
        if args.family == "chatgpt":
            providerpod.execute(config, providerpod.PodCommand(LOGIN_SOURCE, interactive=True))
        else:
            providerclaude.login(company["id"], args.account)
            providerclaude.project(config, args.account)
        return Result(True, "configured", actions=("Run an explicit provider probe to verify this account and model.",))
    family = "claude" if args.family == "claude" else "gateway"
    model = args.model or (company["models"]["agent_model"] or "default" if family == "claude" else "")
    targets = sorted({ProbeTarget(family, model, args.account, item.protocol, item.role) for item in required(config)
                      if item.family == family and item.model == model}, key=lambda item: (item.protocol, item.role))
    if not targets:
        raise SetupError("Choose a model selected by the company manifest before probing it.")
    for target in targets:
        if family == "claude":
            providerclaude.probe(company["id"], args.account, model)
        else:
            api_key = gatewaykeys.projected_key(config, target.role)
            source = Path(providerprobe.__file__).read_text()
            payload = json.dumps({"endpoint": "http://127.0.0.1:4000/v1", "model": model, "protocol": target.protocol, "api_key": api_key})
            result = providerpod.execute(config, providerpod.PodCommand(source, data=payload))
            try:
                verified = json.loads(result)
            except ValueError as error:
                raise SetupError("Gateway probe returned an invalid verification receipt.") from error
            if verified != {"ok": True, "protocol": target.protocol}:
                raise SetupError("Gateway model did not pass the tool-call probe; raw provider output is omitted.")
        record(config, target)
    return Result(True, "ready", services=(Service(f"provider:{family}:{model}", "ready"),))


def add_parser(commands: argparse._SubParsersAction) -> None:
    provider = commands.add_parser("provider", help="Sign in to your own providers and explicitly verify models")
    operations = provider.add_subparsers(dest="operation", required=True)
    keys = operations.add_parser("keys", help="Install separate gateway keys restricted to the company's selected models")
    keys.add_argument("file", nargs="?", type=Path, default=DEFAULT_CONFIG)
    keys.add_argument("--json", action="store_true")
    login = operations.add_parser("login", help="Interactive account sign-in; does not run a model probe")
    login.add_argument("family", choices=("chatgpt", "claude", "copilot"))
    login.add_argument("file", nargs="?", type=Path, default=DEFAULT_CONFIG)
    login.add_argument("--account", type=int, default=1)
    login.add_argument("--company", default="", help="Refuse unless this machine's fleet is set up for this company id")
    login.set_defaults(json=False)
    probe_parser = operations.add_parser("probe", help="Explicit model call; uses the provider account's quota")
    probe_parser.add_argument("file", nargs="?", type=Path, default=DEFAULT_CONFIG)
    probe_parser.add_argument("--family", choices=("chatgpt", "local", "gateway", "claude"), required=True)
    probe_parser.add_argument("--model", default="")
    probe_parser.add_argument("--account", type=int, default=1)
    probe_parser.add_argument("--json", action="store_true")
    status_parser = operations.add_parser("status", help="Read cached verification; never calls a model")
    status_parser.add_argument("file", nargs="?", type=Path, default=DEFAULT_CONFIG)
    status_parser.add_argument("--json", action="store_true")
