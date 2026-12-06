import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

import pytest
import test_fleet_repository
from bromigos_homelab.fleetsetup import cli, repositoryapi, repositorylinks
from bromigos_homelab.fleetsetup.config import SetupError, save

REQUEST = repositoryapi.request
prepared = test_fleet_repository.prepared


def test_cli_roundtrip_through_loopback_http(prepared, monkeypatch, tmp_path, capsys):
    config, github = prepared
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def respond(self):
            body = self.rfile.read(int(self.headers.get('Content-Length', '0')))
            result = github.request(self.path.lstrip('/'), self.command, json.loads(body) if body else None)
            data = json.dumps(result).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PATCH = do_PUT = respond

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    invocations = []

    def transport(argv, *, input, capture_output, text, timeout, check):
        invocations.append(argv)
        assert argv[:6] == ['/usr/bin/gh', 'api', '--hostname', 'github.com', '--method', argv[5]]
        assert timeout == 90 and capture_output and text and check is False
        assert not input or argv[-2:] == ['--input', '-']
        request = Request(f'http://127.0.0.1:{server.server_port}/' + argv[10], method=argv[5],
                          data=input.encode() if input else None, headers={'Content-Type': 'application/json'})
        with urlopen(request, timeout=5) as reply:
            return subprocess.CompletedProcess(argv, 0, reply.read().decode(), '')

    monkeypatch.setattr(repositoryapi, 'request', REQUEST)
    monkeypatch.setattr(repositoryapi.subprocess, 'run', transport)
    path = tmp_path / 'request.json'
    save(path, config)
    try:
        assert cli.main(['repository', 'plan', str(path), '--json']) == 0
        plan = json.loads(capsys.readouterr().out)
        assert plan['state'] == 'planned' and len(plan['fingerprint']) == 64
        assert all(method == 'GET' for method, _, _ in github.calls)
        assert cli.main(['repository', 'publish', str(path), '--expected-plan', plan['fingerprint'], '--json']) == 0
        result = json.loads(capsys.readouterr().out)
        assert result['actions'][0].endswith('/pull/7')
        assert github.variables['AGENTS_ENABLED'] == 'false'
        assert len(github.pulls) == 1
        assert all('git' not in invocation[:2] for invocation in invocations)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize('reply', ['bad-json', 'secret-error', 'oversized', 'timeout'])
def test_transport_refuses_bad_responses_without_leaking_payload(monkeypatch, reply):
    def transport(*_args, **_kwargs):
        if reply == 'timeout':
            raise subprocess.TimeoutExpired('gh', 90, output='private-account-data')
        return subprocess.CompletedProcess([], int(reply == 'secret-error'), 'x' * (8 * 1024 * 1024 + 1) if reply == 'oversized' else 'private-account-data', 'private-account-data')
    monkeypatch.setattr(repositoryapi.subprocess, 'run', transport)
    with pytest.raises(SetupError) as result:
        REQUEST('repos/example-org/agents')
    assert 'private-account-data' not in str(result.value)


def test_app_links_use_explicit_owner_and_separate_permissions():
    runner = repositorylinks.links('example-org', 'example-runner', 'runner')
    agent = repositorylinks.links('example-org', 'example-agent', 'agent')
    runner_query = parse_qs(urlsplit(runner.actions[0]).query)
    agent_query = parse_qs(urlsplit(agent.actions[0]).query)
    assert runner_query['organization_self_hosted_runners'] == ['write']
    assert 'organization_self_hosted_runners' not in agent_query
    assert agent_query['contents'] == ['write']
    assert 'workflows' not in agent_query
    assert all(urlsplit(url).hostname == 'github.com' for url in agent.actions[:3])
    assert agent.actions[1] == 'https://github.com/apps/example-agent/installations/new'
    with pytest.raises(SetupError):
        repositorylinks.links('example-org/other', 'example-agent', 'agent')
