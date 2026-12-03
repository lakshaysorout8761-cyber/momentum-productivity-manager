"""Build the print-ready submission PDF for the Momentum capstone.

The document is deliberately plain: black text on white pages, thin rules for
tables and no coloured panels. Colour is used only inside the six analysis
charts, which are embedded as images.

Everything is laid out with matplotlib so the build needs no extra dependency
beyond the ones already in ``requirements.txt``.

Run with:
    python scripts/build_report_pdf.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.font_manager import FontProperties
from matplotlib.figure import Figure
from matplotlib.image import imread

ROOT = Path(__file__).resolve().parent.parent
FIG_DIR = ROOT / "reports" / "figures"
OUTPUT = ROOT / "docs" / "Momentum_Capstone_Report.pdf"

# ---------------------------------------------------------------------------
# Page geometry (A4, points)
# ---------------------------------------------------------------------------
PAGE_W, PAGE_H = 595.276, 841.89
M_LEFT, M_RIGHT = 64, 56
M_TOP, M_BOTTOM = 58, 64
CONTENT_W = PAGE_W - M_LEFT - M_RIGHT

SERIF = "DejaVu Serif"
MONO = "DejaVu Sans Mono"
BODY = 10.2
LEAD = 14.4

BLACK = "black"
RULE = 0.6
THIN = 0.3

# ---------------------------------------------------------------------------
# Text measurement
# ---------------------------------------------------------------------------
_measure_figure = Figure(figsize=(6, 6), dpi=72)
_measure_canvas = FigureCanvasAgg(_measure_figure)
_renderer = _measure_canvas.get_renderer()


def measure(text: str, size: float, weight: str = "normal", family: str = SERIF) -> float:
    """Width of ``text`` in points."""
    prop = FontProperties(family=family, size=size, weight=weight)
    width, _, _ = _renderer.get_text_width_height_descent(text, prop, False)
    return width


def wrap_text(
    text: str,
    width: float,
    size: float,
    weight: str = "normal",
    family: str = SERIF,
) -> list[str]:
    """Greedy word wrap using real font metrics; long words are split."""
    words = text.split()
    if not words:
        return [""]

    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if measure(candidate, size, weight, family) <= width:
            current = candidate
            continue

        if current:
            lines.append(current)
            current = ""

        while measure(word, size, weight, family) > width:
            cut = len(word)
            while cut > 1 and measure(word[:cut], size, weight, family) > width:
                cut -= 1
            lines.append(word[:cut])
            word = word[cut:]
        current = word

    if current:
        lines.append(current)
    return lines or [""]


# ---------------------------------------------------------------------------
# Document builder
# ---------------------------------------------------------------------------
class Document:
    def __init__(self, pdf: PdfPages, toc_pages: dict[str, int] | None, total: int | None):
        self.pdf = pdf
        self.toc_pages = toc_pages or {}
        self.total = total
        self.page_no = 0
        self.fig: Figure | None = None
        self.ax = None
        self.y = M_TOP
        self.section_pages: dict[str, int] = {}

    # -- pages ----------------------------------------------------------
    def new_page(self) -> None:
        if self.fig is not None:
            self.finish_page()

        self.page_no += 1
        self.fig = Figure(figsize=(PAGE_W / 72, PAGE_H / 72))
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, PAGE_W)
        self.ax.set_ylim(PAGE_H, 0)
        self.ax.axis("off")
        self.ax.set_facecolor("white")
        self.fig.patch.set_facecolor("white")
        self.y = M_TOP

    def finish_page(self) -> None:
        if self.fig is None:
            return
        if self.page_no > 1:
            self.ax.plot(
                [M_LEFT, PAGE_W - M_RIGHT],
                [PAGE_H - 44, PAGE_H - 44],
                color=BLACK,
                lw=0.4,
            )
            self.ax.text(
                M_LEFT,
                PAGE_H - 34,
                "Momentum - Capstone Project Report",
                fontsize=7.6,
                family=SERIF,
                color=BLACK,
                va="center",
            )
            counter = f"Page {self.page_no}"
            if self.total:
                counter = f"Page {self.page_no} of {self.total}"
            self.ax.text(
                PAGE_W - M_RIGHT,
                PAGE_H - 34,
                counter,
                fontsize=7.6,
                family=SERIF,
                color=BLACK,
                ha="right",
                va="center",
            )
        self.pdf.savefig(self.fig)
        plt.close(self.fig)
        self.fig = None

    def ensure(self, height: float) -> None:
        if self.y + height > PAGE_H - M_BOTTOM:
            self.new_page()

    # -- primitives -----------------------------------------------------
    def _text(
        self,
        x: float,
        y: float,
        text: str,
        size: float = BODY,
        weight: str = "normal",
        family: str = SERIF,
        style: str = "normal",
        ha: str = "left",
    ) -> None:
        self.ax.text(
            x,
            y,
            text,
            fontsize=size,
            fontweight=weight,
            fontfamily=family,
            fontstyle=style,
            color=BLACK,
            ha=ha,
            va="top",
        )

    def h1(self, title: str, record: bool = True) -> None:
        self.new_page()
        if record:
            self.section_pages[title] = self.page_no
        self.y += 4
        self._text(M_LEFT, self.y, title, size=16, weight="bold")
        self.y += 23
        self.ax.plot([M_LEFT, PAGE_W - M_RIGHT], [self.y, self.y], color=BLACK, lw=0.8)
        self.y += 13

    def h2(self, title: str) -> None:
        self.ensure(46)
        self.y += 3
        self._text(M_LEFT, self.y, title, size=12.2, weight="bold")
        self.y += 20

    def h3(self, title: str) -> None:
        self.ensure(36)
        self.y += 1
        self._text(M_LEFT, self.y, title, size=10.8, weight="bold")
        self.y += 17

    def p(
        self,
        text: str,
        size: float = BODY,
        lead: float = LEAD,
        before: float = 0,
        after: float = 7,
    ) -> None:
        self.y += before
        for line in wrap_text(text, CONTENT_W, size):
            if self.y + lead > PAGE_H - M_BOTTOM:
                self.new_page()
            self._text(M_LEFT, self.y, line, size=size)
            self.y += lead
        self.y += after

    def bullets(self, items: list[str], size: float = BODY, lead: float = LEAD) -> None:
        for item in items:
            lines = wrap_text(item, CONTENT_W - 16, size)
            self.ensure(lead * min(len(lines), 2) + 2)
            self._text(M_LEFT, self.y, "\u2022", size=size)
            for line in lines:
                if self.y + lead > PAGE_H - M_BOTTOM:
                    self.new_page()
                self._text(M_LEFT + 14, self.y, line, size=size)
                self.y += lead
            self.y += 2
        self.y += 5

    def numbered(self, items: list[str], size: float = BODY) -> None:
        for index, item in enumerate(items, start=1):
            lines = wrap_text(item, CONTENT_W - 20, size)
            self.ensure(LEAD * min(len(lines), 2) + 2)
            self._text(M_LEFT, self.y, f"{index}.", size=size)
            for line in lines:
                if self.y + LEAD > PAGE_H - M_BOTTOM:
                    self.new_page()
                self._text(M_LEFT + 18, self.y, line, size=size)
                self.y += LEAD
            self.y += 2
        self.y += 5

    def code(self, text: str, size: float = 8.5, lead: float = 11.6) -> None:
        self.y += 3
        output: list[str] = []
        for line in text.strip("\n").splitlines():
            if measure(line, size, family=MONO) <= CONTENT_W - 14:
                output.append(line)
            else:
                output.extend(wrap_text(line, CONTENT_W - 14, size, family=MONO))
        block_height = len(output) * lead
        if block_height < PAGE_H - M_TOP - M_BOTTOM - 20:
            self.ensure(block_height + 4)
        for line in output:
            if self.y + lead > PAGE_H - M_BOTTOM:
                self.new_page()
            self._text(M_LEFT + 12, self.y, line, size=size, family=MONO)
            self.y += lead
        self.y += 9

    def table(
        self,
        headers: list[str],
        rows: list[list[str]],
        widths: list[float],
        size: float = 8.8,
        lead: float = 11.4,
        pad: float = 4.4,
    ) -> None:
        total = sum(widths)
        columns = [CONTENT_W * w / total for w in widths]
        pad_x = 3.2

        def cell_lines(value: str, width: float, bold: bool) -> list[str]:
            return wrap_text(
                str(value),
                width - 2 * pad_x,
                size,
                weight="bold" if bold else "normal",
            )

        def row_height(cells: list[list[str]]) -> float:
            return max(len(lines) for lines in cells) * lead + 2 * pad

        def draw_header() -> None:
            cells = [
                cell_lines(head, columns[i], True) for i, head in enumerate(headers)
            ]
            height = row_height(cells)
            x = M_LEFT
            for index, lines in enumerate(cells):
                for offset, line in enumerate(lines):
                    self._text(
                        x + pad_x,
                        self.y + pad + offset * lead,
                        line,
                        size=size,
                        weight="bold",
                    )
                x += columns[index]
            self.y += height
            self.ax.plot(
                [M_LEFT, PAGE_W - M_RIGHT], [self.y, self.y], color=BLACK, lw=RULE
            )
            self.y += 2

        self.y += 2
        header_cells = [
            cell_lines(head, columns[i], True) for i, head in enumerate(headers)
        ]
        self.ensure(row_height(header_cells) + lead * 2)
        draw_header()

        for row in rows:
            cells = [
                cell_lines(value, columns[i], False) for i, value in enumerate(row)
            ]
            height = row_height(cells)
            if self.y + height > PAGE_H - M_BOTTOM:
                self.new_page()
                draw_header()
            x = M_LEFT
            for index, lines in enumerate(cells):
                for offset, line in enumerate(lines):
                    self._text(
                        x + pad_x, self.y + pad + offset * lead, line, size=size
                    )
                x += columns[index]
            self.y += height
            self.ax.plot(
                [M_LEFT, PAGE_W - M_RIGHT], [self.y, self.y], color=BLACK, lw=THIN
            )
            self.y += 1
        self.y += 10

    def image(self, filename: str, caption: str, width: float = CONTENT_W) -> None:
        path = FIG_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"missing chart: {path}")
        picture = imread(path)
        height = width * picture.shape[0] / picture.shape[1]
        if self.y + height + 24 > PAGE_H - M_BOTTOM:
            self.new_page()
        self.ax.imshow(
            picture,
            extent=(M_LEFT, M_LEFT + width, self.y + height, self.y),
            aspect="auto",
            interpolation="lanczos",
        )
        self.y += height + 5
        self._text(M_LEFT, self.y, caption, size=8.5, style="italic")
        self.y += 19

    def spacer(self, height: float = 8) -> None:
        self.y += height

    # -- cover and contents ---------------------------------------------
    def cover(self) -> None:
        self.new_page()
        self.ax.plot([M_LEFT, PAGE_W - M_RIGHT], [96, 96], color=BLACK, lw=0.8)
        self.ax.text(
            PAGE_W / 2, 118, "CAPSTONE PROJECT REPORT",
            ha="center", fontsize=9.5, family=SERIF, color=BLACK, va="top",
        )
        self.ax.text(
            PAGE_W / 2, 186, "MOMENTUM",
            ha="center", fontsize=34, fontweight="bold", family=SERIF, color=BLACK, va="top",
        )
        self.ax.text(
            PAGE_W / 2, 232, "Personal Productivity Manager in Python",
            ha="center", fontsize=14, family=SERIF, color=BLACK, va="top",
        )
        self.ax.plot(
            [PAGE_W / 2 - 84, PAGE_W / 2 + 84], [262, 262], color=BLACK, lw=0.5
        )
        self.ax.text(
            PAGE_W / 2, 284,
            "Plan the work. Track the progress. See the pattern.",
            ha="center", fontsize=10.5, style="italic", family=SERIF, color=BLACK, va="top",
        )

        details = [
            ("Submitted by", "Lakshay Sorout"),
            ("Subject", "Python Programming"),
            ("Date", "3 December 2026"),
            ("Repository", "github.com/lakshaysorout8761-cyber/"),
        ]
        y = 384
        for label, value in details:
            self.ax.text(
                M_LEFT + 46, y, label,
                fontsize=9.6, family=SERIF, color=BLACK, va="top",
            )
            self.ax.text(
                M_LEFT + 168, y, value,
                fontsize=9.6, family=SERIF, color=BLACK, va="top",
            )
            y += 24
        self.ax.text(
            M_LEFT + 168, y - 10,
            "momentum-productivity-manager",
            fontsize=9.6, family=SERIF, color=BLACK, va="top",
        )

        self.ax.plot([M_LEFT, PAGE_W - M_RIGHT], [560, 560], color=BLACK, lw=0.6)
        note = (
            "This report covers all five project phases: design and planning, "
            "implementation and file storage, productivity analysis and "
            "visualisation, testing and exception handling, and final "
            "documentation and demonstration."
        )
        for offset, line in enumerate(wrap_text(note, 400, 9.6)):
            self.ax.text(
                M_LEFT + 40, 584 + offset * 13.8, line,
                fontsize=9.6, family=SERIF, color=BLACK, va="top",
            )
        note2 = (
            "The application, automated tests, sample records and captured "
            "output are included in the repository listed above. Every figure "
            "and result in this document was produced by running that code on "
            "the included 78-task sample dataset."
        )
        for offset, line in enumerate(wrap_text(note2, 400, 9.6)):
            self.ax.text(
                M_LEFT + 40, 640 + offset * 13.8, line,
                fontsize=9.6, family=SERIF, color=BLACK, va="top",
            )

    def contents(self, entries: list[str]) -> None:
        self.ensure(120)
        self._text(M_LEFT, self.y, "Contents", size=14, weight="bold")
        self.y += 26
        for title in entries:
            self.ensure(22)
            page = self.toc_pages.get(title)
            label = title
            self._text(M_LEFT, self.y, label, size=10.2)
            number = str(page) if page else "..."
            number_width = measure(number, 10.2)
            end = PAGE_W - M_RIGHT - number_width - 8
            start = M_LEFT + measure(label, 10.2) + 8
            if start < end:
                self.ax.plot(
                    [start, end], [self.y + 5, self.y + 5],
                    color=BLACK, lw=0.4, linestyle=(0, (1, 2.4)),
                )
            self._text(PAGE_W - M_RIGHT, self.y, number, size=10.2, ha="right")
            self.y += 20
        self.y += 14


# ---------------------------------------------------------------------------
# Content
# ---------------------------------------------------------------------------
def compose(doc: Document) -> None:
    # -- front matter ---------------------------------------------------
    doc.cover()

    doc.new_page()
    doc._text(M_LEFT, doc.y, "Abstract", size=14, weight="bold")
    doc.y += 26
    doc.p(
        "Momentum is a single Python application for planning tasks, recording "
        "the effort they actually take, and reviewing the result with pandas. "
        "It was built for the capstone project and covers all five assessment "
        "phases in one integrated program rather than a set of unrelated "
        "scripts. Tasks are stored in an atomic JSON file with rolling "
        "backups, exchanged through CSV, and validated by one shared domain "
        "model. A console interface exposes nine workflows.",
        after=10,
    )
    doc.p(
        "An analysis layer turns the same task records into eight productivity "
        "metrics, eight written insights, six labelled matplotlib charts, a "
        "plain-text summary and a self-contained HTML dashboard. The project "
        "is supported by 156 automated pytest cases covering valid, invalid, "
        "boundary and failure behaviour. On the included 78-task sample "
        "dataset, Momentum reports a 70.5% completion rate, 83.6% on-time "
        "completion and a productivity score of 82.9 out of 100.",
        after=12,
    )

    doc.contents(
        [
            "1. Introduction",
            "2. Phase 1 - Design and Planning",
            "3. Phase 2 - Implementation and File Storage",
            "4. Phase 3 - Productivity Analysis and Visualisation",
            "5. Phase 4 - Testing and Exception Handling",
            "6. Phase 5 - Report and Demonstration",
            "7. Results",
            "8. Reflection",
            "Appendix A - How to Run",
            "Appendix B - Repository Map",
        ]
    )

    # -- 1 introduction -------------------------------------------------
    doc.h1("1. Introduction")
    doc.h2("1.1 Problem statement")
    doc.p(
        "People rarely fail at productivity because they forget what to do. "
        "They fail because they cannot see what matters now, and because they "
        "never compare their plan with what actually happened. A paper list "
        "records intentions but produces no feedback. A heavyweight project "
        "tool records everything but takes more effort than the work itself.",
    )
    doc.p(
        "Momentum targets that gap: fast capture, honest tracking, and an "
        "automatic review that answers three questions. How much of what I "
        "planned did I finish? Did I finish it when I said I would? And where "
        "does my time actually go - which category, which weekday, which hour?",
    )

    doc.h2("1.2 Objectives")
    doc.table(
        ["#", "Objective", "How it is met"],
        [
            ["O1", "Capture a task in under 30 seconds",
             "Guided prompts with defaults and date shortcuts (today, tomorrow, +3)"],
            ["O2", "Never lose entered data",
             "Atomic JSON writes, timestamped backups and corruption recovery"],
            ["O3", "Show what to work on next",
             "Focus score combining priority, urgency and effort"],
            ["O4", "Produce a repeatable review",
             "Pandas metrics, eight insights and six labelled charts"],
            ["O5", "Prove the rules work",
             "156 automated tests including boundary and failure cases"],
            ["O6", "Be reproducible by a marker",
             "Seeded dataset, one entry point, one dependency install"],
        ],
        widths=[0.06, 0.36, 0.58],
    )

    doc.h2("1.3 Scope")
    doc.p(
        "In scope: one local user; create, read, update and delete; a status "
        "workflow; search, filter and sort; CSV import and export; analysis, "
        "charts and reports; automated tests. Out of scope: multi-user "
        "accounts, cloud sync, a mobile interface, notifications and calendar "
        "integration. These are listed as future work rather than half-built.",
    )

    # -- 2 phase 1 ------------------------------------------------------
    doc.h1("2. Phase 1 - Design and Planning")
    doc.p(
        "The schema was designed before any code was written, because the "
        "analysis in Phase 3 depends on it. A task that does not record its "
        "creation time, completion time, due date, estimate and actual effort "
        "cannot support cycle time, on-time rate or estimate accuracy later.",
    )

    doc.h2("2.1 Task data model")
    doc.table(
        ["Field", "Type", "Rule", "Purpose"],
        [
            ["id", "text", "TSK-0001 pattern, immutable", "Stable reference"],
            ["title", "text", "3-120 chars, unique among open tasks", "Human label"],
            ["description", "text", "Optional, up to 500 chars", "Context"],
            ["category", "choice", "One of seven categories", "Grouping"],
            ["priority", "int", "1 (Minimal) to 5 (Critical)", "Ranking and chart"],
            ["status", "choice", "todo, in_progress, completed, cancelled", "Drives metrics"],
            ["created_at", "timestamp", "ISO-8601, set automatically", "Cycle time start"],
            ["due_date", "date", "Not earlier than created_at", "On-time test"],
            ["completed_at", "timestamp", "Required when completed", "Cycle time end"],
            ["estimated_minutes", "int", "5-480", "Planned effort"],
            ["actual_minutes", "int", "0-480, completed tasks only", "Real effort"],
            ["tags", "list", "Up to 5, 2-20 chars, de-duplicated", "Flexible grouping"],
            ["notes", "text", "Optional, up to 1000 chars", "Free-form detail"],
        ],
        widths=[0.205, 0.13, 0.385, 0.28],
    )

    doc.h2("2.2 Categories and priorities")
    doc.p(
        "Seven categories - Study, Work, Health, Personal, Finance, Errands and "
        "Learning - keep the category chart readable while still covering a "
        "normal week. Priorities use a five-point scale: 1 Minimal, 2 Low, "
        "3 Medium, 4 High and 5 Critical. Five levels give enough separation "
        "for ranking without inviting false precision.",
    )

    doc.h2("2.3 Status machine")
    doc.p(
        "A free-text status field would allow nonsense such as completing an "
        "already cancelled task. The allowed transitions were therefore fixed "
        "in advance and are enforced in the domain model: todo may move to "
        "in_progress or cancelled; in_progress may move to todo, completed or "
        "cancelled; completed may move back to in_progress, which clears the "
        "completion data; and cancelled may return to todo.",
    )
    doc.p(
        "Every other change raises InvalidTransitionError. Completing a task "
        "defaults actual_minutes to the estimate if the user does not supply a "
        "value, so the analysis always has data.",
    )

    doc.h2("2.4 Focus score")
    doc.p(
        "Ranking by priority alone would keep a critical task at the top for a "
        "month; ranking by due date alone would surface trivial work. The score "
        "is a weighted sum, displayed out of 100.",
    )
    doc.code(
        """
