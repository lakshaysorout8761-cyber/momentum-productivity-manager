# Momentum - Personal Productivity Manager

> **Plan the work. Track the progress. See the pattern.**

Momentum is a complete, menu-driven Python application for managing tasks,
analysing productivity with **pandas** and turning the results into labelled
**matplotlib** charts and a portable HTML dashboard.

It was built as the capstone project for the Python subject and covers all five
phases: design, implementation and file storage, analysis and visualisation,
testing and exception handling, and final documentation.

**Submission PDF:** [`docs/Momentum_Capstone_Report.pdf`](docs/Momentum_Capstone_Report.pdf)
- 19 pages, plain black-and-white layout with colour only inside the charts.

---

## Table of contents

1. [What it does](#1-what-it-does)
2. [Screenshots](#2-screenshots)
3. [Quick start](#3-quick-start)
4. [Using the application](#4-using-the-application)
5. [Project structure](#5-project-structure)
6. [Data model and business rules](#6-data-model-and-business-rules)
7. [Productivity analysis and charts](#7-productivity-analysis-and-charts)
8. [Testing](#8-testing)
9. [Phase-wise evidence map](#9-phase-wise-evidence-map)
10. [Design decisions](#10-design-decisions)
11. [Limitations and future work](#11-limitations-and-future-work)

---

## 1. What it does

- **Task management** - add, view, edit, complete, re-open, cancel and delete tasks, with validation at every prompt.
- **Search, filter and sort** - free-text search across titles, tags and notes; filters for status, category, priority, due window and tag; six sort modes.
- **Focus scoring** - ranks open work using importance, urgency and effort so the next task is obvious.
- **Safe file storage** - a human-readable JSON store with atomic writes, rolling timestamped backups and automatic recovery from corruption.
- **CSV exchange** - exports the full task list and imports rows back, skipping invalid rows with a report instead of crashing.
- **Productivity analytics** - completion rate, on-time rate, cycle time, focus hours, estimate accuracy, completion streak, productivity score and automatic written insights.
- **Visual reporting** - six labelled charts, a plain-text summary and a single-file HTML dashboard with embedded images.
- **Robust console app** - custom exceptions, input validation, retry loops, graceful Ctrl+C / closed-input handling and a log file for every operation.

Everything runs from **one entry point**: `python main.py`.

---

## 2. Screenshots

| Start screen and main menu | Productivity analysis |
|---|---|
| ![Start screen](docs/screenshots/01_start_screen.png) | ![Analysis](docs/screenshots/07_analysis_summary_p1.png) |

| Task list with focus ranking | Validation and error handling |
|---|---|
| ![Task list](docs/screenshots/02_task_list.png) | ![Validation](docs/screenshots/03_add_task.png) |

More screenshots (search, completion, deletion, CSV export, full menu flows)
are in [`docs/screenshots`](docs/screenshots), and the raw captured text is in
[`docs/traces`](docs/traces).

---

## 3. Quick start

### Requirements

- Python **3.10+** (developed and tested with Python 3.11)
- `pandas`, `matplotlib`, `pytest` - pinned in [`requirements.txt`](requirements.txt)

### Install

```bash
git clone https://github.com/lakshaysorout8761-cyber/momentum-productivity-manager.git
cd momentum-productivity-manager

python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### Run

```bash
# 1. Load the eight-week sample dataset (78 tasks)
python main.py seed --force

# 2. Start the application
python main.py
```

On the very first run the store is empty; choose **9 -> 5** from the menu to
load the sample dataset at any time.

### Other commands

| Command | What it does |
|---|---|
| `python main.py` | Interactive menu application |
| `python main.py demo` | Scripted end-to-end session; writes traces to `docs/traces` and refreshes charts |
| `python main.py seed --force` | Replace the store with the reproducible 78-task sample dataset |
| `python main.py report` | Rebuild `summary.txt`, the HTML dashboard and all six charts from current data |
| `python main.py --no-color` | Disable ANSI colours (used for clean screenshots) |
| `python main.py --data-dir PATH` | Use a different data folder |
| `python scripts/build_report_pdf.py` | Rebuild the submission PDF from the current charts |
| `python -m pytest -v` | Run the automated test suite |

---

## 4. Using the application

```
MAIN MENU
   1. Add a task
   2. View tasks and today's focus list
   3. Edit a task
   4. Complete a task
   5. Change task status
   6. Search / filter / sort
   7. Delete a task
   8. Productivity analysis and charts
   9. Reports and data tools
   0. Exit
```

- **Adding** asks for a title, category (numbered list), priority (1-5), due
  date (`YYYY-MM-DD`, `today`, `tomorrow` or `+3`), estimate, optional tags and
  description. Invalid answers re-prompt immediately without losing the form.
- **Task IDs** look like `TSK-0001`; a unique prefix such as `TSK-00` is accepted
  when it is not ambiguous.
- **Completing** a task asks for actual minutes and reports whether it was on
  time, plus the cycle time.
- **Analysis** prints the full report first, then offers to generate charts, the
  text summary and the HTML dashboard.
- **Data tools** (option 9) export/import CSV, create and restore backups, load
  the sample dataset and show every file location.
- Type `cancel` at any prompt, or press `Ctrl+C`, to leave the current action
  safely.

---

## 5. Project structure

```
momentum-productivity-manager/
├── main.py                     # single entry point and CLI
├── productivity/
│   ├── config.py               # paths and app metadata
│   ├── errors.py               # custom exception hierarchy
│   ├── models.py               # Task, validation, scoring, status machine
│   ├── storage.py              # atomic JSON store, backups, CSV import/export
│   ├── manager.py              # CRUD, search, sorting, CSV merge
│   ├── analytics.py            # pandas metrics and insights
│   ├── charts.py               # six labelled matplotlib charts
│   ├── reports.py              # text summary and self-contained HTML dashboard
│   ├── ui.py                   # console formatting and validated input
│   ├── app.py                  # menu controller
│   ├── seed.py                 # reproducible eight-week sample data
│   └── demo.py                 # scripted session that captures output traces
├── data/
│   ├── tasks.json              # primary store (78 sample tasks)
│   ├── samples/tasks.csv       # sample records in CSV
│   ├── backups/                # rolling backups (created at runtime)
│   └── exports/                # CSV exports (created at runtime)
├── reports/
│   ├── figures/*.png           # six generated charts
│   ├── summary.txt             # plain-text dashboard
│   └── dashboard.html          # portable HTML report
├── docs/
│   ├── REPORT.md               # short capstone report (Phases 1-5)
│   ├── TEST_PLAN.md            # test case catalogue and results
│   ├── Momentum_Capstone_Report.pdf   # printable submission PDF
│   ├── screenshots/            # rendered captures of real output
│   └── traces/                 # raw captured console output
├── tests/                      # 156 automated tests
├── scripts/render_screenshots.py
├── scripts/build_report_pdf.py
├── requirements.txt
└── README.md
```

---

## 6. Data model and business rules

### Task fields

| Field | Type | Rule |
|---|---|---|
| `id` | text | Auto-generated `TSK-0001`, immutable |
| `title` | text | 3-120 characters, whitespace normalised, unique among open tasks |
| `description` | text | Optional, up to 500 characters |
| `category` | choice | Study, Work, Health, Personal, Finance, Errands, Learning |
| `priority` | integer | 1 (Minimal) to 5 (Critical) |
| `status` | choice | `todo`, `in_progress`, `completed`, `cancelled` |
| `created_at` | timestamp | Set automatically, ISO-8601 |
| `due_date` | date | ISO date, cannot be earlier than the creation date |
| `completed_at` | timestamp | Set automatically on completion, cannot precede creation |
| `estimated_minutes` | integer | 5-480 |
| `actual_minutes` | integer | 0-480, only for completed tasks |
| `tags` | list | Up to 5 tags, 2-20 characters each, de-duplicated |
| `notes` | text | Optional, up to 1000 characters |

### Allowed status changes

```
todo  ->  in_progress  ->  completed
  |           |              |
  +-----------+---------> cancelled
  ^                          |
  +--------------------------+
```

A completed task can be re-opened (completion data is cleared); a cancelled
task can return to `todo`. Everything else is rejected with a clear message.

### Focus score (priority ranking)

When many tasks are open, Momentum ranks them with a 0-100 score:

```
score = 0.5 x (priority / 5) + 0.3 x urgency + 0.2 x effort
```

| Factor | Value |
|---|---|
| urgency | overdue = 1.0, due within 2 days = 0.8, within 7 days = 0.5, later = 0.2 |
| effort | <=30 min = 1.0, <=60 = 0.8, <=120 = 0.6, longer = 0.4 |

Completed and cancelled tasks score zero. The ranking is visible in the
**Focus Now** list, the task table and the report's **Next Actions** section.

### Storage

- `data/tasks.json` is the primary store: nested tags stay a list and the file
  remains readable by a human.
- Every save writes to a temporary file and then atomically replaces the store,
  so a crash cannot produce a half-written file.
- The previous file is copied to `data/backups/tasks-<timestamp>.json`; the
  newest eight backups are kept.
- A damaged JSON file is preserved as `corrupt-<timestamp>.json`, the newest
  usable backup is restored automatically, and the user is warned.
- CSV is used for exchange (`data/samples/tasks.csv` and exports) and keeps
  tags in a `;`-separated column.

---

## 7. Productivity analysis and charts

All analysis is computed with pandas from the task list. The metrics are:

| Metric | Definition |
|---|---|
| Completion rate | completed / total tasks |
| On-time rate | completed tasks finished on or before the due date |
| Average cycle time | mean days from creation to completion |
| Focus time | sum of actual minutes / 60 |
| Estimate accuracy | mean(actual / estimate) x 100; 100% is perfect |
| Current streak | consecutive days ending today with at least one completion |
| Productivity score | 40% completion + 30% on-time + 20% estimate accuracy + 10% consistency (0-100) |

Six charts are written to `reports/figures/`:

| Chart | File |
|---|---|
| Weekly completion trend with 3-week average | `weekly_completion_trend.png` |
| Tasks by category and completion rate | `category_performance.png` |
| Priority vs completion | `priority_vs_completion.png` |
| Weekday x hour completion heatmap | `weekday_hour_heatmap.png` |
| Estimate vs actual effort | `estimate_vs_actual.png` |
| Status distribution donut | `status_donut.png` |

![Weekly completion trend](reports/figures/weekly_completion_trend.png)

![Category performance](reports/figures/category_performance.png)

![Weekday heatmap](reports/figures/weekday_hour_heatmap.png)

### Results on the sample dataset

| Metric | Value |
|---|---|
| Total tasks | 78 |
| Completed | 55 (70.5%) |
| On time | 46 of 55 (83.6%) |
| Average cycle time | 6.0 days |
| Focus time logged | 80.5 hours |
| Estimate accuracy | 102% |
| Current streak | 5 days |
| Productivity score | **82.9 / 100** |

The analysis also writes insights such as:

- Health is the strongest category at 91% completion; Finance is the weakest at
  44% with four tasks still open.
- 13 tasks are overdue; the most urgent is "Solve graph theory problem set".
- Actual effort averages 2% above estimates.
- Mondays around 19:00 are the most productive completion window.

Full output: [`reports/summary.txt`](reports/summary.txt) and
[`reports/dashboard.html`](reports/dashboard.html).

---

## 8. Testing

```bash
python -m pytest -v
```

The suite contains **156 passing tests** covering:

- valid input and normal flows (`tests/test_manager.py`, `tests/test_app.py`)
- invalid input (`tests/test_models.py`)
- boundary values - 3/120-character titles, priority 1/5, 5/480 minutes,
  5 tags, due date equal to creation date (`tests/test_models.py`)
- storage safety - atomic writes, backup pruning, corrupted-JSON recovery,
  read-only paths (`tests/test_storage.py`)
- analytics with hand-checked expected values (`tests/test_analytics.py`)
- chart and report generation (`tests/test_reports.py`)
- console parsing and retry behaviour (`tests/test_ui.py`)

Expected tail of a run:

```
============================ 156 passed in 17.63s =============================
```

See [`docs/TEST_PLAN.md`](docs/TEST_PLAN.md) for the full test-case catalogue
and [`docs/traces/10_test_run.txt`](docs/traces/10_test_run.txt) for captured
output.

---

## 9. Phase-wise evidence map

| Phase | Marks | What was delivered | Evidence |
|---|---|---|---|
| **1. Task management design and planning** | 20 | Problem statement, objectives, 13-field task schema, seven categories, priority scoring rule, status machine, storage comparison (JSON vs CSV), data-flow design, output formats | [`docs/REPORT.md` §1-2](docs/REPORT.md), field tables above |
| **2. Task implementation and file storage** | 20 | Modular CRUD, search/filter/sort, validated input, atomic JSON persistence, backups, CSV import/export, seed data | [`productivity/`](productivity), [`data/tasks.json`](data/tasks.json), [`data/samples/tasks.csv`](data/samples/tasks.csv), [`docs/traces/03_add_task.txt`](docs/traces/03_add_task.txt), [`09_csv_export.txt`](docs/traces/09_csv_export.txt) |
| **3. Productivity analysis and visualisation** | 20 | Pandas metrics, eight auto-generated insights, six labelled charts, text summary, HTML dashboard | [`productivity/analytics.py`](productivity/analytics.py), [`reports/figures/`](reports/figures), [`reports/summary.txt`](reports/summary.txt), [`reports/dashboard.html`](reports/dashboard.html) |
| **4. Testing and exception handling** | 20 | 156 automated tests (valid, invalid, boundary, robustness), custom exception hierarchy, logging, corruption recovery, graceful interruption | [`tests/`](tests), [`docs/TEST_PLAN.md`](docs/TEST_PLAN.md), [`docs/traces/10_test_run.txt`](docs/traces/10_test_run.txt) |
| **5. Final report and demonstration** | 20 | Working demonstration, screenshots, raw traces, short report, README with setup and results | [`docs/REPORT.md`](docs/REPORT.md), [`docs/screenshots/`](docs/screenshots), [`docs/traces/`](docs/traces), this README |

---

## 10. Design decisions

| Decision | Why |
|---|---|
| **JSON as the primary store** | Tasks contain a nested tag list and optional fields. JSON preserves types, stays readable and needs no database server. |
| **CSV as an exchange format** | Required for sample records and useful for spreadsheets; it is deliberately *not* the primary store because lists and types are awkward in CSV. |
| **Validation in the domain model** | Every entry point (console, CSV import, restore) shares one set of rules, so behaviour cannot drift between modules. |
| **Save before commit** | The manager writes to disk before replacing its in-memory list. A failed save therefore leaves memory and file consistent. |
| **Atomic replace** | A temporary file plus `os.replace` prevents half-written JSON if the process dies mid-save. |
| **Automatic backups** | A timestamped copy before each save makes mistakes recoverable and demonstrates defensive file handling. |
| **Pure analytics functions** | `analyse(tasks)` does not touch the disk, which makes the numbers deterministic and easy to unit-test. |
| **Headless matplotlib** | The `Agg` backend lets charts render on servers and in tests without a display. |
| **Single entry point** | `main.py` runs the menu, the demo, the seed and the report commands, satisfying the "one application" requirement. |

---

## 11. Limitations and future work

- The application is single-user and local; there is no login or cloud sync.
- Dates use local time and are stored without a timezone.
- The console uses ASCII layout by design; a browser UI would improve small-screen use.
- Possible extensions: recurring tasks, reminders, SQLite storage for large
  datasets, a Streamlit dashboard, import from calendar files, and
  multi-user profiles.
- The sample dataset is synthetic but reproducible; it exists so the analysis
  and charts are meaningful on a fresh clone.

---

## Author

**Lakshay Sorout**
Capstone project for the Python subject.

If you found this useful, star the repository.
