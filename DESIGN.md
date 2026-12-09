# Jobunia — UI/UX Design Specification

This document defines the visual language, layout architecture, and interaction rules for the Jobunia frontend (`React + Vite + TypeScript + Tailwind CSS + shadcn/ui`). Every screen must adhere strictly to these principles.

---

## 1. Core Aesthetic Philosophy

Jobunia is a high-trust personal operations console, not a marketing landing page. Its design draws directly from **Linear**, **Stripe Dashboard**, and **Raycast**:

- **Utilitarian Clarity**: Every pixel serves a workflow — triaging vacancies, inspecting tailored CVs, approving emails, or auditing safety limits.
- **High Information Density**: Compact rows, scannable tables, and split-pane review layouts maximize visible context without cramped clutter.
- **Crisp Structural Borders**: Visual hierarchy is created through subtle surface stepping and sharp `1px` borders rather than heavy drop shadows.
- **Instant Safety Visibility**: Critical operational state (`DRY_RUN` active/off, `approve_queue` vs. `autopilot`, daily send quota `X/15`) is permanently visible in the application shell.

---

## 2. Strict Anti-"AI Slop" Rules (BANNED Patterns)

The following patterns are explicitly prohibited across the entire codebase:

- **NO neon or multi-stop gradients** (especially purple/cyan/pink gradients on text, buttons, cards, or backgrounds).
- **NO fake glassmorphism** (`backdrop-blur` frosted overlays, translucent glowing panels, or mesh backgrounds).
- **NO glowing borders, neon outer halos, or heavy diffused shadows** (`shadow-purple-500/50`, animated gradient borders).
- **NO oversized hero cards or marketing copy** (no "Welcome back! Let AI supercharge your career!" banners, no sparkle icons `✨` next to every heading).
- **NO decorative fluff** (no floating blobs, abstract illustrations, unrequested confetti, or gratuitous bounce/pulse animations).
- **NO fake placeholder metrics or lorem ipsum** in empty states — show concise, actionable empty states (e.g., *"No applications pending approval. Run a scrape or adjust match threshold."*).

---

## 3. Color System (Light & Dark Mode)

Both Light and Dark modes are first-class citizens toggled cleanly via a top-bar switcher (persisted in `localStorage` and respecting `prefers-color-scheme` by default). Both themes use neutral **Zinc/Slate** foundations with a **single restrained Cobalt accent**.

### Surface & Neutral Tokens

| Token | Light Mode | Dark Mode | Usage |
| :--- | :--- | :--- | :--- |
| `--bg-canvas` | `#FFFFFF` (`zinc-0`) | `#09090B` (`zinc-950`) | Primary application workspace |
| `--bg-surface` | `#FAFAFA` (`zinc-50`) | `#111113` | Sidebar, secondary panes, table headers |
| `--bg-elevated` | `#FFFFFF` | `#18181B` (`zinc-900`) | Cards, modals, dropdowns, active panels |
| `--bg-hover` | `#F4F4F5` (`zinc-100`) | `#27272A` (`zinc-800`) | Table row hover, button ghost hover |
| `--border-subtle` | `#E4E4E7` (`zinc-200`) | `#27272A` (`zinc-800`) | All `1px` structural dividers and inputs |
| `--border-strong` | `#D4D4D8` (`zinc-300`) | `#3F3F46` (`zinc-700`) | Focused containers, active card outlines |
| `--text-primary` | `#09090B` (`zinc-950`) | `#FAFAFA` (`zinc-50`) | Headings, primary table cells |
| `--text-secondary` | `#52525B` (`zinc-600`) | `#A1A1AA` (`zinc-400`) | Metadata, timestamps, secondary labels |
| `--text-muted` | `#71717A` (`zinc-500`) | `#71717A` (`zinc-500`) | Placeholders, disabled controls |

### Single Restrained Accent & Semantic Status Colors

| Semantic Role | Light Mode | Dark Mode | Usage |
| :--- | :--- | :--- | :--- |
| **Primary Accent** | `#2563EB` (`blue-600`) | `#3B82F6` (`blue-500`) | Primary CTA, active nav indicator, focus ring |
| **Success / Interview** | `#15803D` (`green-700`) | `#22C55E` (`green-500`) | `interview`, healthy API status |
| **Warning / Pending / Dry Run** | `#B45309` (`amber-700`) | `#F59E0B` (`amber-500`) | `pending_approval`, `DRY_RUN=true` badge |
| **Danger / Rejected / Blacklist** | `#B91C1C` (`red-700`) | `#EF4444` (`red-500`) | `rejected`, destructive actions, `autopilot` live warning |
| **Neutral / Ghosted / Skipped** | `#52525B` (`zinc-600`) | `#A1A1AA` (`zinc-400`) | `draft`, `ghosted`, `skipped`, `acknowledged` |

Status badges use subtle tinted backgrounds (8–12% opacity) with a `1px` matching border and high-contrast text — never solid neon pills.

---

## 4. Typography & Bilingual Georgian Support

- **Primary Sans**: `Inter`, `"Noto Sans Georgian"`, `system-ui`, `sans-serif`.
  - `"Noto Sans Georgian"` must always be loaded alongside `Inter` so Georgian vacancy titles (`პროგრამული უზრუნველყოფის ინჟინერი`) and company names align cleanly with English labels without fallback font jitter.