focus = 0.5 x (priority / 5) + 0.3 x urgency + 0.2 x effort
"""
    )
    doc.table(
        ["Factor", "Weight", "Values"],
        [
            ["Importance", "0.5", "priority / 5"],
            ["Urgency", "0.3", "overdue 1.0; within 2 days 0.8; within 7 days 0.5; later 0.2"],
            ["Effort", "0.2", "<=30 min 1.0; <=60 min 0.8; <=120 min 0.6; longer 0.4"],
        ],
        widths=[0.18, 0.12, 0.70],
    )
    doc.p(
        "Completed and cancelled tasks score zero and are excluded from the "
        "Focus Now list. The weights favour importance, so a low-priority task "
        "that is merely old cannot outrank a critical one.",
    )

    doc.h2("2.5 Storage decision")
    doc.table(
        ["Criterion", "JSON", "CSV"],
        [
            ["Nested tag list", "Native", "Needs a delimiter convention"],
            ["Types preserved", "Yes", "Everything becomes text"],
            ["Human readable", "Yes", "Yes"],
            ["Spreadsheet friendly", "No", "Yes"],
            ["Whole-file rewrite", "Acceptable at this size", "Acceptable"],
        ],
        widths=[0.36, 0.34, 0.30],
    )
    doc.p(
        "JSON is the primary store. CSV is an exchange format used for the "
        "sample records and for export and import, but it never holds the live "
        "data: reading priorities and tag lists back out of text columns "
        "invites silent corruption.",
    )

    doc.h2("2.6 Data flow")
    doc.code(
        """
