import io
import tarfile
from pathlib import Path
from unittest.mock import Mock

import pytest
from bromigos_homelab.fleetsetup import channel
from bromigos_homelab.fleetsetup.config import SetupError


def test_unpublished_channel_cannot_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / 'channel.json').write_text('{"schema":"bromigos.fleet-channel/v1","releases":[]}')
    monkeypatch.setattr(channel, 'assets', lambda: tmp_path)
    assert channel.catalog() == []
    monkeypatch.setattr(channel.os, 'geteuid', lambda: 1000)
    monkeypatch.setattr(channel.manifest, 'load', lambda path: {'id': 'mine', 'models': {
        'gateway': 'http://fleet-gateway.fleet-mine.svc.cluster.local:4000'}, 'engine': {'version': 'unpublished'}})
    download = Mock(side_effect=AssertionError('An unavailable release must never download'))
    monkeypatch.setattr(channel.urllib.request, 'urlopen', download)
    with pytest.raises(SetupError, match='No verified public runtime'):
        channel.prepare(tmp_path / 'company', tmp_path / 'output', '')
    download.assert_not_called()
    assert not (tmp_path / 'output').exists()


@pytest.mark.parametrize('name,kind', [('../escape', tarfile.REGTYPE), ('release/link', tarfile.SYMTYPE),
                                       ('release/.git/config', tarfile.REGTYPE), ('release/__pycache__/module.pyc', tarfile.REGTYPE)])
def test_archive_cannot_escape_or_import_links(tmp_path: Path, name: str, kind: bytes) -> None:
    archive = tmp_path / 'source.tgz'
    with tarfile.open(archive, 'w:gz') as output:
        item = tarfile.TarInfo(name)
        item.type = kind
        item.linkname = '/etc/passwd' if kind == tarfile.SYMTYPE else ''
        item.size = 1 if kind == tarfile.REGTYPE else 0
        output.addfile(item, io.BytesIO(b'x'))
    with pytest.raises(SetupError):
        channel.extract(archive, tmp_path / 'out')
    assert not (tmp_path / 'escape').exists()


def test_routes_keep_local_server_separate_from_subscription() -> None:
    company = {'models': {'author': ['gpt', 'local'], 'gate': ['review'],
                         'model_families': {'review': 'gpt'}, 'work_gpt': {'model': 'gpt-model'},
                         'work_local': {'model': 'local-model'}}}
    routes = channel.routes(company, 'http://model-server:8080/v1')
    assert [route['litellm_params'] for route in routes] == [
        {'model': 'chatgpt/gpt-model', 'mode': 'responses'}, {'model': 'chatgpt/review', 'mode': 'responses'},
        {'model': 'openai/local-model', 'api_base': 'http://model-server:8080/v1'}]
    with pytest.raises(SetupError, match='loopback'):
        channel.routes(company, 'http://127.0.0.1:8080/v1')
