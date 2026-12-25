"""`bromigos lab worker` (labworker.py) against a stand-in kubectl. Nothing reaches a real cluster.

The stand-in takes the exact argument lists labworker sends kubectl and does what the real
one does with them, refusing what it refuses:
  * `get node NAME -o json` of a node the cluster lacks fails with kubectl's own words,
    `Error from server (NotFound): nodes "NAME" not found`, and so does a patch or drain of one;
  * `patch node NAME --type=merge -p JSON` is a JSON merge patch (RFC 7386): a null removes the
    field, which is how `kubectl uncordon` leaves a node (spec.unschedulable absent or false);
  * `drain NAME --ignore-daemonsets --delete-emptydir-data` cordons the node first
    (spec.unschedulable: true) and evicts its pods but DaemonSet ones; without
    --ignore-daemonsets the real kubectl refuses a node with DaemonSet pods, so the stand-in does.
Kubernetes' own documentation for these: kubernetes.io/docs/reference/kubectl/generated/
kubectl_cordon, kubectl_drain and kubectl_patch (read 2026-12-25); RFC 7386 for the merge.
"""
import contextlib
import copy
import io
import json
import unittest

from bromigos_homelab import labworker as W


def merge(target, patch):
    """RFC 7386."""
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    target = dict(target) if isinstance(target, dict) else {}
    for key, value in patch.items():
        if value is None:
            target.pop(key, None)
        else:
            target[key] = merge(target.get(key), value)
    return target


class Kubectl(W.Cluster):
    def __init__(self, nodes=None, takes=True):
        super().__init__("")
        self.nodes = nodes if nodes is not None else {"desk": {"metadata": {"name": "desk", "labels": {"kubernetes.io/hostname": "desk"}},
                                                               "spec": {}}}
        self.pods = {"desk": ["build-1", "ds:node-exporter"]}
        self.takes, self.calls = takes, []

    def _refuse(self, words):
        raise W.Stop(f"the cluster said no: {words}", W.FAILED)

    def _known(self, name):
        if name not in self.nodes:
            self._refuse(f'Error from server (NotFound): nodes "{name}" not found')
        return self.nodes[name]

    def run(self, *args):
        self.calls.append(args)
        if args[:2] == ("get", "node") and args[3:] == ("-o", "json") and len(args) == 5:
            return json.dumps(self._known(args[2]))
        if args[:2] == ("patch", "node") and len(args) == 6 and args[3:5] == ("--type=merge", "-p"):
            node = self._known(args[2])
            if self.takes:
                self.nodes[args[2]] = merge(node, json.loads(args[5]))
            return f"node/{args[2]} patched"
        if args[:1] == ("drain",) and len(args) >= 2:
            node = self._known(args[1])
            if "--ignore-daemonsets" not in args and any(p.startswith("ds:") for p in self.pods.get(args[1], [])):
                self._refuse("cannot delete DaemonSet-managed Pods (use --ignore-daemonsets to ignore)")
            node.setdefault("spec", {})["unschedulable"] = True
            self.pods[args[1]] = [p for p in self.pods.get(args[1], []) if p.startswith("ds:")]
            return f"node/{args[1]} drained"
        self._refuse(f"unknown command {args!r}")


