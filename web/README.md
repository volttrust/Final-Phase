# VoltTrust twin (web)

The 3D twin of three neighborhoods. It only draws: every verdict, confidence, tier and sentence comes from
the files in `public/fixtures/`, written by `scripts/export_twin_fixtures.py` from the real VoltTrust code.

## Run it (offline)

```bash
npm install
npm run build
npm run preview      # http://localhost:4173 (check that this app is the one answering)
```

For development: `npm run dev`.

## Refresh the data

All commands run from the repository root. The generated datasets are gitignored, so a fresh clone makes
them first (each simulation takes about 16 s, each detector run about 40 s or more).

1. The true values for seed 42 (neighborhood 1), without touching the committed `data/`:

   ```bash
   PYTHONPATH=src python -m volttrust.sim.simulate --out data_tmp42 --seed 42
   cp data_tmp42/meters_true.parquet data/
   rm -r data_tmp42
   ```

2. The other two neighborhoods. Seed 2026's detector results are committed in `results/fresh_seed_2026/`,
   so only seed 7 is detected:

   ```bash
   PYTHONPATH=src python -m volttrust.sim.simulate --out data_2026 --seed 2026
   PYTHONPATH=src python -m volttrust.sim.simulate --out data_seed7 --seed 7
   PYTHONPATH=src python -m volttrust.detect.run --data data_seed7 --out results/seed7 --confidence-table results/fitted_models.json
   ```

3. The fixtures (neighborhoods and recorded attack runs). This only reads the results above:

   ```bash
   PYTHONPATH=src python scripts/export_twin_fixtures.py
   ```

   Without flags this drops the blind red-team runs and the vote from the attack menu. The committed
   fixtures are exported with both, plus step 4:

   ```bash
   PYTHONPATH=src python scripts/export_twin_fixtures.py --blind --vote --upstream
   ```

   `--vote` reads `data_net/` and `results/network/year/`. Make them first (the detector runs take a few
   minutes each):

   ```bash
   PYTHONPATH=src python -m volttrust.sim.simulate --out data_net/n1 --seed 42 --network-seed 1
   PYTHONPATH=src python -m volttrust.sim.simulate --out data_net/n2 --seed 2026 --network-seed 1
   PYTHONPATH=src python -m volttrust.sim.simulate --out data_net/n3 --seed 7 --network-seed 1
   PYTHONPATH=src python -m volttrust.network.witness data_net/n1 data_net/n2 data_net/n3
   PYTHONPATH=src python scripts/network_year_eval.py
   ```

4. The shared supply step (`upstream_event.json`). `--upstream` does step 3 and then, for each neighborhood,
   simulates the step into `data_upstream/`, `data_2026_upstream/` and `data_seed7_upstream/` and runs the
   detector into `results/upstream_n1|n2|n3/`, unless those folders already hold `alerts.csv` (then they
   are reused). It compares them with no-step detector runs: `results/seed7` for n3, and for n1 and n2 the
   baselines below, which it also makes itself when they are missing:

   ```bash
   PYTHONPATH=src python -m volttrust.detect.run --data data --out results/upstream_baseline_n1 --confidence-table results/fitted_models.json
   PYTHONPATH=src python -m volttrust.detect.run --data data_2026 --out results/upstream_baseline_n2 --confidence-table results/fitted_models.json
   PYTHONPATH=src python scripts/export_twin_fixtures.py --upstream
   ```

   `--out <dir>` writes the fixtures somewhere other than `web/public/fixtures/`.

## Checks

```bash
npm run typecheck && npm run lint && npm run format:check && npm test && npm run e2e
```

The end-to-end tests build the app and serve it on port 4183 (`--strictPort`, so a clash fails loudly).
Install the browser once with `npx playwright install chromium`. Screenshots land in `test-results/`.
