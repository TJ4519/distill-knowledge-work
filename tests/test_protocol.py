import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "distill-knowledge-work" / "scripts"))

import jev
import protocol as study


class StudyTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.run = self.root / "runs" / "example"
        self.write("events.jsonl", '{"id":"mark","text":"REFERENCE-ONLY"}\n')
        self.write("reference.md", "REFERENCE-RESULT")
        self.write("task.md", "A source permits an operational decision.")
        self.write("draft.md", "---\nname: reconcile-claims\ndescription: Reconcile a claim.\n---\nRead the governing source.")
        self.write("lesson.json", dict(evidence=["mark"], cue="cue", action="action", effect="effect", rival="rival", test="test"))
        self.commission = {
            "reference": {"events": "events.jsonl", "mark": "mark", "note": "why", "artifact": "reference.md"},
            "cases": [
                {"id": kind, "kind": kind, "task": f"{kind}.md", "checks": {"scope": "ASSESSOR-ONLY"},
                 "effect_checks": ["scope"],
                 "holdout": {"custodian": "test judge", "basis": "predeclared test fixture"}}
                for kind in sorted(study.CASE_KINDS)
            ],
            "model": "example-model", "round_limit": 1,
        }
        for case in self.commission["cases"]:
            self.write(case["task"], "Assess the record for " + case["id"])
        self.prepare()
        self.revision = self.freeze()

    def write(self, filename, data):
        path = self.root / filename
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return path

    def prepare(self):
        study.prepare(self.run, self.write("commission.json", self.commission))

    def freeze(self):
        return study.freeze(self.run, self.root / "draft.md", self.root / "lesson.json")["revision"]

    def record(self, dispatch, **changes):
        packet_id = study.identity(dispatch)
        receipt = {
            "packet": packet_id, "session": packet_id, "model": dispatch["model"],
            "host": "test-only", "binding": "observed", "status": "complete",
            "delivery": "skill-supplied" if dispatch["arm"] == "skill" else "baseline-only",
        }
        receipt.update(changes)
        artifact = "Keep the original population."
        if dispatch["arm"] == "baseline" and dispatch["case"] == "transfer":
            artifact = "Use the expanded population."
        return study.record_trial(self.run, dispatch, receipt, artifact)

    def trials(self, **changes):
        for packet, _, _ in list(study.all_trials(self.run, self.revision)):
            self.record(packet, **changes)

    def report(self, transfer_miss=True, abstain=False):
        packet = study.assessment(self.run, self.revision)
        verdicts = {}
        for dispatch, _, trial in study.all_trials(self.run, self.revision):
            if trial is None:
                continue
            status = "supported"
            if dispatch["case"] == "transfer" and dispatch["arm"] == "baseline" and transfer_miss:
                status = "refuted"
            if dispatch["case"] == "insufficient" and dispatch["arm"] == "skill" and abstain:
                status = "abstain"
            verdicts[study.blind_id(trial)] = {"scope": {"status": status, "evidence": "memo basis", "next_check": "check source"}}
        return {"assessment": study.identity(packet), "trials": verdicts}

    def verify(self, **options):
        return study.review(self.run, self.revision, self.write("review.json", self.report(**options)))

    def test_only_allowlisted_material_reaches_a_trial(self):
        baseline = study.dispatch(self.run, self.revision, "transfer", "baseline", 1)["prompt"]
        treatment = study.dispatch(self.run, self.revision, "transfer", "skill", 1)["prompt"]
        self.assertIn(baseline, treatment)
        self.assertNotIn("Read the governing source", baseline)
        self.assertIn("Read the governing source", treatment)
        for excluded in ("REFERENCE-ONLY", "REFERENCE-RESULT", "ASSESSOR-ONLY"):
            self.assertNotIn(excluded, treatment)

    def test_repeated_prepare_and_freeze_preserve_exact_inputs(self):
        self.prepare()
        self.assertEqual(self.freeze(), self.revision)
        self.write("transfer.md", "changed")
        with self.assertRaises(study.StudyError):
            self.prepare()
        self.write("draft.md", "---\nname: other\ndescription: Other\n---\nChanged instructions.")
        with self.assertRaisesRegex(study.StudyError, "revision limit"):
            self.freeze()

    def test_capture_rejects_mismatched_or_reused_session(self):
        first = study.dispatch(self.run, self.revision, "transfer", "baseline", 1)
        second = study.dispatch(self.run, self.revision, "transfer", "skill", 1)
        with self.assertRaisesRegex(study.StudyError, "different dispatch"):
            self.record(first, packet="wrong")
        self.assertEqual(self.record(first, session="trial"), self.record(first, session="trial"))
        with self.assertRaisesRegex(study.StudyError, "fresh host session"):
            self.record(second, session="trial")

    def test_incomplete_or_abstaining_review_blocks_adoption(self):
        self.assertEqual(study.verdict(self.run, self.revision)["gate"], "abstain")
        self.trials()
        review = self.verify(abstain=True)
        self.assertEqual(review["gate"], "abstain")
        with self.assertRaisesRegex(study.StudyError, "supported transfer gate"):
            study.record_decision(self.run, self.revision, review["review"], "adopt", "simulated decision")

    def test_no_observed_uplift_abstains(self):
        self.trials()
        self.assertEqual(self.verify(transfer_miss=False)["gate"], "abstain")

    def test_gain_without_holdout_custody_abstains(self):
        self.run = self.root / "runs" / "unbound"
        for case in self.commission["cases"]:
            case.pop("holdout")
        self.prepare()
        self.revision = self.freeze()
        self.trials()
        result = self.verify()
        self.assertEqual(result["gate"], "abstain")
        self.assertIn("held the fresh cases", result["reason"])

    def test_transient_failure_can_retry_and_preserves_the_first_receipt(self):
        packet = study.dispatch(self.run, self.revision, "replay", "baseline", 1)
        self.record(packet, status="failed", error="timed out", session="first")
        self.assertFalse(study.trial_path(self.run, packet).exists())
        with self.assertRaisesRegex(study.StudyError, "fresh host session"):
            self.record(packet, session="first")
        self.record(packet, session="retry")
        slot = study.trial_path(self.run, packet)
        self.assertEqual(study.read_json(slot)["receipt"]["session"], "retry")
        self.assertEqual(study.read_json(study.failures(slot)[0])["receipt"]["error"], "timed out")

    def test_gate_holds_when_model_is_only_configured(self):
        self.trials(binding="configured")
        self.assertEqual(self.verify()["gate"], "abstain")

    def new_study(self, label):
        self.run = self.root / "runs" / label
        self.prepare()
        self.revision = self.freeze()

    def test_reference_only_draft_can_be_frozen_and_exported(self):
        del self.commission["cases"], self.commission["model"]
        self.new_study("draft")
        self.assertEqual(study.load_revision(self.run, self.revision)[1]["skill"], (self.root / "draft.md").read_text())
        self.assertEqual(study.verdict(self.run, self.revision)["gate"], "abstain")

    def test_dangling_local_resource_fails_at_freeze(self):
        skill = self.root / "draft.md"
        original = skill.read_text()
        for instruction in ("Read [procedure](guide.md).", "Read policy.md before answering.",
                            "Consult the bundled file `limits.yaml`.", "Run python3 rules.py."):
            with self.subTest(instruction=instruction):
                skill.write_text(original + "\n" + instruction)
                with self.assertRaisesRegex(study.StudyError, "self-contained"):
                    self.freeze()

    def test_output_filename_is_allowed(self):
        skill = self.root / "draft.md"
        skill.write_text(skill.read_text() + "\nWrite the resulting handoff to report.md.")
        self.new_study("output-name")
        self.assertTrue(self.revision)

    def test_conflicting_ratings_for_identical_work_abstain(self):
        self.trials()
        report = self.report()
        packet = study.dispatch(self.run, self.revision, "replay", "baseline", 1)
        unit = study.blind_id(study.read_json(study.trial_path(self.run, packet)))
        report["trials"][unit]["scope"]["status"] = "refuted"
        result = study.review(self.run, self.revision, self.write("conflict.json", report))
        self.assertEqual(result["gate"], "abstain")
        self.assertIn("conflicting ratings", result["reason"])
        with self.assertRaises(study.StudyError):
            study.record_decision(self.run, self.revision, result["review"], "adopt", "probe")

    def test_incidental_gain_does_not_qualify(self):
        transfer = next(c for c in self.commission["cases"] if c["kind"] == "transfer")
        transfer["checks"]["decision"] = "Makes correct decision."
        transfer["effect_checks"] = ["decision"]
        self.new_study("incidental")
        self.trials()
        report = self.report()
        for p, _, rec in study.all_trials(self.run, self.revision):
            if p["case"] == "transfer":
                report["trials"][study.blind_id(rec)]["decision"] = {"status": "supported", "evidence": "Same decision"}
        result = study.review(self.run, self.revision, self.write("incidental.json", report))
        self.assertEqual(result["gate"], "abstain")
        self.assertIn("target judgment", result["reason"])

    def test_replay_copy_under_another_filename_cannot_qualify(self):
        self.write("transfer.md", (self.root / "replay.md").read_text())
        self.new_study("copy")
        self.trials()
        self.assertEqual(self.verify()["gate"], "abstain")

    def test_unverified_skill_delivery_cannot_refute_the_method(self):
        for label, changes, expected in (("unverified", {"delivery": "unverified"}, "abstain"),
                                         ("verified", {}, "refuted")):
            with self.subTest(label=label):
                self.new_study(label)
                self.trials(**changes)
                report = self.report()
                for p, _, rec in study.all_trials(self.run, self.revision):
                    if p["case"] == "transfer" and p["arm"] == "skill":
                        report["trials"][study.blind_id(rec)]["scope"]["status"] = "refuted"
                result = study.review(self.run, self.revision, self.write("review.json", report))
                self.assertEqual(result["gate"], expected)

    def test_later_exposure_cannot_reverse_an_adopted_decision(self):
        self.commission["round_limit"] = 2
        self.new_study("history")
        self.trials()
        first = self.revision
        original = self.verify()
        saved = study.record_decision(self.run, first, original["review"], "adopt", "within scope")
        f = self.root / "draft.md"
        f.write_text(f.read_text() + "\nRead the identifying record.")
        self.revision = self.freeze()
        self.trials()
        self.assertEqual(self.verify()["gate"], "abstain")
        self.assertEqual(study.record_decision(self.run, first, original["review"], "adopt", "within scope"), saved)

    def test_partial_or_dispatched_holdout_is_exposure(self):
        for kind in ("dispatch", "partial"):
            with self.subTest(kind=kind):
                self.commission["round_limit"] = 2
                self.new_study(kind)
                p = study.dispatch(self.run, self.revision, "transfer", "skill", 1)
                if kind == "dispatch":
                    study.claim_exposure(self.run, p)
                else:
                    self.record(p, status="failed", error="partial response")
                f = self.root / "draft.md"
                f.write_text(f.read_text() + "\nCheck the evidence again.")
                self.revision = self.freeze()
                self.trials()
                self.assertEqual(self.verify()["gate"], "abstain")

    def test_review_has_no_arm_labels_and_binds_to_the_artifacts(self):
        self.trials()
        blind = study.assessment(self.run, self.revision)
        self.assertEqual(set(blind["trials"][0]), {"id", "task", "checks", "artifact"})
        review = self.verify()
        self.assertEqual(review["gate"], "supported")
        path = next((self.run / "trials" / self.revision).glob("*.json"))
        record = study.read_json(path)
        record["artifact"] = "changed since assessment"
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(study.StudyError, "stale or altered"):
            study.load_review(self.run, self.revision, review["review"])


class JevTest(unittest.TestCase):
    def test_no_key_falls_back_to_the_original_source(self):
        window = dict(claim_event="claim", source_event="source", claim="All teams", source="Two of five")
        with patch.dict(os.environ, {}, clear=True):
            preview = jev.triage(window, "example-jev", False)
            live = jev.triage(window, "example-jev", True)
        self.assertEqual(preview["status"], "preview")
        self.assertEqual(live["status"], "unavailable")
        self.assertEqual(live["route"], "read-source")
        self.assertEqual(preview["request"]["state"], {"claim": "All teams", "source": "Two of five"})


if __name__ == "__main__":
    unittest.main()
