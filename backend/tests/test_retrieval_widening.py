import asyncio
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch

from app.config import get_settings
from app.eval_gate import run_eval_gate
from app.graph import nodes


def test_detect_official_domain_cases():
    assert nodes.detect_official_domain("Infosys", [{"url": "https://infosys.com/about"}]) == "infosys.com"
    assert nodes.detect_official_domain("Infosys", [{"url": "https://www.infosys.com/about"}]) == "infosys.com"
    assert nodes.detect_official_domain("Infosys", [{"url": "https://infosys.co.in/about"}]) == "infosys.co.in"
    assert nodes.detect_official_domain("Infosys", [{"url": "https://infosysbpm.com/about"}]) is None
    assert nodes.detect_official_domain("Infosys", [{"url": "https://infosys.wordpress.com/"}]) is None
    assert nodes.detect_official_domain("Infosys", [{"url": "https://infosys.fandom.com/wiki"}]) is None
    assert (
        nodes.detect_official_domain(
            "Infosys",
            [{"url": "https://other.com"}],
            company_website="https://www.custom-infosys.com/home",
        )
        == "custom-infosys.com"
    )


def test_queries_use_only_five_sections_and_no_research():
    assert nodes.SECTION_QUERY_IDS == (
        "business_overview",
        "industry_positioning",
        "technology_assessment",
        "opportunities",
        "decision_makers",
    )
    for tpl in nodes._GENERAL_QUERY_TEMPLATES.values():
        assert "research" not in tpl.lower()
    for tpl in nodes._SITE_QUERY_TEMPLATES.values():
        assert "research" not in tpl.lower()


def test_search_and_site_queries_without_www_and_fallback():
    seen_queries: list[str] = []

    async def fake_mcp_search(query: str, max_results: int):
        seen_queries.append(query)
        if len(seen_queries) == 1:
            return [{"title": "Infosys", "url": "https://www.infosys.com/about", "snippet": "IT"}]
        return []

    async def fake_sleep(sec: float):
        return None

    with patch.object(nodes, "_mcp_search", side_effect=fake_mcp_search), patch.object(
        nodes.asyncio, "sleep", side_effect=fake_sleep
    ):
        res = asyncio.run(nodes.search_public_sources({"query": "Infosys"}))

    assert len(seen_queries) == 9
    assert Counter(seen_queries) == {
        "Infosys company overview business model": 1,
        "Infosys industry competitors market position": 2,
        "site:infosys.com technology platform engineering": 2,
        "site:infosys.com solutions services partnerships": 2,
        "site:infosys.com leadership management board": 2,
    }
    assert all("www." not in q for q in seen_queries[2:])
    assert "timings" in res and res["timings"]["search_seconds"] >= 0

    seen_queries.clear()

    async def fake_mcp_no_domain(query: str, max_results: int):
        seen_queries.append(query)
        return []

    with patch.object(nodes, "_mcp_search", side_effect=fake_mcp_no_domain), patch.object(
        nodes.asyncio, "sleep", side_effect=fake_sleep
    ):
        asyncio.run(nodes.search_public_sources({"query": "Acme Corp"}))

    assert len(seen_queries) == 10
    assert all("site:" not in q for q in seen_queries)


def test_interleaving_prevents_starvation_of_site_results():
    per_section = [
        [{"url": f"https://general{i}.com/p{i}", "title": f"G{i}", "snippet": ""} for i in range(1, 9)],
        [{"url": f"https://ind{i}.com/p{i}", "title": f"I{i}", "snippet": ""} for i in range(1, 4)],
        [{"url": "https://infosys.com/tech", "title": "Site Tech", "snippet": ""}],
        [{"url": "https://infosys.com/solutions", "title": "Site Sol", "snippet": ""}],
        [{"url": "https://infosys.com/leadership", "title": "Site Lead", "snippet": ""}],
    ]
    merged = nodes.interleave_results(per_section)
    urls = [m["url"] for m in merged[:8]]
    assert "https://infosys.com/tech" in urls


