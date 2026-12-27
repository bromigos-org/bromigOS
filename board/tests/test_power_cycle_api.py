"""Home's power action through the signed-in board API and the helper."""
from test_actions import Base
from test_power_cycle import catalogue_command, configure, executor
from bromigos_board import auth, snapshot


class PowerAPI(Base):
    def setUp(self):
        super().setUp()
        configure(self)
        self.fake_run = executor(self.ran)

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
        self.assertEqual(self.post(body).status_code, 403)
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
