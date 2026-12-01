import http.client
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "distill-knowledge-work/scripts"))
import jev
from protocol import StudyError


class EvidenceWindowTest(unittest.TestCase):
    def setUp(self):
        self.window = dict(claim_event="draft", source_event="source", claim="All districts", source="Two districts")
        self.reference = {"mark": "draft", "events": [
            {"id": "source", "text": "Two districts were surveyed."},
            {"id": "draft", "text": "All districts were surveyed."},
            {"id": "later", "text": "Two districts subsequently withdrew."},
        ]}

    def test_reference_binding_precedes_network_access(self):
        with patch.dict(os.environ, {"TYPESAFE_API_KEY": "test"}), patch("urllib.request.urlopen") as send:
            for override in ({"claim_event": "missing"}, {"source": "all three"}, {"source_event": "later"}):
                with self.subTest(override=override), self.assertRaises(StudyError):
                    jev.triage({**self.window, **override}, "example", True, self.reference)
            self.assertEqual(jev.triage(self.window, "example", True)["status"], "unavailable")
            send.assert_not_called()

    def test_valid_grounded_pair_and_broken_provider_response(self):
        probabilities = dict.fromkeys(jev.CRITERIA, 0)
        probabilities["narrows"] = 1
        valid = {"model": "example", "answers": {"relation": {"choice": "narrows", "probabilities": probabilities}}}
        with patch.dict(os.environ, {"TYPESAFE_API_KEY": "test"}):
            with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(valid).encode())):
                result = jev.triage(self.window, "example", True, self.reference)
                self.assertTrue(result["grounded"])
                self.assertEqual(result["route"], "prioritize-source")
            probabilities["supports"] = 1
            with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(valid).encode())):
                self.assertEqual(jev.triage(self.window, "example", True, self.reference)["route"], "read-source")
            with patch("urllib.request.urlopen", side_effect=http.client.IncompleteRead(b"x")):
                self.assertEqual(jev.triage(self.window, "example", True, self.reference)["status"], "unavailable")
