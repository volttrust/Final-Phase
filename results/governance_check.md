# Governance (Role 3): final check

> **Rerun on 11 December 2026 with the current detector.** Calibration error (ECE), test months: 0.083 at the start and after A4, **0.066 after B2**. Reviews per day 1.97 → 0.93 (−53 %). Sent to a person: 834 of 1,443 alerts (57.8 %) over the year, 301 of 667 (45.1 %) on the test months. The other figures below are from the 24 November run.

Checked on 2026-11-24, branch `governance-b2` (commit `d4bf43b`). No code was changed. Every number below was recomputed in memory from the current code and the committed results.

## Summary table

| Task | Done when | Status | Key number |
|---|---|---|---|
| **A2** Router wired | All hard triggers can fire from real alerts; timeouts and undo enforced; circuit breaker survives a refresh | **OK for 6 of 10 triggers; 4 waiting for Detection** | Timeout: a T3 expires at 5 min (grid event) with a "safe default" row. Undo works at 14 min and is refused at 16 min. Breaker trips after 20 actions, read from SQLite, across a new router. |
| **A3** Trusted data stream | T1 and T2 actions write a cleaned copy; error vs true values before and after | **OK (batch, not live: see problem 2)** | Voltage error −48.4 %, power −3.7 %, current 0 %. 0 values cleaned under T3/T0. |
| **A4** "I don't know" | Split conformal on May to Jul; uncertain alerts go to a person | **OK (weak gain: see problem 4)** | Coverage 97.2 % (target 90 %). 7.9 % uncertain. Accuracy of the rest 94.6 % (was 95.0 %). 229 of 229 uncertain alerts go to T3. |
| **B1** Incidents | One cause on one feeder = one incident and one review; reviews per day before and after | **OK** | Reviews per day 1.89 → 0.88 on Aug to Dec (−53 %). 0 incidents span two feeders. Recall 0.902 → 0.902; 0 problems lost their person. |
| **B2** Operator learning | Approve/override updates the rule's counts; two overrides → next similar alert to a person | **OK** | `group_voltage_rise` (single): stated 0.727 → 0.686 on average (real 0.577). Two overrides → T3 "operators overrode this kind of alert twice" (5 incidents in the simulation). |

## A2: each hard trigger in `policy.yaml`

Counts are over the 1,446 alerts of the year, built the way the dashboard builds them.

| Trigger | Fed by | Can fire today? | Real alerts meeting it |
|---|---|---|---|
| `safety_classes` (T4) | subtype `overvoltage_trip` / `fault_current` | **Waiting for Detection**: no detector produces these subtypes | 0 |
| `safe_mode` | policy switch | Yes (tested) | – |
| `physical_actions` | `proposed_action` | **Waiting for Detection**: not in `alerts.csv`, default "flag_reading" | 0 |
| `accusatory_classes` | subtype | Yes | 97 (tampering, falsified) |
| `always_human_subtypes` | subtype | Yes. `energy_gap`: 113; `pv_aging_inspect`: produced by the detector, none this year | 113 |
| `uncertain` (A4) | `results/conformal_sets.csv` | Yes | 229 |
| `novelty_threshold` | `novelty` | **Waiting for Detection** (autoencoder) | 0 |
| `detectors_agree` | `detectors_agree` | **Waiting for Detection** | 0 |
| `correlated_meters` | `neighbors_affected` × meters on the feeder (and meters in the incident) | Yes | 745 |
| `max_auto_customers` / `max_auto_kw` | `customers_affected` / `kw_affected` | **Partly**: both are stand-ins, customers = meters affected and kW = the energy-gap kW. 499 alerts exceed the customer limit but are always caught first by "correlated". No alert exceeds 50 kW. The real values wait for Detection. | 499 / 0 |
| circuit breaker | AI T1/T2 rows in SQLite | Yes, survives a restart | – |
| "overridden twice" (B2) | operator rows in SQLite | Yes | – |

## Calibration error (ECE) at each step, test months (target ≤ 0.08)

| Step | ECE |
|---|---|
| Start (after A2) | 0.075 |
| After A4 | 0.075 (A4 adds a set of verdicts, it does not move confidence; 0.070 on alerts not uncertain) |
| After B2 (simulated operators) | **0.064** |

## Share sent to a person at each step

