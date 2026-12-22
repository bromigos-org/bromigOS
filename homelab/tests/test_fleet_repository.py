import hashlib
import json
from pathlib import Path
from typing import assert_never

import pytest
from bromigos_homelab.business import manifest, render_github
from bromigos_homelab.business.render_lab import LabSite
from bromigos_homelab.fleetsetup import repository, repositoryapi
from bromigos_homelab.fleetsetup.config import SetupConfig, SetupError
from test_fleetsetup import runtime_bundle


class GitHub:
    def __init__(self):
        self.base = 'b' * 40
        self.repo = {'id': 456, 'owner': {'id': 123}, 'default_branch': 'main', 'permissions': {'admin': True}}
        self.tree = {'sha': 'c' * 40, 'tree': [{'path': 'README.md', 'mode': '100644', 'type': 'blob', 'sha': 'd' * 40}]}
        self.variables = {}
        self.environment = None
        self.policies = []
        self.write_environment = None
        self.write_policies = []
        self.other_environments = []
        self.refs = []
        self.pulls = []
        self.commits = {}
        self.trees = {}
        self.calls = []
        self.interrupt = ''

    def request(self, path, method='GET', payload=None):
        self.calls.append((method, path, payload))
        path = path.removeprefix('repos/example-org/agents')
        if self.interrupt and path == self.interrupt and method == 'POST':
            self.interrupt = ''
            raise SetupError('Interrupted')
        match path, method:
            case '', 'GET': return self.repo
            case '/commits/main', 'GET': return {'sha': self.base}
            case p, 'GET' if p.startswith('/git/trees/'): return self.tree
            case '/actions/variables?per_page=100', 'GET':
                return {'total_count': len(self.variables), 'variables': [{'name': k, 'value': v} for k, v in self.variables.items()]}
            case p, m if p.startswith('/actions/variables') and m in ('POST', 'PATCH'):
                self.variables[payload['name']] = payload['value']
                return None
            case p, 'GET' if p.startswith('/environments?per_page=100&page='):
                found = self.other_environments + [env for env in (self.environment, self.write_environment) if env]
                page = int(p.rsplit('=', 1)[1])
                return {'total_count': len(found), 'environments': found[(page - 1) * 100: page * 100]}
            case '/environments/agents-write', 'GET': return self.write_environment
            case '/environments/agents-write', 'PUT':
                self.write_environment = {'name': 'agents-write', **payload}
                return self.write_environment
            case '/environments/agents-write/deployment-branch-policies?per_page=100', 'GET':
                return {'total_count': len(self.write_policies), 'branch_policies': self.write_policies}
            case '/environments/agents-write/deployment-branch-policies', 'POST':
                self.write_policies.append(payload)
                return payload
            case '/environments/agents', 'GET': return self.environment
            case '/environments/agents', 'PUT':
                self.environment = {'name': 'agents', **payload}
                return self.environment
            case '/environments/agents/deployment-branch-policies?per_page=100', 'GET':
                return {'total_count': len(self.policies), 'branch_policies': self.policies}
            case '/environments/agents/deployment-branch-policies', 'POST':
                self.policies.append(payload)
                return payload
            case '/git/trees', 'POST':
                self.created_tree = payload
                digest = hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()
                self.trees[digest] = {**self.trees.get(payload['base_tree'], {row['path']: 'unrelated' for row in self.tree['tree']}),
                                      **{row['path']: row for row in payload['tree']}}
                return {'sha': digest}
            case p, 'GET' if p.startswith('/git/matching-refs/'): return self.refs
            case '/git/commits', 'POST':
                digest = hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()
                self.commits[digest] = {'sha': digest, 'tree': {'sha': payload['tree']}, 'parents': [{'sha': sha} for sha in payload['parents']]}
                return self.commits[digest]
            case p, 'GET' if p.startswith('/git/commits/'): return self.commits[p.rsplit('/', 1)[1]]
            case '/git/refs', 'POST':
                self.refs.append({'ref': payload['ref'], 'object': {'sha': payload['sha']}})
                return self.refs[-1]
            case p, 'GET' if p.startswith('/git/ref/'): return self.refs[0]
            case p, 'GET' if p.startswith('/pulls?'): return self.pulls
            case '/pulls', 'POST':
                pull = {'number': 7, 'state': 'open', 'head': {'sha': self.refs[0]['object']['sha']}}
                self.pulls.append(pull)
                return pull
            case unreachable:
                assert_never(unreachable)


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    company = Path(__file__).parent / 'fixtures/business/example-co.yaml'
    root = runtime_bundle(tmp_path)
    engine = root / 'engine'
    rendered = render_github.render(manifest.load(company), LabSite(broker_url='http://fleet-broker.fleet-example-co.svc.cluster.local:8080'))
    files = {**rendered['files'], '.engine.json': json.dumps({'commit': 'a' * 40}),
             '.github/workflows/heartbeat.yml': 'name: heartbeat\n', 'scripts/run.sh': '#!/bin/sh\nexit 0\n'}
    for name, content in files.items():
        path = engine / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    (engine / 'scripts/run.sh').chmod(0o755)
    data = json.loads((root / 'release.json').read_text())
    data['files'] = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file() and p.name != 'release.json'}
    (root / 'release.json').write_text(json.dumps(data))
    github = GitHub()
    monkeypatch.setattr(repositoryapi, 'request', github.request)
    monkeypatch.setattr(repository.os, 'geteuid', lambda: 1000)
    return SetupConfig(company, root), github


