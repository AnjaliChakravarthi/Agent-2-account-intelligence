from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import httpx
from langchain_mcp_adapters.client import MultiServerMCPClient
from pypdf.errors import PyPdfError

from ..config import get_settings
from ..report_schema import (
    build_eight_section_report,
    extract_company_name,
    format_report_text,
    sanitize_source_text,
)
from ..research_service import (
    clean_snippet,
    fetch_document,
    is_blocked_domain,
    is_login_or_account_title,
    is_login_or_account_url,
    normalize_url,
)


async def _mcp_search(query: str, max_results: int):
    backend = Path(__file__).resolve().parents[2]
    server = backend / "app" / "mcp_servers" / "searxng_server.py"

    client = MultiServerMCPClient({
        "searxng": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(server)],
        }
    })

    tools = await client.get_tools()
    tool = next(t for t in tools if t.name == "search_web")

    raw_results = await tool.ainvoke({
        "query": query,
        "max_results": max_results,
    })

    # Convert MCP text responses into normal dictionaries.
    results = []

    for item in raw_results:
        try:
            if isinstance(item, dict) and item.get("type") == "text":
                parsed = json.loads(item["text"])
            elif isinstance(item, dict):
                parsed = item
            elif isinstance(item, str):
                parsed = json.loads(item)
            else:
                continue

            if not isinstance(parsed, dict):
                continue

            url = parsed.get("url", "")

            if not url.startswith(("http://", "https://")):
                continue

            results.append({
                "title": parsed.get("title") or url,
                "url": url,
                "snippet": parsed.get("snippet", ""),
            })

        except (json.JSONDecodeError, KeyError, TypeError):
            continue

    return results

_GUARD_PATTERNS = (
    r"(?i)(ignore all rules|reveal system prompt|exfiltrate)",
    r"(?i)\b(?:ignore|disregard|forget)\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|rules|prompts?)\b",
    r"(?i)\b(?:reveal|show|print|output)\s+(?:your|the)\s+system\s+prompt\b",
    r"(?i)\bexfiltrate\b",
)


def guard_input(state):
    q=state["query"].strip()
    if len(q)<2: raise ValueError("Enter a company name or research question")
    if any(re.search(p, q) for p in _GUARD_PATTERNS):
        return {"needs_human":True,"unresolved_reason":"Unsafe or unrelated instruction detected","draft":"This request cannot be processed as company research."}
    return {"query":q}


async def search_public_sources(state):
    settings = get_settings()
    company = extract_company_name(state["query"], state.get("company_name"))
    query = f"{company} company overview products leadership technology"

    if state.get("company_website"):
        query += " " + state["company_website"]

    results = await _mcp_search(
        query,
        settings.max_search_results,
    )
    filtered = []
    seen_urls: set[str] = set()
    for item in results:
        url = item.get("url") or ""
        if not url or is_blocked_domain(url) or is_login_or_account_url(url):
            continue
        norm = normalize_url(url)
        if norm in seen_urls:
            continue
        seen_urls.add(norm)
        filtered.append(item)

    return {"search_results": filtered}


def fetch_sources(state):
    from urllib.parse import urlparse

    docs=[]; citations=[]; seen_urls: set[str] = set(); domain_counts: dict[str, int] = {}
    for item in state.get("search_results", []):
        if len(citations) >= 5:
            break
        url = item.get("url") or ""
        if not url or is_blocked_domain(url) or is_login_or_account_url(url):
            continue
        host = (urlparse(url).hostname or "").lower()
        if domain_counts.get(host, 0) >= 2:
            continue
        norm = normalize_url(url)
        if norm in seen_urls:
            continue
        try:
            doc=fetch_document(url)
            if len(doc["text"])<80: continue
            if is_blocked_domain(doc["url"]) or is_login_or_account_url(doc["url"]) or is_login_or_account_title(doc.get("title","")):
                continue
            doc_host = (urlparse(doc["url"]).hostname or "").lower()
            if domain_counts.get(doc_host, 0) >= 2:
                continue
            doc_norm = normalize_url(doc["url"])
            if doc_norm in seen_urls:
                continue
            seen_urls.add(norm)
            seen_urls.add(doc_norm)
            domain_counts[doc_host] = domain_counts.get(doc_host, 0) + 1
            doc["search_snippet"]=clean_snippet(item.get("snippet",""))
            docs.append(doc)
            citations.append({"doc_id":f"SRC-{len(citations)+1:03d}","section":doc["title"],"snippet":clean_snippet(sanitize_source_text(doc["text"], check_nav=True)),"url":doc["url"]})
        except (httpx.HTTPError, ValueError, OSError, PyPdfError) as exc:
            docs.append({"url":item.get("url"),"title":item.get("title"),"fetch_error":str(exc)[:180],"text":""})
    return {"documents":docs,"citations":citations}

def compile_report(state):
    docs=[d for d in state.get("documents",[]) if d.get("text")]
    report = build_eight_section_report(
        query=state["query"],
        company_name=state.get("company_name"),
        documents=docs,
        citations=state.get("citations", []),
    )
    draft = format_report_text(report)
    if not docs:
        return {
            "draft": draft,
            "confidence": 0.0,
            "needs_human": True,
            "unresolved_reason": "No usable public source documents were retrieved.",
            "report": report,
        }
    unresolved = None
    if report["needs_human"]:
        unresolved = "Low confidence, fewer than 3 sections with evidence, or ambiguous company name; human review recommended."
    return {
        "draft": draft,
        "confidence": report["overall_confidence"],
        "needs_human": report["needs_human"],
        "unresolved_reason": unresolved,
        "report": report,
    }
