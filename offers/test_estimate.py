"""Small algebra checks plus end-to-end checks for the fixed synthetic design."""
import json
from pathlib import Path
import unittest

import numpy as np

from estimate import (M0, M1, N_TEST, N_TRAIN, augmented_scores, fit, paired,
                      rank_rule, run, sigmoid)


class EstimatorTests(unittest.TestCase):
    def test_intercept_matches_empirical_rate(self):
        y = np.array([0, 0, 0, 1])
        beta = fit(np.ones((4, 1)), y)
        self.assertAlmostEqual(float(sigmoid(beta)[0]), .25)

    def test_randomization_corrects_wrong_predictions(self):
        # Matched pairs with both assignments represented for two artificial types.
        arm = np.array([0, 1, 0, 1])
        purchase = np.array([0, 1, 1, 1])
        control, offer = augmented_scores(arm, purchase, np.full(4, .9), np.full(4, .2))
        self.assertAlmostEqual(float(control.mean()), M0 / 2)
        self.assertAlmostEqual(float(offer.mean()), M1)
        self.assertAlmostEqual(float(np.r_[offer[:2], control[2:]].mean()), (M1 + M0)/2)

    def test_paired_interval_cancels_shared_noise(self):
        baseline = np.array([-100., 2., 35., 200.])
        self.assertEqual(paired((baseline + 1.) - baseline)["ci95"], [1., 1.])

    def test_threshold_uses_training_distribution(self):
        train = np.array([0., 1., 2., 3.])
        held_out = np.array([-10., -5., 1., 4.])
        np.testing.assert_array_equal(rank_rule(train, held_out, .5), [0, 0, 0, 1])

    def test_coverage_ties_reproducible_and_nested(self):
        scores = np.ones(500)
        low = rank_rule(scores, scores, .25)
        high = rank_rule(scores, scores, .75)
        np.testing.assert_array_equal(low, rank_rule(scores, scores, .25))
        self.assertTrue(np.all(low <= high))
        self.assertLess(low.sum(), high.sum())


class PortfolioChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run()

    def test_accounting(self):
        d = self.out["diagnostics"].values()
        self.assertEqual(sum(a["test_n"] for a in d), N_TEST)
        self.assertEqual(sum(a["train_n"] for a in d), N_TRAIN)
        for a in d:
            self.assertLess(a["brier"], a["constant_brier"])
        p = self.out["policies"]
        for rule in p.values():
            self.assertAlmostEqual(rule["mean_eur"] - p["none"]["mean_eur"], rule["delta_eur"])
            self.assertAlmostEqual(rule["fraction"], rule["targeted"] / N_TEST)
            self.assertLessEqual(rule["ci95"][0], rule["delta_eur"])
            self.assertGreaterEqual(rule["ci95"][1], rule["delta_eur"])
        self.assertAlmostEqual(p["net"]["mean_eur"] - p["propensity"]["mean_eur"],
                               self.out["net_vs_propensity"]["delta_eur"])

    def test_curve_matches_endpoints(self):
        grid, p = self.out["curve"], self.out["policies"]
        self.assertEqual([r["coverage"] for r in grid], [i/20 for i in range(21)])
        for rule in ("net", "propensity"):
            sizes = [r[rule]["targeted"] for r in grid]
            self.assertEqual(sorted(sizes), sizes)
            self.assertEqual(grid[0][rule]["mean_eur"], p["none"]["mean_eur"])
            self.assertEqual(grid[-1][rule]["mean_eur"], p["blanket"]["mean_eur"])
        for r in grid:
            self.assertAlmostEqual(r["net"]["delta_eur"] - r["propensity"]["delta_eur"],
                                   r["net_vs_propensity"]["delta_eur"])

    def test_published_results_match_rerun(self):
        saved = json.loads(Path(__file__).with_name("results.json").read_text())
        self.assertTrue(saved["synthetic"])
        for name, result in self.out["policies"].items():
            for key in ("mean_eur", "delta_eur", "fraction", "ci95"):
                np.testing.assert_allclose(result[key], saved["policies"][name][key],
                                           rtol=1e-8, atol=1e-8)


if __name__ == "__main__":
    unittest.main()