user input
    |
    v
Console/UI --validate--> Manager --atomic save--> data/tasks.json
    ^                       |                          |
    |                       | load at start            | backup
    |                       v                          v
    |                  [Task list]              data/backups/
    |                       |
    |                       | analyse(tasks)
    |                       v
    |                  Analytics (pandas, pure)
    |                    |            |
    |          charts    |            |  summary / HTML
    |                    v            v
    |             reports/figures   reports/summary.txt
    +-----------  reports/dashboard.html
"""
    )

    # -- 3 phase 2 ------------------------------------------------------
    doc.h1("3. Phase 2 - Implementation and File Storage")
    doc.h2("3.1 Module structure")
    doc.p(
        "The application is split by responsibility so each file can be read "
        "and tested on its own. The table lists the twelve application modules "
        "and the single entry point.",
    )
    doc.table(
        ["Module", "Lines", "Responsibility"],
        [
            ["models.py", "381", "Task dataclass, validation, scoring, status machine"],
            ["storage.py", "260", "Atomic JSON store, backups, recovery, CSV helpers"],
            ["manager.py", "341", "CRUD, search, filter, sort, ID allocation"],
            ["ui.py", "331", "Table formatting, validated prompts, console"],
            ["app.py", "579", "Menu controller and nine workflows"],
            ["analytics.py", "383", "Pandas frames, metrics, insights"],
            ["charts.py", "403", "Six chart builders"],
            ["reports.py", "201", "Text summary and HTML dashboard"],
            ["seed.py", "290", "Reproducible sample dataset"],
            ["demo.py", "243", "Scripted session and trace capture"],
            ["config.py", "74", "Paths and constants"],
            ["errors.py", "43", "Exception hierarchy"],
            ["main.py", "155", "CLI: menu, demo, seed, report"],
        ],
        widths=[0.24, 0.10, 0.66],
        size=8.6,
        lead=11.2,
    )

    doc.h2("3.2 Create, read, update and delete")
    doc.p(
        "Creating a task validates it through the Task constructor, checks for "
        "a duplicate active title, allocates the next ID, saves to disk and only "
        "then appends to memory. If the save fails, memory is unchanged - a "
        "test asserts exactly this. Reading accepts a unique ID prefix such as "
        "TSK-00, ignores case, and rejects ambiguous prefixes instead of "
        "guessing.",
    )
    doc.p(
        "Updating accepts only whitelisted fields. It deliberately refuses the "
        "status field and points the caller at change_status(), so the status "
        "machine cannot be bypassed through a generic edit. Deleting requires "
        "an explicit confirmation and re-saves the store.",
    )

    doc.h2("3.3 Atomic JSON storage and backups")
    doc.p(
        "The store is a single JSON document with a small envelope containing "
        "schema_version, meta.updated_at, meta.task_count and the task list. "
        "The envelope makes the file self-describing and gives future "
        "migrations a hook. Each save follows a fixed sequence:",
    )
    doc.numbered(
        [
            "Create the data and backup folders if they do not exist.",
            "Copy the existing store to data/backups/tasks-<timestamp>.json.",
            "Prune backups beyond the newest eight.",
            "Serialise into a temporary file in the same directory.",
            "Replace the store with os.replace(), which is atomic on one filesystem.",
        ]
    )
    doc.p(
        "A crash therefore leaves either the old file or the new one, never a "
        "half-written document. Operating-system errors are wrapped in "
        "StorageError with a message the interface can display.",
    )

    doc.h2("3.4 Corruption recovery")
    doc.p(
        "On load the store is parsed and shape-checked; tasks must be a list. "
        "If it fails, the damaged file is preserved as "
        "data/backups/corrupt-<timestamp>.json, backups are tried newest-first, "
        "and the first usable one is restored and re-saved as the live store. "
        "If no backup works, the application starts from an empty list. In "
        "every case a warning explains what happened.",
    )

    doc.h2("3.5 CSV exchange")
    doc.bullets(
        [
            "Export writes UTF-8 with a BOM so Excel opens it correctly, and "
            "joins tags with a semicolon.",
            "Import validates the header, parses each row into a Task, and "
            "collects row-level errors instead of aborting the whole file.",
            "A report states how many rows were imported and why each skipped "
            "row was rejected.",
            "The committed sample records contain 78 rows in CSV form.",
        ]
    )

    doc.h2("3.6 Sample dataset")
    doc.p(
        "The seed generator builds 78 tasks across eight weeks relative to a "
        "reference date: 14 Study, 14 Work, 11 Health, 11 Personal, 10 "
        "Learning, 9 Errands and 9 Finance. It deliberately includes completed, "
        "open, cancelled and overdue work so every chart and metric has "
        "something to show. The data is synthetic but deterministic, which is "
        "why the numbers in this report can be reproduced with "
        "python main.py seed --force.",
    )

    doc.h2("3.7 Phase evidence")
    doc.bullets(
        [
            "Create, edit and delete: productivity/manager.py, with captured "
            "runs in docs/traces/03_add_task.txt and 06_delete_task.txt.",
            "Search, filter and sort: TaskManager.search() and sort_tasks(), "
            "shown in docs/traces/04_search_filter_sort.txt.",
            "Stores: data/tasks.json and data/samples/tasks.csv, each holding "
            "the same 78 records.",
            "Safety: atomic writes, eight rolling backups, corruption recovery "
            "and failed-save protection, each covered by a test.",
        ]
    )

    # -- 4 phase 3 ------------------------------------------------------
    doc.h1("4. Phase 3 - Productivity Analysis and Visualisation")
    doc.h2("4.1 Approach")
    doc.p(
        "analyse(tasks, today, generated_at) is a pure function: it reads Task "
        "objects and returns metrics, five pandas frames, a status series and a "
        "list of insight strings. It never writes to disk and never mutates its "
        "input, so the numbers are deterministic and can be tested against "
        "hand-checked values.",
    )

    doc.h2("4.2 Metrics")
    doc.table(
        ["Metric", "Definition", "Why it matters"],
        [
            ["Completion rate", "completed / total", "Headline progress"],
            ["On-time rate", "completed on or before due date / completed", "Finishing is not finishing on time"],
            ["Average cycle time", "mean(completed_at - created_at), days", "How long work really takes"],
            ["Focus hours", "sum(actual_minutes) / 60", "Real effort, not estimates"],
            ["Estimate accuracy", "mean(actual / estimate) x 100", "100% is perfect"],
            ["Current streak", "consecutive days ending today with a completion", "Habit signal"],
            ["Busiest weekday/hour", "mode of completion timestamps", "When deep work happens"],
            ["Productivity score", "40% completion + 30% on-time + 20% accuracy + 10% consistency", "One dashboard number"],
        ],
        widths=[0.20, 0.48, 0.32],
    )

    doc.h2("4.3 Pandas techniques")
    doc.bullets(
        [
            "Type conversion with pd.to_datetime(errors=\"coerce\") and explicit null handling.",
            "Derived columns for cycle time, on-time flags and week start.",
            "groupby().agg() with named aggregations for the category table.",
            "reindex() to force all seven categories and all five priorities to appear.",
            "A Monday-to-Sunday reindex so missing weeks become real zeros, plus rolling(3) for a smoothed trend.",
            "A pivot table reshaped into a weekday x hour matrix for the heatmap.",
        ]
    )

    doc.h2("4.4 Charts")
    doc.p(
        "Six charts are written to reports/figures, each with a title, axis "
        "labels and a palette chosen for readability. They are rendered with "
        "the Agg backend, so they also work headless in tests. Colour is "
        "confined to these charts; the surrounding report is monochrome.",
    )
    doc.image(
        "weekly_completion_trend.png",
        "Figure 1. Weekly completed, created and due tasks with a three-week rolling average.",
    )
    doc.image(
        "category_performance.png",
        "Figure 2. Tasks completed versus still open in each category, with completion rate.",
    )
    doc.new_page()
    doc.image(
        "priority_vs_completion.png",
        "Figure 3. Completion rate at each priority level.",
    )
    doc.image(
        "weekday_hour_heatmap.png",
        "Figure 4. When tasks are actually completed, by weekday and hour.",
    )
    doc.new_page()
    doc.image(
        "estimate_vs_actual.png",
        "Figure 5. Estimated versus actual effort; the diagonal is a perfect estimate.",
    )
    doc.image(
        "status_donut.png",
        "Figure 6. Share of completed, open and cancelled tasks.",
        width=420,
    )

    doc.h2("4.5 Generated insights")
    doc.p(
        "The analysis also produces eight plain-English insights from the "
        "frames, using explicit thresholds rather than hard-coded strings. "
        "Changing the data changes the sentences. Examples from the sample "
        "dataset:",
    )
    doc.bullets(
        [
            "Health is the strongest area at 91% completion, while Finance lags "
            "at 44% with four tasks still open.",
            "13 tasks are overdue. The most urgent is 'Solve graph theory "
            "problem set', priority 4, due 2026-11-20.",
            "Actual effort averaged 2% above estimates (102% of planned minutes "
            "used).",
            "Tasks are completed most often on Mondays around 19:00.",
        ]
    )

    doc.h2("4.6 Report artefacts")
    doc.bullets(
        [
            "reports/summary.txt - the same dashboard the console prints.",
            "reports/dashboard.html - a single self-contained file with the six "
            "charts embedded as base64 data URIs, so it opens offline.",
            "reports/figures/*.png - the six charts used in this document.",
        ]
    )

    # -- 5 phase 4 ------------------------------------------------------
    doc.h1("5. Phase 4 - Testing and Exception Handling")
    doc.h2("5.1 Strategy")
    doc.p(
        "Tests follow the same layer split as the code. Every test receives a "
        "temporary data directory, so the committed store is never touched and "
        "the suite is order-independent. Time is injected through a clock "
        "callable, fixing today at 3 December 2026 so date assertions are "
        "stable.",
    )

    doc.h2("5.2 Coverage summary")
    doc.table(
        ["Test file", "Tests", "Layer under test"],
        [
            ["test_models.py", "57", "Validation, boundaries, scoring, status machine"],
            ["test_manager.py", "35", "CRUD, IDs, search, sort, CSV import, failed-save safety"],
            ["test_ui.py", "19", "Formatting, prompts, retries, cancellation, EOF"],
            ["test_storage.py", "16", "Atomic writes, backups, corruption, CSV round-trip"],
            ["test_analytics.py", "14", "Pandas metrics, frames, insights, immutability"],
            ["test_reports.py", "8", "Summary, HTML dashboard, chart files"],
            ["test_app.py", "7", "Scripted end-to-end sessions, seed and report"],
            ["Total", "156", "All layers"],
        ],
        widths=[0.30, 0.12, 0.58],
    )

    doc.h2("5.3 Boundary and failure cases")
    doc.bullets(
        [
            "Titles of exactly 3 and 120 characters, priorities 1 and 5, "
            "estimates of 5 and 480 minutes, zero and five tags.",
            "A due date equal to the creation date, and an impossible date such "
            "as 2026-02-30.",
            "An illegal status change, an unknown ID, an ambiguous ID prefix and "
            "a duplicate active title.",
            "A simulated disk failure mid-save, proving memory is unchanged.",
            "Corrupted JSON with and without a usable backup, plus a payload of "
            "the wrong shape.",
            "Closed stdin and cancellation, both of which exit cleanly.",
        ]
    )

    doc.h2("5.4 Test results")
    doc.code(
        """
