
from __future__ import annotations

import sqlite3
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException

from .config import get_settings, get_spec
from .contracts import AgentRequest, AgentResponse
from .database import get_connection, initialize_database, save_research
from .eval_gate import run_eval_gate
from .graph.build import build_graph

settings = get_settings()
spec = get_spec()


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    app.state.research_graph = build_graph()
    yield


app = FastAPI(
    title=spec.name,
    description=spec.tagline,
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/")
def root():
    return {
        "status": "ok",
        "agent": spec.name,
        "message": "Account Intelligence Agent API is running",
        "database": "SQLite",
    }


@app.get("/health")
async def healthz():
    db_ok = False
    conn = None
    try:
        conn = get_connection()
        conn.execute("SELECT 1")
        db_ok = True
    except sqlite3.Error:
        db_ok = False
    finally:
        if conn is not None:
            conn.close()

    searxng_ok = False
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            res = await client.get(settings.searxng_base_url)
            searxng_ok = res.status_code < 500
    except httpx.HTTPError:
        searxng_ok = False

    return {
        "status": "ok" if (db_ok and searxng_ok) else "degraded",
        "agent": spec.name,
        "mode": settings.agent_mode,
        "database_configured": db_ok,
        "database_type": "SQLite",
        "checks": {
            "database": "ok" if db_ok else "error",
            "searxng": "ok" if searxng_ok else "error",
        },
    }


@app.post("/invoke", response_model=AgentResponse)
async def research(request: AgentRequest):
    try:
        start_time = time.perf_counter()
        graph = app.state.research_graph

        result = await graph.ainvoke({
            "query": request.query,
            "company_name": request.company_name,
            "company_website": request.company_website,
        })
        result, eval_obj = await run_eval_gate(
            state={
                "query": request.query,
                "company_name": request.company_name,
                "company_website": request.company_website,
                **result,
            },
            start_time=start_time,
        )

        needs_human = bool(result.get("needs_human", False))
        if not eval_obj.get("eval_gate_passed", False):
            needs_human = True

        trimmed_documents = [
            {
                **{k: v for k, v in doc.items() if k != "text"},
                "text_length": len(doc.get("text") or ""),
            }
            for doc in result.get("documents", [])
        ]

        response = AgentResponse(
            answer_text=result.get("draft", "No research report generated."),
            citations=result.get("citations", []),
            confidence=result.get("confidence"),
            needs_human=needs_human,
            unresolved_reason=result.get("unresolved_reason"),
            raw={
                "search_results": result.get("search_results", []),
                "documents": trimmed_documents,
                "report": result.get("report"),
                "eval": eval_obj,
                # search_seconds = all search calls including retries;
                # fetch_seconds = all fetches including retries;
                # extract_seconds = report building
                "timings": result.get("timings", {"search_seconds": 0.0, "fetch_seconds": 0.0, "extract_seconds": 0.0}),
            },
        )

        save_research(request, response)
        return response

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Research workflow failed: {exc!s}",
        ) from exc
