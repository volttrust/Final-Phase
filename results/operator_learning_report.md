# B2: confidence learns from operators, simulated on the test months (Aug to Dec)

> **Rerun on 11 December 2026 with the current detector.** Calibration error (ECE) on the test alerts **0.083 → 0.066** (target ≤ 0.08, met only after learning). Incidents sent to a person 143 → 141 of 410, reviews per day 0.93 → 0.92. The simulated operators answered 225 incidents: 254 observations, 234 approvals and 20 overrides. `group_voltage_rise` (single): 28 alerts, really right 0.607, stated confidence 0.690 on average while learning and 0.722 at the end. The other figures below are from the 24 November run.

Numbers: `results/operator_learning_report.csv` (headline, then one row per rule and cell).
Rebuild: `python scripts/operator_learning.py`. Logic: `escalation/router.py` (section "B2").

## How it works

- Each alert's **kind** is its deciding rule plus its cell: alone ("single") or with other rules ("agree"). The decision log records it.
- An operator's **approve** counts as one "right" for each kind in the alert or incident, and an **override** counts as one "wrong". An incident of 24 alerts is one observation, not 24. If the operator changes their mind, only the latest decision counts. Escalate and undo teach nothing.
- The counts are read from the SQLite decision log, so they survive a dashboard refresh or a restart. Every operator row records the old and new confidence and why.
- New confidence = (right in May to Jul + approved + 10 × prior) / (alerts in May to Jul + decisions + 10), capped at 0.97. This is the same formula as the fitted table, with more data. One decision moves it by at most 1 / (n + 11), where n = the rule's May to July alerts.
- If the last two operator decisions on a kind were both overrides, the next alert of that kind goes to a person (T3). The log reason is "operators overrode this kind of alert twice". An approval in between resets this.
- **Simulation:**
  - The test incidents are routed in the order they were seen, each with the confidence learned from earlier decisions only.
  - The simulated operators answer every incident they would see (T2 notified, T3 to decide, T4 emergency), using the true labels: approve if most of its alerts have the right verdict, override otherwise.
  - Nothing was tuned.

## Results

| | Before | After |
|---|---|---|
| `group_voltage_rise` (single), stated confidence | 0.727 | **0.686** on average while learning, **0.706** at the end |
| … real share right (26 alerts) | 0.577 | 0.577 |
| … gap between stated and real | 0.150 | **0.109** |
| Calibration error (ECE), all test alerts | 0.075 | **0.064** (target ≤ 0.08 ✅) |
| Incidents sent to a person | 135 of 400 (33.8 %) | **133 of 400 (33.3 %)** |
| … of which sent by "overridden twice" | – | 5 |
| Reviews by a person per day | 0.88 | 0.87 |
| Largest confidence change from one decision | – | 0.073 |

The simulated operators answered 212 incidents. That gave 240 observations (one per rule cell per decision): 221 approvals and 19 overrides.

## Honest reading

- **Calibration improves overall:** ECE falls from 0.075 to 0.064. Rules that were too modest rise toward reality, for example the pattern detector with other rules agreeing, from 0.744 to 0.913, which is right 100 % of the time.
- **`group_voltage_rise` moves the right way, but only part of the way:** 0.727 → about 0.69–0.71 against a real 0.58. Its 26 alerts arrive in only 6 incidents, and an operator decides once per incident. 4 of those 6 incidents had mostly right alerts and were approved, which hides the wrong alerts inside them. More decisions would bring it further down.
- **Slightly fewer reviews (net −2):**
  - 5 incidents moved from T3 to T2. All were `night_leakage`, which was right 11 times out of 11; its confidence rose past 0.85.
  - 3 incidents moved from T2 to T3, because operators had overridden that kind twice.
- **Watch out: 19 incidents moved from T2 (automatic + notify) to T1 (silent).** Their rules earned confidence ≥ 0.85, so operators no longer see them. That also means those rules stop getting feedback, a self-reinforcing loop. A fix to consider: keep showing a small random sample of T1 decisions to operators.
- The simulated operators are perfect: they always know the true answer. Real operators make mistakes, so real learning will be slower and noisier.
