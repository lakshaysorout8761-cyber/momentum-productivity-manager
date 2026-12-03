"""End-to-end application flow tests using scripted console input."""

from __future__ import annotations

import io
import json

from main import command_report, command_seed
from productivity.app import App
from productivity.models import due_in
from productivity.ui import Console


def make_console(script: str) -> tuple[Console, io.StringIO]:
    output = io.StringIO()
    return (
        Console(stream=output, input_stream=io.StringIO(script), color=False),
        output,
    )


def test_exit_option_returns_zero(paths, manager):
    console, output = make_console("0\n")
    assert App(paths, console, manager).run() == 0
    assert "MAIN MENU" in output.getvalue()
    assert "Progress saved" in output.getvalue()


def test_eof_exits_gracefully(paths, manager):
    console, _ = make_console("")
    assert App(paths, console, manager).run() == 0


def test_add_task_flow_persists_paths_task(paths, manager):
    script = (
        "1\n"                       # menu: add
        "Sign up for workshop\n"    # title
        "1\n"                       # category: Study
        "2\n"                       # priority: Low
        "2027-01-15\n"              # due date
        "45\n"                      # estimate
        "study, workshop\n"         # tags
        "Bring a notebook\n"        # description
        "\n"                        # pause
        "0\n"                       # exit
    )
    console, output = make_console(script)
    assert App(paths, console, manager).run() == 0

    assert len(manager.tasks) == 1
    task = manager.tasks[0]
    assert task.title == "Sign up for workshop"
    assert task.category == "Study"
    assert task.priority == 2
    assert task.due_date == "2027-01-15"
    assert task.estimated_minutes == 45
    assert task.tags == ["study", "workshop"]
    assert "Created TSK-0001" in output.getvalue()


def test_complete_task_flow(paths, manager):
    task = manager.add_task(
        title="Submit lab record",
        category="Study",
        priority=3,
        due_date=due_in(5),
        estimated_minutes=30,
    )
    script = f"4\n{task.id}\n\n\n0\n"
    console, output = make_console(script)
    assert App(paths, console, manager).run() == 0
    assert manager.get_task(task.id).status == "completed"
    assert "Completed TSK-0001" in output.getvalue()


def test_export_flow_writes_csv(paths, manager):
    manager.add_task(
        title="Export me",
        category="Work",
        priority=2,
        due_date=due_in(3),
        estimated_minutes=20,
    )
    script = "9\n1\n\n\n0\n0\n"
    console, _ = make_console(script)
    assert App(paths, console, manager).run() == 0
    exports = list(paths.export_dir.glob("*.csv"))
    assert len(exports) == 1
    assert "Export me" in exports[0].read_text(encoding="utf-8-sig")


def test_seed_and_report_commands(paths):
    console, _ = make_console("")
    assert command_seed(paths, console, count=20, force=True) == 0
    payload = json.loads(paths.tasks_file.read_text(encoding="utf-8"))
    assert len(payload["tasks"]) == 20
    assert paths.sample_csv.exists()

    assert command_report(paths, console) == 0
    assert paths.summary_file.exists()
    assert paths.dashboard_file.exists()
    assert len(list(paths.figures_dir.glob("*.png"))) == 6


def test_seed_can_be_cancelled(paths):
    console, _ = make_console("")
    command_seed(paths, console, count=20, force=True)
    before = json.loads(paths.tasks_file.read_text(encoding="utf-8"))["tasks"]

    console, output = make_console("n\n")
    assert command_seed(paths, console, count=20, force=False) == 1
    after = json.loads(paths.tasks_file.read_text(encoding="utf-8"))["tasks"]
    assert before == after
    assert "Seed cancelled" in output.getvalue()
