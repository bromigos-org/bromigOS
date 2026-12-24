"""Machine-readable setup operations used by both installer and desktop."""
import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from bromigos_homelab.business.manifest import ManifestError

from . import channel, cluster, githubaccounts, providers, repository
from .config import DEFAULT_CONFIG, SetupConfig, SetupError, load, relay_address, save, set_relay
from .guided import STEPS, main as guided
from .health import refresh_cluster, status
from .result import Result
from .runtime import apply, plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bromigos fleet", description="Set up and inspect your own local coding fleet.")
    commands = parser.add_subparsers(dest="command", required=True)
    providers.add_parser(commands)
    githubaccounts.add_parser(commands)
    cluster.add_parser(commands)
    channel.add_parser(commands)
    repository.add_parser(commands)
    commands.add_parser('releases', help='List OS-pinned public runtime versions').add_argument('--json', action='store_true')
    guide = commands.add_parser("setup", help="Walk the whole setup in this terminal, step by step; resumes where it stopped")
    guide.add_argument("--from", dest="start", choices=[name for name, _ in STEPS], default="",
                       help="Start again at this step, keeping earlier answers as defaults")
    guide.add_argument("--restart", action="store_true", help="Start again at the first step")
    guide.add_argument("--state", type=Path, default=None, help="Where progress is kept (default ~/.local/state/bromigos/fleet-setup.json)")
    guide.add_argument("--relay-url", default=None, metavar="URL",
                       help="Point the fleet's event endpoint at your own events relay (https://<host>) and stop; asks nothing")
    guide.add_argument("--request", type=Path, default=DEFAULT_CONFIG, metavar="FILE",
                       help=f"The setup request --relay-url changes (default {DEFAULT_CONFIG})")
    guide.add_argument("--json", action="store_true", help="With --relay-url, print the result as JSON")
    bundle_parser = commands.add_parser("bundle", help="Compile a locally reviewed runtime bundle; no public release is fetched")
    bundle_parser.add_argument("company", type=Path)
    bundle_parser.add_argument("--settings", type=Path, required=True)
    bundle_parser.add_argument("--out", type=Path, required=True)
    bundle_parser.add_argument("--json", action="store_true")
    init = commands.add_parser("init", help="Save a setup request; this does not start services")
    init.add_argument("file", type=Path)
    init.add_argument("--company-manifest", required=True, type=Path)
    init.add_argument("--runtime-bundle", required=True, type=Path)
    init.add_argument("--kubeconfig", type=Path, default=Path("/etc/rancher/k3s/k3s.yaml"))
    init.add_argument("--context", default="default")
    init.add_argument("--relay-url", default="", metavar="URL", help="Your own events relay (https://<host>); optional")
    init.add_argument("--json", action="store_true")
    for verb in ("plan", "apply", "status", "activate"):
        command = commands.add_parser(verb)
        command.add_argument("file", nargs="?", type=Path, default=DEFAULT_CONFIG)
        command.add_argument("--json", action="store_true")
        if verb in ("apply", "activate"):
            command.add_argument("--expected-plan", default="")
        if verb == "status":
            command.add_argument("--refresh-cluster", action="store_true")
        if verb in ("plan", "apply"):
            command.add_argument("--trust-local-bundle", action="store_true",
                                 help="Trust the reviewed company settings and compiled runtime, including bundles prepared from the verified public catalog")
    args = parser.parse_args(argv)
    if args.command == "setup" and args.relay_url is None:
        return guided(args.state, args.start, args.restart)
    try:
        match args.command:
            case "setup":
                result = point_relay(args.request, args.relay_url)
            case "repository":
                result = repository.run(args)
            case "releases":
                result = channel.list_releases()
            case "prepare":
                result = channel.prepare(args.company, args.out, args.local_endpoint)
            case "bundle":
                from .bundle import Build, build
                release_path = build(Build(args.company, args.settings, args.out))
                result = Result(True, "configured", actions=(f"Local bundle compiled at {release_path}; review it before administrator apply.",))
            case "cluster":
                result = cluster.run(args)
            case "github-app":
                result = githubaccounts.run(args)
            case "provider":
                result = providers.run(args)
            case "init":
                save(args.file, SetupConfig(args.company_manifest, args.runtime_bundle, args.kubeconfig, args.context,
                                            relay_address(args.relay_url) if args.relay_url else ""))
                result = Result(True, "configured")
            case "plan":
                result = plan(load(args.file), args.trust_local_bundle)
            case "apply":
                result = apply(load(args.file), args.trust_local_bundle, args.expected_plan)
            case "activate":
                from .scheduler import activate
                result = activate(load(args.file), args.expected_plan)
            case "status":
                result = (refresh_cluster(load(args.file)) if args.refresh_cluster else status(load(args.file))) if args.file.exists() else Result(False, "not-configured", ("No fleet setup request has been installed.",))
            case _:
                parser.error("Unknown operation")
    except (SetupError, OSError, ManifestError) as error:
        result = Result(False, "blocked", (str(error) if isinstance(error, (SetupError, ManifestError)) else "Cannot access the setup files.",))
    if args.json:
        print(json.dumps(asdict(result)))
    else:
        print(f"Fleet: {result.state}")
        for blocker in result.blockers:
            print(f"  {blocker}")
        for service in result.services:
            print(f"  {service.name}: {service.state}")
        for action in result.actions:
            print(f"  {action}")
        if result.relay:
            print(f"  Events relay {result.relay.url}: {result.relay.state}")
        if result.fingerprint:
            print(f"  Review fingerprint: {result.fingerprint}")
    return 0 if result.ok else 1


def point_relay(request: Path, address: str) -> Result:
    """`fleet setup --relay-url`: the request's event endpoint becomes this relay, reviewed at the next plan."""
    address = relay_address(address)
    if not request.exists():
        return Result(False, "not-configured", (f"No fleet setup request at {request}; run bromigos fleet setup first, or name it with --request.",))
    if not os.access(request, os.W_OK) or not os.access(request.parent, os.W_OK):
        return Result(False, "blocked", (f"Changing {request} needs administrator privileges: sudo bromigos-fleet setup --relay-url {address}.",))
    saved = set_relay(request, address)
    return Result(True, "configured", actions=(
        f"Event endpoint: {saved}.",
        f"Review and apply it: bromigos fleet plan {request} --trust-local-bundle, then apply with its fingerprint.",
        "bromigos fleet status shows whether the relay answers there."))


if __name__ == "__main__":
    sys.exit(main())
