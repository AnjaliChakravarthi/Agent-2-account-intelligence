"""Extractive contact & email verification module (Phase 5: Track B)."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

import dns.exception
import dns.resolver

from app.decision_maker_extractor import extract_decision_makers

logger = logging.getLogger(__name__)

_EMAIL_PLAIN_RE = re.compile(
    r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
)
_EMAIL_OBFUSCATED_RE = re.compile(
    r"\b([A-Za-z0-9._%+\-]+)\s*(?:\[at\]|\(at\))\s*([A-Za-z0-9.\-]+(?:\s*(?:\[dot\]|\(dot\))\s*[A-Za-z0-9.\-]+)+)\b",
    re.IGNORECASE,
)
_SYNTAX_RE = re.compile(
    r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$"
)

_FREE_MAIL_DOMAINS = frozenset({
    "gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "live.com",
    "icloud.com", "aol.com", "protonmail.com", "proton.me", "mail.com",
    "ymail.com", "gmx.com", "zoho.com",
})

_ROLE_PREFIXES = frozenset({
    "info", "sales", "contact", "support", "hello", "admin", "office",
    "help", "team", "hr", "careers", "jobs", "press", "media", "marketing",
    "billing", "accounts", "legal", "privacy", "security", "noreply",
    "no-reply", "webmaster", "enquiries", "inquiries", "feedback",
})

_DNS_TIMEOUT_SECONDS = 3.0
_DNS_TOTAL_BUDGET_SECONDS = 15.0
_MAX_DNS_DOMAINS = 10
_RUN_ELAPSED_CUTOFF_SECONDS = 75.0


def _strip_www(host: str) -> str:
    h = (host or "").strip().lower()
    return h.removeprefix("www.")


def _url_host(url: str) -> str:
    try:
        return _strip_www(urlparse(url).hostname or "")
    except ValueError:
        return ""


def _classify_seniority(title: str) -> str:
    t = (title or "").lower()
    if any(k in t for k in ("vice president", "vp ", " vp", "svp", "evp", "avp")):
        return "VP"
    if re.search(r"\b(ceo|cfo|coo|cto|cio|cmo|cpo|cro|ciso|president|founder|co-founder|chairman|chairperson)\b", t) or any(
        k in t for k in ("chief ", "managing director")
    ):
        return "C-level"
    if "director" in t:
        return "Director"
    if "manager" in t or "head of" in t:
        return "Manager"
    return "Other"


def _extract_literal_emails(doc: dict[str, Any]) -> list[str]:
    """Extract literal emails from doc['mailto_emails'] and doc['text'] (plain, [at], [dot])."""
    found: list[str] = []
    seen: set[str] = set()

    def _add(raw_addr: str) -> None:
        addr = raw_addr.strip().strip(".,;:()[]<>\"'").lower()
        if addr and addr not in seen:
            seen.add(addr)
            found.append(addr)

    for m in doc.get("mailto_emails") or []:
        _add(str(m))

    text = doc.get("text") or ""
    for match in _EMAIL_PLAIN_RE.finditer(text):
        _add(match.group(0))

    for match in _EMAIL_OBFUSCATED_RE.finditer(text):
        local = match.group(1)
        domain = re.sub(r"\s*(?:\[dot\]|\(dot\))\s*", ".", match.group(2), flags=re.IGNORECASE)
        _add(f"{local}@{domain}")

    return found


def _match_email_to_person(email: str, people: list[dict[str, Any]]) -> int | None:
    """Return index of the single matching person, or None if 0 or >1 match."""
    local = email.split("@", 1)[0].lower()
    tokens = [t for t in re.split(r"[._\-+]+", local) if t]
    if not tokens:
        return None

    matches: list[int] = []
    for idx, person in enumerate(people):
        parts = [p.lower() for p in re.split(r"\s+", person["name"].strip()) if p]
        if len(parts) < 2:
            continue
        first, last = parts[0], parts[-1]
        # Full name match (e.g. first.last, first_last, firstlast)
        full_joined = "".join(parts)
        if (first in tokens and last in tokens) or local == full_joined or local == f"{first}{last}":
            matches.append(idx)
            continue
        # Surname + initial (e.g. j.smith, jsmith, smithj)
        initial = first[0]
        if (
            (last in tokens and initial in tokens)
            or local == f"{initial}{last}"
            or local == f"{last}{initial}"
        ):
            matches.append(idx)

    return matches[0] if len(matches) == 1 else None


def _default_dns_lookup(domain: str) -> dict[str, Any]:
    """Synchronous dnspython lookup for MX and A/AAAA with 3s timeout."""
    resolver = dns.resolver.Resolver()
    resolver.timeout = _DNS_TIMEOUT_SECONDS
    resolver.lifetime = _DNS_TIMEOUT_SECONDS

    mx_found = False
    null_mx = False
    a_or_aaaa_found = False

    try:
        mx_answers = resolver.resolve(domain, "MX")
        for rdata in mx_answers:
            exchange = str(rdata.exchange).strip()
            if exchange == "." or exchange == "":
                null_mx = True
            else:
                mx_found = True
        if null_mx and not mx_found:
            return {"status": "ok", "mx_found": False, "null_mx": True, "a_or_aaaa_found": False}
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        pass
    except (dns.exception.Timeout, dns.resolver.NoNameservers, dns.exception.DNSException) as exc:
        return {"status": "error", "reason": f"DNS lookup failed: {type(exc).__name__}"}

    if not mx_found:
        for rtype in ("A", "AAAA"):
            try:
                ans = resolver.resolve(domain, rtype)
                if len(ans) > 0:
                    a_or_aaaa_found = True
                    break
            except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
                continue
            except (dns.exception.Timeout, dns.resolver.NoNameservers, dns.exception.DNSException) as exc:
                return {"status": "error", "reason": f"DNS lookup failed: {type(exc).__name__}"}

    return {
        "status": "ok",
        "mx_found": mx_found,
        "null_mx": null_mx,
        "a_or_aaaa_found": a_or_aaaa_found,
    }


def _evaluate_email(
    email: str,
    official_domain: str | None,
    on_official_page: bool,
    dns_info: dict[str, Any] | None,
) -> tuple[str, str, dict[str, bool]]:
    syntax_ok = bool(_SYNTAX_RE.match(email))
    domain = email.split("@", 1)[1].lower() if "@" in email else ""
    local = email.split("@", 1)[0].lower() if "@" in email else ""
    norm_official = _strip_www(official_domain) if official_domain else ""
    domain_matches = bool(norm_official and domain == norm_official)
    free_mail = domain in _FREE_MAIL_DOMAINS
    role_address = local in _ROLE_PREFIXES

    checks = {
        "syntax": syntax_ok,
        "domain_matches_company": domain_matches,
        "mx_found": bool(dns_info and dns_info.get("mx_found")),
        "on_official_page": on_official_page,
        "free_mail": free_mail,
        "role_address": role_address,
    }

    if not syntax_ok:
        return "Invalid", "invalid email syntax", checks

    if dns_info is None:
        return "Unknown", "DNS lookup skipped", checks

    if dns_info.get("status") != "ok":
        return "Unknown", dns_info.get("reason", "DNS timeout or error"), checks

    if dns_info.get("null_mx"):
        return "Invalid", "null MX record", checks

    if not dns_info.get("mx_found") and not dns_info.get("a_or_aaaa_found"):
        return "Invalid", "no MX and no A/AAAA records", checks

    if domain_matches and checks["mx_found"] and on_official_page and not free_mail and not role_address:
        return "Verified", "syntax, MX, official domain, and official page evidence", checks

    if free_mail:
        return "Risky", "free-mail domain", checks
    if role_address:
        return "Risky", "role-based address", checks
    if not on_official_page:
        return "Risky", "no official-page evidence", checks
    if not domain_matches:
        return "Risky", "domain does not match official domain", checks
    return "Risky", "MX not found (A/AAAA fallback only)", checks


async def build_contacts(
    documents: list[dict[str, Any]],
    citations: list[dict[str, Any]] | None = None,
    company_name: str = "",
    official_domain: str | None = None,
    run_elapsed_seconds: float = 0.0,
    dns_lookup_fn: Callable[[str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Extract people and literal emails from documents and verify email domains."""
    url_to_cid: dict[str, str] = {}
    for cit in citations or []:
        u = cit.get("url")
        cid = cit.get("citation_id")
        if u and cid:
            url_to_cid[u] = cid

    # 1. Extract and deduplicate people across all documents
    people_map: dict[str, dict[str, Any]] = {}
    for doc in documents:
        url = doc.get("url") or ""
        text = doc.get("text") or ""
        if not text:
            continue
        extracted = extract_decision_makers(text, company_name=company_name)
        for item in extracted:
            name = (item.get("name") or "").strip()
            title = (item.get("title") or "").strip()
            if not name:
                continue
            key = name.lower()
            cid = url_to_cid.get(url)
            if key not in people_map:
                people_map[key] = {
                    "name": name,
                    "title": title,
                    "seniority": _classify_seniority(title),
                    "citation_ids": [cid] if cid else [],
                    "source_urls": [url] if url else [],
                }
            else:
                if len(title) > len(people_map[key]["title"]):
                    people_map[key]["title"] = title
                    people_map[key]["seniority"] = _classify_seniority(title)
                if cid and cid not in people_map[key]["citation_ids"]:
                    people_map[key]["citation_ids"].append(cid)
                if url and url not in people_map[key]["source_urls"]:
                    people_map[key]["source_urls"].append(url)

    people = list(people_map.values())

    # 2. Extract literal emails and track their source URLs/citations
    norm_official = _strip_www(official_domain) if official_domain else ""
    email_sources: dict[str, dict[str, Any]] = {}
    for doc in documents:
        url = doc.get("url") or ""
        cid = url_to_cid.get(url)
        is_official = bool(norm_official and _url_host(url) == norm_official)
        for addr in _extract_literal_emails(doc):
            if addr not in email_sources:
                email_sources[addr] = {
                    "citation_ids": [cid] if cid else [],
                    "source_urls": [url] if url else [],
                    "on_official_page": is_official,
                }
            else:
                if cid and cid not in email_sources[addr]["citation_ids"]:
                    email_sources[addr]["citation_ids"].append(cid)
                if url and url not in email_sources[addr]["source_urls"]:
                    email_sources[addr]["source_urls"].append(url)
                if is_official:
                    email_sources[addr]["on_official_page"] = True

    # 3. Match emails to people (only if unambiguous)
    person_email: dict[int, str] = {}
    unmatched_emails: list[str] = []
    for addr in email_sources:
        matched_idx = _match_email_to_person(addr, people)
        if matched_idx is not None and matched_idx not in person_email:
            person_email[matched_idx] = addr
        else:
            unmatched_emails.append(addr)

    # 4. Filter kept company_emails and order DNS lookup domains
    kept_unmatched_emails: list[str] = []
    for addr in unmatched_emails:
        src = email_sources[addr]
        domain = addr.split("@", 1)[1].lower() if "@" in addr else ""
        domain_matches = bool(norm_official and domain == norm_official)
        if domain_matches or src["on_official_page"]:
            kept_unmatched_emails.append(addr)

    ordered_domains: list[str] = []
    seen_domains: set[str] = set()

    def _add_domain(d: str) -> None:
        if d and d not in seen_domains:
            seen_domains.add(d)
            ordered_domains.append(d)

    if norm_official:
        _add_domain(norm_official)
    for addr in person_email.values():
        if _SYNTAX_RE.match(addr):
            _add_domain(addr.split("@", 1)[1].lower())
    for addr in kept_unmatched_emails:
        if _SYNTAX_RE.match(addr):
            _add_domain(addr.split("@", 1)[1].lower())

    # DNS lookups (max 10 domains, 3s DNS timeout / 5s hard timeout, 15s total budget;
    # past 75s only official_domain is looked up)
    lookup_fn = dns_lookup_fn or _default_dns_lookup
    dns_cache: dict[str, dict[str, Any] | None] = {}
    if run_elapsed_seconds > _RUN_ELAPSED_CUTOFF_SECONDS:
        if norm_official and norm_official in seen_domains:
            try:
                dns_cache[norm_official] = await asyncio.wait_for(
                    asyncio.to_thread(lookup_fn, norm_official), timeout=5.0
                )
            except TimeoutError:
                dns_cache[norm_official] = {"status": "error", "reason": "DNS lookup timed out"}
            except Exception as exc:  # noqa: BLE001
                dns_cache[norm_official] = {"status": "error", "reason": f"DNS lookup error: {type(exc).__name__}"}
    else:
        dns_start = time.monotonic()
        for domain in ordered_domains:
            if len(dns_cache) >= _MAX_DNS_DOMAINS:
                dns_cache[domain] = None
                continue
            if (time.monotonic() - dns_start) >= _DNS_TOTAL_BUDGET_SECONDS:
                dns_cache[domain] = None
                continue
            try:
                dns_cache[domain] = await asyncio.wait_for(
                    asyncio.to_thread(lookup_fn, domain), timeout=5.0
                )
            except TimeoutError:
                dns_cache[domain] = {"status": "error", "reason": "DNS lookup timed out"}
            except Exception as exc:  # noqa: BLE001
                dns_cache[domain] = {"status": "error", "reason": f"DNS lookup error: {type(exc).__name__}"}

    # 5. Build contacts & company_emails
    contacts: list[dict[str, Any]] = []
    summary = {"Verified": 0, "Risky": 0, "Invalid": 0, "Unknown": 0}

    for idx, person in enumerate(people):
        addr = person_email.get(idx)
        if addr is None:
            status = "Unknown"
            reason = "no email found in public sources"
            checks = {
                "syntax": False,
                "domain_matches_company": False,
                "mx_found": False,
                "on_official_page": False,
                "free_mail": False,
                "role_address": False,
            }
            cids = person["citation_ids"]
            urls = person["source_urls"]
        else:
            src = email_sources[addr]
            domain = addr.split("@", 1)[1].lower() if "@" in addr else ""
            dns_info = dns_cache.get(domain)
            status, reason, checks = _evaluate_email(
                addr, official_domain, src["on_official_page"], dns_info
            )
            cids = list(dict.fromkeys(person["citation_ids"] + src["citation_ids"]))
            urls = list(dict.fromkeys(person["source_urls"] + src["source_urls"]))

        summary[status] += 1
        contacts.append({
            "name": person["name"],
            "title": person["title"],
            "seniority": person["seniority"],
            "email": addr,
            "email_status": status,
            "status_reason": reason,
            "checks": checks,
            "citation_ids": cids,
            "source_urls": urls,
        })

    company_emails: list[dict[str, Any]] = []
    for addr in kept_unmatched_emails:
        src = email_sources[addr]
        domain = addr.split("@", 1)[1].lower() if "@" in addr else ""
        dns_info = dns_cache.get(domain)
        status, reason, checks = _evaluate_email(
            addr, official_domain, src["on_official_page"], dns_info
        )
        summary[status] += 1
        company_emails.append({
            "name": None,
            "title": None,
            "seniority": None,
            "email": addr,
            "email_status": status,
            "status_reason": reason,
            "checks": checks,
            "citation_ids": src["citation_ids"],
            "source_urls": src["source_urls"],
        })

    return {
        "contacts": contacts,
        "company_emails": company_emails,
        "contacts_summary": summary,
    }
