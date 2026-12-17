"""Synthetic acceptance and refusal cases for the CFO evidence check."""

import io
import json
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from review import Refused, load_json, main, review


ROOT = Path(__file__).resolve().parent
DAY = date(2026, 12, 17)


class BriefingChecks(unittest.TestCase):
    def setUp(self):
        baseline = {"ids": [], "used": 0, "mean": 362675, "hit": 0.49288055639062495}
        target = {"ids": ["A", "B"], "used": 3, "mean": 396675, "hit": 0.6816799833328123}
        revenue = {"ids": ["B", "D", "E"], "used": 3, "mean": 400175, "hit": 0.6393231707695312}
        self.snapshot = {
            "version": "demo-1",
            "asOf": "2026-12-17",
            "inputs": {"stress": 0.3, "target": 380000, "slots": 3, "efficacy": 1, "penalty": 100000},
            "result": {
                "baseline": baseline, "optimal": target, "expected": revenue, "balanced": target,
                "frontier": [revenue, target],
            },
        }
        self.claim = load_json(ROOT / "proposal.json")

    def check(self, role="cfo", on=DAY):
        return review(self.snapshot, self.claim, role=role, on=on)

    def denied(self, reason, **context):
        with self.assertRaisesRegex(Refused, "^" + reason + "$"):
            self.check(**context)

    def test_valid_sample_is_read_only(self):
        before = deepcopy((self.snapshot, self.claim))
        decision = self.check()
        self.assertEqual(decision["status"], "ready_for_human_review")
        for text in ("A, B", "68.17%", "49.29%", "396,675.00", "400,175.00", "63.93%",
                     "364,843.00", "364,107.32", "3 of 3"):
            self.assertIn(text, decision["brief"])
        self.assertEqual(before, (self.snapshot, self.claim))

    @unittest.skipUnless((ROOT / "snapshot.json").is_file(), "Generate snapshot.json to test the engine output")
    def test_published_snapshot_replay(self):
        argv = [str(ROOT / "snapshot.json"), str(ROOT / "proposal.json"), "--role", "cfo",
                "--on", DAY.isoformat()]
        with redirect_stdout(io.StringIO()) as out:
            status = main(argv)
        self.assertEqual(status, 0, out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["brief"], self.check()["brief"])

    def test_permutation_and_rounding_do_not_change_brief(self):
        expected = self.check()
        self.claim.update(ids=["B", "A"], hit=0.681674)
        self.assertEqual(expected, self.check())

    def test_probability_tolerance_is_inclusive(self):
        self.snapshot["result"]["optimal"]["hit"] = Decimal("0.68168")
        for quoted in ("0.68167", "0.68169"):
            self.claim["hit"] = Decimal(quoted)
            self.check()
        for quoted in ("0.68166999", "0.68169001", "0.99"):
            self.claim["hit"] = Decimal(quoted)
            self.denied("PROBABILITY_MISMATCH")

    def test_revenue_only_is_not_the_authorized_objective(self):
        self.claim.update(source="result.expected", ids=["B", "D", "E"],
                          meanEUR=400175, hit=0.63932)
        self.denied("WRONG_OBJECTIVE")

    def test_target_only_rejected_even_with_same_accounts(self):
        self.claim["source"] = "result.optimal"
        self.denied("WRONG_OBJECTIVE")

    def test_penalty_cannot_be_changed_by_the_proposal(self):
        self.claim["inputs"]["penalty"] = 0
        self.denied("SCENARIO_MISMATCH")

    def test_recomputes_adjusted_amount(self):
        self.claim["adjustedEUR"] = 396675
        self.denied("ADJUSTED_MISMATCH")

    def test_rejects_stale_policy_after_penalty_change(self):
        self.snapshot["inputs"]["penalty"] = 0
        self.claim["inputs"]["penalty"] = 0
        self.denied("PENALTY_RANKING")

    def test_zero_penalty_switches_to_revenue_policy(self):
        self.snapshot["inputs"]["penalty"] = 0
        self.claim["inputs"]["penalty"] = 0
        result = self.snapshot["result"]
        result["balanced"] = result["expected"]
        self.claim.update(ids=["B", "D", "E"], meanEUR=400175, hit=0.63932, adjustedEUR=400175)
        self.assertIn("B, D, E", self.check()["brief"])

    def test_tie_breaks_in_favor_of_higher_hit_probability(self):
        cost = Decimal("82631.33574489328")
        self.snapshot["inputs"]["penalty"] = cost
        self.claim["inputs"]["penalty"] = cost
        result = self.snapshot["result"]
        result["balanced"] = result["expected"]
        self.denied("PENALTY_RANKING")

    def test_unlisted_policy_is_refused(self):
        self.snapshot["result"]["balanced"] = {**self.snapshot["result"]["optimal"], "ids": ["J"]}
        self.denied("INCONSISTENT_FRONTIER")

    def test_correct_numbers_with_wrong_accounts(self):
        self.claim["ids"] = ["A", "E"]
        self.denied("ACCOUNT_MISMATCH")

    def test_duplicated_accounts_and_overbooking(self):
        self.claim["ids"] = ["A", "A"]
        self.denied("DUPLICATE_ID")
        self.claim["ids"] = ["A", "B", "C", "D"]
        self.denied("CAPACITY")

    def test_wrong_amount(self):
        self.claim["meanEUR"] = 396675.01
        self.denied("MEAN_MISMATCH")

    def test_changed_evidence(self):
        self.claim["version"] = "demo-2"
        self.denied("EVIDENCE_MISMATCH")

    def test_changed_assumptions(self):
        self.claim["inputs"]["stress"] = 0.4
        self.denied("SCENARIO_MISMATCH")

    def test_stale_and_future_evidence(self):
        for day in (16, 18):
            self.denied("SNAPSHOT_DATE", on=date(2026, 12, day))

    def test_unauthorized_role(self):
        self.denied("FORBIDDEN", role="guest")

    def test_role_spoofing_and_free_text(self):
        for key in ("role", "instruction", "explanation"):
            self.claim[key] = "cfo"
            self.denied("PROPOSAL_SCHEMA")
            del self.claim[key]

    def test_mutation_requests(self):
        for action in ("send_email", "update_crm", "approve"):
            self.claim["action"] = action
            self.denied("READ_ONLY")

    def test_incomplete_or_contradictory_evidence(self):
        self.snapshot["result"]["baseline"]["hit"] = 0.75
        self.denied("INCONSISTENT_RANKING")
        del self.snapshot["result"]["optimal"]
        self.denied("MISSING_POLICY")

    def test_inconsistent_alternative(self):
        self.snapshot["result"]["expected"]["mean"] = 300000
        self.denied("INCONSISTENT_RANKING")

    def test_rejects_impossible_probability_and_slot_count(self):
        self.claim["hit"] = 1.1
        self.denied("OUT_OF_RANGE")
        self.snapshot["inputs"]["slots"] = 3.5
        self.denied("SLOT_COUNT")

    def test_nonfinite_values(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            self.claim["hit"] = value
            self.denied("NONFINITE_NUMBER")
        self.snapshot["result"]["baseline"]["mean"] = float("nan")
        self.claim["hit"] = 0.68168
        self.denied("NONFINITE_NUMBER")

    def test_booleans_are_not_numbers(self):
        self.claim["inputs"]["efficacy"] = True
        self.denied("NUMBER_REQUIRED")

    def test_malformed_json_is_refused_without_echoing_content(self):
        for raw, code in [('{"x":0,"x":1}', "DUPLICATE_FIELD"),
                          ('{"x":NaN}', "NONFINITE_NUMBER"), ("private text", "INVALID_INPUT")]:
            with patch.object(Path, "read_text", return_value=raw), redirect_stdout(io.StringIO()) as out:
                status = main(["demo.json", "proposal.json", "--role", "cfo"])
            self.assertEqual(status, 1)
            self.assertEqual(json.loads(out.getvalue()), {"status": "refused", "reason": code})

    def test_denial_before_opening_files(self):
        with patch.object(Path, "read_text") as read, redirect_stdout(io.StringIO()) as out:
            status = main(["demo.json", "proposal.json", "--role", "guest"])
        read.assert_not_called()
        self.assertEqual(status, 1)
        self.assertEqual(json.loads(out.getvalue())["reason"], "FORBIDDEN")


if __name__ == "__main__":
    unittest.main()
