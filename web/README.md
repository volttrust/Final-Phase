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

From the repository root, after regenerating the datasets (see `docs/superpowers/plans/2026-11-26-digital-twin-ui.md`, Task 1):

```bash
PYTHONPATH=src python scripts/export_twin_fixtures.py             # neighborhoods and attack runs
PYTHONPATH=src python scripts/export_twin_fixtures.py --upstream  # also the shared supply step
```

## Checks

```bash
npm run typecheck && npm run lint && npm test && npm run e2e
```

The end-to-end tests build the app and serve it on port 4183 (`--strictPort`, so a clash fails loudly).
Install the browser once with `npx playwright install chromium`. Screenshots land in `test-results/`.
