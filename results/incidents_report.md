# B1: incident grouping, results on the test months (Aug to Dec, 153 days)

> **Rerun on 11 December 2026 with the current detector.** Test months: 667 alerts became **410 incidents** (largest 24). Reviews by a person per day **1.97 → 0.93 (−53 %)**. Sent to a person: 301 of 667 alerts (45.1 %) → 143 of 410 incidents (34.9 %). Whole year: 834 of 1,443 alerts (57.8 %) → 355 of 802 incidents (44.3 %), reviews per day 2.28 → 0.97 (−57 %). Real problems reaching a person: 58 before and after, **0 lost** (123 over the year, 0 lost). The other figures below are from the 24 November run.

Numbers: `results/incidents_report.csv`. Alert → incident: `results/incidents.csv`.
Rebuild: `python scripts/incidents_report.py`. The grouping rule is in `escalation/incidents.py`.

## The rule

Alerts become **one incident with one review** when they have:

- the **same feeder**,
- the **same verdict and subtype** (same cause),
- and **overlapping time windows** (gap of at most 1 h).

An incident never stretches more than 24 h after its first alert, and alerts from different feeders are never merged.

The router decides each alert as before, then gives the incident the **strictest** tier (T4 > T3 > T2 > T1 > T0). It also checks one rule on the incident as a whole: if 5 or more meters are affected, it goes to a person. So if one alert must go to a person (uncertain, hard trigger, low confidence), the whole incident does. The AI decision and the operator's decision are each **one row** in the hash-chained log, listing every alert of the incident.

## Results

| Test months (Aug to Dec) | Before (per alert) | After (per incident) |
|---|---|---|
| Items in the queue | 659 alerts | **400 incidents** (1.65 alerts each, largest 24) |
| Items in the queue per day | 4.31 | **2.61** |
| **Reviews by a person per day** | **1.89** | **0.88 (−53 %)** |
| Sent to a person | 289 of 659 alerts (43.9 %) | **135 of 400 incidents (33.8 %)** |

| Whole year (the "822 of 1,446" figure) | Before | After |
|---|---|---|
| Sent to a person | 822 of 1,446 alerts (56.8 %) | **345 of 805 incidents (42.9 %)** |
| Reviews by a person per day | 2.25 | **0.95 (−58 %)** |

**Note:** the "before" share counts alerts and the "after" share counts incidents. The fairest comparison is the number of reviews a person actually does, and that number is cut by more than half.

## No real problem lost (test months)

| Check | Before | After |
|---|---|---|
| Event recall (real problems detected) | 0.902 (97 events) | **0.902 (97 events)** |
| Real problems that reach a person | 57 | **57** (0 lost) |
| Alerts handled less strictly because of grouping | – | **0** |
| Alerts handled more strictly (pulled to a person by their incident) | – | 3 |
| Uncertain alerts inside an automatic incident | – | **0** (of 52) |
| Incidents spanning two feeders | – | **0** |

## Honest limits

- **12 test incidents hold alerts from 2 different real problems.** These are two problems with the same cause type, on the same feeder, at the same time (for example two `unusual_pattern` events overlapping). Both are still detected and both still reach a person. But the operator sees one incident, so the dashboard lists every alert inside it.
- The share sent to a person falls less than the review count, because the incidents that remain are the hard ones. 33.8 % of incidents still go to a person, mostly big outages and sags on many meters.
- Grouping looks at the full list of alerts after the fact. In live use an incident grows while it lasts. Today the dashboard routes an incident once, the first time it is opened. Re-routing it when a new alert joins is the next step.
