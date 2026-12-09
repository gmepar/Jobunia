"""Scraper for Georgian IT/Tech/Data vacancies on jobs.ge."""

from __future__ import annotations

import logging
import random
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


class JobsGeScraper(BaseScraper):
    """Scrapes recent IT/Tech/AI/Data vacancies from https://jobs.ge/."""

    source_name = "jobs.ge"
    base_url = "https://jobs.ge"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        category_id: int = 6,
        request_delay_range: tuple[float, float] = (0.5, 1.2),
        timeout: float = 20.0,
    ) -> None:
        self._external_client = client
        self.category_id = category_id
        self.request_delay_range = request_delay_range
        self.timeout = timeout

    def build_listing_url(self, page: int = 1, query: str = "") -> str:
        """Build a jobs.ge IT-category listing URL."""
        params = urlencode(
            {
                "page": page,
                "q": query,
                "cid": self.category_id,
                "lid": "",
                "jid": "",
            }
        )
        return f"{self.base_url}/ge/?{params}"

    def _sleep_politely(self) -> None:
        low, high = self.request_delay_range
        if high > 0:
            time.sleep(random.uniform(max(0.0, low), high))

    def parse_listing_page(self, html: str) -> list[dict[str, str]]:
        """Parse a jobs.ge listing HTML table into basic vacancy stub dicts."""
        soup = BeautifulSoup(html, "html.parser")
        table = soup.find("table", id="job_list_table")
        rows = table.find_all("tr") if isinstance(table, Tag) else soup.find_all("tr")

        items: list[dict[str, str]] = []
        seen_urls: set[str] = set()

        for row in rows:
            job_link = row.find("a", href=lambda href: bool(href and "view=jobs" in href))
            if not isinstance(job_link, Tag):
                continue

            href = str(job_link.get("href", "")).strip()
            if not href:
                continue

            full_url = urljoin(f"{self.base_url}/", href)
            if full_url in seen_urls:
                continue

            title = " ".join(job_link.get_text(" ", strip=True).split())
            if not title:
                continue

            company = self._extract_company_from_row(row, title)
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
    def _extract_company_from_row(row: Tag, title: str) -> str:
        """Extract the employer name from a jobs.ge listing row."""
        client_link = row.find("a", href=lambda href: bool(href and "view=client" in href))
        if isinstance(client_link, Tag):
            company_text = " ".join(client_link.get_text(" ", strip=True).split())
            if company_text:
                return company_text

        cells = row.find_all("td")
        for cell in cells:
            text = " ".join(cell.get_text(" ", strip=True).split())
            if text and text != title and not any(ch.isdigit() for ch in text[:4]):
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
        """Parse a jobs.ge detail page into a normalized ScrapedJob."""
        soup = BeautifulSoup(html, "html.parser")

        for noisy in soup(["script", "style", "noscript", "header", "footer", "nav"]):
            noisy.decompose()

        content_root = (
            soup.find(id="job_ad_table")
            or soup.find("table", class_="dtable")
            or soup.find("div", class_="job-description")
            or soup.find("main")
            or soup.body
            or soup
        )

        raw_lines = [
            " ".join(line.split())
            for line in content_root.get_text("\n", strip=True).splitlines()
        ]
        description = "\n".join(line for line in raw_lines if line)

        resolved_title = title.strip()
        if not resolved_title:
            heading = soup.find(["h1", "h2"])
            if isinstance(heading, Tag):
                resolved_title = " ".join(heading.get_text(" ", strip=True).split())

        email = extract_email(description, html=html)
        external_company_url = self._extract_external_company_url(content_root)
        company_domain = extract_company_domain(email=email, url=external_company_url)
        language = detect_language(f"{resolved_title}\n{description}")

        return ScrapedJob(
            title=resolved_title or "Untitled Vacancy",
            company=company.strip() or "Unknown Company",
            company_domain=company_domain,
            url=url,
            description=description,
            email=email,
            source=self.source_name,
            language=language,
        )

    @staticmethod
    def _extract_external_company_url(container: Tag) -> str | None:
        """Find a non-social external website link inside the job detail container."""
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
        """Scrape recent IT/Tech listings from jobs.ge and fetch their detail pages."""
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
            listing_url = self.build_listing_url(page=1)
            listing_resp = client.get(listing_url)
            listing_resp.raise_for_status()
            stubs = self.parse_listing_page(listing_resp.text)

            # Inspect slightly more stubs when filtering by keywords so description matches qualify.
            scan_cap = max(limit * 2, 50) if keywords else limit

            for stub in stubs[:scan_cap]:
                if len(results) >= limit:
                    break

                self._sleep_politely()
                try:
                    detail_resp = client.get(stub["url"])
                    detail_resp.raise_for_status()
                except httpx.HTTPError as exc:
                    logger.warning("Failed to fetch jobs.ge detail %s: %s", stub["url"], exc)
                    continue

                scraped_job = self.parse_detail_page(
                    detail_resp.text,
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
