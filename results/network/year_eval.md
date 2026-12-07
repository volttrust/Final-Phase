# Full year, test months (Aug to Dec), three neighborhoods

Rebuild: `PYTHONPATH=src python scripts/network_year_eval.py`.

| node | head | recall | verdict_accuracy | false_alerts_per_feeder_per_day | upstream_recall | upstream_verdict_accuracy | local_physical_recall | local_physical_verdict_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| n1 | concentrator | 0.954 | 0.981 | 0.12 | 1.0 | 1.0 | 1.0 | 0.909 |
| n1 | none | 0.872 | 0.947 | 0.15 | 0.846 | 1.0 | 0.818 | 1.0 |
| n1 | network | 0.872 | 0.947 | 0.12 | 0.846 | 1.0 | 0.909 | 1.0 |
| n2 | concentrator | 0.924 | 0.969 | 0.12 | 1.0 | 1.0 | 1.0 | 0.857 |
| n2 | none | 0.895 | 0.926 | 0.36 | 0.846 | 1.0 | 1.0 | 0.857 |
| n2 | network | 0.895 | 0.904 | 0.25 | 0.846 | 1.0 | 1.0 | 0.857 |
| n3 | concentrator | 0.962 | 0.941 | 0.08 | 1.0 | 1.0 | 1.0 | 0.889 |
| n3 | none | 0.924 | 0.928 | 0.15 | 0.846 | 1.0 | 0.889 | 1.0 |
| n3 | network | 0.914 | 0.906 | 0.14 | 0.846 | 1.0 | 0.889 | 0.875 |

## Success criteria 2 and 3

- n1: false alerts per feeder per day, network minus none = -0.03 (PASS, limit +0.05)
- n1: upstream_verdict_accuracy: network 1.0 vs none 1.0 (PASS)
- n1: local_physical_verdict_accuracy: network 1.0 vs none 1.0 (PASS)
- n2: false alerts per feeder per day, network minus none = -0.11 (PASS, limit +0.05)
- n2: upstream_verdict_accuracy: network 1.0 vs none 1.0 (PASS)
- n2: local_physical_verdict_accuracy: network 0.857 vs none 0.857 (PASS)
- n3: false alerts per feeder per day, network minus none = -0.01 (PASS, limit +0.05)
- n3: upstream_verdict_accuracy: network 1.0 vs none 1.0 (PASS)
- n3: local_physical_verdict_accuracy: network 0.875 vs none 1.0 (FAIL)

Overall verdict accuracy (all detected events) drops with the network witness, none to network, on n2 (0.926 to 0.904) and n3 (0.928 to 0.906).
