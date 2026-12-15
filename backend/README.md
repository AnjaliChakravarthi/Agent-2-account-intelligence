# Agent 2 — Account Intelligence backend

Python 3.12+, FastAPI/Uvicorn, LangGraph, Pydantic, SearXNG through a local MCP stdio server, httpx, BeautifulSoup, pypdf and SQLite.

## Scope
This phase does **not** call an LLM or Ollama. It performs public-web discovery, fetches accessible HTML/PDF sources, extracts text, and returns source-linked extracts. It does not independently verify claims or produce semantic LLM synthesis.

## Setup (PowerShell)
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```
Set `SEARXNG_BASE_URL` and `DATABASE_PATH` (default `data/agent2.db`; relative paths resolve from `agent-template/`, so the default file is `agent-template/data/agent2.db`) in `.env`. Start SearXNG separately before running the API.

## Run
```powershell
uvicorn app.main:app --reload --port 8081
```
Open `/docs`; send POST `/invoke` with `{"query":"Research Infosys","company_name":"Infosys"}`.

## Safety / limitations
Only public HTTP(S) URLs are accepted; local/private destinations are blocked and fetch size/timeouts are capped. This is a prototype SSRF guard, not a substitute for a hardened egress proxy. Respect robots.txt, terms and rate limits. Some PDFs are scanned/image-only and will need OCR (not included). Search/fetch availability depends on your SearXNG instance and network. Review all claims against source URLs.
