"""Read-only evidence check for a synthetic CFO briefing. No model or network calls."""

import argparse
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal, DecimalException, ROUND_HALF_UP
from pathlib import Path
from typing import NamedTuple


VERSION = "demo-1"
INPUT_KEYS = {"stress", "target", "slots", "efficacy", "penalty"}
CLAIM_KEYS = {"action", "version", "asOf", "inputs", "source", "ids", "meanEUR", "hit", "adjustedEUR"}
HIT_TOLERANCE = Decimal("0.00001")


class Refused(ValueError):
    """Only these fixed reason codes may leave the review boundary on failure."""


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        require(key not in fields, "DUPLICATE_FIELD")
        fields[key] = value
    return fields


def reject_nonfinite(_):
    raise Refused("NONFINITE_NUMBER")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_fields,
                      parse_float=Decimal, parse_int=Decimal, parse_constant=reject_nonfinite)


def number(value, upper=10**15, lower=0):
    # bool is an int subclass and would otherwise pass as zero or one.
    require(type(value) in (int, float, Decimal), "NUMBER_REQUIRED")
    value = Decimal(str(value))
    require(value.is_finite(), "NONFINITE_NUMBER")
    require(lower <= value <= upper, "OUT_OF_RANGE")
    return value


def inputs(obj):
    require(isinstance(obj, dict) and obj.keys() == INPUT_KEYS, "INPUT_SCHEMA")
    slots = number(obj["slots"])
    require(slots == slots.to_integral_value(), "SLOT_COUNT")
    return {
        "slots": slots,
        "stress": number(obj["stress"], 1),
        "target": number(obj["target"]),
        "efficacy": number(obj["efficacy"]),
        "penalty": number(obj["penalty"]),
    }


def cents(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def accounts(ids, slots):
    require(isinstance(ids, list) and len(ids) <= slots, "CAPACITY")
    require(all(isinstance(i, str) and re.fullmatch(r"[A-Z][A-Z0-9_-]{0,15}", i)
                for i in ids), "INVALID_ID")
    require(len(ids) == len(set(ids)), "DUPLICATE_ID")
    return set(ids)


class Policy(NamedTuple):
    ids: set
    used: Decimal
    mean: Decimal
    hit: Decimal

    def adjusted(self, penalty):
        return cents(self.mean - penalty * (1 - self.hit))


def policy(row, scenario):
    require(isinstance(row, dict), "MISSING_POLICY")
    ids = accounts(row.get("ids"), scenario["slots"])
    used = number(row.get("used"), scenario["slots"])
    require(len(ids) <= used and used == used.to_integral_value(), "CAPACITY")
    return Policy(ids, used, number(row.get("mean")), number(row.get("hit"), 1))


def check_results(result, scenario):
    """Recalculate the economic ranking over the supplied model frontier."""
    require(isinstance(result, dict), "MISSING_RESULTS")
    base, target, revenue, selected = [
        policy(result.get(k), scenario) for k in ("baseline", "optimal", "expected", "balanced")
    ]
    require(not base.ids and base.used == 0, "INVALID_BASELINE")
    require(isinstance(result.get("frontier"), list) and result["frontier"], "MISSING_FRONTIER")
    options = [policy(row, scenario) for row in result["frontier"]]
    require(all(p in options for p in (target, revenue, selected)), "INCONSISTENT_FRONTIER")
    eps = Decimal("1e-12")
    cost = scenario["penalty"]
    tolerance = Decimal("1e-8") + eps * cost
    for _, _, mean, hit in [base] + options:
        require(target.hit + eps >= hit and revenue.mean >= mean, "INCONSISTENT_RANKING")
        # A tie in adjusted value favors the higher target probability.
        gap = hit - selected.hit
        gain = mean - selected.mean + cost * gap
        require(gain <= tolerance and not (abs(gain) <= tolerance and gap > eps),
                "PENALTY_RANKING")
    return base, revenue, selected


def review(snapshot, proposal, *, role, on):
    """Return a brief from trusted fields only, or raise Refused with a fixed reason."""
    require(role == "cfo", "FORBIDDEN")
    require(isinstance(snapshot, dict) and snapshot.get("version") == VERSION, "SNAPSHOT_SCHEMA")
    require(snapshot.get("asOf") == on.isoformat(), "SNAPSHOT_DATE")
    scenario = inputs(snapshot.get("inputs"))
    base, revenue, selected = check_results(snapshot.get("result"), scenario)
    ids, used, mean, hit = selected
    penalty = scenario["penalty"]
    adjusted = selected.adjusted(penalty)
    alternative = revenue.adjusted(penalty)

    require(isinstance(proposal, dict) and proposal.keys() == CLAIM_KEYS, "PROPOSAL_SCHEMA")
    require(proposal["action"] == "recommend_for_review", "READ_ONLY")
    require(proposal["version"] == VERSION and proposal["asOf"] == snapshot["asOf"],
            "EVIDENCE_MISMATCH")
    require(inputs(proposal["inputs"]) == scenario, "SCENARIO_MISMATCH")
    require(proposal["source"] == "result.balanced", "WRONG_OBJECTIVE")
    require(accounts(proposal["ids"], scenario["slots"]) == ids, "ACCOUNT_MISMATCH")
    require(number(proposal["meanEUR"]) == cents(mean), "MEAN_MISMATCH")
    require(number(proposal["adjustedEUR"], lower=-penalty) == adjusted, "ADJUSTED_MISMATCH")
    require(hit - HIT_TOLERANCE <= number(proposal["hit"], 1) <= hit + HIT_TOLERANCE,
            "PROBABILITY_MISMATCH")

    # Never echo prose, instructions or rounded estimates from the untrusted proposal.
    selection = f"Review accounts {', '.join(sorted(ids))}." if ids else "No accounts selected."
    return {
        "status": "ready_for_human_review",
        "version": VERSION,
        "asOf": on.isoformat(),
        "evidence": ["result.balanced", "result.baseline", "result.expected", "result.frontier"],
        "brief": (
            f"Synthetic scenario. {selection} This uses {used} of {scenario['slots']} slots. "
            f"The model estimates a {hit:.2%} chance of reaching EUR {scenario['target']:,.2f}, "
            f"compared with {base.hit:.2%} without intervention. "
            f"Expected signed value is EUR {cents(mean):,.2f}. A fixed EUR {penalty:,.2f} cost for "
            f"missing the target gives an adjusted expected value of EUR {adjusted:,.2f}. "
            f"Maximizing signed value alone gives EUR {cents(revenue.mean):,.2f} in expected signed value, "
            f"a {revenue.hit:.2%} chance of meeting the target and EUR {alternative:,.2f} "
            f"after the expected cost of missing it. "
            f"No action has been taken."
        ),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    parser.add_argument("proposal")
    parser.add_argument("--role", required=True, help="trusted demo role")
    parser.add_argument("--on", help="replay date YYYY-MM-DD, defaults to today in UTC")
    args = parser.parse_args(argv)
    try:
        require(args.role == "cfo", "FORBIDDEN")
        on = date.fromisoformat(args.on) if args.on else datetime.now(timezone.utc).date()
        decision = review(load_json(args.snapshot), load_json(args.proposal), role=args.role, on=on)
    except Refused as exc:
        decision = {"status": "refused", "reason": str(exc)}
    except (OSError, ValueError, DecimalException, RecursionError, OverflowError):
        decision = {"status": "refused", "reason": "INVALID_INPUT"}
    print(json.dumps(decision, indent=2))
    return 0 if decision["status"] == "ready_for_human_review" else 1


if __name__ == "__main__":
    raise SystemExit(main())
