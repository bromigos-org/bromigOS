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


def _count(value) -> bool:
    """A count as GitHub gives one: a whole number, never a boolean or a float."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def rows(document: Document, field: str) -> list[Document]:
    values = document.get(field)
    if (not isinstance(values, list) or any(not isinstance(row, dict) for row in values)
            or len(values) > 100 or not _count(document.get('total_count')) or document['total_count'] != len(values)):
        raise SetupError('GitHub returned an incomplete repository settings inventory.')
    return values


def sha(value: Json) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[a-f0-9]{40}', value):
        raise SetupError('GitHub returned an invalid immutable revision.')
    return value


# The control repository's protected environments, each allowing only the default branch and holding the agent
# App's id and key: `agents`, every job that mints the App's tokens; `agents-write`, the jobs that also write the
# fleet's ledger lines to its own store, by an identity token naming this environment (the engine's
# docs/security.md, "The ledgers' writers"). No other job names `agents-write`.
ENVIRONMENTS = ('agents', 'agents-write')


def branch_rule(policy) -> bool:
    """The deployment rule that allows only listed branches, exactly: booleans, never 0 or 1 in their place."""
    return (isinstance(policy, dict) and set(policy) == {'protected_branches', 'custom_branch_policies'}
            and policy['protected_branches'] is False and policy['custom_branch_policies'] is True)


def require_environment(repository: str, default_branch: str, name: str = 'agents') -> None:
    if name not in ENVIRONMENTS:
        raise SetupError('Unknown fleet environment.')
    endpoint = f'repos/{repository}/environments/{name}'
    environment = document(endpoint)
    policy = environment.get('deployment_branch_policy')
    if environment.get('name') != name or not branch_rule(policy):
        raise SetupError(f'The {name} environment must allow only the default branch before App secrets are published.')
    policies = rows(document(endpoint + '/deployment-branch-policies?per_page=100'), 'branch_policies')
    if len(policies) != 1 or policies[0].get('name') != default_branch or policies[0].get('type') != 'branch':
        raise SetupError(f'The {name} environment must allow exactly the default branch, with no tag or wildcard policies.')


def require_environments(repository: str, default_branch: str) -> None:
    for name in ENVIRONMENTS:
        require_environment(repository, default_branch, name)


def _all_environments(repository: str) -> list[Document]:
    """Every environment of the repository, every page: one on a later page is never taken as missing."""
    out: list[Document] = []
    first_total = None
    for page in range(1, 21):
        listed = document(f'repos/{repository}/environments?per_page=100&page={page}')
        values, total = listed.get('environments'), listed.get('total_count')
        if (not isinstance(values, list) or any(not isinstance(row, dict) or not isinstance(row.get('name'), str) or not row['name'] for row in values)
                or len(values) > 100 or not _count(total)):
            raise SetupError('GitHub returned an incomplete repository settings inventory.')
        if first_total is None:
            first_total = total
        elif total != first_total:
            raise SetupError("GitHub's list of environments changed while it was read. Try again.")
        out += values
        if len({row.get('name') for row in out}) != len(out):
            raise SetupError('GitHub listed an environment twice; its list changed while it was read. Try again.')
        if len(out) >= total or len(values) < 100:
            if len(out) != total:
                raise SetupError('GitHub returned an incomplete repository settings inventory.')
            return out
    raise SetupError('The control repository has more environments than this verifies.')


def inventory(repository: str, default_branch: str) -> dict:
    """Each protected environment's state (`missing`, `needs-branch`, `ready`) with the answers it was judged on
    ({name: (state, environment, policies)}), from one reading of the repository's environments and of each one's
    rules, every answer checked: a name in other letter case, an answer for another environment, a rule but the
    default branch alone, or a count that disagrees is a SetupError, before anything is changed. Never read twice."""
    values = _all_environments(repository)
    out = {}
    for name in ENVIRONMENTS:
        # GitHub's environment names are case-insensitive: `Agents-Write` is this environment by another spelling, and a
        # PUT would change its protection. Refused before anything is changed.
        if any(row['name'].lower() == name and row['name'] != name for row in values):
            raise SetupError(f'An environment named like {name} in other letter case exists; rename or remove it first.')
        if not any(row['name'] == name for row in values):
            out[name] = ('missing', None, None)
            continue
        endpoint = f'repos/{repository}/environments/{name}'
        environment = document(endpoint)
        if environment.get('name') != name:
            raise SetupError(f'GitHub answered for another environment than {name}; nothing was changed.')
        listed_rule = next(row for row in values if row['name'] == name).get('deployment_branch_policy')
        if json.dumps(listed_rule, sort_keys=True) != json.dumps(environment.get('deployment_branch_policy'), sort_keys=True):
            raise SetupError(f"GitHub's answers about the {name} environment disagree; nothing was changed. Try again.")
        if not branch_rule(environment.get('deployment_branch_policy')):
            raise SetupError(f'The {name} environment must allow only the default branch before App secrets are published.')
        listed = document(endpoint + '/deployment-branch-policies?per_page=100')
        policies = rows(listed, 'branch_policies')
        if policies and (len(policies) != 1 or policies[0].get('name') != default_branch or policies[0].get('type') != 'branch'):
            raise SetupError(f'The {name} environment must allow exactly the default branch, with no tag or wildcard policies.')
        out[name] = ('ready' if policies else 'needs-branch', environment, listed)
    return out


def environments(repository: str, default_branch: str, name: str = 'agents') -> str:
    if name not in ENVIRONMENTS:
        raise SetupError('Unknown fleet environment.')
    return inventory(repository, default_branch)[name][0]


def create_environments(repository: str, default_branch: str, states: dict | None = None) -> None:
    # One reading of every environment (letter case, rules, counts), judged before either is made or changed (the
    # caller's, when it has just read one); then each made from what that reading showed, and both checked again after.
    states = states if states is not None else inventory(repository, default_branch)
    for name in ENVIRONMENTS:
        state = states[name][0]
        endpoint = f'repos/{repository}/environments/{name}'
        if state == 'missing':
            document(endpoint, 'PUT', {'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}})
        if state != 'ready':
            document(endpoint + '/deployment-branch-policies', 'POST', {'name': default_branch, 'type': 'branch'})
    require_environments(repository, default_branch)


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