| Step | Whole year | Test months (Aug to Dec) |
|---|---|---|
| Start (after A2) | 822 of 1,446 alerts (56.8 %) | 289 of 659 alerts (43.9 %) |
| After A4 | 822 of 1,446 (56.8 %): every uncertain alert was already going to a person | 289 of 659 (43.9 %) |
| After A3 | unchanged (A3 does not route) | unchanged |
| After B1 | **345 of 805 incidents (42.9 %)**, 0.95 reviews per day | **135 of 400 incidents (33.8 %)**, 0.88 reviews per day |
| After B2 (simulated, test months only) | – | **133 of 400 (33.3 %)** |

## Working together, tests, log, dashboard

- **Later tasks did not break earlier ones:**
  - Refitting A4 gives the same thresholds and the same uncertain flags as the saved files.
  - The thresholds are identical when the test rows are removed: nothing was fitted on Aug to Dec.
  - B1 grouping matches `results/incidents.csv`.
  - Routing all incidents with today's router (after B2) still sends 229 of 229 uncertain alerts to T3.
  - All 269 alerts behind a replaced value in the A3 stream are T1/T2 data problems under today's routing.
  - The 3 incidents that B2's "overridden twice" rule sends to a person are equipment faults, which A3 never cleans.
- **What each fit used:**
  - Confidence table: May to Jul.
  - Conformal thresholds: May to Jul.
  - A3 voltage model: Jan to Apr; A3 guard K: May to Jul.
  - B2 used the test labels only to simulate operators, each incident using only earlier decisions. Nothing was tuned on them.
- **`python -m pytest`: 135 passed**, 2 warnings (an old NumPy deprecation in `features.py`).
- **Hash chain verifies:**
  - the real dashboard log `app/state/decision_log.sqlite` (2 rows);
  - the log after routing all 805 incidents;
  - the temporary logs of the A2 checks and the dashboard run.
- **Dashboard, EN and FR:**
  - starts without errors;
  - the queue shows incidents;
  - an uncertain alert shows "Uncertain: more than one verdict possible" / "Incertain : plusieurs verdicts possibles";
  - "Rule confidence, learned from operators" / "Confiance de la règle…" is shown;
  - Approve logs;
  - a solar-dust incident shows Undo, and Undo works;
  - "Log chain intact" / "Chaîne du journal intacte" is shown.

## Problems found

1. **A2: 4 hard triggers cannot fire from real alerts yet.**
   - `safety_classes`, `physical_actions`, `novelty` and `detectors_agree` have no input from the detector.
   - `customers_affected` and `kw_affected` are stand-ins (meters affected, energy-gap kW).
   - The code is ready and tested with hand-made inputs; this is waiting for Detection.
2. **A3 is a batch step, not live.**
   - The cleaned copy is written by `scripts/trusted_readings.py` from the router's tiers, not at the moment the router decides T1/T2.
   - It also routes without operator learning (B2). Today this changes nothing, because no T3 alert is cleaned and the 3 incidents B2 escalates are equipment faults.
   - But if A3 goes live it must use the same router as the dashboard.
3. **The results are not rebuilt together.**
   - `src/volttrust/detect/run.py` does not call the A4, B1, A3 or B2 scripts.
   - After rerunning the detector, they must be rerun by hand in this order: `conformal_report.py`, `incidents_report.py`, `trusted_readings.py`, `operator_learning.py`. Otherwise the results go out of date.
4. **A4 works but adds little.**
   - The 52 uncertain test alerts were all right, so accuracy of the rest went down slightly (95.0 % → 94.6 %).
   - The real errors (`group_voltage_rise`, 14 alerts) were not flagged, because that rule had only 3 alerts in May to Jul.
   - It also adds no review, because every uncertain alert was already going to a person.
5. **A3 truth file missing.** `data/meters_true.parquet` is not in `data/`. The script rebuilds it with the simulator and checks it against `data/meters.parquet`; it matches exactly.
6. **A3 power and current.** 762 of 14,826 replaced power values got worse (on balance power error still falls 3.7 %), and current is not improved.
7. **B1: 12 test incidents (39 in the year) hold two different real problems** of the same type, on the same feeder, at the same time. Both are still detected and still reach a person.
8. **B2:**
   - `group_voltage_rise` only moves part of the way (0.727 → 0.686, real 0.577): its 26 alerts come in only 6 incidents.
   - Learning also moves 19 incidents from T2 (notified) to T1 (silent). Silent rules stop receiving feedback.
