"""Storage tests: atomic writes, backups, corruption recovery and CSV."""

from __future__ import annotations

import json

import pytest

from productivity.errors import StorageError
from productivity.storage import JsonStorage, export_csv, read_csv


def test_missing_file_loads_as_empty(storage):
    assert storage.load() == []
    assert storage.exists() is False


def test_save_and_load_round_trip(storage, task_factory):
    task = task_factory()
    storage.save([task.to_dict()])
    assert storage.exists()
    loaded = storage.load()
    assert len(loaded) == 1
    assert loaded[0]["title"] == task.title


def test_saved_file_has_schema_envelope(storage, task_factory):
    storage.save([task_factory().to_dict()])
    payload = json.loads(storage.tasks_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert payload["meta"]["task_count"] == 1
    assert isinstance(payload["tasks"], list)


def test_save_is_atomic_and_leaves_no_temp_file(storage, task_factory):
    storage.save([task_factory().to_dict()])
    leftovers = list(storage.tasks_path.parent.glob("*.tmp"))
    assert leftovers == []


def test_backup_is_created_before_overwrite(storage, task_factory):
    storage.save([task_factory().to_dict()])
    assert storage.backup_files() == []
    storage.save([task_factory(title="Second version").to_dict()])
    backups = storage.backup_files()
    assert len(backups) == 1
    old = json.loads(backups[0].read_text(encoding="utf-8"))
    assert old["tasks"][0]["title"] == "Write capstone report"


def test_backups_are_pruned_to_the_limit(tmp_path, task_factory):
    storage = JsonStorage(
        tmp_path / "tasks.json", tmp_path / "backups", max_backups=2
    )
    for index in range(6):
        storage.save([task_factory(title=f"Task number {index}").to_dict()])
    assert len(storage.backup_files()) == 2


def test_manual_backup_returns_none_when_no_store(storage):
    assert storage.create_backup() is None


def test_corrupted_json_recovers_latest_backup(storage, task_factory):
    storage.save([task_factory(title="Good copy").to_dict()])
    storage.save([task_factory(title="Current copy").to_dict()])
    storage.tasks_path.write_text("{ this is not json", encoding="utf-8")

    recovered = storage.load()
    assert recovered[0]["title"] == "Good copy"
    assert "Recovered" in storage.last_warning
    assert list(storage.backup_dir.glob("corrupt-*.json"))


def test_corrupted_json_without_backup_starts_fresh(storage):
    storage.tasks_path.parent.mkdir(parents=True, exist_ok=True)
    storage.tasks_path.write_text("not json at all", encoding="utf-8")
    assert storage.load() == []
    assert "no usable backup" in storage.last_warning


def test_wrong_payload_shape_is_treated_as_corruption(storage):
    storage.tasks_path.parent.mkdir(parents=True, exist_ok=True)
    storage.tasks_path.write_text(json.dumps({"tasks": "nope"}), encoding="utf-8")
    assert storage.load() == []
    assert storage.last_warning


def test_save_failure_raises_storage_error(tmp_path, task_factory):
    blocker = tmp_path / "blocker"
    blocker.write_text("I am a file, not a directory", encoding="utf-8")
    storage = JsonStorage(blocker / "tasks.json", blocker / "backups")
    with pytest.raises(StorageError):
        storage.save([task_factory().to_dict()])


def test_read_backup_rejects_invalid_file(tmp_path):
    storage = JsonStorage(tmp_path / "tasks.json", tmp_path / "backups")
    bad = tmp_path / "backups" / "tasks-bad.json"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_text("{broken", encoding="utf-8")
    with pytest.raises(StorageError):
        storage.read_backup(bad)


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------
def test_csv_export_and_read_round_trip(tmp_path, task_factory):
    tasks = [
        task_factory(id="TSK-0001", tags=["study", "exam"]),
        task_factory(id="TSK-0002", title="Second task", category="Work"),
    ]
    target = export_csv(tasks, tmp_path / "tasks.csv")
    rows, errors = read_csv(target)
    assert errors == []
    assert len(rows) == 2
    assert rows[0]["title"] == "Write capstone report"
    assert rows[0]["tags"] == "study; exam"
    assert rows[1]["priority"] == 3


def test_csv_missing_required_column_is_rejected(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("id,title\nTSK-0001,No category\n", encoding="utf-8")
    with pytest.raises(StorageError, match="missing required"):
        read_csv(path)


def test_csv_invalid_number_is_collected_not_fatal(tmp_path):
    path = tmp_path / "mixed.csv"
    path.write_text(
        "title,category,priority,due_date\n"
        "Good task,Study,3,2026-12-10\n"
        "Bad task,Work,high,2026-12-10\n",
        encoding="utf-8",
    )
    rows, errors = read_csv(path)
    assert len(rows) == 1
    assert len(errors) == 1
    assert "row 3" in errors[0]


def test_csv_missing_file_raises(tmp_path):
    with pytest.raises(StorageError, match="not found"):
        read_csv(tmp_path / "nope.csv")
