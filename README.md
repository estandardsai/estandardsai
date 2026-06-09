# eStandards

AI-powered standards assistant for UL, NFPA, and ANSI design requirements. Includes a marketing homepage and an engineering design guide tool backed by a citation-only RAG pipeline (GPT-4o-mini + text-embedding-3-small).

## Overview

eStandards answers engineering questions using **only PDFs in the `standards/` folder**. Responses are synthesized into actionable design guidance with verified source citations — not raw SHALL dumps.

## Project structure

```
estandards/
├── index.html           # Marketing homepage
├── app/                 # Tool UI (3 output modes)
├── backend/             # FastAPI + RAG pipeline
├── standards/           # Place licensed PDFs here (not committed)
├── data/                # Chroma index + SQLite (gitignored)
├── render.yaml          # Render deployment blueprint
├── .env.example
└── README.md
```

## Quick start (local)

### 1. Prerequisites

- Python 3.11+
- OpenAI API key

### 2. Install

```bash
cd backend
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Configure

From the project root:

```bash
copy .env.example .env   # Windows
# cp .env.example .env   # macOS/Linux
```

Edit `.env` and set at minimum:

```
OPENAI_API_KEY=sk-...
ADMIN_REINDEX_KEY=your-secret
DEFAULT_INVITE_CODE=estandards-beta
```

### 4. Add PDFs

Copy your licensed standard PDFs into `standards/`:

```
standards/
├── UL9540.pdf
├── NFPA855.pdf
└── ...
```

### 5. Index PDFs

Start the server (step 6), then reindex:

```bash
curl -X POST http://localhost:8000/api/admin/reindex -H "X-Admin-Key: your-secret"
```

Or use any HTTP client with header `X-Admin-Key` matching `ADMIN_REINDEX_KEY`.

### 6. Run

```bash
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

- Homepage: http://localhost:8000/
- Tool app: http://localhost:8000/app
- Health: http://localhost:8000/api/health

### 7. Sign in

Default invite code: `estandards-beta` (change via `DEFAULT_INVITE_CODE` in `.env`).

Free tier: **10 messages/month** per user (`MONTHLY_MESSAGE_LIMIT`).

## Output modes

For a question like *"Design a BESS — what UL, NFPA requirements apply?"* the app returns three view modes:

1. **Design Engineer** (default) — actionable bullets grouped by engineering category (Applicability, Design Inputs, Equipment, Layout, Electrical, Fire Protection, etc.), plus design deliverables
2. **Compliance** — Requirement / Source / Section table for review workflows
3. **Traceability** — exact code text with requirement IDs for audits

Click any verified citation to open the source drawer with PDF page text.

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Index status |
| POST | `/api/auth/login` | `{ email, invite_code }` → session |
| GET | `/api/auth/status` | Messages remaining (header: `X-Session-Id`) |
| POST | `/api/query` | Ask a question (header: `X-Session-Id`, body: `{ question, output_mode }`) |
| GET | `/api/source/requirement/{id}` | PDF source by requirement ID |
| GET | `/api/source/citation?citation=` | Fuzzy citation lookup |
| POST | `/api/admin/reindex` | Rebuild index (header: `X-Admin-Key`) |
| GET | `/app` | Tool UI |

`output_mode` values: `design_engineer`, `compliance`, `traceability`

## Anti-hallucination design

1. Retrieve requirements from Chroma (only indexed PDF text)
2. GPT-4o-mini aggregates requirements into engineer-friendly guidance
3. Citations are derived from verified `requirement_id`s server-side — not LLM-invented section numbers
4. Source drawer shows **verbatim PDF text**, not LLM paraphrase
5. Missing referenced standards are flagged when not in the corpus

## Deploy on Render

The repo includes a [render.yaml](render.yaml) blueprint for a single web service with a **2 GB persistent disk** at `/var/data`.

### 1. Push to GitHub

```bash
git init
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/YOUR_USER/estandards.git
git push -u origin main
```

Use a **private repo** — this is a beta with invite-code auth, not full user accounts.

### 2. Create Render service

1. Go to [render.com](https://render.com) → **New** → **Blueprint**
2. Connect your GitHub repo — Render reads `render.yaml` automatically
3. Set **sync: false** env vars in the Render dashboard:
   - `OPENAI_API_KEY` — your OpenAI key
   - `CORS_ORIGINS` — your Render URL, e.g. `https://estandards.onrender.com`
4. Note the auto-generated `ADMIN_REINDEX_KEY` (or set your own)

**Starter plan recommended** — needed for persistent disk and longer request timeouts during reindex.

### 3. Upload PDFs

PDFs are not in git. After the first deploy:

1. Open **Render Shell** for your service
2. Create the standards folder and upload PDFs:

```bash
mkdir -p /var/data/standards
# Upload via Render Shell file upload, or scp from your machine
ls /var/data/standards
```

### 4. Reindex

From Render Shell or your local machine (replace URL and key):

```bash
curl -X POST https://YOUR-SERVICE.onrender.com/api/admin/reindex \
  -H "X-Admin-Key: YOUR_ADMIN_KEY"
```

Reindexing 8 standards takes several minutes. On Starter plan, increase the service **HTTP request timeout** to 30+ minutes in Render settings if the request times out.

### 5. Verify

```bash
curl https://YOUR-SERVICE.onrender.com/api/health
```

Expect `requirement_count > 0` and `index_ready: true`.

### Production URLs

- `https://YOUR-SERVICE.onrender.com/` — marketing
- `https://YOUR-SERVICE.onrender.com/app` — tool
- `https://YOUR-SERVICE.onrender.com/api/*` — backend

### Cost controls

- Set `MONTHLY_MESSAGE_LIMIT=10` (or 25) for free users
- Set OpenAI dashboard budget alert at $50/month
- Render Starter (~$7/mo) + disk (~$0.25/GB/mo) + OpenAI usage

Estimated total: **~$20–70/month** for a ~100-user beta with limits.

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `OPENAI_API_KEY` | Yes | OpenAI API key |
| `ADMIN_REINDEX_KEY` | Yes | Secret for `/api/admin/reindex` |
| `DEFAULT_INVITE_CODE` | Yes | Beta invite code |
| `STANDARDS_DIR` | No | PDF directory (default `./standards`; Render: `/var/data/standards`) |
| `CHROMA_DIR` | No | Chroma storage (default `./data/chroma`) |
| `DATABASE_PATH` | No | SQLite path (default `./data/estandards.db`) |
| `CORS_ORIGINS` | No | `*` for dev; production URL for Render |
| `MONTHLY_MESSAGE_LIMIT` | No | Default `10` |

See [.env.example](.env.example) for the full list.

## Disclaimer

eStandards is not affiliated with UL, NFPA, ANSI, or IEEE. It is a decision-support tool, not a substitute for licensed professional judgment. Verify all requirements against official publications.
