"""The wheel and Debian consumers share one bounded installed-code check."""
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch


CHECK = runpy.run_path(str(Path(__file__).with_name("check-install.py")))


class InstalledPythonTest(unittest.TestCase):
    def exercise(self, fail=None, identity=None):
        calls, cleanup = [], []
        identity = identity or {}

        class Owner:
            def __init__(self, *args, **options):
                self.options = options

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                cleanup.append("owner")

            def json(self, path, value, **options):
                self.check_identity()
                calls.append((path, value, options))
                if fail == value["n"]:
                    raise RuntimeError("request failed")
                return value

            def check_identity(self):
                if self.options.get("instance_id") != identity.get("instance_id"):
                    raise RuntimeError("wrong instance")

        runtime = Mock()
        runtime.close.side_effect = lambda: cleanup.append("runtime")
        scope = dict(os=os, tempfile=tempfile, Host=Owner, Client=Owner, Runtime=lambda **kw: runtime,
                     identity=identity, Limits=lambda: Mock(call_timeout=30.0))
        if fail is None:
            exec(CHECK["PYTHON_ROUND_TRIP"], scope)
        else:
            with self.assertRaisesRegex(RuntimeError, "request failed"):
                exec(CHECK["PYTHON_ROUND_TRIP"], scope)
        self.assertEqual(cleanup, ["owner", "owner", "runtime"])
        return calls

    def test_one_cold_request_then_one_default_request(self):
        for identity in ({}, {"instance_id": "declared"}):
            self.assertEqual(self.exercise(identity=identity), [
                ("/echo", {"n": 0}, {"timeout": 30.0}), ("/echo", {"n": 1}, {}),
            ])

    def test_neither_failed_request_is_retried(self):
        for failure in [0, 1]:
            self.assertEqual(len(self.exercise(fail=failure)), failure + 1)

    def test_stalled_interpreter_is_a_failure(self):
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("python", 180)) as run:
            with self.assertRaisesRegex(ValueError, "did not exit"):
                CHECK["installed_python"](["python", "-I"])
            self.assertEqual(run.call_args[1]["timeout"], 180)


if __name__ == "__main__":
    unittest.main()
