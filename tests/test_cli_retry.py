import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "distill-knowledge-work" / "scripts" / "distill.py"
EXAMPLE = ROOT / "examples" / "friday"


class RetryTest(unittest.TestCase):
    def test_timed_out_launch_is_retained_across_processes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root / "study"
            executable = root / "codex"
            executable.write_text(
                f"#!{sys.executable}\n"
                "import os, sys, time, json, uuid\n"
                "from pathlib import Path\n"
                "marker = Path(os.environ['KW_DISTILL_TEST_MARKER'])\n"
                "prompt = sys.stdin.read()\n"
                "assert 'Friday release brief' in prompt\n"
                "print(json.dumps(dict(type='thread.started', thread_id=str(uuid.uuid4()))), flush=True)\n"
                "if not marker.exists():\n"
                "    marker.touch()\n"
                "    time.sleep(15)\n"
                "print(json.dumps(dict(type='item.completed', item=dict(type='agent_message', text='A delivered brief.'))))\n"
                "print(json.dumps(dict(type='turn.completed')))\n",
                encoding="utf-8",
            )
            executable.chmod(0o700)
            environment = {
                **os.environ, "PATH": f"{root}{os.pathsep}{os.environ['PATH']}",
                "KW_DISTILL_TEST_MARKER": str(root / "invoked"),
            }

            def call(*arguments, expected_exit=0):
                result = subprocess.run(
                    [sys.executable, str(RUNNER), *map(str, arguments)], env=environment,
                    text=True, capture_output=True,
                )
                self.assertEqual(result.returncode, expected_exit, result.stderr)
                return json.loads(result.stdout)

            call("prepare", run, EXAMPLE / "commission.json")
            revision = call("freeze", run, EXAMPLE / "candidate.md", EXAMPLE / "lesson.json")["revision"]
            arguments = ("run-codex", run, revision, "friday-release", "baseline")
            self.assertEqual(call(*arguments, "--timeout", 1, expected_exit=2)["status"], "failed")
            completed = call(*arguments, "--timeout", 5)
            self.assertEqual(completed["status"], "complete")
            self.assertEqual(call(*arguments, "--timeout", 5), completed)
            status = call("status", run, revision)
            slot = next(row for row in status["attempts"] if row["case"] == "friday-release" and row["arm"] == "baseline")
            self.assertEqual(slot["failed_launches"], 1)
            self.assertEqual(slot["binding"], "configured")


if __name__ == "__main__":
    unittest.main()
