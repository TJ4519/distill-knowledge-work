"""Walk the runner through a recorded comparison, with no model calls."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
RUNNER = HERE.parents[1] / "distill-knowledge-work" / "scripts" / "distill.py"


def call(*arguments):
    return json.loads(subprocess.check_output([sys.executable, str(RUNNER), *map(str, arguments)]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--followup", action="store_true", help="Replay the second recorded comparison")
    suffix = "-followup" if parser.parse_args().followup else ""
    records = HERE / f"recorded{suffix}"
    with TemporaryDirectory(prefix="distill-example-") as directory:
        workspace = Path(directory)
        run = workspace / "study"
        call("prepare", run, HERE / f"commission{suffix}.json")
        revision = call("freeze", run, HERE / "candidate.md", HERE / "lesson.json")["revision"]
        for observation in json.loads((records / "index.json").read_text()):
            receipt = workspace / "receipt.json"
            receipt.write_text(json.dumps(observation["receipt"]), encoding="utf-8")
            call(
                "record", run, revision, observation["case"], observation["arm"],
                "--receipt", receipt, "--artifact", records / observation["artifact"],
            )
        result = call("review", run, revision, records / "review.json")
        decision = call(
            "decide", run, revision, result["review"], "withhold",
            "--note", "Both arms met the frozen checks in this recorded demonstration.",
        )
        if result["gate"] != "abstain" or decision["decision"] != "withhold":
            raise SystemExit("Recorded example returned an unexpected disposition")
        print(f"Revision {revision}")
        print(f"Gate {result['gate']}. {result['reason']}.")
        print(f"{len(result['attempts'])} recorded attempts. Disposition {decision['decision']}.")


if __name__ == "__main__":
    main()
