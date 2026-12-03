"""Menu driven application controller."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path

from . import seed as seed_module
from .analytics import AnalyticsResult, analyse
from .charts import generate_all
from .config import APP_NAME, APP_TAGLINE, AppPaths
from .errors import (
    DuplicateTaskError,
    ExitRequested,
    MomentumError,
    StorageError,
    TaskNotFoundError,
    ValidationError,
)
from .manager import TaskManager
from .models import (
    CATEGORIES,
    PRIORITY_LABELS,
    STATUS_LABELS,
    STATUSES,
    TITLE_MAX,
    TITLE_MIN,
    Task,
    due_in,
    parse_date,
)
from .reports import summary_text, write_html, write_summary
from .storage import JsonStorage
from .ui import (
    ActionCancelled,
    Console,
    clip,
    format_counts,
    format_focus,
    format_priority_choices,
    format_table,
    format_task_detail,
    menu_text,
    timestamp_slug,
)

LOGGER = logging.getLogger(__name__)

BANNER = r"""
  ##   ##  ####  ##   ##  #####  ##   ##  #####  ##   ##
  ### ### ##  ## ### ###  ##     ###  ##    #    ### ###
  ## # ## ##  ## ## # ##  ####   ## # ##    #    ## # ##
  ##   ## ##  ## ##   ##  ##     ##  ###    #    ##   ##
  ##   ##  ####  ##   ##  #####  ##   ##    #    ##   ##
