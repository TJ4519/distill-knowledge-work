"""Local records for a distillation study. All replay inputs are text."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path


ARMS = ("baseline", "skill")
CASE_KINDS = {"replay", "transfer", "restraint", "insufficient"}
VERDICTS = {"supported", "refuted", "abstain"}
FAILURE_LIMIT = 2
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
FILE_INSTRUCTION = re.compile(
    r"\b(?:read|open|consult|load|follow|see|execute|run|refer to)\s+"
    r"(?:(?:the|local|attached|bundled|companion|file|document|instructions in|script|python3?|bash)\s+)*"
    r"""[`'"]?([\w./~\\-]+\.(?:md|txt|rst|pdf|csv|jsonl?|ya?ml|toml|py|sh|js|html?|xlsx?|docx?))\b""",
    re.IGNORECASE,
)


class StudyError(ValueError):
    """The study could not advance with the supplied inputs."""


def require(condition, message):
    if not condition:
        raise StudyError(message)


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()


def digest(value):
    if isinstance(value, str):
        value = value.encode()
    return hashlib.sha256(value).hexdigest()


def identity(record):
    return digest(json_bytes(record))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_once(path, value):
    """Commit an immutable record, or confirm a repeated write agrees."""
    data = json_bytes(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temporary = Path(temp.name)
        temp.write(data)
    try:
        try:
            os.link(temporary, path)
        except FileExistsError:
            require(path.read_bytes() == data, f"Record already exists with different contents: {path}")
    finally:
        temporary.unlink()


def word(value, label):
    require(isinstance(value, str) and bool(value.strip()), f"{label} must be nonblank text")
    return value


def name(value, label):
    require(bool(NAME.fullmatch(word(value, label))) and len(value) <= 64, f"Invalid {label}: {value}")
    return value


def count(value, label, maximum):
    require(type(value) is int and 1 <= value <= maximum, f"{label} must be between 1 and {maximum}")
    return value


def read_input(root, relative):
    path = Path(word(relative, "input path"))
    resolved = (root / path).resolve()
    require(not path.is_absolute() and resolved.is_relative_to(root), f"Input must be inside the commission directory: {path}")
    require(resolved.is_file(), f"Expected a text input file: {path}")
    return word(resolved.read_text(encoding="utf-8"), str(path))


def prepare(run, commission_path):
    commission = read_json(commission_path)
    root = commission_path.resolve().parent
    reference = commission["reference"]
    events = [json.loads(line) for line in read_input(root, reference["events"]).splitlines() if line.strip()]
    event_ids = [name(event["id"], "event ID") for event in events]
    require(len(set(event_ids)) == len(event_ids), "Reference events must have unique IDs")
    for event in events:
        word(event["text"], f"event {event['id']}")
    require(reference["mark"] in event_ids, "Mark must name an observed event")

    cases = {}
    for case in commission.get("cases", []):
        case_id = name(case["id"], "case ID")
        require(case_id not in cases, f"Duplicate case: {case_id}")
        require(case["kind"] in CASE_KINDS, f"Invalid case kind: {case['kind']}")
        checks = {name(key, "check ID"): word(value, "check") for key, value in case["checks"].items()}
        require(checks, f"Case has no observable checks: {case_id}")
        cases[case_id] = {
            "kind": case["kind"], "task": read_input(root, case["task"]), "checks": checks,
        }
        if "effect_checks" in case:
            keys = case["effect_checks"]
            require(isinstance(keys, list) and keys and all(key in checks for key in keys),
                    "effect_checks must name checks in this case")
            cases[case_id]["effect_checks"] = sorted(set(keys))
        if "holdout" in case:
            cases[case_id]["holdout"] = {
                "custodian": word(case["holdout"]["custodian"], "holdout custodian"),
                "basis": word(case["holdout"]["basis"], "holdout custody evidence"),
            }
    study = {
        "reference": {
            "mark": reference["mark"], "note": word(reference["note"], "mark note"),
            "events": events, "artifact": read_input(root, reference["artifact"]),
        },
        "cases": cases,
        "model": word(commission["model"], "learner model") if cases else commission.get("model"),
        "repeats": count(commission.get("repeats", 1), "repeats", 8),
        "round_limit": count(commission.get("round_limit", 3), "round limit", 12),
    }
    save_once(run / "study.json", study)
    return {"study": identity(study), "cases": len(cases), "repeats": study["repeats"]}


def freeze(run, skill_path, lesson_path):
    study = read_json(run / "study.json")
    skill = word(skill_path.read_text(encoding="utf-8"), "candidate skill")
    targets = re.findall(r'\]\(\s*<?([^\s)>]+)', skill)
    targets += re.findall(r'^\s{0,3}\[[^\]]+\]:\s*<?([^\s>]+)', skill, re.MULTILINE)
    for target in targets:
        require(target.startswith(("#", "https://", "http://", "mailto:")),
                f"Candidate must be self-contained. Inline the local dependency: {target}")
    require(not re.search(r'(?<![\w/])(?:scripts|references|assets)/[\w.-]+', skill),
            "Inline local scripts, references and assets in the single-file candidate")
    dependency = FILE_INSTRUCTION.search(skill)
    if dependency:
        raise StudyError(f"Candidate must be self-contained. Inline the required input: {dependency.group(1)}")
    parts = skill.split("---\n", 2)
    require(len(parts) == 3 and not parts[0] and bool(parts[2].strip()), "Candidate needs YAML frontmatter and instructions")
    names = re.findall(r"^name:\s*([a-z0-9-]+)\s*$", parts[1], re.MULTILINE)
    require(len(names) == 1, "Candidate needs one plain YAML name")
    skill_name = name(names[0], "candidate name")
    require(bool(re.search(r"^description:\s*\S", parts[1], re.MULTILINE)), "Candidate needs a description")
    lesson = read_json(lesson_path)
    for field in ("cue", "action", "effect", "rival", "test"):
        word(lesson[field], f"lesson {field}")
    evidence = lesson["evidence"]
    observed = {event["id"] for event in study["reference"]["events"]}
    require(isinstance(evidence, list) and evidence and all(item in observed for item in evidence), "Lesson evidence must cite observed event IDs")
    record = {"study": identity(study), "name": skill_name, "skill": skill, "lesson": lesson}
    revision = identity(record)
    rounds = run / "revisions"
    rounds.mkdir(exist_ok=True)
    # The lock is released by the OS when this process exits, including interruption.
    with (rounds / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = rounds / f"{revision}.json"
        require(path.exists() or len(list(rounds.glob("*.json"))) < study["round_limit"], "Study revision limit reached")
        save_once(path, record)
    return {"revision": revision, "name": skill_name}


def load_revision(run, revision):
    require(bool(DIGEST.fullmatch(revision)), "Use the full revision digest printed by freeze")
    study = read_json(run / "study.json")
    candidate = read_json(run / "revisions" / f"{revision}.json")
    require(identity(candidate) == revision and candidate["study"] == identity(study), "Frozen candidate or study changed")
    return study, candidate


def dispatch(run, revision, case_id, arm, attempt):
    study, candidate = load_revision(run, revision)
    require(case_id in study["cases"] and arm in ARMS, "Unknown case or arm")
    count(attempt, "attempt", study["repeats"])
    task = study["cases"][case_id]["task"]
    prompt = task if arm == "baseline" else f"{task.rstrip()}\n\n## Working method supplied for this attempt\n\n{candidate['skill']}"
    return {
        "revision": revision, "case": case_id, "arm": arm, "attempt": attempt,
        "model": study["model"], "prompt": prompt, "prompt_sha256": digest(prompt),
    }


def trial_path(run, packet):
    return run / "trials" / packet["revision"] / f"{packet['case']}.{packet['arm']}.{packet['attempt']}.json"


def failures(slot):
    return sorted(slot.with_suffix(".failures").glob("*.json"))


def claim_exposure(run, packet):
    """Remember the first revision to receive each distinct case, including failed launches."""
    study, _ = load_revision(run, packet["revision"])
    task = study["cases"][packet["case"]]["task"]
    key = digest(task.strip())
    directory = run / "exposures"
    directory.mkdir(exist_ok=True)
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = directory / f"{key}.json"
        if path.exists():
            return
        # Imports from the earlier format can already have exposed this task.
        owners = set()
        for case_id, case in study["cases"].items():
            if case["task"].strip() == task.strip():
                for entry in (run / "trials").glob(f"*/{case_id}.*"):
                    if entry.suffix == ".json" or (entry.suffix == ".failures" and any(entry.glob("*.json"))):
                        owners.add(entry.parent.name)
        save_once(path, {"first": sorted(owners or {packet["revision"]})})


def launches(slot):
    return list(slot.with_suffix(".launches").glob("*.json"))


def require_retry(slot, reserved=None):
    reservations = {path.stem for path in launches(slot)}
    recorded = [read_json(path)["receipt"].get("launch") for path in failures(slot)]
    if reserved is not None:
        require(reserved in reservations and reserved not in recorded, "Unknown or already recorded launch reservation")
    used = len(reservations) + sum(token not in reservations for token in recorded)
    require(reserved in reservations or used < FAILURE_LIMIT, "This trial has used its one retry")


def reserve_launch(run, packet, launch):
    slot = trial_path(run, packet)
    with (run / "trials" / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        require(not slot.exists(), "This trial already has a completed artifact")
        require_retry(slot)
        save_once(slot.with_suffix(".launches") / f"{launch}.json", {"packet": identity(packet)})


def record_trial(run, packet, receipt, artifact, events=None):
    require(receipt["packet"] == identity(packet), "Capture is for a different dispatch packet")
    require(receipt["model"] == packet["model"], "Learner model differs from the frozen study model")
    for field in ("session", "host"):
        word(receipt[field], f"receipt {field}")
    require(receipt["binding"] in {"host-selected", "observed", "configured"}, "Supply the basis for the model binding")
    require(receipt["status"] in {"complete", "failed"}, "Use complete or failed trial status")
    if receipt["status"] == "complete":
        word(artifact, "delivered artifact")
        expected_delivery = "skill-supplied" if packet["arm"] == "skill" else "baseline-only"
        require(receipt["delivery"] in {expected_delivery, "unverified"}, "Capture delivery does not match its arm")
    else:
        word(receipt.get("error"), "trial failure reason")
    slot = trial_path(run, packet)
    record = {"packet": identity(packet), "receipt": receipt, "artifact": artifact, "events": events}
    destination = slot if receipt["status"] == "complete" else slot.with_suffix(".failures") / f"{identity(record)}.json"
    claim_exposure(run, packet)
    # Lock use of fresh-session IDs across revision histories as one transaction.
    directory = run / "trials"
    directory.mkdir(exist_ok=True)
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not destination.exists():
            require_retry(slot, receipt.get("launch"))
            require(not slot.exists(), "This trial already has a completed artifact")
        records = [*directory.glob("*/*.json"), *directory.glob("*/*.failures/*.json")]
        for path in records:
            if path != destination:
                require(read_json(path)["receipt"]["session"] != receipt["session"], "Use a fresh host session for each trial")
        save_once(destination, record)
    result = {"trial": identity(record), "status": receipt["status"]}
    if receipt["status"] == "failed":
        result["error"] = receipt["error"]
    return result


def all_trials(run, revision):
    study, _ = load_revision(run, revision)
    for case_id, case in study["cases"].items():
        for arm in ARMS:
            for attempt in range(1, study["repeats"] + 1):
                packet = dispatch(run, revision, case_id, arm, attempt)
                path = trial_path(run, packet)
                archived = failures(path)
                used = path if path.exists() else (archived[-1] if archived else None)
                record = read_json(used) if used is not None else None
                if record is not None:
                    require(record["packet"] == identity(packet), "Recorded trial does not match the frozen packet")
                yield packet, case, record


def blind_id(record):
    return identity(record)[:20]


def assessment(run, revision):
    trials = []
    for _, case, record in all_trials(run, revision):
        if record is not None and record["receipt"]["status"] == "complete":
            trials.append({
                "id": blind_id(record), "task": case["task"],
                "checks": case["checks"], "artifact": record["artifact"],
            })
    return {"trials": sorted(trials, key=lambda trial: trial["id"])}


def review(run, revision, review_path):
    report = read_json(review_path)
    packet = assessment(run, revision)
    require(report["assessment"] == identity(packet), "Review does not match the current blind assessment packet")
    expected = {trial["id"]: set(trial["checks"]) for trial in packet["trials"]}
    require(expected and set(report["trials"]) == set(expected), "Review must cover every completed artifact")
    for trial, checks in report["trials"].items():
        require(set(checks) == expected[trial], f"Review has missing or extra checks for {trial}")
        for finding in checks.values():
            require(finding["status"] in VERDICTS, "Use supported, refuted or abstain")
            word(finding["evidence"], "finding evidence or missing observation")
            if finding["status"] != "supported":
                word(finding.get("next_check"), "discriminating next check")
    review_id = identity(report)
    save_once(run / "reviews" / revision / f"{review_id}.json", report)
    return {"review": review_id, **verdict(run, revision, report)}


def verdict(run, revision, report=None):
    study, _ = load_revision(run, revision)
    attempts = []
    ratings = {}
    inconsistent = False
    for packet, case, record in all_trials(run, revision):
        item = {key: packet[key] for key in ("case", "arm", "attempt")}
        item["kind"] = case["kind"]
        item["holdout_declared"] = "holdout" in case
        item["failed_launches"] = len(failures(trial_path(run, packet)))
        item["status"] = "pending" if record is None else record["receipt"]["status"]
        reserved = launches(trial_path(run, packet))
        if reserved:
            item["launches_reserved"] = len(reserved)
            if record is None:
                item["status"] = "launched-without-result"
        if item["status"] == "complete":
            item["id"] = blind_id(record)
            item["binding"] = record["receipt"]["binding"]
            item["delivery"] = record["receipt"].get("delivery", "unverified")
            item["host"] = record["receipt"]["host"]
            if report is not None:
                item["checks"] = {key: value["status"] for key, value in report["trials"].get(item["id"], {}).items()}
                for key, rating in item["checks"].items():
                    unit = (case["task"], case["checks"][key], record["artifact"])
                    if ratings.setdefault(unit, rating) != rating:
                        inconsistent = True
        attempts.append(item)
    complete = all(item["status"] == "complete" for item in attempts)
    skill = [item for item in attempts if item["arm"] == "skill"]
    if inconsistent:
        return {"gate": "abstain", "reason": "Identical work received conflicting ratings. Adjudicate the review", "attempts": attempts}
    if not complete or report is None or any(not item.get("checks") for item in attempts):
        return {"gate": "abstain", "reason": "A planned trial or required assessment is unresolved", "attempts": attempts}
    if any(item["binding"] == "configured" for item in attempts):
        return {"gate": "abstain", "reason": "Learner identity needs a host selection or observed receipt for every trial", "attempts": attempts}
    if any(item["delivery"] == "unverified" for item in attempts) or len({item["host"] for item in attempts}) != 1:
        return {"gate": "abstain", "reason": "Matched host and dispatch evidence are required", "attempts": attempts}
    if any("refuted" in item["checks"].values() for item in skill):
        return {"gate": "refuted", "reason": "A required check failed in the verified skill arm", "attempts": attempts}
    if any("abstain" in item["checks"].values() for item in attempts):
        return {"gate": "abstain", "reason": "A required assessment is unresolved", "attempts": attempts}
    if not any(item["arm"] == "baseline" and item["kind"] == "transfer" and "refuted" in item["checks"].values() for item in attempts):
        return {"gate": "abstain", "reason": "The tested transfer cases showed no advantage over the baseline", "attempts": attempts}
    if any(item["kind"] != "replay" and not item["holdout_declared"] for item in attempts):
        return {"gate": "abstain", "reason": "Declare who held the fresh cases out and on what evidence", "attempts": attempts}
    cases = study["cases"]
    if {case["kind"] for case in cases.values()} != CASE_KINDS:
        return {"gate": "abstain", "reason": "Qualification needs all four case kinds", "attempts": attempts}
    seen = set()
    for case in cases.values():
        fingerprint = digest(case["task"].strip())
        if fingerprint in seen:
            return {"gate": "abstain", "reason": "Cases repeat the same task content", "attempts": attempts}
        seen.add(fingerprint)
        if case["kind"] != "replay":
            path = run / "exposures" / f"{fingerprint}.json"
            if not path.exists() or read_json(path)["first"] != [revision]:
                return {"gate": "abstain", "reason": "Fresh holdout exposure is unverified for this revision", "attempts": attempts}
    for item in attempts:
        if item["arm"] == "baseline" and item["kind"] == "transfer":
            targets = cases[item["case"]].get("effect_checks", [])
            if any(item["checks"][key] == "refuted" for key in targets):
                return {"gate": "supported", "reason": "The skill arm recovered a predeclared target miss on a fresh case", "attempts": attempts}
    return {"gate": "abstain", "reason": "No observed gain on a predeclared target judgment", "attempts": attempts}


def load_review(run, revision, review_id):
    require(bool(DIGEST.fullmatch(review_id)), "Use the full review digest")
    report = read_json(run / "reviews" / revision / f"{review_id}.json")
    require(identity(report) == review_id and report["assessment"] == identity(assessment(run, revision)), "Review is stale or altered")
    return report


def record_decision(run, revision, review_id, decision, note):
    report = load_review(run, revision, review_id)
    current = verdict(run, revision, report)
    require(decision != "adopt" or current["gate"] == "supported", "Adoption requires a supported transfer gate")
    record = {"review": review_id, "revision": revision, "decision": decision, "note": word(note, "operator decision"), "gate": current["gate"]}
    save_once(run / "decisions" / f"{revision}.json", record)
    return record
