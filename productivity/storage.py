"""Persistence layer: JSON store, rolling backups and CSV exchange.

Design decisions
----------------
* **JSON is the primary store** because a task has a nested ``tags`` list and
  optional fields. JSON keeps types intact and stays human readable.
* **CSV is an exchange format** for spreadsheets and for the sample records
  required by the assignment.
* Writes are **atomic**: data is written to a temporary file and then moved
  over the real file, so a crash cannot leave a half-written store.
* A **timestamped backup** is taken before each successful save and the
  newest eight are kept. Corrupted JSON is set aside and recovered from the
  most recent usable backup.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import shutil
from datetime import datetime
from pathlib import Path

from .errors import StorageError
from .models import Task

LOGGER = logging.getLogger(__name__)

CSV_COLUMNS = [
    "id",
    "title",
    "description",
    "category",
    "priority",
    "status",
    "created_at",
    "due_date",
    "completed_at",
    "estimated_minutes",
    "actual_minutes",
    "tags",
    "notes",
]

MAX_BACKUPS = 8
SCHEMA_VERSION = 1
STAMP = "%Y%m%d-%H%M%S-%f"


class JsonStorage:
    """Read and write the task store with safety nets."""

    def __init__(
        self,
        tasks_path: Path | str,
        backup_dir: Path | str | None = None,
        max_backups: int = MAX_BACKUPS,
        logger: logging.Logger | None = None,
    ) -> None:
        self.tasks_path = Path(tasks_path)
        self.backup_dir = (
            Path(backup_dir) if backup_dir else self.tasks_path.parent / "backups"
        )
        self.max_backups = max_backups
        self.log = logger or LOGGER
        self.last_warning = ""

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------
    def exists(self) -> bool:
        return self.tasks_path.exists()

    def load(self) -> list[dict]:
        """Return the stored task dictionaries.

        A missing file is a normal first run and yields an empty list. A
        damaged file is renamed, logged and replaced with the newest backup.
        """
        self.last_warning = ""
        if not self.exists():
            self.log.info("No task store yet at %s", self.tasks_path)
            return []

        try:
            text = self.tasks_path.read_text(encoding="utf-8")
            payload = json.loads(text)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            return self._recover(f"invalid JSON ({exc})")
        except OSError as exc:
            raise StorageError(f"could not read {self.tasks_path}: {exc}") from exc

        tasks = payload.get("tasks") if isinstance(payload, dict) else payload
        if not isinstance(tasks, list):
            return self._recover("the 'tasks' entry is not a list")
        return [row for row in tasks if isinstance(row, dict)]

    def _recover(self, reason: str) -> list[dict]:
        """Move the broken file aside and restore the latest backup."""
        stamp = datetime.now().strftime(STAMP)
        corrupt_path = self.backup_dir / f"corrupt-{stamp}.json"
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.tasks_path, corrupt_path)
            self.log.error("Task store damaged (%s); copy kept at %s", reason, corrupt_path)
        except OSError as exc:  # pragma: no cover - disk failure
            self.log.error("Could not preserve damaged store: %s", exc)

        for backup in self.backup_files():
            try:
                payload = json.loads(backup.read_text(encoding="utf-8"))
                tasks = payload.get("tasks") if isinstance(payload, dict) else payload
                if isinstance(tasks, list):
                    recovered = [row for row in tasks if isinstance(row, dict)]
                    self.last_warning = (
                        f"Task store was damaged ({reason}). "
                        f"Recovered {len(recovered)} task(s) from {backup.name}."
                    )
                    self.log.warning(self.last_warning)
                    self.save(recovered, meta={"recovered_from": backup.name})
                    return recovered
            except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
                self.log.error("Backup %s is unusable: %s", backup.name, exc)

        self.last_warning = (
            f"Task store was damaged ({reason}) and no usable backup existed. "
            "The damaged copy was preserved and a fresh store was started."
        )
        self.log.error(self.last_warning)
        try:
            self.tasks_path.unlink(missing_ok=True)
        except OSError:  # pragma: no cover
            pass
        return []

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def save(self, tasks: list[dict], meta: dict | None = None) -> Path:
        """Write the task list atomically, after snapshotting the old file."""
        try:
            self.tasks_path.parent.mkdir(parents=True, exist_ok=True)
            self.backup_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(f"could not create the data folder: {exc}") from exc

        if self.tasks_path.exists() and self.tasks_path.stat().st_size > 0:
            self._snapshot()

        payload = {
            "schema_version": SCHEMA_VERSION,
            "meta": {
                "updated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                "task_count": len(tasks),
                **(meta or {}),
            },
            "tasks": tasks,
        }
        temp_path = self.tasks_path.with_suffix(self.tasks_path.suffix + ".tmp")
        try:
            with temp_path.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(payload, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.tasks_path)
        except OSError as exc:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:  # pragma: no cover
                pass
            raise StorageError(f"could not save tasks: {exc}") from exc
        self.log.info("Saved %d task(s) to %s", len(tasks), self.tasks_path)
        return self.tasks_path

    def _snapshot(self) -> Path | None:
        """Copy the current store into the backup folder and prune old ones."""
        name = f"tasks-{datetime.now().strftime(STAMP)}.json"
        target = self.backup_dir / name
        try:
            shutil.copy2(self.tasks_path, target)
            self.log.info("Backup created: %s", target.name)
        except OSError as exc:  # pragma: no cover - disk failure
            self.log.error("Backup failed: %s", exc)
            return None
        self._prune_backups()
        return target

    def _prune_backups(self) -> None:
        backups = sorted(
            self.backup_dir.glob("tasks-*.json"), key=lambda p: p.name, reverse=True
        )
        for old in backups[self.max_backups:]:
            try:
                old.unlink()
            except OSError:  # pragma: no cover
                pass

    def create_backup(self) -> Path | None:
        """Public manual backup action from the Reports & data menu."""
        if not self.tasks_path.exists():
            return None
        return self._snapshot()

    def backup_files(self) -> list[Path]:
        if not self.backup_dir.exists():
            return []
        return sorted(
            self.backup_dir.glob("tasks-*.json"), key=lambda p: p.name, reverse=True
        )

    def read_backup(self, backup: Path) -> list[dict]:
        try:
            payload = json.loads(Path(backup).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise StorageError(f"could not read backup {backup}: {exc}") from exc
        tasks = payload.get("tasks") if isinstance(payload, dict) else payload
        if not isinstance(tasks, list):
            raise StorageError(f"backup {backup} does not contain a task list")
        return [row for row in tasks if isinstance(row, dict)]


# ---------------------------------------------------------------------------
# CSV exchange
# ---------------------------------------------------------------------------
def export_csv(tasks: list[Task], path: Path | str) -> Path:
    """Write tasks to a UTF-8 CSV file (Excel friendly BOM)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            for task in tasks:
                row = task.to_dict()
                row["tags"] = "; ".join(task.tags)
                writer.writerow({key: row.get(key, "") for key in CSV_COLUMNS})
    except OSError as exc:
        raise StorageError(f"could not export CSV: {exc}") from exc
    LOGGER.info("Exported %d task(s) to %s", len(tasks), target)
    return target


