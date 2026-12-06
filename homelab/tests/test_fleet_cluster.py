from pathlib import Path
from unittest.mock import Mock

import pytest
from bromigos_homelab.fleetsetup import cluster
from bromigos_homelab.fleetsetup.config import SetupError


def test_changed_cluster_plan_refuses_before_provisioning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cluster, 'KUBECONFIG', tmp_path / 'absent')
    monkeypatch.setattr(cluster, 'host_ready', lambda: None)
    monkeypatch.setattr(cluster.os, 'geteuid', lambda: 0)
    request = {'items': ['k3s'], 'settings': {}, 'problems': []}
    monkeypatch.setattr(cluster, '_request', lambda: request)
    install = Mock(side_effect=AssertionError('No package or service changes are permitted'))
    monkeypatch.setattr(cluster.localprovision, 'Host', install)
    reviewed = cluster.plan()
    request['settings']['changed'] = True
    with pytest.raises(SetupError, match='plan changed'):
        cluster.apply(reviewed.fingerprint)
    install.assert_not_called()


def test_existing_cluster_is_preserved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kubeconfig = tmp_path / 'kubeconfig'
    kubeconfig.write_text('existing')
    monkeypatch.setattr(cluster, 'KUBECONFIG', kubeconfig)
    monkeypatch.setattr(cluster, '_tools_ready', lambda: True)
    provision = Mock(side_effect=AssertionError('Existing cluster must not be replaced'))
    monkeypatch.setattr(cluster, '_request', provision)
    assert cluster.plan().state == 'configured'
    assert kubeconfig.read_text() == 'existing'
    provision.assert_not_called()


def test_existing_cluster_missing_tools_never_reruns_k3s(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kubeconfig = tmp_path / 'kubeconfig'
    kubeconfig.write_text('existing cluster identity')
    monkeypatch.setattr(cluster, 'KUBECONFIG', kubeconfig)
    monkeypatch.setattr(cluster, '_tools_ready', lambda: False)
    monkeypatch.setattr(cluster.os, 'geteuid', lambda: 0)
    request = {'items': ['k3s'], 'settings': {}, 'problems': [], 'existing_cluster': True}
    monkeypatch.setattr(cluster, '_request', lambda: request)
    monkeypatch.setattr(cluster, 'open', lambda *args, **kwargs: (tmp_path / 'install.lock').open('a'), raising=False)
    host = object()
    monkeypatch.setattr(cluster.localprovision, 'Host', lambda request: host)
    packages = []
    monkeypatch.setattr(cluster.localprovision, 'pacman', lambda actual, names: packages.extend(names))
    runner = Mock(side_effect=AssertionError('Existing K3s must not be reprovisioned'))
    monkeypatch.setattr(cluster.localprovision, 'Runner', runner)
    reviewed = cluster.plan()
    assert cluster.apply(reviewed.fingerprint).ok
    assert packages == ['helm', 'github-cli']
    assert kubeconfig.read_text() == 'existing cluster identity'
    runner.assert_not_called()
