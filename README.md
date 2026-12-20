# Agentic AI Task Automation System for Education

**Course:** Machine Learning Operations and Deployment (Fall 2026)  
**Instructor:** Mr. Muhammad Khawaja Hassan Nizami  
**Student:** Waniya Khan (`SP23-BSCS-0010 (AW)`)  
**Project Category:** Category C — Agentic AI Applications  

---

## Overview

A multi-agent educational assistant built with **LangGraph**, **Google Gemini**, **Tavily Search**, **Supabase (PostgreSQL + pgvector)**, **FastAPI**, and **React**.  
Given a natural-language study goal (e.g., *"Prepare a 5-day revision plan for a Machine Learning exam"*), a **Router (Supervisor) Agent** coordinates three specialized agents over a shared `AgentState`:

1. **Planning & Scheduling Agent** (`backend/agents/planner_agent.py`) — Generates day-by-day study plans, prepares `.ics` calendar exports (requiring explicit user approval), and re-plans when weak topics are found.
2. **Content Agent** (`backend/agents/content_agent.py`) — Retrieves uploaded notes from Supabase vector search, searches external resources via Tavily (with fallback), stores new chunks in Supabase, and generates a study summary + 5-question practice quiz.
3. **Evaluator Agent** (`backend/agents/evaluator_agent.py`) — Deterministically scores quiz submissions, saves quiz history & progress to Supabase, and signals weak topics back to the Router for adaptive re-planning.

---

## Integrated Tools & Justifications (Task C2)

| Tool | File | Purpose & Why Required |
| --- | --- | --- |
| **Tavily Web Search** | `backend/tools/web_search_tool.py` | Fetches up-to-date external study articles/tutorials with a structured fallback when search fails or returns empty. |
| **PDF / Text Loader** | `backend/tools/document_loader.py` | Extracts, cleans, and chunks uploaded `.pdf`, `.txt`, and `.md` lecture notes while preserving metadata. |
| **Supabase pgvector** | `backend/memory/supabase_client.py` | Stores 768-dim Gemini embeddings, study plans, quiz history, and user progress for persistent memory and retrieval. |
| **Calendar Export (.ics)** | `backend/tools/calendar_tool.py` | Converts study sessions into standard `.ics` calendar files after explicit user approval. |
| **Quiz Scoring Tool** | `backend/tools/scoring_tool.py` | Deterministically grades quiz answers and extracts weak topics without LLM arithmetic hallucination. |

---

## Repository Structure

```text
agentic-AI-education-automation/
├── backend/
│   ├── agents/          # state.py, router_agent.py, planner_agent.py, content_agent.py, evaluator_agent.py, graph.py
│   ├── memory/          # schema.sql, supabase_client.py
│   ├── tools/           # document_loader.py, web_search_tool.py, calendar_tool.py, scoring_tool.py
│   ├── config.py        # Centralized config & version metadata
│   ├── logging_config.py# Console + file logging (logs/app.log)
│   ├── main.py          # FastAPI backend endpoints
│   └── requirements.txt # Python dependencies
├── frontend/            # React + Vite web application
├── sample_data/         # Sample notes & document preparation instructions
├── tests/               # 12-task pytest suite (test_agent_tasks.py)
├── docs/                # Pipeline diagram, testing report, screenshots
├── .env.example         # Environment variable template
└── .gitignore           # Excludes .env, virtualenvs, logs, and node_modules
```

---

## Setup & Reproduction Instructions

### Prerequisites
- Python `>= 3.11` (tested on `Python 3.14.4`)
- Node.js `>= 18` (tested on `v24.16.0`)
- Accounts / API keys: Google Gemini (`GEMINI_API_KEY`), Tavily (`TAVILY_API_KEY`), Supabase (`SUPABASE_URL`, `SUPABASE_KEY`).

### 1. Configure Environment & Supabase
```bash
git clone https://github.com/WaniyaKhan211/agentic-AI-education-automation.git
cd agentic-AI-education-automation
cp .env.example .env
```
Fill in `.env` with your keys (**never commit `.env` to GitHub**).  
Then open your Supabase Dashboard → **SQL Editor** and run `backend/memory/schema.sql`.

### 2. Backend Setup & Run
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload
```
API docs will be available at `http://127.0.0.1:8000/docs`.

### 3. Frontend Setup & Run
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

### 4. Run Automated Tests (Task C4)
```powershell
.venv\Scripts\python.exe -m pytest -v tests/test_agent_tasks.py
```

---

## MLOps Practices (Tasks 5, 6 & 7)
- **Reproducibility:** Pinned dependencies in `backend/requirements.txt` & `frontend/package-lock.json`; environment isolated in `.env`.
- **Version Management:** `app_version=0.1.0`, `agent_config_version=v1.0`, `gemini_model=gemini-3.5-flash-lite`, `embedding_model=gemini-embedding-001` tracked in `backend/config.py` and exposed at `GET /health`.
- **Logging & Error Handling:** `logs/app.log` records startup versions, requests, document ingestion, agent traces, and exceptions without exposing secrets.
