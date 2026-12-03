"""Task manager tests: CRUD, search, sorting and import."""

from __future__ import annotations

from datetime import date

import pytest

from productivity.errors import (
    DuplicateTaskError,
    InvalidTransitionError,
    StorageError,
    TaskNotFoundError,
    ValidationError,
)
from productivity.manager import TaskManager
from productivity.models import Task
from productivity.storage import JsonStorage


def add(manager, **overrides):
    payload = {
        "title": "Write weekly review",
        "category": "Work",
        "priority": 3,
        "due_date": "2026-12-15",
        "estimated_minutes": 30,
    }
    payload.update(overrides)
    return manager.add_task(**payload)


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------
def test_add_task_assigns_sequential_ids(manager):
    first = add(manager)
    second = add(manager, title="Second task")
    assert (first.id, second.id) == ("TSK-0001", "TSK-0002")


def test_added_task_is_persisted(manager, storage):
    task = add(manager)
    reloaded = TaskManager(storage)
    assert [item.id for item in reloaded.tasks] == [task.id]


def test_duplicate_active_title_is_rejected(manager):
    add(manager)
    with pytest.raises(DuplicateTaskError):
        add(manager, title="  write   WEEKLY review ")


def test_same_title_allowed_after_completion(manager):
    first = add(manager)
    manager.complete_task(first.id)
    second = add(manager)
    assert second.id != first.id


def test_invalid_category_is_rejected(manager):
    with pytest.raises(ValidationError):
        add(manager, category="Gardening")


def test_invalid_due_date_is_rejected(manager):
    with pytest.raises(ValidationError):
        add(manager, due_date="2026-13-01")


def test_tags_are_normalised(manager):
    task = add(manager, tags=["study", "study", "exam"])
    assert task.tags == ["study", "exam"]


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------
def test_update_changes_fields_and_persists(manager, storage):
    task = add(manager)
    updated = manager.update_task(task.id, title="Revised title", priority=5)
    assert updated.title == "Revised title"
    assert updated.priority == 5
    assert TaskManager(storage).get_task(task.id).priority == 5


def test_update_rejects_unknown_field(manager):
    task = add(manager)
    with pytest.raises(ValidationError, match="cannot update"):
        manager.update_task(task.id, colour="red")


def test_update_rejects_duplicate_title(manager):
    add(manager)
    second = add(manager, title="Second task")
    with pytest.raises(DuplicateTaskError):
        manager.update_task(second.id, title="Write weekly review")


def test_update_cannot_bypass_status_machine(manager):
    task = add(manager)
    with pytest.raises(ValidationError, match="change_status"):
        manager.update_task(task.id, status="completed")


# ---------------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------------
def test_resolve_accepts_unique_prefix(manager):
    task = add(manager)
    assert manager.resolve("TSK-00").id == task.id
    assert manager.resolve("tsk-0001").id == task.id


def test_resolve_rejects_unknown_id(manager):
    add(manager)
    with pytest.raises(TaskNotFoundError):
        manager.resolve("TSK-9999")


def test_resolve_rejects_ambiguous_prefix(manager):
    add(manager)
    add(manager, title="Second task")
    with pytest.raises(ValidationError, match="more than one"):
        manager.resolve("TSK-000")


def test_get_task_is_case_insensitive(manager):
    task = add(manager)
    assert manager.get_task("tsk-0001").id == task.id


# ---------------------------------------------------------------------------
# Delete and status
# ---------------------------------------------------------------------------
def test_delete_removes_task(manager, storage):
    task = add(manager)
    removed = manager.delete_task(task.id)
    assert removed.id == task.id
    assert manager.tasks == []
    assert TaskManager(storage).tasks == []


def test_complete_sets_completion_fields(manager):
    task = add(manager)
    completed = manager.complete_task(task.id, actual_minutes=25)
    assert completed.status == "completed"
    assert completed.completed_at == "2026-12-03T12:00:00"
    assert completed.actual_minutes == 25


def test_complete_uses_estimate_when_actual_is_omitted(manager):
    task = add(manager, estimated_minutes=75)
    assert manager.complete_task(task.id).actual_minutes == 75


def test_illegal_transition_raises(manager):
    task = add(manager)
    manager.change_status(task.id, "cancelled")
    with pytest.raises(InvalidTransitionError):
        manager.change_status(task.id, "completed")


def test_reopen_clears_completion(manager):
    task = add(manager)
    manager.complete_task(task.id)
    reopened = manager.change_status(task.id, "in_progress")
    assert reopened.completed_at == ""
    assert reopened.actual_minutes == 0


def test_counts_reflect_statuses(manager, sample_tasks):
    manager.replace_all(sample_tasks)
    counts = manager.counts()
    assert counts["total"] == 8
    assert counts["completed"] == 4
    assert counts["open"] == 3
    assert counts["cancelled"] == 1
    assert counts["overdue"] == 1


