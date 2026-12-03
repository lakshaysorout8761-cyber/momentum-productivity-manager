"""Reproducible sample dataset.

The seed generates roughly eight weeks of realistic activity relative to
*today*, so the analytics, charts and screenshots look meaningful the moment
the project is cloned. It deliberately includes overdue work, cancelled
tasks, short and long tasks, and a small completion streak.
"""

from __future__ import annotations

import logging
import random
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

from .errors import ValidationError
from .models import Task, normalise_tags
from .storage import export_csv

LOGGER = logging.getLogger(__name__)

TITLES = {
    "Study": [
        "Revise Python file handling notes",
        "Complete DBMS assignment 3",
        "Solve graph theory problem set",
        "Prepare for operating systems quiz",
        "Summarise research paper on HCI",
        "Practice SQL joins on sample data",
        "Review data structures flashcards",
        "Draft compiler design lab record",
        "Read chapter 5 of statistics textbook",
        "Attempt previous year Python paper",
        "Group study for discrete maths",
        "Submit software engineering journal",
        "Solve dynamic programming exercises",
        "Prepare viva questions for DBMS",
    ],
    "Work": [
        "Update sprint board and tickets",
        "Review pull request for auth module",
        "Prepare client status deck",
        "Fix pagination bug in dashboard",
        "Write API documentation",
        "Plan next sprint backlog",
        "Respond to support escalations",
        "Refactor report export service",
        "Interview candidate for backend role",
        "Sync with design on onboarding flow",
        "Deploy release 2.4 to staging",
        "Clean up old feature flags",
        "Draft the quarterly roadmap summary",
        "Pair on the payment gateway bug",
    ],
    "Health": [
        "Morning run - 5 km",
        "Book dentist appointment",
        "Meal prep for the week",
        "Yoga and stretching session",
        "Annual health check-up",
        "Order refill of vitamins",
        "Evening walk after dinner",
        "Track sleep for seven days",
        "Strength training - upper body",
        "Schedule eye test",
        "Prepare healthy lunch boxes",
        "Meditation - 10 minutes",
    ],
    "Personal": [
        "Call family in the evening",
        "Organise wardrobe",
        "Renew gym membership",
        "Plan weekend trip",
        "Back up laptop photos",
        "Buy birthday gift for Riya",
        "Fix leaking kitchen tap",
        "Read 30 pages of novel",
        "Update emergency contacts",
        "Clean study desk",
        "Write journal entry",
        "Schedule haircut",
    ],
    "Finance": [
        "Pay electricity bill",
        "Review monthly budget",
        "Transfer savings to recurring deposit",
        "File GST documents",
        "Compare health insurance plans",
        "Settle credit card dues",
        "Update expense tracker",
        "Renew domain subscription",
        "Plan SIP increase",
        "Reconcile bank statement",
        "Submit reimbursement form",
        "Review subscription charges",
    ],
    "Errands": [
        "Collect courier from post office",
        "Return library books",
        "Buy printer paper and ink",
        "Pick up dry cleaning",
        "Renew vehicle insurance",
        "Get passport photos clicked",
        "Drop parcel at courier desk",
        "Buy groceries for the week",
        "Collect repaired headphones",
        "Submit forms at college office",
        "Refill gas cylinder",
        "Return faulty charger",
    ],
    "Learning": [
        "Finish pandas tutorial chapter",
        "Build a small Flask project",
        "Watch system design lecture",
        "Practice 10 SQL problems",
        "Read clean code chapter 4",
        "Complete Coursera week 2",
        "Write notes on REST APIs",
        "Try a Kaggle starter notebook",
        "Learn git branching basics",
        "Follow along matplotlib workshop",
        "Read article on prompt design",
        "Solve three LeetCode easy problems",
    ],
}

TAGS = {
    "Study": ["college", "notes", "exam"],
    "Work": ["office", "sprint", "meeting"],
    "Health": ["fitness", "routine", "self-care"],
    "Personal": ["home", "family", "weekend"],
    "Finance": ["bills", "money", "admin"],
    "Errands": ["outside", "quick", "admin"],
    "Learning": ["python", "course", "practice"],
}

DESCRIPTIONS = {
    "Study": "Work through the material and write a one-page summary.",
    "Work": "Keep the team updated once this is done.",
    "Health": "Small consistent effort beats one long session.",
    "Personal": "Protect a quiet slot in the evening for this.",
    "Finance": "Check the receipt and update the tracker afterwards.",
    "Errands": "Batch this with other trips outside to save time.",
    "Learning": "Take notes and try the examples in a scratch file.",
}

# How many tasks of each category to create.
COUNTS = {
    "Study": 14,
    "Work": 14,
    "Health": 11,
    "Personal": 11,
    "Finance": 9,
    "Errands": 9,
    "Learning": 10,
}

ESTIMATES = [15, 20, 30, 30, 30, 45, 60, 60, 90, 120, 180]
PRIORITY_WEIGHTS = [0.08, 0.18, 0.38, 0.26, 0.10]
STATUS_WEIGHTS = [0.68, 0.15, 0.10, 0.07]  # completed, todo, in_progress, cancelled


