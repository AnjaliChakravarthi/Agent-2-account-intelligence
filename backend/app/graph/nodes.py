from __future__ import annotations

import asyncio
import json
import logging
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

logger = logging.getLogger(__name__)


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

LOW_VALUE_HOSTS = frozenset({
    "scribd.com",
    "slideshare.net",
    "issuu.com",
    "calameo.com",
    "academia.edu",
    "researchgate.net",
})

SECTION_PATH_KEYWORDS: dict[str, tuple[str, ...]] = {
    "decision_makers": (
        "leadership",
        "management",
        "board",
        "executive",
        "committee",
        "team",
        "governance",
        "profile",
    ),
    "opportunities": ("partner", "alliance", "solutions"),
    "technology_assessment": ("platform", "technology", "engineering"),
    "business_overview": ("about", "overview"),
}


def _domain_key(host: str, official_domain: str | None) -> str:
    if official_domain:
        norm_official = _strip_www(official_domain)
        if host == norm_official or host.endswith(f".{norm_official}"):
            return norm_official
    return host


def _domain_cap(host: str, official_domain: str | None) -> int:
    if not official_domain:
        return 2
    norm_official = _strip_www(official_domain)
    if host == norm_official or host.endswith(f".{norm_official}"):
        return 4
    return 2


def prioritize_section_results(section_id: str, results: list[dict]) -> list[dict]:
    """Order section search results by path keywords and host quality, preserving rank on ties."""
    keywords = SECTION_PATH_KEYWORDS.get(section_id, ())

    def _score(item: dict) -> int:
        url = item.get("url") or ""
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        path = (parsed.path or "").lower()
        score = 0
        if keywords and any(kw in path for kw in keywords):
            score += 2
        if host.startswith("videos.") or any(
            host == d or host.endswith(f".{d}") for d in LOW_VALUE_HOSTS
        ):
            score -= 2
        return score

    return sorted(results, key=lambda item: -_score(item))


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
    any_raised = False
    raw_result_count = 0

    for idx, section_id in enumerate(SECTION_QUERY_IDS):
        if idx > 0 and time.monotonic() - search_start >= 30.0:
            break
        if official_domain and section_id in _SITE_QUERY_TEMPLATES:
            query = _SITE_QUERY_TEMPLATES[section_id].format(domain=official_domain)
        else:
            query = _GENERAL_QUERY_TEMPLATES[section_id].format(company=company)

        results: list[dict] = []
        try:
            results = await _mcp_search(query, settings.max_search_results)
        except (OSError, ValueError, RuntimeError) as exc:
            any_raised = True
            logger.warning("Search failed (%s): %s", type(exc).__name__, str(exc)[:200])
            results = []

        if not results and time.monotonic() - search_start + 2.0 < 30.0:
            await asyncio.sleep(2.0)
            try:
                results = await _mcp_search(query, settings.max_search_results)
            except (OSError, ValueError, RuntimeError) as exc:
                any_raised = True
                logger.warning("Search retry failed (%s): %s", type(exc).__name__, str(exc)[:200])
                results = []

        raw_result_count += len(results)
        prioritized = prioritize_section_results(section_id, results)
        per_section_results.append(prioritized)
        if section_id == "business_overview":
            official_domain = detect_official_domain(company, results, state.get("company_website"))

    merged = interleave_results(per_section_results)
    if not merged and raw_result_count == 0:
        search_status = "unreachable" if any_raised else "empty"
    elif raw_result_count > 0 and not merged:
        search_status = "filtered"
    else:
        search_status = "ok"

    timings = dict(state.get("timings") or {})
    timings["search_seconds"] = round(time.monotonic() - search_start, 3)
    return {
        "search_results": merged,
        "workflow_start": workflow_start,
        "timings": timings,
        "official_domain": official_domain,
        "search_status": search_status,
    }


def _is_leadership_url(url: str, title: str = "") -> bool:
    combined = f"{url} {title}".lower()
    return any(
        kw in combined
        for kw in ("management-profiles", "leadership", "board-of-directors", "executive", "directors", "management")
    )