def test_review_is_read_only_and_publication_preserves_tree_modes_and_retries(prepared):
    config, github = prepared
    review = repository.review(config)
    assert all(method == 'GET' for method, _, _ in github.calls)
    assert review.files
    result = repository.publish(config, review.fingerprint)
    assert result.actions[0] == 'https://github.com/example-org/agents/pull/7'
    assert github.created_tree['base_tree'] == 'c' * 40
    assert not any(row['path'] == 'README.md' for row in github.created_tree['tree'])
    assert next(row for row in github.created_tree['tree'] if row['path'] == 'scripts/run.sh')['mode'] == '100755'
    assert github.variables['AGENTS_ENABLED'] == 'false'
    assert github.policies == [{'name': 'main', 'type': 'branch'}]
    assert next(payload for method, _, payload in github.calls if method != 'GET') == {'name': 'AGENTS_ENABLED', 'value': 'false'}
    repository.publish(config, repository.review(config).fingerprint)
    assert len(github.refs) == len(github.pulls) == len(github.commits) == 1


@pytest.mark.parametrize('change', ['identity', 'admin', 'active', 'settings', 'symlink', 'truncated', 'environment'])
def test_unsafe_repository_is_refused_before_any_write(prepared, change):
    config, github = prepared
    match change:
        case 'identity': github.repo['id'] = 999
        case 'admin': github.repo['permissions']['admin'] = False
        case 'active': github.variables['AGENTS_ENABLED'] = 'true'
        case 'settings': github.tree['tree'].append({'path': 'business.yml', 'type': 'blob', 'mode': '100644', 'sha': 'e' * 40})
        case 'symlink': github.tree['tree'].append({'path': 'scripts', 'type': 'blob', 'mode': '120000', 'sha': 'e' * 40})
        case 'truncated': github.tree['truncated'] = True
        case 'environment': github.environment = {'name': 'agents', 'deployment_branch_policy': None}
        case unreachable: assert_never(unreachable)
    with pytest.raises(SetupError):
        repository.review(config)
    assert all(method == 'GET' for method, _, _ in github.calls)


def test_review_fingerprint_rejects_remote_drift_and_local_checksum_drift(prepared):
    config, github = prepared
    fingerprint = repository.review(config).fingerprint
    github.base = 'f' * 40
    with pytest.raises(SetupError, match='changed'):
        repository.publish(config, fingerprint)
    github.base = 'b' * 40
    (config.runtime_bundle / 'engine/scripts/run.sh').write_text('changed')
    with pytest.raises(SetupError, match='checksum'):
        repository.publish(config, fingerprint)
    assert all(method == 'GET' for method, _, _ in github.calls)


