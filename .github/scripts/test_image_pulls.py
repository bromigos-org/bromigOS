"""image_pulls.py, over the shapes that broke on 2026-12-16 (every job container from
Docker Hub refused on GitHub's runners: "incorrect username or password").

    python3 -m unittest discover -s .github/scripts -p 'test_image_pulls.py'
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import image_pulls as P  # noqa: E402

# the runner's answers in run 49895018787 (docs, 20:22 UTC) and 49895611977 (mcp image)
REFUSED = ('Error response from daemon: Head "https://registry-1.docker.io/v2/library/archlinux/manifests/base-devel": '
           "unauthorized: incorrect username or password")
LOCKED = ('Error response from daemon: Head "https://registry-1.docker.io/v2/library/archlinux/manifests/base-devel": '
          "toomanyrequests: too many failed login attempts for username or IP address")
STEP = "docker: Error response from daemon: authentication required - incorrect username or password"

WORKFLOW_BEFORE = """\
jobs:
  docs:
    container:
      image: archlinux:base-devel
  smoke:
    container: archlinux:base
  publish:
    container:
      image: ${{ steps.missing.outputs.image }}
    steps:
      # the archlinux:base-devel container, prepared by prepare-container.sh
      - name: shellcheck
        run: >-
          docker run --rm -v "$PWD:/src:ro" -w /src koalaman/shellcheck:v0.12.0@sha256:58f379f5dc85dd049c9795f66706745f7cf9c8638f5149f4a5b87c0d42de4149
          packaging/containers/bromigos-mcp/test.sh
      - name: Install and test
        run: >-
          docker run --rm --memory=4g
          -v "$PWD:/work:ro" archlinux:base-devel
          bash /work/packaging/ci/test-aur-lab.sh /work
      - run: docker push ghcr.io/bromigos-org/bromigos-mcp:edge
"""

WORKFLOW_AFTER = """\
jobs:
  docs:
    container:
      image: ghcr.io/archlinux/archlinux:base-devel
  smoke:
    container: ghcr.io/archlinux/archlinux:base
  jetson:
    container: public.ecr.aws/docker/library/ubuntu:24.04
    steps:
      - run: .github/scripts/shellcheck.sh test.sh
      - run: >-
          docker run --rm
          -v "$PWD:/work:ro" ghcr.io/archlinux/archlinux:base-devel
          bash /work/test.sh
      - run: docker push ghcr.io/bromigos-org/bromigos-mcp:edge