"""

MAIN_MENU = [
    ("1", "Add a task"),
    ("2", "View tasks and today's focus list"),
    ("3", "Edit a task"),
    ("4", "Complete a task"),
    ("5", "Change task status"),
    ("6", "Search / filter / sort"),
    ("7", "Delete a task"),
    ("8", "Productivity analysis and charts"),
    ("9", "Reports and data tools"),
    ("0", "Exit"),
]


class App:
    """Owns the console session and coordinates every feature."""

    def __init__(
        self,
        paths: AppPaths,
        console: Console | None = None,
        manager: TaskManager | None = None,
    ) -> None:
        self.paths = paths.ensure()
        self.console = console or Console()
        if manager is None:
            storage = JsonStorage(self.paths.tasks_file, self.paths.backup_dir)
            manager = TaskManager(storage)
        self.manager = manager
        self.last_result: AnalyticsResult | None = None

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> int:
        self.welcome()
        while True:
            try:
                self.console.print()
                self.console.print(menu_text("MAIN MENU", MAIN_MENU), "bold")
                choice = self.console.ask("Choose an option", hint=None)
                if choice not in {key for key, _ in MAIN_MENU}:
                    self.console.error("choose a number from the menu")
                    continue
                if choice == "0":
                    break
                action = {
                    "1": self.add_task,
                    "2": self.view_tasks,
                    "3": self.edit_task,
                    "4": self.complete_task,
                    "5": self.change_status,
                    "6": self.search_tasks,
                    "7": self.delete_task,
                    "8": self.analysis,
                    "9": self.data_tools,
                }[choice]
                action()
            except ActionCancelled:
                self.console.warning("Action cancelled - back to the main menu.")
            except ExitRequested:
                self.console.print()
                break
            except (ValidationError, DuplicateTaskError) as exc:
                self.console.error(str(exc))
            except TaskNotFoundError as exc:
                self.console.error(str(exc))
            except StorageError as exc:
                LOGGER.exception("Storage failure")
                self.console.error(f"storage problem: {exc}")
            except MomentumError as exc:
                LOGGER.exception("Application error")
                self.console.error(str(exc))
            except Exception as exc:  # pragma: no cover - last resort
                LOGGER.exception("Unexpected failure")
                self.console.error(f"unexpected error: {exc} (details in logs/app.log)")
        self.goodbye()
        return 0

    def welcome(self) -> None:
        self.console.print(BANNER, "cyan")
        self.console.print(f"  {APP_NAME} 1.0  -  {APP_TAGLINE}", "bold")
        self.console.print(
            f"  Store: {self._relative(self.paths.tasks_file)}", "grey"
        )
        self.console.print()
        if self.manager.load_warning:
            self.console.warning(self.manager.load_warning)
        if self.manager.skipped_on_load:
            self.console.warning(
                f"{self.manager.skipped_on_load} invalid record(s) were skipped on load."
            )
        counts = self.manager.counts()
        self.console.print(format_counts(counts), "green")
        if counts["total"] == 0:
            self.console.info(
                "The store is empty. Add a task, or load the sample dataset from "
                "Reports and data tools -> 5."
            )

    def goodbye(self) -> None:
        self.console.print()
        self.console.print("  Progress saved. See you next session.", "cyan")
        self.console.print()

    # ------------------------------------------------------------------
    # 1. Add
    # ------------------------------------------------------------------
    def add_task(self) -> None:
        self.console.header("ADD A TASK", "Every prompt validates before moving on")
        task = self.manager.add_task(
            title=self.console.ask(
                "Title",
                validator=self._validate_title,
                hint=f"{TITLE_MIN}-{TITLE_MAX} characters",
            ),
            category=self.console.choose("Category", list(CATEGORIES), default="Study"),
            priority=self._ask_priority(default=3),
            due_date=self.console.ask_date(
                "Due date", default=due_in(7), minimum=date.today()
            ),
            estimated_minutes=self.console.ask_int(
                "Estimated minutes", 5, 480, default=30
            ),
            tags=self.console.ask_tags(),
            description=self.console.ask(
                "Description (optional)", allow_blank=True
            ),
        )
        self.console.success(f"Created {task.id}.")
        self.console.print()
        self.console.print(format_task_detail(task))
        self.console.print()
        self.console.info(
            f"Focus score {task.focus_score():.1f}/100 "
            f"(priority {task.priority}, due {task.due_label()})."
        )
        self.console.pause()

    # ------------------------------------------------------------------
    # 2. View
    # ------------------------------------------------------------------
    def view_tasks(self) -> None:
        self.console.header("VIEW TASKS")
        counts = self.manager.counts()
        self.console.print(format_counts(counts), "green")

        self.console.section("FOCUS NOW - top 5 by priority, urgency and effort")
        self.console.print(format_focus(self.manager.focus_now(5)))

        open_tasks = self.manager.sort_tasks(
            [task for task in self.manager.tasks if task.is_open]
        )
        self.console.section(f"OPEN TASKS ({len(open_tasks)})")
        self.console.print(format_table(open_tasks))

        if self.console.confirm("Show completed and cancelled tasks?", default=False):
            history = self.manager.sort_tasks(
                [task for task in self.manager.tasks if not task.is_open],
                sort_by="created",
            )
            self.console.section(f"CLOSED TASKS ({len(history)})")
            self.console.print(format_table(history))
        self.console.pause()

    # ------------------------------------------------------------------
    # 3. Edit
    # ------------------------------------------------------------------
    def edit_task(self) -> None:
        self.console.header("EDIT A TASK")
        task = self.manager.resolve(self.console.ask("Task ID"))
        self.console.print()
        self.console.print(format_task_detail(task))

        fields = [
            "Title",
            "Description",
            "Category",
            "Priority",
            "Due date",
            "Estimated minutes",
            "Tags",
            "Notes",
        ]
        choice = self.console.choose("Field to edit", fields)
        changes: dict[str, object] = {}
        if choice == "Title":
            changes["title"] = self.console.ask(
                "New title", default=task.title, validator=self._validate_title
            )
        elif choice == "Description":
            changes["description"] = self.console.ask(
                "New description", default=task.description, allow_blank=True
            )
        elif choice == "Category":
            changes["category"] = self.console.choose(
                "New category", list(CATEGORIES), default=task.category
            )
        elif choice == "Priority":
            changes["priority"] = self._ask_priority(default=task.priority)
        elif choice == "Due date":
            changes["due_date"] = self.console.ask_date(
                "New due date",
                default=task.due_date,
                minimum=parse_date(task.created_at),
            )
        elif choice == "Estimated minutes":
            changes["estimated_minutes"] = self.console.ask_int(
                "New estimate", 5, 480, default=task.estimated_minutes
            )
        elif choice == "Tags":
            changes["tags"] = self.console.ask_tags()
        elif choice == "Notes":
            changes["notes"] = self.console.ask(
                "New note", default=task.notes, allow_blank=True
            )

        updated = self.manager.update_task(task.id, **changes)
        self.console.success(f"Updated {updated.id}.")
        self.console.print()
        self.console.print(format_task_detail(updated))
        self.console.pause()

    # ------------------------------------------------------------------
    # 4. Complete
    # ------------------------------------------------------------------
    def complete_task(self) -> None:
        self.console.header("COMPLETE A TASK")
        task = self.manager.resolve(self.console.ask("Task ID"))
        if task.status == "completed":
            self.console.warning(f"{task.id} is already completed.")
            return
        self.console.print()
        self.console.print(format_task_detail(task))
        self.console.print()
        actual = self.console.ask_int(
            "Actual minutes spent", 0, 480, default=task.estimated_minutes
        )
        updated = self.manager.complete_task(task.id, actual_minutes=actual)
        self.console.success(f"Completed {updated.id}.")
        state = "on time" if updated.was_on_time() else "after the due date"
        self.console.print(
            f"  Finished {state}; cycle time {updated.cycle_time_days():.1f} days.",
            "green",
        )
        self.console.pause()

    # ------------------------------------------------------------------
    # 5. Status
    # ------------------------------------------------------------------
    def change_status(self) -> None:
        self.console.header("CHANGE TASK STATUS")
        task = self.manager.resolve(self.console.ask("Task ID"))
        self.console.print()
        self.console.print(format_task_detail(task))
        options = [f"{key} ({label})" for key, label in STATUS_LABELS.items()]
        choice = self.console.choose("New status", options)
        new_status = choice.split(" ")[0]
        actual = None
        if new_status == "completed":
            actual = self.console.ask_int(
                "Actual minutes spent", 0, 480, default=task.estimated_minutes
            )
        updated = self.manager.change_status(task.id, new_status, actual_minutes=actual)
        self.console.success(f"{updated.id} is now '{updated.status_label}'.")
        self.console.pause()

    # ------------------------------------------------------------------
    # 6. Search
    # ------------------------------------------------------------------
    def search_tasks(self) -> None:
        self.console.header("SEARCH, FILTER AND SORT")
        query = self.console.ask(
            "Text to search (title, tag, note)", allow_blank=True
        )
        status_options = ["any"] + [f"{key} ({label})" for key, label in STATUS_LABELS.items()]
        status_choice = self.console.choose("Status filter", status_options, default="any")
        status = None if status_choice == "any" else status_choice.split(" ")[0]

        category_choice = self.console.choose(
            "Category filter", ["any"] + list(CATEGORIES), default="any"
        )
        category = None if category_choice == "any" else category_choice

        priority_text = self.console.ask(
            "Priority filter (1-5, Enter for any)",
            allow_blank=True,
            validator=lambda raw: self._validate_priority_text(raw),
        )
        priority = int(priority_text) if priority_text else None

        days_text = self.console.ask(
            "Due within how many days (Enter for any)",
            allow_blank=True,
            validator=self._validate_days,
        )
        due_before = (
            (date.today() + timedelta(days=int(days_text))).isoformat()
            if days_text
            else None
        )
        tag = self.console.ask("Tag filter (Enter for any)", allow_blank=True) or None
        sort_by = self.console.choose(
            "Sort by",
            ["score", "priority", "due", "created", "title", "status"],
            default="score",
        )

        results = self.manager.search(
            query=query,
            status=status,
            category=category,
            priority=priority,
            due_before=due_before,
            tag=tag,
            sort_by=sort_by,
        )
        self.console.section(f"{len(results)} MATCHING TASK(S)")
        self.console.print(format_table(results))

        if results:
            answer = self.console.ask(
                "Open a task by ID (Enter to skip)", allow_blank=True
            )
            if answer:
                selected = self.manager.resolve(answer)
                if selected.id not in {task.id for task in results}:
                    self.console.warning("That task is outside the current filter.")
                else:
                    self.console.print()
                    self.console.print(format_task_detail(selected))
        self.console.pause()

    # ------------------------------------------------------------------
    # 7. Delete
    # ------------------------------------------------------------------
    def delete_task(self) -> None:
        self.console.header("DELETE A TASK")
        task = self.manager.resolve(self.console.ask("Task ID"))
        self.console.print()
        self.console.print(format_task_detail(task))
        self.console.print()
        if not self.console.confirm(f"Permanently delete {task.id}?", default=False):
            self.console.info("Nothing was deleted.")
            return
        removed = self.manager.delete_task(task.id)
        self.console.success(f"Deleted {removed.id} '{removed.title}'.")
        self.console.pause()

    # ------------------------------------------------------------------
    # 8. Analysis
    # ------------------------------------------------------------------
    def analysis(self) -> None:
        self.console.header("PRODUCTIVITY ANALYSIS", "Pandas metrics and matplotlib charts")
        result = analyse(self.manager.tasks)
        self.last_result = result
        self.console.print()
        self.console.print(summary_text(result, self._relative(self.paths.tasks_file)))

        if not result.has_data:
            self.console.pause()
            return

        if self.console.confirm(
            "Generate all charts, the text summary and the HTML dashboard?",
            default=True,
        ):
            figures = self.generate_outputs(result)
            self.console.section("GENERATED FILES")
            for figure in figures:
                self.console.print(f"  chart    {self._relative(figure)}", "green")
            self.console.print(
                f"  summary  {self._relative(self.paths.summary_file)}", "green"
            )
            self.console.print(
                f"  HTML     {self._relative(self.paths.dashboard_file)}", "green"
            )
            self.console.info("Open the HTML file in a browser for the full dashboard.")
        self.console.pause()

    def generate_outputs(self, result: AnalyticsResult) -> list[Path]:
        figures = generate_all(result, self.paths.figures_dir)
        write_summary(result, self.paths.summary_file)
        write_html(result, figures, self.paths.dashboard_file)
        return figures

    # ------------------------------------------------------------------
    # 9. Data tools
    # ------------------------------------------------------------------
    def data_tools(self) -> None:
        while True:
            self.console.header("REPORTS AND DATA TOOLS")
            items = [
                ("1", "Export tasks to CSV"),
                ("2", "Import tasks from CSV"),
                ("3", "Create a JSON backup now"),
                ("4", "List backups and restore one"),
                ("5", "Load the sample dataset (replaces current tasks)"),
                ("6", "Show file locations"),
                ("0", "Back to main menu"),
            ]
            self.console.print(menu_text("DATA MENU", items))
            choice = self.console.ask("Choose an option")
            try:
                if choice == "0":
                    return
                if choice == "1":
                    self.export_csv()
                elif choice == "2":
                    self.import_csv()
                elif choice == "3":
                    self.backup_now()
                elif choice == "4":
                    self.restore_backup()
                elif choice == "5":
                    self.load_sample()
                elif choice == "6":
                    self.show_locations()
                else:
                    self.console.error("choose a number from the menu")
            except ActionCancelled:
                self.console.warning("Action cancelled.")

    def export_csv(self) -> None:
        default = self.paths.export_dir / f"tasks-{timestamp_slug()}.csv"
        target = self.console.ask(
            "Export path", default=str(default), allow_blank=True
        )
        written = self.manager.export_csv(Path(target))
        self.console.success(
            f"Exported {len(self.manager.tasks)} task(s) to {self._relative(written)}."
        )
        self.console.pause()

    def import_csv(self) -> None:
        default = self.paths.sample_csv
        source = self.console.ask(
            "CSV path to import",
            default=str(default) if default.exists() else None,
        )
        report = self.manager.import_csv(Path(source))
        self.console.success(f"Imported {report.imported} task(s).")
        if report.skipped:
            self.console.warning(f"Skipped {report.total_skipped} row(s):")
            for message in report.skipped[:10]:
                self.console.print(f"    - {message}", "yellow")
            if report.total_skipped > 10:
                self.console.print("    ... see logs/app.log for the rest", "yellow")
        self.console.pause()

    def backup_now(self) -> None:
        backup = self.manager.storage.create_backup()
        if backup is None:
            self.console.warning("No task file exists yet.")
        else:
            self.console.success(f"Backup created: {self._relative(backup)}")
        self.console.pause()

    def restore_backup(self) -> None:
        backups = self.manager.storage.backup_files()
        if not backups:
            self.console.warning("No backups are available yet.")
            self.console.pause()
            return
        self.console.section("AVAILABLE BACKUPS (newest first)")
        for index, path in enumerate(backups, start=1):
            size = path.stat().st_size / 1024
            self.console.print(f"  {index:>2}. {path.name}  ({size:.1f} KB)")

        raw = self.console.ask("Backup number to restore (Enter to cancel)", allow_blank=True)
        if not raw:
            return
        try:
            index = int(raw)
        except ValueError:
            raise ValidationError("enter the number of a backup", field="backup") from None
        if not 1 <= index <= len(backups):
            raise ValidationError("that backup number does not exist", field="backup")

        rows = self.manager.storage.read_backup(backups[index - 1])
        restored: list[Task] = []
        for row in rows:
            try:
                restored.append(Task.from_dict(row))
            except ValidationError:
                continue
        self.console.warning(
            f"This replaces the current {len(self.manager.tasks)} task(s) with "
            f"{len(restored)} task(s) from {backups[index - 1].name}."
        )
        if not self.console.confirm("Restore this backup?", default=False):
            self.console.info("Restore cancelled.")
            return
        self.manager.replace_all(restored)
        self.console.success(f"Restored {len(restored)} task(s).")
        self.console.pause()

    def load_sample(self) -> None:
        self.console.warning(
            "Loading the sample dataset replaces every task currently stored. "
            "A backup of the current file is created first."
        )
        if not self.console.confirm("Continue?", default=False):
            return
        count = self.console.ask_int("How many sample tasks", 20, 80, default=78)
        tasks = seed_module.seed_manager(self.manager, count=count)
        seed_module.write_sample_csv(tasks, self.paths.sample_csv)
        self.console.success(
            f"Loaded {len(tasks)} sample tasks and refreshed "
            f"{self._relative(self.paths.sample_csv)}."
        )
        self.console.info("Run option 8 to analyse the dataset and build the charts.")
        self.console.pause()

    def show_locations(self) -> None:
        self.console.section("FILES")
        for label, path in (
            ("Task store", self.paths.tasks_file),
            ("Backups", self.paths.backup_dir),
            ("Exports", self.paths.export_dir),
            ("Charts", self.paths.figures_dir),
            ("Dashboard", self.paths.dashboard_file),
            ("Summary", self.paths.summary_file),
            ("Log", self.paths.log_file),
        ):
            exists = "exists" if Path(path).exists() else "-"
            self.console.print(f"  {label:<12} {self._relative(path):<48} {exists}")
        self.console.pause()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _relative(self, path: Path | str) -> str:
        try:
            return str(Path(path).resolve().relative_to(self.paths.root.resolve()))
        except ValueError:
            return str(path)

    def _ask_priority(self, default: int = 3) -> int:
        options = format_priority_choices()
        choice = self.console.choose(
            "Priority", options, default=options[default - 1]
        )
        return int(choice.split(" ")[0])

    @staticmethod
    def _validate_title(raw: str) -> str:
        clean = " ".join(raw.split())
        if len(clean) < TITLE_MIN:
            raise ValidationError(
                f"title must be at least {TITLE_MIN} characters", field="title"
            )
        if len(clean) > TITLE_MAX:
            raise ValidationError(
                f"title must be at most {TITLE_MAX} characters", field="title"
            )
        return clean

    @staticmethod
    def _validate_priority_text(raw: str) -> str:
        if not raw.isdigit() or not 1 <= int(raw) <= 5:
            raise ValidationError("enter a number between 1 and 5", field="priority")
        return raw

    @staticmethod
    def _validate_days(raw: str) -> str:
        if not raw.isdigit() or not 0 <= int(raw) <= 365:
            raise ValidationError("enter a number of days between 0 and 365", field="days")
        return raw
