// Run in a browser after engine.js or locally with: cat engine.js engine.test.js | node
(() => {
  const {accounts, signed, run} = RenewalModel;
  const check = (ok, why) => { if (!ok) throw new Error(why); };
  const near = (x, y, tol = 1e-12) => check(Math.abs(x - y) < tol, x + ' != ' + y);
  const code = p => p.ids.join('');
  const defaults = run();
  check(accounts.length === 10 && signed === 120000, 'Portfolio size');
  check(accounts.every(a => a.stress < a.normal && a.amount % 5000 === 0), 'Portfolio assumptions');
  check(signed + accounts.reduce((sum, a) => sum + a.amount, 0) === 500000, 'Total');
  check(defaults.count === 45, 'Feasible subsets');
  check(defaults.frontier.map(code).join('/') === 'BDE/AB', 'Default frontier');
  const {baseline, optimal, expected} = defaults;
  near(baseline.mean, 362675);
  near(baseline.hit, .492880556390625);
  near(optimal.mean, 396675);
  near(optimal.hit, .6816799833328125);
  near(expected.mean, 400175);
  near(expected.hit, .6393231707695312);
  const tie = (expected.mean - optimal.mean) / (optimal.hit - expected.hit);
  near(tie, 82631.33574489328, 1e-6);
  check(code(run({penalty: tie}).balanced) === 'AB', 'Tie prefers higher probability');
  check(code(run({penalty: tie - .01}).balanced) === 'BDE', 'One cent lower');
  check(code(run({penalty: tie + .01}).balanced) === 'AB', 'One cent higher');
  check(run({slots: 0}).count === 1, 'No capacity');
  check(run({efficacy: 0}).frontier.length === 45, 'Retain all exact ties');
  check(run({efficacy: 0}).optimal.used === 0, 'Prefer no action on a tie');
  check(run({target: 120000}).baseline.hit === 1, 'Signed contract value counts');
  check(run({target: 500001}).optimal.hit === 0, 'Above maximum');
  check(run({target: 500001}).optimal.mean === expected.mean, 'Tie prefers expected value');

  // Independent oracle. Walk all yes/no outcomes in each state for each
  // feasible intervention set, without reusing the production convolution.
  function verify({stress, target, slots, efficacy, penalty}) {
    const result = run({stress, target, slots, efficacy, penalty});
    const all = [];
    function choose(i, selected, used) {
      if (used > slots) return;
      if (i < accounts.length) {
        choose(i + 1, selected, used);
        choose(i + 1, selected + accounts[i].id, used + accounts[i].slots);
        return;
      }
      const byAmount = new Map();
      function settle(j, state, amount, weight) {
        if (!weight) return;
        if (j === accounts.length) {
          byAmount.set(amount, (byAmount.get(amount) || 0) + weight);
          return;
        }
        const a = accounts[j];
        const p = Math.min(1, a[state] + (selected.includes(a.id) ? efficacy * a.lift : 0));
        settle(j + 1, state, amount, weight * (1 - p));
        settle(j + 1, state, amount + a.amount, weight * p);
      }
      settle(0, 'normal', signed, 1 - stress);
      settle(0, 'stress', signed, stress);
      const pmf = [...byAmount].sort((a, b) => a[0] - b[0]);
      const mean = pmf.reduce((total, [x, p]) => total + x * p, 0);
      const hit = pmf.reduce((total, [x, p]) => total + (x >= target ? p : 0), 0);
      all.push({selected, used, mean, hit, score: mean - penalty * (1 - hit), pmf});
    }
    choose(0, '', 0);
    check(all.length === result.count, 'Candidate count');
    const best = key => Math.max(...all.map(x => x[key]));
    near(result.optimal.hit, best('hit'));
    near(result.expected.mean, best('mean'), 1e-6);
    near(result.balanced.mean - penalty * (1 - result.balanced.hit), best('score'), 1e-6);
    const undominated = all.filter(a => !all.some(b =>
      b.mean >= a.mean - 1e-6 && b.hit >= a.hit - 1e-12 &&
      (b.mean > a.mean + 1e-6 || b.hit > a.hit + 1e-12)
    ));
    check(result.frontier.map(code).sort().join('/') ===
      undominated.map(x => x.selected).sort().join('/'), 'Pareto membership');
    for (const p of [result.baseline, ...result.frontier]) {
      const q = all.find(x => x.selected === code(p));
      check(q.used === p.used && p.pmf.length === q.pmf.length, 'Cost and support');
      near(p.mean, q.mean, 1e-6);
      near(p.hit, q.hit);
      let sum = 0;
      p.pmf.forEach(([amount, weight], i) => {
        check(amount === q.pmf[i][0] && weight > 0, 'PMF amount or weight');
        near(weight, q.pmf[i][1]);
        for (const n of [10, 50, 90])
          if (sum < n / 100 && sum + weight >= n / 100)
            check(p['p' + n] === amount, 'Discrete percentile ' + n);
        sum += weight;
      });
      near(sum, 1);
    }
  }
  verify({stress: .3, target: 380000, slots: 3, efficacy: 1, penalty: 0});
  verify({stress: 0, target: 379001, slots: 1, efficacy: .5, penalty: 100000});
  verify({stress: 1, target: 380000, slots: 3, efficacy: 1, penalty: 90000});
  verify({stress: .55, target: 320000, slots: 4, efficacy: .8, penalty: 45000});
  verify({stress: .25, target: 500000, slots: 2, efficacy: 3, penalty: 250000});
  for (const bad of [{stress: 1.1}, {target: NaN}, {slots: 1.2}, {efficacy: -1}, {penalty: -1}]) {
    let caught = false;
    try { run(bad); } catch (error) { caught = error instanceof RangeError; }
    check(caught, 'Invalid parameter');
  }
  console.log('RenewalModel passed independent enumeration, frontier, threshold and boundary tests.');
})();
