"""Domain model for a single task.

This module is the single source of truth for the business rules:

* which categories and statuses exist
* how a status may change
* how a task is validated before it is stored
* how the focus score (priority ranking) is calculated

Keeping the rules here means the console, the storage layer, the CSV
importer and the tests all behave identically.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .errors import InvalidTransitionError, ValidationError

# ---------------------------------------------------------------------------
# Controlled vocabularies
# ---------------------------------------------------------------------------
CATEGORIES = (
    "Study",
    "Work",
    "Health",
    "Personal",
    "Finance",
    "Errands",
    "Learning",
)

STATUSES = ("todo", "in_progress", "completed", "cancelled")

STATUS_LABELS = {
    "todo": "To Do",
    "in_progress": "In Progress",
    "completed": "Completed",
    "cancelled": "Cancelled",
}

#: Allowed status moves. A completed task may be re-opened and a cancelled
#: task may be moved back to the backlog, but nothing can jump straight to
#: "in_progress" from "cancelled" without going through "todo".
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "todo": {"in_progress", "completed", "cancelled"},
    "in_progress": {"todo", "completed", "cancelled"},
    "completed": {"in_progress", "todo"},
    "cancelled": {"todo"},
}

PRIORITY_LABELS = {
    1: "Minimal",
    2: "Low",
    3: "Medium",
    4: "High",
    5: "Critical",
}

TITLE_MIN, TITLE_MAX = 3, 120
DESCRIPTION_MAX = 500
NOTES_MAX = 1000
ESTIMATE_MIN, ESTIMATE_MAX = 5, 480
ACTUAL_MIN, ACTUAL_MAX = 0, 480
MAX_TAGS = 5
TAG_MIN, TAG_MAX = 2, 20

ID_PATTERN = re.compile(r"^TSK-\d{4,6}$")
ISO_DATE = "%Y-%m-%d"
ISO_DATETIME = "%Y-%m-%dT%H:%M:%S"


# ---------------------------------------------------------------------------
# Small date helpers (shared with storage and the UI)
# ---------------------------------------------------------------------------
def parse_date(value: str, field_name: str = "date") -> date:
    """Parse an ISO ``YYYY-MM-DD`` string, raising a helpful error."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    text = str(value).strip()
    try:
        return datetime.strptime(text, ISO_DATE).date()
    except (ValueError, TypeError):
        raise ValidationError(
            f"'{text}' is not a valid date, use YYYY-MM-DD", field=field_name
        ) from None


def parse_datetime(value: str, field_name: str = "datetime") -> datetime:
    """Parse an ISO ``YYYY-MM-DDTHH:MM:SS`` timestamp."""
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for fmt in (ISO_DATETIME, "%Y-%m-%d %H:%M:%S", ISO_DATE):
        try:
            return datetime.strptime(text, fmt)
        except (ValueError, TypeError):
            continue
    raise ValidationError(
        f"'{text}' is not a valid timestamp, use YYYY-MM-DDTHH:MM:SS",
        field=field_name,
    )


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).strftime(ISO_DATETIME)


def as_iso_date(value: date) -> str:
    return value.strftime(ISO_DATE)


def _clean_text(value: object, limit: int, field_name: str, minimum: int = 0) -> str:
    text = " ".join(str(value or "").split())
    if len(text) < minimum:
        raise ValidationError(
            f"must be at least {minimum} characters long", field=field_name
        )
    if len(text) > limit:
        raise ValidationError(
            f"must be at most {limit} characters long (got {len(text)})",
            field=field_name,
        )
    return text


def normalise_tags(tags: object) -> list[str]:
    """Return a clean, de-duplicated list of tags.

    Accepts a list, a tuple or a ``;``/``,`` separated string so the console
    and the CSV importer can share one code path.
    """
    if tags is None:
        return []
    if isinstance(tags, str):
        raw = re.split(r"[;,]", tags)
    elif isinstance(tags, (list, tuple, set)):
        raw = list(tags)
    else:
        raise ValidationError("must be a list of short labels", field="tags")

    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw:
        text = str(item).strip().lstrip("#").strip()
        if not text:
            continue
        if not (TAG_MIN <= len(text) <= TAG_MAX):
            raise ValidationError(
                f"each tag must be {TAG_MIN}-{TAG_MAX} characters ('{text}')",
                field="tags",
            )
        key = text.casefold()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    if len(cleaned) > MAX_TAGS:
        raise ValidationError(f"use at most {MAX_TAGS} tags", field="tags")
    return cleaned


