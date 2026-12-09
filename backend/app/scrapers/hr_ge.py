"""Scraper for Georgian IT/Tech vacancies on hr.ge with optional Playwright fallback."""

from __future__ import annotations

import logging
import random
import re
import time
from urllib.parse import urlencode, urljoin

import httpx
from bs4 import BeautifulSoup, Tag

from app.scrapers.base import BaseScraper, ScrapedJob
from app.scrapers.utils import detect_language, extract_company_domain, extract_email

logger = logging.getLogger(__name__)

DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ka-GE,ka;q=0.9,en-US;q=0.8,en;q=0.7",
}

ANNOUNCEMENT_HREF_PATTERN = re.compile(r"/announcements?/\d+", re.IGNORECASE)
COMPANY_CLASS_PATTERN = re.compile(r"(company|employer|customer|organization)", re.IGNORECASE)
DESCRIPTION_CLASS_PATTERN = re.compile(
    r"(description|announcement[-_]?(body|text|content|details)|vacancy[-_]?body|job[-_]?details)",
    re.IGNORECASE,
)

SOCIAL_DOMAINS: frozenset[str] = frozenset(
    {
        "facebook.com",
        "fb.com",
        "linkedin.com",
        "instagram.com",
        "twitter.com",
        "x.com",
        "youtube.com",
        "t.me",
        "telegram.me",
    }
)


