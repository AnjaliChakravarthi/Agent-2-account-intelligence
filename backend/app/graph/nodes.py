from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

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


HOSTING_PLATFORM_DOMAINS = frozenset({
    "wordpress.com",
    "blogspot.com",
    "medium.com",
    "github.io",
    "wixsite.com",
    "weebly.com",
    "substack.com",
    "squarespace.com",
    "fandom.com",
})

SECTION_QUERY_IDS = (
    "business_overview",
    "industry_positioning",
    "technology_assessment",
    "opportunities",
    "decision_makers",
)

_GENERAL_QUERY_TEMPLATES = {
    "business_overview": "{company} company overview business model",
    "industry_positioning": "{company} industry competitors market position",
    "technology_assessment": "{company} technology stack cloud AI platform",
    "opportunities": "{company} digital transformation partnerships growth",
    "decision_makers": "{company} leadership CEO CTO CIO executives",
}

_SITE_QUERY_TEMPLATES = {
    "technology_assessment": "site:{domain} technology platform engineering",
    "opportunities": "site:{domain} solutions services partnerships",
    "decision_makers": "site:{domain} leadership management board",
}


def _strip_www(host: str) -> str:
    return host.lower().removeprefix("www.")


def detect_official_domain(
    company: str,
    search_results: list[dict],
    company_website: str | None = None,
) -> str | None:
    """Detect official domain for site-restricted queries.

    Multi-word company names may not match; the fallback is general queries only.
    """
    if company_website and company_website.strip():
        raw_site = company_website.strip()
        if "://" not in raw_site:
            raw_site = f"https://{raw_site}"
        host = _strip_www(urlparse(raw_site).hostname or "")
        return host or None

    norm_company = re.sub(r"[^a-z0-9]", "", company.lower())
    if not norm_company:
        return None

    for item in search_results:
        url = item.get("url") or ""
        host = (urlparse(url).hostname or "").lower()
        if not host:
            continue
        if any(host == d or host.endswith(f".{d}") for d in HOSTING_PLATFORM_DOMAINS):
            continue
        labels = host.split(".")
        if len(labels) >= 2 and labels[-2] == norm_company:
            return _strip_www(host)
        if len(labels) >= 3 and labels[-2] in {"co", "com", "org", "net", "ac", "gov"} and labels[-3] == norm_company:
            return _strip_www(host)
    return None


def interleave_results(per_section_results: list[list[dict]]) -> list[dict]:
    """Round-robin interleave results across section queries with filtering and deduplication."""
    merged: list[dict] = []
    seen_urls: set[str] = set()
    max_len = max((len(r) for r in per_section_results), default=0)
    for idx in range(max_len):
        for results in per_section_results:
            if idx >= len(results):
                continue
            item = results[idx]
            url = item.get("url") or ""
            if not url or is_blocked_domain(url) or is_login_or_account_url(url):
                continue
            norm = normalize_url(url)
            if norm in seen_urls:
                continue
            seen_urls.add(norm)
            merged.append(item)
    return merged


async def search_public_sources(state):
    settings = get_settings()
    workflow_start = state.get("workflow_start") or time.monotonic()
    search_start = time.monotonic()
    company = extract_company_name(state["query"], state.get("company_name"))

    per_section_results: list[list[dict]] = []
    official_domain: str | None = None

    for idx, section_id in enumerate(SECTION_QUERY_IDS):
        if idx > 0 and time.monotonic() - search_start >= 30.0:
            break
        if official_domain and section_id in _SITE_QUERY_TEMPLATES:
            query = _SITE_QUERY_TEMPLATES[section_id].format(domain=official_domain)
        else:
            query = _GENERAL_QUERY_TEMPLATES[section_id].format(company=company)
        try:
            results = await _mcp_search(query, settings.max_search_results)
        except (OSError, ValueError, RuntimeError):
            results = []
        per_section_results.append(results)
        if section_id == "business_overview":
            official_domain = detect_official_domain(company, results, state.get("company_website"))

    merged = interleave_results(per_section_results)
    timings = dict(state.get("timings") or {})
    timings["search_seconds"] = round(time.monotonic() - search_start, 3)
    return {"search_results": merged, "workflow_start": workflow_start, "timings": timings}


def fetch_sources(state):
    settings = get_settings()
    fetch_deadline = min(75.0, 90.0 - settings.fetch_timeout_seconds - 5.0)
    workflow_start = state.get("workflow_start") or time.monotonic()
    fetch_start = time.monotonic()

    docs=[]; citations=[]; seen_urls: set[str] = set(); domain_counts: dict[str, int] = {}
    for item in state.get("search_results", []):
        if len(citations) >= 8:
            break
        if time.monotonic() - workflow_start >= fetch_deadline:
            break
        url = item.get("url") or ""
        if not url or is_blocked_domain(url) or is_login_or_account_url(url):
            continue
        host = _strip_www(urlparse(url).hostname or "")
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
            doc_host = _strip_www(urlparse(doc["url"]).hostname or "")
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
    timings = dict(state.get("timings") or {})
    timings["fetch_seconds"] = round(time.monotonic() - fetch_start, 3)
    return {"documents":docs,"citations":citations,"timings":timings}

def compile_report(state):
    extract_start = time.monotonic()
    docs=[d for d in state.get("documents",[]) if d.get("text")]
    report = build_eight_section_report(
        query=state["query"],
        company_name=state.get("company_name"),
        documents=docs,
        citations=state.get("citations", []),
    )
    draft = format_report_text(report)
    timings = dict(state.get("timings") or {})
    timings["extract_seconds"] = round(time.monotonic() - extract_start, 3)
    if not docs:
        return {
            "draft": draft,
            "confidence": 0.0,
            "needs_human": True,
            "unresolved_reason": "No usable public source documents were retrieved.",
            "report": report,
            "timings": timings,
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
        "timings": timings,
    }