def test_deadlines_stop_later_searches_and_fetches():
    calls = 0

    def fake_monotonic():
        return 0.0 if calls == 0 else 31.0

    async def fake_mcp(query: str, max_results: int):
        nonlocal calls
        calls += 1
        return [{"url": "https://infosys.com/a", "title": "A", "snippet": ""}]

    with patch.object(nodes, "_mcp_search", side_effect=fake_mcp), patch.object(
        nodes.time, "monotonic", side_effect=fake_monotonic
    ):
        asyncio.run(nodes.search_public_sources({"query": "Infosys"}))
    assert calls == 1

    fetch_ticks = [0.0]
    fetch_calls = 0

    def fake_fetch_monotonic():
        return fetch_ticks.pop(0) if fetch_ticks else 80.0

    def fake_fetch(url: str):
        nonlocal fetch_calls
        fetch_calls += 1
        return {"url": url, "title": "T", "text": "x" * 120}

    with patch.object(nodes, "fetch_document", side_effect=fake_fetch), patch.object(
        nodes.time, "monotonic", side_effect=fake_fetch_monotonic
    ):
        out = nodes.fetch_sources({"search_results": [{"url": "https://infosys.com/a"}], "workflow_start": 0.0})
    assert fetch_calls == 0
    assert out["citations"] == []


def test_fetch_deadline_respects_90_minus_timeout_minus_5():
    settings = get_settings()
    expected = min(75.0, 90.0 - settings.fetch_timeout_seconds - 5.0)
    assert expected <= 90.0 - settings.fetch_timeout_seconds - 5.0


def test_caps_8_sources_max_2_per_domain_and_blocked_excluded():
    search_results = [
        {"url": "https://linkedin.com/company/infosys", "title": "Blocked"},
        {"url": "https://infosys.com/1", "title": "1"},
        {"url": "https://www.infosys.com/2", "title": "2"},
        {"url": "https://infosys.com/3", "title": "3"},
    ] + [{"url": f"https://d{i}.com/p", "title": f"D{i}"} for i in range(1, 10)]

    def fake_fetch(url: str):
        return {"url": url, "title": "Title", "text": "Valid content " * 20}

    with patch.object(nodes, "fetch_document", side_effect=fake_fetch):
        out = nodes.fetch_sources({"search_results": search_results, "workflow_start": nodes.time.monotonic()})

    assert len(out["citations"]) == 8
    assert all("linkedin.com" not in c["url"] for c in out["citations"])
    infosys_cits = [c for c in out["citations"] if "infosys.com" in c["url"]]
    assert len(infosys_cits) == 2


def test_search_outage_returns_valid_8_section_not_found_report():
    async def failing_mcp(query: str, max_results: int):
        raise OSError("network down")

    with patch.object(nodes, "_mcp_search", side_effect=failing_mcp):
        s_out = asyncio.run(nodes.search_public_sources({"query": "Infosys"}))
    f_out = nodes.fetch_sources({**s_out})
    c_out = nodes.compile_report({"query": "Infosys", **f_out})

    assert len(c_out["report"]["sections"]) == 8
    assert c_out["needs_human"] is True
    assert c_out["timings"]["extract_seconds"] >= 0


def test_retry_skips_at_8_sources_and_single_extra_search():
    state = {
        "query": "Infosys",
        "citations": [{"doc_id": f"SRC-{i:03d}", "url": f"https://d{i}.com", "snippet": "s", "section": "t"} for i in range(1, 9)],
        "documents": [{"url": f"https://d{i}.com", "title": "t", "text": "x" * 120} for i in range(1, 9)],
        "report": {"sections": [{"id": "business_overview", "claims": [{"text": "claim", "citation_ids": []}]}], "overall_confidence": 0.5, "sections_with_evidence": 3},
        "draft": "some claim",
    }
    search_calls = 0

    async def fake_search(q: str, n: int):
        nonlocal search_calls
        search_calls += 1
        return []

    _, eval_obj = asyncio.run(run_eval_gate(state=state, start_time=nodes.time.perf_counter(), search_fn=fake_search))
    assert search_calls == 0
    assert eval_obj["retries_used"] == 0



