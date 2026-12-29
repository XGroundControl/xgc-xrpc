#!/usr/bin/env python3
"""Keep the manual release entry bound to the single CI build path."""
from pathlib import Path
import runpy
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / (".xgc2/release" if (ROOT / ".xgc2/release.yml").exists() else ".github") / "workflows"


class WorkflowContractTest(unittest.TestCase):
    def read(self, name):
        return (WORKFLOWS / name).read_text(encoding="utf-8")

    def test_ci_is_reusable_and_gates_only_the_artifact_upload(self):
        ci = self.read("ci.yml")
        self.assertRegex(ci, r"(?m)^\s{2}workflow_call:\s*$")
        self.assertRegex(ci, r"(?m)^\s{6}upload:\s*$")
        self.assertRegex(ci, r"(?m)^\s{8}default:\s*\"true\"\s*$")
        trusted = "github.event_name == 'push' || (github.event_name == 'workflow_dispatch' && inputs.upload == 'true')"
        self.assertEqual(ci.count(trusted), 2)
        self.assertIn("xgc2_artifact_manifest.py build", ci)
        self.assertIn("if-no-files-found: error", ci)
        self.assertIn("retention-days: 14", ci)
        self.assertIn("amd64", ci)
        self.assertIn("arm64", ci)

    def test_minimum_sdk_job_has_one_pinned_recipe_and_no_image_publication(self):
        ci = self.read("ci.yml")
        self.assertIn("check: [go, rust, node, python, matrix]", ci)
        self.assertNotIn("xgc2-build-xrpc-compat:1.0.0", ci)
        job = ci.split("  sdk-minimum:", 1)[1].split("  cpp:", 1)[0]
        self.assertIn("-f .xgc2/scripts/compat.Dockerfile", job)
        recipe = (ROOT / ".xgc2/scripts/compat.Dockerfile").read_text()
        self.assertEqual(len(re.findall(r"(?m)^FROM [^ ]+@sha256:[0-9a-f]{64}\b", recipe)), 3)
        self.assertNotIn("repository:", job)
        self.assertEqual(job.count("docker build "), 1)
        self.assertIn("--network=none --platform=linux/amd64", job)
        self.assertIn("for sdk in go rust node", job)
        self.assertIn('exit "$failed"', job)
        for marker in ("packages: write", "docker push", "upload-artifact", "secrets."):
            self.assertNotIn(marker, job)

    def test_manifest_preserves_the_caller_and_rejects_unauthorized_events(self):
        tool = ROOT / ".xgc2/scripts/xgc2_artifact_manifest.py"
        identity = runpy.run_path(str(tool))["build_identity"]
        sha = "a" * 40
        package = {"version": "1.0.0-1"}
        env = dict(GITHUB_REPOSITORY="XGroundControl/xgc-xrpc", GITHUB_REF="refs/heads/main",
                   GITHUB_SHA=sha, GITHUB_RUN_ID="27", GITHUB_EVENT_NAME="push",
                   GITHUB_WORKFLOW_REF="XGroundControl/xgc-xrpc/.github/workflows/ci.yml@refs/heads/main")
        self.assertEqual(identity(env, package)["workflow"], "ci.yml")
        dispatch = dict(env, GITHUB_EVENT_NAME="workflow_dispatch", XRPC_PREPARE_ACTION="release",
                        XRPC_EXPECTED_VERSION=package["version"], XRPC_EXPECTED_SOURCE_SHA=sha,
                        GITHUB_WORKFLOW_REF="XGroundControl/xgc-xrpc/.github/workflows/release.yml@refs/heads/main")
        self.assertEqual(identity(dispatch, package)["workflow"], "release.yml")
        for change in ({"GITHUB_EVENT_NAME": "pull_request"}, {"GITHUB_EVENT_NAME": "push"},
                       {"GITHUB_REPOSITORY": "someone/fork"}, {"GITHUB_REF": "refs/heads/other"},
                       {"XRPC_PREPARE_ACTION": "compatibility-verify"}, {"XRPC_EXPECTED_VERSION": "stale"},
                       {"XRPC_EXPECTED_SOURCE_SHA": "b" * 40}, {"GITHUB_WORKFLOW_REF": env["GITHUB_WORKFLOW_REF"]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                identity(dict(dispatch, **change), package)

    def test_release_uses_the_shared_ci_and_required_locked_inputs(self):
        release = self.read("release.yml")
        for name in ("expected_version", "expected_source_sha", "prepare_action",
                     "apt_overlay_url", "dependency_set_digest"):
            self.assertIn(name, release)
        self.assertIn("uses: ./.github/workflows/ci.yml", release)
        self.assertIn("upload: ${{ inputs.prepare_action == 'release' && 'true' || 'false' }}", release)
        for marker in ("inputs.prepare_action", "compatibility-verify",
                       "inputs.apt_overlay_url", "XGC2_APT_OVERLAY_URL",
                       "inputs.dependency_set_digest"):
            self.assertIn(marker, release)
        self.assertIn("git rev-parse HEAD", release)
        self.assertIn(".xgc2/product.yml", release)
        self.assertIn('test -z "$XGC2_DEPENDENCY_SET_DIGEST"', release)
        self.assertNotIn("continue-on-error: true", release)

    def test_release_does_not_duplicate_the_build(self):
        release = self.read("release.yml")
        for marker in (".xgc2/scripts/build-ci.sh", ".xgc2/scripts/in-image.sh",
                       "docker run", "actions/upload-artifact"):
            self.assertNotIn(marker, release)

    def test_release_permissions_stay_read_only(self):
        release = self.read("release.yml")
        permissions = release.split("permissions:", 1)[1].split("defaults:", 1)[0]
        self.assertIn("contents: read", permissions)
        for workflow in (release, self.read("ci.yml")):
            self.assertNotRegex(workflow, r"packages:|github\.token|secrets\.|docker/login-action|self-hosted")
            self.assertEqual(workflow.count("actions/checkout@"), workflow.count("persist-credentials: false"))
        self.assertNotIn("write", permissions)


if __name__ == "__main__":
    unittest.main()
