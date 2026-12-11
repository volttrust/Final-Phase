# A4: the "I don't know" verdict, results on the test months (Aug to Dec)

> **Rerun on 11 December 2026 with the current detector.** Test months: 667 alerts (652 matched to an event). Coverage **97.2 %**, 52 alerts uncertain (**7.8 %**, still 45 `head_outage` and 7 `group_voltage_drop`), accuracy of the alerts not uncertain 94.6 %. Calibration error (ECE) **0.083**, just over the 0.08 target (0.079 on the alerts not uncertain). Sent to a person: 301 of 667 (45.1 %) on the test months, 834 of 1,443 (57.8 %) over the year, unchanged by A4. The other figures below are from the 24 November run.

Numbers: `results/conformal_report.csv`. Thresholds: `results/conformal_table.json`.
Per-alert sets: `results/conformal_sets.csv`. Rebuild: `python scripts/conformal_report.py`.

## What was done

- Every alert gets a score for each of the 3 verdicts, taken from the rule confidences. Its own verdict gets its measured confidence. The rest goes to the other two verdicts: more to a verdict that another fired rule supports, or where this rule's mistakes went in May to Jul.
- **Split conformal, fitted on May to Jul only** (559 alerts matched to a real event). Score = 1 − score of the true verdict. Target coverage 90 %.
- Each deciding rule with at least 20 matched validation alerts gets its own threshold (per-rule, "Mondrian" conformal). Smaller rules share one threshold.
- An alert whose set holds more than one verdict is `uncertain=True`. The router sends it to a person (T3) with the reason "more than one verdict possible" / "plusieurs verdicts possibles". The dashboard shows it in the queue and on the alert.
- The method was chosen on the validation months. It was not re-tuned after seeing the test months.

## Results on the test months (659 alerts, 644 matched to an event)

| | Before A4 | After A4 | Target |
|---|---|---|---|
| Coverage (true verdict in the set) | – | **97.2 %** | 90 % |
| Alerts marked uncertain | – | **52 (7.9 %)** | – |
| Accuracy of alerts **not** uncertain | 95.0 % (all alerts) | **94.6 %** | should go up |
| Accuracy of the uncertain alerts | – | 100 % | – |
| Calibration error (ECE), all alerts | 0.075 | **0.075** | ≤ 0.08 ✅ |
| ECE, alerts not uncertain | – | 0.070 | – |
| Alerts sent to a person, test months | 289 of 659 (43.9 %) | **289 (43.9 %)** | – |
| Alerts sent to a person, whole year | 822 of 1,446 (56.8 %) | **822 (56.8 %)** | – |

## Honest reading

- **Coverage is met.** It is above target (97 % instead of 90 %) because the verdicts are already right about 96 % of the time.
- **Accuracy of the "sure" alerts did not go up. It went down slightly (95.0 % → 94.6 %).** The 52 uncertain alerts were all right: 45 `head_outage` and 7 `group_voltage_drop`. In May to Jul these rules had wrong verdicts. Most `head_outage` "mistakes" were a feeder outage that happened at the same time as a meter data problem, and those did not come back in Aug to Dec.
- **The real errors in Aug to Dec were not caught.** 14 `group_voltage_rise` alerts were actually equipment faults. That rule had only 3 alerts in May to Jul, too few to learn that it mixes up verdicts. Conformal can only warn about mistakes the calibration months show.
- **No extra work for operators:** all 52 uncertain alerts were already going to a person (5 or more meters affected), so the share sent to a person did not change.
- With **one threshold for all rules** (plain split conformal), 0 % of test alerts are uncertain at 90 %. At this target, the system is "sure enough" for every alert.
- ECE is unchanged because A4 adds a set of verdicts but does not move the stated confidence.

## Limits and next steps

- The confidence table and the conformal thresholds are both fitted on the same three months, so the 90 % guarantee is approximate. The test months are the real check, and coverage holds there.
- Alerts from one event are not independent: one event can produce 7 "mistakes". Next step: count one mistake per event, not per alert, when fitting. Decide that on the validation months.
- Rules with few validation alerts (`group_voltage_rise`) need more data. B2 (learning from operator overrides) is the natural fix.
- `run.py` does not call this step yet. Rerunning the detector needs `python scripts/conformal_report.py` afterwards.