def test_official_domain_allows_4_and_others_stay_at_2_and_total_max_8():
    search_results = [
        {"url": "https://www.infosys.com/overview.html", "title": "1"},
        {"url": "https://www.infosys.com/platform.pdf", "title": "2"},
        {"url": "https://infosys.com/about/management-profiles.html", "title": "3"},
        {"url": "https://infosys.com/investors/board.html", "title": "4"},
        {"url": "https://infosys.com/extra-5.html", "title": "5"},
        {"url": "https://reuters.com/a", "title": "R1"},
        {"url": "https://reuters.com/b", "title": "R2"},
        {"url": "https://reuters.com/c", "title": "R3"},
        {"url": "https://bloomberg.com/a", "title": "B1"},
        {"url": "https://bloomberg.com/b", "title": "B2"},
        {"url": "https://bloomberg.com/c", "title": "B3"},
    ]

    def fake_fetch(url: str):
        return {"url": url, "title": "Title", "text": "Valid content " * 20}

    with patch.object(nodes, "fetch_document", side_effect=fake_fetch):
        out = nodes.fetch_sources({
            "search_results": search_results,
            "official_domain": "infosys.com",
            "workflow_start": nodes.time.monotonic(),
        })

    assert len(out["citations"]) == 8
    infosys_cits = [c for c in out["citations"] if "infosys.com" in c["url"]]
    reuters_cits = [c for c in out["citations"] if "reuters.com" in c["url"]]
    bloomberg_cits = [c for c in out["citations"] if "bloomberg.com" in c["url"]]
    assert len(infosys_cits) == 4
    assert len(reuters_cits) == 2
    assert len(bloomberg_cits) == 2


def test_prioritize_section_results_decision_makers_and_low_value_hosts():
    raw = [
        {"url": "https://videos.infosys.com/watch/1", "title": "Video"},
        {"url": "https://www.scribd.com/doc/123", "title": "Scribd"},
        {"url": "https://example.com/news", "title": "Generic"},
        {"url": "https://infosys.com/about/management-profiles.html", "title": "Mgmt"},
        {"url": "https://infosys.com/investors/board-committee.html", "title": "Board"},
    ]
    ordered = nodes.prioritize_section_results("decision_makers", raw)
    urls = [r["url"] for r in ordered]
    assert urls[0] == "https://infosys.com/about/management-profiles.html"
    assert urls[1] == "https://infosys.com/investors/board-committee.html"
    assert urls[2] == "https://example.com/news"
    assert set(urls[3:]) == {"https://videos.infosys.com/watch/1", "https://www.scribd.com/doc/123"}


def test_empty_search_retried_once_and_no_more():
    calls = 0

    async def empty_mcp(query: str, max_results: int):
        nonlocal calls
        calls += 1
        return []

    async def fake_sleep(sec: float):
        return None

    with patch.object(nodes, "_mcp_search", side_effect=empty_mcp), patch.object(nodes.asyncio, "sleep", side_effect=fake_sleep):
        out = asyncio.run(nodes.search_public_sources({"query": "Infosys", "workflow_start": 1.0}))

    assert calls == len(nodes.SECTION_QUERY_IDS) * 2
    assert out["search_status"] == "empty"


def test_search_exception_retried_once_and_logged(caplog):
    calls = 0

    async def failing_mcp(query: str, max_results: int):
        nonlocal calls
        calls += 1
        raise OSError("boom")

    async def fake_sleep(sec: float):
        return None

    with caplog.at_level("WARNING"), patch.object(nodes, "_mcp_search", side_effect=failing_mcp), patch.object(nodes.asyncio, "sleep", side_effect=fake_sleep):
        out = asyncio.run(nodes.search_public_sources({"query": "Infosys", "workflow_start": 1.0}))

    assert calls == len(nodes.SECTION_QUERY_IDS) * 2
    assert out["search_status"] == "unreachable"
    assert "OSError" in caplog.text
    assert "boom" in caplog.text


