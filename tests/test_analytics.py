"""Analytics tests with hand-checked expected values."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from productivity.analytics import analyse

TODAY = date(2026, 12, 3)
GENERATED = "2026-12-03 12:00"


@pytest.fixture
def result(sample_tasks):
    return analyse(sample_tasks, today=TODAY, generated_at=GENERATED)


def test_empty_dataset_is_handled():
    empty = analyse([], today=TODAY)
    assert empty.metrics["total"] == 0
    assert empty.metrics["completion_rate"] == 0
    assert empty.weekly.empty
    assert empty.status.sum() == 0
    assert len(empty.insights) == 1
    assert empty.has_data is False


def test_overall_metrics(result):
    metrics = result.metrics
    assert metrics["total"] == 8
    assert metrics["completed"] == 4
    assert metrics["open"] == 3
    assert metrics["cancelled"] == 1
    assert metrics["overdue"] == 1
    assert metrics["completion_rate"] == 50.0
    assert metrics["on_time_rate"] == 75.0
    assert metrics["on_time_count"] == 3
    assert metrics["avg_cycle_days"] == pytest.approx(5.25, abs=0.1)
    assert metrics["focus_hours"] == pytest.approx(2.75, abs=0.1)
    assert metrics["estimate_accuracy"] == pytest.approx(100.0, abs=0.1)
    assert 0 <= metrics["productivity_score"] <= 100


def test_streak_counts_today_and_yesterday(result):
    assert result.metrics["current_streak"] == 2


def test_busiest_weekday_is_computed(result):
    assert result.metrics["busiest_weekday"] in {
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    }


def test_category_frame_values(result):
    study = result.category.set_index("category").loc["Study"]
    assert study["total"] == 3
    assert study["completed"] == 2
    assert study["open"] == 1
    assert study["completion_rate"] == pytest.approx(66.7, abs=0.1)


def test_priority_frame_covers_all_levels(result):
    assert list(result.priority["priority"]) == [1, 2, 3, 4, 5]
    critical = result.priority.set_index("priority").loc[5]
    assert critical["total"] == 1
    assert critical["completed"] == 0
    assert critical["completion_rate"] == 0.0


def test_weekly_frame_stops_at_current_week(result):
    weeks = pd.to_datetime(result.weekly["week"])
    assert weeks.max() == pd.Timestamp("2026-11-30")
    assert result.weekly["completed"].sum() == 4
    assert "rolling" in result.weekly.columns


def test_heatmap_counts_all_completions(result):
    assert int(result.heatmap.to_numpy().sum()) == 4
    assert list(result.heatmap.index) == [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]


def test_status_distribution(result):
    assert result.status["completed"] == 4
    assert result.status["cancelled"] == 1
    assert int(result.status.sum()) == 8


def test_scatter_contains_only_completed_tasks(result):
    assert len(result.scatter) == 4
    assert set(result.scatter["title"]) == {
        "Finish statistics assignment",
        "Review pull request",
        "Finish pandas chapter",
        "Practice SQL joins",
    }


def test_insights_report_key_findings(result):
    text = " ".join(result.insights)
    assert "Completion rate is 50.0%" in text
    assert "overdue" in text.lower()
    assert "75.0% on time" in text


def test_insights_flag_overdue_priority(result):
    assert any("Solve graph theory problems" in item for item in result.insights)


def test_generated_timestamp_is_preserved(result):
    assert result.generated_at == GENERATED


def test_analytics_does_not_mutate_tasks(sample_tasks):
    before = [task.to_dict() for task in sample_tasks]
    analyse(sample_tasks, today=TODAY)
    assert [task.to_dict() for task in sample_tasks] == before
