# Agentic AI Task Automation System for Education

**Course:** Machine Learning Operations and Deployment (Fall 2026)  
**Instructor:** Mr. Muhammad Khawaja Hassan Nizami  
**Student:** Waniya Khan (`SP23-BSCS-0010 (AW)`)  
**Project Category:** Category C — Agentic AI Applications  

---

## Overview

A multi-agent educational assistant built with **LangGraph**, **Google Gemini**, **Tavily Search**, **Supabase (PostgreSQL + pgvector)**, **FastAPI**, and **React**.  
Given a natural-language study goal (e.g., *"Prepare me for my Machine Learning exam in 5 days"*), a **Router (Supervisor) Agent** coordinates three specialized agents:

1. **Planning & Scheduling Agent** — Generates day-by-day study plans, exports `.ics` calendar sessions (with user approval), and updates plans when weak topics are found.
2. **Content Agent** — Searches web resources (Tavily), reads uploaded PDF/text notes, stores/retrieves chunks via Supabase vector search, and generates summaries & practice quizzes.
3. **Evaluator Agent** — Scores quiz submissions, identifies weak topics from quiz history, and requests re-planning from the Planning Agent.

---

## Repository Structure

```text
agentic-AI-education-automation/
├── backend/
│   ├── agents/          # Router, Planning, Content, and Evaluator agents
│   ├── memory/          # Supabase PostgreSQL + pgvector client
│   ├── tools/           # Tavily search, PDF/text loader, calendar & scoring tools
│   ├── config.py        # Centralized config & version metadata
│   └── requirements.txt # Python dependencies
├── frontend/            # React web interface (to be initialized)
├── sample_data/         # Sample notes & document preparation instructions
├── tests/               # Agent & workflow test suite (10+ test tasks)
├── docs/                # Pipeline diagram, screenshots, and reports
├── .env.example         # Environment variable template
└── .gitignore           # Excludes .env, virtualenvs, logs, and node_modules
```

---

## Setup & Reproduction Instructions

### Prerequisites
- Python `>= 3.11` (tested on Python `3.14.4`)
- Node.js `>= 18` (tested on `v24.16.0`)
- API keys / credentials for:
  - Google Gemini API (`GEMINI_API_KEY`)
  - Tavily Search API (`TAVILY_API_KEY`)
  - Supabase project (`SUPABASE_URL`, `SUPABASE_KEY`)

### 1. Clone and Configure Environment
```bash
git clone https://github.com/WaniyaKhan211/agentic-AI-education-automation.git
cd agentic-AI-education-automation
cp .env.example .env
```
Edit `.env` and add your API keys. **Never commit `.env` to GitHub.**

### 2. Backend Setup
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
```

### 3. Document / Dataset Preparation
See [sample_data/README.md](sample_data/README.md) for preparing PDF/text lecture notes.

### 4. Running the Application
*(Execution commands for FastAPI and React will be added as the backend and frontend modules are implemented.)*

---

## MLOps Practices
- **Reproducibility:** Pinned dependencies in `backend/requirements.txt` and environment separation via `.env`.
- **Versioning:** Agent config, LLM, embedding, and framework versions tracked in `backend/config.py`.
- **Logging & Error Handling:** Structured logging for startup, requests, tool calls, retrievals, and bounded retries/step limits.