def run(cluster, *argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = W.main(list(argv), cluster=cluster)
    return code, out.getvalue(), err.getvalue()


class Switch(unittest.TestCase):
    def test_off_cordons_and_labels_the_node_and_says_so(self):
        k = Kubectl()
        code, out, _ = run(k, "off", "--node", "desk")
        self.assertEqual(code, W.OK)
        self.assertIs(k.nodes["desk"]["spec"]["unschedulable"], True)
        self.assertEqual(k.nodes["desk"]["metadata"]["labels"][W.LABEL], "off")
        self.assertEqual(k.nodes["desk"]["metadata"]["labels"]["kubernetes.io/hostname"], "desk")
        self.assertIn("desk is off", out)
        self.assertEqual(k.pods["desk"], ["build-1", "ds:node-exporter"])   # no drain asked: running work stays
        self.assertIn("--drain", out)

    def test_on_uncordons_the_node(self):
        k = Kubectl()
        run(k, "off", "--node", "desk")
        code, out, _ = run(k, "on", "--node", "desk")
        self.assertEqual(code, W.OK)
        self.assertNotIn("unschedulable", k.nodes["desk"]["spec"])
        self.assertEqual(k.nodes["desk"]["metadata"]["labels"][W.LABEL], "on")
        self.assertIn("desk is on", out)

    def test_toggle_flips_each_time(self):
        k = Kubectl()
        run(k, "on", "--node", "desk")
        run(k, "toggle", "--node", "desk")
        self.assertFalse(W.state(k.nodes["desk"])["on"])
        run(k, "toggle", "--node", "desk")
        self.assertTrue(W.state(k.nodes["desk"])["on"])

    def test_off_with_drain_moves_the_work_off_but_daemonsets(self):
        k = Kubectl()
        code, out, _ = run(k, "off", "--drain", "--node", "desk")
        self.assertEqual(code, W.OK)
        self.assertEqual(k.pods["desk"], ["ds:node-exporter"])
        self.assertIn("moving what runs", out)

    def test_status_reads_the_cluster_and_changes_nothing(self):
        k = Kubectl()
        run(k, "off", "--node", "desk")
        k.calls.clear()
        code, out, _ = run(k, "--node", "desk", "--json")
        self.assertEqual(code, W.OK)
        self.assertEqual(json.loads(out), {"node": "desk", "on": False, "label": "off", "takes_new_work": False})
        self.assertTrue(all(c[0] == "get" for c in k.calls))

    def test_a_node_never_switched_reads_on(self):
        code, out, _ = run(Kubectl(), "status", "--node", "desk")
        self.assertEqual(code, W.OK)
        self.assertIn("never switched", out)

    def test_same_state_again_changes_nothing(self):
        k = Kubectl()
        run(k, "off", "--node", "desk")
        k.calls.clear()
        code, out, _ = run(k, "off", "--node", "desk")
        self.assertEqual(code, W.OK)
        self.assertIn("already", out)
        self.assertFalse([c for c in k.calls if c[0] == "patch"])

    def test_off_cordons_a_node_labelled_off_that_still_takes_work(self):
        k = Kubectl()
        k.nodes["desk"]["metadata"]["labels"][W.LABEL] = "off"      # labelled by hand, never cordoned
        code, out, _ = run(k, "off", "--node", "desk")
        self.assertEqual(code, W.OK)
        self.assertIs(k.nodes["desk"]["spec"]["unschedulable"], True)
        self.assertNotIn("nothing to change", out)
        self.assertIn("desk is off", out)

    def test_on_labels_a_node_that_takes_work_but_carries_no_label(self):
        k = Kubectl()
        code, out, _ = run(k, "on", "--node", "desk")
        self.assertEqual(code, W.OK)
        self.assertEqual(k.nodes["desk"]["metadata"]["labels"][W.LABEL], "on")
        self.assertNotIn("nothing to change", out)

    def test_not_a_node_of_the_cluster(self):
        code, _, err = run(Kubectl(), "on", "--node", "laptop")
        self.assertEqual(code, W.MISSING)
        self.assertIn("no node named laptop", err)

    def test_hostname_is_the_default_node(self):
        k = Kubectl()
        was, W.hostname = W.hostname, lambda: "desk"
        try:
            code, _, _ = run(k, "off")
        finally:
            W.hostname = was
        self.assertEqual(code, W.OK)
        self.assertEqual(k.calls[0], ("get", "node", "desk", "-o", "json"))

    def test_a_change_the_cluster_did_not_take_fails(self):
        code, _, err = run(Kubectl(takes=False), "off", "--node", "desk")
        self.assertEqual(code, W.FAILED)
        self.assertIn("didn't take it", err)

    def test_bad_options(self):
        for argv in (["sideways"], ["on", "--drain"], ["--node", "Not A Name"], ["on", "off"]):
            self.assertEqual(run(Kubectl(), *argv)[0], W.BAD, argv)

    def test_without_kubectl(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(W.main(["status"], which=lambda _: None), W.MISSING)
        self.assertIn("kubectl", err.getvalue())

    def test_help_says_what_it_changes(self):
        code, out, _ = run(Kubectl(), "--help")
        self.assertEqual(code, W.OK)
        self.assertIn("cordons", out)


if __name__ == "__main__":
    unittest.main()
