"""Task service layer.

All task operations go through :class:`TaskManager`. It owns the in-memory
list, delegates persistence to :class:`~productivity.storage.JsonStorage` and
guarantees that a failed save never leaves the in-memory state out of sync
with the file on disk (tasks are saved before they are committed).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable

from .errors import (
    DuplicateTaskError,
    StorageError,
    TaskNotFoundError,
    ValidationError,
)
from .models import (
    CATEGORIES,
    STATUSES,
    Task,
    as_iso_date,
    due_in,
    normalise_tags,
    now_iso,
    parse_date,
)
from .storage import JsonStorage, export_csv, read_csv

LOGGER = logging.getLogger(__name__)


@dataclass
class ImportReport:
    imported: int = 0
    skipped: list[str] = field(default_factory=list)

    @property
    def total_skipped(self) -> int:
        return len(self.skipped)


class TaskManager:
    """CRUD, search, sorting and bulk import for tasks."""

    def __init__(
        self,
        storage: JsonStorage,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.storage = storage
        self._clock = clock or datetime.now
        self.tasks: list[Task] = []
        self.load_warning = ""
        self.skipped_on_load = 0
        self.reload()

    # ------------------------------------------------------------------
    # Loading and committing
    # ------------------------------------------------------------------
    def reload(self) -> None:
        raw = self.storage.load()
        self.load_warning = self.storage.last_warning
        loaded: list[Task] = []
        broken: list[str] = []
        for row in raw:
            try:
                loaded.append(Task.from_dict(row))
            except ValidationError as exc:
                label = row.get("id") or row.get("title") or "unknown"
                broken.append(f"{label}: {exc}")
        self.skipped_on_load = len(broken)
        if broken:
            LOGGER.warning("Skipped %d invalid task record(s)", len(broken))
            note = f"Skipped {len(broken)} invalid record(s) while loading."
            self.load_warning = f"{self.load_warning} {note}".strip()
        self.tasks = loaded

    def _commit(self, tasks: Iterable[Task]) -> None:
        """Persist first, then replace the in-memory list."""
        new_tasks = list(tasks)
        payload = [task.to_dict() for task in new_tasks]
        self.storage.save(payload, meta={"task_count": len(new_tasks)})
        self.tasks = new_tasks

    def _now(self) -> datetime:
        return self._clock().replace(microsecond=0)

    # ------------------------------------------------------------------
    # Identifiers
    # ------------------------------------------------------------------
    def next_id(self) -> str:
        highest = 0
        for task in self.tasks:
            try:
                highest = max(highest, int(task.id.split("-")[1]))
            except (IndexError, ValueError):
                continue
        return f"TSK-{highest + 1:04d}"

    def get_task(self, task_id: str) -> Task:
        wanted = (task_id or "").strip().upper()
        for task in self.tasks:
            if task.id.upper() == wanted:
                return task
        raise TaskNotFoundError(task_id)

    def resolve(self, partial_id: str) -> Task:
        """Accept a full id or an unambiguous prefix such as ``TSK-00``."""
        text = (partial_id or "").strip().upper()
        if not text:
            raise ValidationError("enter a task id such as TSK-0001", field="id")
        try:
            return self.get_task(text)
        except TaskNotFoundError:
            pass
        matches = [task for task in self.tasks if task.id.upper().startswith(text)]
        if not matches:
            raise TaskNotFoundError(partial_id)
        if len(matches) > 1:
            options = ", ".join(task.id for task in matches[:6])
            raise ValidationError(
                f"'{partial_id}' matches more than one task ({options})", field="id"
            )
        return matches[0]

    # ------------------------------------------------------------------
    # Create / update / delete
    # ------------------------------------------------------------------
    def add_task(
        self,
        title: str,
        category: str,
        priority: int = 3,
        due_date: str | None = None,
        estimated_minutes: int = 30,
        description: str = "",
        tags: object = None,
        notes: str = "",
    ) -> Task:
        clean_title = " ".join(str(title or "").split())
        for existing in self.tasks:
            if existing.is_open and existing.title.casefold() == clean_title.casefold():
                raise DuplicateTaskError(clean_title, existing.id)

        task = Task(
            id=self.next_id(),
            title=clean_title,
            category=self._normalise_category(category),
            priority=priority,
            due_date=due_date or due_in(7),
            estimated_minutes=estimated_minutes,
            description=description,
            tags=normalise_tags(tags),
            notes=notes,
            created_at=self._now().strftime("%Y-%m-%dT%H:%M:%S"),
        )
        self._commit([*self.tasks, task])
        LOGGER.info("Added task %s (%s)", task.id, task.title)
        return task

    def update_task(self, task_id: str, **changes: object) -> Task:
        task = self.resolve(task_id)
        allowed = {
            "title",
            "description",
            "category",
            "priority",
            "due_date",
            "estimated_minutes",
            "tags",
            "notes",
        }
        if "status" in changes:
            raise ValidationError(
                "use change_status() to move a task between statuses", field="status"
            )
        unknown = set(changes) - allowed
        if unknown:
            raise ValidationError(
                "cannot update field(s): " + ", ".join(sorted(unknown))
            )

        payload = task.to_dict()
        payload.update({key: value for key, value in changes.items() if value is not None})
        if "category" in payload:
            payload["category"] = self._normalise_category(payload["category"])
        if "title" in payload:
            payload["title"] = " ".join(str(payload["title"]).split())
            for other in self.tasks:
                if (
                    other.id != task.id
                    and other.is_open
                    and other.title.casefold() == payload["title"].casefold()
                ):
                    raise DuplicateTaskError(payload["title"], other.id)
        updated = Task.from_dict(payload)
        self._commit([updated if item.id == task.id else item for item in self.tasks])
        LOGGER.info("Updated task %s", updated.id)
        return updated

    def change_status(
        self, task_id: str, new_status: str, actual_minutes: int | None = None
    ) -> Task:
        task = self.resolve(task_id)
        updated = task.transition(
            new_status,
            when=self._now(),
            actual_minutes=actual_minutes,
        )
        self._commit([updated if item.id == task.id else item for item in self.tasks])
        LOGGER.info("Task %s moved %s -> %s", task.id, task.status, new_status)
        return updated

    def complete_task(self, task_id: str, actual_minutes: int | None = None) -> Task:
        return self.change_status(task_id, "completed", actual_minutes=actual_minutes)

    def delete_task(self, task_id: str) -> Task:
        task = self.resolve(task_id)
        self._commit([item for item in self.tasks if item.id != task.id])
        LOGGER.info("Deleted task %s", task.id)
        return task

    def replace_all(self, tasks: list[Task]) -> None:
        """Used by the seed command and by restores."""
        self._commit(tasks)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def search(
        self,
        query: str = "",
        status: str | None = None,
        category: str | None = None,
        priority: int | None = None,
        due_before: str | date | None = None,
        tag: str | None = None,
        include_cancelled: bool = True,
        sort_by: str = "score",
        reverse: bool = False,
    ) -> list[Task]:
        results = [
            task
            for task in self.tasks
            if (include_cancelled or task.status != "cancelled")
            and task.matches(query)
            and (status is None or task.status == status)
            and (category is None or task.category.casefold() == str(category).casefold())
            and (priority is None or task.priority == int(priority))
            and (
                due_before is None
                or parse_date(task.due_date)
                <= (due_before if isinstance(due_before, date) else parse_date(due_before))
            )
            and (
                tag is None
                or any(tag.casefold().strip("#") == item.casefold() for item in task.tags)
            )
        ]
        return self.sort_tasks(results, sort_by=sort_by, reverse=reverse)

    def sort_tasks(
        self, tasks: list[Task], sort_by: str = "score", reverse: bool = False
    ) -> list[Task]:
        today = self._now().date()
        key_name = (sort_by or "score").lower()
        if key_name == "priority":
            ordered = sorted(tasks, key=lambda t: (-t.priority, t.due_date))
        elif key_name == "due":
            ordered = sorted(tasks, key=lambda t: (t.due_date, -t.priority))
        elif key_name == "created":
            ordered = sorted(tasks, key=lambda t: t.created_at, reverse=True)
        elif key_name == "title":
            ordered = sorted(tasks, key=lambda t: t.title.casefold())
        elif key_name == "status":
            rank = {name: index for index, name in enumerate(STATUSES)}
            ordered = sorted(tasks, key=lambda t: (rank[t.status], t.due_date))
        elif key_name == "score":
            ordered = sorted(
                tasks, key=lambda t: (-t.focus_score(today), t.due_date, t.id)
            )
        else:
            raise ValidationError(
                f"unknown sort key '{sort_by}'", field="sort_by"
            )
        return list(reversed(ordered)) if reverse else ordered

    def focus_now(self, limit: int = 5) -> list[Task]:
        open_tasks = self.sort_tasks([task for task in self.tasks if task.is_open])
        return open_tasks[:limit]

    def counts(self) -> dict[str, int]:
        today = self._now().date()
        completed = sum(1 for t in self.tasks if t.status == "completed")
        return {
            "total": len(self.tasks),
            "open": sum(1 for t in self.tasks if t.is_open),
            "completed": completed,
            "cancelled": sum(1 for t in self.tasks if t.status == "cancelled"),
            "overdue": sum(1 for t in self.tasks if t.is_overdue(today)),
        }

    # ------------------------------------------------------------------
    # CSV exchange
    # ------------------------------------------------------------------
    def export_csv(self, path: Path | str) -> Path:
        return export_csv(self.tasks, path)

    def import_csv(self, path: Path | str) -> ImportReport:
        rows, errors = read_csv(path)
        report = ImportReport(skipped=list(errors))

        next_number = int(self.next_id().split("-")[1])
        candidates: list[Task] = []
        for row in rows:
            try:
                record = dict(row)
                record["id"] = f"TSK-{next_number:04d}"
                record["title"] = " ".join(str(record.get("title", "")).split())
                record["category"] = self._normalise_category(record.get("category", ""))
                record["priority"] = int(record.get("priority") or 3)
                record["estimated_minutes"] = int(
                    record.get("estimated_minutes") or 30
                )
                record["actual_minutes"] = int(record.get("actual_minutes") or 0)
                record.setdefault("status", "todo")
                record["status"] = str(record["status"] or "todo").lower()
                record.setdefault("created_at", now_iso())
                record.setdefault("due_date", due_in(7))
                if record["status"] == "completed":
                    if not record.get("completed_at"):
                        record["completed_at"] = now_iso()
                    if not record["actual_minutes"]:
                        record["actual_minutes"] = record["estimated_minutes"]
                else:
                    record["completed_at"] = ""
                    record["actual_minutes"] = 0
                task = Task.from_dict(record)
                candidates.append(task)
                next_number += 1
            except (ValidationError, ValueError, TypeError) as exc:
                report.skipped.append(f"{row.get('title') or 'row'}: {exc}")

        if candidates:
            combined = [*self.tasks, *candidates]
            try:
                self._commit(combined)
            except StorageError:
                raise
            report.imported = len(candidates)
        LOGGER.info(
            "CSV import: %d imported, %d skipped", report.imported, report.total_skipped
        )
        return report

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _normalise_category(value: object) -> str:
        text = str(value or "").strip()
        for category in CATEGORIES:
            if category.casefold() == text.casefold():
                return category
        raise ValidationError(
            f"'{text}' is not one of {', '.join(CATEGORIES)}", field="category"
        )

    def due_default(self, days: int = 7) -> str:
        return as_iso_date(self._now().date() + timedelta(days=days))
