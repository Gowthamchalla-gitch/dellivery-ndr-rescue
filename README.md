# Dellivery NDR Rescue

A full-stack NDR recovery pilot: React + TypeScript operations console, FastAPI agent/orchestrator, persistent SQLite (or PostgreSQL), and a resilient Dellivery TMS client.

## Quick start

### 1. Backend
```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and add your TMS_API_KEY. Keep this key on the server only.
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. API docs: http://127.0.0.1:8000/docs.

### 3. Connect the sandbox
Create a tenant key using the TMS docs:
```bash
curl -X POST https://d2fx6o52qv8n2b.cloudfront.net/v1/sandbox/tenants \
  -H "Content-Type: application/json" -d '{"name":"Dellivery NDR Rescue Pilot"}'
```
Put the returned key in `backend/.env` as `TMS_API_KEY=...`.
Set `TMS_BASE_URL=https://d2fx6o52qv8n2b.cloudfront.net`.
Never put the key in frontend code or commit `.env`.

### 4. Load events
Use the Ops Console **Sync TMS** action, or:
```bash
curl -X POST http://127.0.0.1:8000/api/sync
```
The sync walks all TMS pages and upserts NDRs.

### 5. Automated evaluator hooks
Set `ENABLE_EVAL_ENDPOINTS=true` in backend `.env`, restart FastAPI, then:
- `POST /api/eval/conversations` body `{"awb":"...","tms_api_key":"..."}`
- `POST /api/eval/conversations/{id}/messages` body `{"text":"..."}`

The eval endpoints read the shipment's current NDR from the supplied TMS key. Keep these hooks enabled on the evaluation deployment.

## Configuration
See `backend/.env.example`. SQLite is the zero-setup default. Set `DATABASE_URL` to a PostgreSQL SQLAlchemy URL for deployment. The app never logs raw customer messages or unmasked contact details.

## Architecture
TMS webhook/polling -> FastAPI sync + agent orchestrator -> chat API -> idempotent TMS write -> shipment timeline -> React ops console.

## Dataset / evaluation
The brief's ZIP is not bundled because it could not be fetched from the provided CDN in this build environment. Extract the pilot pack locally and point the evaluator at its conversations JSON/CSV using:
```bash
python -m app.eval_harness --input path/to/conversations.json
```
The harness accepts JSON arrays or JSONL with `awb`, `messages` (or `conversation`), and optional `expected_outcome`. It reports outcome accuracy where labels exist. Do not invent evaluation labels.

## Scope notes
- This pilot uses a deterministic, auditable conversation policy with multilingual response templates and safe fallbacks. It does not claim to be an LLM. A production LLM adapter can be added behind `Agent` after privacy review.
- Pincode serviceability is checked against TMS before address write-back.
- A single reminder is scheduled by the reminder worker; for local development it can be triggered with `POST /api/reminders/run`.
- Voice calling is intentionally not enabled without a verified provider, consent workflow, and budget.
