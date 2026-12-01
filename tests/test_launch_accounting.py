import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "distill-knowledge-work/scripts/distill.py"
EXAMPLE = ROOT / "examples/friday"


class LaunchAccountingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.run = root / "run"
        self.log = root / "calls"
        self.binary = root / "codex"
        self.env = {**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"], "CALLS": str(self.log)}
        self.call("prepare", self.run, EXAMPLE / "commission.json").check_returncode()
        self.rev = json.loads(self.call("freeze", self.run, EXAMPLE / "candidate.md", EXAMPLE / "lesson.json").stdout)["revision"]
        self.launch = ["run-codex", self.run, self.rev, "friday-release", "baseline"]

    def call(self, *args):
        return subprocess.run([sys.executable, str(RUNNER), *map(str, args)], env=self.env, capture_output=True, text=True)

    def set_binary(self, tail):
        self.binary.write_text("#!/bin/sh\necho launched >> \"$CALLS\"\n" + tail)
        self.binary.chmod(0o700)

    def test_early_identical_failures_count_twice_and_refuse_a_third(self):
        self.set_binary("echo provider-unavailable >&2\nexit 42\n")
        results = [self.call(*self.launch) for _ in range(3)]
        self.assertEqual([r.returncode for r in results], [2, 2, 1])
        self.assertEqual(len(self.log.read_text().splitlines()), 2)
        failures = list((self.run / "trials").glob("*/*.failures/*.json"))
        self.assertEqual(len(failures), 2)
        for path in failures:
            self.assertIn("provider-unavailable", json.loads(path.read_text())["receipt"]["error"])

    def test_interrupt_after_start_consumes_a_launch(self):
        self.set_binary("echo '{\"type\":\"thread.started\",\"thread_id\":\"s\"}'\nexec sleep 20\n")
        proc = subprocess.Popen([sys.executable, str(RUNNER), *map(str, self.launch)], env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        try:
            for _ in range(150):
                if self.log.exists():
                    break
                time.sleep(0.02)
            self.assertTrue(self.log.exists())
            os.killpg(proc.pid, signal.SIGINT)
            out, _ = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(json.loads(out)["status"], "failed")
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()
        self.set_binary("exit 42\n")
        self.assertEqual(self.call(*self.launch).returncode, 2)
        self.assertEqual(self.call(*self.launch).returncode, 1)
        self.assertEqual(len(self.log.read_text().splitlines()), 2)

    def test_external_failure_receipt_signals_failure_to_shell(self):
        args = (self.run, self.rev, "friday-release", "baseline")
        packet = json.loads(self.call("packet", *args).stdout)
        receipt = self.run.parent / "failure.json"
        receipt.write_text(json.dumps({
            "packet": packet["packet"], "model": packet["model"], "binding": "host-selected",
            "host": "external", "session": "first", "status": "failed", "error": "provider offline",
        }))
        captured = self.call("record", *args, "--receipt", receipt)
        self.assertEqual(captured.returncode, 2)
        self.assertEqual(json.loads(captured.stdout)["error"], "provider offline")
        self.assertEqual(len(list((self.run / "trials").glob("*/*.failures/*.json"))), 1)
