#!/usr/bin/env python3
"""Prepare, replay and assess a standalone knowledge-work distillation study."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from protocol import (
    ARMS, StudyError, assessment, claim_exposure, dispatch, freeze, identity, json_bytes, load_review,
    load_revision, prepare, read_json, record_decision, record_trial, reserve_launch, review, trial_path, verdict,
)


def run_codex(run, packet, timeout):
    destination = trial_path(run, packet)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if destination.exists():
            existing = read_json(destination)
            if existing["packet"] != identity(packet):
                raise StudyError("Recorded trial does not match this packet")
            return {"trial": identity(existing), "status": existing["receipt"]["status"]}
        claim_exposure(run, packet)
        launch = str(uuid4())
        reserve_launch(run, packet, launch)
        return invoke_codex(run, packet, timeout, launch)


def invoke_codex(run, packet, timeout, launch):
    command = [
        "codex", "-a", "never", "exec", "--ignore-user-config", "--ignore-rules",
        "--skip-git-repo-check", "--sandbox", "read-only", "--json",
        "--model", packet["model"], "-",
    ]
    with tempfile.TemporaryDirectory(prefix="distill-replay-") as workspace:
        try:
            process = subprocess.run(
                command, input=packet["prompt"], text=True, capture_output=True,
                cwd=workspace, timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired as error:
            stdout = error.stdout or b""
            return capture_codex(run, packet, stdout.decode(errors="replace"), "Codex timed out", launch)
        except (KeyboardInterrupt, OSError) as error:
            return capture_codex(run, packet, "", str(error) or "Codex interrupted", launch)
    failure = None if process.returncode == 0 else f"Codex exited with status {process.returncode}: {process.stderr.strip()[-1500:]}"
    return capture_codex(run, packet, process.stdout, failure, launch)


def observed_model(session):
    """Read only the model binding from this invocation's native turn records."""
    if not session:
        return None
    try:
        session = str(UUID(session))
    except ValueError:
        return None
    session_root = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser() / "sessions"
    models = set()
    for offset in (-1, 0, 1):
        day = session_root / (date.today() + timedelta(days=offset)).strftime("%Y/%m/%d")
        for rollout in day.glob(f"rollout-*-{session}.jsonl"):
            with rollout.open(encoding="utf-8") as stream:
                for line in stream:
                    if '"turn_context"' in line:
                        event = json.loads(line)
                        if event.get("type") != "turn_context":
                            continue
                        model = event.get("payload", {}).get("model")
                        if isinstance(model, str) and model:
                            models.add(model)
    if len(models) > 1:
        raise StudyError("Native receipt contains multiple learner model identities")
    return next(iter(models), None)


