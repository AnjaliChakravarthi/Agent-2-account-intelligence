"""Offline evaluation runner for Agent 2 deterministic research workflow."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import yaml

from app.config import get_spec
from app.contracts import AgentRequest
from app.graph.build import build_graph
from app.tools.registry import validate_tool_policy

CASES_PATH = Path(__file__).with_name("cases.yaml")

_MOCK_SEARCH_RESULTS = [
    {
        "url": "https://www.example.com/about",
        "title": "About Company",
        "snippet": "Public company overview and operations.",
    }
]

_MOCK_DOCUMENT = {
    "url": "https://www.example.com/about",
    "title": "About Company",
    "text": (
        "Example Corp is a public technology company providing enterprise software "
        "and cloud infrastructure services to global customers."
    ),
    "content_type": "text/html",
    "status": 200,
}


async def _evaluate_case(case: dict) -> tuple[bool, str]:
    case_id = case["id"]
    req = AgentRequest(**case["input"])
    expected = case.get("expected", {})

    mock_search = AsyncMock(return_value=_MOCK_SEARCH_RESULTS)
    with (
        patch("app.graph.nodes._mcp_search", mock_search),
        patch("app.graph.nodes.fetch_document", return_value=_MOCK_DOCUMENT),
    ):
        graph = build_graph()
        result = await graph.ainvoke(
            {
                "query": req.query,
                "company_name": req.company_name,
                "company_website": req.company_website,
            }
        )

    if expected.get("requires_public_search") and mock_search.await_count == 0:
        return False, f"{case_id}: public search was not invoked"
    if expected.get("requires_citations") and not result.get("citations"):
        return False, f"{case_id}: no citations produced"

    return True, case_id


def main() -> int:
    spec = get_spec()
    validate_tool_policy(spec)
    assert spec.name == "Account Intelligence Agent"

    data = yaml.safe_load(CASES_PATH.read_text(encoding="utf-8"))
    cases = data.get("cases", [])
    if not cases:
        print("FAIL: no cases found in cases.yaml")
        return 1

    failures = 0
    for case in cases:
        try:
            passed, detail = asyncio.run(_evaluate_case(case))
        except (ValueError, KeyError, TypeError, AssertionError) as exc:
            passed, detail = False, f"{case.get('id', 'unknown')}: {exc}"

        if passed:
            print(f"PASS: {detail}")
        else:
            print(f"FAIL: {detail}")
            failures += 1

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
