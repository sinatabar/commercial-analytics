"""Simulated first-to-second-order experiment. Run with Python + NumPy only."""
import json
from pathlib import Path

import numpy as np


SEED = 20261217
N_TRAIN, N_TEST = 80_000, 40_000
M0, M1 = 18., 13.
P_OFFER = .5


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -40, 40)))


def experiment(n, rng):
    """One row per buyer. All browsing and order attributes precede assignment."""
    # Unobserved customer characteristics generate correlated browsing patterns.
    interest, bargain = rng.normal(size=(2, n))
    views = rng.poisson(np.exp(1.05 + .72 * interest))
    sale_views = rng.poisson(np.exp(-.4 + .85 * bargain + .10 * interest))
    used_promo = rng.binomial(1, sigmoid(-.7 + .85 * bargain))
    saved = rng.binomial(1, sigmoid(-1.25 + .8 * interest))
    x = np.column_stack((views, sale_views, used_promo, saved))

    # Invented behavior: past promotions and sale browsing change offer sensitivity.
    # Neither these probabilities nor latent traits are passed to the learner.
    v = (np.log1p(views) - 1.4) / .8
    s = (np.log1p(sale_views) - .55) / .7
    baseline = -1.65 + .95*v - .16*v**2 + .98*saved - .38*used_promo - .2*s
    effect = .08 + .90*used_promo + .5*np.tanh(s) + .35*np.exp(-v**2) - .28*saved
    arm = rng.binomial(1, P_OFFER, n)
    purchase = rng.binomial(1, sigmoid(baseline + arm * effect))
    return x, arm, purchase


def basis(x):
    """Fixed nonlinear transforms, squared terms and all two-way interactions."""
    v, s, promo, saved = x.T
    v, s = np.log1p(v) - 1.4, np.log1p(s) - .55
    return np.column_stack((np.ones(len(x)), v, s, promo, saved, v*v, s*s,
                            v*s, v*promo, v*saved, s*promo, s*saved, promo*saved))


def fit(z, y, ridge=3.):
    """Penalized binary log loss, Newton steps, no intercept penalty."""
    penalty = np.eye(z.shape[1]) * ridge
    penalty[0, 0] = 0.
    beta = np.zeros(z.shape[1])
    for _ in range(50):
        p = sigmoid(z @ beta)
        gradient = z.T @ (p - y) + penalty @ beta
        hessian = z.T @ ((p * (1-p))[:, None] * z) + penalty
        step = np.linalg.solve(hessian, gradient)
        beta -= step
        if np.max(np.abs(step)) < 1e-8:
            return beta
    raise RuntimeError("Newton fit did not converge")


def rank_rule(train, test, fraction):
    """Use a training cutoff and break ties randomly, independent of responses."""
    k = round(fraction * len(train))
    if k <= 0:
        return np.zeros(len(test), dtype=bool)
    if k >= len(train):
        return np.ones(len(test), dtype=bool)
    cutoff = np.partition(train, len(train)-k)[len(train)-k]
    share = (k - np.count_nonzero(train > cutoff)) / np.count_nonzero(train == cutoff)
    ties = np.random.default_rng(SEED + 1).random(len(test)) < share
    return (test > cutoff) | ((test == cutoff) & ties)


def augmented_scores(arm, purchase, p0, p1):
    """AIPW estimates of each buyer's contribution under each assignment."""
    control = M0 * (p0 + (1 - arm) * (purchase - p0) / (1 - P_OFFER))
    offer = M1 * (p1 + arm * (purchase - p1) / P_OFFER)
    return control, offer


def paired(diff):
    avg = diff.mean()
    radius = 1.95996398454 * diff.std(ddof=1) / np.sqrt(len(diff))
    return {"delta_eur": float(avg), "ci95": [float(avg-radius), float(avg+radius)]}


def evaluate(rule, mask, control, offer):
    value = np.where(mask, offer, control)
    return {"rule": rule, "targeted": int(mask.sum()), "fraction": float(mask.mean()),
            "mean_eur": float(value.mean()), **paired(value - control)}


def run():
    train_rng, test_rng = map(np.random.default_rng, np.random.SeedSequence(SEED).spawn(2))
    x, arm, purchase = experiment(N_TRAIN, train_rng)
    z = basis(x)
    model = np.column_stack([fit(z[arm == a], purchase[arm == a]) for a in (0, 1)])
    tr0, tr1 = sigmoid(z @ model).T
    tr_net = M1 * tr1 - M0 * tr0
    budget = float((tr_net > 0).mean())

    # Policies are fixed at this point. Only training data set their thresholds.
    tx, ta, ty = experiment(N_TEST, test_rng)
    p0, p1 = sigmoid(basis(tx) @ model).T
    net = M1 * p1 - M0 * p0
    control, offer = augmented_scores(ta, ty, p0, p1)
    blanket = np.ones(N_TEST, dtype=bool)

    def ranked(f):
        return rank_rule(tr0, p0, f), rank_rule(tr_net, net, f)

    def compare(prop_mask, net_mask, net_rule):
        return {
            "propensity": evaluate("Rank by predicted repeat purchase without offer",
                                   prop_mask, control, offer),
            "net": evaluate(net_rule, net_mask, control, offer),
            "net_vs_propensity": paired((net_mask.astype(int) - prop_mask) * (offer - control))
        }

    default = compare(rank_rule(tr0, p0, budget), net > 0, "Offer if 13 p1 - 18 p0 > 0")
    policies = {
        "none": evaluate("No offer", ~blanket, control, offer),
        "blanket": evaluate("Offer to every eligible buyer", blanket, control, offer),
        "propensity": default["propensity"],
        "net": default["net"]
    }
    curve = [{"coverage": step / 20, **compare(*ranked(step/20),
              "Rank by predicted incremental contribution")} for step in range(21)]
    diagnostics = {}
    for a, label, pred in ((0, "control", p0), (1, "offer", p1)):
        mask = ta == a
        actual = ty[mask]
        diagnostics[label] = {
            "train_n": int((arm == a).sum()), "test_n": int(mask.sum()),
            "observed_rate": float(actual.mean()), "predicted_rate": float(pred[mask].mean()),
            "brier": float(np.mean((pred[mask] - actual)**2)),
            "constant_brier": float(np.mean((purchase[arm == a].mean() - actual)**2))}
    return {
        "synthetic": True, "seed": SEED, "train_n": N_TRAIN, "test_n": N_TEST,
        "horizon_days": 30, "margin_control": M0, "margin_offer": M1,
        "offer_cost": M0-M1, "default_coverage": budget, "policies": policies,
        "net_vs_propensity": default["net_vs_propensity"],
        "curve": curve, "diagnostics": diagnostics
    }


if __name__ == "__main__":
    result = run()
    Path(__file__).with_name("results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "curve"}, indent=2))
