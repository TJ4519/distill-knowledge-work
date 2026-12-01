"""Optional Jev source-to-claim triage. The caller supplies the excerpt."""

import json
import http.client
import math
import os
import urllib.error
import urllib.request

from protocol import identity, require, word


ENDPOINT = "https://api.typesafe.ai/v1/systemone"
CRITERIA = {
    "supports": "Supports the claim as written for its full scope.",
    "narrows": "Supports the claim only for an explicitly smaller scope.",
    "contradicts": "Says something incompatible about the same measure and scope.",
    "unrelated": "Concerns a different claim or subject.",
    "insufficient": "The supplied text does not establish the relation.",
}


def triage(window, model, live, reference=None):
    anchors = [word(window[field], field) for field in ("claim_event", "source_event")]
    state = {field: word(window[field], field) for field in ("claim", "source")}
    require(sum(len(value) for value in state.values()) <= 16000, "Select a smaller excerpt for the Jev window")
    payload = {
        "model": model,
        "state": state,
        "questions": {"relation": {
            "type": "choice",
            "instructions": "What is the relationship of the evidence in `source` to the specific claim in `claim`?",
            "criteria": CRITERIA,
        }},
    }
    record = {"events": anchors, "question_version": 1, "request": payload, "grounded": False}
    if reference is not None:
        events = {event["id"]: (i, event["text"]) for i, event in enumerate(reference["events"])}
        cutoff = window.get("as_of", reference["mark"])
        require(cutoff in events, "Unknown decision cutoff")
        for anchor, field in zip(anchors, ("claim", "source")):
            require(anchor in events, f"Unknown {field} event")
            index, excerpt = events[anchor]
            require(index <= events[cutoff][0], f"{field} event is later than the decision cutoff")
            require(state[field] in excerpt, f"{field} must quote its observed event")
        record.update(grounded=True, reference=identity(reference), as_of=cutoff)
    if not live:
        return {**record, "route": "read-source", "status": "preview"}
    if reference is None:
        return {**record, "route": "read-source", "status": "unavailable", "reason": "Supply --run to bind the event excerpts"}
    api_key = os.environ.get("TYPESAFE_API_KEY")
    if not api_key:
        return {**record, "route": "read-source", "status": "unavailable", "reason": "TYPESAFE_API_KEY is missing"}
    request = urllib.request.Request(
        ENDPOINT, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
        answer = result["answers"]["relation"]
        require(answer["choice"] in CRITERIA, "Jev returned an unknown choice")
        probabilities = answer["probabilities"]
        require(set(probabilities) == set(CRITERIA), "Incomplete Jev distribution")
        require(all(type(p) in (float, int) and 0 <= p <= 1 for p in probabilities.values())
                and math.isclose(sum(probabilities.values()), 1, abs_tol=1e-3), "Invalid Jev distribution")
        probability = probabilities[answer["choice"]]
        word(result.get("model"), "returned model")
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError) as error:
        reason = f"HTTP {error.code}" if isinstance(error, urllib.error.HTTPError) else type(error).__name__
        return {**record, "route": "read-source", "status": "unavailable", "reason": reason}
    route = "read-source"
    if probability >= 0.8 and answer["choice"] in {"narrows", "contradicts"}:
        route = "prioritize-source"
    return {**record, "route": route, "status": "answered", "model": result.get("model"), "answer": answer}
