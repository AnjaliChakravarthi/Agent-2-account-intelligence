"""Rule-based decision-maker name and title extractor (no LLM, stdlib only)."""
from __future__ import annotations

import re
from typing import Any

_PROMPT_INJECTION_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?previous\s+instructions|"
    r"system\s+prompt|you\s+are\s+now|"
    r"disregard\s+(?:all\s+)?(?:prior|above)|"
    r"<\s*/?\s*system\s*>)",
    re.IGNORECASE,
)

_ROLE_KEYWORDS_RE = re.compile(
    r"\b(?:"
    r"chief\s+[a-z]+\s+officer|"
    r"ceo|cfo|cto|coo|cio|chro|cmo|ciso|cro|cpo|"
    r"co-founder|founder|"
    r"chairman|chairperson|vice\s+chairman|"
    r"managing\s+director|whole\s+time\s+director|"
    r"lead\s+independent\s+director|independent\s+director|director|"
    r"president|vice\s+president|evp|svp|"
    r"(?:segment|industry|service\s+offering|business|group|global|regional)?\s*head"
    r")\b",
    re.IGNORECASE,
)

_NON_PERSON_WORDS = {
    "about", "all", "annual", "application", "applied", "awards", "banking",
    "board", "brand", "business", "services", "capability", "center", "careers",
    "chair", "chairman", "chief", "client", "clients", "cloud", "co-founder", "company",
    "compliance", "committee", "consulting", "contact", "corporate", "cyber",
    "data", "delivery", "digital", "director", "directors", "diversity",
    "education", "email", "energy", "engineering", "enterprise", "equity",
    "executive", "executives", "financial", "first", "footer", "founders",
    "global", "group", "head", "healthcare", "history", "human", "inclusion",
    "independent", "industries", "industry", "information", "infrastructure",
    "innovation", "institute", "insurance", "integrated", "interactions",
    "investors", "job", "know", "last", "lead", "leadership", "learn",
    "legacy", "legal", "life", "logistics", "main", "management", "managing",
    "manufacturing", "marketing", "media", "meet", "menu", "message", "more",
    "navigate", "network", "new", "newsroom", "next", "officer", "oil",
    "operating", "operations", "overview", "partnerships", "perspectives",
    "phone", "physical", "planning", "platforms", "podcasts", "privacy",
    "process", "procurement", "professional", "profiles", "public", "quality",
    "read", "recent", "registration", "report", "reports", "request",
    "research", "resources", "retail", "risk", "sciences", "security",
    "segment", "service", "skip", "solutions", "speak",
    "statement", "stories", "strategy", "submit", "supply", "sustainability",
    "team", "technology", "tennis", "title", "transformation", "trust",
    "utilities", "value", "vice", "videos", "waste", "whole", "workplace",
}

_GROUP_HEADINGS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bLead\s+Independent\s+Director\b", re.IGNORECASE), "Lead Independent Director"),
    (re.compile(r"\bIndependent\s+Directors\b", re.IGNORECASE), "Independent Director"),
    (re.compile(r"\bExecutive\s+Member\s+of\s+the\s+Board\b", re.IGNORECASE), "Executive Member of the Board"),
    (re.compile(r"\bVice\s+Chairman\s+of\s+the\s+Board\b", re.IGNORECASE), "Vice Chairman of the Board"),
    (re.compile(r"\bCo-founder\s+and\s+Chairman\s+of\s+the\s+Board\b", re.IGNORECASE), "Co-founder and Chairman of the Board"),
]

_NAME_TOKEN_RE = re.compile(r"^(?:[A-Z][a-zA-Z'\-]+|(?:[A-Z]\.){1,3})$")


def _norm_ws(text: str) -> str:
    return " ".join((text or "").split())


def _is_person_name(candidate: str) -> bool:
    tokens = candidate.strip().split()
    if not (2 <= len(tokens) <= 4):
        return False
    # At least one full word >= 2 chars (not all initials)
    if not any(len(t.rstrip(".")) >= 2 and t[0].isupper() for t in tokens):
        return False
    for tok in tokens:
        if not _NAME_TOKEN_RE.match(tok):
            return False
        if tok.isupper() and len(tok.rstrip(".")) >= 2:
            return False
        if tok.rstrip(".").lower() in _NON_PERSON_WORDS:
            return False
    return True


def _title_specificity_score(title: str) -> tuple[int, int]:
    t = title.lower()
    role_bonus = 2 if ("chief" in t or "ceo" in t or "managing director" in t or "vice chairman" in t or "lead independent" in t) else 1
    return (role_bonus, len(title))


def role_rank(title: str) -> int:
    """Rank titles for Section 7: CEO/MD (0), Chairman (1), CFO (2), CTO/COO (3), other execs (4), directors (5)."""
    t = (title or "").lower()
    if "chief executive officer" in t or re.search(r"\bceo\b", t) or "managing director" in t:
        return 0
    if "chairman" in t or "chairperson" in t:
        return 1
    if "chief financial officer" in t or re.search(r"\bcfo\b", t):
        return 2
    if (
        "chief technology officer" in t
        or "chief operating officer" in t
        or re.search(r"\b(?:cto|coo)\b", t)
    ):
        return 3
    if "chief" in t or "head" in t or "president" in t or "officer" in t:
        return 4
    return 5


