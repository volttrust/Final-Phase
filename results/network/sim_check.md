# Network simulation check

Rebuild: `PYTHONPATH=src python scripts/network_sim_check.py` after generating `data_net/`.

- Upstream events identical in all three neighborhoods: **True** (27 events)
- Local events shared between n1 and the others (should be 0): **0**
- Correlation of the 15-minute median per-unit voltage (true values):

| index | n1 | n2 | n3 |
| --- | --- | --- | --- |
| n1 | 1.0 | 0.979 | 0.973 |
| n2 | 0.979 | 1.0 | 0.966 |
| n3 | 0.973 | 0.966 | 1.0 |

- Median yearly kWh, homes without solar, n1-n3 true readings: {'n1': 1477, 'n2': 1437, 'n3': 1259} (Phase 1 seed 42, reported readings: 1478)
