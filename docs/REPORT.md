# Momentum - Capstone Report

**Student:** Lakshay Sorout
**Project:** Momentum, a personal productivity manager in Python
**Repository:** <https://github.com/lakshaysorout8761-cyber/momentum-productivity-manager>
**Date:** 3 December 2026

---

## Contents

1. [Abstract](#1-abstract)
2. [Phase 1 - Task management design and planning](#2-phase-1---task-management-design-and-planning)
3. [Phase 2 - Task implementation and file storage](#3-phase-2---task-implementation-and-file-storage)
4. [Phase 3 - Productivity analysis and visualisation](#4-phase-3---productivity-analysis-and-visualisation)
5. [Phase 4 - Testing and exception handling](#5-phase-4---testing-and-exception-handling)
6. [Phase 5 - Final report and demonstration](#6-phase-5---final-report-and-demonstration)
7. [Results](#7-results)
8. [Reflection](#8-reflection)

---

## 1. Abstract

Momentum is a single Python application that helps one person plan tasks,
record what actually happened, and then look at the pattern afterwards. It is
deliberately more than a to-do list: every task carries an estimate, a
priority, a due date and a recorded effort, so the same data can be analysed
with pandas and turned into charts and a written report.

The application has three layers. A **domain layer** (`models.py`) owns the
rules - field validation, a status machine and a focus score. A **persistence
layer** (`storage.py`, `manager.py`) keeps the data safe in a JSON file with
atomic writes and rolling backups, and also speaks CSV. A **presentation
layer** (`ui.py`, `app.py`, `analytics.py`, `charts.py`, `reports.py`) provides
the menu, the analysis and the output artefacts.

The result is a console program of about 3,700 lines of application code, 156
passing automated tests, 78 reproducible sample tasks, six labelled charts, a
plain-text summary and a self-contained HTML dashboard. Every number quoted in
this report and in the README was produced by running the code on the sample
dataset, and every screenshot was rendered from captured program output rather
than typed by hand.

---

## 2. Phase 1 - Task management design and planning

### 2.1 Problem statement

People do not usually fail at productivity because they forget *what* to do.
They fail because they cannot see **what matters now**, and because they never
compare their plan with what actually happened. A paper list records intentions
but produces no feedback. A heavyweight project tool records everything but
takes more effort than the work itself.

Momentum targets that gap: fast capture, honest tracking, and an automatic
weekly review that answers three questions.

1. How much of what I planned did I finish?
2. Did I finish it when I said I would?
3. Where does my time actually go - which category, which weekday, which hour?

### 2.2 Objectives

| # | Objective | How it is met |
|---|---|---|
| O1 | Capture a task in under 30 seconds | Guided prompts with defaults and short date shortcuts (`today`, `tomorrow`, `+3`) |
| O2 | Never lose entered data | Atomic JSON writes plus timestamped backups and corruption recovery |
| O3 | Show what to work on next | Focus score combining priority, urgency and effort |
| O4 | Produce a repeatable weekly review | Pandas metrics, eight automatic insights, six charts |
| O5 | Prove the rules work | 156 automated tests including boundary and failure cases |
| O6 | Be reproducible by a marker | Seeded dataset, one entry point, one `pip install` |

### 2.3 Scope

**In scope:** one local user; create/read/update/delete; status workflow; search,
filter and sort; CSV import/export; analysis, charts and a report; automated
tests.

**Out of scope:** multi-user accounts, cloud sync, mobile UI, notifications,
calendar integration. These are listed as future work rather than half-built.

### 2.4 Task schema

The schema was designed before any code was written, because the analysis in
Phase 3 depends on it. A task that does not record `created_at`,
`completed_at`, `due_date`, `estimated_minutes` and `actual_minutes` cannot
support cycle time, on-time rate or estimate accuracy later.

| Field | Type | Required | Rule | Why it exists |
|---|---|---|---|---|
| `id` | text | auto | `TSK-0001` pattern, immutable | Stable reference for edits and traces |
| `title` | text | yes | 3-120 chars, whitespace collapsed, unique among open tasks | Human label; duplicate protection stops accidental re-entry |
| `description` | text | no | <= 500 chars | Context that does not belong in the title |
| `category` | choice | yes | one of 7 categories | Grouping for the category chart |
| `priority` | int | yes | 1 (Minimal) to 5 (Critical) | Half of the focus score; priority chart |
| `status` | choice | yes | `todo`, `in_progress`, `completed`, `cancelled` | Drives every metric |
| `created_at` | timestamp | auto | ISO-8601, set on creation | Start of the cycle time |
| `due_date` | date | yes | ISO date, not before `created_at` | On-time calculation |
| `completed_at` | timestamp | auto | required when completed, not before creation | End of the cycle time |
| `estimated_minutes` | int | yes | 5-480 | Planned effort |
| `actual_minutes` | int | conditional | 0-480, only when completed | Real effort, focus hours, accuracy |
| `tags` | list | no | <= 5 tags, 2-20 chars, de-duplicated | Flexible grouping without a second taxonomy |
| `notes` | text | no | <= 1000 chars | Free-form detail |

**Categories:** Study, Work, Health, Personal, Finance, Errands, Learning. Seven
was chosen so the category chart stays readable and each bucket is broad enough
to collect a week of real tasks.

**Priorities:** 1 Minimal, 2 Low, 3 Medium, 4 High, 5 Critical. A five-point
scale gives enough separation for ranking without inviting false precision.

### 2.5 Status machine

A free-text status field would allow nonsense such as completing an already
cancelled task. The transitions were therefore fixed in advance:

```
          +--------------------------------------+
          |                                      v
       [todo] <----------------------------> [in_progress]
          |  \                                   |
          |   \                                  v
          |    +--------------------------> [completed]
          v                                      |
      [cancelled] <------------------------------+
          |
          +------------> [todo]   (re-open a cancelled task)
```

| From | Allowed to | Notes |
|---|---|---|
| `todo` | `in_progress`, `cancelled` | Normal start, or abandon |
| `in_progress` | `todo`, `completed`, `cancelled` | Pause, finish, or abandon |
| `completed` | `in_progress` | Re-open; completion fields are cleared |
| `cancelled` | `todo` | Return to the backlog |

Everything else raises `InvalidTransitionError`. Completing a task sets
`completed_at` and defaults `actual_minutes` to the estimate if the user does
not supply it, so the analysis always has a value.

### 2.6 Focus score

Ranking by priority alone would keep a critical task at the top for a month.
Ranking by due date alone would surface trivial work. The score is a weighted
sum, expressed out of 100 for display:

```
focus = 0.5 x (priority / 5) + 0.3 x urgency + 0.2 x effort
```

| Factor | Weight | Values |
|---|---|---|
| Importance | 0.5 | `priority / 5` |
| Urgency | 0.3 | overdue 1.0; due within 2 days 0.8; within 7 days 0.5; later 0.2 |
| Effort | 0.2 | <= 30 min 1.0; <= 60 0.8; <= 120 0.6; longer 0.4 |

Completed and cancelled tasks score zero and are excluded from the Focus Now
list. The weights favour importance, because a low-priority task that is merely
old should not outrank a critical one.

### 2.7 Storage design decision

Both JSON and CSV were required, so the design question was which one owns the
data.

| Criterion | JSON | CSV |
|---|---|---|
| Nested tag list | Native | Needs a delimiter hack |
| Types preserved | Yes | Everything becomes text |
| Human readable | Yes | Yes |
| Spreadsheet friendly | No | Yes |
| Whole-file rewrite | Acceptable at this size | Acceptable |

**Decision:** JSON is the primary store; CSV is an exchange format. CSV is used
for the sample records and for export/import, but it never holds the live data,
because reading priorities, booleans and tag lists back out of text columns
invites silent corruption.

### 2.8 Data flow

```
    user input
        |
        v
  +-------------+    validate     +-----------+   save (atomic)   +--------------+
  | Console/UI  | --------------> |  Manager  | ----------------> | tasks.json   |
  +-------------+                 +-----------+                   +--------------+
        ^                               |                                |
        |                               | load at start                  | backup copy
        |                               v                                v
        |                          [Task list]                   data/backups/
        |                               |
        |                               | analyse(tasks)
        |                               v
        |                        +-------------+
        |                        |  Analytics  |  (pandas, pure function)
        |                        +-------------+
        |                          |         |
        |                 charts   |         |  summary / HTML
        |                          v         v
        |                   reports/figures  reports/summary.txt
        +------------------  reports/dashboard.html
```

### 2.9 Planned output formats

| Output | Format | Audience |
|---|---|---|
| Menu and tables | Console text, optional ANSI colour | The user, live |
| Store | JSON with a schema envelope | The application, and a curious marker |
| Sample records | CSV, UTF-8 with BOM for Excel | Submission requirement |
| Summary | Plain text | Quick review, easy to paste |
| Dashboard | Single HTML file with base64 images | Anyone with a browser, no install |
| Charts | Six PNG files | Report and README |

### 2.10 Phase 1 evidence

- Schema, status machine and scoring tables: this section and README section 6.
- Storage comparison and the decision record: section 2.7.
- Data-flow diagram: section 2.8.
- The design is enforced in code, not just described: see
  `productivity/models.py` and the corresponding tests.

---

## 3. Phase 2 - Task implementation and file storage

### 3.1 Module layout

The application is split by responsibility so that each file can be understood
and tested on its own.

| Module | Lines | Responsibility |
|---|---|---|
| `productivity/models.py` | 381 | `Task` dataclass, validation, scoring, status machine |
| `productivity/storage.py` | 260 | Atomic JSON store, backups, corruption recovery, CSV helpers |
| `productivity/manager.py` | 341 | CRUD, search, filter, sort, ID allocation, CSV merge |
| `productivity/ui.py` | 331 | Table formatting, validated prompts, console abstraction |
| `productivity/app.py` | 579 | Menu controller and the nine workflows |
| `productivity/analytics.py` | 383 | Pandas frames, metrics, insights |
| `productivity/charts.py` | 403 | Six chart builders |
| `productivity/reports.py` | 201 | Text summary and HTML dashboard |
| `productivity/seed.py` | 290 | Reproducible sample dataset |
| `productivity/demo.py` | 243 | Scripted session and trace capture |
| `productivity/config.py` | 74 | Paths and constants |
| `productivity/errors.py` | 43 | Exception hierarchy |
| `main.py` | 155 | CLI: `menu`, `demo`, `seed`, `report` |

### 3.2 Create, read, update, delete

**Create.** `TaskManager.add_task()` validates through the `Task` constructor,
checks for a duplicate *active* title, allocates the next ID, saves, and only
then appends to the in-memory list. If the save fails, memory is untouched - a
test asserts exactly this (`test_failed_save_does_not_change_memory`).

**Read.** The list screen prints counts, a ranked Focus Now list and a table of
open tasks. Lookups accept a unique ID prefix (`TSK-00`), are case-insensitive,
and reject ambiguous prefixes with a clear message.

**Update.** `update_task()` accepts only whitelisted fields. It deliberately
refuses `status` and points the caller at `change_status()`, so the status
machine cannot be bypassed through a generic edit.

**Delete.** Deleting requires an explicit `y`, prints the task being removed,
and re-saves the store.

### 3.3 Validation at the boundary

All rules live in `Task.__post_init__`, so the console, the CSV importer and the
backup restorer share one definition of "valid". Examples of enforced rules:

- title length, whitespace normalisation and duplicate detection;
- priority 1-5, estimate 5-480, actual 0-480;
- due date not earlier than creation date;
- `completed_at` required with `completed`, forbidden otherwise;
- at most five tags, each 2-20 characters, de-duplicated case-insensitively;
- status must be one of the four known values.

The console does not rely on the model alone: `ask_int`, `ask_date`,
`choose` and `confirm` re-prompt on bad input and preserve the rest of the form.
Typing `cancel` at any prompt leaves the action without changing data.

### 3.4 JSON storage with atomic writes

The store is a single JSON document with a small envelope:

```json
{
  "schema_version": 1,
  "meta": { "updated_at": "2026-12-03T10:53:39", "task_count": 78 },
  "tasks": [ { "id": "TSK-0001", "title": "...", "tags": ["college"] } ]
}
```

The envelope makes the file self-describing and gives future migrations a hook.
Writes follow a strict sequence:

1. create `data/` and `data/backups/`;
2. copy the existing store to `data/backups/tasks-<timestamp>.json`;
3. prune backups beyond the newest eight;
4. serialise into a temporary file in the same directory;
5. `os.replace()` the temporary file over the store.

`os.replace` is atomic on the same filesystem, so a crash leaves either the old
file or the new one - never a half-written document. Any `OSError` is wrapped in
`StorageError` with a message the UI can show.

### 3.5 Corruption recovery

On load the store is parsed and shape-checked (`tasks` must be a list). If it
fails:

1. the damaged file is preserved as `data/backups/corrupt-<timestamp>.json`;
2. backups are tried newest-first, and the first one that loads is restored
   and immediately re-saved as the live store;
3. if no backup is usable, the application starts from an empty list;
4. in every case `last_warning` explains what happened, and the UI shows it.

This is exercised by three tests: recovery from a good backup, starting fresh
with no backup, and rejecting a payload with the wrong shape.

### 3.6 CSV exchange

- **Export** writes UTF-8 with a BOM so Excel opens it correctly, and joins tags
  with `; `.
- **Import** validates a required header, parses each row into a `Task`, and
  collects row-level errors instead of aborting. A report states how many rows
  were imported and why each skipped row was rejected.
- CSV is also used for the committed sample records
  (`data/samples/tasks.csv`, 78 rows).

### 3.7 Sample dataset

`productivity/seed.py` builds 78 tasks across eight weeks relative to a
reference date: 14 Study, 14 Work, 11 Health, 11 Personal, 10 Learning, 9
Errands and 9 Finance. It deliberately includes completed, open, cancelled and
overdue work so every chart and every metric has something to show. The data is
synthetic but deterministic, which is why the numbers in this report can be
reproduced with `python main.py seed --force`.

### 3.8 Phase 2 evidence

| Requirement | Evidence |
|---|---|
| Create, edit, delete | `productivity/manager.py`; traces `03_add_task.txt`, `06_delete_task.txt` |
| Search, filter, sort | `TaskManager.search()` / `sort_tasks()`; trace `04_search_filter_sort.txt` |
| JSON storage | `data/tasks.json` (78 tasks) |
| CSV storage | `data/samples/tasks.csv` (78 rows); trace `09_csv_export.txt` |
| Validation | `productivity/models.py`, `productivity/ui.py`; trace `03_add_task.txt` shows four rejected inputs |
| Data safety | atomic write, eight rolling backups, corruption recovery in `productivity/storage.py` |

---

## 4. Phase 3 - Productivity analysis and visualisation

### 4.1 Approach

`analyse(tasks, today, generated_at)` is a pure function: it reads `Task`
objects and returns an `AnalyticsResult` containing metrics, five pandas frames
(`category`, `priority`, `weekly`, `heatmap`, `scatter`), a status series and a
list of insight strings. It never writes to disk and never mutates its input,
so the numbers are deterministic and can be unit-tested with hand-checked
values.

### 4.2 Metrics

| Metric | Formula | Why it matters |
|---|---|---|
| Completion rate | completed / total | The headline progress number |
| On-time rate | completed with `completed_at <= due_date` / completed | Distinguishes finishing from finishing on time |
| Average cycle time | mean(`completed_at - created_at`) in days | How long work really takes |
| Focus hours | sum(`actual_minutes`) / 60 | Real effort, not estimates |
| Estimate accuracy | mean(`actual / estimated`) x 100 | 100% means estimates were perfect |
| Current streak | consecutive days ending today with >= 1 completion | Habit signal |
| Busiest weekday/hour | mode of completion timestamps | When deep work actually happens |
| Productivity score | 40% completion + 30% on-time + 20% accuracy + 10% consistency | One number for the dashboard |

Accuracy is clamped when displayed so a single wild outlier cannot dominate the
score, and the empty-dataset path returns zeros plus a friendly message rather
than dividing by zero.

### 4.3 Pandas techniques used

The analysis is not a thin wrapper around `value_counts()`. It demonstrates:

- type conversion with `pd.to_datetime(..., errors="coerce")` and explicit
  null handling;
- derived columns (cycle time, on-time flag, week start via
  `dt.normalize() - to_timedelta(day_of_week)`);
- `groupby().agg()` with named aggregations for the category table;
- `reindex()` to force all seven categories and all five priorities to appear
  even when a level has no tasks;
- a Monday-to-Sunday reindex on the weekly frame so gaps become real zeros
  instead of holes in the line;
- `rolling(3)` for a smoothed trend;
- a pivot table reshaped into a weekday x hour matrix for the heatmap;
- merge/join of completed tasks with their own fields for the estimate-vs-actual
  scatter.

### 4.4 Charts

Six charts are written to `reports/figures/`, each with a title, axis labels and
a colour-blind-friendly palette. They are rendered with the `Agg` backend so
they also work headless in tests.

| # | Chart | What it shows | Design choice |
|---|---|---|---|
| 1 | Weekly completion trend | Completed, created and due per week plus a 3-week rolling average | Gaps are filled with zero so the trend is honest |
| 2 | Category performance | Completed vs open per category with completion % labels | Two stacked series avoid a second axis |
| 3 | Priority vs completion | Completion rate for each priority level | Makes "everything is urgent" visible |
| 4 | Weekday x hour heatmap | When tasks are actually completed | Reveals the real deep-work window |
| 5 | Estimate vs actual effort | Scatter around the perfect-estimate line | Outliers beyond the axis are labelled |
| 6 | Status distribution donut | Completed / open / cancelled share | Single glance at the backlog |

![Weekly completion trend](../reports/figures/weekly_completion_trend.png)

![Category performance](../reports/figures/category_performance.png)

![Weekday heatmap](../reports/figures/weekday_hour_heatmap.png)

### 4.5 Written insights and reports

Alongside the numbers, the analysis generates eight plain-English insights, for
example:

> 2. Health is your strongest area at 91% completion, while Finance lags at 44%
>    (4 task(s) still open).
>
> 5. Actual effort averaged 2% above estimates (102% of planned minutes used).
>
> 6. You complete the most tasks on Mondays around 19:00. Protect that window
>    for deep work.

These are produced from the frames with explicit thresholds, not hard-coded
strings; changing the data changes the sentences.

Two report artefacts are written:

- `reports/summary.txt` - the same dashboard the console prints, suitable for
  pasting into a submission.
- `reports/dashboard.html` - a single self-contained file. The six PNGs are
  embedded as base64 data URIs, so the file can be emailed or opened offline
  with no broken links.

### 4.6 Phase 3 evidence

| Requirement | Evidence |
|---|---|
| Pandas analysis | `productivity/analytics.py`; `reports/summary.txt` |
| Multiple metrics | Eight metrics, section 4.2 |
| Visualisation | `productivity/charts.py`; `reports/figures/*.png` (six files) |
| Interpreted output | Eight generated insights; `docs/traces/07_analysis_summary.txt` |
| Portable report | `reports/dashboard.html` |

---

## 5. Phase 4 - Testing and exception handling

### 5.1 Strategy

Testing follows the same layer split as the code:

| Layer | File | Focus |
|---|---|---|
| Domain | `tests/test_models.py` | Validation, boundaries, scoring, status machine |
| Persistence | `tests/test_storage.py` | Atomic writes, backups, corruption, CSV |
| Application | `tests/test_manager.py` | CRUD, search, sort, ID allocation, failed-save safety |
| Analysis | `tests/test_analytics.py` | Hand-checked metrics and frames, empty dataset |
| Output | `tests/test_reports.py` | Summary, HTML, chart files and PNG signatures |
| Interface | `tests/test_ui.py` | Formatting, retry loops, cancellation, EOF |
| End-to-end | `tests/test_app.py` | Scripted menu sessions, seed and report commands |

Every test runs against a `tmp_path` store, so the real `data/` folder is never
touched and the suite is order-independent. Time is injected through a clock
callable (`TaskManager(storage, clock=...)`) so "today" is fixed at
2026-12-03 and date assertions are stable.

### 5.2 Coverage of the required categories

**Valid input.** Full create/complete/export flows, prefix resolution, sorting,
CSV round-trip, report generation.

**Invalid input.** Unknown category, out-of-range priority, impossible date,
unknown status, unknown sort key, unknown ID, unknown update field, bad CSV
header, malformed JSON.

**Boundary values.** Titles of exactly 3 and 120 characters; priorities 1 and
5; estimates of 5 and 480 minutes; zero and five tags; due date equal to
creation date; urgency and effort factor boundaries; empty datasets.

**Robustness.** Failed save leaves memory unchanged; corrupted store recovers
the newest good backup; no backup means a clean start; backup pruning keeps
exactly eight files; closed stdin and `Ctrl+C` exit gracefully; ambiguous ID
prefixes are rejected rather than guessed.

### 5.3 Results

```
$ python -m pytest -v
...
============================ 156 passed in 17.63s =============================
```

The suite is fast enough to run on every change. The full verbose output is
captured in [`docs/traces/10_test_run.txt`](traces/10_test_run.txt) and rendered
as a screenshot in `docs/screenshots/10_test_run.png`.

### 5.4 Exception handling

| Exception | Raised when | Handled by |
|---|---|---|
| `MomentumError` | Base class for all recoverable errors | Top-level `except MomentumError` |
| `ValidationError` | A field breaks a business rule | Prompts re-ask; menu shows the message |
| `InvalidTransitionError` | Illegal status change | Status screen explains allowed moves |
| `TaskNotFoundError` | ID does not exist | Lookup prompts repeat |
| `DuplicateTaskError` | Active task with the same title | Add/edit screen explains, keeps the form |
| `StorageError` | File cannot be read or written | Menu reports it; memory is not changed |
| `ExportError` | A report or export fails | Reported without crashing |
| `ExitRequested` | `Ctrl+C` or closed stdin | Clean exit path, data already saved |

`main.py` installs a top-level handler: known errors print a single friendly
line, unexpected errors print a short message and the full traceback is written
to `logs/app.log` with a timestamp. The user never sees a raw stack trace on the
happy path, and the log gives enough detail to debug.

### 5.5 Phase 4 evidence

| Requirement | Evidence |
|---|---|
| Test suite | `tests/` (7 files, 156 tests) |
| Valid / invalid / boundary cases | Sections 5.2; `tests/test_models.py` |
| Exception handling | `productivity/errors.py`; handlers in `main.py`, `app.py` |
| Proof of run | `docs/traces/10_test_run.txt`, `docs/screenshots/10_test_run.png` |
| Test catalogue | [`docs/TEST_PLAN.md`](TEST_PLAN.md) |

---

## 6. Phase 5 - Final report and demonstration

### 6.1 Demonstration

The demonstration is scripted so it is repeatable in front of a marker:

```bash
python main.py seed --force     # reproducible 78-task dataset
python main.py demo             # drives the real app, captures traces
python main.py report           # rebuilds summary, charts, dashboard
python -m pytest -v             # 156 tests
```

`python main.py demo` is not a mock-up. It constructs the real `TaskManager`,
`App`, `analyse()` and chart code against a disposable copy of the data in
`data/demo/`, and mirrors every printed line into `docs/traces/`. The scripted
sequence is:

| Step | Trace file | What it proves |
|---|---|---|
| 1 | `01_start_screen.txt` | Banner, data-store summary, main menu |
| 2 | `02_task_list.txt` | Counts, focus ranking, open-task table |
| 3 | `03_add_task.txt` | Successful create and four rejected inputs |
| 4 | `04_search_filter_sort.txt` | Category filter and due-date sort |
| 5 | `05_complete_task.txt` | Completion with actual effort and on-time result |
| 6 | `06_delete_task.txt` | Confirmed deletion |
| 7 | `07_analysis_summary.txt` | Full pandas report and insights |
| 8 | `08_charts_and_reports.txt` | Generated chart, summary and dashboard paths |
| 9 | `09_csv_export.txt` | CSV export and its first rows |
| 10 | `10_test_run.txt` | Verbose pytest output, 156 passed |

After the walkthrough the demo removes the temporary task it created, so the
final 78-task state matches `data/tasks.json` and `data/samples/tasks.csv`.
Charts and reports are generated after that point, which is why every artefact
in the repository is internally consistent.

### 6.2 Screenshots

The PNGs in `docs/screenshots/` are rendered by
`scripts/render_screenshots.py` from the captured traces. The renderer wraps
long lines, paginates the analysis report, and uses a dark terminal theme. No
screenshot contains text that was typed by hand, which avoids the common
mismatch between screenshots and real output.

### 6.3 Documentation set

| File | Purpose |
|---|---|
| `README.md` | Setup, usage, architecture, results, phase map |
| `docs/Momentum_Capstone_Report.pdf` | Printable submission PDF (plain layout, colour charts only) |
| `docs/REPORT.md` | This report |
| `docs/TEST_PLAN.md` | Test catalogue mapped to the required categories |
| `docs/traces/` | Raw console output from real runs |
| `docs/screenshots/` | Rendered captures of those traces |
| `reports/summary.txt` | Text dashboard |
| `reports/dashboard.html` | Self-contained visual dashboard |

`scripts/build_report_pdf.py` builds the printable submission PDF with a small
layout engine of its own, so the document is reproducible from the repository.
Pages are monochrome, with thin rules for tables and no coloured panels; colour
appears only inside the six charts, which are embedded as images.

---

## 7. Results

All figures below come from `python main.py report` on the committed sample
dataset.

| Metric | Value |
|---|---|
| Total tasks | 78 |
| Completed | 55 (70.5%) |
| Still open | 19 |
| Cancelled | 4 |
| Overdue | 13 |
| On-time completion | 46 of 55 (83.6%) |
| Average cycle time | 6.0 days |
| Focus time logged | 80.5 hours |
| Estimate accuracy | 102% |
| Current streak | 5 days |
| Productivity score | **82.9 / 100** |

Category breakdown:

| Category | Total | Done | Open | Late | Focus h | Rate |
|---|---:|---:|---:|---:|---:|---:|
| Study | 14 | 10 | 3 | 2 | 16.6 | 71% |
| Work | 14 | 10 | 4 | 1 | 9.7 | 71% |
| Health | 11 | 10 | 1 | 1 | 14.8 | 91% |
| Personal | 11 | 7 | 3 | 3 | 9.3 | 64% |
| Learning | 10 | 6 | 3 | 2 | 11.3 | 60% |
| Errands | 9 | 8 | 1 | 1 | 11.7 | 89% |
| Finance | 9 | 4 | 4 | 3 | 7.2 | 44% |

**Reading the result.** Overall completion is healthy, but the score is held
back by overdue work (13 tasks) and by Finance, where four tasks remain open and
three were late. Health and Errands show that the user finishes what is routine
and time-boxed; Finance and Learning are where avoidance shows up. That is
exactly the kind of conclusion a list alone cannot produce.

---

## 8. Reflection

**What worked.** Designing the schema and the status machine before writing the
menu meant the analysis had the fields it needed later; nothing had to be
retrofitted. Keeping `analyse()` pure made the analytics tests trivial to write
with hand-checked numbers. Making the demo drive the real code, and rendering
screenshots from its captured output, removed any risk of the submission
disagreeing with the program.

**What was harder than expected.** File safety is easy to claim and easy to get
wrong. The first storage draft wrote directly to the store, so an interrupted
save could truncate it. The final version writes a temporary file, snapshots the
old store first, and treats a malformed payload as corruption rather than
crashing - and each of those behaviours has a test. The second surprise was
date handling: mixing naive dates and timestamps produced off-by-one cycle
times until every comparison was normalised to a date.

**What I would do next.** Add recurring tasks and reminders, which are the main
reason a user would stop using a local tool. Move the store to SQLite once the
list grows past a few thousand rows, since whole-file rewrites stop being cheap.
And add a small Streamlit view over the same `analytics.py`, which would prove
that the analysis layer really is independent of the console.

**What the project demonstrates.** A single Python application that covers the
full arc: a designed data model, safe persistence, a real pandas analysis,
labelled visualisations, a tested and defensive codebase, and documentation that
a marker can follow from `git clone` to a reproduced result.
