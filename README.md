# TrialGuard: A Neuro-Symbolic Multi-Agent System for Cross-Jurisdiction Clinical Trial Compliance

> A neuro-symbolic multi-agent system that finds research integrity signals
> in clinical trials. Six specialist agents run in parallel, three of them on
> deterministic rules with 0 LLM calls.

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Vercel-black.svg)](https://clinical-trial-intelligence-fronten.vercel.app)
[![API Docs](https://img.shields.io/badge/API%20Docs-Swagger%20UI-green.svg)](https://clinical-trial-intelligence.onrender.com/docs)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-green.svg)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-16-black.svg)](https://nextjs.org)
[![Supabase](https://img.shields.io/badge/Supabase-PostgreSQL-3ECF8E.svg)](https://supabase.com)
[![Render](https://img.shields.io/badge/Backend-Render-46E3B7.svg)](https://render.com)
[![Vercel](https://img.shields.io/badge/Frontend-Vercel-black.svg)](https://vercel.com)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Live Demo

| Service | URL |
|---|---|
| Frontend Dashboard (Vercel) | <https://clinical-trial-intelligence-fronten.vercel.app> |
| Backend API (Render) | <https://clinical-trial-intelligence.onrender.com> |
| Interactive API Docs (Swagger UI) | <https://clinical-trial-intelligence.onrender.com/docs> |
| Health Check | <https://clinical-trial-intelligence.onrender.com/api/v1/health> |

> **Cold start note:** The Render free-tier backend sleeps after 15 minutes of
> inactivity. The first request after a sleep may take about 30–50 seconds to
> wake the backend. Open the Health Check link first, then use the dashboard.

---

## Project Description

A substantial share of completed clinical trials fail to report summary
results within statutory deadlines. Outcome
switching, silent delays and safety gaps stay buried across hundreds of
thousands of registry records. TrialGuard reads those records at once and
surfaces the studies that break reporting law.

The system has three layers:

- **Neural tier** — three specialist agents and the supervisor brief use
  Gemini judgement.
- **Symbolic tier** — three specialist agents run exact arithmetic and SQL
  lookups in `agents/symbolic_rules.py` with **0 LLM calls**.
- **Human-in-the-loop gate** — low-confidence signals go to a review queue.
  A reviewer's decision is written to procedural memory, so the agents reason
  differently in future runs.

---

## Cloud Deployment Stack

The whole stack runs at ₹0 using free tiers.

| Layer | Service | What it runs |
|---|---|---|
| Frontend | Vercel (Hobby Free), Next.js 16, root directory `frontend/` | Dashboard and Audit Console |
| Backend | Render (Free Web Service) | FastAPI + LangGraph API, binds `${PORT:-8000}` |
| Database | Supabase (Free Tier), PostgreSQL + pgvector | Studies, signals, review queue, memory |
| Keep-alive | GitHub Actions | Pings Supabase every 3 days so the free project does not pause |
| Cloud reasoning | Gemini 3.5 Flash Lite (`gemini-3.5-flash-lite`, Free Tier) | Selective cloud reasoning + 0-LLM symbolic tier. Set in Render as `GEMINI_CHAT_MODEL` |

| Link | URL |
|---|---|
| Live Demo | <https://clinical-trial-intelligence-fronten.vercel.app> |
| API Docs | <https://clinical-trial-intelligence.onrender.com/docs> |
| Repository | [TrialGuard](.) |

The backend image is the root `Dockerfile`: `python:3.11-slim`, non-root user
`user` (UID 1000), entrypoint `api.main:app`. The container binds Render's
`PORT` with `${PORT:-8000}`, so it also runs locally on port 8000. The build
reads no secrets; set them in the Render environment variables or in Vercel.

---

## Dual-Jurisdiction Compliance

The Audit Console can run any analysis under one of two regulatory frameworks.

| Framework | Reporting window | TERMINATED studies | Citation |
|---|---|---|---|
| `US_FDAAA_801` | 365 days after primary completion | Exempt | 42 CFR 11.44 (FDAAA 801) |
| `IN_NDCTR_2019` | 180 days after primary completion | Included | NDCTR 2019, Rule 35 and Third Schedule (CDSCO / ICMR-CTRI) |

India flags a study from the first day past its 180-day deadline
(`days_overdue >= 0`), which is the intended NDCTR 2019 behaviour. The US rule
flags a study only when it is at least 365 days past the deadline.

---

## 1-Click Audit Dossier Export

The Audit Console exports a finished run in two formats:

- **PDF** — a print-ready dossier with the jurisdiction, citation, signals,
  evidence and the supervisor brief. It opens in a new window and uses the
  browser print dialog.
- **JSON** — the structured run: task, jurisdiction, statutory framework,
  routing metrics, every signal with evidence, and the brief.

---

## Verified Metrics

The conformance table below measures **rule-to-specification agreement**, not
independent clinical detection accuracy. Every check compares the symbolic rule
with structured registry date and status fields.

| Metric | Value | What it measures | Source |
|---|---|---|---|
| Symbolic-tier F1 | **0.983** | rule agreement with labels built from the same three fields | `eval/gold_labels.csv` via `eval/gold_eval.py` |
| US_FDAAA_801 flags | **71 / 71**, 0 FP, 0 FN | rule-to-spec conformance | `eval/verify_predictions.py` |
| IN_NDCTR_2019 flags | **83 / 83**, 0 FP, 0 FN | rule-to-spec conformance | `eval/verify_predictions.py` |

`eval/verify_predictions.py` reads the raw `studies` table with its own
Supabase connection, recomputes the expected flags from the fields only, and
asserts an exact match with the live symbolic rule on the flagged NCT ID set,
`days_overdue`, the jurisdiction field and the citation string.

**LLM arm not measured.** The F1 of 0.983 applies to the **symbolic tier** only.
The LLM-only arm in `eval/gold_eval_results.md` produced no usable measurement:
Gemini returned `HTTP 429` on the free-tier quota, so the arm is reported as
not measured, not as a score.

### Independent gold set

`eval/gold_labels.csv` labels come from the same fields the rule reads, so its
F1 measures rule agreement. `eval/adjudicated_gold.py` builds a second set with
labels from a field the rule never reads: `resultsFirstPostDate`, the date the
live ClinicalTrials.gov record first published summary results. A study that
posted results late is compliant to the rule and late to this label, so the two
definitions can disagree.

| Set | n | Precision | Recall | F1 |
|---|---|---|---|---|
| Conformance (`eval/gold_labels.csv`) | 50 | 1.000 | 0.967 | 0.983 |
| Independent (`eval/adjudicated_labels.csv`) | 47 scored | 1.000 | 0.917 | 0.957 |

Result file: [eval/adjudicated_eval_results.md](eval/adjudicated_eval_results.md).
The independent set has 2 false negatives and 0 false positives. `NCT02774616`
posted results 480 days after completion and the rule cannot see that.
`NCT06829433` is 367 days late and falls under the rule's confidence floor,
which starts at `days_overdue >= 365` (about two years after completion).

A reviewer can set `manual_override` on any row to replace the evidence label.
**0 rows are hand adjudicated today**, so 0.957 is an evidence-based score, not
a clinician's review.

**India rule on a US corpus.** `IN_NDCTR_2019` is evaluated as a
**cross-jurisdiction counterfactual replay** over the ingested US
ClinicalTrials.gov (`NCT`) corpus. The system has 0 CTRI records today, and
direct CTRI ingestion is future work. The 83 India flags are the same US
studies judged under the India rule, not Indian trials.

Full report: [docs/prediction_verification.md](docs/prediction_verification.md).

### Live End-to-End Verification

All 6 dashboard routes — overview, audit (US FDAAA 801 and India NDCTR 2019),
signals, review, sponsors and memory — were exercised end-to-end in a browser
at 1440x900. The repository keeps no automated browser test. The run showed
**0 console errors, 0 CORS errors and 0 failed requests**. The 1-click JSON download (`trialguard-dossier-*.json`) and the
print-ready PDF dossier export were also verified live.

Fresh proof from that run is kept in [`docs/proof/`](docs/proof/): full-page
screenshots of every route, a screen recording, and the health and capture
reports (`live_health.json`, `capture_report.json`). All 7 routes returned
HTTP 200 with 0 console errors and 0 failed requests.

### India Audit Console — live run

![India NDCTR 2019 audit run](docs/screenshots/audit_india.png)

The run above used the India framework, `max_studies=2`, and returned a
NDCTR 2019 badge, 2 symbolic calls and 4 signals. The JSON download and the
PDF dossier both worked with no console errors.

### Neuro-symbolic cost

| Mode | Agents on Gemini | Agents on rules | LLM calls per run |
|---|---|---|---|
| All-cloud baseline | 6 + supervisor | 0 | highest |
| Selective hybrid | 5 + supervisor | 1 (local tier) | medium |
| Neuro-symbolic TrialGuard | 3 + supervisor | 3 | lowest |

The dashboard shows an **Estimated Cloud Calls Saved** figure. It is a
heuristic estimate, not a measured count: `7 x` the number of skipped agents
(`ESTIMATED_CLOUD_CALLS_PER_AGENT` in `agents/router.py`), plus the local calls
that avoided cloud calls.

Reproduce the ablation with:

```bash
..\.venv\Scripts\python.exe -u eval/benchmark.py --max-studies 2 --modes baseline,mosaic,neuro_symbolic
```

---

## Quick Start (Local)

Run these in two terminals from `TrialGuard`.

**1. Set up Python**

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**2. Fill in `.env`**

```bash
cp .env.example .env
```

Required keys: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`,
and one Gemini key (`GEMINI_API_KEYS`, `GEMINI_API_KEY` or `GOOGLE_API_KEY`).

Optional keys:

- `GEMINI_API_KEYS` — comma-separated key pool. The router rotates over it.
- `GROQ_API_KEY` / `GROQ_MODEL` — failover when every Gemini key returns 429.
- `TRIALGUARD_API_TOKEN` — Bearer token for the two write endpoints.

**3. Start the API**

```bash
..\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Swagger UI: <http://127.0.0.1:8000/docs>

**4. Start the dashboard**

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:3000/dashboard/audit>.

`frontend/.env.local` sets the backend URL:

```env
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

The client also accepts the older name `NEXT_PUBLIC_API_BASE_URL`. Trailing
slashes are stripped, so either form works.

---

## Deployment

### Backend — Render (Free Web Service)

1. Create a **Web Service** on Render and connect the GitHub repository.
2. Choose **Docker** as the runtime. Render reads the root `Dockerfile`
   and injects `PORT`; the container binds `${PORT:-8000}`.
3. Add these values as **Environment Variables**:
   `GEMINI_API_KEYS`, `GROQ_API_KEY`, `GROQ_MODEL`, `TRIALGUARD_API_TOKEN`,
   `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`.
   `GEMINI_API_KEYS` is a comma-separated pool. If it is unset the app
   accepts `GEMINI_API_KEY` or `GOOGLE_API_KEY` as a single key.
4. Set `CORS_ORIGINS` to the exact deployed origin, or a comma-separated
   list of exact origins, for example:
   `CORS_ORIGINS=http://localhost:3000,https://clinical-trial-intelligence-fronten.vercel.app`
   Only exact origins are accepted. Wildcards such as `https://*.vercel.app`
   or `*` are not supported.

`.dockerignore` keeps `.venv`, `frontend/`, `.git`, `docs/`, `__pycache__`
and `.env` out of the image.

Local image check:

```bash
docker build -t trialguard-api .
docker run --rm -p 8000:8000 --env-file .env trialguard-api
```

### Frontend — Vercel

1. Import the repository and set the root directory to `frontend`.
2. Add the environment variable
   `NEXT_PUBLIC_API_URL=https://clinical-trial-intelligence.onrender.com`.
3. If the backend sets `TRIALGUARD_API_TOKEN`, also set
   `NEXT_PUBLIC_TRIALGUARD_API_TOKEN` to the same value. The dashboard then
   sends it as a Bearer token.
4. Deploy. No other config is needed.

### Database — Supabase

Create a free project, run `deployment/schema.sql` in the SQL
editor, and copy the connection details into `DB_*`. The keep-alive workflow
in `.github/workflows/supabase-keepalive.yml` pings the project every 3 days
and supports manual runs. Add the repository secrets `SUPABASE_URL` and
`SUPABASE_KEY`.

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/analyze` | Run a full analysis |
| `GET` | `/api/v1/signals` | List signals |
| `GET` | `/api/v1/signals/{id}` | Get one signal |
| `GET` | `/api/v1/review/queue` | Pending review items |
| `PATCH` | `/api/v1/review/{id}` | Approve, reject or edit a signal |
| `GET` | `/api/v1/memory/episodes` | Search past runs |
| `GET` | `/api/v1/memory/procedures/{agent}` | Agent reasoning rules |
| `GET` | `/api/v1/sponsors` | Sponsor profiles |
| `GET` | `/api/v1/sponsors/{name}` | One sponsor profile |
| `GET` | `/api/v1/health` | Health check |

Example:

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TRIALGUARD_API_TOKEN" \
  -d '{"task": "Find completed trials with missing results", "max_studies": 2, "jurisdiction": "IN_NDCTR_2019"}' \
  | python -m json.tool
```

---

## Project Structure

```text
TrialGuard/
├── Dockerfile              # Render image, binds ${PORT:-8000}
├── .dockerignore
├── api/                    # FastAPI app, routers and CORS setup
├── agents/                 # Six specialist agents + symbolic rules
├── graph/                  # LangGraph pipeline, state and HITL gate
├── memory/                 # Episodic, procedural and semantic stores
├── processing/             # Chunking, embeddings, vector store
├── ingestion/              # ClinicalTrials.gov and PubMed clients
├── config/                 # Settings and logging
├── eval/                   # Benchmarks, gold set, prediction check
├── docs/                   # Verification report and screenshots
├── frontend/               # Next.js dashboard (deployed on Vercel)
└── .github/workflows/      # Supabase keep-alive
```

---

## Tests

```bash
..\.venv\Scripts\python.exe -m pytest tests
..\.venv\Scripts\python.exe eval/verify_predictions.py
```

---

## Acknowledgments & Baseline

The backend started from [`SetuAI/Clinical-trial-Intelligence-GCP`](https://github.com/SetuAI/Clinical-trial-Intelligence-GCP),
an MIT-licensed multi-agent scaffold. The dashboard shell started from
[`arhamkhnz/next-shadcn-admin-dashboard`](https://github.com/arhamkhnz/next-shadcn-admin-dashboard),
an MIT-licensed Next.js admin template. Both upstream repositories are cited
here openly.

The root [`LICENSE`](LICENSE) covers the original TrialGuard code in this
repository. It does not replace the upstream notices. The dashboard shell in
`frontend/` keeps the template license in `frontend/LICENSE` (Copyright (c)
2024 Mohammed Arham Khan), unchanged, as the MIT license requires.

Our original contributions:

- `agents/router.py` — cost-aware routing, Gemini key rotation and Groq failover.
- `agents/symbolic_rules.py` — the deterministic compliance layer.
- US FDAAA 801 and India NDCTR 2019 dual-jurisdiction rule profiles.
- `eval/` — the 4-arm benchmark, the 50-study gold set and the 169-study
  independent verification.
- The 6-route clinical dashboard, the dual-jurisdiction toggle and the
  PDF/JSON audit dossier export.

---

## License

TrialGuard is released under the MIT License. See the root [LICENSE](LICENSE)
file for the full text (Copyright (c) 2026 Yarabarla Manidweep).

The `frontend/` dashboard shell started from an MIT-licensed template. That part
keeps its own notice in [`frontend/LICENSE`](frontend/LICENSE) (Copyright (c)
2024 Mohammed Arham Khan). Both licenses are MIT, so the two notices do not
conflict. Keep `frontend/LICENSE` in place when you reuse this code.
