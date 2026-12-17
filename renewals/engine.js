// Fictional quarter-end renewals. All probabilities and effects are assumptions.
const RenewalModel = (() => {
  const signed = 120000;
  const accounts = Object.freeze([
    {id: 'A', name: 'Alderwick', amount: 95000, normal: .75, stress: .30, lift: .20, slots: 2},
    {id: 'B', name: 'Briarford', amount: 60000, normal: .70, stress: .40, lift: .25, slots: 1},
    {id: 'C', name: 'Cedarley',  amount: 45000, normal: .90, stress: .65, lift: .05, slots: 2},
    {id: 'D', name: 'Dunmere',   amount: 40000, normal: .55, stress: .30, lift: .30, slots: 1},
    {id: 'E', name: 'Elmstead',  amount: 35000, normal: .60, stress: .20, lift: .30, slots: 1},
    {id: 'F', name: 'Fernwell',  amount: 30000, normal: .75, stress: .25, lift: .20, slots: 2},
    {id: 'G', name: 'Glenwick',  amount: 25000, normal: .85, stress: .50, lift: .10, slots: 1},
    {id: 'H', name: 'Hazelmarsh', amount: 20000, normal: .90, stress: .55, lift: .05, slots: 2},
    {id: 'I', name: 'Ivybrook',  amount: 15000, normal: .90, stress: .45, lift: .05, slots: 2},
    {id: 'J', name: 'Juneford',  amount: 15000, normal: .85, stress: .40, lift: .10, slots: 2}
  ].map(Object.freeze));
  const unit = 5000;
  const size = 1 + accounts.reduce((sum, a) => sum + a.amount / unit, 0);

  // Conditional on a single shared state, each account signs in full or slips.
  // Descending iteration keeps an account from contributing more than once.
  function distribution(mask, state, efficacy) {
    const mass = new Float64Array(size);
    mass[0] = 1;
    let last = 0;
    accounts.forEach((a, i) => {
      const effect = (mask & (1 << i)) ? a.lift * efficacy : 0;
      const close = Math.min(1, a[state] + effect);
      const step = a.amount / unit;
      for (let j = last; j >= 0; j--) {
        mass[j + step] += mass[j] * close;
        mass[j] *= 1 - close;
      }
      last += step;
    });
    return mass;
  }

  function evaluate(mask, used, stress, target, efficacy) {
    const normal = distribution(mask, 'normal', efficacy);
    const delay = distribution(mask, 'stress', efficacy);
    const pmf = [];
    let mean = 0, hit = 0;
    // Mix whole distributions. Mixing account probabilities first would
    // erase the common procurement risk and understate exposure in the tail.
    for (let i = 0; i < size; i++) {
      const probability = (1 - stress) * normal[i] + stress * delay[i];
      if (!probability) continue;
      const amount = signed + unit * i;
      pmf.push([amount, probability]);
      mean += probability * amount;
      if (amount >= target) hit += probability;
    }
    function quantile(q) {
      let cumulative = 0;
      for (const [amount, probability] of pmf) {
        cumulative += probability;
        if (cumulative + 1e-14 >= q) return amount;
      }
      return pmf[pmf.length - 1][0];
    }
    const ids = accounts.filter((a, i) => mask & (1 << i)).map(a => a.id);
    return {
      ids, mean: Math.round(mean * 1e8) / 1e8, hit: target <= pmf[0][0] ? 1 : Math.min(1, hit),
      p10: quantile(.1), p50: quantile(.5), p90: quantile(.9), pmf, used
    };
  }

  // The penalty is a fixed euro cost incurred once if the quarter misses
  // target, regardless of shortfall. It changes the decision, not the PMF.
  // Default frontier: B+D+E at EUR 400,175 and A+B at EUR 396,675.
  // Break-even miss cost = 3500 / (0.68167998333 - 0.63932317077)
  //                       = EUR 82,631.34. At indifference prefer A+B.
  function run({stress = .3, target = 380000, slots = 3, efficacy = 1, penalty = 0} = {}) {
    if (!Number.isFinite(stress) || stress < 0 || stress > 1)
      throw new RangeError('Stress probability must be between 0 and 1.');
    if (!Number.isFinite(target) || target < 0)
      throw new RangeError('Target must be a nonnegative amount in euros.');
    if (!Number.isInteger(slots) || slots < 0)
      throw new RangeError('Slots must be a nonnegative integer.');
    if (!Number.isFinite(efficacy) || efficacy < 0)
      throw new RangeError('Efficacy must be a nonnegative multiplier.');
    if (!Number.isFinite(penalty) || penalty < 0)
      throw new RangeError('Penalty must be a nonnegative amount in euros.');

    const baseline = evaluate(0, 0, stress, target, efficacy);
    const policies = [baseline];
    const eps = 1e-12;
    // Choose the accounts before learning which state occurs. Each subset
    // is assessed once, including no action. Break exact ties by lower cost.
    for (let mask = 1; mask < (1 << accounts.length); mask++) {
      let used = 0;
      for (let i = 0; i < accounts.length && used <= slots; i++) {
        if (mask & (1 << i)) used += accounts[i].slots;
      }
      if (used > slots) continue;
      policies.push(evaluate(mask, used, stress, target, efficacy));
    }

    // Keep distinct portfolios that tie on both criteria. For the selected
    // policies, prefer fewer slots if both mean and hit are identical.
    const frontier = policies.filter(p => !policies.some(q =>
      q.mean >= p.mean && q.hit >= p.hit - eps &&
      (q.mean > p.mean || q.hit > p.hit + eps)
    )).sort((a, b) => b.mean - a.mean || a.used - b.used);
    const expected = frontier[0];
    let optimal = expected, balanced = expected;
    for (const p of frontier) {
      if (p.hit > optimal.hit + eps) optimal = p;
      // Difference of mean - penalty * (1 - hit), avoiding cancellation
      // between the large costs common to both portfolios.
      const gap = p.hit - balanced.hit;
      const gain = p.mean - balanced.mean + penalty * gap;
      const tolerance = 1e-8 + eps * penalty;
      if (gain > tolerance || (Math.abs(gain) <= tolerance && gap > eps))
        balanced = p;
    }
    return {baseline, optimal, expected, balanced, frontier, count: policies.length};
  }
  return Object.freeze({accounts, signed, run});
})();