# ---------------------------------------------------------------------------
# Search and sort
# ---------------------------------------------------------------------------
def test_search_by_text_and_filters(manager, sample_tasks):
    manager.replace_all(sample_tasks)
    assert [t.id for t in manager.search(query="graph")] == ["TSK-0003"]
    assert [t.id for t in manager.search(category="Study")] == [
        "TSK-0003",
        "TSK-0001",
        "TSK-0008",
    ]
    assert [t.id for t in manager.search(status="completed")] == [
        "TSK-0001",
        "TSK-0002",
        "TSK-0008",
        "TSK-0006",
    ]


def test_search_priority_and_due_filters(manager, sample_tasks):
    manager.replace_all(sample_tasks)
    assert [t.id for t in manager.search(priority=5)] == ["TSK-0003"]
    due_soon = manager.search(due_before="2026-12-05")
    assert {t.id for t in due_soon} == {
        "TSK-0001",
        "TSK-0002",
        "TSK-0003",
        "TSK-0004",
        "TSK-0005",
        "TSK-0006",
        "TSK-0008",
    }


def test_search_excludes_cancelled_by_default_filter(manager, sample_tasks):
    manager.replace_all(sample_tasks)
    visible = manager.search(include_cancelled=False)
    assert "TSK-0005" not in {task.id for task in visible}


def test_search_by_tag(manager, sample_tasks):
    manager.replace_all(sample_tasks)
    assert [t.id for t in manager.search(tag="college")] == [
        "TSK-0003",
        "TSK-0001",
        "TSK-0008",
    ]


def test_sort_by_priority_puts_critical_first(manager, sample_tasks):
    manager.replace_all(sample_tasks)
    ordered = manager.sort_tasks(manager.tasks, sort_by="priority")
    assert ordered[0].priority == 5
    assert ordered[-1].priority == 1


def test_sort_by_title_and_created(manager, sample_tasks):
    manager.replace_all(sample_tasks)
    by_title = manager.sort_tasks(manager.tasks, sort_by="title")
    assert [t.title for t in by_title] == sorted(t.title for t in manager.tasks)
    by_created = manager.sort_tasks(manager.tasks, sort_by="created")
    assert by_created[0].created_at >= by_created[-1].created_at


def test_unknown_sort_key_is_rejected(manager):
    add(manager)
    with pytest.raises(ValidationError, match="unknown sort key"):
        manager.sort_tasks(manager.tasks, sort_by="colour")


def test_focus_now_excludes_closed_tasks(manager, sample_tasks):
    manager.replace_all(sample_tasks)
    focus = manager.focus_now(3)
    assert len(focus) == 3
    assert all(task.is_open for task in focus)
    assert focus[0].id == "TSK-0003"  # overdue, priority 5


# ---------------------------------------------------------------------------
# Failure safety
# ---------------------------------------------------------------------------
def test_failed_save_does_not_change_memory(manager, monkeypatch):
    add(manager)
    before = [task.id for task in manager.tasks]

    def explode(*args, **kwargs):
        raise StorageError("disk full")

    monkeypatch.setattr(manager.storage, "save", explode)
    with pytest.raises(StorageError):
        add(manager, title="This should not survive")
    assert [task.id for task in manager.tasks] == before


# ---------------------------------------------------------------------------
# CSV import / export
# ---------------------------------------------------------------------------
def test_import_csv_assigns_ids_and_skips_bad_rows(manager, tmp_path):
    csv_path = tmp_path / "import.csv"
    csv_path.write_text(
        "title,category,priority,due_date,estimated_minutes,status,actual_minutes\n"
        "Imported task one,Study,4,2026-12-20,45,todo,\n"
        "Imported task two,Work,2,2026-12-21,30,completed,25\n"
        "Bad task,Gardening,3,2026-12-22,30,todo,\n",
        encoding="utf-8",
    )
    report = manager.import_csv(csv_path)
    assert report.imported == 2
    assert report.total_skipped == 1
    assert [task.id for task in manager.tasks] == ["TSK-0001", "TSK-0002"]
    completed = manager.tasks[1]
    assert completed.status == "completed"
    assert completed.completed_at  # filled automatically


def test_import_missing_file_raises(manager, tmp_path):
    with pytest.raises(StorageError):
        manager.import_csv(tmp_path / "missing.csv")


def test_export_csv_creates_file(manager, sample_tasks, tmp_path):
    manager.replace_all(sample_tasks)
    target = manager.export_csv(tmp_path / "out.csv")
    assert target.exists()
    assert target.read_text(encoding="utf-8-sig").count("\n") == 9  # header + 8


def test_replace_all_overwrites_store(manager, sample_tasks):
    add(manager)
    manager.replace_all(sample_tasks)
    assert [task.id for task in manager.tasks] == [task.id for task in sample_tasks]


def test_due_default_uses_injected_clock(manager):
    assert manager.due_default(7) == "2026-12-10"