$ python -m pytest -v
...
tests/test_ui.py::test_ask_tags_splits_and_trims PASSED            [100%]

============================ 156 passed in 17.63s =============================
"""
    )

    doc.h2("5.5 Exception handling")
    doc.table(
        ["Exception", "Raised when", "Handled by"],
        [
            ["MomentumError", "Base class for recoverable errors", "Top-level handler"],
            ["ValidationError", "A field breaks a business rule", "Prompt repeats; message shown"],
            ["InvalidTransitionError", "Illegal status change", "Status screen lists allowed moves"],
            ["TaskNotFoundError", "ID does not exist", "Lookup prompt repeats"],
            ["DuplicateTaskError", "Active task has the same title", "Form is kept, reason shown"],
            ["StorageError", "File cannot be read or written", "Reported; memory unchanged"],
            ["ExportError", "A report or export fails", "Reported without crashing"],
            ["ExitRequested", "Ctrl+C or closed input", "Clean exit, data already saved"],
        ],
        widths=[0.24, 0.42, 0.34],
    )
    doc.p(
        "The entry point installs a final handler: known errors print one "
        "friendly line, and unexpected errors write a timestamped traceback to "
        "logs/app.log. A raw stack trace therefore never reaches the user on "
        "the normal path, while the log keeps enough detail to debug.",
    )

    doc.h2("5.6 Phase evidence")
    doc.bullets(
        [
            "Suite: tests/ contains seven files and 156 cases; the captured "
            "verbose run is docs/traces/10_test_run.txt.",
            "Exceptions: productivity/errors.py defines the hierarchy, with "
            "handlers in main.py and app.py.",
            "Catalogue: docs/TEST_PLAN.md maps every case to the valid, "
            "invalid, boundary or robustness category.",
            "Recovery: storage tests cover atomic writes, backup pruning, "
            "corrupted files and a simulated disk failure.",
        ]
    )

    # -- 6 phase 5 ------------------------------------------------------
    doc.h1("6. Phase 5 - Report and Demonstration")
    doc.h2("6.1 Demonstration sequence")
    doc.p(
        "The demonstration is scripted so it can be repeated in front of a "
        "marker. python main.py demo drives the real manager, analytics and "
        "reporting code against a disposable copy of the data, and mirrors "
        "every printed line into docs/traces.",
    )
    doc.table(
        ["Step", "Trace file", "What it proves"],
        [
            ["1", "01_start_screen.txt", "Banner, store summary, main menu"],
            ["2", "02_task_list.txt", "Counts, focus ranking, open-task table"],
            ["3", "03_add_task.txt", "Successful create and four rejected inputs"],
            ["4", "04_search_filter_sort.txt", "Category filter and due-date sort"],
            ["5", "05_complete_task.txt", "Completion with actual effort"],
            ["6", "06_delete_task.txt", "Confirmed deletion"],
            ["7", "07_analysis_summary.txt", "Full pandas report and insights"],
            ["8", "08_charts_and_reports.txt", "Generated chart, summary, dashboard"],
            ["9", "09_csv_export.txt", "CSV export and first rows"],
            ["10", "10_test_run.txt", "Verbose pytest output, 156 passed"],
        ],
        widths=[0.08, 0.36, 0.56],
    )

    doc.h2("6.2 Evidence inventory")
    doc.table(
        ["Artefact", "Location", "Purpose"],
        [
            ["Source code", "main.py, productivity/", "The application"],
            ["Tests", "tests/", "156 automated cases"],
            ["Sample records", "data/tasks.json, data/samples/tasks.csv", "78 tasks"],
            ["Charts", "reports/figures/", "Six PNG figures"],
            ["Text report", "reports/summary.txt", "Console-style dashboard"],
            ["HTML report", "reports/dashboard.html", "Portable visual dashboard"],
            ["Raw traces", "docs/traces/", "Captured console output"],
            ["Screenshots", "docs/screenshots/", "Rendered captures of the traces"],
        ],
        widths=[0.22, 0.42, 0.36],
    )
    doc.p(
        "Screenshots are rendered by scripts/render_screenshots.py directly "
        "from the captured traces, so no image contains text that was typed by "
        "hand. After the walkthrough the demo removes the temporary task it "
        "created, keeping the final 78-task state consistent with the "
        "committed data, charts and reports.",
    )

    # -- 7 results ------------------------------------------------------
    doc.h1("7. Results")
    doc.h2("7.1 Overall metrics")
    doc.table(
        ["Metric", "Value", "Metric", "Value"],
        [
            ["Total tasks", "78", "Completion rate", "70.5%"],
            ["Completed", "55", "On-time rate", "83.6%"],
            ["Still open", "19", "Average cycle time", "6.0 days"],
            ["Cancelled", "4", "Focus time logged", "80.5 hours"],
            ["Overdue", "13", "Estimate accuracy", "102%"],
            ["Current streak", "5 days", "Productivity score", "82.9 / 100"],
        ],
        widths=[0.24, 0.22, 0.30, 0.24],
    )

    doc.h2("7.2 Category breakdown")
    doc.table(
        ["Category", "Total", "Done", "Open", "Late", "Focus h", "Rate"],
        [
            ["Study", "14", "10", "3", "2", "16.6", "71%"],
            ["Work", "14", "10", "4", "1", "9.7", "71%"],
            ["Health", "11", "10", "1", "1", "14.8", "91%"],
            ["Personal", "11", "7", "3", "3", "9.3", "64%"],
            ["Learning", "10", "6", "3", "2", "11.3", "60%"],
            ["Errands", "9", "8", "1", "1", "11.7", "89%"],
            ["Finance", "9", "4", "4", "3", "7.2", "44%"],
        ],
        widths=[0.30, 0.12, 0.12, 0.12, 0.12, 0.12, 0.10],
        size=8.8,
    )

    doc.h2("7.3 Interpretation")
    doc.p(
        "Overall completion is healthy, but the score is held back by overdue "
        "work and by Finance, where four tasks remain open and three were late. "
        "Health and Errands show that routine, time-boxed work gets finished. "
        "Finance and Learning are where avoidance shows up. That is exactly the "
        "kind of conclusion a task list alone cannot produce.",
    )
    doc.p(
        "The estimate-accuracy figure of 102% means the user's planning is "
        "realistic: actual effort averaged only two percent above the "
        "estimate. The five-day completion streak and the Monday evening "
        "completion peak suggest a stable weekly routine rather than bursts of "
        "activity.",
    )

    # -- 8 reflection ---------------------------------------------------
    doc.h1("8. Reflection")
    doc.h2("8.1 What worked")
    doc.p(
        "Designing the schema and status machine before writing the menu meant "
        "the analysis had the fields it needed later; nothing had to be "
        "retrofitted. Keeping analyse() pure made the analytics tests trivial "
        "to write with hand-checked numbers. Making the demo drive the real "
        "code, and rendering screenshots from its output, removed any risk of "
        "the submission disagreeing with the program.",
    )

    doc.h2("8.2 What was harder than expected")
    doc.p(
        "File safety is easy to claim and easy to get wrong. The first storage "
        "draft wrote directly to the store, so an interrupted save could "
        "truncate it. The final version writes a temporary file, snapshots the "
        "old store first, and treats a malformed payload as corruption rather "
        "than crashing - and each behaviour has a test. The second surprise was "
        "date handling: mixing naive dates and timestamps produced off-by-one "
        "cycle times until every comparison was normalised to a date.",
    )

    doc.h2("8.3 Future work")
    doc.bullets(
        [
            "Recurring tasks and reminders, the main reason a user would stop "
            "using a local tool.",
            "SQLite storage once the list grows past a few thousand rows, since "
            "whole-file rewrites stop being cheap.",
            "A small Streamlit view over the same analytics module, proving the "
            "analysis layer is independent of the console.",
            "Import from calendar files and multi-user profiles.",
        ]
    )

    doc.h2("8.4 Conclusion")
    doc.p(
        "Momentum meets the five phase requirements in one application: a "
        "designed data model, safe persistence, a real pandas analysis, "
        "labelled visualisations, a tested and defensive codebase, and "
        "documentation that a reader can follow from cloning the repository to "
        "reproducing every figure in this report.",
    )

    # -- appendices -----------------------------------------------------
    doc.h1("Appendix A - How to Run")
    doc.p(
        "The application requires Python 3.10 or later. It was developed and "
        "tested with Python 3.11, pandas 3.1, matplotlib 3.11 and pytest 9.2.",
    )
    doc.code(
        """
