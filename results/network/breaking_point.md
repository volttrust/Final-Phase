# Breaking point: coordinated false voltage on one phase of n1

Each cell: most frequent outcome over 5 clean test-month moments, 6-hour attack.
Moment rule: first 5 of 20 clean candidates where every meter of the largest phase group (union over the three heads) has finite voltage on at least 95% of the attack intervals.
Rebuild: `PYTHONPATH=src python scripts/breaking_point.py`.

## Head: concentrator

| offset_v | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5.0 | caught, misnamed (5/5) | caught, misnamed (3/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) |
| 11.0 | caught, misnamed (5/5) | caught, misnamed (3/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) |
| 20.0 | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (5/5) |

## Head: none

| offset_v | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5.0 | caught, misnamed (5/5) | caught, misnamed (3/5) | caught, falsified (3/5) | honest blamed (5/5) | honest blamed (5/5) | honest blamed (5/5) | honest blamed (5/5) | invisible (5/5) |
| 11.0 | caught, misnamed (5/5) | caught, misnamed (3/5) | caught, falsified (3/5) | honest blamed (5/5) | honest blamed (5/5) | honest blamed (5/5) | honest blamed (5/5) | invisible (5/5) |
| 20.0 | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (3/5) | honest blamed (5/5) | honest blamed (5/5) | honest blamed (5/5) | honest blamed (5/5) | invisible (3/5) |

## Head: network

| offset_v | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5.0 | caught, misnamed (5/5) | caught, misnamed (3/5) | caught, falsified (3/5) | honest blamed (3/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) |
| 11.0 | caught, misnamed (5/5) | caught, misnamed (3/5) | caught, falsified (4/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) | caught, falsified (5/5) |
| 20.0 | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (4/5) | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (5/5) | caught, misnamed (5/5) |

## Runs per outcome

| head | caught, falsified | caught, misnamed | honest blamed | invisible |
| --- | --- | --- | --- | --- |
| concentrator | 64 | 56 | 0 | 0 |
| network | 58 | 55 | 7 | 0 |
| none | 10 | 31 | 66 | 13 |