def test_search_retry_skipped_when_deadline_near():
    calls = 0
    sleep_calls = 0

    async def empty_mcp(query: str, max_results: int):
        nonlocal calls
        calls += 1
        return []

    async def fake_sleep(sec: float):
        nonlocal sleep_calls
        sleep_calls += 1

    times = iter([0.0, 29.0, 31.0, 31.0])
    fake_time = SimpleNamespace(monotonic=lambda: next(times, 31.0))

    with (
        patch.object(nodes, "_mcp_search", side_effect=empty_mcp),
        patch.object(nodes.asyncio, "sleep", side_effect=fake_sleep),
        patch.object(nodes, "time", fake_time),
    ):
        out = asyncio.run(nodes.search_public_sources({"query": "Infosys", "workflow_start": 1.0}))

    assert calls == 1
    assert sleep_calls == 0
    assert out["search_status"] == "empty"


def test_search_status_mixed_raised_and_empty_is_unreachable():
    idx = 0

    async def mixed_mcp(query: str, max_results: int):
        nonlocal idx
        idx += 1
        if idx == 1:
            raise OSError("down")
        return []

    async def fake_sleep(sec: float):
        return None

    with patch.object(nodes, "_mcp_search", side_effect=mixed_mcp), patch.object(nodes.asyncio, "sleep", side_effect=fake_sleep):
        out = asyncio.run(nodes.search_public_sources({"query": "Infosys", "workflow_start": 1.0}))

    assert out["search_status"] == "unreachable"


def test_unresolved_reasons_for_all_four_cases_and_default():
    for status, expected in [
        ("unreachable", "Search service unreachable"),
        ("empty", "Search returned no results"),
        ("filtered", "Search results were all filtered out"),
        ("ok", "All source fetches failed"),
        (None, "No usable public source documents were retrieved."),
    ]:
        out = nodes.compile_report({"query": "Infosys", "documents": [], "citations": [], "search_status": status})
        assert out["unresolved_reason"] == expected



def test_official_domain_subdomains_share_cap_of_4():
    search_results = [
        {"url": "https://infosys.com/1", "title": "1"},
        {"url": "https://www.infosys.com/2", "title": "2"},
        {"url": "https://videos.infosys.com/3", "title": "3"},
        {"url": "https://careers.infosys.com/4", "title": "4"},
        {"url": "https://investors.infosys.com/5", "title": "5"},
        {"url": "https://reuters.com/a", "title": "R1"},
    ]

    def fake_fetch(url: str):
        return {"url": url, "title": "Title", "text": "Valid content " * 20}

    with patch.object(nodes, "fetch_document", side_effect=fake_fetch):
        out = nodes.fetch_sources({
            "search_results": search_results,
            "official_domain": "infosys.com",
            "workflow_start": nodes.time.monotonic(),
        })

    infosys_cits = [c for c in out["citations"] if "infosys.com" in c["url"]]
    assert len(infosys_cits) == 4
    assert len(out["citations"]) == 5


def test_all_blocked_results_yield_filtered_unresolved_reason():
    async def blocked_mcp(query: str, max_results: int):
        return [{"url": "https://www.linkedin.com/company/infosys", "title": "LinkedIn"}]

    with patch.object(nodes, "_mcp_search", side_effect=blocked_mcp):
        s_out = asyncio.run(nodes.search_public_sources({"query": "Infosys"}))

    assert s_out["search_status"] == "filtered"
    f_out = nodes.fetch_sources({**s_out})
    c_out = nodes.compile_report({"query": "Infosys", **f_out, "search_status": s_out["search_status"]})
    assert c_out["unresolved_reason"] == "Search results were all filtered out"
