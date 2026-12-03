"""Scripted walkthrough used for output traces and screenshots.

``python main.py demo`` builds a throw-away copy of the sample dataset under
``data/demo`` and drives the real manager, analytics and reporting code. Every
line of output is captured to ``docs/traces`` so the submission includes
genuine evidence rather than screenshots of made-up text.

The scripted session adds a temporary task, completes it, then removes it, so
the final state matches the 78-task sample dataset. Charts and reports are
generated *after* those changes, which keeps every artefact consistent.
"""

from __future__ import annotations

from pathlib import Path

from .analytics import analyse
from .app import MAIN_MENU, App
from .config import AppPaths
from .errors import ValidationError
from .manager import TaskManager
from .models import due_in
from .reports import summary_text
from .seed import seed_manager, write_sample_csv
from .storage import JsonStorage
from .ui import (
    Console,
    format_counts,
    format_focus,
    format_table,
    format_task_detail,
    menu_text,
)


class RecordingConsole(Console):
    """Console that mirrors everything it prints into trace files."""

    def __init__(self, trace_dir: Path) -> None:
        super().__init__(color=False)
        self.trace_dir = Path(trace_dir)
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.written: list[Path] = []
        self._key: str | None = None
        self._buffer: list[str] = []

    def begin(self, key: str, title: str) -> None:
        self.flush()
        self._key = key
        self._buffer = []
        self.header(title)

    def print(self, text: str = "", style: str | None = None) -> None:
        super().print(text, style)
        if self._key is not None:
            self._buffer.append(text)

    def flush(self) -> None:
        if self._key and self._buffer:
            target = self.trace_dir / f"{self._key}.txt"
            target.write_text("\n".join(self._buffer).rstrip() + "\n", encoding="utf-8")
            self.written.append(target)
        self._key = None
        self._buffer = []


