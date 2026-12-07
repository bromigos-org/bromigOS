"""Install the pinned Kata release on the explicitly selected local K3s node."""
import hashlib
import json
import platform
import re
import shutil
import stat
from pathlib import Path

from .config import SetupConfig, SetupError
from .operations import kubectl
from .release import Chart
from .workers import RUNTIME_CLASS

ARCHIVE_SHA256 = 'eab4e1e75c344d828c932309607014248688fd2e3b76c8e1a57701a93af2d637'


def assets() -> Path:
    source = Path(__file__).resolve().parents[3] / 'share/fleet-runtime'
    return source if source.is_dir() else Path('/usr/share/bromigos/homelab/fleet-runtime')


def compile_chart(destination: Path) -> list[str]:
    source = assets()
    archive = source / 'charts/kata-deploy-4.4.0.tgz'
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise SetupError('The shipped Kata chart failed its integrity check.')
    shutil.copyfile(archive, destination / 'charts/kata-deploy-4.4.0.tgz')
    shutil.copyfile(source / 'kata-values.json', destination / 'kata.json')
    values = json.loads((source / 'kata-values.json').read_text())
    return [values['image']['reference'], values['kubectlImage']['reference'], values['job']['dispatcherImage']['reference']]


def validate_chart(chart: Chart) -> None:
    if chart.resource.name != 'fleet-kata' or chart.resource.namespace != 'kube-system':
        raise SetupError('Kata bootstrap must use the fixed system release.')
    if not chart.path.is_file() or hashlib.sha256(chart.path.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise SetupError('Kata bootstrap chart differs from the shipped, verified release.')
    if json.loads(chart.values.read_text()) != json.loads((assets() / 'kata-values.json').read_text()):
        raise SetupError('Kata bootstrap settings differ from the shipped, reviewed configuration.')


def host_ready() -> None:
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        raise SetupError('This Kata bootstrap supports Linux x86-64 machines only.')
    try:
        if not stat.S_ISCHR(Path('/dev/kvm').stat().st_mode):
            raise SetupError('KVM is unavailable; enable hardware virtualisation before installing workers.')
    except OSError as error:
        raise SetupError('KVM is unavailable; enable hardware virtualisation before installing workers.') from error


def cluster_ready(config: SetupConfig) -> None:
    host_ready()
    try:
        nodes = json.loads(kubectl(config, ['get', 'nodes', '-o', 'json']))['items']
        if len(nodes) != 1:
            raise SetupError('Automatic Kata bootstrap requires a single-node local K3s cluster.')
        info = nodes[0]['status']['nodeInfo']
        match = re.fullmatch(r'containerd://(\d+)\.(\d+)\..+', info['containerRuntimeVersion'])
        if info['architecture'] != 'amd64' or info['operatingSystem'] != 'linux' or not match or tuple(map(int, match.groups())) < (2, 3):
            raise SetupError('Kata 4.4 needs Linux amd64 and containerd 2.3 or newer; update the selected K3s installation first.')
    except (ValueError, KeyError, TypeError) as error:
        raise SetupError('Cannot verify the selected node for Kata bootstrap.') from error


def runtime_ready(config: SetupConfig) -> None:
    try:
        runtime = json.loads(kubectl(config, ['get', 'runtimeclass', RUNTIME_CLASS, '-o', 'json']))
        nodes = json.loads(kubectl(config, ['get', 'nodes', '-o', 'json']))['items']
        if runtime.get('handler') != RUNTIME_CLASS or len(nodes) != 1:
            raise SetupError('The expected Kata runtime handler was not installed.')
        node = nodes[0]
        ready = any(row.get('type') == 'Ready' and row.get('status') == 'True' for row in node['status'].get('conditions', []))
        if node['metadata'].get('labels', {}).get('katacontainers.io/kata-runtime') != 'true' or not ready:
            raise SetupError('Kata installation or the container runtime restart has not completed; workers were not installed.')
    except (ValueError, KeyError, TypeError) as error:
        raise SetupError('Cannot verify completed Kata installation.') from error


def reusable(config: SetupConfig, chart: Chart) -> bool:
    """Never rerun the shared containerd installer for another company."""
    from .operations import helm
    validate_chart(chart)
    try:
        releases = json.loads(helm(config, ['list', '--namespace', 'kube-system', '--filter', '^fleet-kata$', '-o', 'json']))
        if not releases:
            existing = kubectl(config, ['get', 'runtimeclass', RUNTIME_CLASS, '--ignore-not-found', '-o', 'json'])
            if existing.strip():
                raise SetupError('A Kata runtime already exists outside the reviewed fleet-kata release; review its ownership before installation.')
            return False
        if len(releases) != 1 or releases[0].get('status') != 'deployed' or releases[0].get('chart') != 'kata-deploy-4.4.0':
            raise SetupError('The existing shared Kata release needs a separately reviewed update; it will not be replaced during company setup.')
        values = json.loads(helm(config, ['get', 'values', 'fleet-kata', '--namespace', 'kube-system', '-o', 'json']))
        if values != json.loads(chart.values.read_text()):
            raise SetupError('Existing Kata settings differ from this runtime; review the shared cluster update before adding a company.')
        runtime_ready(config)
        return True
    except (ValueError, KeyError, TypeError) as error:
        raise SetupError('The existing shared Kata installation could not be verified.') from error
