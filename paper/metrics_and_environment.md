# MOSAIC+ — Verified Metrics and Environment Specs

Extracted on 2026-12-20 from repo files only. Every row names its source.
A value that the repo does not state is marked `[TODO: verify]`.

## 1. Environment

| Item | Value | Source |
|---|---|---|
| Python | 3.14.2 (MSC v.1944 64-bit, AMD64) | `python -c "import sys; print(sys.version)"` in `.venv` |
| `langchain-google-genai` | 4.6.0 | `requirements.txt` (pinned `==4.6.0`) |
| `google-genai` | 3.11.1 | `requirements.txt` (pinned `==3.11.1`) |
| Next.js | 16.5.3 | `frontend/package.json` (`"next": "16.5.3"`) |
| React | ^19.3.1 | `frontend/package.json` |
| Cloud reasoning model | `gemini-2.5-flash` (moving alias, not a pinned snapshot) | `config/settings.py` (`gemini_chat_model`), `eval/failure_analysis.md` item 10 |
| Cloud embedding model | `gemini-embedding-2-preview` | `config/settings.py` |
| Local reasoning model | `qwen3.5:4b` via Ollama | `config/settings.py` (`ollama_model`) |
| Local inference device | CPU only (`ollama_num_gpu = 0`); CUDA PTX JIT fails for `qwen3.5:4b` on the demo machine | `config/settings.py`, `agents/router.py` |
| Local model context | 8192 tokens, `num_predict = 400` | `config/settings.py` |
| Agent temperature | 0.1 | `eval/failure_analysis.md` item 10 |
| CPU (this machine) | Intel64 Family 6 Model 186 Stepping 2, 12 logical processors | `platform` / `os.cpu_count()` |
| RAM | 15.6 GiB total physical memory (about 16 GB installed) | `(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB` on 2026-12-22 |
| OS | Windows (64-bit `win32` target of the venv) | venv interpreter tag |
| Database | Supabase PostgreSQL + pgvector, 169-study corpus read on 2026-12-19 | `eval/failure_analysis.md` item 11, `docs/prediction_verification.md` |
| Cost basis | Gemini 2.5 Flash list price: $0.30 / 1M input tokens, $2.50 / 1M output tokens | `eval/benchmark_summary.md`, `agents/router.py` |
| Live deployment | Backend Render free web service, frontend Vercel | `README.md` |

## 2. Four-arm ablation (mean ± std)

Source: `eval/benchmark_summary.md`. 5 queries per arm. Reference date
2026-12-20. Max studies per agent: 2.

| Arm | Runs | Cloud calls | Local calls | Symbolic calls | Latency (s) | Input tokens | Output tokens | Est. USD | Signals |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 5 | 44.40 ± 4.03 | 0.00 ± 0.00 | 0.00 ± 0.00 | 98.32 ± 9.10 | 0 ± 0 | 0 ± 0 | 0.000000 ± 0.000000 | 4.20 ± 1.17 |
| mosaic | 5 | 6.80 ± 3.37 | 0.60 ± 1.20 | 0.00 ± 0.00 | 93.77 ± 148.01 | 24426 ± 11735 | 1247 ± 852 | 0.010400 ± 0.005748 | 1.40 ± 1.20 |
| symbolic_only | 15 | 0.00 ± 0.00 | 0.00 ± 0.00 | 3.00 ± 0.00 | 3.15 ± 0.07 | 0 ± 0 | 0 ± 0 | 0.000000 ± 0.000000 | 5.20 ± 0.98 |
| neuro_symbolic | 15 | 2.60 ± 1.96 | 0.00 ± 0.00 | 1.00 ± 0.89 | 9.49 ± 5.26 | 6950 ± 7824 | 514 ± 207 | 0.003400 ± 0.001744 | 2.00 ± 1.79 |

Notes (from the same file):
- baseline token and USD cells are 0 because those rows were recorded before
  token accounting existed. The refresh run timed out under the free tier.
- Symbolic tier timing: mean `db_rtt_ms` 2963.2, mean `rule_eval_ms` 0.5.
- A repeat count of 1 has no std.

## 3. Gold-set evaluation

Source: `eval/gold_eval_results.md`. Gold set: 50 studies, 30 positives.
LLM subset: 12 studies, 6 positives.