def test_interrupted_environment_and_pr_creation_retry_preserve_stricter_rules(prepared):
    config, github = prepared
    fingerprint = repository.review(config).fingerprint
    github.interrupt = '/environments/agents/deployment-branch-policies'
    with pytest.raises(SetupError, match='Interrupted'):
        repository.publish(config, fingerprint)
    github.environment['protection_rules'] = [{'type': 'required_reviewers', 'reviewers': [{'id': 77}]}]
    fingerprint = repository.review(config).fingerprint
    github.interrupt = '/pulls'
    with pytest.raises(SetupError, match='Interrupted'):
        repository.publish(config, fingerprint)
    repository.publish(config, repository.review(config).fingerprint)
    assert len(github.refs) == len(github.commits) == len(github.pulls) == 1
    assert github.environment['protection_rules'][0]['reviewers'][0]['id'] == 77
    puts = [path.rsplit('/', 1)[1] for method, path, _ in github.calls if method == 'PUT']
    assert sorted(puts) == ['agents', 'agents-write'], 'each protected environment made once'
    assert github.write_environment['deployment_branch_policy'] == {'protected_branches': False, 'custom_branch_policies': True}
    assert github.write_policies == [{'name': 'main', 'type': 'branch'}], 'the writers environment allows the default branch only'


def test_modified_review_branch_is_never_overwritten(prepared):
    config, github = prepared
    fingerprint = repository.review(config).fingerprint
    repository.publish(config, fingerprint)
    github.commits[github.refs[0]['object']['sha']]['tree']['sha'] = 'f' * 40
    with pytest.raises(SetupError, match='another writer'):
        repository.publish(config, repository.review(config).fingerprint)
    assert len(github.refs) == len(github.pulls) == 1


@pytest.mark.parametrize('setting', ['variables', 'environment'])
def test_remote_settings_change_requires_new_review(prepared, setting):
    config, github = prepared
    fingerprint = repository.review(config).fingerprint
    if setting == 'variables':
        github.variables['AGENT_SHELL'] = 'different-pool'
    else:
        github.environment = {'name': 'agents', 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}, 'protection_rules': [{'type': 'wait_timer', 'wait_timer': 30}]}
        github.policies = [{'name': 'main', 'type': 'branch'}]
    with pytest.raises(SetupError, match='changed'):
        repository.publish(config, fingerprint)
    assert all(method == 'GET' for method, _, _ in github.calls)


def test_large_inventory_composes_bounded_trees_and_failure_creates_no_branch(prepared, monkeypatch):
    config, github = prepared
    root = config.runtime_bundle
    for name in ('one', 'two', 'three'):
        (root / 'engine' / name).write_text(name * 400000)
    data = json.loads((root / 'release.json').read_text())
    data['files'] = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file() and p.name != 'release.json'}
    (root / 'release.json').write_text(json.dumps(data))
    original = github.request
    batches = []
    def interrupted(path, method='GET', payload=None):
        if path.endswith('/git/trees') and method == 'POST':
            batches.append(payload)
            if len(batches) == 2:
                raise SetupError('Interrupted second batch')
        return original(path, method, payload)
    monkeypatch.setattr(repositoryapi, 'request', interrupted)
    with pytest.raises(SetupError, match='second batch'):
        repository.publish(config, repository.review(config).fingerprint)
    assert github.refs == [] and github.commits == {} and github.pulls == []
    monkeypatch.setattr(repositoryapi, 'request', original)
    repository.publish(config, repository.review(config).fingerprint)
    tree = github.trees[next(iter(github.commits.values()))['tree']['sha']]
    assert tree['README.md'] == 'unrelated'
    for name in ('one', 'two', 'three'):
        assert tree[name]['content'] == name * 400000
    writes = [payload for method, path, payload in github.calls if method == 'POST' and path.endswith('/git/trees')]
    assert all(len(json.dumps(payload).encode()) <= 4 * 1024 * 1024 + 100 for payload in writes)
    assert len(github.refs) == len(github.pulls) == 1


