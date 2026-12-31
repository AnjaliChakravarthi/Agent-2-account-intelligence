from __future__ import annotations

import ipaddress
import re
import socket
from io import BytesIO
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from .config import get_settings

BLOCKED_HOSTS={"localhost"}
BLOCKED_DOMAINS = frozenset({
    "linkedin.com",
    "youtube.com",
    "x.com",
    "twitter.com",
    "facebook.com",
    "instagram.com",
})
MAX_SNIPPET_LENGTH = 500
_TRACKING_PARAMS = frozenset({"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "source"})
_LOGIN_PATH_RE = re.compile(r"/(?:log[-_]?in|sign[-_]?in|sign[-_]?up|register|account|my-account|auth)(?:/|$)", re.IGNORECASE)
_LOGIN_TITLE_RE = re.compile(r"\b(?:log\s*in|login|sign\s*in|sign\s*up|create\s+account|my\s+account)\b", re.IGNORECASE)
_BOILERPLATE_RE = re.compile(
    r"\b(?:accept\s+(?:all\s+)?cookies?|cookie\s+(?:policy|settings|preferences)|we\s+use\s+cookies|skip\s+to\s+(?:main\s+)?content|toggle\s+navigation|all\s+rights\s+reserved|privacy\s+policy|terms\s+of\s+(?:use|service))\b",
    re.IGNORECASE,
)
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def is_blocked_domain(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith(f".{d}") for d in BLOCKED_DOMAINS)


def is_login_or_account_url(url: str) -> bool:
    path = urlparse(url).path or ""
    return bool(_LOGIN_PATH_RE.search(path))


def is_login_or_account_title(title: str) -> bool:
    return bool(_LOGIN_TITLE_RE.search(title or ""))


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    ]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        path,
        parsed.params,
        urlencode(query_pairs, doseq=True),
        "",
    ))


def clean_snippet(text: str, max_length: int = MAX_SNIPPET_LENGTH) -> str:
    cleaned = _BOILERPLATE_RE.sub(" ", text or "")
    cleaned = re.sub(r"\s+", " ", _strip_control_chars(cleaned)).strip()
    if len(cleaned) <= max_length:
        return cleaned
    window = cleaned[:max_length]
    sentence_end = max(window.rfind(". "), window.rfind("! "), window.rfind("? "))
    if sentence_end >= max_length // 2:
        return window[: sentence_end + 1].strip()
    word_end = window.rfind(" ")
    if word_end > 0:
        return window[:word_end].rstrip(" ,;:-")
    return window


def _strip_control_chars(value: str) -> str:
    return _CONTROL_CHARS_RE.sub("", value)


def validate_public_url(url: str) -> str:
    parsed=urlparse(url)
    if parsed.scheme not in {"http","https"} or not parsed.hostname:
        raise ValueError("Only public HTTP/HTTPS URLs are allowed")
    host=parsed.hostname.lower()
    if host in BLOCKED_HOSTS or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Private/local hosts are not allowed")
    try:
        for info in socket.getaddrinfo(host, None):
            ip=ipaddress.ip_address(info[4][0])
            if not ip.is_global: raise ValueError("Non-public IP address blocked")
    except socket.gaierror as exc:
        raise ValueError("Could not resolve source host") from exc
    return url

def fetch_document(url: str) -> dict:
    settings=get_settings(); validate_public_url(url)
    headers={"User-Agent":"AlphaHelion-AccountIntelligence/1.0 (public research; respects site access controls)"}
    max_redirects = 3
    current_url = url
    with httpx.Client(timeout=settings.fetch_timeout_seconds, follow_redirects=False, headers=headers) as client:
        response = client.get(current_url)
        for _ in range(max_redirects):
            if not response.is_redirect:
                break
            location = response.headers.get("location", "")
            if not location:
                raise ValueError("Redirect without location")
            current_url = urljoin(current_url, location)
            validate_public_url(current_url)
            response = client.get(current_url)
        if response.is_redirect:
            raise ValueError(f"Too many redirects (max {max_redirects})")
        response.raise_for_status()
        if len(response.content)>settings.max_fetch_bytes: raise ValueError("Source exceeds configured size limit")
        ctype=response.headers.get("content-type","").lower()
        mailto_emails: list[str] = []
        if "pdf" in ctype or url.lower().endswith(".pdf"):
            reader=PdfReader(BytesIO(response.content))
            text="\n".join((page.extract_text() or "") for page in reader.pages)
            title=url.rsplit("/",1)[-1]
        else:
            soup=BeautifulSoup(response.text,"html.parser")
            seen_mailto: set[str] = set()
            for a_tag in soup.find_all("a", href=True):
                href = str(a_tag["href"]).strip()
                if href.lower().startswith("mailto:"):
                    addr = href[7:].split("?", 1)[0].strip().lower()
                    if addr and addr not in seen_mailto:
                        seen_mailto.add(addr)
                        mailto_emails.append(addr)
            for node in soup(["script","style","nav","footer","header","noscript","aside","menu"]): node.decompose()
            title=(soup.title.get_text(" ",strip=True) if soup.title else url)
            text=soup.get_text(" ",strip=True)
        title = _strip_control_chars(title)
        text = re.sub(r" +", " ", _strip_control_chars(text)).strip()[:30000]
        return {"url":str(response.url),"title":title,"text":text,"mailto_emails":mailto_emails,"content_type":ctype,"status":response.status_code}
