# Distill Knowledge Work

Turn a successful agent run into a reusable skill for research, analysis, writing, or decisions. Mark the moment you want another agent to learn. The recipe recovers the evidence, writes a candidate `SKILL.md`, and compares fresh agents with and without it. A Python runner keeps the inputs, attempts, and review tied to the version tested.

## A right calculation can still produce a wrong instruction

In the worked example, an approved correction reduced Birch’s eligible inspections from 96 to 90. A Terra agent kept the 69 completed inspections, ignored an attractive 84% headline that included training, and correctly calculated 21 outstanding. Its first brief still told the director to increase staffing in the headline while the body said the opposite. A recheck corrected the instruction and supplied the figures for the dashboard.

The [candidate skill](examples/friday/candidate.md) teaches a specific move. When a partial correction changes a material premise, recompute the dependent decisions and reconcile every instruction a reader might act on. The runner tests that move on the original task and on unfamiliar cases where applying a correction, exercising restraint, and withholding an unsupported decision are all observable.

Sixteen fresh Terra attempts across two comparisons met every frozen check, including the baseline attempts. The gate abstained on added benefit. The [worked example](examples/friday/README.md) includes the actual artifacts and blinded assessments.

In a separate cold-start exercise, a fresh Terra agent found the operator among five installed methods and used it to distill an unseen archive handoff. Another agent doing an ordinary handoff left it unopened. The resulting candidate, generic recheck, and baseline all met the checks on the new transfer task. [Discovery and cold-start results](examples/elm-quay/README.md)

## Install and use

Install from GitHub with the Agent Skills CLI and select your host if prompted.

```bash
npx skills add TJ4519/distill-knowledge-work --skill distill-knowledge-work
```

The [skill entry point](distill-knowledge-work/SKILL.md) can also be copied with its `scripts` and `references` directories into your host’s skill directory. The runner uses Python 3.10 or later on macOS or Linux. An authenticated Codex CLI can launch supported models, or another agent host can run the exported packets and return artifacts.

> Distill the release brief run into a skill. I want another agent to notice what an approved correction changes and update every recommendation that depends on it. Compare fresh attempts with and without the skill.

Try the recorded example from a checkout. This rebuilds the study from the captured inputs and artifacts locally.

```bash
python3 examples/friday/replay-recorded.py
python3 examples/friday/replay-recorded.py --followup
```

## The recipe

| Step | What it gives you |
| --- | --- |
| `prepare` and `episode` | The selected moment, observable evidence, and a frozen comparison plan. |
| `freeze` | A versioned skill with the cue, action, effect, rival explanation, and a test. |
| `packet` and `record`, or `run-codex` | Matched attempts with the ordinary task as the baseline. A failed launch can be retried once while preserving its receipt. |
| `assess` and `review` | Arm-blind work products and evidence-backed verdicts. A reviewer can support, refute, or abstain on each check. |
| `decide` and `skill` | The operator’s disposition and the exact frozen skill text. |

Jev is optional. Give it a bounded claim and source passage when finding consequential evidence is expensive. It suggests where to look, and the analyst checks the original evidence. The recipe also runs through direct evidence review. [Jev setup](distill-knowledge-work/references/jev-triage.md)

With a harness that already owns replay, the exported `prompt` and capture receipt can sit on either side of its trial runner. For Knowledge Work SDLC, use the frozen case as a fixed starting point in `kw-replay`. [Runner commands and record formats](distill-knowledge-work/references/protocol.md)

The versioned replay loop is inspired by [Sybil Solutions’ Skill Distill](https://github.com/sybil-solutions/skill-distill). The package follows the [Agent Skills specification](https://agentskills.io/specification).