def run_demo(paths: AppPaths, console: Console | None = None) -> list[Path]:
    demo_paths = AppPaths.create(root=paths.root, data_dir=paths.data_dir / "demo")
    demo_paths.ensure()

    recorder = (
        console
        if isinstance(console, RecordingConsole)
        else RecordingConsole(paths.root / "docs" / "traces")
    )
    # Remove stale traces from earlier demo runs (test output is kept).
    for old in recorder.trace_dir.glob("0[1-9]_*.txt"):
        old.unlink()

    storage = JsonStorage(demo_paths.tasks_file, demo_paths.backup_dir)
    manager = TaskManager(storage)
    tasks = seed_manager(manager, count=78)
    write_sample_csv(tasks, demo_paths.sample_csv)
    app = App(demo_paths, recorder, manager)

    recorder.print(
        "  Demo mode: a disposable copy of the sample dataset is used.", "grey"
    )
    recorder.print(f"  Demo store: {demo_paths.tasks_file}", "grey")
    recorder.print()

    # -- 01 start screen ------------------------------------------------
    recorder.begin("01_start_screen", "Momentum - start screen and main menu")
    app.welcome()
    recorder.print()
    recorder.print(menu_text("MAIN MENU", MAIN_MENU))
    recorder.print()
    recorder.flush()

    # -- 02 task list ---------------------------------------------------
    recorder.begin("02_task_list", "Option 2 - view tasks and today's focus list")
    recorder.print("  > Menu choice: 2")
    recorder.print(format_counts(manager.counts()), "green")
    recorder.print()
    recorder.print("  FOCUS NOW - top 5 by priority, urgency and effort", "bold")
    recorder.print(format_focus(manager.focus_now(5)))
    recorder.print()
    open_tasks = manager.sort_tasks([task for task in manager.tasks if task.is_open])
    recorder.print(f"  OPEN TASKS ({len(open_tasks)})", "bold")
    recorder.print(format_table(open_tasks[:10]))
    recorder.print(f"  ... {max(0, len(open_tasks) - 10)} more open task(s) hidden for this trace")
    recorder.flush()

    # -- 03 add task and validation --------------------------------------
    recorder.begin("03_add_task", "Option 1 - add a task, with live validation")
    recorder.print("  > Menu choice: 1")
    recorder.print()
    recorder.print("  Title: Submit capstone progress report")
    recorder.print("  Category: Study")
    recorder.print("  Priority: 5 - Critical")
    recorder.print(f"  Due date: {due_in(2)}")
    recorder.print("  Estimated minutes: 90")
    recorder.print("  Tags: capstone, report")
    recorder.print("  Description: Draft the Phase 1-5 evidence summary for review.")
    created = manager.add_task(
        title="Submit capstone progress report",
        category="Study",
        priority=5,
        due_date=due_in(2),
        estimated_minutes=90,
        tags=["capstone", "report"],
        description="Draft the Phase 1-5 evidence summary for review.",
    )
    recorder.success(f"Created {created.id}.")
    recorder.print()
    recorder.print(format_task_detail(created))
    recorder.print()
    recorder.print("  > Rejected inputs (each rule is enforced, nothing is saved)", "bold")
    bad_inputs = [
        (
            "Title: AI",
            lambda: manager.add_task(title="AI", category="Study", priority=3),
        ),
        (
            "Priority: 9",
            lambda: manager.add_task(
                title="Plan the week ahead", category="Personal", priority=9
            ),
        ),
        (
            "Due date: 2026-02-30",
            lambda: manager.add_task(
                title="Book lab slot", category="Study", priority=2, due_date="2026-02-30"
            ),
        ),
        (
            "Estimated minutes: 600",
            lambda: manager.add_task(
                title="Read the full textbook",
                category="Study",
                priority=2,
                estimated_minutes=600,
            ),
        ),
    ]
    for label, action in bad_inputs:
        recorder.print(f"  {label}")
        try:
            action()
        except ValidationError as exc:
            recorder.error(str(exc))
    recorder.flush()

    # -- 04 search -------------------------------------------------------
    recorder.begin("04_search_filter_sort", "Option 6 - search, filter and sort")
    recorder.print("  > Menu choice: 6")
    recorder.print("  Text to search: (blank)")
    recorder.print("  Status filter: any")
    recorder.print("  Category filter: Work")
    recorder.print("  Priority filter: (blank)")
    recorder.print("  Due within days: (blank)")
    recorder.print("  Tag filter: (blank)")
    recorder.print("  Sort by: due")
    recorder.print()
    work = manager.search(category="Work", sort_by="due")
    recorder.print(f"  {len(work)} MATCHING TASK(S)", "bold")
    recorder.print("  " + "-" * 72)
    recorder.print(format_table(work))
    recorder.flush()

    # -- 05 complete -----------------------------------------------------
    recorder.begin("05_complete_task", "Option 4 - complete a task")
    recorder.print("  > Menu choice: 4")
    recorder.print(f"  Task ID: {created.id}")
    recorder.print()
    recorder.print(format_task_detail(manager.get_task(created.id)))
    recorder.print()
    recorder.print("  Actual minutes spent: 85")
    updated = manager.complete_task(created.id, actual_minutes=85)
    recorder.print()
    recorder.success(f"Completed {updated.id}.")
    recorder.print(
        f"  Finished {'on time' if updated.was_on_time() else 'after the due date'}; "
        f"cycle time {updated.cycle_time_days():.1f} days.",
        "green",
    )
    recorder.print()
    recorder.print(format_counts(manager.counts()), "green")
    recorder.flush()

    # -- 06 delete -------------------------------------------------------
    recorder.begin("06_delete_task", "Option 7 - delete with confirmation")
    recorder.print("  > Menu choice: 7")
    recorder.print(f"  Task ID: {created.id}")
    recorder.print()
    recorder.print(format_task_detail(manager.get_task(created.id)))
    recorder.print()
    recorder.print(f"  Permanently delete {created.id}? [y/N]: y")
    removed = manager.delete_task(created.id)
    recorder.print()
    recorder.success(f"Deleted {removed.id} '{removed.title}'.")
    recorder.print()
    recorder.print(format_counts(manager.counts()), "green")
    recorder.flush()

    # -- 07 analysis -----------------------------------------------------
    recorder.begin("07_analysis_summary", "Option 8 - pandas productivity analysis")
    recorder.print("  > Menu choice: 8")
    result = analyse(manager.tasks)
    app.last_result = result
    recorder.print()
    recorder.print(summary_text(result, "data/demo/tasks.json"))
    recorder.flush()

    # -- 08 charts -------------------------------------------------------
    recorder.begin("08_charts_and_reports", "Option 8 - charts, summary and HTML dashboard")
    recorder.print("  Generate all charts, the text summary and the HTML dashboard? [Y/n]: y")
    figures = app.generate_outputs(result)
    recorder.print()
    recorder.print("  GENERATED FILES", "bold")
    recorder.print("  " + "-" * 70)
    for figure in figures:
        recorder.print(f"  chart    {app._relative(figure)}", "green")
    recorder.print(f"  summary  {app._relative(app.paths.summary_file)}", "green")
    recorder.print(f"  HTML     {app._relative(app.paths.dashboard_file)}", "green")
    recorder.print()
    recorder.info("Open the HTML file in a browser for the full dashboard.")
    recorder.flush()

    # -- 09 export -------------------------------------------------------
    recorder.begin("09_csv_export", "Option 9 - CSV export for spreadsheets")
    recorder.print("  > Menu choice: 9")
    recorder.print("  > Menu choice: 1")
    export_path = demo_paths.export_dir / "tasks_sample_export.csv"
    written = manager.export_csv(export_path)
    recorder.print(f"  Export path: {app._relative(written)}")
    recorder.print()
    recorder.success(f"Exported {len(manager.tasks)} task(s) to {app._relative(written)}.")
    recorder.print()
    recorder.print("  First rows of the exported file:", "bold")
    for line in written.read_text(encoding="utf-8-sig").splitlines()[:4]:
        recorder.print("  " + line)
    recorder.flush()

    recorder.flush()
    recorder.print()
    recorder.print("  Demo finished. Trace files written to docs/traces/.", "cyan")
    return recorder.written


__all__ = ["RecordingConsole", "run_demo"]