class HrGeScraper(BaseScraper):
    """Scrapes recent IT/Tech listings from https://www.hr.ge/."""

    source_name = "hr.ge"
    base_url = "https://www.hr.ge"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        listing_path: str = "/search-posting",
        request_delay_range: tuple[float, float] = (0.5, 1.2),
        timeout: float = 20.0,
        enable_playwright_fallback: bool = True,
    ) -> None:
        self._external_client = client
        self.listing_path = listing_path
        self.request_delay_range = request_delay_range
        self.timeout = timeout
        self.enable_playwright_fallback = enable_playwright_fallback

    def build_listing_url(self, keywords: list[str] | None = None) -> str:
        """Build the hr.ge search URL for IT/Tech listings."""
        query = (
            keywords[0].strip()
            if keywords and len(keywords) == 1 and keywords[0].strip()
            else ""
        )
        params: dict[str, str] = {"q": query} if query else {"category": "it"}
        return f"{self.base_url}{self.listing_path}?{urlencode(params)}"

    def _sleep_politely(self) -> None:
        low, high = self.request_delay_range
        if high > 0:
            time.sleep(random.uniform(max(0.0, low), high))

    def _render_with_playwright(self, url: str) -> str | None:
        """Render a JS-driven hr.ge page using headless Chromium via Playwright."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logger.warning("Playwright is not installed; skipping JS render fallback for %s", url)
            return None

        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    page = browser.new_page(user_agent=DEFAULT_HEADERS["User-Agent"])
                    page.goto(url, wait_until="networkidle", timeout=int(self.timeout * 1000))
                    return page.content()
                finally:
                    browser.close()
        except Exception as exc:  # pragma: no cover - depends on local browser binaries
            logger.warning("Playwright fallback failed for %s: %s", url, exc)
            return None

    def parse_listing_page(self, html: str) -> list[dict[str, str]]:
        """Parse hr.ge listing HTML into basic announcement stub dicts."""
        soup = BeautifulSoup(html, "html.parser")
        items: list[dict[str, str]] = []
        seen_urls: set[str] = set()

        anchors = soup.find_all("a", href=ANNOUNCEMENT_HREF_PATTERN)
        for anchor in anchors:
            if not isinstance(anchor, Tag):
                continue

            href = str(anchor.get("href", "")).strip()
            if not href:
                continue

            full_url = urljoin(f"{self.base_url}/", href)
            if full_url in seen_urls:
                continue

            title = " ".join(anchor.get_text(" ", strip=True).split())
            if not title:
                heading = anchor.find(["h1", "h2", "h3", "span"])
                if isinstance(heading, Tag):
                    title = " ".join(heading.get_text(" ", strip=True).split())
            if not title:
                continue

            card = anchor.find_parent(["article", "li", "div"])
            company = (
                self._extract_company_from_container(card, title)
                if isinstance(card, Tag)
                else "Unknown Company"
            )

            seen_urls.add(full_url)
            items.append(
                {
                    "title": title,
                    "company": company,
                    "url": full_url,
                }
            )

        return items

    @staticmethod
    def _extract_company_from_container(container: Tag, title: str) -> str:
        """Extract employer name from an hr.ge listing card or detail header."""
        company_el = container.find(class_=COMPANY_CLASS_PATTERN)
        if isinstance(company_el, Tag):
            text = " ".join(company_el.get_text(" ", strip=True).split())
            if text and text != title:
                return text

        company_link = container.find(
            "a",
            href=lambda href: bool(href and ("/company/" in href or "/customer/" in href)),
        )
        if isinstance(company_link, Tag):
            text = " ".join(company_link.get_text(" ", strip=True).split())
            if text and text != title:
                return text

        return "Unknown Company"

    def parse_detail_page(
        self,
        html: str,
        *,
        title: str,
        company: str,
        url: str,
    ) -> ScrapedJob:
        """Parse an hr.ge announcement detail page into a normalized ScrapedJob."""
        soup = BeautifulSoup(html, "html.parser")

        for noisy in soup(["script", "style", "noscript", "header", "footer", "nav"]):
            noisy.decompose()

        resolved_title = title.strip()
        if not resolved_title:
            heading = soup.find(["h1", "h2"])
            if isinstance(heading, Tag):
                resolved_title = " ".join(heading.get_text(" ", strip=True).split())

        resolved_company = company.strip()
        if not resolved_company or resolved_company == "Unknown Company":
            body_or_soup = soup.body if isinstance(soup.body, Tag) else soup
            extracted_company = self._extract_company_from_container(body_or_soup, resolved_title)
            if extracted_company != "Unknown Company":
                resolved_company = extracted_company

        content_root = (
            soup.find(class_=DESCRIPTION_CLASS_PATTERN)
            or soup.find("article")
            or soup.find("main")
            or soup.body
            or soup
        )

        raw_lines = [
            " ".join(line.split())
            for line in content_root.get_text("\n", strip=True).splitlines()
        ]
        description = "\n".join(line for line in raw_lines if line)

        email = extract_email(description, html=html)
        external_company_url = self._extract_external_company_url(content_root)
        company_domain = extract_company_domain(email=email, url=external_company_url)
        language = detect_language(f"{resolved_title}\n{description}")

        return ScrapedJob(
            title=resolved_title or "Untitled Vacancy",
            company=resolved_company or "Unknown Company",
            company_domain=company_domain,
            url=url,
            description=description,
            email=email,
            source=self.source_name,
            language=language,
        )

    @staticmethod
    def _extract_external_company_url(container: Tag) -> str | None:
        """Find a non-social external company website inside the announcement body."""
        for anchor in container.find_all("a", href=True):
            href = str(anchor["href"]).strip()
            if not href.startswith(("http://", "https://")):
                continue
            domain = extract_company_domain(url=href)
            if domain and domain not in SOCIAL_DOMAINS:
                return href
        return None

    def scrape(
        self,
        keywords: list[str] | None = None,
        limit: int = 30,
    ) -> list[ScrapedJob]:
        """Scrape recent IT/Tech listings from hr.ge with Playwright fallback for SPA pages."""
        if limit <= 0:
            return []

        owns_client = self._external_client is None
        client = self._external_client or httpx.Client(
            headers=DEFAULT_HEADERS,
            timeout=self.timeout,
            follow_redirects=True,
        )

        results: list[ScrapedJob] = []
        try:
            listing_url = self.build_listing_url(keywords)
            listing_resp = client.get(listing_url)
            listing_resp.raise_for_status()
            stubs = self.parse_listing_page(listing_resp.text)

            if not stubs and self.enable_playwright_fallback:
                rendered_listing = self._render_with_playwright(listing_url)
                if rendered_listing:
                    stubs = self.parse_listing_page(rendered_listing)

            scan_cap = max(limit * 2, 50) if keywords else limit

            for stub in stubs[:scan_cap]:
                if len(results) >= limit:
                    break

                self._sleep_politely()
                detail_html = ""
                try:
                    detail_resp = client.get(stub["url"])
                    detail_resp.raise_for_status()
                    detail_html = detail_resp.text
                except httpx.HTTPError as exc:
                    logger.warning("Failed to fetch hr.ge detail %s: %s", stub["url"], exc)
                    continue

                scraped_job = self.parse_detail_page(
                    detail_html,
                    title=stub["title"],
                    company=stub["company"],
                    url=stub["url"],
                )

                if not scraped_job.description and self.enable_playwright_fallback:
                    rendered_detail = self._render_with_playwright(stub["url"])
                    if rendered_detail:
                        scraped_job = self.parse_detail_page(
                            rendered_detail,
                            title=stub["title"],
                            company=stub["company"],
                            url=stub["url"],
                        )

                searchable = (
                    f"{scraped_job.title}\n{scraped_job.company}\n{scraped_job.description}"
                )
                if self.matches_keywords(searchable, keywords):
                    results.append(scraped_job)
        finally:
            if owns_client:
                client.close()

        return results
