# Northstar Knowledge

AI-powered enterprise knowledge assistant built with React, FastAPI, PostgreSQL, Azure OpenAI/RAG integration points, JWT authentication, and Docker.

## What is included

- Responsive React workspace dashboard with document library, assistant chat, citations, activity feed, and support ticket views.
- FastAPI REST API for login, document upload, grounded questions, and support tickets.
- `backend/services/rag.py` contains the extraction/chunking/retrieval/generation boundary. It runs in deterministic demo mode without cloud credentials.
- PostgreSQL Docker service and environment configuration ready for persistence wiring.
- Dockerfiles and Compose orchestration for web, API, and database services.

## Run locally

Prerequisites: Node.js 20+, Python 3.12+, and optionally Docker Desktop.

```powershell
npm install
npm run dev
```

Open `http://localhost:5173`. The UI works with the demo response fallback. To run the API separately:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000
```

Demo login: `demo@northstar.io` / `northstar`.

## Docker

```powershell
docker compose up --build
```

Then open `http://localhost:5173`. API docs are available at `http://localhost:8000/docs`.

## Azure OpenAI and production persistence

Copy `.env.example` to `.env`, set `DATABASE_URL`, `JWT_SECRET`, and the Azure OpenAI endpoint/key/deployment names. The current in-memory repositories keep the demo immediately runnable; replace those stores with SQLAlchemy async repositories and connect the `KnowledgeRetriever` adapter to Azure OpenAI embeddings/chat completions for production.
