# MOSAIC+ Benchmark Summary

Reference date: 2026-12-20  
Max studies per agent: 2  
Queries per arm: 5  
Cost basis: Gemini 2.5 Flash list price, $0.30 / 1M input tokens and $2.50 / 1M output tokens.  
Token counts are reported by the LangChain response metadata.

`mean ± std` over the runs shown. A repeat count of 1 has no std.

## Four-arm summary

| Arm | Runs | Cloud calls | Local calls | Symbolic calls | Latency (s) | Input tokens | Output tokens | Est. USD | Signals |
|---|---|---|---|---|---|---|---|---|---|
| **baseline** | 5 | 44.40 ± 4.03 | 0.00 ± 0.00 | 0.00 ± 0.00 | 98.32 ± 9.10 | 0 ± 0 | 0 ± 0 | 0.000000 ± 0.000000 | 4.20 ± 1.17 |
| **mosaic** | 5 | 6.80 ± 3.37 | 0.60 ± 1.20 | 0.00 ± 0.00 | 93.77 ± 148.01 | 24426 ± 11735 | 1247 ± 852 | 0.010400 ± 0.005748 | 1.40 ± 1.20 |
| **symbolic_only** | 15 | 0.00 ± 0.00 | 0.00 ± 0.00 | 3.00 ± 0.00 | 3.15 ± 0.07 | 0 ± 0 | 0 ± 0 | 0.000000 ± 0.000000 | 5.20 ± 0.98 |
| **neuro_symbolic** | 15 | 2.60 ± 1.96 | 0.00 ± 0.00 | 1.00 ± 0.89 | 9.49 ± 5.26 | 6950 ± 7824 | 514 ± 207 | 0.003400 ± 0.001744 | 2.00 ± 1.79 |

## Per-query means

| Query | Arm | Cloud | Symbolic | Latency (s) | In tokens | Out tokens | USD | Signals | Repeats |
|---|---|---|---|---|---|---|---|---|---|
| Find completed clinical trials with missing results tha | baseline | 39.0 | 0.0 | 89.12 | 0 | 0 | 0.000000 | 6.0 | — |
| Detect timeline delays in completed trials where the co | baseline | 42.0 | 0.0 | 92.63 | 0 | 0 | 0.000000 | 5.0 | — |
| Evaluate sponsor track record and credibility for spons | baseline | 51.0 | 0.0 | 99.80 | 0 | 0 | 0.000000 | 4.0 | — |
| Check for broken promises and outcome switching in comp | baseline | 46.0 | 0.0 | 115.16 | 0 | 0 | 0.000000 | 3.0 | — |
| Check safety signals and adverse events reporting in co | baseline | 44.0 | 0.0 | 94.91 | 0 | 0 | 0.000000 | 3.0 | — |
| Check for broken promises and outcome switching in comp | symbolic_only | 0.0 | 3.0 | 3.19 | 0 | 0 | 0.000000 | 4.0 | 3 |
| Check safety signals and adverse events reporting in co | symbolic_only | 0.0 | 3.0 | 3.17 | 0 | 0 | 0.000000 | 4.0 | 3 |
| Detect timeline delays in completed trials where the co | symbolic_only | 0.0 | 3.0 | 3.25 | 0 | 0 | 0.000000 | 6.0 | 3 |
| Evaluate sponsor track record and credibility for spons | symbolic_only | 0.0 | 3.0 | 3.04 | 0 | 0 | 0.000000 | 6.0 | 3 |
| Find completed clinical trials with missing results tha | symbolic_only | 0.0 | 3.0 | 3.11 | 0 | 0 | 0.000000 | 6.0 | 3 |
| Check for broken promises and outcome switching in comp | neuro_symbolic | 5.0 | 0.0 | 15.32 | 15402 | 273 | 0.005000 | 0.0 | 3 |
| Check safety signals and adverse events reporting in co | neuro_symbolic | 5.0 | 0.0 | 16.44 | 17586 | 304 | 0.006000 | 0.0 | 3 |
| Detect timeline delays in completed trials where the co | neuro_symbolic | 1.0 | 1.0 | 4.25 | 454 | 609 | 0.002000 | 2.0 | 3 |
| Evaluate sponsor track record and credibility for spons | neuro_symbolic | 1.0 | 2.0 | 6.12 | 634 | 834 | 0.002000 | 4.0 | 3 |
| Find completed clinical trials with missing results tha | neuro_symbolic | 1.0 | 2.0 | 5.33 | 674 | 549 | 0.002000 | 4.0 | 3 |
| Check for broken promises and outcome switching in comp | mosaic | 3.0 | 0.0 | 13.28 | 9181 | 266 | 0.003000 | 0.0 | 1 |
| Check safety signals and adverse events reporting in co | mosaic | 5.0 | 0.0 | 15.59 | 17552 | 305 | 0.006000 | 0.0 | 1 |
| Detect timeline delays in completed trials where the co | mosaic | 6.0 | 0.0 | 22.50 | 19338 | 1291 | 0.009000 | 2.0 | 1 |
| Evaluate sponsor track record and credibility for spons | mosaic | 7.0 | 0.0 | 389.61 | 35489 | 2240 | 0.016000 | 2.0 | 1 |
| Find completed clinical trials with missing results tha | mosaic | 13.0 | 0.0 | 27.86 | 40569 | 2135 | 0.018000 | 3.0 | 1 |

## Symbolic tier timing

`db_rtt_ms` is the time inside the Supabase round-trip; `rule_eval_ms` is the pure Python rule logic. Only the symbolic-only arm measures these directly.

- Mean db_rtt_ms: 2963.2
- Mean rule_eval_ms: 0.5

Note: rows for baseline come from the earlier single-run session. Their cloud calls, latency and signal counts are real measurements, but they were recorded before token accounting existed, so their token and USD cells read 0. A refresh run timed out under the free tier.

