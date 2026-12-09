"""Unit tests for jobs.ge and hr.ge scrapers using mocked HTML fixtures."""

import httpx

from app.scrapers.hr_ge import HrGeScraper
from app.scrapers.jobs_ge import JobsGeScraper

JOBS_GE_LISTING_HTML = """
<!doctype html>
<html lang="ka">
  <body>
    <table id="job_list_table">
      <tr>
        <th>Vacancy</th>
        <th>Company</th>
        <th>Published</th>
      </tr>
      <tr>
        <td><a class="vip" href="/ge/?view=jobs&id=101">უფროსი Python დეველოპერი</a></td>
        <td><a href="/ge/?view=client&client=tbc">თიბისი ბანკი</a></td>
        <td>10 დეკ</td>
      </tr>
      <tr>
        <td><a href="/ge/?view=jobs&id=102">Data Engineer (AI/ML)</a></td>
        <td><a href="/ge/?view=client&client=caucasus">Caucasus AI Labs</a></td>
        <td>10 დეკ</td>
      </tr>
      <tr>
        <td><a href="/ge/?view=jobs&id=103">Broken Detail Job</a></td>
        <td><a href="/ge/?view=client&client=broken">Broken Co</a></td>
        <td>09 დეკ</td>
      </tr>
    </table>
  </body>
</html>
"""

JOBS_GE_DETAIL_101_HTML = """
<!doctype html>
<html lang="ka">
  <body>
    <table id="job_ad_table">
      <tr>
        <td>
          <h1>უფროსი Python დეველოპერი</h1>
          <p>ვეძებთ გამოცდილ Backend ინჟინერს FastAPI, SQLAlchemy და PostgreSQL ცოდნით.</p>
          <p>
            გამოგზავნეთ CV მისამართზე:
            <a href="mailto:careers@tbcbank.ge">careers@tbcbank.ge</a>
          </p>
        </td>
      </tr>
    </table>
  </body>
</html>
"""

JOBS_GE_DETAIL_102_HTML = """
<!doctype html>
<html lang="en">
  <body>
    <table id="job_ad_table">
      <tr>
        <td>
          <h1>Data Engineer (AI/ML)</h1>
          <p>Build modern LLM and ETL pipelines using Python, dbt, and BigQuery in Tbilisi.</p>
          <p>
            Apply at hr@caucasus-ai.ge or visit
            <a href="https://www.caucasus-ai.ge">our site</a>.
          </p>
        </td>
      </tr>
    </table>
  </body>
</html>
"""

HR_GE_LISTING_HTML = """
<!doctype html>
<html lang="en">
  <body>
    <main>
      <article class="announcement-item">
        <h2><a href="/announcement/501/senior-fastapi-engineer">Senior FastAPI Engineer</a></h2>
        <span class="company-name">Sweeft Digital</span>
      </article>
      <article class="announcement-item">
        <h2><a href="/announcement/502/frontend-react-dev">Frontend React დეველოპერი</a></h2>
        <a href="/company/bog-tech">Bank of Georgia Tech</a>
      </article>
    </main>
  </body>
</html>
"""

HR_GE_DETAIL_501_HTML = """
<!doctype html>
<html lang="en">
  <body>
    <main>
      <h1>Senior FastAPI Engineer</h1>
      <div class="announcement-description">
        <p>We are hiring a Python engineer experienced with FastAPI, Docker, and cloud APIs.</p>
        <p>Send resume to talent@sweeftdigital.com</p>
      </div>
    </main>
  </body>
</html>
"""

HR_GE_DETAIL_502_HTML = """
<!doctype html>
<html lang="ka">
  <body>
    <main>
      <h1>Frontend React დეველოპერი</h1>
      <div class="announcement-description">
        <p>ვეძებთ React და TypeScript დეველოპერს თბილისში სამუშაოდ.</p>
        <p>რეზიუმე გამოაგზავნეთ: hr@bog.ge</p>
      </div>
    </main>
  </body>
</html>
"""


