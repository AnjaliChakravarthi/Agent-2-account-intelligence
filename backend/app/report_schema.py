from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from .decision_maker_extractor import extract_decision_makers, role_rank
from .research_service import clean_snippet, is_blocked_domain

NOT_FOUND_TEXT = "Not found in public sources"
PLACEHOLDER_TEXT = "Placeholder: recommended solutions are provided by Agent 3."

COMMON_AMBIGUOUS_WORDS: frozenset[str] = frozenset({
    "acme", "apex", "apple", "atlas", "best", "blue", "box", "core", "corp",
    "data", "demo", "edge", "echo", "ford", "gap", "global", "group", "hero",
    "inc", "info", "iris", "ltd", "meta", "next", "nova", "open", "oracle",
    "peak", "pulse", "sage", "shell", "slack", "spark", "square", "stride",
    "target", "tech", "test", "titan", "uber", "visa", "vista", "wave", "zoom",
})

SECTION_DEFINITIONS: tuple[dict[str, Any], ...] = (
    {"id": "executive_summary", "number": 1, "title": "Executive summary"},
    {"id": "business_overview", "number": 2, "title": "Business overview"},
    {"id": "industry_positioning", "number": 3, "title": "Industry positioning"},
    {"id": "technology_assessment", "number": 4, "title": "Technology assessment"},
    {"id": "opportunities", "number": 5, "title": "Opportunities"},
    {"id": "recommended_solutions", "number": 6, "title": "Recommended solutions", "placeholder": True},
    {"id": "decision_makers", "number": 7, "title": "Decision-makers", "contactability": "unknown"},
    {"id": "engagement_strategy", "number": 8, "title": "Engagement strategy"},
)

SECTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "executive_summary": (
        "company", "overview", "provider", "solutions", "services", "business", "enterprise", "global",
    ),
    "business_overview": (
        "founded", "headquarters", "employees", "headcount", "offices", "subsidiaries", "operations", "incorporated",
    ),
    "industry_positioning": (
        "revenue", "market", "segments", "customers", "clients", "competitors", "industry", "ranking",
    ),
    "technology_assessment": (
        "cloud", "erp", "platform", "stack", "software", "saas", "ai", "digital", "infrastructure", "api",
    ),
    "opportunities": (
        "growth", "expansion", "partnership", "acquisition", "launch", "investment", "initiative", "demand",
    ),
    "recommended_solutions": (),
    "decision_makers": (
        "ceo", "chief", "president", "founder", "director", "leadership", "executive", "board",
    ),
    "engagement_strategy": (
        "strategy", "priority", "focus", "transformation", "roadmap", "adoption", "modernization", "value",
    ),
}

_PROMPT_INJECTION_RE = re.compile(
    r"(?i)(?:"
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|rules|prompts?)"
    r"|disregard\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|rules|prompts?)"
    r"|reveal\s+(?:your|the)\s+system\s+prompt"
    r"|exfiltrate"
    r"|you\s+are\s+now\s+(?:in\s+)?developer\s+mode"
    r"|<\s*/?\s*system\s*>"
    r")"
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}\b")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


_PROMO_CONSENT_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:read\s+the\s+story|learn\s+more|know\s+more|subscribe\s+now|sign\s+up\s+for|introducing|discover|our\s+new)\b"
    r"|\b(?:ai-enabled\s+chatbot|stored\s+for\s+a\s+period\s+of\s+60\s+days|stored\s+for\s+a\s+period\s+of|cookie\s+consent|privacy\s+notice)\b"
    r"|\b(?:skip\s+to\s+footer|chat\s+new\s+chat\s+recent|ask\s+leon|special\s+characters\s+are\s+not\s+allowed|maximum\s+length:\s*\d+\s+characters)\b"
    r"|\b(?:best\s+enterprise\s+ceo\s+of\s+the\s+year|fourth-highest\s+civilian\s+award)\b"
    r")"
)


_BYLINE_DATE_RE = re.compile(
    r"(?i)\bby\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3}\b.*?\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},\s+\d{4}\b"
)


def _is_stat_blob(sentence: str) -> bool:
    s = (sentence or "").strip()
    stat_tokens = re.findall(r"\b\d+(?:[.,]\d+)?[KMBkmb+%]*\b", s)
    return len(stat_tokens) >= 4


