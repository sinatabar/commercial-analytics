# Who should get a €5 offer after buying a 2 ml fragrance sample?

A synthetic experiment in contribution-based targeting. Every buyer, event and outcome is simulated. The numerical results describe one invented market and provide no estimate of any retailer’s performance.

## The decision

At a fixed point seven days after the first sample order, consider first-time buyers who have yet to reorder. Randomly assign each eligible buyer with equal probability to a €5 offer or no offer. Count only the first repeat purchase within the next 30 days. Assume an automatic discount on that purchase, €18 contribution without the offer, €13 with it and zero contribution without a purchase. Contact costs are zero.

If the predicted purchase probabilities without and with the offer are `p0` and `p1`, the decision score is `13 × p1 − 18 × p0`. A buyer at 40% without the offer and 50% with it gains ten percentage points in conversion but loses €0.70 in expected contribution. The default rule sends only for a positive score.

## Held-out estimates

| Policy | Buyers targeted | Mean €/eligible buyer | Difference vs no offer | Paired 95% interval |
|---|---:|---:|---:|---:|
| No offer | 0% | 3.350 | 0 | Reference |
| Everyone | 100% | 3.470 | +0.120 | +0.003 to +0.238 |
| Highest baseline purchase probability | 53.20% | 3.219 | −0.131 | −0.231 to −0.030 |
| Positive incremental contribution | 53.64% | 4.051 | +0.701 | +0.620 to +0.782 |

The net rule beats the baseline-propensity rule by €0.832 per eligible buyer in this simulation, with a paired interval of €0.738 to €0.925. Their planned coverage is the same at 53.29%. Realized coverage varies because the cutoffs are fixed using training data.

## Reproduce

From this directory, using Python 3.12 and NumPy 2.3.5, run

```sh
python3 -B estimate.py
python3 -B -m unittest -v test_estimate.py
```

The first command recreates `results.json` offline using seed 20261217. No input files or credentials are required. The tests check probability fitting, randomization adjustment, paired intervals, rank cutoffs, curve endpoints and reproducibility.

## Estimation

1. Generate independent training and evaluation cohorts of 80,000 and 40,000 buyers. The simulator makes prior promotion use and sale browsing informative about offer sensitivity. Only four pre-assignment features enter the model — product views, sale-page views, first-order promotion use and whether a fragrance was saved.
2. Fit separate logistic models in the two randomized arms, with log-transformed view counts, quadratic terms, pairwise interactions and a fixed ridge penalty. Fit the intercept without a penalty. On held-out buyers the Brier scores are 0.131 and 0.167, versus 0.152 and 0.195 from constant training-arm rates. These prediction checks alone cannot validate targeting.
3. Freeze the positive-score rule and the matched-budget propensity cutoff. A separate grid evaluates both rankings at training coverage targets from 0% to 100% in five-point steps. Break ties with a fixed independent random sequence. The grid is descriptive and never selects the default.
4. Calculate a doubly robust score for each action `a` using the known randomization probability. With observed order indicator `Y` and assigned arm `A`, use `margin[a] × (p[a] + 1{A=a} × (Y − p[a]) / 0.5)`. Average each policy’s selected scores across all eligible evaluation buyers. Each interval uses the mean paired buyer-level score difference ± 1.96 sample standard errors.

## Limits and next step

Intervals are pointwise, conditional on the fitted rules and independent buyers. They exclude training variation and simultaneous coverage across the grid. Before scaling, test the frozen policy against no offer in a fresh randomized experiment. Use actual margins, redemption, returns and communication costs. Check longer-term repeat behavior, pull-forward and opt-outs.

`results.json` stores amounts in euros and fractions on a 0–1 scale. Policy intervals compare with no offer. The separate `net_vs_propensity` intervals compare the two rankings directly.
