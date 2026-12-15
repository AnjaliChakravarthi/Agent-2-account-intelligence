# AlphaHelion GrowthOS — Agent 2: Account Intelligence

This F5 template has been adapted from the HR Onboarding Concierge into the Agent 2 public-source research workflow.

## Implemented path
Company query → LangGraph guard → SearXNG public search via MCP → fetch public HTML/PDF → extract text → evidence-linked report → optional PostgreSQL persistence.

## Deliberate scope boundary
No LLM, LLM Gateway or Ollama calls are made in this phase. The report contains extracted source content and citations, not LLM-generated synthesis. It does not perform contact verification, outreach, CRM writes or licensed-data enrichment.

See `backend/README.md` for setup and run instructions. Start SearXNG and PostgreSQL as separate services; install Python dependencies from `backend` with `python -m pip install -e ".[dev]"`.