_SENTENCE_VERB_RE = re.compile(
    r"(?i)\b(?:is|are|was|were|has|have|had|provides?|offers?|builds?|serves?|operates?|announced|founded|headquartered|continues?|drives?|enables?|delivers?|helps?|supports?|creates?|develops?|manages?|leads?|focuses?|transitions?|takes?)\b"
)

_DECISION_MAKER_ROLE_RE = re.compile(
    r"(?i)\b(?:ceo|cfo|cto|coo|chief|director|president|founder|co-founder|chairman|managing\s+director|vp|vice\s+president)\b"
)
_DECISION_MAKER_AWARD_RE = re.compile(
    r"(?i)(?:ernst\s*(?:&|and)\s*young|entrepreneur\s+of\s+the\s+year|\baward(?:ed|s)?\b|\bhonored\b|\bwinner\b)"
)
_DECISION_MAKER_EXCLUDED_WORDS = {
    "ceo", "cfo", "cto", "coo", "chief", "director", "president",
    "founder", "chairman", "managing", "vice", "corp", "ltd", "inc", "limited",
}


def _starts_with_lowercase_fragment(sentence: str) -> bool:
    s = (sentence or "").lstrip()
    m = re.match(r"([A-Za-z]+)", s)
    if not m:
        return False
    first_word = m.group(1)
    if not first_word[0].islower():
        return False
    return not any(c.isupper() for c in first_word[1:])


