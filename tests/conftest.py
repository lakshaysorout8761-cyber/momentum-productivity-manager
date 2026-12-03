"""Shared pytest fixtures.

Every test gets a temporary data directory, so the real store in ``data/`` is
never touched and tests can run in any order.
"""

from __future__ import annotations

from datetime import date, datetime

import pytest

from productivity.config import AppPaths
from productivity.manager import TaskManager
from productivity.models import Task
from productivity.storage import JsonStorage

FIXED_NOW = datetime(2026, 12, 3, 12, 0, 0)
FIXED_TODAY = date(2026, 12, 3)


@pytest.fixture
def paths(tmp_path):
    return AppPaths.create(root=tmp_path, data_dir=tmp_path / "data").ensure()


@pytest.fixture
def storage(paths):
    return JsonStorage(paths.tasks_file, paths.backup_dir)


@pytest.fixture
def manager(storage):
    return TaskManager(storage, clock=lambda: FIXED_NOW)


@pytest.fixture
def task_factory():
    """Build a valid task; override only the field under test."""

    def make(**overrides) -> Task:
        base = {
            "id": "TSK-0001",
            "title": "Write capstone report",
            "category": "Study",
            "priority": 3,
            "due_date": "2026-12-10",
            "estimated_minutes": 60,
            "status": "todo",
            "created_at": "2026-11-20T09:00:00",
            "completed_at": "",
            "actual_minutes": 0,
            "tags": ["college"],
        }
        base.update(overrides)
        if base["status"] == "completed" and "completed_at" not in overrides:
            base["completed_at"] = "2026-12-01T18:00:00"
        return Task(**base)

    return make


@pytest.fixture
def sample_tasks(task_factory):
    """Eight tasks with hand-checked metrics (see test_analytics)."""
    return [
        task_factory(
            id="TSK-0001",
            title="Finish statistics assignment",
            category="Study",
            priority=4,
            due_date="2026-11-25",
            estimated_minutes=60,
            status="completed",
            created_at="2026-11-20T09:00:00",
            completed_at="2026-11-24T10:00:00",
            actual_minutes=50,
            tags=["college", "stats"],
        ),
        task_factory(
            id="TSK-0002",
            title="Review pull request",
            category="Work",
            priority=3,
            due_date="2026-11-26",
            estimated_minutes=30,
            status="completed",
            created_at="2026-11-21T11:00:00",
            completed_at="2026-11-30T16:00:00",
            actual_minutes=45,
            tags=["office"],
        ),
        task_factory(
            id="TSK-0003",
            title="Solve graph theory problems",
            category="Study",
            priority=5,
            due_date="2026-11-28",
            estimated_minutes=30,
            created_at="2026-11-25T10:00:00",
            tags=["college", "maths"],
        ),
        task_factory(
            id="TSK-0004",
            title="Morning run",
            category="Health",
            priority=2,
            due_date="2026-12-04",
            estimated_minutes=30,
            status="in_progress",
            created_at="2026-12-01T07:00:00",
            tags=["fitness"],
        ),
        task_factory(
            id="TSK-0005",
            title="Renew gym membership",
            category="Personal",
            priority=1,
            due_date="2026-12-05",
            estimated_minutes=15,
            status="cancelled",
            created_at="2026-11-22T19:00:00",
            tags=["admin"],
        ),
        task_factory(
            id="TSK-0006",
            title="Finish pandas chapter",
            category="Learning",
            priority=4,
            due_date="2026-12-03",
            estimated_minutes=60,
            status="completed",
            created_at="2026-11-29T20:00:00",
            completed_at="2026-12-03T09:00:00",
            actual_minutes=40,
            tags=["python"],
        ),
        task_factory(
            id="TSK-0007",
            title="Plan weekend trip",
            category="Finance",
            priority=2,
            due_date="2026-12-20",
            estimated_minutes=45,
            created_at="2026-11-30T18:00:00",
            tags=["weekend"],
        ),
        task_factory(
            id="TSK-0008",
            title="Practice SQL joins",
            category="Study",
            priority=3,
            due_date="2026-12-02",
            estimated_minutes=30,
            status="completed",
            created_at="2026-11-28T15:00:00",
            completed_at="2026-12-02T20:00:00",
            actual_minutes=30,
            tags=["college", "sql"],
        ),
    ]
