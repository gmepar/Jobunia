# Jobunia — System Architecture

Jobunia is a local-first, production-grade platform for automated job discovery, AI-powered CV tailoring, safe dual-mode email outreach, and application lifecycle tracking — built initially for the Georgian job market (`jobs.ge`, `hr.ge`) with full UTF-8 Georgian (`ქართული`) and English language support.

---

## 1. Architectural Principles

1. **Safety-First Automation**: `DRY_RUN=true` and `SEND_MODE=approve_queue` are enforced by default. Outbound email delivery is guarded by daily quotas, randomized dispatch delays, a company/domain blacklist, and a 30-day company cooldown.
2. **Local-First Privacy**: Personal career data (`master_profile.json`), OAuth credentials (`credentials.json`, `token.json`), SQLite databases (`*.db`), and generated CVs (`generated_cvs/`) never leave the local workspace except for sanitized prompts sent to configured APIs (Gemini, Gmail).
3. **Bilingual Native Support (UTF-8)**: Scrapers, prompts, database columns, and PDF renderers treat Georgian (`ka`) and English (`en`) as first-class languages, matching CV and cover-email language to each vacancy.
4. **Modular Clean Layers**: Clear separation between HTTP routes, Pydantic schemas, domain services, external adapters (scrapers, Gemini, Gmail, PDF, future Telegram), and SQLAlchemy persistence.

---

## 2. Repository & Modular Folder Structure

```text
Jobunia/
├── .github/
│   └── workflows/
│       └── ci.yml                    # Automated Ruff linting and pytest suite
├── backend/
│   ├── app/
│   │   ├── main.py                   # FastAPI application, CORS, lifespan & DB init
│   │   ├── config.py                 # Pydantic-settings environment configuration
│   │   ├── database.py               # SQLAlchemy engine, SessionLocal, Base, get_db
│   │   ├── models/                   # SQLAlchemy ORM models
│   │   │   ├── job.py                # Scraped vacancy records & AI match metadata
│   │   │   ├── application.py        # Application lifecycle, CV path, Gmail thread
│   │   │   ├── blacklist.py          # Blocked companies and domains
│   │   │   └── settings.py           # Runtime key-value overrides (UI toggles)
│   │   ├── schemas/                  # Pydantic v2 request/response DTOs
│   │   │   ├── job.py
│   │   │   ├── application.py
│   │   │   ├── blacklist.py
│   │   │   └── settings.py
│   │   ├── api/                      # [Phase 2+] FastAPI routers (/jobs, /applications, /settings, /blacklist)
│   │   ├── scrapers/                 # [Phase 2] jobs.ge & hr.ge scrapers (Playwright / BS4)
│   │   ├── services/                 # [Phase 2-4] Business logic orchestration
│   │   │   ├── matcher.py            # Gemini vacancy scoring & reasoning
│   │   │   ├── cv_generator.py       # Dynamic tailoring + HTML/CSS -> PDF pipeline
│   │   │   ├── mailer.py             # Gmail API sender, rate limits, cooldown, dry-run
│   │   │   ├── tracker.py            # Reply polling, AI classification, 7d/14d rules
│   │   │   └── notifications.py      # Abstract notifier hook (future Telegram adapter)
│   │   └── templates/                # [Phase 3] ATS-friendly HTML/CSS CV templates
│   ├── tests/                        # Pytest unit & integration tests
│   │   ├── test_health.py
│   │   └── test_models.py
│   ├── master_profile.example.json   # Template schema for user career profile
│   └── requirements.txt              # Backend Python dependencies
├── frontend/                         # [Phase 5] React + Vite + TypeScript + Tailwind + shadcn/ui
├── generated_cvs/                    # Gitignored output directory for tailored PDFs
├── .env.example                      # Safe configuration template
├── ARCHITECTURE.md                   # This document
├── DESIGN.md                         # Frontend visual & UX design system
└── README.md                         # Project overview and quickstart
```

---

## 3. End-to-End Data Flow

