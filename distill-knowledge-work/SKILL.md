---
name: distill-knowledge-work
description: Distill a successful agent trajectory or marked session into a reusable skill for research, analysis, writing, decision work, or coding. Use when asked to turn a good run into a skill, teach another agent a judgment, or replay a decision with and without a candidate skill. Includes a standalone runner, abstention gates, and optional Jev evidence triage.
---

# Distill knowledge work

Run this recipe when the user names a successful episode and wants another agent to reproduce the judgment behind it. Return a versioned candidate skill, replay evidence when execution is available, and a recommendation tied to that evidence. The operator decides whether to adopt.

The runner uses Python 3.10 or later on macOS or Linux. New trials require a supported Codex CLI model or another agent host. Jev requires TypeSafe access.

## 1. Prepare the marked episode

Read [the runner protocol](references/protocol.md). Bind the commission, the moment the user valued, the evidence and permissions available then, and the actual work product. Preserve later feedback with its position in the event sequence. Use visible messages, tool results, edits, and checks. Mark gaps in the evidence.

A single marked run is enough to prepare a draft. Write the reference events, final artifact, and reference-only commission described in the runner protocol. Freeze the draft with its lesson and report it as provisional. When qualification is requested, create a separate study with the original reference, the candidate, and the sealed comparison plan.

Start the replay before the behavior to be tested. Give the learner source access if finding a passage was the move. Supply the passage if applying it was the move. Plan a matched baseline and skill comparison with an original replay, a fresh transfer case, a similar case that calls for restraint, and an evidence gap that should produce a conditional answer or a withheld decision. Have an independent custodian prepare and retain fresh tasks and checks while the candidate is written.

Run `prepare RUN COMMISSION` and `episode RUN` using `scripts/distill.py`.

## 2. Distill the decision

Inspect the cue visible at the time, the action that followed, and the downstream change the operator valued. Name a rival explanation such as user steering, access to a better source, or a second attempt. Design a check that would distinguish it. If a transferable move remains unsupported, report what evidence would resolve it.

For long traces, read marked moments and explicit corrections first. Use [Jev-assisted evidence review](references/jev-triage.md) when bounded excerpts are sufficient and permitted. Read original evidence for consequential claims.

Write a short, self-contained `SKILL.md`. Inline any procedure a learner will need. Describe the move with invocation cues, source or tool requirements, the decision rule, its boundary, what to update, and how to verify the finished work. Name the checks that would demonstrate this particular move. Compare with a generic recheck under equal effort if extra attention could explain the original result. Keep the reference solution and evaluator feedback with the operator. Record the evidence IDs and causal test in the lesson record, then run `freeze RUN SKILL LESSON`.

## 3. Replay the frozen candidate

Check the target host and model first. Execute each declared case in both arms in fresh contexts. Use `run-codex RUN REVISION CASE ARM` for an available Codex model, or use `packet RUN REVISION CASE ARM` and hand the host only the returned `prompt`. Capture the exact delivered work and the model, session, and dispatch evidence with `record`. The execution host owns the access boundary. Keep future evidence, reviewed answers, and the reference artifact with the operator.

Use `status RUN REVISION` to resume pending slots and retry a transient failure within the bound. In a managed harness, use its native replay facility with the same packet and capture contract.

## 4. Assess and challenge

Use `assess RUN REVISION` to prepare work products and fixed checks for a fresh assessor. Ask for evidence from the artifacts and original task. Accept alternatives that meet the same professional purpose. Review first without arm labels or the candidate. Use the execution record afterward to investigate discovery, evidence access, scope, and propagation.

A supported check cites the evidence. A refuted check cites the material failure and a discriminating next check. An abstention identifies the missing observation and how to obtain it. Run `review RUN REVISION REVIEW_FILE` to bind the review to the artifacts.

## 5. Revise or return

Locate the earliest observed gap that explains a missed outcome. Repair the setup, rubric, or skill there. Use exposed cases for development and commission fresh cases for later qualification. Preserve attempt and revision history. Stop at the trial bound or when the evidence supports a scoped decision.

Return the exact skill via `skill RUN REVISION`, review findings, the strongest evidence of transfer or the reason the gate abstained, and any limitations. Record the operator’s decision with `decide`.
