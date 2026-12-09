# Jobunia

Automated job discovery, dynamic Georgian & English CV generation, safe dual-mode outreach, and application tracking — tailored initially for the Georgian job market (`jobs.ge`, `hr.ge`).

## Key Features

- **Georgian & English Market Support**: Full UTF-8 support across scrapers, AI prompts, database storage, and PDF output for both Georgian (`ქართული`) and English vacancies.
- **Dynamic ATS-Friendly CV Engine**: Reads a local `master_profile.json`, tailors content per matched vacancy with Google Gemini, and renders clean A4 PDFs via HTML/CSS + Playwright/WeasyPrint with `Noto Sans Georgian` typography.
- **Safety-First Dual Sending Modes**:
  - `approve_queue` (default): Review tailored CVs and email drafts with 1-click approval before sending.
  - `autopilot`: Automated dispatch for high-scoring jobs (`match_score >= MIN_MATCH_SCORE`), guarded by `DRY_RUN=true` default, daily send quotas, randomized send delays, company/domain blacklist, and a 30-day company cooldown.
- **Gmail Tracking & Follow-ups**: Captures `gmail_thread_id`, classifies replies (`interview`, `rejected`, `acknowledged`), queues or sends 7-day follow-ups, and marks unresponsive threads `ghosted` after 14 days.
- **Extensible Notifications**: Clean architecture hooks prepared for future Telegram Bot notifications and approval actions.

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — Modular repository layout, data flow, Georgian/English PDF pipeline, sending safety controls, and planned Telegram integration.
- [DESIGN.md](DESIGN.md) — Utilitarian SaaS UI/UX specification (Linear/Stripe/Raycast-inspired Light & Dark design system, typography, keyboard workflows).

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy 2.0 (SQLite), Pydantic v2, Playwright, BeautifulSoup4, Google Gemini API, Gmail API |
| **Frontend** *(upcoming)* | React, Vite, TypeScript, Tailwind CSS, shadcn/ui (Light/Dark theme) |
| **Quality & CI** | pytest, Ruff, GitHub Actions |

## Local Setup

### 1. Clone and configure environment

```bash
git clone https://github.com/gmepar/Jobunia.git
cd Jobunia
cp .env.example .env
cp backend/master_profile.example.json backend/master_profile.json
```

Update `.env` with your `GEMINI_API_KEY` (keep `DRY_RUN=true` and `SEND_MODE=approve_queue` while testing).

### 2. Create a virtual environment and install backend dependencies

```bash
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

pip install -r backend/requirements.txt
```

### 3. Run the FastAPI server

```bash
cd backend
uvicorn app.main:app --reload
```

Verify the server is live at `http://127.0.0.1:8000/api/health` (or view interactive OpenAPI docs at `http://127.0.0.1:8000/docs`).

### 4. Run linting and tests

```bash
# Run linting and tests from repository root
ruff check backend
pytest -v
```

## Roadmap

- [x] **Phase 1**: Repository foundation, architecture & UI design specs, SQLite/SQLAlchemy models, Pydantic v2 schemas, FastAPI health app, tests, and CI.
- [ ] **Phase 2**: `jobs.ge` & `hr.ge` scrapers, deduplication, blacklist/cooldown gates, and Gemini match scoring.
- [ ] **Phase 3**: Dynamic Georgian/English CV tailoring engine and HTML/CSS PDF pipeline.
- [ ] **Phase 4**: Gmail API dual-mode mailer, reply classifier, and 7-day / 14-day follow-up automation.
- [ ] **Phase 5**: React + TypeScript utilitarian dashboard (`DESIGN.md`).
- [ ] **Phase 6**: Telegram Bot notification adapter.
