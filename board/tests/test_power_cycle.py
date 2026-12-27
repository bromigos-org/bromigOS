"""The Home button's backend, also driven by web/tests/power-cycle.spec.ts."""
import json
import subprocess
import sys
import tomllib
from unittest.mock import patch

from common import REPO, Root
import bromigos_activity as activity
from bromigos_board import actions, auth, paths


SETTING = '[board]\nactions = ["power-cycle:bench"]\n'
UNIT = '/etc/systemd/system/bromigos-hard-power-cycle@bench.service'


def configure(root):
    root.assertTrue(paths.stand_in())
    root.path(paths.SERVER_TOML).write_text(SETTING)
    unit = root.path(UNIT)
    unit.parent.mkdir(parents=True)
    unit.write_text('[Service]\nType=oneshot\nExecStart=/usr/bin/false\n')
    unit.chmod(0o644)


def catalogue_command():
    with (REPO / 'homelab/share/provision-catalogue.toml').open('rb') as catalogue:
        argv = tomllib.load(catalogue)['commands']['hard-power-cycle']
    return [word.format(plug='bench') for word in argv]


def executor(calls):
    """Only this detached job (bin/bromigos-activity:284-323); no process starts."""
    def run(argv):
        command = catalogue_command()
        if calls or argv != ['bromigos-activity', 'run', '--kind', 'power.cycle', '--title', 'Cycling power to bench',
                             '--subject', 'plug:bench:bench', '--lock', 'power', '--via', 'board', '--device',
                             'A browser', '--detach', '--json', '--', *command]:
            raise AssertionError('Unexpected or duplicate activity command')
        activity.check(argv[3], argv[5], 'board')
        activity.parse_subject(argv[7])
        activity.check_locks([argv[9]])
        calls.append(argv[argv.index('--') + 1:])
        job = '20261227-1200-power.cycle-bench-1234'
        result = dict(schema=activity.SCHEMA, id=job, unit=activity.unit_name(job))
        return subprocess.CompletedProcess(argv, 0, json.dumps(result), '')
    return run


class PowerCycle(Root):
    def setUp(self):
        super().setUp()
        for folder in (actions.REQUESTS, actions.RESULTS, actions.ROOT_CODES):
            self.path(folder).mkdir(parents=True)
        configure(self)
        self.calls = []
        code = auth.CODE_LETTERS[:auth.CODE_LEN]
        self.code, expires = auth.new_code(code=code)
        actions.note_code(code, expires)

    def dispatch(self, body):
        request = actions.ask_page(body, {'browser': 'A browser'})
        actions.act(request, run=executor(self.calls), log=lambda words: None)
        return dict(actions.result(request), request=request)

    def test_one_request_starts_the_catalogue_command_once(self):
        body = dict(verb='power-cycle', app='bench', code=self.code)
        self.assertTrue(self.dispatch(body)['ok'])
        self.assertEqual(self.dispatch(body)['code'], 'power-needs-code')
        self.assertEqual(self.calls, [['/usr/bin/systemctl', 'start', 'bromigos-hard-power-cycle@bench.service']])

    def test_only_an_explicitly_enabled_installed_plug(self):
        self.assertEqual(actions.offered(), ['power-cycle:bench'])
        body = dict(verb='power-cycle', app='bench', code=self.code)
        self.assertEqual(self.dispatch(dict(body, app='other'))['code'], 'not-allowed')
        self.path(paths.SERVER_TOML).unlink()
        self.assertEqual(self.dispatch(body)['code'], 'not-allowed')
        self.path(paths.SERVER_TOML).write_text(SETTING)
        self.path(UNIT).unlink()
        self.assertEqual(actions.offered(), [])
        self.assertEqual(self.dispatch(body)['code'], 'not-allowed')
        self.assertEqual(self.calls, [])

    def test_root_rejects_a_missing_code_or_a_different_catalogue_command(self):
        body = dict(verb='power-cycle', app='bench', at=paths.now_ms(), browser='A browser')
        with self.assertRaisesRegex(actions.Refused, 'fresh code') as refusal:
            actions.decide(body, body['at'], executor(self.calls), None, self.fail)
        self.assertEqual(refusal.exception.code, 'power-needs-code')
        catalogue = self.root / 'catalogue.toml'
        catalogue.write_text('[commands]\nhard-power-cycle = ["/usr/bin/false"]\n')
        with patch.dict('os.environ', BROMIGOS_PROVISION_CATALOGUE=str(catalogue)):
            self.assertEqual(actions.offered(), [])
            self.assertEqual(self.dispatch(dict(verb='power-cycle', app='bench', code=self.code))['code'], 'not-allowed')
        self.assertEqual(self.calls, [])

    def test_a_writable_unit_or_a_link_is_not_commissioned(self):
        unit = self.path(UNIT)
        unit.chmod(0o664)
        self.assertEqual(actions.offered(), [])
        unit.chmod(0o644)
        unit.rename(unit.with_suffix('.other'))
        unit.symlink_to(unit.with_suffix('.other'))
        self.assertEqual(actions.offered(), [])
        self.assertEqual(self.dispatch(dict(verb='power-cycle', app='bench', code=self.code))['code'], 'not-allowed')
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    case = PowerCycle()
    try:
        case.setUp()
        if sys.argv[1:] == ['offered']:
            print(json.dumps(actions.offered()))
        else:
            result = case.dispatch(json.load(sys.stdin))
            print(json.dumps(dict(result=result, calls=case.calls, command=catalogue_command())))
    finally:
        case.doCleanups()