git clone https://github.com/lakshaysorout8761-cyber/momentum-productivity-manager.git
cd momentum-productivity-manager

python -m venv .venv
.venv\\Scripts\\activate          # Windows
# source .venv/bin/activate       # macOS / Linux

pip install -r requirements.txt

python main.py seed --force      # load the 78-task sample dataset
python main.py                   # interactive menu
python main.py demo              # scripted walkthrough, writes docs/traces
python main.py report            # rebuild summary, charts and dashboard
python -m pytest -v              # 156 tests
"""
    )

    doc.h1("Appendix B - Repository Map")
    doc.code(
        """
momentum-productivity-manager/
|-- main.py                     single entry point and CLI
|-- productivity/
|   |-- config.py               paths and app metadata
|   |-- errors.py               custom exception hierarchy
|   |-- models.py               Task, validation, scoring, status machine
|   |-- storage.py              atomic JSON store, backups, CSV
|   |-- manager.py              CRUD, search, sorting, CSV merge
|   |-- analytics.py            pandas metrics and insights
|   |-- charts.py               six labelled charts
|   |-- reports.py              text summary and HTML dashboard
|   |-- ui.py                   console formatting and validated input
|   |-- app.py                  menu controller
|   |-- seed.py                 reproducible sample data
|   `-- demo.py                 scripted session and trace capture
|-- data/
|   |-- tasks.json              primary store, 78 tasks
|   `-- samples/tasks.csv       sample records in CSV
|-- reports/
|   |-- figures/*.png           six generated charts
|   |-- summary.txt             plain-text dashboard
|   `-- dashboard.html          self-contained HTML report
|-- docs/
|   |-- REPORT.md               capstone report
|   |-- TEST_PLAN.md            test catalogue and results
|   |-- Momentum_Capstone_Report.pdf   this document
|   |-- screenshots/            rendered captures
|   `-- traces/                 raw captured output
|-- tests/                      156 automated tests
|-- scripts/
|   |-- render_screenshots.py
|   `-- build_report_pdf.py
|-- requirements.txt
`-- README.md
"""
    )


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
def build(target: Path, toc_pages: dict[str, int] | None, total: int | None) -> tuple[dict, int]:
    with PdfPages(target) as pdf:
        document = Document(pdf, toc_pages, total)
        compose(document)
        document.finish_page()
        metadata = pdf.infodict()
        metadata["Title"] = "Momentum - Capstone Project Report"
        metadata["Author"] = "Lakshay Sorout"
        metadata["Subject"] = "Python capstone: personal productivity manager"
        metadata["Keywords"] = "Python, pandas, matplotlib, pytest, productivity"
        return document.section_pages, document.page_no


def main() -> int:
    if not FIG_DIR.exists():
        raise SystemExit(f"Charts not found in {FIG_DIR}. Run `python main.py report` first.")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    scratch = OUTPUT.with_suffix(".tmp.pdf")

    pages, total = build(scratch, None, None)
    build(OUTPUT, pages, total)
    scratch.unlink(missing_ok=True)

    size_kb = OUTPUT.stat().st_size / 1024
    print(f"Wrote {OUTPUT.relative_to(ROOT)} - {total} pages, {size_kb:.0f} KB")
    for title in pages:
        print(f"  p{pages[title]:>2}  {title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
