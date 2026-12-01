# Jev-assisted evidence review

Use Jev to prioritize specific claim and source pairs after a run. The source record remains available for the analyst. Always inspect the moments the operator highlighted.

Prepare a text window with `claim_event` and `source_event` pointing to exact observation IDs, `claim` quoting the observed assertion verbatim, and `source` quoting the observed passage verbatim. Choose evidence available at the decision if the question is what the agent could know then. For a question about what changed, compare the observed before and after artifacts separately.

Set `as_of` to the last event available at the decision (defaults to the mark). Both excerpts must occur in their referenced events by that cutoff. Keep any analyst paraphrase in the lesson record. Preview the request and inspect the excerpts before sending them to the provider.

```bash
python3 distill-knowledge-work/scripts/distill.py jev window.json --run runs/decision
```

To submit an approved excerpt, configure `TYPESAFE_API_KEY` and use the same command with `--live`. The default model selector is `jev-1.14.0`. Set `--model` for the TypeSafe model available to you. [TypeSafe API and request format](https://docs.typesafe.ai/primitives/choice)

The CLI records the event IDs, submitted question and returned result. A likely narrowing or contradiction moves up the reading queue. An uncertain judgment, unavailable credential, or provider error routes to direct source reading. Keep the final decision and its causal interpretation with the analyst.

To evaluate whether triage helps, compare the same labeled trace windows with direct and Jev-assisted review. Include an important cue the original agent failed to call out and a routine passage with similar wording. Record consequential episodes missed, analyst review effort, and actual call cost where observed.
