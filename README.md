# MOSAIC+ — Multi-Agent Clinical Trial Intelligence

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

About 30% of completed clinical trials never publish their results. Outcome
switching, silent delays and safety gaps stay buried across hundreds of
thousands of registry records. MOSAIC+ reads those records at once and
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
| Backend | Render (Free Web Service) | FastAPI + LangGraph API on port 7860 |
| Database | Supabase (Free Tier), PostgreSQL + pgvector | Studies, signals, review queue, memory |
| Keep-alive | GitHub Actions | Pings Supabase every 3 days so the free project does not pause |
| Cloud reasoning | Gemini 2.5 Flash (Free Tier) | Selective cloud reasoning + 0-LLM symbolic tier |

| Link | URL |
|---|---|
| Live Demo | <https://clinical-trial-intelligence-fronten.vercel.app> |
| API Docs | <https://clinical-trial-intelligence.onrender.com/docs> |
| Repository | [Clinical-trial-Intelligence-GCP](.) |

The backend image is the root `Dockerfile`: `python:3.11-slim`, non-root user
`user` (UID 1000), port 7860, entrypoint `api.main:app`. The build reads no
secrets; set them in the Render environment variables or in Vercel.

---

## Dual-Jurisdiction Compliance

The Audit Console can run any analysis under one of two regulatory frameworks.

| Framework | Reporting window | TERMINATED studies | Citation |
|---|---|---|---|
| `US_FDAAA_801` | 365 days after primary completion | Exempt | 42 CFR 11.44 (FDAAA 801) |
| `IN_NDCTR_2019` | 180 days after primary completion | Included | NDCTR 2019, Rule 35 and Third Schedule (CDSCO / ICMR-CTRI) |

India flags a study from the first day past its 180-day deadline
(`days_overdue >= 0`), which is the intended NDCTR 2019 behaviour. The US rule
flags a study only when it is more than 365 days past the deadline.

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

| Metric | Value | Source |
|---|---|---|
| Gold-set F1 | **0.983** | `eval/gold_eval.py` on the labelled set |
| US_FDAAA_801 recall | **71 / 71**, 0 FP, 0 FN | independent recomputation |
| IN_NDCTR_2019 recall | **83 / 83**, 0 FP, 0 FN | independent recomputation |

`eval/verify_predictions.py` reads the raw `studies` table with its own
Supabase connection, recomputes the expected flags from the fields only, and
asserts an exact match with the live symbolic rule on the flagged NCT ID set,
`days_overdue`, the jurisdiction field and the citation string.

Full report: [docs/prediction_verification.md](docs/prediction_verification.md).

### Live End-to-End Verification

All 6 dashboard routes — overview, audit (US FDAAA 801 and India NDCTR 2019),
signals, review, sponsors and memory — were verified live with Playwright at
1440x900. The run showed **0 console errors, 0 CORS errors and 0 failed
requests**. The 1-click JSON download (`mosaic-dossier-*.json`) and the
print-ready PDF dossier export were also verified live.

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
| Neuro-symbolic MOSAIC+ | 3 + supervisor | 3 | lowest |

Reproduce the ablation with:

```bash
..\.venv\Scripts\python.exe -u eval/benchmark.py --max-studies 2 --modes baseline,mosaic,neuro_symbolic
```

---

## Quick Start (Local)

Run these in two terminals from `Clinical-trial-Intelligence-GCP`.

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

Required keys: `GOOGLE_API_KEY`, `GCP_PROJECT_ID`, `GCS_BUCKET_NAME`,
`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`.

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
   and detects port 7860.
3. Add these values as **Environment Variables**:
   `GOOGLE_API_KEY`, `GCP_PROJECT_ID`, `GCS_BUCKET_NAME`, `DB_HOST`,
   `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`.
4. Set `CORS_ORIGINS` to the Vercel URL, for example
   `https://clinical-trial-intelligence-fronten.vercel.app`. Wildcards such
   as `https://*.vercel.app` are supported, and `*` allows every origin.

`.dockerignore` keeps `.venv`, `frontend/`, `.git`, `docs/`, `__pycache__`
and `.env` out of the image.

Local image check:

```bash
docker build -t mosaic-api .
docker run --rm -p 7860:7860 --env-file .env mosaic-api
```

### Frontend — Vercel

1. Import the repository and set the root directory to `frontend`.
2. Add the environment variable
   `NEXT_PUBLIC_API_URL=https://clinical-trial-intelligence.onrender.com`.
3. Deploy. No other config is needed.

### Database — Supabase

Create a free project, run `deployment/gcp/cloudsql_init.sql` in the SQL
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
  -d '{"task": "Find completed trials with missing results", "max_studies": 2, "jurisdiction": "IN_NDCTR_2019"}' \
  | python -m json.tool
```

---

## Project Structure

```text
Clinical-trial-Intelligence-GCP/
├── Dockerfile              # Render image, port 7860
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

## License

MIT — see [LICENSE](LICENSE).
