"""Report and chart generation tests."""

from __future__ import annotations

from datetime import date

import pytest

from productivity.analytics import analyse
from productivity.charts import CHART_SPECS, generate_all
from productivity.reports import summary_text, write_html, write_summary

TODAY = date(2026, 12, 3)


@pytest.fixture
def result(sample_tasks):
    return analyse(sample_tasks, today=TODAY, generated_at="2026-12-03 12:00")


def test_summary_text_contains_every_section(result):
    text = summary_text(result, "data/tasks.json")
    for heading in (
        "MOMENTUM PRODUCTIVITY REPORT",
        "OVERVIEW",
        "PRODUCTIVITY SCORE",
        "CATEGORY BREAKDOWN",
        "INSIGHTS",
        "NEXT ACTIONS",
    ):
        assert heading in text
    assert "Study" in text
    assert "TSK-0003" in text  # overdue high-priority task in next actions


def test_summary_text_handles_empty_dataset():
    empty = analyse([], today=TODAY)
    text = summary_text(empty)
    assert "No tasks recorded yet" in text


def test_write_summary_creates_file(result, tmp_path):
    target = write_summary(result, tmp_path / "summary.txt")
    assert target.exists()
    assert "MOMENTUM" in target.read_text(encoding="utf-8")


def test_write_html_creates_portable_dashboard(result, tmp_path):
    charts = generate_all(result, tmp_path / "figures")
    target = write_html(result, charts, tmp_path / "dashboard.html")
    document = target.read_text(encoding="utf-8")
    assert document.startswith("<!DOCTYPE html>")
    assert "Key metrics" in document
    assert "data:image/png;base64," in document
    assert "Completion rate" in document


def test_write_html_without_charts_still_works(result, tmp_path):
    target = write_html(result, [], tmp_path / "dashboard.html")
    assert "Key metrics" in target.read_text(encoding="utf-8")


def test_generate_all_writes_six_labelled_charts(result, tmp_path):
    written = generate_all(result, tmp_path / "figures")
    assert len(written) == 6
    assert {path.name for path in written} == {name for name, _ in CHART_SPECS}
    for path in written:
        assert path.exists()
        assert path.stat().st_size > 3000


def test_generate_all_handles_empty_dataset(tmp_path):
    empty = analyse([], today=TODAY)
    written = generate_all(empty, tmp_path / "figures")
    assert len(written) == 6
    for path in written:
        assert path.stat().st_size > 1000


def test_chart_files_have_png_signature(result, tmp_path):
    for path in generate_all(result, tmp_path / "figures"):
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
