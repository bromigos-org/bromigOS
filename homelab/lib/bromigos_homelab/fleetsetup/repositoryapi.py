import json
import re
import subprocess
from urllib.parse import quote

from .config import SetupError

type Json = None | bool | int | float | str | list[Json] | dict[str, Json]
type Document = dict[str, Json]


def request(path: str, method: str = 'GET', payload: Document | None = None) -> Json:
    data = json.dumps(payload) if payload is not None else None
    if data is not None and len(data.encode()) > 16 * 1024 * 1024:
        raise SetupError('Repository publication exceeds the bounded request size.')
    argv = ['/usr/bin/gh', 'api', '--hostname', 'github.com', '--method', method,
            '-H', 'Accept: application/vnd.github+json', '-H', 'X-GitHub-Api-Version: 2022-11-28', path]
    if data is not None:
        argv.extend(['--input', '-'])
    try:
        result = subprocess.run(argv, input=data, capture_output=True, text=True, timeout=90, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SetupError('GitHub did not finish this request. Review repository state before retrying publication.') from error
    if result.returncode:
        raise SetupError('GitHub refused the repository operation. Check your own login and permissions; review state before retrying.')
    if len(result.stdout.encode()) > 8 * 1024 * 1024:
        raise SetupError('GitHub returned an oversized repository inventory.')
    try:
        return json.loads(result.stdout) if result.stdout.strip() else None
    except ValueError as error:
        raise SetupError('GitHub returned an invalid repository response.') from error


def document(path: str, method: str = 'GET', payload: Document | None = None) -> Document:
    value = request(path, method, payload)
    if not isinstance(value, dict):
        raise SetupError('GitHub returned an unexpected repository object.')
    return value


def collection(path: str) -> list[Json]:
    value = request(path)
    if not isinstance(value, list) or len(value) >= 100:
        raise SetupError('GitHub returned an invalid or unbounded repository list.')
    return value


def rows(document: Document, field: str) -> list[Document]:
    values = document.get(field)
    if (not isinstance(values, list) or any(not isinstance(row, dict) for row in values)
            or len(values) > 100 or document.get('total_count', len(values)) != len(values)):
        raise SetupError('GitHub returned an incomplete repository settings inventory.')
    return values


def sha(value: Json) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[a-f0-9]{40}', value):
        raise SetupError('GitHub returned an invalid immutable revision.')
    return value


def require_environment(repository: str, default_branch: str) -> None:
    endpoint = f'repos/{repository}/environments/agents'
    environment = document(endpoint)
    policy = environment.get('deployment_branch_policy')
    if environment.get('name') != 'agents' or policy != {'protected_branches': False, 'custom_branch_policies': True}:
        raise SetupError('The agents environment must allow only the default branch before App secrets are published.')
    policies = rows(document(endpoint + '/deployment-branch-policies?per_page=100'), 'branch_policies')
    if len(policies) != 1 or policies[0].get('name') != default_branch or policies[0].get('type') != 'branch':
        raise SetupError('The agents environment must allow exactly the default branch, with no tag or wildcard policies.')


def environments(repository: str, default_branch: str) -> str:
    values = rows(document(f'repos/{repository}/environments?per_page=100'), 'environments')
    if any(row.get('name') == 'agents' for row in values):
        endpoint = f'repos/{repository}/environments/agents'
        environment = document(endpoint)
        if environment.get('deployment_branch_policy') == {'protected_branches': False, 'custom_branch_policies': True}:
            policies = rows(document(endpoint + '/deployment-branch-policies?per_page=100'), 'branch_policies')
            if not policies:
                return 'needs-branch'
        require_environment(repository, default_branch)
        return 'ready'
    return 'missing'


def create_environment(repository: str, default_branch: str) -> None:
    endpoint = f'repos/{repository}/environments/agents'
    state = environments(repository, default_branch)
    if state == 'missing':
        document(endpoint, 'PUT', {'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}})
    if state != 'ready':
        document(endpoint + '/deployment-branch-policies', 'POST', {'name': default_branch, 'type': 'branch'})
    require_environment(repository, default_branch)


def head(repository: str, branch: str) -> str:
    return sha(document(f'repos/{repository}/commits/{quote(branch, safe="")}').get('sha'))


def create_tree(repository: str, base: str, entries: list[Document]) -> str:
    batches: list[list[Document]] = []
    batch: list[Document] = []
    size = 0
    for entry in entries:
        length = len(json.dumps(entry).encode()) + 2
        if length > 4 * 1024 * 1024:
            raise SetupError('A source file exceeds the bounded GitHub tree size; no review branch was created.')
        if batch and size + length > 4 * 1024 * 1024:
            batches.append(batch)
            batch, size = [], 0
        batch.append(entry)
        size += length
    if batch:
        batches.append(batch)
    for batch in batches:
        base = sha(document(f'repos/{repository}/git/trees', 'POST', {'base_tree': base, 'tree': batch}).get('sha'))
    return base