```mermaid
flowchart LR
    subgraph Discovery["1. Discovery (Scrapers)"]
        JGE["jobs.ge"]
        HRGE["hr.ge"]
        NORM["UTF-8 Normalizer\n& Deduplicator"]
        JGE --> NORM
        HRGE --> NORM
    end

    subgraph Evaluation["2. Scoring & Guards"]
        GUARD["Blacklist & 30-Day\nCooldown Check"]
        GEM_MATCH["Gemini Matcher\n(vs master_profile.json)"]
        NORM --> GUARD --> GEM_MATCH
    end

    subgraph Generation["3. Dynamic CV & Email"]
        GEM_CV["Gemini Tailor\n(ka / en)"]
        PDF["HTML/CSS + Noto Sans Georgian\n-> Playwright / WeasyPrint PDF"]
        GEM_MATCH -->|"score >= MIN_MATCH_SCORE"| GEM_CV --> PDF
    end

    subgraph Dispatch["4. Dual-Mode Sending"]
        MODE{"SEND_MODE"}
        QUEUE["approve_queue\n(status: pending_approval)"]
        AUTO["autopilot\n(Quota + Jitter + DRY_RUN)"]
        GMAIL["Gmail API\n(captures thread_id)"]
        PDF --> MODE
        MODE -->|"approve_queue"| QUEUE -->|"1-Click UI Approve"| GMAIL
        MODE -->|"autopilot"| AUTO --> GMAIL
    end

    subgraph Tracking["5. Tracking & Follow-ups"]
        POLL["Gmail Thread Poller"]
        CLASSIFY["Gemini Reply Classifier\n(Interview / Rejected / Acknowledged)"]
        RULES["Lifecycle Rules\n(7d Follow-up, 14d Ghosted)"]
        NOTIFY["Notification Hook\n(Planned: Telegram Bot)"]
        GMAIL --> POLL --> CLASSIFY --> RULES --> NOTIFY
    end
```

### Pipeline Stages

1. **Scraping & Normalization**:
   - Dedicated scrapers for `jobs.ge` and `hr.ge` extract job title, company name, normalized `company_domain`, canonical `url`, full UTF-8 description, application `email`, and detected language (`ka` or `en`).
   - Duplicate vacancies are filtered by unique `url` before persistence.
2. **Safety & Deduplication Gates**:
   - Before scoring or generating materials, each vacancy is checked against `blacklist` (exact/substring company name or normalized domain) and against existing `applications` sent to the same company/domain within `COOLDOWN_DAYS` (default `30`).
3. **AI Match Evaluation**:
   - Gemini compares the vacancy description against the local `master_profile.json`, producing an integer `match_score` (1–10) and concise `match_reasoning`.
   - Vacancies below `MIN_MATCH_SCORE` (default `7`) remain stored for visibility but do not enter the application pipeline unless manually triggered.
4. **Dynamic CV & Cover Email Generation**:
   - For qualified jobs, Gemini rewrites profile highlights and drafts a concise, role-specific subject line and email body in the vacancy's language.
   - The resulting PDF is saved under `generated_cvs/` and linked via `Application.tailored_cv_path`.
5. **Dual-Mode Dispatch**:
   - Applications are created in `pending_approval` (in `approve_queue` mode) or dispatched immediately (in `autopilot` mode) subject to all outbound guardrails.
6. **Tracking & Automated Follow-ups**:
   - Sent emails persist `gmail_thread_id` and `sent_at`.
   - Scheduled thread checks detect employer replies and classify them into `interview`, `rejected`, or `acknowledged`.
   - After `FOLLOW_UP_AFTER_DAYS` (default `7`) with no reply, Jobunia generates a polite follow-up (queued or sent depending on `SEND_MODE` and `DRY_RUN`) and records `follow_up_sent_at`.
   - After `GHOSTED_AFTER_DAYS` (default `14`) with no reply, applications automatically transition to `ghosted`.

---

## 4. Dynamic Georgian & English PDF Pipeline

Standard PDF generation libraries often fail on Georgian Mkhedruli glyphs (`ა-ჰ`) or produce fragile layouts that break Applicant Tracking Systems (ATS). Jobunia uses a deterministic HTML/CSS-to-PDF pipeline:

1. **Source of Truth (`master_profile.json`)**:
   - Structured JSON containing identity, contact links, summary, work experience, projects, education, skills, and spoken languages.
   - Supports optional bilingual fields or single-language source automatically tailored by Gemini to match the target job's language (`ka` or `en`).
2. **Strict Grounding Prompt**:
   - Gemini selects relevant roles, reorders skills, and sharpens bullet points to match job keywords without fabricating experience, employers, dates, or credentials.
   - Output is validated against a strict Pydantic schema before rendering.