def generate_tasks(count: int | None = None, seed: int = 2026) -> list[Task]:
    """Return a validated list of sample tasks ending around today."""
    rng = random.Random(seed)
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    today = now.date()

    pool: list[tuple[str, str]] = []
    for category, titles in TITLES.items():
        wanted = COUNTS.get(category, 0)
        chosen = rng.sample(titles, k=min(wanted, len(titles)))
        pool.extend((category, title) for title in chosen)
    rng.shuffle(pool)
    if count is not None:
        pool = pool[:count]

    tasks: list[Task] = []
    for number, (category, title) in enumerate(pool, start=1):
        status = rng.choices(
            ["completed", "todo", "in_progress", "cancelled"],
            weights=STATUS_WEIGHTS,
            k=1,
        )[0]
        if status == "completed":
            created_offset = rng.randint(4, 54)
        else:
            created_offset = rng.randint(1, 26)
        created_date = today - timedelta(days=created_offset)
        created_at = datetime(
            created_date.year,
            created_date.month,
            created_date.day,
            rng.randint(8, 20),
            rng.choice([0, 15, 30, 45]),
        )
        due_days = rng.randint(2, 14)
        due = created_date + timedelta(days=due_days)

        estimate = rng.choice(ESTIMATES)
        priority = rng.choices([1, 2, 3, 4, 5], weights=PRIORITY_WEIGHTS, k=1)[0]
        tags = normalise_tags(rng.sample(TAGS[category], k=rng.randint(1, 2)))
        description = (
            DESCRIPTIONS[category] if rng.random() < 0.55 else ""
        )

        completed_at = ""
        actual = 0
        if status == "completed":
            if rng.random() < 0.76:
                finish_offset = rng.randint(0, due_days)  # on time
            else:
                finish_offset = rng.randint(due_days + 1, due_days + 6)
            finished = created_at + timedelta(
                days=finish_offset, hours=rng.randint(1, 5)
            )
            if finished >= now - timedelta(hours=1):
                # Too recent to be finished; keep it active instead.
                status = "in_progress"
                completed_at = ""
            else:
                completed_at = finished.strftime("%Y-%m-%dT%H:%M:%S")
                actual = max(
                    5,
                    min(480, int(round(estimate * rng.gauss(1.06, 0.22)))),
                )
        elif status == "cancelled":
            actual = 0

        try:
            task = Task(
                id=f"TSK-{number:04d}",
                title=title,
                category=category,
                priority=priority,
                due_date=due.strftime("%Y-%m-%d"),
                estimated_minutes=estimate,
                status=status,
                description=description,
                created_at=created_at.strftime("%Y-%m-%dT%H:%M:%S"),
                completed_at=completed_at,
                actual_minutes=actual,
                tags=tags,
                notes="",
            )
        except ValidationError as exc:  # pragma: no cover - safety net
            LOGGER.warning("Seed skipped %s (%s)", title, exc)
            continue
        tasks.append(task)

    return _ensure_recent_streak(tasks, rng, now)


def _ensure_recent_streak(
    tasks: list[Task], rng: random.Random, now: datetime
) -> list[Task]:
    """Guarantee completions on the last three days when data allows.

    This makes the "current streak" metric and the weekly trend chart show
    real values on a fresh clone, without fabricating anything that violates
    the validation rules.
    """
    completed = [task for task in tasks if task.status == "completed"]
    if not completed:
        return tasks

    completed.sort(key=lambda task: task.completed_at, reverse=True)
    mutable = {task.id: task for task in tasks}
    used: set[str] = set()
    for day_offset in range(3):
        target_date = (now - timedelta(days=day_offset)).date()
        for candidate in completed:
            if candidate.id in used:
                continue
            created = datetime.strptime(candidate.created_at, "%Y-%m-%dT%H:%M:%S")
            if created.date() > target_date:
                continue
            when = datetime(
                target_date.year,
                target_date.month,
                target_date.day,
                rng.randint(10, 19),
                rng.choice([0, 20, 40]),
            )
            if when > now:
                when = now - timedelta(minutes=30)
            mutable[candidate.id] = replace(
                candidate, completed_at=when.strftime("%Y-%m-%dT%H:%M:%S")
            )
            used.add(candidate.id)
            break

    return [mutable[task.id] for task in tasks]


def write_sample_csv(tasks: list[Task], path: Path | str) -> Path:
    return export_csv(tasks, path)


def seed_manager(manager, count: int | None = None, seed: int = 2026) -> list[Task]:
    """Replace the manager's store with a fresh sample dataset."""
    tasks = generate_tasks(count=count, seed=seed)
    manager.replace_all(tasks)
    LOGGER.info("Seeded %d sample tasks", len(tasks))
    return tasks


def seed_file(tasks_path: Path | str, count: int | None = None) -> list[Task]:
    """Write sample tasks directly to a JSON file (used by the demo)."""
    from .storage import JsonStorage

    storage = JsonStorage(tasks_path, Path(tasks_path).parent / "backups")
    tasks = generate_tasks(count=count)
    storage.save([task.to_dict() for task in tasks], meta={"seeded": True})
    return tasks


def parse_today(value: str | None = None) -> date:
    if not value:
        return date.today()
    return datetime.strptime(value, "%Y-%m-%d").date()
