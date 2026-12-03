"""Productivity analysis with pandas.

The whole analytics layer is a pure function of the task list: ``analyse``
returns an :class:`AnalyticsResult` containing metrics, tidy DataFrames for
each chart and plain-English insights. Nothing here touches the disk, which
makes the numbers easy to test.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import pandas as pd

from .models import CATEGORIES, STATUSES, STATUS_LABELS, Task

WEEKDAY_ORDER = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]
HOUR_RANGE = list(range(6, 23))


@dataclass
class AnalyticsResult:
    metrics: dict
    category: pd.DataFrame
    weekly: pd.DataFrame
    priority: pd.DataFrame
    heatmap: pd.DataFrame
    status: pd.Series
    scatter: pd.DataFrame
    tasks: pd.DataFrame
    insights: list[str] = field(default_factory=list)
    generated_at: str = ""

    @property
    def has_data(self) -> bool:
        return not self.tasks.empty

    @property
    def completed_count(self) -> int:
        return int(self.metrics.get("completed", 0))


def _empty_frames() -> dict:
    return {
        "category": pd.DataFrame(
            columns=[
                "category",
                "total",
                "completed",
                "open",
                "overdue",
                "focus_minutes",
                "completion_rate",
                "avg_priority",
            ]
        ),
        "weekly": pd.DataFrame(
            columns=["week", "completed", "created", "due", "rolling"]
        ),
        "priority": pd.DataFrame(
            columns=["priority", "total", "completed", "other", "completion_rate"]
        ),
        "heatmap": pd.DataFrame(0, index=WEEKDAY_ORDER, columns=HOUR_RANGE),
        "status": pd.Series(0, index=list(STATUSES), dtype="int64"),
        "scatter": pd.DataFrame(
            columns=["title", "category", "estimated_minutes", "actual_minutes"]
        ),
        "tasks": pd.DataFrame(),
    }


def _as_timestamp(value: date | datetime | None) -> pd.Timestamp:
    if value is None:
        return pd.Timestamp(date.today())
    return pd.Timestamp(value).normalize()


def analyse(
    tasks: list[Task],
    today: date | datetime | None = None,
    generated_at: str | None = None,
) -> AnalyticsResult:
    """Compute every metric and frame needed by the dashboard."""
    reference = _as_timestamp(today)
    reference_date = reference.date()
    frames = _empty_frames()
    generated = generated_at or datetime.now().strftime("%Y-%m-%d %H:%M")

    if not tasks:
        metrics = {
            "total": 0,
            "completed": 0,
            "open": 0,
            "cancelled": 0,
            "overdue": 0,
            "completion_rate": 0.0,
            "on_time_rate": 0.0,
            "on_time_count": 0,
            "avg_cycle_days": 0.0,
            "focus_hours": 0.0,
            "estimate_accuracy": 0.0,
            "productivity_score": 0.0,
            "current_streak": 0,
            "busiest_weekday": "-",
            "avg_priority": 0.0,
            "active_days_14": 0,
        }
        return AnalyticsResult(
            metrics=metrics,
            insights=[
                "No tasks recorded yet. Add a few tasks and the analysis will "
                "fill in automatically."
            ],
            generated_at=generated,
            **frames,
        )

    df = pd.DataFrame([task.to_dict() for task in tasks])
    df["priority"] = pd.to_numeric(df["priority"], errors="coerce").fillna(3).astype(int)
    for column in ("estimated_minutes", "actual_minutes"):
        df[column] = (
            pd.to_numeric(df[column], errors="coerce").fillna(0).astype(int)
        )
    df["created_dt"] = pd.to_datetime(df["created_at"], errors="coerce")
    df["due_dt"] = pd.to_datetime(df["due_date"], errors="coerce")
    df["completed_dt"] = pd.to_datetime(df["completed_at"], errors="coerce")
    df["is_completed"] = df["status"].eq("completed")
    df["is_open"] = df["status"].isin(["todo", "in_progress"])
    df["overdue"] = df["is_open"] & (df["due_dt"] < reference)
    df["cycle_days"] = (
        (df["completed_dt"] - df["created_dt"]).dt.total_seconds() / 86400
    )
    df["on_time"] = df["is_completed"] & (
        df["completed_dt"].dt.normalize() <= df["due_dt"]
    )
    df["created_week"] = df["created_dt"].dt.normalize() - pd.to_timedelta(
        df["created_dt"].dt.day_of_week, unit="D"
    )
    df["completed_week"] = df["completed_dt"].dt.normalize() - pd.to_timedelta(
        df["completed_dt"].dt.day_of_week, unit="D"
    )
    df["due_week"] = df["due_dt"].dt.normalize() - pd.to_timedelta(
        df["due_dt"].dt.day_of_week, unit="D"
    )

    total = int(len(df))
    completed = int(df["is_completed"].sum())
    open_count = int(df["is_open"].sum())
    cancelled = int(df["status"].eq("cancelled").sum())
    overdue = int(df["overdue"].sum())
    on_time_count = int(df["on_time"].sum())

    completion_rate = round(completed / total * 100, 1) if total else 0.0
    on_time_rate = round(on_time_count / completed * 100, 1) if completed else 0.0
    avg_cycle = df.loc[df["is_completed"], "cycle_days"].mean()
    avg_cycle = round(float(avg_cycle), 1) if pd.notna(avg_cycle) else 0.0

    completed_rows = df[df["is_completed"]].copy()
    accuracy_rows = completed_rows[
        (completed_rows["actual_minutes"] > 0)
        & (completed_rows["estimated_minutes"] > 0)
    ]
    if not accuracy_rows.empty:
        ratios = accuracy_rows["actual_minutes"] / accuracy_rows["estimated_minutes"]
        estimate_accuracy = round(float(ratios.mean() * 100), 1)
    else:
        estimate_accuracy = 0.0

    completion_days = sorted(
        {value.date() for value in completed_rows["completed_dt"].dropna()}
    )
    day_set = set(completion_days)
    cursor = reference_date
    if cursor not in day_set:
        cursor -= timedelta(days=1)
    streak = 0
    while cursor in day_set:
        streak += 1
        cursor -= timedelta(days=1)

    recent_window = reference_date - timedelta(days=13)
    active_days_14 = len([day for day in completion_days if day >= recent_window])
    consistency = min(100.0, active_days_14 / 10 * 100)
    accuracy_score = max(0.0, 100 - abs(estimate_accuracy - 100)) if estimate_accuracy else 0.0
    productivity_score = round(
        0.40 * completion_rate
        + 0.30 * on_time_rate
        + 0.20 * accuracy_score
        + 0.10 * consistency,
        1,
    )

    if not completed_rows.empty:
        weekday_counts = completed_rows["completed_dt"].dt.day_name().value_counts()
        busiest_weekday = str(weekday_counts.index[0])
        busiest_hour = int(completed_rows["completed_dt"].dt.hour.mode().iloc[0])
    else:
        busiest_weekday = "-"
        busiest_hour = 0

    metrics = {
        "total": total,
        "completed": completed,
        "open": open_count,
        "cancelled": cancelled,
        "overdue": overdue,
        "completion_rate": completion_rate,
        "on_time_rate": on_time_rate,
        "on_time_count": on_time_count,
        "avg_cycle_days": avg_cycle,
        "focus_hours": round(float(df["actual_minutes"].sum()) / 60, 1),
        "estimate_accuracy": estimate_accuracy,
        "productivity_score": productivity_score,
        "current_streak": streak,
        "busiest_weekday": busiest_weekday,
        "busiest_hour": busiest_hour,
        "avg_priority": round(float(df["priority"].mean()), 2),
        "active_days_14": active_days_14,
    }

    category = _category_frame(df)
    weekly = _weekly_frame(df, reference)
    priority = _priority_frame(df)
    heatmap = _heatmap_frame(df)
    status = (
        df["status"]
        .value_counts()
        .reindex(list(STATUSES), fill_value=0)
        .astype(int)
        .rename("count")
    )
    scatter = completed_rows[
        ["title", "category", "estimated_minutes", "actual_minutes", "priority"]
    ].copy()

    result = AnalyticsResult(
        metrics=metrics,
        category=category,
        weekly=weekly,
        priority=priority,
        heatmap=heatmap,
        status=status,
        scatter=scatter,
        tasks=df,
        generated_at=generated,
    )
    result.insights = _build_insights(result)
    return result


# ---------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------
def _category_frame(df: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        df.groupby("category")
        .agg(
            total=("id", "size"),
            completed=("is_completed", "sum"),
            open=("is_open", "sum"),
            overdue=("overdue", "sum"),
            focus_minutes=("actual_minutes", "sum"),
            avg_priority=("priority", "mean"),
        )
        .reset_index()
    )
    grouped["completion_rate"] = (
        grouped["completed"] / grouped["total"] * 100
    ).round(1)
    grouped["avg_priority"] = grouped["avg_priority"].round(2)
    grouped = grouped.sort_values(
        ["total", "completion_rate"], ascending=[False, False]
    ).reset_index(drop=True)
    return grouped


def _weekly_frame(df: pd.DataFrame, reference: pd.Timestamp) -> pd.DataFrame:
    created = df.groupby("created_week").size().rename("created")
    completed = df[df["is_completed"]].groupby("completed_week").size().rename("completed")
    due = df.groupby("due_week").size().rename("due")
    weekly = pd.concat([completed, created, due], axis=1, sort=True).fillna(0)
    weekly.index.name = "week"
    weekly = weekly.reset_index()
    weekly = weekly[weekly["week"].notna()].sort_values("week")

    if weekly.empty:
        return pd.DataFrame(columns=["week", "completed", "created", "due", "rolling"])

    start = weekly["week"].min()
    current_monday = reference - pd.Timedelta(days=reference.weekday())
    end = max(start, current_monday)
    all_weeks = pd.date_range(start=start, end=end, freq="7D")
    weekly = (
        weekly.set_index("week")
        .reindex(all_weeks, fill_value=0)
        .rename_axis("week")
        .reset_index()
    )
    weekly["completed"] = weekly["completed"].astype(int)
    weekly["created"] = weekly["created"].astype(int)
    weekly["due"] = weekly["due"].astype(int)
    weekly["rolling"] = weekly["completed"].rolling(3, min_periods=1).mean().round(2)
    return weekly


def _priority_frame(df: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        df.groupby("priority")
        .agg(total=("id", "size"), completed=("is_completed", "sum"))
        .reindex([1, 2, 3, 4, 5], fill_value=0)
    )
    grouped["completed"] = grouped["completed"].astype(int)
    grouped["other"] = grouped["total"] - grouped["completed"]
    grouped["completion_rate"] = (
        grouped["completed"] / grouped["total"].replace(0, pd.NA) * 100
    ).round(1).fillna(0.0)
    grouped.index.name = "priority"
    return grouped.reset_index()


def _heatmap_frame(df: pd.DataFrame) -> pd.DataFrame:
    completed = df[df["is_completed"] & df["completed_dt"].notna()].copy()
    if completed.empty:
        return pd.DataFrame(0, index=WEEKDAY_ORDER, columns=HOUR_RANGE)
    completed["weekday"] = completed["completed_dt"].dt.day_name()
    completed["hour"] = completed["completed_dt"].dt.hour
    matrix = completed.pivot_table(
        index="weekday",
        columns="hour",
        values="id",
        aggfunc="count",
        fill_value=0,
    )
    matrix = matrix.reindex(index=WEEKDAY_ORDER, columns=HOUR_RANGE, fill_value=0)
    matrix.index.name = "weekday"
    matrix.columns.name = "hour"
    return matrix.astype(int)


# ---------------------------------------------------------------------------
# Narrative insights
# ---------------------------------------------------------------------------
def _build_insights(result: AnalyticsResult) -> list[str]:
    metrics = result.metrics
    insights: list[str] = []

    rate = metrics["completion_rate"]
    verdict = (
        "excellent" if rate >= 80 else "healthy" if rate >= 60 else "needs attention"
    )
    insights.append(
        f"Completion rate is {rate:.1f}% "
        f"({metrics['completed']} of {metrics['total']} tasks) - {verdict}."
    )

    category = result.category
    eligible = category[category["total"] >= 3]
    if len(eligible) >= 2:
        best = eligible.sort_values("completion_rate", ascending=False).iloc[0]
        worst = eligible.sort_values("completion_rate").iloc[0]
        insights.append(
            f"{best['category']} is your strongest area at "
            f"{best['completion_rate']:.0f}% completion, while "
            f"{worst['category']} lags at {worst['completion_rate']:.0f}% "
            f"({int(worst['open'])} task(s) still open)."
        )

    if metrics["completed"]:
        insights.append(
            f"{metrics['on_time_count']} of {metrics['completed']} completed tasks "
            f"met their deadline ({metrics['on_time_rate']:.1f}% on time), with an "
            f"average turnaround of {metrics['avg_cycle_days']:.1f} days."
        )

    if metrics["overdue"]:
        overdue_tasks = result.tasks[result.tasks["overdue"]].sort_values(
            ["priority", "due_dt"], ascending=[False, True]
        )
        top = overdue_tasks.iloc[0]
        insights.append(
            f"{metrics['overdue']} task(s) are overdue. The most urgent is "
            f"'{top['title']}' (priority {int(top['priority'])}, due {top['due_date']})."
        )
    else:
        insights.append("Nothing is overdue - every open task is still within its deadline.")

    if metrics["estimate_accuracy"]:
        delta = metrics["estimate_accuracy"] - 100
        direction = "above" if delta > 0 else "below"
        insights.append(
            f"Actual effort averaged {abs(delta):.0f}% {direction} estimates "
            f"({metrics['estimate_accuracy']:.0f}% of planned minutes used)."
        )

    if metrics["busiest_weekday"] != "-":
        insights.append(
            f"You complete the most tasks on {metrics['busiest_weekday']}s around "
            f"{metrics['busiest_hour']:02d}:00. Protect that window for deep work."
        )

    high_priority_open = result.tasks[
        result.tasks["is_open"] & (result.tasks["priority"] >= 4)
    ]
    if not high_priority_open.empty:
        insights.append(
            f"{len(high_priority_open)} high-priority task(s) are still open - "
            "clear these before starting anything new."
        )

    if metrics["current_streak"] >= 2:
        insights.append(
            f"You are on a {metrics['current_streak']}-day completion streak. "
            "Keep it alive with one small task today."
        )
    return insights


def minutes_to_hours(minutes: float) -> float:
    return round(float(minutes) / 60, 1)


def safe_mean(values: list[float]) -> float:
    clean = [value for value in values if value is not None and not math.isnan(value)]
    return round(sum(clean) / len(clean), 1) if clean else 0.0