def test_jobs_ge_scraper_parses_bilingual_listings_and_filters_keywords() -> None:
    """JobsGeScraper fetches listing + details, handles errors, and filters keywords."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "cid=6" in url:
            return httpx.Response(200, text=JOBS_GE_LISTING_HTML)
        if "id=101" in url:
            return httpx.Response(200, text=JOBS_GE_DETAIL_101_HTML)
        if "id=102" in url:
            return httpx.Response(200, text=JOBS_GE_DETAIL_102_HTML)
        if "id=103" in url:
            return httpx.Response(500, text="Internal Server Error")
        return httpx.Response(404, text="Not found")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    scraper = JobsGeScraper(client=client, request_delay_range=(0.0, 0.0))

    all_jobs = scraper.scrape(limit=10)
    assert len(all_jobs) == 2

    ka_job, en_job = all_jobs
    assert ka_job.title == "უფროსი Python დეველოპერი"
    assert ka_job.company == "თიბისი ბანკი"
    assert ka_job.email == "careers@tbcbank.ge"
    assert ka_job.company_domain == "tbcbank.ge"
    assert ka_job.language == "ka"
    assert ka_job.source == "jobs.ge"
    assert "FastAPI" in ka_job.description

    assert en_job.title == "Data Engineer (AI/ML)"
    assert en_job.company == "Caucasus AI Labs"
    assert en_job.email == "hr@caucasus-ai.ge"
    assert en_job.company_domain == "caucasus-ai.ge"
    assert en_job.language == "en"

    # Keyword filter matching inside description (BigQuery only appears in job 102 description).
    filtered = scraper.scrape(keywords=["bigquery"], limit=10)
    assert len(filtered) == 1
    assert filtered[0].url == en_job.url
    client.close()


def test_hr_ge_scraper_parses_static_html() -> None:
    """HrGeScraper extracts title, company, description, email, domain, and language."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "search-posting" in url:
            return httpx.Response(200, text=HR_GE_LISTING_HTML)
        if "/announcement/501/" in url:
            return httpx.Response(200, text=HR_GE_DETAIL_501_HTML)
        if "/announcement/502/" in url:
            return httpx.Response(200, text=HR_GE_DETAIL_502_HTML)
        return httpx.Response(404, text="Not found")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    scraper = HrGeScraper(
        client=client,
        request_delay_range=(0.0, 0.0),
        enable_playwright_fallback=False,
    )

    jobs = scraper.scrape(limit=10)
    assert len(jobs) == 2

    first, second = jobs
    assert first.title == "Senior FastAPI Engineer"
    assert first.company == "Sweeft Digital"
    assert first.email == "talent@sweeftdigital.com"
    assert first.company_domain == "sweeftdigital.com"
    assert first.language == "en"
    assert first.source == "hr.ge"

    assert second.title == "Frontend React დეველოპერი"
    assert second.company == "Bank of Georgia Tech"
    assert second.email == "hr@bog.ge"
    assert second.company_domain == "bog.ge"
    assert second.language == "ka"
    client.close()


def test_hr_ge_scraper_uses_playwright_fallback_for_js_shell() -> None:
    """HrGeScraper falls back to Playwright rendering when static HTML contains only an SPA root."""
    spa_shell = "<html><body><div id='app'>Loading...</div></body></html>"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "search-posting" in url:
            return httpx.Response(200, text=spa_shell)
        if "/announcement/501/" in url:
            return httpx.Response(200, text=HR_GE_DETAIL_501_HTML)
        if "/announcement/502/" in url:
            return httpx.Response(200, text=HR_GE_DETAIL_502_HTML)
        return httpx.Response(404, text="Not found")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    scraper = HrGeScraper(
        client=client,
        request_delay_range=(0.0, 0.0),
        enable_playwright_fallback=True,
    )

    fallback_urls: list[str] = []

    def fake_playwright_render(url: str) -> str:
        fallback_urls.append(url)
        return HR_GE_LISTING_HTML

    scraper._render_with_playwright = fake_playwright_render  # type: ignore[method-assign]

    jobs = scraper.scrape(keywords=["FastAPI"], limit=10)
    assert len(fallback_urls) == 1
    assert len(jobs) == 1
    assert jobs[0].title == "Senior FastAPI Engineer"
    client.close()
