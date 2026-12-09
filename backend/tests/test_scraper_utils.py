"""Unit tests for scraper email extraction, domain normalization, and language detection."""

import pytest

from app.scrapers.utils import (
    detect_language,
    extract_company_domain,
    extract_email,
    normalize_company_name,
)


def test_extract_email_from_georgian_text_and_mailto() -> None:
    """Extracts valid employer emails from Georgian prose and prefers recruiting mailboxes."""
    text = (
        "დაინტერესებულმა პირებმა გამოგზავნეთ რეზიუმე მისამართზე "
        "info@tbcbank.ge ან careers@tbcbank.ge. "
        "სისტემური შეტყობინებები: noreply@tbcbank.ge, support@jobs.ge."
    )
    assert extract_email(text) == "careers@tbcbank.ge"

    html = '<p>Apply via <a href="mailto:HR@BogTech.ge?subject=Python">email</a></p>'
    assert extract_email("Apply via email", html=html) == "hr@bogtech.ge"


def test_extract_email_ignores_invalid_generic_and_asset_matches() -> None:
    """Rejects no-reply addresses, job-board emails, placeholders, and image asset names."""
    noisy_text = (
        "Contact noreply@company.ge, info@jobs.ge, admin@hr.ge, "
        "test@example.com, banner@2x.png, icon@3x.svg"
    )
    assert extract_email(noisy_text) is None


def test_extract_email_strips_trailing_punctuation() -> None:
    """Handles emails immediately followed by sentence punctuation."""
    text = "Please send your CV to talent@caucasuslabs.ge, with subject Backend."
    assert extract_email(text) == "talent@caucasuslabs.ge"


@pytest.mark.parametrize(
    ("email", "url", "expected"),
    [
        ("HR@TBCBank.GE", None, "tbcbank.ge"),
        ("jobs@www.magticom.ge", None, "magticom.ge"),
        ("hiring@gmail.com", None, None),
        ("hr@yahoo.com", "https://www.spacebank.ge/careers", "spacebank.ge"),
        ("hr@mail.ru", "https://jobs.ge/ge/?view=jobs&id=12345", None),
        (None, "https://www.hr.ge/announcement/9876", None),
        (None, "https://careers.sweeftdigital.com/openings", "careers.sweeftdigital.com"),
        (None, None, None),
    ],
)
def test_extract_company_domain(
    email: str | None,
    url: str | None,
    expected: str | None,
) -> None:
    """Normalizes corporate domains while ignoring free webmail and job boards."""
    assert extract_company_domain(email=email, url=url) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("უფროსი Python დეველოპერი თბილისში", "ka"),
        (
            "ვეძებთ Senior Backend Engineer-ს Python, FastAPI, Docker, PostgreSQL "
            "და Kubernetes გამოცდილებით თბილისის ოფისში.",
            "ka",
        ),
        ("Senior Python Engineer building FastAPI microservices in Tbilisi, Georgia.", "en"),
        (
            "We are hiring a Data Engineer with Python, Airflow, BigQuery, SQL, "
            "and dbt skills in Tbilisi. Company: შპს",
            "en",
        ),
        ("ვაკანსია", "ka"),
        ("", "en"),
    ],
)
def test_detect_language(text: str, expected: str) -> None:
    """Detects Georgian (ka) vs English (en), including mixed tech descriptions."""
    assert detect_language(text) == expected


def test_normalize_company_name_strips_legal_suffixes() -> None:
    """Strips English and Georgian legal suffixes and punctuation for matching."""
    assert normalize_company_name("TBC Bank JSC") == "tbc bank"
    assert normalize_company_name("შპს „თიბისი ტექ“") == "თიბისი ტექ"
    assert normalize_company_name("  Caucasus Digital, LLC. ") == "caucasus digital"