def test_environments_makes_both_on_a_running_fleet_and_changes_nothing_else(prepared):
    config, github = prepared
    github.repo = dict(github.repo, permissions={'admin': True})
    github.variables['AGENTS_ENABLED'] = 'true'          # publication would refuse this repository
    planned = repository.environments('example-org/agents', apply=False)
    assert planned.state == 'planned' and github.write_environment is None
    done = repository.environments('example-org/agents', apply=True)
    assert done.state == 'configured' and done.actions == ('agents: ready', 'agents-write: ready')
    assert github.write_policies == [{'name': 'main', 'type': 'branch'}]
    changes = [(method, path) for method, path, _ in github.calls if method != 'GET']
    assert all('/environments/' in path for _, path in changes), changes
    before = len(changes)
    assert repository.environments('example-org/agents', apply=True).state == 'configured'
    assert len([c for c in github.calls if c[0] != 'GET']) == before, 'a second --apply changes nothing'
    with pytest.raises(SetupError, match='OWNER/NAME'):
        repository.environments('not a repo', apply=True)


def test_an_environment_in_another_letter_case_is_refused_before_any_change(prepared):
    config, github = prepared
    github.repo = dict(github.repo, permissions={'admin': True})
    github.write_environment = {'name': 'Agents-Write', 'deployment_branch_policy': None}
    with pytest.raises(SetupError, match='letter case'):
        repository.environments('example-org/agents', apply=True)
    assert not [c for c in github.calls if c[0] != 'GET']


def test_create_refuses_case_collision_before_changes(prepared):
    _, github = prepared
    from bromigos_homelab.fleetsetup import repositoryapi
    github.write_environment = {'name': 'Agents-Write', 'deployment_branch_policy': None}
    with pytest.raises(SetupError, match='letter case'):
        repositoryapi.create_environments('example-org/agents', 'main')
    assert not [c for c in github.calls if c[0] != 'GET']


def test_environments_on_later_pages_are_read(prepared):
    # 99 others: making both of ours brings the list to two pages, and every later check reads both.
    config, github = prepared
    github.repo = dict(github.repo, permissions={'admin': True})
    github.other_environments = [{'name': f'env-{n}'} for n in range(99)]
    assert repository.environments('example-org/agents', apply=True).state == 'configured'
    assert repository.environments('example-org/agents', apply=False).actions == ('agents: ready', 'agents-write: ready')
    github.other_environments.append({'name': 'Agents-Write'})
    github.write_environment = None
    with pytest.raises(SetupError, match='letter case'):
        repository.environments('example-org/agents', apply=True)


def test_a_name_listed_twice_is_never_judged(prepared):
    config, github = prepared
    github.repo = dict(github.repo, permissions={'admin': True})
    github.other_environments = [{'name': f'env-{n}'} for n in range(100)] + [{'name': 'env-3'}] + [{'name': f'env-{n}'} for n in range(100, 149)]
    with pytest.raises(SetupError, match='twice'):
        repository.environments('example-org/agents', apply=True)
    assert not [c for c in github.calls if c[0] != 'GET']


def test_a_total_that_changes_between_pages_is_never_judged(prepared, monkeypatch):
    from bromigos_homelab.fleetsetup import repositoryapi
    pages = {1: {'total_count': 101, 'environments': [{'name': f'env-{n}'} for n in range(100)]}, 2: {'total_count': 100, 'environments': []}}
    monkeypatch.setattr(repositoryapi, 'document', lambda path, method='GET', payload=None: pages[int(path.rsplit('=', 1)[1])])
    with pytest.raises(SetupError, match='changed while it was read'):
        repositoryapi.environments('example-org/agents', 'main', 'agents-write')


def test_an_environment_without_a_name_is_never_judged(prepared, monkeypatch):
    from bromigos_homelab.fleetsetup import repositoryapi
    writes = []
    def document(path, method='GET', payload=None):
        if method != 'GET':
            writes.append(path)
        return {'total_count': 1, 'environments': [{}]}
    monkeypatch.setattr(repositoryapi, 'document', document)
    with pytest.raises(SetupError):
        repositoryapi.create_environments('example-org/agents', 'main')
    assert writes == []