"""

DOCKERFILE_BEFORE = """\
FROM debian:trixie-slim@sha256:62bd423aeee912639ca8ee681c2b762cb3e25137e0a92b20be455898a9f034ad AS base
FROM base
FROM docker.io/library/fedora:42
FROM scratch
"""


class Scan(unittest.TestCase):
    def refs(self, name, text):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / name
            path.write_text(text)
            return sorted((ref, line) for ref, _, line in P.references([path]))

    def test_the_workflows_as_they_were_fail_at_every_hub_image(self):
        refs = self.refs("docs.yml", WORKFLOW_BEFORE)
        hub = [(ref, line) for ref, line in refs if P.is_hub(ref)]
        self.assertEqual(hub, [
            ("archlinux:base", 6),
            ("archlinux:base-devel", 4),
            ("archlinux:base-devel", 19),
            ("koalaman/shellcheck:v0.12.0@sha256:58f379f5dc85dd049c9795f66706745f7cf9c8638f5149f4a5b87c0d42de4149", 14),
        ])
        self.assertEqual(len(P.lint([(r, "docs.yml", n) for r, n in refs])), 4)

    def test_an_expression_a_comment_and_our_own_pushes_are_no_image_to_pull(self):
        refs = [ref for ref, _ in self.refs("docs.yml", WORKFLOW_BEFORE)]
        self.assertFalse([r for r in refs if "${{" in r or "bromigos-org" in r])
        self.assertEqual(refs.count("archlinux:base-devel"), 2, "the comment on line 11 is not a third")

    def test_the_workflows_as_they_are_pass(self):
        refs = self.refs("docs.yml", WORKFLOW_AFTER)
        self.assertEqual(P.lint([(r, "docs.yml", n) for r, n in refs]), [])
        self.assertEqual(sorted({r for r, _ in refs}), [
            "ghcr.io/archlinux/archlinux:base",
            "ghcr.io/archlinux/archlinux:base-devel",
            "public.ecr.aws/docker/library/ubuntu:24.04",
        ])

    def test_a_containerfile_names_its_bases_not_its_stages(self):
        refs = self.refs("Dockerfile", DOCKERFILE_BEFORE)
        self.assertEqual([r for r, _ in refs], [
            "debian:trixie-slim@sha256:62bd423aeee912639ca8ee681c2b762cb3e25137e0a92b20be455898a9f034ad",
            "docker.io/library/fedora:42",
        ])
        self.assertTrue(all(P.is_hub(r) for r, _ in refs))

    def test_this_repository_names_no_hub_image(self):
        problems = P.lint(P.references())
        self.assertEqual(problems, [], "\n".join(problems))


class Registry(unittest.TestCase):
    def test_docker_reads_the_registry_from_the_first_part(self):
        for ref, registry in [("archlinux:base", "docker.io"), ("koalaman/shellcheck:v0.12.0", "docker.io"),
                              ("docker.io/library/fedora:42", "docker.io"), ("ghcr.io/archlinux/archlinux:base", "ghcr.io"),
                              ("public.ecr.aws/docker/library/ubuntu:24.04", "public.ecr.aws"),
                              ("localhost/x:1", "localhost"), ("lab.example:5000/x", "lab.example:5000")]:
            self.assertEqual(P.registry_of(ref), registry, ref)


class Explain(unittest.TestCase):
    def test_a_refused_login_says_the_credentials_are_the_runners(self):
        for answer in (REFUSED, LOCKED, STEP):
            text = P.explain("archlinux:base-devel", answer)
            self.assertIn("docker.io refused this runner's credentials", text)
            self.assertIn(answer.splitlines()[-1].strip(), text)

    def test_a_missing_tag_is_no_login_problem(self):
        text = P.explain("ghcr.io/archlinux/archlinux:nope", "Error response from daemon: manifest unknown")
        self.assertIn("ghcr.io did not serve it", text)

    def test_the_config_report_names_registries_never_values(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "config.json").write_text('{"auths": {"https://index.docker.io/v1/": {"auth": "c2VjcmV0OnZhbHVl"}}}')
            old = os.environ.get("DOCKER_CONFIG")
            os.environ["DOCKER_CONFIG"] = d
            try:
                report = "\n".join(P.docker_config_report())
            finally:
                if old is None:
                    del os.environ["DOCKER_CONFIG"]
                else:
                    os.environ["DOCKER_CONFIG"] = old
        self.assertIn("https://index.docker.io/v1/", report)
        self.assertNotIn("c2VjcmV0", report)



class RateLimit(unittest.TestCase):
    """A registry's rate limit is tried again; anything else is answered at once."""

    LIMITED = (1, "Error response from daemon: toomanyrequests: Rate exceeded")

    def pull(self, answers, budget=None):
        answers, waits = list(answers), []
        code, out = P.pull_one("public.ecr.aws/docker/library/ubuntu:24.04",
                               run=lambda: answers.pop(0), sleep=waits.append, budget=budget)
        return code, out, waits

    def test_a_rate_limit_then_a_pull_passes(self):
        code, _, waits = self.pull([self.LIMITED, (0, "ok")])
        self.assertEqual((code, waits), (0, [30]))

    def test_a_rate_limit_that_lasts_fails_after_every_wait(self):
        code, out, waits = self.pull([self.LIMITED] * 4)
        self.assertEqual((code, waits), (1, list(P.LIMIT_WAITS)))
        self.assertIn("is rate-limiting this runner", P.explain("public.ecr.aws/docker/library/ubuntu:24.04", out))

    def test_the_waiting_is_shared_across_images(self):
        budget = [P.LIMIT_BUDGET_S]
        _, _, first = self.pull([self.LIMITED] * 4, budget)    # 30 + 60 + 120 = 210
        _, _, second = self.pull([self.LIMITED] * 4, budget)   # 90 left: 30 and 60
        _, _, third = self.pull([self.LIMITED] * 4, budget)    # 0 left
        self.assertEqual((first, second, third), ([30, 60, 120], [30, 60], []))
        self.assertEqual(budget, [0])

    def test_a_missing_image_or_refused_login_is_not_tried_again(self):
        for answer in [(1, "manifest unknown"), (1, "unauthorized: incorrect username or password")]:
            code, _, waits = self.pull([answer])
            self.assertEqual((code, waits), (1, []))


if __name__ == "__main__":
    unittest.main()
