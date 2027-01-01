"""`bromigos lab router` (labrouter.py): the lab's own gateway playbook with the person's own Vault
login and the lab's kubeconfig, against a stand-in lab repository, a stand-in runner that writes down
each playbook run and answers with Ansible's own screen, and a stand-in DNS. Nothing reaches a real
gateway, cluster, Vault or playbook."""
import contextlib
import io
import os
import tempfile
import unittest

from bromigos_homelab import labrouter as R
from bromigos_homelab import labvault as V

GATEWAY = """---
cert_dir: /data/homelab
udm_lan_ip: "10.0.0.1"             # the gateway's LAN address

udm_port_forwards:
  - name: not-a-lan-name
    port: "443"

nginx_services:
  - name: proxmox
    backend: "https://10.0.0.9:8006"
    upstream_host: "proxmox:8006"

  # The lab forge. LAN only.
  - name: forge
    backend: "http://10.0.0.200"
    upstream_host: "forge.lab.test"

  - name: plane
    backend: "http://10.0.0.200"
    upstream_host: "plane.lab.test"

# ── after the list
pdu_outlet_map:
  - {index: 1, name: outlet}
power_machines:
  - name: construct
"""

ALL = """---
proxmox_hostname: proxmox
proxmox_domain: lab.test              # domain appended to form FQDN
homelab_domain: "{{ proxmox_domain }}"
"""


def diff(added=("forge",), changed=(), removed=()):
    """The site file's diff as ansible-playbook --check --diff prints it (playbook.QUIET_ENV)."""
    lines = ["--- before: /data/homelab/nginx/site-homelab.conf",
             "+++ after: /root/.ansible/tmp/ansible-local-1/tmpx/site-homelab.conf.j2",
             "@@ -20,6 +20,7 @@",
             " map $homelab_label $homelab_backend {",
             "     proxmox  https://10.0.0.9:8006;"]
    for label in changed:
        lines += [f"-    {label}  http://10.0.0.199;", f"+    {label}  http://10.0.0.200;"]
    for label in added:
        lines.append(f"+    {label}  http://10.0.0.200;")
    for label in removed:
        lines.append(f"-    {label}  http://10.0.0.200;")
    lines += ['     default  "";', " }", "@@ -40,6 +41,7 @@",
              "-    include /data/unifi-core/config/http/old-certs.conf;",
              "+    include /data/unifi-core/config/http/homelab-certs.conf;"]
    for label in added:
        lines.append(f"+    {label}  {label}.lab.test;")
    return lines + [""]


def screen(site=None, cert=False):
    """What ansible-playbook prints for the gateway play, with its --diff."""
    out = ["PLAY [Configure nginx reverse proxy on UDM Pro Max] ***",
           "TASK [Gathering Facts] ***",
           "ok: [udm]",
           "TASK [Install the nginx sync script] ***",
           "--- before: /data/homelab/homelab-nginx-sync.sh",
           "+++ after: /root/.ansible/tmp/homelab-nginx-sync.sh.j2",
           "@@ -1 +1 @@",
           "-    forge  http://10.0.0.1;",
           "+    forge  http://10.0.0.2;",
           "",
           "ok: [udm]",
           "TASK [Deploy nginx homelab site config] ***"]
    if site:
        out += site + ["changed: [udm]"]
    else:
        out.append("ok: [udm]")
    out.append("TASK [Deploy homelab wildcard TLS certificate to UDM] ***")
    if cert:
        out += ["--- before: /data/homelab/homelab.crt", "+++ after: /data/homelab/homelab.crt",
                "@@ -1,3 +1,3 @@", "-" + "A" * 64, "+" + "B" * 64, "", "changed: [udm]"]
    else:
        out.append("ok: [udm]")
    out += ["TASK [Deploy homelab wildcard TLS key to UDM] ***",
            'changed: [udm] => {"censored": "the output has been hidden due to the fact that \'no_log: true\' was specified"}',
            "PLAY RECAP ***"]
    return "\n".join(out)


