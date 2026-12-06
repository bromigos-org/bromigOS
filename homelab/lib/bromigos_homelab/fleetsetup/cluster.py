"""Guide the existing local provisioner through a first-machine K3s install."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import shutil
import signal
import sys
from pathlib import Path

from bromigos_homelab import localprovision, secretstore

from .bootstrap import host_ready
from .config import SetupError
from .result import Result

KUBECONFIG = Path('/etc/rancher/k3s/k3s.yaml')


def _request() -> dict:
    host_ready()
    if Path('/etc/systemd/system/k3s-agent.service').exists():
        raise SetupError('This computer already joins another cluster; fleet setup will not replace that membership.')
    request = localprovision.build_plan(selected=['k3s'], lab='new', roles=['lab-node'])
    request['existing_cluster'] = KUBECONFIG.is_file()
    return request


def _digest(request: dict) -> str:
    return hashlib.sha256(json.dumps({'version': localprovision.K3S_VERSION, 'items': request['items'],
                                     'settings': request['settings'], 'packages': ['helm', 'github-cli'], 'existing_cluster': request.get('existing_cluster', False)}, sort_keys=True).encode()).hexdigest()


def _tools_ready() -> bool:
    return all(shutil.which(name, path='/usr/bin:/bin') for name in ('helm', 'gh'))


def plan() -> Result:
    if KUBECONFIG.is_file() and _tools_ready():
        return Result(True, 'configured', actions=('Local K3s is already installed; fleet apply will check its runtime compatibility.',))
    request = _request()
    problems = tuple(request['problems'])
    actions = (('Preserve the installed local cluster and install missing command-line tools.',) if request.get('existing_cluster') else (
        f'Install K3s {localprovision.K3S_VERSION} on this computer using the existing lab provisioner.',
        'Download the upstream K3s installer and start k3s.service; the local API uses ports 6443 and 10250.'))
    actions += ('Install Helm and the GitHub CLI from the operating system package repository.',
                'Kata isolation is installed separately by the reviewed fleet runtime plan.')
    return Result(not problems, 'blocked' if problems else 'planned', problems, fingerprint=_digest(request), actions=actions)



def _expired(signum, frame) -> None:
    raise SetupError('Local K3s provisioning exceeded 20 minutes; inspect bromigos lab provision status before retrying.')


def apply(expected: str) -> Result:
    if os.geteuid() != 0:
        raise SetupError('Installing the local cluster needs administrator privileges.')
    if KUBECONFIG.is_file() and _tools_ready():
        return plan()
    request = _request()
    if request['problems'] or not expected or _digest(request) != expected:
        raise SetupError('The cluster plan changed or has blockers; review it again before installing.')
    previous = signal.signal(signal.SIGALRM, _expired)
    signal.alarm(1200)
    try:
        with contextlib.redirect_stdout(sys.stderr), open('/run/bromigos-fleet.lock', 'a', encoding='utf-8') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise SetupError('Another fleet installation is in progress.') from error
            host = localprovision.Host(request)
            localprovision.pacman(host, ['helm', 'github-cli'])
            outcome = 0 if request.get('existing_cluster') else localprovision.Runner(host, wait=60).run()
        if outcome:
            return Result(False, 'degraded', ('K3s provisioning did not complete; inspect the local provisioner output and retry.',))
        return Result(True, 'configured', actions=('Local K3s installation completed. Choose the runtime release and review its fleet plan.',))
    except (localprovision.ProvisionError, secretstore.SecretError) as error:
        raise SetupError(str(error)) from error
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def add_parser(commands) -> None:
    parser = commands.add_parser('cluster', help='Review and install local K3s through the existing lab provisioner')
    operations = parser.add_subparsers(dest='cluster_operation', required=True)
    for operation in ('plan', 'apply'):
        command = operations.add_parser(operation)
        command.add_argument('--json', action='store_true')
        if operation == 'apply':
            command.add_argument('--expected-plan', required=True)


def run(args: argparse.Namespace) -> Result:
    match args.cluster_operation:
        case 'plan':
            return plan()
        case 'apply':
            return apply(args.expected_plan)
        case _:
            raise SetupError('Unknown cluster operation.')
