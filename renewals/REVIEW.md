# Reviewing a proposed CFO briefing

Which accounts should the team prioritize if missing a €380,000 target costs €100,000? In this synthetic example the cost applies once whenever signed value falls short. The reviewer computes expected signed value minus the fixed cost multiplied by the probability of missing the target.

| Accounts | Expected signed value | Chance of reaching target | Expected cost of missing | Adjusted expected value |
| --- | ---: | ---: | ---: | ---: |
| A and B | €396,675 | 68.17% | €31,832.00 | €364,843.00 |
| B, D and E | €400,175 | 63.93% | €36,067.68 | €364,107.32 |

A and B give up €3,500 of expected signed value but reduce the expected cost by €4,235.68. That leaves a €735.68 advantage. Below a missed-target cost of approximately €82,631, the choice switches to B, D and E. Calculations use unrounded probabilities.

This exercise checks a proposed answer before a person sees it. The example is hand-written. The program calls no AI service, sends no messages and makes no changes to accounts.

## Run the example

In this directory, use Python 3.9 or later. No packages or credentials are required.

```sh
python3 -B review.py snapshot.json proposal.json --role cfo --on 2026-12-17
python3 -B -m unittest -v test_review.py
```

The first command prints a short briefing and exits with code 0 when the figures agree. Try changing the role to `viewer` or the date to `2026-12-18`. Each refusal prints only a status and a reason code, and exits with code 1. Omitting `--on` uses the current UTC date. The explicit date replays this historical example.

## What the reviewer checks

| Question | Rule |
| --- | --- |
| Who requested the brief? | Only the simulated CFO role can read results. A proposal cannot assign itself a role. |
| Is this the right scenario? | The evidence date must match the review date. The version, date, stress, target, capacity, efficacy and fixed cost must match the proposal. |
| What decision is authorized? | Only a recommendation for human review is permitted. The proposal must cite `result.balanced`, the policy that maximizes expected signed value after the expected cost of missing the target. |
| Can the recommendation be verified? | The account set must match the selected policy, with no duplicates or overbooking. The reviewer compares the adjusted value against every supplied frontier option and the baseline. Ties favor the higher chance of meeting the target. |
| Do the numbers agree? | Quote both `meanEUR` and `adjustedEUR` to the nearest cent. Quote the probability as a fraction from 0 to 1 with an absolute tolerance of 0.00001. The reviewer uses the underlying probability to compute the penalty. It rejects nonfinite numbers and duplicate JSON keys. |
| What reaches the CFO? | A fixed template uses the snapshot's figures, including baseline and alternative results. Extra fields, free text and requests to execute actions are refused. |

## Integration boundary

Treat `proposal.json` as untrusted input. A future assistant could emit the same JSON fields. A separate caller would supply the evidence, authenticated role and review date to `review(snapshot, proposal, role=role, on=day)`. The function returns a briefing or raises `Refused`. A refusal should stop the workflow and surface the reason for correction.

The local role and date flags simulate that caller. They do not authenticate anyone. The reviewer trusts the local model snapshot and checks agreement with it. It cannot establish that the snapshot is authentic, that the model is calibrated, or that outreach causes a renewal. A human retains the decision.