3. **ATS-Friendly HTML/CSS Rendering**:
   - Single-column, semantic HTML template with crisp typographic hierarchy, selectable text (no rasterized text), and zero decorative clutter.
   - Embeds `Noto Sans Georgian` paired with `Inter` (via local font assets or `@font-face`) so Georgian and Latin characters render seamlessly in the same document with proper kerning and line metrics.
4. **Headless PDF Export**:
   - Rendered to A4 PDF via **Playwright** (headless Chromium `page.pdf()`) as the primary engine, with **WeasyPrint** as a lightweight fallback.
   - Deterministic filename convention: `generated_cvs/{YYYY-MM-DD}_{company_slug}_{job_id}.pdf`.

---

## 5. Dual-Mode Sending & Safety Guardrails

Jobunia exposes a runtime `send_mode` setting editable from the UI and persisted in the `settings` table:

| Mode | Behavior | Recommended Usage |
| :--- | :--- | :--- |
| `approve_queue` (default) | Generates tailored CV and email draft; places application in `pending_approval` for 1-click approve, edit, or skip. | Daily review with full human oversight. |
| `autopilot` | Automatically dispatches applications whose `match_score >= MIN_MATCH_SCORE` without manual approval. | High-confidence automated operation after tuning prompts and blacklist. |

### Non-Negotiable Safety Controls

Every outbound dispatch — regardless of mode — must pass all five guardrails:

1. **`DRY_RUN=true` Default**: When enabled, the mailer logs the exact recipient, subject, body, and CV attachment path and stores the record as `draft` (never calling Gmail send). Real transmission requires explicit opt-in (`DRY_RUN=false`).
2. **Daily Send Limit (`DAILY_SEND_LIMIT=15`)**: Enforced against count of applications with `sent_at` in the current UTC/local day. Excess items pause in queue until the next window.
3. **Randomized Human-Like Delays**: `autopilot` and batch approvals space outbound sends by randomized jitter intervals (e.g., 45–180 seconds) to avoid spam heuristics and Gmail rate spikes.
4. **Company & Domain Blacklist**: Checked against both normalized `company_name` and `company_domain` (case-insensitive) before queuing and again immediately before sending.
5. **30-Day Company Cooldown (`COOLDOWN_DAYS=30`)**: Prevents sending multiple applications to the same company/domain within a rolling 30-day window unless explicitly overridden by the user in `approve_queue`.

---

## 6. Database Layer (SQLite + SQLAlchemy)

Phase 1 implements a clean SQLite database (`jobunia.db`) via SQLAlchemy 2.0 declarative models, structured for straightforward future migration to PostgreSQL:

- **`jobs`**: Stores scraped vacancies (`id`, `title`, `company`, `company_domain`, `url` [unique], `description`, `email`, `source`, `language`, `match_score`, `match_reasoning`, `scraped_at`).
- **`applications`**: One-to-many link to `jobs` (`id`, `job_id`, `status`, `send_mode_used`, `subject`, `email_body`, `tailored_cv_path`, `gmail_thread_id`, `sent_at`, `last_reply_at`, `follow_up_sent_at`).
  - Status lifecycle enum: `pending_approval`, `draft`, `sent`, `acknowledged`, `interview`, `rejected`, `ghosted`, `skipped`.
- **`blacklist`**: Blocked employers (`id`, `company_name`, `domain`, `reason`, `created_at`).
- **`settings`**: Key-value runtime store (`key` [PK], `value`, `updated_at`) allowing live UI updates to `send_mode`, `dry_run`, `daily_limit`, and search `keywords` without restarting the backend.

---

## 7. Planned Telegram Bot Integration (Future Phase)

Telegram notifications are intentionally deferred to a later phase, but the architecture defines clean extension seams so no core service needs refactoring when added:

- **Event-Driven Notifier Interface (`backend/app/services/notifications.py`)**:
  - Define an abstract `NotificationChannel` protocol with typed hooks:
    - `on_high_match_found(job)`
    - `on_approval_requested(application)`
    - `on_application_sent(application)`
    - `on_reply_classified(application, classification)`
    - `on_daily_summary(metrics)`
  - Phase 1–4 uses a `NoOpNotifier` / structured logger implementation.
- **Future `TelegramNotifier` Adapter**:
  - Configured via optional `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` environment variables.
  - Supports interactive inline keyboards (e.g., Approve / Skip / View CV directly from Telegram when running in `approve_queue` mode) calling the same application service layer as the web UI.