def fetch_sources(state):
    settings = get_settings()
    fetch_deadline = min(75.0, 90.0 - settings.fetch_timeout_seconds - 5.0)
    workflow_start = state.get("workflow_start") or time.monotonic()
    fetch_start = time.monotonic()

    official_domain = state.get("official_domain")
    norm_official = _strip_www(official_domain) if official_domain else ""
    search_items = state.get("search_results", [])

    leadership_candidates = 0
    if norm_official:
        for item in search_items:
            u = item.get("url") or ""
            if not u or is_blocked_domain(u) or is_login_or_account_url(u):
                continue
            h = _strip_www(urlparse(u).hostname or "")
            if _domain_key(h, official_domain) == norm_official and _is_leadership_url(u, item.get("title") or ""):
                leadership_candidates += 1
    reserved_leadership = min(2, leadership_candidates)

    docs=[]; citations=[]; seen_urls: set[str] = set(); domain_counts: dict[str, int] = {}
    deferred_official: list[dict] = []

    def _try_fetch(item: dict) -> bool:
        url = item.get("url") or ""
        if not url or is_blocked_domain(url) or is_login_or_account_url(url):
            return False
        host = _strip_www(urlparse(url).hostname or "")
        host_key = _domain_key(host, official_domain)
        if domain_counts.get(host_key, 0) >= _domain_cap(host, official_domain):
            return False
        norm = normalize_url(url)
        if norm in seen_urls:
            return False
        try:
            doc=fetch_document(url)
            if len(doc["text"])<80: return False
            if is_blocked_domain(doc["url"]) or is_login_or_account_url(doc["url"]) or is_login_or_account_title(doc.get("title","")):
                return False
            doc_host = _strip_www(urlparse(doc["url"]).hostname or "")
            doc_host_key = _domain_key(doc_host, official_domain)
            if domain_counts.get(doc_host_key, 0) >= _domain_cap(doc_host, official_domain):
                return False
            doc_norm = normalize_url(doc["url"])
            if doc_norm in seen_urls:
                return False
            seen_urls.add(norm)
            seen_urls.add(doc_norm)
            domain_counts[doc_host_key] = domain_counts.get(doc_host_key, 0) + 1
            doc["search_snippet"]=clean_snippet(item.get("snippet",""))
            docs.append(doc)
            citations.append({"doc_id":f"SRC-{len(citations)+1:03d}","section":doc["title"],"snippet":clean_snippet(sanitize_source_text(doc["text"], check_nav=True)),"url":doc["url"]})
            return True
        except (httpx.HTTPError, ValueError, OSError, PyPdfError) as exc:
            docs.append({"url":item.get("url"),"title":item.get("title"),"fetch_error":str(exc)[:180],"text":""})
            return False

    for item in search_items:
        if len(citations) >= 8:
            break
        if time.monotonic() - workflow_start >= fetch_deadline:
            break
        url = item.get("url") or ""
        if not url or is_blocked_domain(url) or is_login_or_account_url(url):
            continue
        host = _strip_www(urlparse(url).hostname or "")
        host_key = _domain_key(host, official_domain)
        is_official = bool(norm_official and host_key == norm_official)
        is_leader = is_official and _is_leadership_url(url, item.get("title") or "")
        if is_official and not is_leader and reserved_leadership > 0 and domain_counts.get(host_key, 0) >= _domain_cap(host, official_domain) - reserved_leadership:
            deferred_official.append(item)
            continue
        if is_leader and reserved_leadership > 0:
            reserved_leadership -= 1
        _try_fetch(item)

    for item in deferred_official:
        if len(citations) >= 8:
            break
        if time.monotonic() - workflow_start >= fetch_deadline:
            break
        _try_fetch(item)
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
        reason_map = {
            "unreachable": "Search service unreachable",
            "empty": "Search returned no results",
            "filtered": "Search results were all filtered out",
            "ok": "All source fetches failed",
        }
        return {
            "draft": draft,
            "confidence": 0.0,
            "needs_human": True,
            "unresolved_reason": reason_map.get(
                state.get("search_status") or "",
                "No usable public source documents were retrieved.",
            ),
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
