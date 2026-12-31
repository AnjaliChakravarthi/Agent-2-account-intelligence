"""Tests for Phase 5: Track B contacts & email verification."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import main as app_main
from app.contacts import _classify_seniority, build_contacts


def _stub_ok_mx(domain: str) -> dict[str, Any]:
    return {"status": "ok", "mx_found": True, "null_mx": False, "a_or_aaaa_found": False}


def _stub_null_mx(domain: str) -> dict[str, Any]:
    return {"status": "ok", "mx_found": False, "null_mx": True, "a_or_aaaa_found": False}


def _stub_no_records(domain: str) -> dict[str, Any]:
    return {"status": "ok", "mx_found": False, "null_mx": False, "a_or_aaaa_found": False}


def _stub_timeout(domain: str) -> dict[str, Any]:
    return {"status": "error", "reason": "DNS lookup failed: Timeout"}


@pytest.mark.asyncio
async def test_verified_official_page_and_mx():
    docs = [
        {
            "url": "https://acme.com/leadership",
            "text": "Jane Doe Chief Executive Officer Read Bio Contact: jane.doe@acme.com.",
            "mailto_emails": [],
        }
    ]
    cits = [{"citation_id": "c1", "url": "https://acme.com/leadership"}]
    res = await build_contacts(
        docs, citations=cits, company_name="Acme", official_domain="acme.com", dns_lookup_fn=_stub_ok_mx
    )
    assert res["contacts_summary"] == {"Verified": 1, "Risky": 0, "Invalid": 0, "Unknown": 0}
    c = res["contacts"][0]
    assert c["name"] == "Jane Doe"
    assert c["seniority"] == "C-level"
    assert c["email"] == "jane.doe@acme.com"
    assert c["email_status"] == "Verified"
    assert c["checks"]["mx_found"] is True
    assert c["checks"]["on_official_page"] is True


@pytest.mark.asyncio
async def test_mx_alone_is_never_verified():
    # Third-party page only -> Risky even though MX exists
    docs = [
        {
            "url": "https://thirdparty.org/profile",
            "text": "John Smith Chief Executive Officer Read Bio Email: j.smith@acme.com.",
            "mailto_emails": [],
        }
    ]
    res = await build_contacts(
        docs, company_name="Acme", official_domain="acme.com", dns_lookup_fn=_stub_ok_mx
    )
    assert res["contacts"][0]["email_status"] == "Risky"
    assert res["contacts"][0]["checks"]["mx_found"] is True
    assert res["contacts"][0]["checks"]["on_official_page"] is False


@pytest.mark.asyncio
async def test_missing_official_domain_never_verified():
    docs = [
        {
            "url": "https://acme.com/team",
            "text": "Jane Doe Chief Executive Officer Read Bio Email: jane.doe@acme.com.",
            "mailto_emails": [],
        }
    ]
    res = await build_contacts(
        docs, company_name="Acme", official_domain=None, dns_lookup_fn=_stub_ok_mx
    )
    assert res["contacts"][0]["email_status"] == "Risky"
    assert _classify_seniority("Director of Engineering") == "Director"
    assert _classify_seniority("Vice President of Sales") == "VP"
    assert _classify_seniority("Engineering Manager") == "Manager"
    assert _classify_seniority("Software Engineer") == "Other"


@pytest.mark.asyncio
async def test_obfuscated_mailto_role_freemail_and_no_email():
    docs = [
        {
            "url": "https://acme.com/contact",
            "text": (
                "Bob Jones Chief Financial Officer Read Bio\n"
                "Alice Brown Chief Operating Officer Read Bio alice.brown [at] gmail [dot] com."
            ),
            "mailto_emails": ["sales@acme.com"],
        }
    ]
    res = await build_contacts(
        docs, company_name="Acme", official_domain="acme.com", dns_lookup_fn=_stub_ok_mx
    )
    by_name = {c["name"]: c for c in res["contacts"]}
    assert by_name["Bob Jones"]["email"] is None
    assert by_name["Bob Jones"]["email_status"] == "Unknown"
    assert by_name["Bob Jones"]["status_reason"] == "no email found in public sources"

    assert by_name["Alice Brown"]["email"] == "alice.brown@gmail.com"
    assert by_name["Alice Brown"]["email_status"] == "Risky"
    assert by_name["Alice Brown"]["checks"]["free_mail"] is True

    assert len(res["company_emails"]) == 1
    assert res["company_emails"][0]["email"] == "sales@acme.com"
    assert res["company_emails"][0]["email_status"] == "Risky"
    assert res["company_emails"][0]["checks"]["role_address"] is True


@pytest.mark.asyncio
async def test_invalid_null_mx_no_records_and_unknown_timeout_cutoff():
    docs = [
        {"url": "https://acme.com/1", "text": "a@nullmx.com", "mailto_emails": []},
    ]
    res_null = await build_contacts(docs, official_domain="acme.com", dns_lookup_fn=_stub_null_mx)
    assert res_null["company_emails"][0]["email_status"] == "Invalid"

    res_none = await build_contacts(docs, official_domain="acme.com", dns_lookup_fn=_stub_no_records)
    assert res_none["company_emails"][0]["email_status"] == "Invalid"

    res_to = await build_contacts(docs, official_domain="acme.com", dns_lookup_fn=_stub_timeout)
    assert res_to["company_emails"][0]["email_status"] == "Unknown"

    res_cutoff = await build_contacts(
        docs, official_domain="acme.com", run_elapsed_seconds=80.0, dns_lookup_fn=_stub_ok_mx
    )
    assert res_cutoff["company_emails"][0]["email_status"] == "Unknown"


def test_invoke_emails_not_in_answer_or_report_or_sqlite(tmp_path, monkeypatch):
    db_file = tmp_path / "test_agent2.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    from app.config import get_settings
    get_settings.cache_clear()

    from app.database import initialize_database
    initialize_database()

    class _FakeGraph:
        async def ainvoke(self, state):
            return {
                "draft": "Acme Corp is led by Jane Doe, CEO.",
                "citations": [{"citation_id": "c1", "doc_id": "d1", "url": "https://acme.com/leadership", "title": "Leadership"}],
                "confidence": 0.85,
                "needs_human": False,
                "unresolved_reason": None,
                "official_domain": "acme.com",
                "search_results": [],
                "documents": [
                    {
                        "url": "https://acme.com/leadership",
                        "title": "Leadership",
                        "text": "Jane Doe Chief Executive Officer Read Bio Email: jane.doe@acme.com.",
                        "mailto_emails": ["jane.doe@acme.com"],
                    }
                ],
                "report": {
                    "company_overview": {"claims": [{"text": "Acme Corp is a software company.", "citation_ids": ["c1"]}]},
                },
                "timings": {"search_seconds": 0.1, "fetch_seconds": 0.1, "extract_seconds": 0.1},
            }

    async def _fake_eval_gate(state, *a, **kw):
        return (
            state,
            {
                "eval_gate_passed": True,
                "pii_filter_passed": True,
                "coverage": 1.0,
            },
        )

    monkeypatch.setattr("app.contacts._default_dns_lookup", _stub_ok_mx)
    monkeypatch.setattr(app_main, "run_eval_gate", _fake_eval_gate)

    with TestClient(app_main.app) as client:
        app_main.app.state.research_graph = _FakeGraph()
        resp = client.post("/invoke", json={"query": "Research Acme Corp", "company_name": "Acme Corp"})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "jane.doe@acme.com" not in body["answer_text"]
    assert "jane.doe@acme.com" not in json.dumps(body["raw"]["report"])
    assert body["raw"]["eval"]["eval_gate_passed"] is True
    assert body["raw"]["eval"]["pii_filter_passed"] is True

    contacts = body["raw"]["contacts"]
    assert len(contacts) == 1
    assert contacts[0]["email"] == "jane.doe@acme.com"
    assert contacts[0]["email_status"] == "Verified"

    conn = sqlite3.connect(db_file)
    row = conn.execute("SELECT answer_text, raw FROM agent2_research_runs").fetchone()
    conn.close()
    assert row is not None
    saved_answer, saved_raw_str = row
    assert "jane.doe@acme.com" not in saved_answer
    assert "jane.doe@acme.com" not in saved_raw_str
    saved_raw = json.loads(saved_raw_str)
    assert "contacts" not in saved_raw
    assert "company_emails" not in saved_raw
    assert saved_raw["contacts_summary"] == {"Verified": 1, "Risky": 0, "Invalid": 0, "Unknown": 0}


@pytest.mark.asyncio
async def test_exec_page_excerpt_seniority_and_company_email_filter():
    docs = [
        {
            "url": "https://www.infosys.com/about/management-profiles.html",
            "text": (
                "Anand Swaminathan EVP & Global Head - Communications, Media & Technology Read Bio "
                "Majumdar EVP & Global Head - Services, Utilities, Resources and Energy Read Bio "
                "WHITE PAPER PLATFORM ENGINEERING Abstract "
                "Contact: investors@infosys.com"
            ),
            "mailto_emails": [],
        },
        {
            "url": "https://thirdparty.org/review",
            "text": "support@gate.com and support@distillintelligence.com",
            "mailto_emails": [],
        },
    ]
    res = await build_contacts(
        docs, company_name="Infosys", official_domain="infosys.com", dns_lookup_fn=_stub_ok_mx
    )
    names = [c["name"] for c in res["contacts"]]
    assert "Anand Swaminathan" in names
    assert all("EVP" not in n for n in names)
    assert all("Majumdar" not in n for n in names)
    assert all("WHITE PAPER" not in n for n in names)
    for c in res["contacts"]:
        assert c["seniority"] in ("C-level", "VP", "Director", "Manager", "Other")
    anand = next(c for c in res["contacts"] if c["name"] == "Anand Swaminathan")
    assert anand["seniority"] == "VP"
    assert _classify_seniority("SVP & Global Head") == "VP"

    comp_addrs = [e["email"] for e in res["company_emails"]]
    assert comp_addrs == ["investors@infosys.com"]


@pytest.mark.asyncio
async def test_cp_gurnani_rejected_by_allcaps_rule():
    docs = [
        {
            "url": "https://www.techmahindra.com/leadership",
            "text": "CP Gurnani Chief Executive Officer Read Bio",
            "mailto_emails": [],
        }
    ]
    res = await build_contacts(
        docs, company_name="Tech Mahindra", official_domain="techmahindra.com", dns_lookup_fn=_stub_ok_mx
    )
    assert res["contacts"] == []


@pytest.mark.asyncio
async def test_elapsed_over_75s_looks_up_only_official_domain():
    looked_up: list[str] = []

    def _stub(domain: str) -> dict[str, Any]:
        looked_up.append(domain)
        return _stub_ok_mx(domain)

    docs = [
        {
            "url": "https://infosys.com/contact",
            "text": "askus@infosys.com and partner@other.org",
            "mailto_emails": [],
        }
    ]
    res = await build_contacts(
        docs,
        company_name="Infosys",
        official_domain="infosys.com",
        run_elapsed_seconds=81.38,
        dns_lookup_fn=_stub,
    )
    assert looked_up == ["infosys.com"]
    by_email = {e["email"]: e for e in res["company_emails"]}
    assert by_email["askus@infosys.com"]["email_status"] == "Verified"
    assert by_email["askus@infosys.com"]["checks"]["mx_found"] is True
    assert by_email["partner@other.org"]["email_status"] == "Unknown"


@pytest.mark.asyncio
async def test_ten_plus_other_domains_still_looks_up_official_domain():
    looked_up: list[str] = []

    def _stub(domain: str) -> dict[str, Any]:
        looked_up.append(domain)
        return _stub_ok_mx(domain)

    other_emails = " ".join(f"user{i}@other{i}.org" for i in range(12))
    docs = [
        {
            "url": "https://infosys.com/contact",
            "text": f"{other_emails} askus@infosys.com",
            "mailto_emails": [],
        }
    ]
    res = await build_contacts(
        docs,
        company_name="Infosys",
        official_domain="infosys.com",
        dns_lookup_fn=_stub,
    )
    assert looked_up[0] == "infosys.com"
    assert len(looked_up) == 10
    by_email = {e["email"]: e for e in res["company_emails"]}
    assert by_email["askus@infosys.com"]["checks"]["mx_found"] is True


@pytest.mark.asyncio
async def test_official_domain_timeout_returns_unknown_without_crash():
    docs = [
        {
            "url": "https://infosys.com/contact",
            "text": "askus@infosys.com",
            "mailto_emails": [],
        }
    ]
    res = await build_contacts(
        docs,
        company_name="Infosys",
        official_domain="infosys.com",
        run_elapsed_seconds=81.38,
        dns_lookup_fn=_stub_timeout,
    )
    assert res["company_emails"][0]["email_status"] == "Unknown"
    assert "Timeout" in res["company_emails"][0]["status_reason"]