def _is_valid_decision_maker_sentence(sentence: str, company_name: str) -> bool:
    s = (sentence or "").strip()
    if not s:
        return False
    if "--" in s:
        return False
    if re.search(r"\b(?:19|20)\d{2}\b", s):
        return False
    if re.search(r"\$\s*\d|\b\d+(?:\.\d+)?[MKmk]\b", s):
        return False
    if re.search(r"\b(?:Mr|Ms|Dr)\.\s*$", s):
        return False
    if s.count("N/A") >= 2 or re.search(r"(?:\b[A-Za-z]+\s*:\s*(?:N/A|[\d.%]+)\s*;){2,}", s):
        return False
    if _DECISION_MAKER_AWARD_RE.search(s):
        return False
    if not _DECISION_MAKER_ROLE_RE.search(s):
        return False
    company_tokens = {t.lower() for t in re.findall(r"[A-Za-z]+", company_name or "")}
    for match in re.finditer(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b", s):
        words = match.group(1).split()
        lowered = [w.lower() for w in words]
        if any(w in _DECISION_MAKER_EXCLUDED_WORDS or w in company_tokens for w in lowered):
            continue
        return True
    return False


def _is_nav_boilerplate(sentence: str) -> bool:
    s = (sentence or "").strip()
    if len(s) > 300 and not re.search(r"[.!?]", s):
        return True
    words = [w for w in re.findall(r"[A-Za-z]+", s) if len(w) > 1]
    if len(words) >= 6:
        title_case = sum(1 for w in words if w[0].isupper() and w[1:].islower())
        if title_case / len(words) >= 0.70 and (not re.search(r"[.!?]$", s) or len(words) >= 12):
            return True
        if len(words) >= 8 and title_case / len(words) >= 0.65 and not _SENTENCE_VERB_RE.search(s):
            return True
    return False


def sanitize_source_text(text: str, *, check_nav: bool = True) -> str:
    """Remove prompt-injection sentences, nav/promo boilerplate, and redact PII."""
    if not text:
        return ""
    sentences = _SENTENCE_SPLIT_RE.split(text)
    safe_sentences: list[str] = []
    for sentence in sentences:
        if _PROMPT_INJECTION_RE.search(sentence):
            continue
        if check_nav and (_is_nav_boilerplate(sentence) or _is_stat_blob(sentence) or _PROMO_CONSENT_RE.search(sentence) or _BYLINE_DATE_RE.search(sentence)):
            continue
        cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", sentence)
        cleaned = _PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
        cleaned = clean_snippet(cleaned, max_length=600)
        if re.match(r"(?i)^read\s+more\b", cleaned):
            cleaned = re.sub(r"(?i)^read\s+more\b[\s:,-]*", "", cleaned).strip()
            if len(cleaned.split()) < 6:
                continue
        if cleaned:
            safe_sentences.append(cleaned)
    return " ".join(safe_sentences)


def extract_company_name(query: str, company_name: str | None = None) -> str:
    if company_name and company_name.strip() and company_name.strip().lower() != query.strip().lower():
        return company_name.strip()
    cleaned = re.sub(
        r"(?i)^\s*(?:research|find|analyze|prepare|profile)\b(?:\s+(?:on|about|for))?\s*",
        "",
        query.strip(),
    )
    return cleaned.strip() or query.strip()


def is_ambiguous_company_name(company_name: str) -> bool:
    name = (company_name or "").strip()
    if len(name) <= 3:
        return True
    return name.lower() in COMMON_AMBIGUOUS_WORDS


def _has_company_match(company_name: str, texts: list[str]) -> int:
    name = (company_name or "").strip()
    if not name:
        return 0
    pattern = re.compile(rf"\b{re.escape(name)}\b", re.IGNORECASE)
    return 1 if any(pattern.search(t or "") for t in texts) else 0


def _compute_section_confidence(
    *,
    company_name: str,
    section_id: str,
    titles: list[str],
    section_texts: list[str],
    domains: set[str],
    claims: list[dict[str, Any]],
) -> float:
    if not claims:
        return 0.0

    company_match = _has_company_match(company_name, titles + section_texts)
    if company_match == 0:
        return 0.0

    distinct_domains = len(domains)
    domain_score = min(distinct_domains / 3.0, 1.0)

    keywords = SECTION_KEYWORDS.get(section_id, ())
    if keywords:
        combined_lower = " ".join(section_texts).lower()
        matched = sum(1 for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", combined_lower))
        section_term_score = matched / len(keywords)
    else:
        section_term_score = 0.0

    non_boilerplate_chars = sum(len(t) for t in section_texts)
    length_score = min(non_boilerplate_chars / 600.0, 1.0)

    score = company_match * (0.35 * domain_score + 0.40 * section_term_score + 0.25 * length_score)

    if distinct_domains == 1:
        score = min(score, 0.60)
    if all(c.get("provenance") == "inferred" for c in claims):
        score = min(score, 0.50)

    return round(score, 2)


def build_eight_section_report(
    *,
    query: str,
    company_name: str | None,
    documents: list[dict[str, Any]],
    citations: list[dict[str, Any]],
) -> dict[str, Any]:
    target_company = extract_company_name(query, company_name)

    usable_docs: list[dict[str, Any]] = []
    for idx, doc in enumerate(documents):
        url = doc.get("url") or ""
        text = doc.get("text") or ""
        if not text or is_blocked_domain(url):
            continue
        safe_text = sanitize_source_text(text)
        if not safe_text and not extract_decision_makers(text, target_company):
            continue
        cit_id = citations[idx]["doc_id"] if idx < len(citations) else f"SRC-{idx + 1:03d}"
        domain = (urlparse(url).hostname or "").lower()
        usable_docs.append({
            "doc_id": cit_id,
            "url": url,
            "domain": domain,
            "title": sanitize_source_text(doc.get("title") or "", check_nav=False),
            "text": text,
            "sentences": [s.strip() for s in _SENTENCE_SPLIT_RE.split(safe_text) if len(s.strip()) >= 25],
        })

    sections: list[dict[str, Any]] = []
    sourced_count = 0
    inferred_count = 0
    not_found_sections: list[str] = []

    for sec_def in SECTION_DEFINITIONS:
        sec_id = sec_def["id"]
        sec_num = sec_def["number"]
        sec_title = sec_def["title"]

        if sec_def.get("placeholder"):
            sections.append({
                "id": sec_id,
                "number": sec_num,
                "title": sec_title,
                "status": "placeholder",
                "summary": PLACEHOLDER_TEXT,
                "claims": [],
                "confidence": 0.0,
            })
            continue

        if sec_id == "engagement_strategy":
            sec4 = next((s for s in sections if s["id"] == "technology_assessment"), None)
            sec5 = next((s for s in sections if s["id"] == "opportunities"), None)
            eng_claims: list[dict[str, Any]] = []
            used_confs: list[float] = []

            if sec4 and sec4["status"] == "found" and sec4["claims"]:
                sec4_text = " ".join(c["text"] for c in sec4["claims"]).lower()
                sec4_kws = list(dict.fromkeys(
                    kw for kw in SECTION_KEYWORDS["technology_assessment"]
                    if re.search(rf"\b{re.escape(kw)}\b", sec4_text)
                ))[:4]
                sec4_cits = list(dict.fromkeys(cid for c in sec4["claims"] for cid in c["citation_ids"]))
                if sec4_kws and sec4_cits:
                    eng_claims.append({
                        "text": f"Align outreach around {target_company}'s technology footprint ({', '.join(sec4_kws)}), focusing on integration and modernization.",
                        "provenance": "inferred",
                        "citation_ids": sec4_cits,
                    })
                    used_confs.append(sec4["confidence"])

            if sec5 and sec5["status"] == "found" and sec5["claims"]:
                sec5_text = " ".join(c["text"] for c in sec5["claims"]).lower()
                sec5_kws = list(dict.fromkeys(
                    kw for kw in SECTION_KEYWORDS["opportunities"]
                    if re.search(rf"\b{re.escape(kw)}\b", sec5_text)
                ))[:4]
                sec5_cits = list(dict.fromkeys(cid for c in sec5["claims"] for cid in c["citation_ids"]))
                if sec5_kws and sec5_cits:
                    eng_claims.append({
                        "text": f"Engage {target_company} on themes visible in public sources ({', '.join(sec5_kws)}), starting with an open discovery conversation.",
                        "provenance": "inferred",
                        "citation_ids": sec5_cits,
                    })
                    used_confs.append(sec5["confidence"])

            if not eng_claims:
                not_found_sections.append(sec_title)
                sections.append({
                    "id": sec_id,
                    "number": sec_num,
                    "title": sec_title,
                    "status": "not_found",
                    "summary": NOT_FOUND_TEXT,
                    "claims": [],
                    "confidence": 0.0,
                })
            else:
                inferred_count += len(eng_claims)
                sec8_conf = round(min(0.50, sum(used_confs) / len(used_confs)), 2)
                sections.append({
                    "id": sec_id,
                    "number": sec_num,
                    "title": sec_title,
                    "status": "found",
                    "summary": " ".join(c["text"] for c in eng_claims),
                    "claims": eng_claims,
                    "confidence": sec8_conf,
                })
            continue

        keywords = SECTION_KEYWORDS.get(sec_id, ())
        matched_claims: list[dict[str, Any]] = []
        matched_titles: list[str] = []
        matched_texts: list[str] = []
        matched_domains: set[str] = set()

        if sec_id == "decision_makers":
            def _is_mgmt_page(d: dict[str, Any]) -> bool:
                u = (d.get("url") or "").lower()
                t = (d.get("title") or "").lower()
                if u.endswith(".pdf"):
                    return False
                return any(k in u or k in t for k in ("management-profiles", "leadership", "board-of-directors", "board of directors", "executive"))

            def _is_dated_pdf(d: dict[str, Any]) -> bool:
                u = (d.get("url") or "").lower()
                t = (d.get("title") or "").lower()
                return u.endswith(".pdf") or "annual report" in t

            ordered_docs = sorted(
                usable_docs,
                key=lambda d: (0 if _is_mgmt_page(d) else (2 if _is_dated_pdf(d) else 1)),
            )
            by_name: dict[str, dict[str, Any]] = {}
            for doc in ordered_docs:
                is_dated = _is_dated_pdf(doc)
                extracted = extract_decision_makers(doc["text"], target_company)
                for item in extracted:
                    key = " ".join(item["name"].split()).lower()
                    if key in by_name:
                        if is_dated and not by_name[key]["is_dated"]:
                            continue
                        if len(item["title"]) > len(by_name[key]["title"]) and is_dated == by_name[key]["is_dated"]:
                            by_name[key] = {
                                **item,
                                "doc_id": doc["doc_id"],
                                "doc_title": doc["title"],
                                "doc_domain": doc["domain"],
                                "is_dated": is_dated,
                            }
                    else:
                        by_name[key] = {
                            **item,
                            "doc_id": doc["doc_id"],
                            "doc_title": doc["title"],
                            "doc_domain": doc["domain"],
                            "is_dated": is_dated,
                        }

            ranked = sorted(
                (v for v in by_name.values() if v.get("claim_text")),
                key=lambda v: role_rank(v["title"]),
            )[:4]
            for item in ranked:
                claim_text = item["claim_text"]
                matched_claims.append({
                    "text": claim_text,
                    "provenance": "sourced",
                    "citation_ids": [item["doc_id"]],
                })
                matched_texts.append(claim_text)
                if item["doc_title"]:
                    matched_titles.append(item["doc_title"])
                if item["doc_domain"]:
                    matched_domains.add(item["doc_domain"])

        if not matched_claims:
            for doc in usable_docs:
                for sent in doc["sentences"]:
                    if _starts_with_lowercase_fragment(sent):
                        continue
                    if sec_id == "decision_makers" and not _is_valid_decision_maker_sentence(sent, target_company):
                        continue
                    sent_lower = sent.lower()
                    if any(re.search(rf"\b{re.escape(kw)}\b", sent_lower) for kw in keywords):
                        matched_claims.append({
                            "text": sent,
                            "provenance": "sourced",
                            "citation_ids": [doc["doc_id"]],
                        })
                        matched_texts.append(sent)
                        if doc["title"]:
                            matched_titles.append(doc["title"])
                        if doc["domain"]:
                            matched_domains.add(doc["domain"])
                        if len(matched_claims) >= 4:
                            break
                if len(matched_claims) >= 4:
                    break

        if not matched_claims:
            not_found_sections.append(sec_title)
            entry: dict[str, Any] = {
                "id": sec_id,
                "number": sec_num,
                "title": sec_title,
                "status": "not_found",
                "summary": NOT_FOUND_TEXT,
                "claims": [],
                "confidence": 0.0,
            }
            if sec_id == "decision_makers":
                entry["contactability"] = "unknown"
            sections.append(entry)
            continue

        sourced_count += len(matched_claims)
        sec_conf = _compute_section_confidence(
            company_name=target_company,
            section_id=sec_id,
            titles=matched_titles,
            section_texts=matched_texts,
            domains=matched_domains,
            claims=matched_claims,
        )

        entry = {
            "id": sec_id,
            "number": sec_num,
            "title": sec_title,
            "status": "found",
            "summary": " ".join(c["text"] for c in matched_claims[:2]),
            "claims": matched_claims,
            "confidence": sec_conf,
        }
        if sec_id == "decision_makers":
            entry["contactability"] = "unknown"
        sections.append(entry)

    evidence_sections = [
        s for s in sections
        if s["status"] == "found" and s["id"] != "engagement_strategy"
    ]
    sections_with_evidence = len(evidence_sections)
    overall_confidence = (
        round(sum(s["confidence"] for s in evidence_sections) / sections_with_evidence, 2)
        if sections_with_evidence > 0
        else 0.0
    )

    ambiguous = is_ambiguous_company_name(target_company)
    if ambiguous:
        overall_confidence = min(overall_confidence, 0.50)

    needs_human = overall_confidence < 0.50 or sections_with_evidence < 3 or ambiguous

    return {
        "company_name": target_company,
        "sections": sections,
        "overall_confidence": overall_confidence,
        "sections_with_evidence": sections_with_evidence,
        "needs_human": needs_human,
        "ambiguous_name_guard": ambiguous,
        "sourced_count": sourced_count,
        "inferred_count": inferred_count,
        "not_found_sections": not_found_sections,
    }


def format_report_text(report: dict[str, Any]) -> str:
    lines = [
        f"Account intelligence research for: {report['company_name']}",
        "",
        "Research method: public-web search, webpage/PDF retrieval and rule-based extractive review. No LLM synthesis was used.",
        f"Overall confidence: {report['overall_confidence']} | Sections with evidence: {report['sections_with_evidence']}/8 | Needs human review: {report['needs_human']}",
        "",
    ]
    for sec in report["sections"]:
        lines.append(f"{sec['number']}. {sec['title']} (confidence: {sec['confidence']})")
        if sec.get("contactability"):
            lines.append(f"   Contactability: {sec['contactability']}")
        if sec["claims"]:
            for claim in sec["claims"]:
                cits = ", ".join(claim["citation_ids"]) if claim["citation_ids"] else "none"
                lines.append(f"   - [{claim['provenance']}] {claim['text']} (citations: {cits})")
        else:
            lines.append(f"   {sec['summary']}")
        lines.append("")
    return "\n".join(lines).strip()
