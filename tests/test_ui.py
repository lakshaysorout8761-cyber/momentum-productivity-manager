"""Console formatting and input validation tests."""

from __future__ import annotations

import io
from datetime import date, timedelta

import pytest

from productivity.errors import ExitRequested
from productivity.ui import (
    ActionCancelled,
    Console,
    clip,
    format_focus,
    format_table,
    format_task_detail,
)


def make_console(script: str = "") -> tuple[Console, io.StringIO]:
    output = io.StringIO()
    return (
        Console(stream=output, input_stream=io.StringIO(script), color=False),
        output,
    )


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def test_empty_table_message():
    assert "No tasks to show" in format_table([])


def test_table_contains_ids_and_untruncated_due(task_factory):
    today = date(2026, 12, 3)
    task = task_factory(due_date="2026-11-28", priority=5)
    text = format_table([task], today=today)
    assert "TSK-0001" in text
    assert "2026-11-28 (-5d)" in text
    assert "..  " not in text


def test_long_titles_are_clipped(task_factory):
    task = task_factory(title="A very long task title " * 4)
    text = format_table([task])
    assert ".." in text
    assert len(text.splitlines()[2]) <= 100


def test_detail_view_shows_every_key_field(task_factory):
    task = task_factory(description="Bring the printed handout to class.", tags=["study"])
    text = format_task_detail(task)
    assert "TSK-0001" in text
    assert "Write capstone report" in text
    assert "Study" in text
    assert "study" in text
    assert "Bring the printed handout" in text


def test_focus_list_is_ranked(task_factory):
    tasks = [
        task_factory(id="TSK-0001", priority=5, due_date="2026-12-03"),
        task_factory(id="TSK-0002", priority=1, due_date="2026-12-30"),
    ]
    text = format_focus(tasks, limit=2)
    assert "TSK-0001" in text
    assert text.index("TSK-0001") < text.index("TSK-0002")


def test_clip_keeps_short_text():
    assert clip("abcdef", 10) == "abcdef"
    assert clip("abcdefghij", 8) == "abcdef.."


def test_colour_codes_can_be_enabled():
    console = Console(stream=io.StringIO(), color=True)
    assert console.paint("hello", "red").startswith("\x1b[")


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------
def test_ask_int_retries_until_valid():
    console, output = make_console("abc\n99\n7\n")
    assert console.ask_int("Age", 1, 10) == 7
    assert "whole number" in output.getvalue()
    assert "between 1 and 10" in output.getvalue()


def test_ask_int_uses_default_on_blank():
    console, _ = make_console("\n")
    assert console.ask_int("Age", 1, 100, default=30) == 30


def test_required_field_reprompts():
    console, output = make_console("\nValid name\n")
    assert console.ask("Name") == "Valid name"
    assert "required" in output.getvalue()


def test_ask_date_accepts_iso_and_relative():
    today = date.today()
    console, _ = make_console("today\ntomorrow\n+3\n2026-12-25\n")
    assert console.ask_date() == today.isoformat()
    assert console.ask_date() == (today + timedelta(days=1)).isoformat()
    assert console.ask_date() == (today + timedelta(days=3)).isoformat()
    assert console.ask_date() == "2026-12-25"


def test_ask_date_rejects_bad_date_then_accepts():
    console, output = make_console("2026-02-30\n2026-12-10\n")
    assert console.ask_date() == "2026-12-10"
    assert "not a valid date" in output.getvalue()


def test_ask_date_enforces_minimum():
    console, _ = make_console("2020-01-01\n2030-01-01\n")
    assert console.ask_date(minimum=date(2026, 1, 1)) == "2030-01-01"


def test_choose_maps_number_to_option():
    console, _ = make_console("9\n2\n")
    assert console.choose("Pick", ["Alpha", "Beta"]) == "Beta"


def test_confirm_defaults_to_no_on_blank():
    console, _ = make_console("\n")
    assert console.confirm("Continue?", default=False) is False


def test_confirm_rejects_unknown_answer():
    console, output = make_console("maybe\ny\n")
    assert console.confirm("Continue?") is True
    assert "answer y or n" in output.getvalue()


def test_cancel_is_detected():
    console, _ = make_console("cancel\n")
    with pytest.raises(ActionCancelled):
        console.ask("Name")


def test_closed_input_raises_exit_requested():
    console, _ = make_console("")
    with pytest.raises(ExitRequested):
        console.ask("Name")


def test_ask_tags_splits_and_trims():
    console, _ = make_console("study, exam ,, notes\n")
    assert console.ask_tags() == ["study", "exam", "notes"]
