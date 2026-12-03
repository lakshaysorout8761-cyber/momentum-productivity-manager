"""Console presentation helpers.

All formatting functions return strings so they can be unit-tested, written
to output traces or printed with colour. Input helpers validate on the spot
and never let a bad value reach the domain layer.
"""

from __future__ import annotations

import os
import sys
import textwrap
from datetime import date, datetime, timedelta
from typing import Callable, Iterable, Sequence

from .errors import ExitRequested, ValidationError
from .models import CATEGORIES, PRIORITY_LABELS, STATUS_LABELS, Task, parse_date

WIDTH = 74


class ActionCancelled(Exception):
    """The user typed 'cancel' to leave the current screen."""


class Console:
    """Small wrapper around stdout with optional ANSI colour."""

    CODES = {
        "bold": "1",
        "dim": "2",
        "red": "31",
        "green": "32",
        "yellow": "33",
        "blue": "34",
        "magenta": "35",
        "cyan": "36",
        "grey": "90",
    }

    def __init__(
        self,
        stream=None,
        color: bool | None = None,
        input_stream=None,
    ) -> None:
        self.stream = stream or sys.stdout
        self.input = input_stream or sys.stdin
        if color is None:
            color = bool(getattr(self.stream, "isatty", lambda: False)())
        self.color = color
        if self.color and os.name == "nt":  # enable VT sequences on Windows
            try:
                os.system("")
            except Exception:  # pragma: no cover - best effort
                pass

    # -- output ---------------------------------------------------------
    def paint(self, text: str, style: str | None) -> str:
        if not self.color or not style:
            return text
        code = self.CODES.get(style)
        return f"\x1b[{code}m{text}\x1b[0m" if code else text

    def print(self, text: str = "", style: str | None = None) -> None:
        print(self.paint(text, style), file=self.stream)

    def rule(self, char: str = "-", width: int = WIDTH, style: str = "grey") -> None:
        self.print(char * width, style)

    def header(self, title: str, subtitle: str | None = None) -> None:
        self.print()
        self.print("=" * WIDTH, "cyan")
        self.print(f"  {title}", "bold")
        if subtitle:
            self.print(f"  {subtitle}", "grey")
        self.print("=" * WIDTH, "cyan")

    def section(self, title: str) -> None:
        self.print()
        self.print(f"  {title}", "bold")
        self.print("  " + "-" * (WIDTH - 2), "grey")

    def success(self, message: str) -> None:
        self.print(f"  [OK] {message}", "green")

    def error(self, message: str) -> None:
        self.print(f"  [ERROR] {message}", "red")

    def warning(self, message: str) -> None:
        self.print(f"  [WARN] {message}", "yellow")

    def info(self, message: str) -> None:
        self.print(f"  {message}", "grey")

    def pause(self, label: str = "Press Enter to return to the menu") -> None:
        try:
            self.print()
            self.stream.write(f"  {label}...")
            self.stream.flush()
            self.input.readline()
            self.print()
        except (KeyboardInterrupt, EOFError):  # pragma: no cover
            raise ExitRequested() from None

    # -- input ----------------------------------------------------------
    def _read(self, prompt: str) -> str:
        try:
            self.stream.write(f"  {prompt}")
            self.stream.flush()
            line = self.input.readline()
        except (KeyboardInterrupt, EOFError):
            raise ExitRequested() from None
        if line == "":  # closed stdin
            raise ExitRequested()
        return line.rstrip("\n")

    def ask(
        self,
        label: str,
        default: str | None = None,
        allow_blank: bool = False,
        validator: Callable[[str], str] | None = None,
        hint: str | None = None,
        allow_cancel: bool = True,
    ) -> str:
        suffix = f" [{default}]" if default is not None else ""
        text = f"{label}{suffix}: "
        if hint:
            self.info(hint)
        while True:
            raw = self._read(text).strip()
            if raw.casefold() in {"cancel", "back"} and allow_cancel:
                raise ActionCancelled()
            if not raw:
                if default is not None:
                    raw = str(default)
                elif allow_blank:
                    return ""
                else:
                    self.error("this field is required")
                    continue
            try:
                return validator(raw) if validator else raw
            except ValidationError as exc:
                self.error(str(exc))

    def ask_int(
        self,
        label: str,
        low: int,
        high: int,
        default: int | None = None,
    ) -> int:
        def validate(raw: str) -> int:
            try:
                value = int(raw)
            except ValueError:
                raise ValidationError("enter a whole number", field=label) from None
            if not low <= value <= high:
                raise ValidationError(
                    f"enter a number between {low} and {high}", field=label
                )
            return value

        return self.ask(label, default=str(default) if default is not None else None, validator=validate)

    def choose(
        self,
        label: str,
        options: Sequence[str],
        default: str | None = None,
        allow_blank: bool = False,
    ) -> str:
        """Show a numbered list and return the chosen option text."""
        self.print()
        for index, option in enumerate(options, start=1):
            self.print(f"    {index}. {option}")
        self.print()

        def validate(raw: str) -> str:
            try:
                index = int(raw)
            except ValueError:
                raise ValidationError("enter the number of an option", field=label) from None
            if not 1 <= index <= len(options):
                raise ValidationError(f"choose between 1 and {len(options)}", field=label)
            return options[index - 1]

        if default is not None and default not in options:
            default = None
        default_index = str(options.index(default) + 1) if default in options else None
        if allow_blank:
            raw = self.ask(
                label, default=default_index or "", allow_blank=True, validator=lambda v: v
            )
            if raw.strip() == "":
                return ""
        return self.ask(label, default=default_index, validator=validate)

    def ask_date(
        self,
        label: str = "Due date",
        default: str | None = None,
        allow_blank: bool = False,
        minimum: date | None = None,
        maximum: date | None = None,
    ) -> str:
        def validate(raw: str) -> str:
            value = _parse_relative_date(raw)
            if minimum and value < minimum:
                raise ValidationError(
                    f"date cannot be before {minimum.isoformat()}", field=label
                )
            if maximum and value > maximum:
                raise ValidationError(
                    f"date cannot be after {maximum.isoformat()}", field=label
                )
            return value.isoformat()

        return self.ask(
            label,
            default=default,
            allow_blank=allow_blank,
            validator=validate,
            hint="YYYY-MM-DD, or 'today', 'tomorrow', '+3' for three days from now",
        )

    def ask_tags(self, label: str = "Tags") -> list[str]:
        raw = self.ask(
            label,
            allow_blank=True,
            hint="comma separated, up to 5 tags (press Enter to skip)",
        )
        return [item.strip() for item in raw.split(",") if item.strip()]

    def confirm(self, label: str, default: bool = False) -> bool:
        marker = "Y/n" if default else "y/N"
        while True:
            raw = self._read(f"{label} [{marker}]: ").strip().casefold()
            if raw in {"cancel", "back"}:
                raise ActionCancelled()
            if not raw:
                return default
            if raw in {"y", "yes", "1", "true"}:
                return True
            if raw in {"n", "no", "0", "false"}:
                return False
            self.error("answer y or n")


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------
def _parse_relative_date(raw: str) -> date:
    text = raw.strip().casefold()
    today = date.today()
    if text == "today":
        return today
    if text == "tomorrow":
        return today + timedelta(days=1)
    if text == "yesterday":
        return today - timedelta(days=1)
    if text.startswith("+") and text[1:].isdigit():
        return today + timedelta(days=int(text[1:]))
    if text.endswith("d") and text[:-1].isdigit():
        return today + timedelta(days=int(text[:-1]))
    return parse_date(raw, "date")