@pytest.mark.parametrize('count', [True, False, 1.0, None, -1])
def test_a_count_that_is_not_a_whole_number_is_never_judged(prepared, monkeypatch, count):
    from bromigos_homelab.fleetsetup import repositoryapi
    writes = []

    def document(path, method='GET', payload=None):
        if method != 'GET':
            writes.append(path)
        if '/deployment-branch-policies' in path:
            return {'branch_policies': [{'name': 'main', 'type': 'branch'}], **({} if count is None else {'total_count': count})}
        if path.endswith('/environments/agents-write') or path.endswith('/environments/agents'):
            return {'name': path.rsplit('/', 1)[1], 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}}
        return {'environments': [], **({} if count is None else {'total_count': count})}
    monkeypatch.setattr(repositoryapi, 'document', document)
    with pytest.raises(SetupError):
        repositoryapi.require_environment('example-org/agents', 'main', 'agents-write')
    with pytest.raises(SetupError):
        repositoryapi.create_environments('example-org/agents', 'main')
    assert writes == []


def test_a_rule_of_numbers_is_never_taken_for_the_branch_rule(prepared, monkeypatch):
    from bromigos_homelab.fleetsetup import repositoryapi
    writes = []

    def document(path, method='GET', payload=None):
        if method != 'GET':
            writes.append(path)
        if '/deployment-branch-policies' in path:
            return {'total_count': 1, 'branch_policies': [{'name': 'main', 'type': 'branch'}]}
        if path.endswith('/environments/agents-write') or path.endswith('/environments/agents'):
            return {'name': path.rsplit('/', 1)[1], 'deployment_branch_policy': {'protected_branches': 0, 'custom_branch_policies': 1}}
        return {'total_count': 2, 'environments': [{'name': 'agents'}, {'name': 'agents-write'}]}
    monkeypatch.setattr(repositoryapi, 'document', document)
    with pytest.raises(SetupError):
        repositoryapi.require_environment('example-org/agents', 'main', 'agents-write')
    assert writes == []


def test_an_answer_for_another_environment_changes_nothing(prepared, monkeypatch):
    from bromigos_homelab.fleetsetup import repositoryapi
    writes = []

    def document(path, method='GET', payload=None):
        if method != 'GET':
            writes.append(path)
        if '/deployment-branch-policies' in path:
            return {'total_count': 0, 'branch_policies': []}
        if path.endswith('/environments/agents-write'):
            return {'name': 'Agents-Write', 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}}
        if path.endswith('/environments/agents'):
            return {'name': 'agents', 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}}
        return {'total_count': 2, 'environments': [{'name': 'agents', 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}},
                                                    {'name': 'agents-write', 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}}]}
    monkeypatch.setattr(repositoryapi, 'document', document)
    with pytest.raises(SetupError, match='another environment'):
        repositoryapi.create_environments('example-org/agents', 'main')
    assert writes == []


def test_rules_are_judged_on_one_reading(prepared, monkeypatch):
    from bromigos_homelab.fleetsetup import repositoryapi
    writes, reads = [], []

    def document(path, method='GET', payload=None):
        if method != 'GET':
            writes.append(path)
        if path.endswith('/environments/agents-write/deployment-branch-policies?per_page=100'):
            reads.append(path)
            first = [{'name': 'main', 'type': 'branch'}, {'name': '*', 'type': 'branch'}]
            rules = first if len(reads) == 1 else first[:1]
            return {'total_count': len(rules), 'branch_policies': rules}
        if path.endswith('/environments/agents-write'):
            return {'name': 'agents-write', 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}}
        return {'total_count': 1, 'environments': [{'name': 'agents-write', 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}}]}
    monkeypatch.setattr(repositoryapi, 'document', document)
    with pytest.raises(SetupError, match='exactly the default branch'):
        repositoryapi.create_environments('example-org/agents', 'main')
    assert writes == []


def test_one_inventory_for_both_environments(prepared, monkeypatch):
    # Astra: contradictory listings (Agents-Write first, nothing after) never let a write through.
    from bromigos_homelab.fleetsetup import repositoryapi
    writes, lists = [], []

    def document(path, method='GET', payload=None):
        if method != 'GET':
            writes.append(path)
        if '/environments?per_page=100&page=' in path:
            lists.append(path)
            return {'total_count': 1, 'environments': [{'name': 'Agents-Write'}]} if len(lists) == 1 else {'total_count': 0, 'environments': []}
        return {}
    monkeypatch.setattr(repositoryapi, 'document', document)
    with pytest.raises(SetupError, match='letter case'):
        repositoryapi.create_environments('example-org/agents', 'main')
    assert writes == []


