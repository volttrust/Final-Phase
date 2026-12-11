# Voltrust Tunisia

**Checking energy data before anyone acts on it.** TSYP14 Technical Challenge, *Architects of the Energy Noosphere*, Phase 2.

## What is it?

Voltrust is an AI trust layer for smart-grid data.

Smart meters are arriving in Tunisian homes, and utilities will soon act on their readings automatically. But a reading can be wrong: a sensor drifts, a meter is tampered with, a reading never arrives, or someone injects false data. VoltTrust sits between the raw data and any automatic action. For every alert it answers three questions:

1. **What happened?** A real grid event, an equipment fault, or a data problem.
2. **How sure are we?** A confidence score measured from past results, with a short explanation in English or French.
3. **Who decides?** The system acts alone only when it is safe to; otherwise a person decides, and every decision is logged.

The main idea is simple: **the neighbors are witnesses.** When every meter on a feeder moves together, the grid moved. When one meter disagrees with the others on its phase, that meter is wrong. When one solar home produces less than the others in the same sunshine, its panels are the problem.

## How this README is organised

- **[Part 1: what the challenge asks for](#part-1-what-the-challenge-asks-for)** maps each line of the brief to the code and the number that answers it.
- **[Part 2: beyond the brief](#part-2-beyond-the-brief)** lists what we added on top. Each item names the gap it closes and the number that shows it works.
- **[Going deeper](#going-deeper)** explains how the data, the detector and the escalation work.

## What are the results?

**94% of problems detected, 98% right verdicts, 0.12 false alerts per feeder per day.** Measured on a fresh dataset (seed 2026) that was never used for tuning. An event counts as detected when an alert starts on one of its assets while it is happening.

| Measure | Target | Test months, seed 42 | Test months, fresh seed 2026 |
|---|---|---|---|
| Problems detected (recall) | ≥ 0.90 | 0.91 | **0.94** |
| Right verdict, when detected | ≥ 0.85 | 0.99 | **0.98** |
| False alerts per feeder per day | ≤ 1 | 0.05 | **0.12** |
| Alert precision | | 0.98 | 0.95 |
| Theft: right home among the 3 to check | ≥ 0.70 | 0.76 | 0.76 |
| Confidence calibration error | ≤ 0.08 | 0.083, just over the target (0.066 after learning from operators) | 0.076 |
| Processing time | < 1 s | about 2 ms for all 48 meters | |
| Time until an operator sees an alert (median) | | 7.75 h | 6.5 h |

The operator sees most alerts hours later because meters report in 12-hour batches, as STEG's meters do. Power-cut and tamper alarms arrive at once.

## How do I run it?

### Run the demo

Python 3.10 or later and Node.js 22.12 or later (a Node 20 from 20.19 on also works). From the repository root:

```bash
python scripts/demo.py --install
```

It installs what is missing (`pip install -r requirements.txt` into the Python that runs it, so use a virtual environment if you want one, and `npm ci` in `web/`), then starts three things:

| What | Where | Role |
|---|---|---|
| **3D twin** | http://localhost:5173 | **The Phase 2 application.** A **Twin / Operator** switch in the top bar moves between the twin (pick a home, run an attack, read the verdict) and the operator console (incident queue, review, decisions, decision log). |
| Live Arena | http://localhost:8502 | The twin's back end, not a page. It runs any data attack on any home of Neighborhood 1 through the detector on the spot (a few seconds) and serves the operator console. |
| Phase 1 dashboard | http://localhost:8501 | The **Phase 1 operator dashboard** (Streamlit), kept for reference and for its pilot mode. The operator console in the twin replaces it. |

Ctrl+C stops all three. If a port is already taken by another program, it says which and starts nothing. After the first run, `python scripts/demo.py` is enough. Without the live Arena, the twin still works offline from recorded runs; see [`web/README.md`](web/README.md).

### Run each part

Python 3.10 or later.

```bash
# 1. install
pip install -r requirements.txt

# 2. generate the dataset (about 10 s; data/ already holds seed 42)
PYTHONPATH=src python -m volttrust.sim.simulate --out data --seed 42

# 3. run the detector and score it (about 3 minutes, most of it the SHAP explanations)
PYTHONPATH=src python -m volttrust.detect.run --data data --out results

# 4. rebuild the governance results (about 35 s, see below)
python scripts/rebuild_governance.py
```

To check everything works: `python -m pytest -q`, and in `web/`: `npm run typecheck && npm run lint && npm test && npm run e2e`.

### Trained models

`models/` holds the models trained on seed 42 (January to April for the forest, May to July for the confidence):

| File | Content |
|---|---|
| `isolation_forest.joblib` | The Isolation Forest on the physics residuals, its alert threshold and the SHAP background, with the scikit-learn version it was saved with |
| `confidence_by_rule.json` | The confidence of each rule, measured on the validation months |
| `physics_fits.json` | Each meter's fitted voltage and load profile, for reference: they describe seed 42's own homes, so every run fits them on its own data |

```bash
# rebuild them
PYTHONPATH=src python -m volttrust.detect.run --data data --out results --save-models models
# reuse the forest and the confidence table on another dataset, with no refit
PYTHONPATH=src python -m volttrust.detect.run --data data_2026 --out results/fresh_seed_2026 --models models
```

`python -m volttrust.detect.run --help` lists the equipment options: with or without a substation meter, with STEG's phase map or with phases inferred from the data, with or without a transformer oil sensor.

---

# Part 1: what the challenge asks for

Everything in this part is required by the brief. Together it is the working single-node prototype.

## Scope and data

| The brief asks | What we built | Where |
|---|---|---|
| Choose a slice of the energy system | A smart-metered neighborhood near Tunis: one 100 kVA substation, two low-voltage feeders, 48 homes, 14 of them with rooftop solar | `src/volttrust/sim/` |
| Realistic baseline data | One simulated year (2025) at 15-minute resolution, driven by real Tunis weather and the 2025 calendar. Checked against STEG monthly sales, the Tunisian household average and Moroccan feeder loads. Power flow matches pandapower to within 0.05 V | `notebooks/01`, `tests/test_steg_reality.py` |
| Inject faults, drift, bias and falsified readings, and document how | 208 labelled problems of 28 types, injected in the physical layer or in what one meter reports. True values are kept next to reported ones | [`docs/anomalies.md`](docs/anomalies.md), `data/events.csv` |

## Goal 1: anomaly and bias detection

| The brief asks | What we built | Result |
|---|---|---|
| Monitor voltage, current, power quality, smart-meter readings | Voltage (with min and max), current, active and reactive power, power factor, energy registers, substation frequency | `src/volttrust/detect/features.py` |
| Detect equipment faults, degraded sensors, biased, corrupted and falsified readings, natural failures | Physics checks against the neighbors and the substation, a solar reference panel, an Isolation Forest on the physics residuals | Recall 0.94 on the fresh seed (`results/recall_by_type.csv`) |
| **Tell a genuine grid event from a data-quality problem** | Every alert gets one of three verdicts: grid event, equipment fault, data problem | **98% right verdict** (`results/verdict_confusion.csv`) |

**Why not just an outlier detector?** We scored plain detectors the same way, with the same threshold rule, on the test months of seed 42 (`scripts/baselines.py`, `results/baselines.csv`):

| Detector | Problems detected | Alert precision | False alerts per feeder per day | Verdict |
|---|---|---|---|---|
| **Voltrust** (physics rules, solar checks, forest, verdict table) | **0.91** | 0.98 | 0.05 | 99% right |
| Isolation Forest on the physics residuals, no rules | 0.19 | 1.00 | 0.00 | none |
| Isolation Forest on the raw readings | 0.03 | 0.09 | 0.10 | none |
| One-Class SVM on the raw readings | 0.12 | 0.67 | 0.08 | none |

At about the same false-alert rate, the raw-reading detectors find almost nothing: most problems leave each reading looking ordinary on its own, and show only against the neighbors and the physics. The physics residuals make the forest precise, and the rules find most of the problems.

## Goal 2: confidence and explainability

| The brief asks | What we built | Result |
|---|---|---|
| A confidence score | Measured per rule on the validation months, not set by hand | Calibration error 0.076 on the fresh seed, 0.083 on seed 42 (target ≤ 0.08); 0.066 once it learns from operators |
| A plain-language explanation | Four lines per alert, in English and French: what we saw, why we think so, what to check, evidence. Built only from logged numbers | `app/templates.yaml`, `app/explain.py` |
| An auditable decision log | Hash-chained SQLite log with the detector version, the data window and a SHA-256 of the raw readings behind each decision | `escalation/router.py` |
| Interpretable methods (SHAP, LIME, rule-backed models) | Physics rules, a rule table, SHAP on the Isolation Forest | SHAP names the corrupted signal 95% of the time (`results/explanation_quality.csv`) |

## Goal 3: human-AI escalation and governance

| The brief asks | What we built | Where |
|---|---|---|
| Thresholds for automatic corrective actions | Five tiers, T0 (log only) to T4 (emergency). Per-verdict confidence bands at 0.85 and 0.60 | `escalation/policy.yaml` |
| Situations requiring human approval | Always a person: anything that accuses a customer or means a physical action, every possible theft, 5 or more meters at once, safe mode | `escalation/policy.yaml` |
| An operator interface to review, override or approve | The operator console in the twin: incident queue, explanation, raw signal, evidence, SHAP, homes to check, Approve / Override / Escalate / Undo, the decision log. (The Phase 1 version is the Streamlit dashboard, `app/dashboard.py`.) | `web/src/panels/operator/`, `app/operator_api.py` |
| Address over-trust and under-trust | A reason is required to override. No button is pre-selected. The system never accuses a single home: theft goes to the phase with a ranked list of 3 homes to check. A pilot mode with trap items measures whether people approve wrong verdicts (in the Phase 1 dashboard; scored by `scripts/pilot_report.py`) | `app/dashboard.py`, `scripts/pilot_report.py` |

## Goal 4: shared learning (design)

| The brief asks | Our design |
|---|---|
| What is shared | Rule track records (how often each rule was right), confirmed pattern cards (attack type, shape, size buckets) and one voltage number per 15 minutes |
| What stays local | Every raw reading, meter number and customer detail |
| Why | Readings are personal data under Tunisia's Organic Law 2004-63, and none are needed to learn what a pattern looks like or how reliable a rule is |

The brief allows multi-node sharing to stay a design. We built and measured it; see Part 2.

## Evaluation

| The brief asks | Result | Where |
|---|---|---|
| Detection precision and recall | 0.95 and 0.94 (fresh seed) | `results/fresh_seed_2026/summary.json` |
| False-positive rate | 0.12 false alerts per feeder per day | same |
| Explanation quality | SHAP names the right signal 95% of the time. Fidelity: setting that signal to normal clears the alert 100% of the time (a random other signal: 50%). Stability: the same signal is named 99.6% of the time under small noise, and 97% of alerts of one problem type name the same signal | `results/explanation_quality.csv`, `results/explanation_checks.csv` |
| Response latency | About 2 ms per snapshot; median 6.5 to 7.75 h until the operator sees an alert, because of 12-hour batches | `results/summary.json` |

---

# Part 2: beyond the brief

## Deeper answers to the brief's own goals

Each of these closes a gap we found in our own Phase 1 work.

| Addition | Gap it closes | Result | Where |
|---|---|---|---|
| **Trusted data stream** | The brief defines the trust layer as standing "between raw data and automated action". Phase 1 only labelled readings. Now automatic decisions write a cleaned copy, where suspect values are replaced by the physics estimate | **Voltage error cut by 48%** against the true values. Readings waiting for a person are never touched | [`results/trusted_readings_report.md`](results/trusted_readings_report.md) |
| **"I'm not sure" verdict** | Over-trust. Split conformal prediction marks an alert uncertain when more than one verdict fits, and sends it to a person | Coverage 97.2% (target 90%), 7.8% of alerts uncertain | [`results/conformal_report.md`](results/conformal_report.md) |
| **Enforced safety controls** | Thresholds that only lived in the policy file. Now: undo within 15 minutes, a T3 nobody answers falls back to a safe default, a circuit breaker stops automatic actions after 20 and survives a restart | Tested in `escalation/test_router.py` | [`results/governance_check.md`](results/governance_check.md) |
| **Incident grouping** | Under-trust: 58% of alerts went to a person, mostly one outage counted many times. Alerts from one cause on one feeder are now one incident and one review | **Reviews per day −53%**, no real problem lost | [`results/incidents_report.md`](results/incidents_report.md) |
| **Confidence that learns from operators** | Overrides fed nothing back. Each approval or override now moves that rule's confidence a little. Two overrides in a row send the next similar alert to a person | Calibration error 0.083 → 0.066 | [`results/operator_learning_report.md`](results/operator_learning_report.md) |
| **Attack Arena and campaign** | Small samples (4 events per attack). Every attack is injected 200 times at clean moments, with 95% ranges | e.g. coordinated false data 100%, voltage bias 99%, replay 82% on the attacked home | [`results/arena_campaign.md`](results/arena_campaign.md) |
| **Blind red team** | We tuned the detector, so our own attacks can't fully test it. Five attacks were written by a team that never saw the detector | Found one blind spot (fake power-cut alarms, 0% → 99% after a fix). One is kept as a known limit | [`docs/blind_attacks.md`](docs/blind_attacks.md) |
| **Breaking point** | "How far can it be fooled?" We increased the number of colluding meters until the system failed | With a substation meter, it never blamed an honest home in 120 runs. Without one, it does once 4 of 8 homes lie | [`results/network/breaking_point.md`](results/network/breaking_point.md) |

## Bonus: what the brief does not ask for

| Addition | What it is | Result | Where |
|---|---|---|---|
| **Working multi-node sharing** | Three neighborhoods (seeds 42, 2026, 7). Each shares one number per 15 minutes: the median voltage of its homes relative to normal. No meter number, no reading | Without a substation meter, honest homes blamed in 66 of 120 runs. With the other neighborhoods as witnesses: **7 of 120**, and no attack goes unseen | `src/volttrust/network/witness.py`, [`results/network/`](results/network/) |
| **Pattern cards** | After an operator confirms an attack, a small card signed with an HMAC key (type, shape, size buckets, no readings) goes to the other nodes. The same pattern in 3 neighborhoods alerts a person at STEG | | `src/volttrust/network/cards.py` |
| **Shared rule track records** | A new neighborhood borrows the others' rule track records, and a lying node is tested | On the test months, calibration error 0.094 with the network against 0.163 alone. In the first four weeks the network does not help yet (0.239 against 0.166) | `scripts/shared_learning.py`, `results/shared_learning.csv`, `results/poisoning.csv` |
| **3D digital twin** | Three neighborhoods placed near Tunis. Pick a home, run an attack, read the verdict, and switch on **Show the truth** to see the true value next to the reported one | | `web/` |
| **Live attacks** | Any data attack on any home of Neighborhood 1 runs through the real detector in a few seconds | | `src/volttrust/arena.py`, `scripts/arena_server.py` |
| **One-command demo** | `python scripts/demo.py` starts everything | | `scripts/demo.py` |
| *Experimental:* investigation agent | A rule-based pipeline (detect, look up similar cases, explain, propose) with its own API. **Not part of the demo** | | `src/volttrust/agent/` |

## Business scope

VoltTrust is offered to STEG as a yearly subscription per smart meter, after a paid 6-month pilot in one zone that starts in shadow mode. All figures are estimates; the full analysis is in the project report, section 15.

| The bonus asks | Our plan |
|---|---|
| **Budget** | 6-month pilot for one substation: 13,500 to 37,000 TND (integration with STEG's systems 10,000 to 25,000, server 1,500 to 6,000, field visits 1,000 to 3,000, operator training 1,000 to 3,000), up to 44,500 TND with optional sensors. Funding needed for 2027 and 2028: about 217 k TND. Price: 1 to 3 TND per meter per year (1.7 TND on average), repaid by recovering 3.7 to 6.6 kWh per meter a year |
| **Implementation** | Agreement, connection, 2 months in shadow mode, then 2 months live: 6 to 8 months with 2 engineers, a part-time STEG grid engineer and 1 to 2 operators |
| **Production** | Containers inside STEG's data center with a versioned policy file; the data never leaves. Alarms are handled in minutes, other checks on each 12-hour batch. If VoltTrust stops, STEG's systems carry on unchanged |
| **Continuous training** | Monthly refit, calibration reviewed every quarter. Labels come from operator approvals, overrides and field checks; each new model is shadow-tested and approved first. About 0.25 to 0.5 data engineer per district |
| **Integration** | Reads the head-end, the meter data system (MDMS) and GIS. Writes suspect-reading flags and work orders. An add-on, not a replacement; the main risk is data access |
| **Deployment cost** | Pilot 13.5 to 44.5 k TND. After that, software set-up per substation is almost free; the cost drivers are integration, optional retrofit hardware (0 to 7,500 TND per substation) and support staff. Compute stays small: a full year for 48 meters is checked in under a minute on a laptop |

| Year | Stage | Meters | Revenue | Costs | Result |
|---|---|---|---|---|---|
| 2027 | Pilot and first zone | ≈ 5,000 | 25 k TND | 135 k TND | −110 k TND |
| 2028 | Pilot zones | ≈ 75,000 | 128 k TND | 235 k TND | −107 k TND |
| 2029 | All first-phase zones | ≈ 340,000 | 578 k TND | 280 k TND | +298 k TND |

Break-even at about 140,000 meters (2029).

## Known limits

- **Four hard triggers wait for detector inputs.** Safety classes, physical actions, novelty and "detectors agree" are in the policy and tested with hand-made inputs, but the detector does not produce their inputs yet.
- **Calibration just over target on seed 42.** On its test months the confidence is off by 0.083 on average, against a target of 0.08 (0.076 on the fresh seed). Learning from operators brings it to 0.066. The detector changes of December (power-cut alarms the meter's own readings contradict, channels judged by what each meter sends) moved it from 0.075.
- **No human pilot yet.** Over- and under-trust are measured only with simulated, perfect operators. Pilot mode and its scoring script are ready.
- **Slow faults.** Current-sensor problems keep the power equation intact, so they show only in the phase balance: caught after 128 to 190 h, pointing to a phase rather than a home. A failing transformer cooling system is hard to see without an oil sensor. Voltage drift and solar-reading attacks are caught about 41% of the time within 72 h.
- **Collection gaps.** About 10% of readings are never collected, as in a real system, and some short events fall entirely inside those gaps. An attacker who makes peak-load batches fail is not caught (documented in the campaign).
- **Simulated data.** Real labelled fault data is rare, as the brief says. A real deployment would start in shadow mode: verdicts logged, nothing acted on.

---

# Going deeper

## How the data is made

Real grid data with labelled faults is very rare, so we simulate it in two layers.

1. **The physical neighborhood.** Each home's consumption follows the real hourly Tunis weather (air conditioning, heating, lighting), the 2025 calendar (Ramadan, holidays, the July heatwave) and its own rooftop solar. A power flow then computes the voltages and currents on every feeder. Grid events and equipment faults are injected here, so every sensor sees them consistently.
2. **The meters.** Each meter adds its normal measurement noise. Data problems (drift, bias, frozen values, spikes, missing readings, replayed or falsified readings) change only what one meter *reports*. The true values are kept next to the reported ones.

The data also matches what the Tunisian utility (STEG) really collects: readings arrive in 12-hour batches with gaps, alarms (power cut, tamper) arrive at once, and only 3 of the 14 solar homes share their inverter's own reading.

| Split | Months | Content |
|---|---|---|
| train | Jan to Apr | normal operation and real grid events only |
| val | May to Jul | all problem types except two; used to set thresholds |
| test | Aug to Dec | all types, including two attacks never seen before: replayed readings and coordinated false data |

See [`docs/anomalies.md`](docs/anomalies.md) for how every problem type was generated, and [`inputs/README.md`](inputs/README.md) for the real data sources.

### Files in `data/`

| File | Content |
|---|---|
| `meters.parquet` | Reported readings per home every 15 minutes: voltage, current, power, energy registers, solar output where shared, with labels |
| `meters_true.parquet` | The same readings, true values (rebuilt by the simulator when missing) |
| `feeder_head.parquet` | Substation readings per feeder and phase |
| `transformer.parquet` | Transformer load, temperature and losses |
| `context.parquet` | Weather, calendar and the reference solar panel |
| `alarms.csv` | Alarms the meters send at once |
| `collection_log.csv` | Readings the substation failed to collect |
| `events.csv` | One row per injected problem: type, verdict, assets, start, end, parameters |
| `meters.csv`, `topology.json` | Meter details and the network layout |
| `sample_meters_week.csv` | One week of readings as CSV, for a quick look |

Every row carries `is_anomaly`, `event_id`, `anomaly_type`, `family` and `verdict` (`grid_event`, `equipment_fault` or `data_quality`).

## How the detector works

| Layer | What it does |
|---|---|
| **Physics** | Checks each meter against what the feeder physics says it should read, checks that power equals voltage times current, checks that the homes on a phase add up to what the substation sent, and watches for frozen values, missing data, tamper alarms, power-cut alarms the meter's own readings contradict, and transformer overload. |
| **Solar panels** | Compares each solar home with a clean reference panel in the same sunshine: a tripped inverter, a failed string, dust, a stuck reading, or a reading higher than the sun allows. |
| **Pattern model** | An Isolation Forest on the physics residuals catches what the rules miss. SHAP names the signal that made each reading look unusual. |
| **Verdict** | A rule table gives every alert a verdict, a confidence measured on the validation months, and an explanation. |

When the homes on a phase use more than the substation records (possible theft), the alert goes to the phase with a ranked list of homes to check first. **The system never accuses a single home**; a person always decides.

## Who decides: escalation

Every alert goes to one of five tiers, from T0 (log only) to T4 (emergency: the grid's protection acts and a person is alerted). Some cases always go to a person, whatever the confidence: anything that means a physical action or accuses a customer, uncertain verdicts, many meters at once, and every possible theft. Dust on solar panels sends the owner a cleaning tip automatically, which the operator can undo.

Alerts from one cause on one feeder are grouped into one incident, which takes the strictest tier of its alerts. Every decision, by the system or by an operator, is written to a hash-chained log with the detector version, the data window and a fingerprint of the raw readings behind it. Homes appear by meter number only, and the raw readings are kept for one year, in line with Tunisia's personal data law (Organic Law 2004-63).

## How to rebuild the results

The governance results come from four scripts that read the detector's output, and each one reads what the one before it wrote. After you rerun the detector, rebuild all of them with one command (about 35 s):

```bash
python scripts/rebuild_governance.py
```

It runs, in this order, and stops at the first failure:

1. `scripts/conformal_report.py`: the "I'm not sure" verdict. Writes `results/conformal_sets.csv` and `results/conformal_report.csv`.
2. `scripts/incidents_report.py`: incident grouping. Writes `results/incidents.csv` and `results/incidents_report.csv`.
3. `scripts/trusted_readings.py`: the trusted data stream. Writes `results/trusted_readings.parquet` and `results/trusted_readings_report.csv`. It rebuilds the true readings with the simulator if `data/meters_true.parquet` is missing.
4. `scripts/operator_learning.py`: confidence learning from operators. Writes `results/operator_learning_report.csv`.

The other results:

| Result | Command |
|---|---|
| Arena campaign | `PYTHONPATH=src python scripts/arena_campaign.py --runs 200` |
| Plain detectors (baselines) | `python scripts/baselines.py` |
| Explanation fidelity and stability | `python scripts/explanation_checks.py` |
| Breaking point | `PYTHONPATH=src python scripts/breaking_point.py` |
| Three neighborhoods, full year | `PYTHONPATH=src python scripts/network_year_eval.py` |
| Shared rule track records | `python scripts/shared_learning.py --nodes seed42=results seed2026=results/fresh_seed_2026 --split-by-feeder` |
| Operator pilot | `python scripts/pilot_report.py` |

The short `.md` explanations next to each report are written by hand and are not rebuilt.

## Repository layout

```
data/            the dataset (seed 42)
src/volttrust/   sim/: the simulator and fault injection (blind_attacks.py: the red team's attacks)
                 detect/: the detector and its evaluation
                 network/: the network witness and pattern cards
                 arena.py: live attack injection
                 agent/: experimental investigation agent, not part of the demo
escalation/      the escalation router, its policy, incidents and the decision log
app/             the operator desk API, the explanation wording (EN, FR) and the Phase 1 Streamlit dashboard
web/             the 3D twin and operator console (React, TypeScript, three.js)
notebooks/       01: data exploration and realism checks; 02: the detector and its results
results/         detector outputs for seed 42, the fresh seed 2026 and the three-neighborhood network
inputs/          real data used to drive and check the simulation
docs/            how each anomaly was generated, the blind attacks, screenshots
tests/           physics, labels, power-flow cross-check, detector, arena and dashboard tests
scripts/         demo start, result rebuilds, fixture export for the twin
```

## Data sources

- Weather: [Open-Meteo](https://open-meteo.com/) historical API, Tunis 2025 (CC BY 4.0).
- STEG open data: monthly electricity sales by voltage level.
- Residential feeder loads, Laayoune, Morocco: UCI Machine Learning Repository, dataset 1158 (CC BY 4.0).
- Household benchmark: UNESCWA (2017).
- Map: Natural Earth (public domain); satellite imagery Sentinel-2 cloudless 2016 by EOX (CC BY 4.0).