| Detector | Evaluated | TP | FP | FN | TN | Precision | Recall | F1 | Est. USD |
|---|---|---|---|---|---|---|---|---|---|
| symbolic_only | 50 | 29 | 0 | 1 | 20 | 1.00 | 0.97 | 0.98 | 0.000000 |
| symbolic_only | 12 | 5 | 0 | 1 | 6 | 1.00 | 0.83 | 0.91 | 0.000000 |
| neuro_symbolic | 50 | 29 | 0 | 1 | 20 | 1.00 | 0.97 | 0.98 | 0.000000 |
| llm (gemini-2.5-flash) | 12 | 6 | 0 | 0 | 6 | 1.00 | 1.00 | 1.00 | 0.030596 |

- The only false negative of the symbolic rule is NCT01150487 (COMPLETED
  2025-12-15, 369 days since completion). The rule fires only at 365 days
  past the deadline; the label follows FDAAA 801. This is a confidence-floor
  gap, left unchanged so the benchmark stays comparable.
- The LLM arm is measured (run 2026-12-22, Gemini 2.5 Flash via
  `gemini_key_1`): 6 TP, 0 FP, 0 FN, 6 TN, precision 1.00, recall 1.00,
  F1 1.00, 36 cloud calls, 75385 input / 3192 output tokens, 146.73 s,
  estimated 0.030596 USD. The 12 studies ran as three batches of four, because
  the agent stops after 10 tool iterations.
- A first attempt on 2026-12-20 hit HTTP 429 RESOURCE_EXHAUSTED on the free
  tier and produced no result; the 2026-12-22 run came after the quota reset.
- `neuro_symbolic` uses the same `missing_results_rule`, so its predictions
  match `symbolic_only` by construction, not by a second measurement.

## 4. Cross-jurisdiction prediction verification

Source: `docs/prediction_verification.md`. Run date 2026-12-20. 169 studies
read from the `studies` table.

| Jurisdiction | Status rule | Window | Flag when | Independent flags | Rule flags | TP | FP | FN | Result |
|---|---|---|---|---|---|---|---|---|---|
| US_FDAAA_801 | COMPLETED only, TERMINATED exempt | 365 days | `days_overdue >= 365` | 71 | 71 | 71 | 0 | 0 | PASS |
| IN_NDCTR_2019 | COMPLETED or TERMINATED | 180 days | `days_overdue >= 0` | 83 | 83 | 83 | 0 | 0 | PASS |

- Set match, `days_overdue` match, jurisdiction field and citation string all
  matched in both runs.
- US signals carry the citation `42 CFR 11.44`; India signals carry
  `NDCTR 2019`. `docs/prediction_verification.md` also names the longer form
  "NDCTR 2019, Rule 35 and Third Schedule (CDSCO); ICMR CTRI disclosure
  policy" in the README.
- India flags from the first day past the 180-day deadline. That is the
  intended NDCTR 2019 behaviour.

## 5. Failure analysis (zero-signal cases)

Source: `eval/failure_analysis.md`.

| Query | Sampled study | Cloud calls | Signals | Verdict |
|---|---|---|---|---|
| Q4 broken promises / outcome switching | NCT03340038 | 3 (mosaic), 5 (neuro_symbolic) | 0 | true negative: no amendments recorded, primary outcome "Length of Stay" unchanged |
| Q5 safety / adverse events | NCT05517538 | 5 (mosaic), 5 (neuro_symbolic) | 0 | true negative, weak: no indexed paper to compare, so "no evidence available" |

- Q4 and Q5 do not route to a symbolic-tier agent, so the zero comes from the
  LLM agents, not from the symbolic layer.
- `symbolic_only` reports 4 signals on each query because it always runs all
  three rules. Those signals are missing-results and timeline findings, not
  broken-promise or safety findings.

## 6. Numbers the repo does not contain

These items must be filled or removed before submission:

- Gold-set F1 for `baseline` and `mosaic`: `[TODO: verify]` (not measured).
- Venue name, author affiliation, city, e-mail addresses and acknowledgment
  names: `[TODO: verify]` (they are not derivable from the repo).
- Statistical significance of the arm differences: `[TODO: verify]` (small
  samples, unequal repeats).
