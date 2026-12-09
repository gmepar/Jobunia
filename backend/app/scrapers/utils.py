"""Shared text extraction, normalization, and language detection utilities for scrapers."""

import re
from urllib.parse import urlparse

# Matches standard email addresses cleanly even when followed by sentence punctuation.
EMAIL_PATTERN = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@"
    r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![A-Za-z0-9_-])"
)
MAILTO_PATTERN = re.compile(r"mailto:([^?\"'\s<>]+)", re.IGNORECASE)
GEORGIAN_CHAR_PATTERN = re.compile(r"[\u10A0-\u10FF]")
LATIN_CHAR_PATTERN = re.compile(r"[A-Za-z]")

JOB_BOARD_DOMAINS: frozenset[str] = frozenset(
    {
        "jobs.ge",
        "hr.ge",
        "ss.ge",
        "dasaqmeba.ge",
        "myjobs.ge",
    }
)

IGNORED_EMAIL_DOMAINS: frozenset[str] = JOB_BOARD_DOMAINS | frozenset(
    {
        "example.com",
        "example.org",
        "example.net",
        "test.com",
        "localhost",
        "sentry.io",
        "wixpress.com",
        "cloudflare.com",
        "w3.org",
    }
)

FREE_EMAIL_DOMAINS: frozenset[str] = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "icloud.com",
        "me.com",
        "mail.ru",
        "inbox.ru",
        "bk.ru",
        "list.ru",
        "yandex.ru",
        "yandex.com",
        "proton.me",
        "protonmail.com",
        "aol.com",
    }
)

IGNORED_EMAIL_LOCAL_PARTS: frozenset[str] = frozenset(
    {
        "noreply",
        "no-reply",
        "no_reply",
        "donotreply",
        "do-not-reply",
        "mailer-daemon",
        "postmaster",
        "webmaster",
        "abuse",
        "privacy",
        "unsubscribe",
        "bounce",
        "support",
    }
)

ASSET_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".svg",
        ".webp",
        ".ico",
        ".css",
        ".js",
        ".woff",
        ".woff2",
    }
)

PREFERRED_RECRUITING_TOKENS: tuple[str, ...] = (
    "hr",
    "career",
    "careers",
    "jobs",
    "job",
    "recruit",
    "recruiting",
    "talent",
    "vacancy",
    "vacancies",
    "cv",
    "hiring",
    "people",
)

COMPANY_LEGAL_TOKENS: frozenset[str] = frozenset(
    {
        "llc",
        "ltd",
        "jsc",
        "inc",
        "corp",
        "gmbh",
        "lp",
        "llp",
        "შპს",
        "სს",
        "ააიპ",
    }
)


def _is_valid_application_email(email: str) -> bool:
    """Return True if an extracted email looks like a real employer application address."""
    cleaned = email.strip().lower().rstrip(".,;:")
    if "@" not in cleaned or ".." in cleaned:
        return False

    local_part, _, domain = cleaned.partition("@")
    if not local_part or not domain or "." not in domain:
        return False

    if any(cleaned.endswith(ext) for ext in ASSET_EXTENSIONS):
        return False

    if local_part in IGNORED_EMAIL_LOCAL_PARTS:
        return False

    normalized_domain = domain.removeprefix("www.")
    if normalized_domain in IGNORED_EMAIL_DOMAINS:
        return False

    return not any(normalized_domain.endswith(f".{blocked}") for blocked in IGNORED_EMAIL_DOMAINS)


def extract_email(text: str, html: str | None = None) -> str | None:
    """Extract the most suitable employer application email from text or raw HTML.

    Prefers recruiting/HR mailboxes (e.g., ``hr@``, ``careers@``, ``cv@``) when multiple
    valid emails are present and ignores generic no-reply, placeholder, or board emails.
    """
    candidates: list[str] = []

    if html:
        for match in MAILTO_PATTERN.findall(html):
            candidates.append(match.strip().lower().rstrip(".,;:"))

    for match in MAILTO_PATTERN.findall(text):
        candidates.append(match.strip().lower().rstrip(".,;:"))

    for match in EMAIL_PATTERN.findall(text):
        candidates.append(match.strip().lower().rstrip(".,;:"))

    if html:
        for match in EMAIL_PATTERN.findall(html):
            candidates.append(match.strip().lower().rstrip(".,;:"))

    seen: set[str] = set()
    valid_emails: list[str] = []
    for candidate in candidates:
        if candidate not in seen and _is_valid_application_email(candidate):
            seen.add(candidate)
            valid_emails.append(candidate)

    if not valid_emails:
        return None

    for email in valid_emails:
        local_part = email.partition("@")[0]
        if any(token in local_part for token in PREFERRED_RECRUITING_TOKENS):
            return email

    return valid_emails[0]


def _normalize_host(raw_host: str | None) -> str | None:
    """Normalize a hostname and filter out job-board or free-webmail domains."""
    if not raw_host:
        return None
    host = raw_host.strip().lower().split(":")[0].removeprefix("www.")
    if not host or "." not in host:
        return None
    if host in JOB_BOARD_DOMAINS or host in FREE_EMAIL_DOMAINS or host in IGNORED_EMAIL_DOMAINS:
        return None
    if any(host.endswith(f".{board}") for board in JOB_BOARD_DOMAINS):
        return None
    return host


def extract_company_domain(email: str | None = None, url: str | None = None) -> str | None:
    """Derive a normalized company domain from an application email or company URL.

    Free webmail domains (such as ``gmail.com``) and job-board domains (``jobs.ge``,
    ``hr.ge``) return ``None`` so unrelated employers are never conflated.
    """
    if email and "@" in email:
        email_domain = _normalize_host(email.strip().lower().partition("@")[2])
        if email_domain:
            return email_domain

    if url:
        candidate_url = url.strip()
        if "://" not in candidate_url:
            candidate_url = f"https://{candidate_url}"
        parsed = urlparse(candidate_url)
        url_domain = _normalize_host(parsed.hostname)
        if url_domain:
            return url_domain

    return None


def detect_language(text: str) -> str:
    """Detect whether job content is Georgian (``ka``) or English (``en``).

    Inspects the Georgian Unicode block (``U+10A0``-``U+10FF``). Mixed Georgian tech
    postings that include English framework names (Python, FastAPI, Docker) are still
    classified as ``ka`` when Georgian characters exceed a 15% ratio or outnumber Latin.
    """
    if not text:
        return "en"

    georgian_count = len(GEORGIAN_CHAR_PATTERN.findall(text))
    if georgian_count == 0:
        return "en"

    latin_count = len(LATIN_CHAR_PATTERN.findall(text))
    total_letters = georgian_count + latin_count
    if total_letters == 0:
        return "ka"

    if georgian_count > latin_count:
        return "ka"

    if georgian_count >= 5 and (georgian_count / total_letters) >= 0.15:
        return "ka"

    return "en"


def normalize_company_name(company_name: str) -> str:
    """Normalize company names for case- and legal-suffix-insensitive matching."""
    cleaned = re.sub(r"[\"'`“”„.,()/\\-]+", " ", company_name.strip().lower())
    tokens = [token for token in cleaned.split() if token and token not in COMPANY_LEGAL_TOKENS]
    if not tokens:
        return " ".join(company_name.strip().lower().split())
    return " ".join(tokens)
