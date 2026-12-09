"""Job-board scrapers for the Georgian job market."""

from app.scrapers.base import BaseScraper, ScrapedJob
from app.scrapers.hr_ge import HrGeScraper
from app.scrapers.jobs_ge import JobsGeScraper

__all__ = ["BaseScraper", "HrGeScraper", "JobsGeScraper", "ScrapedJob"]
