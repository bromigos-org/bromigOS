from pathlib import Path

import pytest
from bromigos_homelab.fleetsetup import snapshot
from bromigos_homelab.fleetsetup.config import SetupConfig, SetupError
from test_fleetsetup import runtime_bundle


def test_snapshot_preserves_execution_mode_and_binds_review(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = runtime_bundle(tmp_path)
    company = tmp_path / 'company.yaml'
    company.write_text('company')
    kubeconfig = tmp_path / 'kubeconfig'
    kubeconfig.write_text('explicit')
    config = SetupConfig(company, bundle, kubeconfig)
    payload = next(path for path in bundle.rglob('*') if path.is_file() and path.name != 'release.json')
    payload.chmod(0o644)
    reviewed = snapshot.fingerprint(config)
    payload.chmod(0o755)
    monkeypatch.setattr(snapshot, 'STATE', tmp_path / 'state')
    with pytest.raises(SetupError, match='changed after review'):
        snapshot.stage(config, reviewed)
    staged = snapshot.stage(config, snapshot.fingerprint(config))
    assert (staged.runtime_bundle / payload.relative_to(bundle)).stat().st_mode & 0o777 == 0o755
    assert staged.company_manifest.stat().st_mode & 0o777 == 0o644