# ---------------------------------------------------------------------------
# Table and detail rendering
# ---------------------------------------------------------------------------
def clip(text: object, width: int) -> str:
    value = str(text)
    if len(value) <= width:
        return value
    return value[: max(0, width - 2)] + ".."


def format_table(
    tasks: Iterable[Task], today: date | None = None, show_score: bool = True
) -> str:
    rows = list(tasks)
    if not rows:
        return "  No tasks to show. Add one with option 1, or clear the filters."

    reference = today or date.today()
    header = (
        f"  {'ID':<8} {'Title':<30} {'Category':<10} {'Pri':>3} "
        f"{'Status':<11} {'Due':<20}"
    )
    if show_score:
        header += f" {'Score':>6}"
    lines = [header, "  " + "-" * (len(header) - 2)]
    for task in rows:
        status = STATUS_LABELS[task.status]
        line = (
            f"  {task.id:<8} {clip(task.title, 30):<30} {task.category:<10} "
            f"{task.priority:>3} {status:<11} {clip(task.due_label(reference), 20):<20}"
        )
        if show_score:
            score = f"{task.focus_score(reference):>6.1f}" if task.is_open else "     -"
            line += f" {score}"
        lines.append(line)
    return "\n".join(lines)


def format_focus(tasks: Iterable[Task], limit: int = 5) -> str:
    rows = list(tasks)[:limit]
    if not rows:
        return "  Nothing open - enjoy the clear board."
    lines = ["  Rank  ID        Title                                   Score  Due"]
    lines.append("  " + "-" * 78)
    for index, task in enumerate(rows, start=1):
        lines.append(
            f"  {index:>4}  {task.id:<8}  {clip(task.title, 36):<36}  "
            f"{task.focus_score():>5.1f}  {task.due_label()}"
        )
    return "\n".join(lines)


