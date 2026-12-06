import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from bromigos_homelab.fleetsetup import bootstrap
from bromigos_homelab.fleetsetup.config import SetupConfig, SetupError
from bromigos_homelab.fleetsetup.release import Chart, Resource


def test_pinned_bootstrap_renders_without_qa_node_and_rejects_drift(tmp_path: Path) -> None:
    (tmp_path / 'charts').mkdir()
    images = bootstrap.compile_chart(tmp_path)
    chart = Chart(Resource('fleet-kata', 'kube-system'), tmp_path / 'charts/kata-deploy-4.4.0.tgz', tmp_path / 'kata.json')
    bootstrap.validate_chart(chart)
    result = subprocess.run(['helm', 'template', 'fleet-kata', str(chart.path), '-n', 'kube-system', '-f', str(chart.values)],
                            capture_output=True, text=True, check=True)
    docs = list(yaml.safe_load_all(result.stdout))
    runtime = next(doc for doc in docs if doc and doc['kind'] == 'RuntimeClass' and doc['metadata']['name'] == bootstrap.RUNTIME_CLASS)
    assert runtime['handler'] == bootstrap.RUNTIME_CLASS
    assert 'provision-test' not in result.stdout
    assert all(image in result.stdout for image in images)
    values = json.loads(chart.values.read_text())
    values['job']['nodes'] = ['foreign-node']
    chart.values.write_text(json.dumps(values))
    with pytest.raises(SetupError, match='settings differ'):
        bootstrap.validate_chart(chart)
    shutil.copyfile(bootstrap.assets() / 'kata-values.json', chart.values)
    chart.path.write_bytes(b'changed archive')
    with pytest.raises(SetupError, match='verified release'):
        bootstrap.validate_chart(chart)


def test_bootstrap_refuses_old_containerd_and_incomplete_restart(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(bootstrap, 'host_ready', lambda: None)
    node = {'metadata': {'labels': {'katacontainers.io/kata-runtime': 'true'}}, 'status': {
        'nodeInfo': {'architecture': 'amd64', 'operatingSystem': 'linux', 'containerRuntimeVersion': 'containerd://2.2.4-k3s1'},
        'conditions': [{'type': 'Ready', 'status': 'True'}]}}
    monkeypatch.setattr(bootstrap, 'kubectl', lambda config, args: json.dumps({'items': [node]}) if args[1] == 'nodes' else json.dumps({'handler': bootstrap.RUNTIME_CLASS}))
    config = SetupConfig(tmp_path / 'company', tmp_path)
    with pytest.raises(SetupError, match='containerd 2.3'):
        bootstrap.cluster_ready(config)
    node['status']['nodeInfo']['containerRuntimeVersion'] = 'containerd://2.3.4-k3s1'
    bootstrap.cluster_ready(config)
    bootstrap.runtime_ready(config)
    node['status']['conditions'][0]['status'] = 'False'
    with pytest.raises(SetupError, match='restart has not completed'):
        bootstrap.runtime_ready(config)


def test_two_companies_reuse_only_the_exact_ready_shared_runtime(monkeypatch, tmp_path: Path) -> None:
    from bromigos_homelab.fleetsetup import operations
    (tmp_path / 'charts').mkdir()
    bootstrap.compile_chart(tmp_path)
    chart = Chart(Resource('fleet-kata', 'kube-system'), tmp_path / 'charts/kata-deploy-4.4.0.tgz', tmp_path / 'kata.json')
    installed = []
    values = json.loads(chart.values.read_text())
    def helm(config, args):
        assert args[0] in {'list', 'get'}, 'Reuse must never run the containerd installer'
        return json.dumps(installed if args[0] == 'list' else values)
    monkeypatch.setattr(operations, 'helm', helm)
    monkeypatch.setattr(bootstrap, 'runtime_ready', lambda config: None)
    monkeypatch.setattr(bootstrap, 'kubectl', lambda config, args: '')
    first = SetupConfig(tmp_path / 'first-company', tmp_path)
    second = SetupConfig(tmp_path / 'second-company', tmp_path)
    assert not bootstrap.reusable(first, chart)
    monkeypatch.setattr(bootstrap, 'kubectl', lambda config, args: '{"handler":"kata-qemu-runtime-rs"}')
    with pytest.raises(SetupError, match='outside the reviewed'):
        bootstrap.reusable(first, chart)
    installed.append({'name': 'fleet-kata', 'status': 'deployed', 'chart': 'kata-deploy-4.4.0'})
    assert bootstrap.reusable(first, chart)
    assert bootstrap.reusable(second, chart)
    values['job']['nodes'] = ['other-machine']
    with pytest.raises(SetupError, match='settings differ'):
        bootstrap.reusable(second, chart)