def capture_codex(run, packet, stdout, failure, launch):
    events = []
    session = None
    artifact = ""
    completed = False
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        event_type = event.get("type")
        if event_type == "thread.started":
            session = event.get("thread_id")
        elif event_type == "item.completed":
            item = event.get("item", {})
            if item.get("type") == "agent_message":
                artifact = item.get("text", "")
            if item.get("type") in {"agent_message", "command_execution", "mcp_tool_call"}:
                events.append(event)
        elif event_type in {"turn.completed", "turn.failed", "error"}:
            events.append(event)
            if event_type == "turn.completed":
                completed = True
            elif event_type == "turn.failed":
                failure = event.get("error", {}).get("message") or failure or "Turn failed"
    if not completed or not artifact.strip():
        failure = failure or "Codex did not complete with a final artifact"
    try:
        model = observed_model(session)
    except (OSError, ValueError) as error:
        model = None
        failure = failure or f"Could not verify native session metadata: {error}"
    if model is not None and model != packet["model"]:
        failure = f"Codex used {model} instead of the frozen learner model"
    receipt = {
        "packet": identity(packet), "model": packet["model"],
        "binding": "observed" if model == packet["model"] else "configured",
        "host": "codex-exec", "session": session or f"failed-{launch}", "launch": launch,
        "status": "failed" if failure else "complete",
        "delivery": "skill-supplied" if packet["arm"] == "skill" else "baseline-only",
    }
    if failure:
        receipt["error"] = failure
    return record_trial(run, packet, receipt, artifact, events)


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    operations = root.add_subparsers(dest="operation", required=True)

    for operation, help_text in {
        "prepare": "Stage a marked reference and freeze the comparison plan",
        "episode": "Print the marked reference for the author",
        "freeze": "Freeze a candidate skill with its evidence and causal hypothesis",
        "packet": "Print one fresh learner's input and its identity",
        "record": "Retain a result from any agent host against its packet",
        "run-codex": "Run one packet with Codex CLI and retain its observable result",
        "assess": "Export artifacts and checks for an assessor without arm labels",
        "review": "Record an evidence-backed, candidate-bound assessment",
        "status": "Report missing or failed trial slots and any supported gate",
        "skill": "Print the exact frozen candidate skill",
        "decide": "Record the operator's disposition for a reviewed revision",
        "jev": "Prepare or submit a bounded source-to-claim question to Jev",
    }.items():
        command = operations.add_parser(operation, help=help_text)
        if operation == "jev":
            command.add_argument("window", type=Path)
            command.add_argument("--run", type=Path, help="Study containing the observed events")
            command.add_argument("--model", default="jev-1.14.0")
            command.add_argument("--live", action="store_true")
            continue
        command.add_argument("run", type=Path)
        if operation == "prepare":
            command.add_argument("file", type=Path)
        if operation == "freeze":
            command.add_argument("skill", type=Path)
            command.add_argument("lesson", type=Path)
        if operation in {"packet", "record", "run-codex", "assess", "review", "status", "skill", "decide"}:
            command.add_argument("revision")
        if operation == "review":
            command.add_argument("file", type=Path)
        if operation in {"packet", "record", "run-codex"}:
            command.add_argument("case")
            command.add_argument("arm", choices=ARMS)
            command.add_argument("--attempt", type=int, default=1)
        if operation == "record":
            command.add_argument("--receipt", type=Path, required=True)
            command.add_argument("--artifact", type=Path)
        if operation == "run-codex":
            command.add_argument("--timeout", type=int, default=180)
        if operation == "status":
            command.add_argument("--review-id")
        if operation == "decide":
            command.add_argument("review_id")
            command.add_argument("decision", choices=("adopt", "revise", "withhold"))
            command.add_argument("--note", required=True)
    return root


def execute(args):
    op = args.operation
    if op == "jev":
        from jev import triage

        reference = read_json(args.run / "study.json")["reference"] if args.run else None
        return triage(read_json(args.window), args.model, args.live, reference)
    run = args.run
    if op == "prepare":
        return prepare(run, args.file)
    if op == "episode":
        return read_json(run / "study.json")["reference"]
    if op == "freeze":
        return freeze(run, args.skill, args.lesson)
    revision = args.revision
    if op == "assess":
        packet = assessment(run, revision)
        return {"assessment": identity(packet), **packet}
    if op == "review":
        return review(run, revision, args.file)
    if op == "status":
        return verdict(run, revision, load_review(run, revision, args.review_id) if args.review_id else None)
    if op == "skill":
        return load_revision(run, revision)[1]["skill"]
    if op == "decide":
        return record_decision(run, revision, args.review_id, args.decision, args.note)
    packet = dispatch(run, revision, args.case, args.arm, args.attempt)
    if op == "packet":
        claim_exposure(run, packet)
        return {"packet": identity(packet), **packet}
    if op == "record":
        artifact = args.artifact.read_text(encoding="utf-8") if args.artifact else ""
        return record_trial(run, packet, read_json(args.receipt), artifact)
    if args.timeout < 1:
        raise StudyError("Timeout must be positive")
    return run_codex(run, packet, args.timeout)


def main():
    args = parser().parse_args()
    try:
        result = execute(args)
        sys.stdout.buffer.write(result.encode() if isinstance(result, str) else json_bytes(result))
        if args.operation in {"run-codex", "record"} and result["status"] == "failed":
            return 2
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"distill: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