def format_task_detail(task: Task) -> str:
    focus = f"{task.focus_score():.1f} / 100" if task.is_open else "-"
    actual = (
        f"{task.actual_minutes} min" if task.status == "completed" else "-"
    )
    lines = [
        f"  {'ID':<12} {task.id:<30} {'Priority':<10} {task.priority} ({task.priority_label})",
        f"  {'Title':<12} {task.title}",
        f"  {'Category':<12} {task.category:<30} {'Status':<10} {task.status_label}",
        f"  {'Created':<12} {task.created_at:<30} {'Due':<10} {task.due_label()}",
        f"  {'Estimate':<12} {task.estimated_minutes} min"
        f"{'':<24} {'Actual':<10} {actual}",
        f"  {'Focus':<12} {focus:<30} {'Tags':<10} "
        f"{', '.join(task.tags) if task.tags else '-'}",
    ]
    if task.description:
        wrapped = textwrap.wrap(task.description, width=58) or [""]
        lines.append(f"  {'Description':<12} {wrapped[0]}")
        for extra in wrapped[1:]:
            lines.append(f"  {'':<12} {extra}")
    if task.notes:
        wrapped = textwrap.wrap(task.notes, width=58) or [""]
        lines.append(f"  {'Notes':<12} {wrapped[0]}")
        for extra in wrapped[1:]:
            lines.append(f"  {'':<12} {extra}")
    if task.completed_at:
        cycle = task.cycle_time_days()
        on_time = "on time" if task.was_on_time() else "late"
        lines.append(
            f"  {'Completed':<12} {task.completed_at:<30} "
            f"{'Cycle':<10} {cycle:.1f} d ({on_time})"
        )
    return "\n".join(lines)


def format_counts(counts: dict[str, int]) -> str:
    return (
        f"  {counts['total']} total  |  {counts['open']} open  |  "
        f"{counts['completed']} completed  |  {counts['cancelled']} cancelled  |  "
        f"{counts['overdue']} overdue"
    )


def format_status_choices() -> str:
    return ", ".join(f"{key} ({label})" for key, label in STATUS_LABELS.items())


def format_category_choices() -> list[str]:
    return list(CATEGORIES)


def format_priority_choices() -> list[str]:
    return [f"{value} - {PRIORITY_LABELS[value]}" for value in range(1, 6)]


def menu_text(title: str, items: Sequence[tuple[str, str]]) -> str:
    lines = [f"  {title}", "  " + "-" * (WIDTH - 2)]
    for key, label in items:
        lines.append(f"   {key:>2}. {label}")
    return "\n".join(lines)


def timestamp_slug(moment: datetime | None = None) -> str:
    return (moment or datetime.now()).strftime("%Y%m%d-%H%M%S")