def test_review_takes_the_answers_its_judgement_read(prepared, monkeypatch):
    config, github = prepared
    from bromigos_homelab.fleetsetup import repositoryapi
    repository.publish(config, repository.review(config).fingerprint)      # both environments made, default branch only
    real, reads = repositoryapi.document, []

    def document(path, method='GET', payload=None):
        answer = real(path, method, payload)
        if method == 'GET' and path.endswith('/environments/agents-write/deployment-branch-policies?per_page=100'):
            reads.append(path)
            if len(reads) > 1:
                return {'total_count': 2, 'branch_policies': answer['branch_policies'] + [{'name': '*', 'type': 'branch'}]}
        return answer
    monkeypatch.setattr(repositoryapi, 'document', document)
    repository.review(config)                       # one reading, judged and fingerprinted from the same answer
    assert len(reads) == 1
    with pytest.raises(SetupError, match='exactly the default branch'):
        repository.review(config)                   # a later reading with the wildcard is refused


def test_a_listing_and_a_detail_that_disagree_change_nothing(prepared, monkeypatch):
    from bromigos_homelab.fleetsetup import repositoryapi
    writes = []

    def document(path, method='GET', payload=None):
        if method != 'GET':
            writes.append(path)
        if '/deployment-branch-policies' in path:
            return {'total_count': 1, 'branch_policies': [{'name': 'main', 'type': 'branch'}]}
        if path.endswith('/environments/agents-write'):
            return {'name': 'agents-write', 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}}
        return {'total_count': 1, 'environments': [{'name': 'agents-write', 'deployment_branch_policy': None}]}
    monkeypatch.setattr(repositoryapi, 'document', document)
    with pytest.raises(SetupError, match='disagree'):
        repositoryapi.create_environments('example-org/agents', 'main')
    assert writes == []


def test_apply_makes_from_the_reading_it_showed(prepared, monkeypatch):
    config, github = prepared
    github.repo = dict(github.repo, permissions={'admin': True})
    repository.environments('example-org/agents', apply=True)        # both ready
    from bromigos_homelab.fleetsetup import repositoryapi
    real, lists = repositoryapi.document, []

    def document(path, method='GET', payload=None):
        answer = real(path, method, payload)
        if method == 'GET' and '/environments?per_page=100&page=' in path:
            lists.append(path)
            if len(lists) == 2:          # a second listing that leaves agents-write out
                answer = dict(answer, environments=[e for e in answer['environments'] if e['name'] != 'agents-write'], total_count=answer['total_count'] - 1)
        return answer
    monkeypatch.setattr(repositoryapi, 'document', document)
    before = len([c for c in github.calls if c[0] == 'PUT'])
    result = repository.environments('example-org/agents', apply=True)
    assert len([c for c in github.calls if c[0] == 'PUT']) == before, 'no PUT from a second reading'
    assert not result.ok, 'a final reading that shows an environment missing is no success'


def test_publish_makes_the_environments_its_review_read(prepared, monkeypatch):
    config, github = prepared
    repository.publish(config, repository.review(config).fingerprint)      # both made
    fingerprint = repository.review(config).fingerprint
    from bromigos_homelab.fleetsetup import repositoryapi
    real, lists = repositoryapi.document, []

    def document(path, method='GET', payload=None):
        answer = real(path, method, payload)
        if method == 'GET' and '/environments?per_page=100&page=' in path:
            lists.append(path)
            if len(lists) > 1:           # any reading after publication's own review leaves agents-write out
                answer = dict(answer, environments=[e for e in answer['environments'] if e['name'] != 'agents-write'],
                              total_count=answer['total_count'] - 1)
        return answer
    monkeypatch.setattr(repositoryapi, 'document', document)
    before = len([c for c in github.calls if c[0] == 'PUT'])
    repository.publish(config, fingerprint)          # its own review's reading: both ready, nothing to make
    assert len([c for c in github.calls if c[0] == 'PUT']) == before, 'no PUT from a reading the review did not judge'
    assert len(lists) == 1, 'publication read the environments once, in its own review'
