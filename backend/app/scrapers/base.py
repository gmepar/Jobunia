"""Abstract scraper contract and normalized scraped job transfer object."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(slots=True)
class ScrapedJob:
    """Normalized representation of a vacancy scraped from a job board."""

    title: str
    company: str
    company_domain: str | None
    url: str
    description: str
    email: str | None
    source: str
    language: str


class BaseScraper(ABC):
    """Abstract base interface implemented by every job-board scraper."""

    source_name: str

    @abstractmethod
    def scrape(
        self,
        keywords: list[str] | None = None,
        limit: int = 30,
    ) -> list[ScrapedJob]:
        """Fetch, parse, and return normalized jobs from the target job board."""

    @staticmethod
    def matches_keywords(text: str, keywords: list[str] | None) -> bool:
        """Return True if no keywords are given or any keyword matches case-insensitively."""
        if not keywords:
            return True
        cleaned_keywords = [kw.strip().lower() for kw in keywords if kw and kw.strip()]
        if not cleaned_keywords:
            return True
        haystack = text.lower()
        return any(kw in haystack for kw in cleaned_keywords)
