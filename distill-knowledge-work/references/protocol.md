# Run a distillation study

Use a private run directory. Each candidate is a self-contained Markdown file with all necessary instructions inline. Each attempt consumes a single UTF-8 task packet and produces a text work product. Include the documents or excerpts the learner can read. A host can bind additional capabilities with the same access and constraints in both arms.

At freeze time the runner checks common local link, path and file-reading instructions such as `Read policy.md`. The author should also review the instructions in the context a fresh learner will actually receive. External knowledge or tools assumed in prose require a separate check.

```bash
DISTILL=distill-knowledge-work/scripts/distill.py
python3 "$DISTILL" prepare runs/decision commission.json
python3 "$DISTILL" episode runs/decision
python3 "$DISTILL" freeze runs/decision candidate.md lesson.json
```

The commission is JSON, with paths relative to its directory. To start from a single episode, supply just the reference. A frozen draft can later be exported with `skill RUN REVISION`. Begin a new qualification study when the model and fresh cases are known.

```json
{"reference":{"events":"events.jsonl","mark":"revised-note","note":"The change I valued","artifact":"final.md"}}
```

- `reference` has `events`, `mark`, `note`, and `artifact`. Supply chronological JSON Lines of visible events with `id` and `text`. Add provenance such as `kind` or `source` as needed. The `mark` must be an event ID. The `artifact` is the original delivered text. Record later interventions as their own events.
- `cases` is an array of objects with `id`, `kind`, `task`, and `checks`. Qualification requires all four case kinds `replay`, `transfer`, `restraint`, and `insufficient`. Point `task` at the allowed material and assignment. A `checks` object maps criterion IDs to observable requirements on the output. Use lower-case hyphenated IDs. On a transfer case, predeclare `effect_checks` as an array of check IDs measuring the named judgment. All required checks still apply. For qualification, include a `holdout` object with `custodian` and `basis` explaining how each fresh case was kept from the candidate author. Keep the cases and checks separate from candidate development. Qualify changes on fresh cases in a new study.
- `model` is the exact requested learner identity. `repeats` and `round_limit` default to one attempt per arm and three candidate revisions. Set them before execution. Native launches reserve their slot before the process starts. A captured learner failure returns shell status 2 and a JSON receipt. A failed launch permits one retry of that slot with a fresh session. The failed record stays available.
- `lesson.json` contains `evidence` (an array of reference event IDs), `cue`, `action`, `effect`, `rival`, and `test`. Each of the last five is a short string.

## Execute a pair

Use the revision printed by `freeze`. The Codex command launches one slot in a new temporary directory in read-only mode. Codex writes its private session log. The adapter records public execution events and reads turn model metadata when available. Keep the host’s other accessible context comparable across arms.

```bash
python3 "$DISTILL" run-codex runs/decision "$REVISION" case-id baseline
python3 "$DISTILL" run-codex runs/decision "$REVISION" case-id skill
```

For another host, use `packet` and give a fresh session only the `prompt` from the JSON return. Capture the returned work product with `record` in the same slot. Increment `--attempt` for planned repeats. Use a fresh host session for each launch.

```bash
python3 "$DISTILL" packet runs/decision "$REVISION" case-id skill
python3 "$DISTILL" record runs/decision "$REVISION" case-id skill \
  --receipt receipt.json --artifact delivered.md
```

The receipt includes `packet` from the dispatch return, exact `model`, stable `host`, unique `session`, `status` (`complete` or `failed`), and `binding`. Use `observed` for runtime corroboration, `host-selected` for a native host model selection, or `configured` if only the requested value is known. On completion, set `delivery` to `baseline-only`, `skill-supplied`, or `unverified`. On failure supply `error`. Add the basis for the observation. The program checks the declaration and packet identity. The operator checks what the host delivered.

## Review and decide

```bash
python3 "$DISTILL" assess runs/decision "$REVISION" > blind.json
python3 "$DISTILL" review runs/decision "$REVISION" blind-review.json
python3 "$DISTILL" status runs/decision "$REVISION" --review-id "$REVIEW_ID"
python3 "$DISTILL" skill runs/decision "$REVISION" > SKILL.md
```

The assessor sees case inputs, checks, and artifacts in opaque ID order. Return JSON with the `assessment` digest copied from `blind.json` and a `trials` object keyed by opaque trial ID. Each trial maps all check IDs to objects with `status`, `evidence`, and `next_check` where refuted or abstaining. Cite what was observed or specify the missing observation.

The gate requires all planned artifacts and resolved checks, matched host and dispatch evidence, documented holdout custody, and a baseline miss recovered on a predeclared target judgment on a distinct transfer task. Contradictory ratings for identical work require adjudication. The first revision exposed to a case owns its eligibility within that study, including exposure through packet export or failed execution. For studies imported from the previous release, missing target criteria or ambiguous first exposure can leave qualification open. A verified skill-side counterexample produces `refuted`. Equal outcomes or missing evidence can produce `abstain`. Judge the significance of a difference with professional review and sufficient repetition for the proposed use. Where extra instructional attention is a plausible cause, add a comparison with matched neutral guidance.

After the operator decides, call `decide RUN REVISION REVIEW_ID adopt|revise|withhold --note 'operator decision and scope'`. Adoption requires a supported gate. The record pins the exact skill and review.