AFTER = screen()


class Runner:
    def __init__(self, results=None):
        self.ran, self.results = [], list(results or [])

    def __call__(self, args, cwd):
        self.ran.append((args, cwd))
        return self.results.pop(0) if self.results else (0, AFTER)


class Router(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.homelab = os.path.join(self.root, "homelab")
        self.ansible = os.path.join(self.homelab, "ansible")
        os.makedirs(os.path.join(self.ansible, "playbooks", "gateway"))
        os.makedirs(os.path.join(self.ansible, "inventory", "group_vars", "all"))
        with open(os.path.join(self.ansible, R.PLAYBOOK), "w") as handle:
            handle.write("---\n")
        with open(os.path.join(self.homelab, R.GATEWAY_VARS), "w") as handle:
            handle.write(GATEWAY)
        with open(os.path.join(self.homelab, R.ALL_VARS), "w") as handle:
            handle.write(ALL)
        self.home = os.path.join(self.root, "home")
        os.makedirs(self.home)
        with open(os.path.join(self.home, ".vault-token"), "w") as handle:
            handle.write("hvs.secret-token-value\n")
        # The person's own checkout of the lab repository, with its kubeconfig (never read).
        self.mine = os.path.join(self.home, "github.com", "bromigos-org", "homelab", "ansible", "kubeconfig.yml")
        os.makedirs(os.path.dirname(self.mine))
        with open(self.mine, "w") as handle:
            handle.write("client-key-data: c2VjcmV0\n")
        self.runner = Runner()
        self.answers = {}
        self.asked = []

    def lookup(self, name, server):
        self.asked.append((name, server))
        return self.answers.get(name, ["10.0.0.1"]), "dig"

    def fetch(self, name, override="", env="", say=print):
        self.fetched = (name, override, env)
        return self.homelab

    def router(self, *argv, environ=None, which=lambda tool: "/usr/bin/" + tool, given=False):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = R.router([*argv, *(("--homelab", self.homelab) if given else ())], run=self.runner, which=which,
                                fetch=None if given else self.fetch, environ=environ if environ is not None else {},
                                home=self.home, lookup=self.lookup)
            except R.Stop as stop:
                code = stop.code
                print("STOP", stop.words)
        return code, out.getvalue()

    def test_the_names_domain_and_address_are_the_lab_repository_s_own(self):
        self.assertEqual(R.declared(self.homelab),
                         {"names": ["proxmox", "forge", "plane"], "domain": "lab.test", "address": "10.0.0.1"})

    def test_the_plan_is_read_from_the_site_file_s_diff_only(self):
        self.assertEqual(R.plan(screen(diff())), {"forge": "add"})
        self.assertEqual(R.plan(screen(diff(added=("forge",), changed=("plane",), removed=("old",)))),
                         {"plane": "change", "forge": "add", "old": "remove"})
        self.assertEqual(R.plan(AFTER), {})

    def test_without_apply_only_the_check_and_which_names(self):
        self.runner.results = [(0, screen(diff(changed=("plane",)), cert=True))]
        code, said = self.router()
        self.assertEqual(code, R.OK, said)
        self.assertEqual(self.runner.ran, [(["ansible-playbook", R.PLAYBOOK, "--check", "--diff"], self.ansible)])
        self.assertIn("LAN names it would add: forge.lab.test", said)
        self.assertIn("LAN names it would change: plane.lab.test", said)
        self.assertNotIn("proxmox.lab.test", said)
        self.assertIn("changing nothing", said)
        self.assertTrue(said.rstrip().endswith("ready: run it again with --apply"), said)
        self.assertIn("your own Vault login, from ~/.vault-token", said)
        self.assertNotIn("hvs.secret-token-value", said)
        self.assertEqual(self.asked, [])

    def test_nothing_to_add_is_said(self):
        code, said = self.router()
        self.assertEqual(code, R.OK, said)
        self.assertIn("all 3 declared are on the gateway already", said)
        self.assertIn("ready: run it again with --apply", said)

    def test_apply_checks_applies_checks_again_and_asks_the_gateway_s_dns(self):
        self.runner.results = [(0, screen(diff())), (0, ""), (0, AFTER)]
        code, said = self.router("--apply", environ={"VAULT_TOKEN": "hvs.from-env"})
        self.assertEqual(code, R.OK, said)
        self.assertEqual([args for args, _ in self.runner.ran],
                         [["ansible-playbook", R.PLAYBOOK, "--check", "--diff"], ["ansible-playbook", R.PLAYBOOK],
                          ["ansible-playbook", R.PLAYBOOK, "--check", "--diff"]])
        self.assertEqual(self.asked, [("proxmox.lab.test", "10.0.0.1"), ("forge.lab.test", "10.0.0.1"),
                                      ("plane.lab.test", "10.0.0.1")])
        self.assertIn("from $VAULT_TOKEN", said)
        self.assertNotIn("hvs.from-env", said)
        self.assertIn("through the gateway's own DNS (10.0.0.1): 3 of 3", said)
        self.assertIn("done: all 3 LAN names are on the gateway and resolve to it", said)

    def test_a_name_that_doesn_t_resolve_to_the_gateway_fails(self):
        self.answers = {"forge.lab.test": [], "plane.lab.test": ["10.0.0.200"]}
        code, said = self.router("--apply")
        self.assertEqual(code, R.FAILED, said)
        self.assertIn("forge.lab.test: doesn't resolve", said)
        self.assertIn("plane.lab.test: answers 10.0.0.200, not the gateway", said)
        self.assertIn("2 of 3 LAN names don't resolve to the gateway", said)
        self.assertNotIn("router: done:", said)

    def test_a_name_still_pending_after_apply_fails_before_dns(self):
        self.runner.results = [(0, screen(diff())), (0, ""), (0, screen(diff()))]
        code, said = self.router("--apply")
        self.assertEqual(code, R.FAILED, said)
        self.assertIn("still not on the gateway: forge.lab.test", said)
        self.assertEqual(self.asked, [])

    def test_a_failed_check_applies_nothing(self):
        self.runner.results = [(2, "")]
        code, said = self.router("--apply")
        self.assertEqual((code, len(self.runner.ran)), (R.FAILED, 1))
        self.assertIn("nothing was applied", said)

    def test_a_failed_apply_is_said(self):
        self.runner.results = [(0, AFTER), (1, "")]
        code, said = self.router("--apply")
        self.assertEqual((code, len(self.runner.ran)), (R.FAILED, 2))
        self.assertIn("the playbook failed", said)

    def test_the_kubeconfig_is_linked_into_bromigos_s_copy_never_read(self):
        code, said = self.router()
        self.assertEqual(code, R.OK, said)
        link = os.path.join(self.homelab, R.KUBECONFIG)
        self.assertTrue(os.path.islink(link))
        self.assertEqual(os.path.realpath(link), os.path.realpath(self.mine))
        self.assertNotIn("c2VjcmV0", said)
        self.assertIn(f"your lab kubeconfig, {self.mine}", said)
        self.assertEqual(self.fetched, ("homelab", "", "BROMIGOS_HOMELAB_REPO"))
        # Again: the same link is kept; another one given replaces it.
        self.assertEqual(self.router()[0], R.OK)
        other = os.path.join(self.root, "other-kubeconfig")
        open(other, "w").close()
        code, said = self.router("--kubeconfig", other)
        self.assertEqual(code, R.OK, said)
        self.assertEqual(os.path.realpath(link), os.path.realpath(other))

    def test_no_kubeconfig_is_said_before_anything_runs(self):
        os.remove(self.mine)
        code, said = self.router()
        self.assertEqual(code, R.MISSING)
        self.assertIn("--kubeconfig PATH", said)
        self.assertEqual(self.runner.ran, [])
        code, said = self.router(environ={"BROMIGOS_LAB_KUBECONFIG": os.path.join(self.root, "nowhere")})
        self.assertEqual(code, R.MISSING)
        self.assertIn("nowhere", said)

    def test_a_given_folder_is_used_as_it_is(self):
        code, said = self.router(given=True)
        self.assertEqual(code, R.MISSING)
        self.assertIn("has no ansible/kubeconfig.yml", said)
        self.assertFalse(os.path.lexists(os.path.join(self.homelab, R.KUBECONFIG)))
        self.assertEqual(self.router("--kubeconfig", self.mine, given=True)[0], R.BAD)
        open(os.path.join(self.homelab, R.KUBECONFIG), "w").close()
        code, said = self.router(given=True)
        self.assertEqual(code, R.OK, said)

    def test_a_lab_repository_without_the_play_or_names_is_said(self):
        os.remove(os.path.join(self.ansible, R.PLAYBOOK))
        code, said = self.router("--apply")
        self.assertEqual(code, R.MISSING)
        self.assertIn("has no ansible/playbooks/gateway/udm.yml", said)
        with open(os.path.join(self.ansible, R.PLAYBOOK), "w") as handle:
            handle.write("---\n")
        with open(os.path.join(self.homelab, R.GATEWAY_VARS), "w") as handle:
            handle.write("udm_lan_ip: 10.0.0.1\n")
        code, said = self.router()
        self.assertEqual(code, R.MISSING)
        self.assertIn("names no LAN names", said)
        self.assertEqual(self.runner.ran, [])

    def test_no_vault_login_and_no_ansible_stop_before_anything_runs(self):
        self.assertEqual(self.router(which=lambda tool: None)[0], R.MISSING)
        os.remove(os.path.join(self.home, ".vault-token"))
        code, said = self.router("--apply")
        self.assertEqual(code, R.MISSING)
        self.assertIn("vault login", said)
        self.assertEqual(self.runner.ran, [])

    def test_bad_options(self):
        for argv in (["--force"], ["forge"], ["--kubeconfig"]):
            self.assertEqual(self.router(*argv)[0], R.BAD, argv)
        self.assertEqual(self.runner.ran, [])

    def test_a_key_or_certificate_is_never_shown(self):
        self.assertEqual(R.hide("-----BEGIN PRIVATE KEY-----"), "[hidden]")
        self.assertEqual(R.hide("+" + "B" * 64), "[hidden]")
        self.assertEqual(R.hide("changed: Deploy homelab wildcard TLS key to UDM (udm)"),
                         "changed: Deploy homelab wildcard TLS key to UDM (udm)")
        self.assertNotIn("hvs.abcdefgh", R.hide("token hvs.abcdefghij"))

    def test_the_playbook_gets_the_labs_certificate_and_its_lines_come_hidden(self):
        os.makedirs(os.path.join(self.root, ".config", "homelab"))
        ca = os.path.join(self.root, ".config", "homelab", "homelab-ca.crt")
        open(ca, "w").close()
        for environ, want in (({}, ca), ({"VAULT_CACERT": "/mine"}, os.environ.get("VAULT_CACERT", ""))):
            said = []
            code, out = R.run_play(["sh", "-c", 'echo "$VAULT_CACERT"; echo "token hvs.abcdefghij"; exit 1'], self.root, say=said.append, environ=environ, home=self.root)
            self.assertEqual((code, out.splitlines()[0], said[-1].strip()), (1, want, "token [hidden]"))

    def test_main_help_and_shared_stop(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(R.main(["--help"]), R.OK)
        self.assertIn("bromigos lab router [--apply] [--homelab PATH] [--kubeconfig PATH]", out.getvalue())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(R.main(["--force"]), R.BAD)
        self.assertIn("unknown option --force", err.getvalue())
        self.assertIs(R.Stop, V.Stop)


if __name__ == "__main__":
    unittest.main()