- **Monospace**: `"JetBrains Mono"`, `ui-monospace`, `monospace` — used for domains (`jobs.ge`, `tbc.ge`), email addresses, Gmail thread IDs, and keyboard shortcut hints (`⌘K`, `A`, `S`).
- **Tabular Numerals (`font-variant-numeric: tabular-nums`)**: Mandatory on all match scores (`8/10`), daily send counters (`4 / 15`), dates, durations, and KPI strip values so columns align vertically.

### Type Scale

| Element | Size / Line-Height | Weight | Tracking |
| :--- | :--- | :--- | :--- |
| Page Title | `18px / 24px` (`text-lg`) | `600` (Semibold) | `-0.015em` |
| Section Header | `13px / 18px` (`text-xs`) | `600` (Semibold) | `+0.02em` (uppercase for table headers only) |
| Body / Table Primary | `14px / 20px` (`text-sm`) | `400`–`500` | `0` |
| Metadata / Subtext | `12px / 16px` (`text-xs`) | `400` | `0` |

---

## 5. Layout Architecture & Key Views

### Application Shell
- **Left Navigation Rail (`220px` fixed, collapsible to `56px` icons)**:
  - Brand mark (`Jobunia` — clean wordmark, no oversized icon)
  - Primary views: **Approval Queue** (with live pending count badge), **Applications**, **Jobs**, **Blacklist**, **Settings**.
- **Top Utility Bar (`48px` height, `1px` bottom border)**:
  - Left: Current view title + inline search/filter trigger (`/`).
  - Right (always visible safety controls):
    1. **Dry Run Indicator**: Amber `DRY RUN` pill when enabled; muted `LIVE` dot when disabled.
    2. **Mode Switch**: Segmented control `[ Queue | Autopilot ]` with confirmation dialog before enabling live Autopilot.
    3. **Daily Quota Meter**: Compact tabular readout `Sent today: 4 / 15`.
    4. **Theme Toggle**: Crisp Light / Dark icon button.

### Primary Views

1. **Approval Queue (Split-Pane Review)**
   - **Left Pane (`340px`–`400px`)**: Compact list of `pending_approval` applications showing Job Title, Company, Match Score (`8/10`), language tag (`KA`/`EN`), and source (`jobs.ge` / `hr.ge`).
   - **Right Pane (Fluid)**: Two clean tabs — **Email Draft** (editable Subject, Recipient, Body, AI Match Reasoning summary) and **Tailored CV PDF** (embedded clean PDF viewer).
   - **Sticky Action Footer**: `[ Approve & Send (A) ]` (primary), `[ Save Draft ]`, `[ Skip (S) ]`, `[ Blacklist Company ]`.
2. **Applications Tracker (Dense Data Table)**
   - Compact top KPI strip (4 inline stat cells separated by `1px` dividers, no chunky cards): *Sent*, *Interviews*, *Response Rate*, *Ghosted*.
   - Filterable by status (`sent`, `acknowledged`, `interview`, `rejected`, `ghosted`, `draft`, `skipped`), source, and search query.
   - Row click opens a right-hand detail drawer displaying full email thread timeline, follow-up timestamp, and tailored CV link.
3. **Jobs Discovery Feed**
   - Filterable table of all scraped vacancies with match score badge, reasoning tooltip/drawer, language badge, and manual *"Generate Draft"* trigger for borderline matches.
4. **Blacklist & Safety Settings**
   - Clean CRUD table for blocked companies/domains with reason and timestamp.
   - Structured form sections (divided by `1px` horizontal rules) for `send_mode`, `dry_run`, `daily_limit`, `min_match_score`, cooldown/follow-up day thresholds, and keyword filters.

---

## 6. Keyboard-First Workflow

Power users should be able to triage an entire daily queue without touching the mouse:

| Shortcut | Action |
| :--- | :--- |
| `J` / `K` or `↓` / `↑` | Move selection down / up in queues and tables |
| `Enter` | Open selected job/application detail drawer |
| `A` | Approve & send selected application in Approval Queue |
| `S` | Skip selected application |
| `E` | Focus email editor in Approval Queue |
| `P` | Toggle between Email Draft and Tailored CV PDF preview |
| `/` | Focus table/queue search input |
| `⌘K` / `Ctrl+K` | Open global command palette (jump views, toggle theme, trigger scrape) |
| `Esc` | Close drawer, modal, or exit text editing |

All shortcuts are disabled while typing inside `<input>`, `<textarea>`, or content-editable regions, and discoverable via `?`.

---

## 7. Spacing, Radius & Motion Discipline

- **Spacing Scale**: Strict `4px` base grid (`4`, `8`, `12`, `16`, `24`). Default cell padding is compact (`px-3 py-2`), panel padding is `p-4` or `p-5`.
- **Border Radius**: Crisp and restrained — `6px` (`rounded-md`) for buttons, inputs, and cards; `4px` (`rounded`) for badges and keycaps. No `rounded-3xl` bubbly containers.
- **Motion**: Fast functional transitions only (`120ms–150ms ease-out` for hover/focus/drawer slide). Respect `prefers-reduced-motion: reduce`.
