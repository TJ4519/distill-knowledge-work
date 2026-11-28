"""Optional Jev source-to-claim triage. The caller supplies the excerpt."""

import json
import os
import urllib.error
import urllib.request

from protocol import require, word


ENDPOINT = "https://api.typesafe.ai/v1/systemone"
CRITERIA = {
    "supports": "Supports the claim as written for its full scope.",
    "narrows": "Supports the claim only for an explicitly smaller scope.",
    "contradicts": "Says something incompatible about the same measure and scope.",
    "unrelated": "Concerns a different claim or subject.",
    "insufficient": "The supplied text does not establish the relation.",
}


def triage(window, model, live):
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
    record = {"events": anchors, "question_version": 1, "request": payload}
    if not live:
        return {**record, "route": "read-source", "status": "preview"}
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
        probability = answer["probabilities"][answer["choice"]]
        require(type(probability) in (float, int) and 0 <= probability <= 1, "Invalid Jev probability")
    except (OSError, ValueError, KeyError, TypeError) as error:
        reason = f"HTTP {error.code}" if isinstance(error, urllib.error.HTTPError) else type(error).__name__
        return {**record, "route": "read-source", "status": "unavailable", "reason": reason}
    route = "read-source"
    if probability >= 0.8 and answer["choice"] in {"narrows", "contradicts"}:
        route = "prioritize-source"
    return {**record, "route": route, "status": "answered", "model": result.get("model"), "answer": answer}