# ---------------------------------------------------------------------------
# Task
# ---------------------------------------------------------------------------
@dataclass
class Task:
    """A single unit of work tracked by the system."""

    id: str
    title: str
    category: str
    priority: int
    due_date: str
    estimated_minutes: int = 30
    status: str = "todo"
    description: str = ""
    created_at: str = field(default_factory=now_iso)
    completed_at: str = ""
    actual_minutes: int = 0
    tags: list[str] = field(default_factory=list)
    notes: str = ""

    # -- validation -----------------------------------------------------
    def __post_init__(self) -> None:
        if not ID_PATTERN.match(str(self.id or "")):
            raise ValidationError("must look like TSK-0001", field="id")

        self.title = _clean_text(self.title, TITLE_MAX, "title", TITLE_MIN)
        self.description = _clean_text(
            self.description, DESCRIPTION_MAX, "description"
        )
        self.notes = _clean_text(self.notes, NOTES_MAX, "notes")

        if self.category not in CATEGORIES:
            raise ValidationError(
                f"'{self.category}' is not one of {', '.join(CATEGORIES)}",
                field="category",
            )

        try:
            self.priority = int(self.priority)
        except (TypeError, ValueError):
            raise ValidationError("must be a whole number 1-5", field="priority") from None
        if not 1 <= self.priority <= 5:
            raise ValidationError("must be between 1 and 5", field="priority")

        if self.status not in STATUSES:
            raise ValidationError(
                f"'{self.status}' is not one of {', '.join(STATUSES)}",
                field="status",
            )

        self.created_at = parse_datetime(self.created_at, "created_at").strftime(
            ISO_DATETIME
        )
        created = datetime.strptime(self.created_at, ISO_DATETIME)

        self.due_date = as_iso_date(parse_date(self.due_date, "due_date"))
        if parse_date(self.due_date) < created.date():
            raise ValidationError(
                "cannot be earlier than the creation date", field="due_date"
            )

        if self.status == "completed":
            if not self.completed_at:
                raise ValidationError(
                    "is required once a task is completed", field="completed_at"
                )
            finished = parse_datetime(self.completed_at, "completed_at")
            if finished < created:
                raise ValidationError(
                    "cannot be earlier than the creation time", field="completed_at"
                )
            self.completed_at = finished.strftime(ISO_DATETIME)
        else:
            if self.completed_at:
                raise ValidationError(
                    "only completed tasks may have a completion time",
                    field="completed_at",
                )
            self.completed_at = ""

        try:
            self.estimated_minutes = int(self.estimated_minutes)
        except (TypeError, ValueError):
            raise ValidationError(
                "must be a whole number of minutes", field="estimated_minutes"
            ) from None
        if not ESTIMATE_MIN <= self.estimated_minutes <= ESTIMATE_MAX:
            raise ValidationError(
                f"must be between {ESTIMATE_MIN} and {ESTIMATE_MAX} minutes",
                field="estimated_minutes",
            )

        try:
            self.actual_minutes = int(self.actual_minutes or 0)
        except (TypeError, ValueError):
            raise ValidationError(
                "must be a whole number of minutes", field="actual_minutes"
            ) from None
        if not ACTUAL_MIN <= self.actual_minutes <= ACTUAL_MAX:
            raise ValidationError(
                f"must be between {ACTUAL_MIN} and {ACTUAL_MAX} minutes",
                field="actual_minutes",
            )
        if self.status != "completed" and self.actual_minutes:
            raise ValidationError(
                "can only be recorded for a completed task", field="actual_minutes"
            )

        self.tags = normalise_tags(self.tags)

    # -- factories ------------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict) -> "Task":
        """Build a task from stored JSON, ignoring unknown legacy keys."""
        if not isinstance(data, dict):
            raise ValidationError("a task record must be a dictionary")
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        payload = {key: value for key, value in data.items() if key in known}
        payload.setdefault("tags", [])
        try:
            return cls(**payload)
        except TypeError as exc:
            raise ValidationError(f"incomplete task record ({exc})") from None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "priority": self.priority,
            "status": self.status,
            "created_at": self.created_at,
            "due_date": self.due_date,
            "completed_at": self.completed_at,
            "estimated_minutes": self.estimated_minutes,
            "actual_minutes": self.actual_minutes,
            "tags": list(self.tags),
            "notes": self.notes,
        }

    # -- derived values -------------------------------------------------
    @property
    def priority_label(self) -> str:
        return PRIORITY_LABELS[self.priority]

    @property
    def status_label(self) -> str:
        return STATUS_LABELS[self.status]

    @property
    def is_open(self) -> bool:
        return self.status in ("todo", "in_progress")

    def days_until_due(self, today: date | None = None) -> int:
        reference = today or date.today()
        return (parse_date(self.due_date) - reference).days

    def is_overdue(self, today: date | None = None) -> bool:
        return self.is_open and self.days_until_due(today) < 0

    def urgency_factor(self, today: date | None = None) -> float:
        """Turn days-until-due into a 0-1 urgency weight."""
        days = self.days_until_due(today)
        if days < 0:
            return 1.0
        if days <= 2:
            return 0.8
        if days <= 7:
            return 0.5
        return 0.2

    def effort_factor(self) -> float:
        """Short tasks are easier to start, so they score slightly higher."""
        if self.estimated_minutes <= 30:
            return 1.0
        if self.estimated_minutes <= 60:
            return 0.8
        if self.estimated_minutes <= 120:
            return 0.6
        return 0.4

    def focus_score(self, today: date | None = None) -> float:
        """0-100 ranking used by the "Focus Now" view.

        ``0.5 x importance + 0.3 x urgency + 0.2 x effort`` where importance
        is the priority rescaled to 0-1. Completed and cancelled tasks score
        zero because they no longer need attention.
        """
        if not self.is_open:
            return 0.0
        importance = self.priority / 5
        score = (
            0.5 * importance
            + 0.3 * self.urgency_factor(today)
            + 0.2 * self.effort_factor()
        )
        return round(score * 100, 1)

    def cycle_time_days(self) -> float | None:
        """Elapsed time between creation and completion, in days."""
        if not self.completed_at:
            return None
        started = parse_datetime(self.created_at)
        finished = parse_datetime(self.completed_at)
        return round((finished - started).total_seconds() / 86400, 2)

    def was_on_time(self) -> bool | None:
        if not self.completed_at:
            return None
        finished = parse_datetime(self.completed_at).date()
        return finished <= parse_date(self.due_date)

    def matches(self, query: str) -> bool:
        needle = query.strip().casefold()
        if not needle:
            return True
        haystack = " ".join(
            [
                self.id,
                self.title,
                self.description,
                self.category,
                self.status,
                " ".join(self.tags),
                self.notes,
            ]
        ).casefold()
        return needle in haystack

    # -- transitions ----------------------------------------------------
    def can_transition_to(self, new_status: str) -> bool:
        return new_status in ALLOWED_TRANSITIONS.get(self.status, set())

    def transition(
        self, new_status: str, when: datetime | None = None, actual_minutes: int | None = None
    ) -> "Task":
        """Return a validated copy of the task in its new status."""
        if new_status not in STATUSES:
            raise ValidationError(
                f"'{new_status}' is not one of {', '.join(STATUSES)}", field="status"
            )
        if new_status == self.status:
            raise ValidationError(f"task is already '{self.status}'", field="status")
        if not self.can_transition_to(new_status):
            raise InvalidTransitionError(self.status, new_status)

        payload = self.to_dict()
        payload["status"] = new_status
        if new_status == "completed":
            payload["completed_at"] = (when or datetime.now()).replace(
                microsecond=0
            ).strftime(ISO_DATETIME)
            payload["actual_minutes"] = (
                self.estimated_minutes if actual_minutes is None else actual_minutes
            )
        else:
            payload["completed_at"] = ""
            payload["actual_minutes"] = 0
        return Task.from_dict(payload)

    # -- display helpers ------------------------------------------------
    def due_label(self, today: date | None = None) -> str:
        days = self.days_until_due(today)
        if self.status == "completed":
            return self.due_date
        if days < 0:
            return f"{self.due_date} (-{abs(days)}d)"
        if days == 0:
            return f"{self.due_date} (today)"
        return f"{self.due_date} (+{days}d)"

    def short(self) -> str:
        return f"{self.id}  {self.title}"


def due_in(days: int, today: date | None = None) -> str:
    """Convenience helper used by the UI for relative due dates."""
    return as_iso_date((today or date.today()) + timedelta(days=days))
