"""Acquire only the runtime sources pinned by the installed operating system."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from ..business import manifest, render_github
from ..business.render_lab import LabSite
from .binding import gateway
from .bootstrap import assets
from .bundle import Build, build
from .config import SetupError
from .result import Result

POSTGRES = 'postgres:17.11-alpine@sha256:eee6c6e1b0894fa4fe0075eb054af9fd1cf39a35321c2d4110626cfe506411fb'
MAX_ARCHIVE = 128 * 1024 * 1024


def catalog() -> list[dict]:
    try:
        data = json.loads((assets() / 'channel.json').read_text())
        if set(data) != {'schema', 'releases'} or data['schema'] != 'bromigos.fleet-channel/v1' or not isinstance(data['releases'], list):
            raise ValueError
        versions = set()
        for entry in data['releases']:
            if set(entry) != {'version', 'repository', 'archive_url', 'archive_sha256', 'source_commit', 'images'}:
                raise ValueError
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', entry['version']) or entry['version'] in versions:
                raise ValueError
            versions.add(entry['version'])
            if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', entry['repository']):
                raise ValueError
            if not re.fullmatch(r'[a-f0-9]{64}', entry['archive_sha256']) or not re.fullmatch(r'[a-f0-9]{40}', entry['source_commit']):
                raise ValueError
            url = urlsplit(entry['archive_url'])
            if url.scheme != 'https' or url.hostname not in {'github.com', 'codeload.github.com'} or url.username or url.password or url.fragment:
                raise ValueError
            if set(entry['images']) not in ({'sessions', 'broker'}, {'sessions', 'broker', 'lead'}) or any(not re.fullmatch(r'ghcr.io/[a-z0-9_./:-]+@sha256:[a-f0-9]{64}', image) for image in entry['images'].values()):
                raise ValueError
        return data['releases']
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise SetupError('The installed runtime release catalog is invalid; update the operating system package.') from error


def list_releases() -> Result:
    versions = tuple(entry['version'] for entry in catalog())
    return Result(bool(versions), 'configured' if versions else 'blocked',
                  () if versions else ('No verified public runtime release is installed yet.',), versions=versions)


def routes(company: dict, endpoint: str) -> list[dict]:
    models = company['models']
    aliases = set(models['gate']) | set(models.get('second_models', []))
    if models.get('prefilter'):
        aliases.add(models['prefilter'])
    gpt = set()
    local = set()
    for family, selected in [('gpt', gpt), ('local', local)]:
        if family in models['author']:
            config = models['work_' + family]
            selected.update([config['model'], *config.get('fallback_models', [])])
    for alias in aliases:
        family = models.get('model_families', {}).get(alias)
        if family == 'gpt':
            gpt.add(alias)
        elif family == 'lab':
            local.add(alias)
        else:
            raise SetupError(f'Gateway alias {alias} needs an explicit gpt or lab family for this local runtime.')
    if local:
        url = urlsplit(endpoint)
        if url.scheme not in {'http', 'https'} or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise SetupError('Local models need an explicit HTTP(S) upstream API URL without credentials.')
        if url.hostname in {'localhost', '127.0.0.1', '::1'}:
            raise SetupError('Use the model server address reachable from the gateway pod, not host loopback.')
    if local & gpt:
        raise SetupError('A model alias cannot select both ChatGPT and a local server.')
    return ([{'model_name': name, 'litellm_params': {'model': 'chatgpt/' + name, 'mode': 'responses'}} for name in sorted(gpt)] +
            [{'model_name': name, 'litellm_params': {'model': 'openai/' + name, 'api_base': endpoint.rstrip('/')}} for name in sorted(local)])


def extract(archive: Path, destination: Path) -> None:
    with tarfile.open(archive) as source:
        members = source.getmembers()
        total = 0
        top = set()
        for member in members:
            path = PurePosixPath(member.name)
            if path.is_absolute() or '..' in path.parts or not path.parts or not (member.isfile() or member.isdir()):
                raise SetupError('The release archive contains an unsafe entry.')
            top.add(path.parts[0])
            total += member.size
            if '.git' in path.parts or '__pycache__' in path.parts or path.suffix in {'.pyc', '.pyo'} or total > 512 * 1024 * 1024 or len(members) > 20000:
                raise SetupError('The release archive exceeds the allowed source inventory.')
        if len(top) != 1:
            raise SetupError('The release archive must have one source directory.')
        source.extractall(destination, filter='data')
        directory = destination / next(iter(top))
        directory.rename(destination / 'source')


def prepare(company_path: Path, output: Path, endpoint: str) -> Result:
    if os.geteuid() == 0:
        raise SetupError('Prepare the public runtime as your desktop user; administrator apply is a separate reviewed step.')
    company = manifest.load(company_path)
    gateway(company)
    selected = [entry for entry in catalog() if entry['version'] == company['engine']['version']]
    if not selected:
        raise SetupError('No verified public runtime release is installed for this engine version. Update bromigos-lab after a public release is published; no runtime was downloaded.')
    if output.exists():
        raise SetupError('The prepared output already exists; choose a new directory.')
    entry = selected[0]
    model_list = routes(company, endpoint)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='fleet-channel-') as temporary:
        area = Path(temporary)
        archive = area / 'source.tgz'
        try:
            with urllib.request.urlopen(entry['archive_url'], timeout=60) as response, archive.open('wb') as stream:
                if urlsplit(response.url).scheme != 'https':
                    raise SetupError('The release download left HTTPS.')
                size = 0
                started = time.monotonic()
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_ARCHIVE or time.monotonic() - started > 180:
                        raise SetupError('The release archive exceeds its download limit.')
                    stream.write(chunk)
        except OSError as error:
            raise SetupError('The pinned public runtime could not be downloaded.') from error
        if hashlib.sha256(archive.read_bytes()).hexdigest() != entry['archive_sha256']:
            raise SetupError('The public engine archive checksum does not match the installed release catalog.')
        try:
            extract(archive, area)
        except tarfile.TarError as error:
            raise SetupError('The pinned source archive is not a valid tar archive.') from error
        engine = area / 'engine'
        engine.mkdir()
        (engine / "schedules").mkdir()
        (engine / "schedules/.gitkeep").write_text("")
        site = LabSite(broker_url=f"http://fleet-broker.fleet-{company['id']}.svc.cluster.local:8080")
        rendered = render_github.render(company, site)
        for name, content in rendered['files'].items():
            target = engine / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
        try:
            result = subprocess.run([sys.executable, str(area / 'source/scripts/engine.py'), 'take', '--into', str(engine),
                                     '--commit', entry['source_commit'], '--engine', entry['repository'], '--json'],
                                    cwd=area, capture_output=True, timeout=180, check=False,
                                    env={'PATH': '/usr/bin:/bin', 'HOME': str(area), 'LANG': 'C.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1'})
        except subprocess.TimeoutExpired as error:
            raise SetupError('Company engine validation exceeded three minutes; no runtime was installed.') from error
        if result.returncode:
            raise SetupError('The pinned engine could not compile and validate this company; no bundle was installed.')
        settings = {'source_commit': entry['source_commit'], 'identity': None,
                    'images': {**entry['images'], 'postgres': POSTGRES}, 'engine_tree': str(engine),
                    'gateway': {'modelList': model_list}}
        settings_path = area / 'settings.json'
        settings_path.write_text(json.dumps(settings))
        built = area / 'prepared'
        build(Build(company_path, settings_path, built))
        with tempfile.TemporaryDirectory(prefix='fleet-ready-', dir=output.parent) as staging:
            candidate = Path(staging) / 'bundle'
            shutil.copytree(built, candidate)
            candidate.rename(output)
    return Result(True, 'configured', bundle_path=str(output.resolve()), actions=(
        'Public runtime verified and compiled for your company. Review the runtime plan before administrator apply.',
        'Publish the compiled engine to your own control repository through a reviewed pull request before activation.'))


def add_parser(commands) -> None:
    parser = commands.add_parser('prepare', help='Acquire an OS-pinned public runtime and compile it for your company')
    parser.add_argument('company', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--local-endpoint', default='')
    parser.add_argument('--json', action='store_true')
