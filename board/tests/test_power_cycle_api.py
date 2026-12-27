"""Home's power action through the signed-in board API and the helper."""
from unittest.mock import patch

from test_actions import Base
from test_power_cycle import catalogue_command, configure, executor
from bromigos_board import auth, snapshot


class PowerAPI(Base):
    def setUp(self):
        super().setUp()
        configure(self)
        self.fake_run = executor(self.ran)

    def assert_power_prompt(self, answer, status):
        self.assertEqual(answer.status_code, status)
        error = answer.json()['error']
        self.assertEqual(error['code'], 'power-needs-code')
        self.assertIn('Cycling power needs a fresh code', error['words'])
        self.assertIn('sudo bromigos server board code', error['words'])

    def test_missing_or_malformed_code_asks_for_a_power_code_before_dispatch(self):
        self.sign_in()
        self.app.app.state.after_ask = self.fail
        body = dict(verb='power-cycle', app='bench')
        for fields in ({}, {'code': None}, {'code': ''}, {'code': 1}, {'code': []}, {'code': 'x' * 33}):
            with self.subTest(fields=fields):
                self.assert_power_prompt(self.post(dict(body, **fields)), 400)
        for invalid in (dict(verb='power-cycle'), dict(body, command='other'), dict(body, delete_data=False)):
            answer = self.post(invalid)
            self.assertEqual((answer.status_code, answer.json()['error']['code']), (400, 'bad-request'))
        self.assertEqual(self.left(), [])
        self.assertEqual(self.waits, [])
        self.assertEqual(self.ran, [])

    def test_wrong_or_expired_code_prompts_again_and_only_a_fresh_code_runs(self):
        self.sign_in()
        body = dict(verb='power-cycle', app='bench')
        self.assert_power_prompt(self.post(dict(body, code=auth.fresh_code())), 403)
        code, expires = self.new_code()
        with patch.dict('os.environ', BROMIGOS_BOARD_NOW_MS=str(expires)):
            self.assert_power_prompt(self.post(dict(body, code=code)), 403)
        self.assertEqual(len(self.waits), 2)
        self.assertEqual(self.ran, [])
        fresh, _ = self.new_code()
        self.assertEqual(self.post(dict(body, code=fresh)).status_code, 202)
        self.assertEqual(self.ran, [catalogue_command()])

    def test_owner_with_a_fresh_code(self):
        self.sign_in()
        snapshot.write(snapshot.gather())
        self.assertEqual(self.c.get('/api/board').json()['actions'], ['power-cycle:bench'])
        code, _ = self.new_code()
        body = dict(verb='power-cycle', app='bench', code=code)
        self.assertEqual(self.post(body, headers={}).status_code, 403)
        self.assertEqual(self.post(dict(body, command='other')).status_code, 400)
        self.assertEqual(self.post(dict(body, delete_data=True)).status_code, 400)
        self.assertEqual(self.post(dict(body, code=None)).status_code, 400)
        self.assertEqual(self.ran, [])
        answer = self.post(body)
        self.assertEqual(answer.status_code, 202, answer.text)
        self.assertEqual(answer.json()['words'], 'Cycling power to bench.')
        self.assert_power_prompt(self.post(body), 403)
        self.assertTrue(self.waits)
        self.assertEqual(self.ran, [catalogue_command()])

    def test_a_revoked_plug_is_refused_even_after_the_request_was_written(self):
        self.sign_in()
        code, _ = self.new_code()

        def revoke(request):
            self.path('etc/bromigos/server.toml').write_text('[board]\nactions = []\n')
            self.helper(request)

        self.app.app.state.after_ask = revoke
        answer = self.post(dict(verb='power-cycle', app='bench', code=code))
        self.assertEqual(answer.json()['error']['code'], 'not-allowed')
        self.assertEqual(self.ran, [])

    def test_neither_signed_out_nor_member(self):
        code, _ = self.new_code()
        body = dict(verb='power-cycle', app='bench', code=code)
        self.assertEqual(self.post(body).status_code, 401)
        cookie, _ = auth.new_session(via='account', role='member')
        self.c.cookies.set(auth.COOKIE, cookie)
        self.assertEqual(self.post(body).status_code, 403)
        self.assertEqual(self.left(), [])
        self.assertEqual(self.ran, [])

    def test_failure_is_reported_without_retry(self):
        self.sign_in()
        code, _ = self.new_code()

        def fail(argv):
            executor(self.ran)(argv)
            raise OSError('cannot start activity')

        self.fake_run = fail
        answer = self.post(dict(verb='power-cycle', app='bench', code=code))
        self.assertEqual(answer.json()['error']['code'], 'job-failed')
        self.assertEqual(self.ran, [catalogue_command()])
