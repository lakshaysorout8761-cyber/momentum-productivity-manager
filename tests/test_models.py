"""Phase 4 - validation, scoring and status-transition tests."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from productivity.errors import InvalidTransitionError, ValidationError
from productivity.models import Task, normalise_tags


# ---------------------------------------------------------------------------
# Valid inputs
# ---------------------------------------------------------------------------
def test_valid_task_normalises_text(task_factory):
    task = task_factory(title="  Finish   capstone   report ", tags=[" #Study ", "study", "Notes"])
    assert task.title == "Finish capstone report"
    assert task.tags == ["Study", "Notes"]


@pytest.mark.parametrize("length", [3, 120])
def test_title_boundaries_are_accepted(task_factory, length):
    task = task_factory(title="x" * length)
    assert len(task.title) == length


@pytest.mark.parametrize("priority", [1, 5])
def test_priority_boundaries_are_accepted(task_factory, priority):
    assert task_factory(priority=priority).priority == priority


@pytest.mark.parametrize("minutes", [5, 480])
def test_estimate_boundaries_are_accepted(task_factory, minutes):
    assert task_factory(estimated_minutes=minutes).estimated_minutes == minutes


def test_due_date_may_equal_creation_date(task_factory):
    task = task_factory(created_at="2026-11-20T09:00:00", due_date="2026-11-20")
    assert task.due_date == "2026-11-20"


def test_five_tags_are_accepted(task_factory):
    tags = ["one1", "two2", "three", "four4", "five5"]
    assert task_factory(tags=tags).tags == tags


# ---------------------------------------------------------------------------
# Invalid inputs
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("length", [0, 1, 2])
def test_short_titles_are_rejected(task_factory, length):
    with pytest.raises(ValidationError) as excinfo:
        task_factory(title="x" * length)
    assert excinfo.value.field == "title"


def test_long_title_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="at most 120"):
        task_factory(title="x" * 121)


def test_long_description_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="at most 500"):
        task_factory(description="d" * 501)


def test_unknown_category_is_rejected(task_factory):
    with pytest.raises(ValidationError) as excinfo:
        task_factory(category="Gardening")
    assert excinfo.value.field == "category"


@pytest.mark.parametrize("priority", [0, 6, -1])
def test_out_of_range_priorities_are_rejected(task_factory, priority):
    with pytest.raises(ValidationError, match="between 1 and 5"):
        task_factory(priority=priority)


def test_non_numeric_priority_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="whole number"):
        task_factory(priority="high")


def test_unknown_status_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="not one of"):
        task_factory(status="blocked")


def test_due_before_creation_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="earlier than the creation"):
        task_factory(created_at="2026-11-20T09:00:00", due_date="2026-11-19")


def test_bad_due_date_format_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="not a valid date"):
        task_factory(due_date="30-02-2026")


def test_completed_task_needs_completion_time(task_factory):
    with pytest.raises(ValidationError) as excinfo:
        task_factory(status="completed", completed_at="")
    assert excinfo.value.field == "completed_at"


def test_completion_before_creation_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="earlier than the creation"):
        task_factory(
            status="completed",
            created_at="2026-11-20T09:00:00",
            completed_at="2026-11-19T10:00:00",
        )


def test_open_task_cannot_have_completion_time(task_factory):
    with pytest.raises(ValidationError, match="only completed tasks"):
        task_factory(status="todo", completed_at="2026-11-30T10:00:00")


@pytest.mark.parametrize("minutes", [4, 481])
def test_estimate_outside_range_is_rejected(task_factory, minutes):
    with pytest.raises(ValidationError, match="between 5 and 480"):
        task_factory(estimated_minutes=minutes)


def test_actual_minutes_outside_range_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="between 0 and 480"):
        task_factory(
            status="completed",
            completed_at="2026-12-01T10:00:00",
            actual_minutes=481,
        )


def test_actual_minutes_on_open_task_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="completed task"):
        task_factory(actual_minutes=20)


def test_six_tags_are_rejected(task_factory):
    with pytest.raises(ValidationError, match="at most 5 tags"):
        task_factory(tags=["aa", "bb", "cc", "dd", "ee", "ff"])


def test_one_character_tag_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="each tag"):
        task_factory(tags=["x"])


def test_bad_id_is_rejected(task_factory):
    with pytest.raises(ValidationError, match="TSK-0001"):
        task_factory(id="task-1")


def test_normalise_tags_accepts_semicolons():
    assert normalise_tags("home; errand") == ["home", "errand"]


def test_normalise_tags_rejects_wrong_type():
    with pytest.raises(ValidationError):
        normalise_tags(42)


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------
def test_from_dict_ignores_unknown_keys(task_factory):
    payload = task_factory().to_dict()
    payload["legacy_field"] = "ignore me"
    restored = Task.from_dict(payload)
    assert restored.title == "Write capstone report"


def test_from_dict_missing_field_is_rejected():
    with pytest.raises(ValidationError):
        Task.from_dict({"id": "TSK-0001", "title": "Incomplete"})


def test_round_trip_preserves_every_field(task_factory):
    task = task_factory(tags=["a1", "b2"], notes="remember this")
    assert Task.from_dict(task.to_dict()) == task


# ---------------------------------------------------------------------------
# Scoring and derived values
# ---------------------------------------------------------------------------
def test_focus_score_prefers_urgent_important_short_work(task_factory):
    urgent = task_factory(
        id="TSK-0001", priority=5, due_date="2026-12-03", estimated_minutes=15
    )
    distant = task_factory(
        id="TSK-0002", priority=1, due_date="2026-12-30", estimated_minutes=180
    )
    assert urgent.focus_score(date(2026, 12, 3)) > distant.focus_score(date(2026, 12, 3))


def test_completed_tasks_have_zero_focus_score(task_factory):
    task = task_factory(status="completed", completed_at="2026-12-01T10:00:00")
    assert task.focus_score(date(2026, 12, 3)) == 0.0


@pytest.mark.parametrize(
    "days,expected",
    [(-1, 1.0), (0, 0.8), (2, 0.8), (3, 0.5), (7, 0.5), (8, 0.2)],
)
def test_urgency_factor_boundaries(task_factory, days, expected):
    from datetime import timedelta

    today = date(2026, 12, 3)
    task = task_factory(due_date=(today + timedelta(days=days)).isoformat(),
                        created_at="2026-11-01T09:00:00")
    assert task.urgency_factor(today) == expected


@pytest.mark.parametrize(
    "minutes,expected", [(15, 1.0), (30, 1.0), (60, 0.8), (120, 0.6), (180, 0.4)]
)
def test_effort_factor_boundaries(task_factory, minutes, expected):
    assert task_factory(estimated_minutes=minutes).effort_factor() == expected


def test_overdue_and_cycle_time(task_factory):
    task = task_factory(
        due_date="2026-11-28",
        created_at="2026-11-20T09:00:00",
        status="completed",
        completed_at="2026-11-30T09:00:00",
    )
    assert task.days_until_due(date(2026, 12, 3)) == -5
    assert task.was_on_time() is False
    assert task.cycle_time_days() == 10.0


def test_search_matches_tags_and_notes(task_factory):
    task = task_factory(tags=["python"], notes="bring the printed handout")
    assert task.matches("python")
    assert task.matches("HANDOUT")
    assert not task.matches("gardening")


# ---------------------------------------------------------------------------
# Status machine
# ---------------------------------------------------------------------------
def test_allowed_transition_sets_completion_fields(task_factory):
    task = task_factory(status="in_progress")
    updated = task.transition(
        "completed", when=datetime(2026, 12, 3, 10, 30), actual_minutes=42
    )
    assert updated.status == "completed"
    assert updated.completed_at == "2026-12-03T10:30:00"
    assert updated.actual_minutes == 42


def test_default_actual_minutes_uses_estimate(task_factory):
    task = task_factory(status="in_progress", estimated_minutes=45)
    updated = task.transition("completed", when=datetime(2026, 12, 3, 10, 30))
    assert updated.actual_minutes == 45


def test_illegal_transition_is_rejected(task_factory):
    task = task_factory(status="completed")
    with pytest.raises(InvalidTransitionError):
        task.transition("cancelled")


def test_cancelled_task_can_return_to_backlog(task_factory):
    task = task_factory(status="cancelled")
    assert task.transition("todo").status == "todo"


def test_reopening_clears_completion_data(task_factory):
    task = task_factory(status="completed")
    reopened = task.transition("in_progress")
    assert reopened.completed_at == ""
    assert reopened.actual_minutes == 0
    assert reopened.cycle_time_days() is None