def read_csv(path: Path | str) -> tuple[list[dict], list[str]]:
    """Read a CSV file into normalised dictionaries.

    Returns ``(rows, errors)`` so the caller can report exactly which rows
    were skipped and why, instead of failing the whole import.
    """
    source = Path(path)
    if not source.exists():
        raise StorageError(f"CSV file not found: {source}")

    rows: list[dict] = []
    errors: list[str] = []
    try:
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise StorageError("CSV file has no header row")
            missing = [
                column
                for column in ("title", "category", "priority", "due_date")
                if column not in reader.fieldnames
            ]
            if missing:
                raise StorageError(
                    "CSV is missing required column(s): " + ", ".join(missing)
                )
            for number, raw in enumerate(reader, start=2):
                record = {
                    str(key).strip(): (value or "").strip()
                    for key, value in raw.items()
                    if key is not None
                }
                try:
                    for numeric in (
                        "priority",
                        "estimated_minutes",
                        "actual_minutes",
                    ):
                        if record.get(numeric):
                            record[numeric] = int(float(record[numeric]))
                    record["tags"] = record.get("tags", "")
                    rows.append(record)
                except (TypeError, ValueError) as exc:
                    errors.append(f"row {number}: {exc}")
    except OSError as exc:
        raise StorageError(f"could not read CSV: {exc}") from exc

    return rows, errors
