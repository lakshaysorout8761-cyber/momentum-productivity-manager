"""Custom exception hierarchy for Momentum.

Every error the application can recover from derives from ``MomentumError``.
The console layer catches these and turns them into friendly messages instead
of letting a traceback reach the user.
"""

from __future__ import annotations


class MomentumError(Exception):
    """Base class for all application errors."""


class ValidationError(MomentumError):
    """Raised when user supplied data breaks a business rule."""

    def __init__(self, message: str, field: str | None = None) -> None:
        self.field = field
        self.message = message
        super().__init__(f"{field}: {message}" if field else message)

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.message if not self.field else f"{self.field}: {self.message}"


class InvalidTransitionError(ValidationError):
    """Raised when a task status change is not allowed."""

    def __init__(self, current: str, requested: str) -> None:
        self.current = current
        self.requested = requested
        super().__init__(
            f"cannot move from '{current}' to '{requested}'", field="status"
        )


class TaskNotFoundError(MomentumError):
    """Raised when a task id does not exist."""

    def __init__(self, task_id: str) -> None:
        self.task_id = task_id
        super().__init__(f"no task found with id '{task_id}'")


class DuplicateTaskError(MomentumError):
    """Raised when an identical active task title already exists."""

    def __init__(self, title: str, task_id: str) -> None:
        self.title = title
        self.task_id = task_id
        super().__init__(
            f"an active task with a similar title already exists ({task_id})"
        )


class StorageError(MomentumError):
    """Raised when a file cannot be read or written."""


class ExportError(MomentumError):
    """Raised when a report or export cannot be produced."""


class ExitRequested(MomentumError):
    """Raised internally when the user presses Ctrl+C or closes stdin."""