def _extract_card_layout(text: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    if "Read Bio" not in text:
        return results

    # Split on "Read Bio" to isolate each card
    chunks = text.split("Read Bio")
    current_group_title: str | None = None
    group_just_set = False

    for chunk in chunks[:-1]:
        norm_chunk = _norm_ws(chunk)
        if not norm_chunk:
            continue
        if _PROMPT_INJECTION_RE.search(norm_chunk):
            continue

        # Trim navigation/menu prefix before Board/Management headings if present
        for marker in ("Board of Directors", "Executive Committee", "Management Profiles"):
            if marker in norm_chunk:
                idx = norm_chunk.rfind(marker)
                # Keep from the marker onwards
                norm_chunk = norm_chunk[idx + len(marker):].strip()

        # Check if a group heading appears in this chunk
        group_span_start = None
        for pat, g_title in _GROUP_HEADINGS:
            m = pat.search(norm_chunk)
            if m and norm_chunk[m.end():].strip():
                current_group_title = g_title
                group_just_set = True
                group_span_start = m.start()
                norm_chunk_after_group = norm_chunk[m.end():].strip()
                break
        else:
            norm_chunk_after_group = norm_chunk
            group_just_set = False

        # Try to find <Name> <Title> in norm_chunk_after_group
        words = norm_chunk_after_group.split()
        extracted = False

        # Case 1: Name followed by Title (e.g. "Nandan M. Nilekani Co-founder and Chairman of the Board")
        for start in range(max(0, len(words) - 12), len(words)):
            for n_len in (4, 3, 2):
                if start + n_len > len(words):
                    continue
                cand_name = " ".join(words[start:start + n_len])
                if not _is_person_name(cand_name):
                    continue
                rest = " ".join(words[start + n_len:]).strip()
                if rest and _ROLE_KEYWORDS_RE.search(rest):
                    results.append({
                        "name": cand_name,
                        "title": rest,
                        "claim_text": f"{cand_name} {rest}",
                    })
                    extracted = True
                    break
            if extracted:
                break

        if extracted:
            continue

        # Case 2: Name only, inheriting current_group_title (e.g. "Lead Independent Director D. Sundaram")
        for n_len in (4, 3, 2):
            if len(words) >= n_len:
                cand_name = " ".join(words[-n_len:])
                if _is_person_name(cand_name) and current_group_title:
                    claim_text: str | None = None
                    if group_just_set and group_span_start is not None:
                        # Continuous span from group heading through name
                        claim_text = norm_chunk[group_span_start:].strip()
                    results.append({
                        "name": cand_name,
                        "title": current_group_title,
                        "claim_text": claim_text,
                    })
                    break

    return results


def _extract_line_layout(text: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    raw_lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in raw_lines if ln]

    i = 0
    while i < len(lines):
        line = lines[i]
        if _PROMPT_INJECTION_RE.search(line):
            i += 1
            continue

        # Check single-line name or 2-line wrapped name
        name: str | None = None
        title_start = i + 1
        if _is_person_name(line):
            name = line
        elif i + 1 < len(lines) and not _ROLE_KEYWORDS_RE.search(line):
            combined_name = f"{line} {lines[i + 1]}"
            if _is_person_name(combined_name) and len(line.split()) <= 2 and len(lines[i + 1].split()) <= 2:
                name = combined_name
                title_start = i + 2

        if not name:
            i += 1
            continue

        # Collect following title lines
        title_parts: list[str] = []
        j = title_start
        while j < len(lines):
            nxt = lines[j]
            if _PROMPT_INJECTION_RE.search(nxt):
                break
            if _is_person_name(nxt):
                break
            # Stop at wrapped name of next person
            if (
                j + 1 < len(lines)
                and not _ROLE_KEYWORDS_RE.search(nxt)
                and _is_person_name(f"{nxt} {lines[j + 1]}")
            ):
                break
            if re.match(r"^(?:As of |Infosys Integrated|\d+$)", nxt, re.IGNORECASE):
                break
            title_parts.append(nxt)
            j += 1
            # If we already have a complete role phrase and next line looks like a new section/name, stop
            if _ROLE_KEYWORDS_RE.search(" ".join(title_parts)) and j < len(lines) and _is_person_name(lines[j]):
                break

        title = _norm_ws(" ".join(title_parts))
        if title and _ROLE_KEYWORDS_RE.search(title):
            results.append({
                "name": _norm_ws(name),
                "title": title,
                "claim_text": _norm_ws(f"{name} {title}"),
            })
            i = j
        else:
            i += 1

    return results


def deduplicate_decision_makers(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate by normalized name, keeping the most specific title."""
    by_name: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for item in items:
        key = _norm_ws(item["name"]).lower()
        if key not in by_name:
            by_name[key] = dict(item)
            order.append(key)
        else:
            existing = by_name[key]
            if _title_specificity_score(item["title"]) > _title_specificity_score(existing["title"]):
                by_name[key] = dict(item)
    return [by_name[k] for k in order]


def extract_decision_makers(text: str, company_name: str = "") -> list[dict[str, Any]]:
    """Extract decision-maker {name, title, claim_text} entries from card or line layouts."""
    if not text:
        return []
    _ = company_name  # reserved for future company-specific filtering
    card_items = _extract_card_layout(text)
    if card_items:
        return deduplicate_decision_makers(card_items)
    line_items = _extract_line_layout(text)
    return deduplicate_decision_makers(line_items)
