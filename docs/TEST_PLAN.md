# Test Plan and Results

**Project:** Momentum - personal productivity manager
**Suite:** `pytest` 9.2.0, Python 3.11
**Command:** `python -m pytest -v`
**Result:** **156 passed**, 0 failed, 0 skipped, ~17.6 s
**Captured output:** [`traces/10_test_run.txt`](traces/10_test_run.txt)

---

## 1. How to run

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python -m pytest -v
```

Useful variants:

```bash
python -m pytest -q                     # one line per test file
python -m pytest tests/test_models.py   # a single layer
python -m pytest -k "boundary or overdue"
```

The suite needs no network, no display and no pre-existing data. Every test
receives a temporary data directory from the `paths` fixture, so the committed
store in `data/tasks.json` is never modified.

---

## 2. Test environment and design

| Concern | Approach |
|---|---|
| Isolation | `tmp_path` per test; `AppPaths.create(root=tmp_path, data_dir=...)` |
| Determinism | `TaskManager(storage, clock=lambda: FIXED_NOW)`, fixed date 2026-12-03 |
| Factory | `task_factory` builds a valid task; tests override only the field under test |
| Sample set | `sample_tasks` - 8 tasks with hand-checked expected metrics |
| Console | `Console(stream=StringIO, input_stream=StringIO(script))` |
| Charts | Matplotlib `Agg` backend, files written to `tmp_path` |
| Ordering | No shared mutable state; any order or subset works |

The fixtures live in [`tests/conftest.py`](../tests/conftest.py).

---

## 3. Coverage summary

| Test file | Tests | Layer under test |
|---|---:|---|
| `tests/test_models.py` | 57 | Validation, boundaries, scoring, status machine, serialisation |
| `tests/test_manager.py` | 35 | CRUD, IDs, search, sort, CSV import, failed-save safety |
| `tests/test_ui.py` | 19 | Table formatting, prompts, retries, cancellation, EOF |
| `tests/test_storage.py` | 16 | Atomic writes, backups, corruption, CSV round-trip |
| `tests/test_analytics.py` | 14 | pandas metrics, frames, insights, immutability |
| `tests/test_reports.py` | 8 | Summary text, HTML dashboard, chart files |
| `tests/test_app.py` | 7 | Scripted end-to-end menu sessions, seed, report |
| **Total** | **156** | |

Requirement coverage:

| Required category | Covered by | Representative tests |
|---|---|---|
| Valid inputs / normal flow | all files | `test_add_task_flow_persists_paths_task`, `test_csv_export_and_read_round_trip` |
| Invalid inputs | models, manager, ui, storage | `test_unknown_category_is_rejected`, `test_bad_due_date_format_is_rejected` |
| Boundary values | models, analytics | `test_title_boundaries_are_accepted`, `test_priority_boundaries_are_accepted` |
| Exception handling | storage, manager, ui, app | `test_save_failure_raises_storage_error`, `test_closed_input_raises_exit_requested` |
| Robustness / recovery | storage, manager | `test_corrupted_json_recovers_latest_backup`, `test_failed_save_does_not_change_memory` |

---

## 4. Detailed test catalogue

### 4.1 `tests/test_models.py` - domain rules (57 tests)

| Group | Tests | What is asserted |
|---|---|---|
| Valid input | `test_valid_task_normalises_text` | Whitespace collapsed; tags trimmed, de-duplicated, case-insensitive |
| Boundaries | `test_title_boundaries_are_accepted` (3, 120) | Both ends of the title range accepted |
| Boundaries | `test_priority_boundaries_are_accepted` (1, 5) | Both ends of the priority range accepted |
| Boundaries | `test_estimate_boundaries_are_accepted` (5, 480) | Both ends of the estimate range accepted |
| Boundaries | `test_due_date_may_equal_creation_date` | Same-day due date is legal |
| Boundaries | `test_five_tags_are_accepted` | Exactly five tags accepted |
| Invalid | `test_short_titles_are_rejected` (0, 1, 2) | Error names the `title` field |
| Invalid | `test_long_title_is_rejected` (121) | Message mentions "at most 120" |
| Invalid | `test_long_description_is_rejected` (501) | Message mentions "at most 500" |
| Invalid | `test_unknown_category_is_rejected` | Error names the `category` field |
| Invalid | `test_out_of_range_priorities_are_rejected` (0, 6, -1) | Message states the 1-5 range |
| Invalid | `test_non_numeric_priority_is_rejected` | "whole number" message |
| Invalid | `test_unknown_status_is_rejected` | "not one of" message |
| Invalid | `test_due_before_creation_is_rejected` | Due date cannot precede creation |
| Invalid | `test_bad_due_date_format_is_rejected` (2026-02-30) | "not a valid date" message |
| Invalid | `test_completed_task_needs_completion_time` | `completed_at` is mandatory |
| Invalid | `test_completion_before_creation_is_rejected` | Completion cannot precede creation |
| Invalid | `test_open_task_cannot_have_completion_time` | Open tasks carry no completion time |
| Invalid | `test_estimate_outside_range_is_rejected` (4, 481) | 5-480 range enforced |
| Invalid | `test_actual_minutes_outside_range_is_rejected` (481) | 0-480 range enforced |
| Invalid | `test_actual_minutes_on_open_task_is_rejected` | Actual effort only on completed tasks |
| Invalid | `test_six_tags_are_rejected` | "at most 5 tags" message |
| Invalid | `test_one_character_tag_is_rejected` | Each tag is 2-20 characters |
| Invalid | `test_bad_id_is_rejected` | ID must match `TSK-0001` |
| Tags | `test_normalise_tags_accepts_semicolons` | `home; errand` parses to two tags |
| Tags | `test_normalise_tags_rejects_wrong_type` | Non-list input raises `ValidationError` |
| Serialisation | `test_from_dict_ignores_unknown_keys` | Forward-compatible loading |
| Serialisation | `test_from_dict_missing_field_is_rejected` | Incomplete payload rejected |
| Serialisation | `test_round_trip_preserves_every_field` | `to_dict` -> `from_dict` is lossless |
| Scoring | `test_focus_score_prefers_urgent_important_short_work` | Ranking behaves as designed |
| Scoring | `test_completed_tasks_have_zero_focus_score` | Closed work is not ranked |
| Scoring | `test_urgency_factor_boundaries` (6 cases) | -1, 0, 2, 3, 7, 8 days map to 1.0/0.8/0.5/0.2 |
| Scoring | `test_effort_factor_boundaries` (5 cases) | 15/30/60/120/180 min map to 1.0/1.0/0.8/0.6/0.4 |
| Derived | `test_overdue_and_cycle_time` | -5 days, late, 10.0-day cycle time |
| Search | `test_search_matches_tags_and_notes` | Case-insensitive across three fields |
| Status | `test_allowed_transition_sets_completion_fields` | Sets `completed_at` and actual minutes |
| Status | `test_default_actual_minutes_uses_estimate` | Falls back to the estimate |
| Status | `test_illegal_transition_is_rejected` | `completed -> cancelled` raises |
| Status | `test_cancelled_task_can_return_to_backlog` | `cancelled -> todo` allowed |
| Status | `test_reopening_clears_completion_data` | Completion fields reset |

### 4.2 `tests/test_manager.py` - application behaviour (35 tests)

| Group | Tests | What is asserted |
|---|---|---|
| Create | `test_add_task_assigns_sequential_ids` | `TSK-0001`, `TSK-0002` |
| Create | `test_added_task_is_persisted` | Reloading the manager sees the task |
| Create | `test_duplicate_active_title_is_rejected` | Case/whitespace-insensitive duplicate check |
| Create | `test_same_title_allowed_after_completion` | Completed titles free the name |
| Create | `test_invalid_category_is_rejected` | Propagates `ValidationError` |
| Create | `test_invalid_due_date_is_rejected` | Impossible calendar date rejected |
| Create | `test_tags_are_normalised` | Duplicates removed |
| Update | `test_update_changes_fields_and_persists` | Changes survive a reload |
| Update | `test_update_rejects_unknown_field` | Whitelist message |
| Update | `test_update_rejects_duplicate_title` | Duplicate check on rename |
| Update | `test_update_cannot_bypass_status_machine` | Must use `change_status` |
| Lookup | `test_resolve_accepts_unique_prefix` | `TSK-00`, lowercase accepted |
| Lookup | `test_resolve_rejects_unknown_id` | `TaskNotFoundError` |
| Lookup | `test_resolve_rejects_ambiguous_prefix` | Ambiguity is not guessed |
| Lookup | `test_get_task_is_case_insensitive` | Direct lookup tolerates case |
| Delete | `test_delete_removes_task` | Memory and store both updated |
| Status | `test_complete_sets_completion_fields` | Clock-driven timestamp and actual minutes |
| Status | `test_complete_uses_estimate_when_actual_is_omitted` | 75-minute estimate applied |
| Status | `test_illegal_transition_raises` | Enforced through the manager |
| Status | `test_reopen_clears_completion` | Reopen resets completion data |
| Counts | `test_counts_reflect_statuses` | 8 total / 4 done / 3 open / 1 cancelled / 1 overdue |
| Search | `test_search_by_text_and_filters` | Text, category and status filters |
| Search | `test_search_priority_and_due_filters` | Priority 5 and due-window filters |
| Search | `test_search_excludes_cancelled_by_default_filter` | Cancelled work hidden by default |
| Search | `test_search_by_tag` | Tag filter |
| Sort | `test_sort_by_priority_puts_critical_first` | Descending priority |
| Sort | `test_sort_by_title_and_created` | Ascending title, newest created |
| Sort | `test_unknown_sort_key_is_rejected` | "unknown sort key" message |
| Focus | `test_focus_now_excludes_closed_tasks` | Only open work, overdue first |
| Safety | `test_failed_save_does_not_change_memory` | Simulated disk-full leaves memory intact |
| CSV | `test_import_csv_assigns_ids_and_skips_bad_rows` | 2 imported, 1 skipped, IDs allocated |
| CSV | `test_import_missing_file_raises` | `StorageError` |
| CSV | `test_export_csv_creates_file` | Header + 8 rows written |
| Data | `test_replace_all_overwrites_store` | Bulk replace is persisted |
| Clock | `test_due_default_uses_injected_clock` | `due_default(7)` uses the fixed clock |

### 4.3 `tests/test_storage.py` - persistence (16 tests)

| Test | What is asserted |
|---|---|
| `test_missing_file_loads_as_empty` | First run returns `[]`, `exists()` is False |
| `test_save_and_load_round_trip` | Data survives a write/read cycle |
| `test_saved_file_has_schema_envelope` | `schema_version`, `meta.task_count`, `tasks` list |
| `test_save_is_atomic_and_leaves_no_temp_file` | No `.tmp` residue after a save |
| `test_backup_is_created_before_overwrite` | Backup holds the *previous* content |
| `test_backups_are_pruned_to_the_limit` | Six saves with limit 2 leave exactly 2 |
| `test_manual_backup_returns_none_when_no_store` | Safe when there is nothing to copy |
| `test_corrupted_json_recovers_latest_backup` | Restores newest good backup, preserves corrupt file |
| `test_corrupted_json_without_backup_starts_fresh` | Clean start, warning recorded |
| `test_wrong_payload_shape_is_treated_as_corruption` | `tasks: "nope"` is rejected |
| `test_save_failure_raises_storage_error` | Path blocked by a file raises `StorageError` |
| `test_read_backup_rejects_invalid_file` | Broken backup raises `StorageError` |
| `test_csv_export_and_read_round_trip` | Tags rejoin as `study; exam`, numbers stay numbers |
| `test_csv_missing_required_column_is_rejected` | Header validation |
| `test_csv_invalid_number_is_collected_not_fatal` | Good rows import, bad row reported |
| `test_csv_missing_file_raises` | "not found" `StorageError` |

### 4.4 `tests/test_analytics.py` - pandas analysis (14 tests)

Expected values were computed by hand from the 8-task fixture, not copied from
the program output.

| Test | Expected result |
|---|---|
| `test_empty_dataset_is_handled` | Zeros, empty frames, one message, `has_data` False |
| `test_overall_metrics` | 8 total, 4 done, 3 open, 1 cancelled, 1 overdue, 50.0% completion, 75.0% on-time, 5.25-day cycle, 2.75 focus hours, 100% accuracy |
| `test_streak_counts_today_and_yesterday` | Streak = 2 |
| `test_busiest_weekday_is_computed` | A valid weekday name |
| `test_category_frame_values` | Study: 3 total, 2 done, 1 open, 66.7% |
| `test_priority_frame_covers_all_levels` | All five priorities present; P5 has 1 task, 0 completed |
| `test_weekly_frame_stops_at_current_week` | Last week 2026-11-30; 4 completions; rolling column exists |
| `test_heatmap_counts_all_completions` | Sum = 4; Monday-to-Sunday index |
| `test_status_distribution` | 4 completed, 1 cancelled, total 8 |
| `test_scatter_contains_only_completed_tasks` | Exactly the four completed titles |
| `test_insights_report_key_findings` | Completion, overdue and on-time sentences present |
| `test_insights_flag_overdue_priority` | Names "Solve graph theory problems" |
| `test_generated_timestamp_is_preserved` | Timestamp echoed unchanged |
| `test_analytics_does_not_mutate_tasks` | Input `Task` objects unchanged |

### 4.5 `tests/test_reports.py` - output artefacts (8 tests)

| Test | What is asserted |
|---|---|
| `test_summary_text_contains_every_section` | All six headings, a category, an overdue ID |
| `test_summary_text_handles_empty_dataset` | Friendly "No tasks recorded yet" message |
| `test_write_summary_creates_file` | File exists and contains the title |
| `test_write_html_creates_portable_dashboard` | Starts with `<!DOCTYPE html>`, embeds `data:image/png;base64,` |
| `test_write_html_without_charts_still_works` | Dashboard degrades gracefully |
| `test_generate_all_writes_six_labelled_charts` | Six named files, each > 3 KB |
| `test_generate_all_handles_empty_dataset` | Six charts still render |
| `test_chart_files_have_png_signature` | Correct 8-byte PNG header |

### 4.6 `tests/test_ui.py` - console layer (19 tests)

| Test | What is asserted |
|---|---|
| `test_empty_table_message` | "No tasks to show" |
| `test_table_contains_ids_and_untruncated_due` | Due column shows `2026-11-28 (-5d)` with no clipping |
| `test_long_titles_are_clipped` | Ellipsis used, row width stays bounded |
| `test_detail_view_shows_every_key_field` | ID, title, category, tag and description |
| `test_focus_list_is_ranked` | Higher-focus task printed first |
| `test_clip_keeps_short_text` | No ellipsis under the limit |
| `test_colour_codes_can_be_enabled` | ANSI escape when colour is on |
| `test_ask_int_retries_until_valid` | Rejects text and out-of-range, then accepts 7 |
| `test_ask_int_uses_default_on_blank` | Blank returns the default |
| `test_required_field_reprompts` | Empty answer re-asks |
| `test_ask_date_accepts_iso_and_relative` | `today`, `tomorrow`, `+3`, ISO all work |
| `test_ask_date_rejects_bad_date_then_accepts` | `2026-02-30` re-prompts |
| `test_ask_date_enforces_minimum` | Earlier date rejected |
| `test_choose_maps_number_to_option` | Out-of-range then valid choice |
| `test_confirm_defaults_to_no_on_blank` | Safe default |
| `test_confirm_rejects_unknown_answer` | "answer y or n" then accepts `y` |
| `test_cancel_is_detected` | Typing `cancel` raises `ActionCancelled` |
| `test_closed_input_raises_exit_requested` | EOF raises `ExitRequested` |
| `test_ask_tags_splits_and_trims` | Commas split, blanks dropped |

### 4.7 `tests/test_app.py` - end-to-end (7 tests)

| Test | What is asserted |
|---|---|
| `test_exit_option_returns_zero` | Menu renders, exit path saves and returns 0 |
| `test_eof_exits_gracefully` | Closed input is not a crash |
| `test_add_task_flow_persists_paths_task` | Scripted 9-step add flow creates the exact task |
| `test_complete_task_flow` | Scripted complete flow sets status and prints confirmation |
| `test_export_flow_writes_csv` | Menu 9 -> 1 writes a CSV containing the task |
| `test_seed_and_report_commands` | 20 tasks seeded, sample CSV written, 6 charts + summary + dashboard produced |
| `test_seed_can_be_cancelled` | Answering `n` leaves the store untouched and returns 1 |

---

## 5. Exception-handling matrix

| Failure injected | Test | Expected behaviour | Actual |
|---|---|---|---|
| Invalid title length | `test_short_titles_are_rejected` | `ValidationError`, field = title | Pass |
| Impossible date | `test_bad_due_date_format_is_rejected` | `ValidationError` | Pass |
| Illegal status change | `test_illegal_transition_is_rejected` | `InvalidTransitionError` | Pass |
| Unknown task ID | `test_resolve_rejects_unknown_id` | `TaskNotFoundError` | Pass |
| Ambiguous ID prefix | `test_resolve_rejects_ambiguous_prefix` | `ValidationError`, no guess | Pass |
| Duplicate active title | `test_duplicate_active_title_is_rejected` | `DuplicateTaskError` | Pass |
| Disk write failure | `test_save_failure_raises_storage_error` | `StorageError`, no traceback | Pass |
| Disk failure mid-CRUD | `test_failed_save_does_not_change_memory` | Memory unchanged | Pass |
| Corrupted JSON | `test_corrupted_json_recovers_latest_backup` | Backup restored, warning set | Pass |
| Corrupted JSON, no backup | `test_corrupted_json_without_backup_starts_fresh` | Empty start, warning set | Pass |
| CSV with bad rows | `test_csv_invalid_number_is_collected_not_fatal` | Valid rows imported, errors listed | Pass |
| CSV missing header | `test_csv_missing_required_column_is_rejected` | `StorageError` | Pass |
| Closed stdin | `test_closed_input_raises_exit_requested` | `ExitRequested`, clean exit | Pass |
| User cancellation | `test_cancel_is_detected` | `ActionCancelled`, no change | Pass |

---

## 6. Results

```
$ python -m pytest -v
...
tests/test_ui.py::test_ask_tags_splits_and_trims PASSED                  [100%]

============================ 156 passed in 17.63s =============================
```

| Measure | Value |
|---|---|
| Tests collected | 156 |
| Passed | 156 |
| Failed | 0 |
| Skipped | 0 |
| Warnings | 0 |
| Duration | ~17.6 s |

Raw output: [`traces/10_test_run.txt`](traces/10_test_run.txt)
Screenshot: [`screenshots/10_test_run.png`](screenshots/10_test_run.png)

---

## 7. Known gaps

Honest limits of the current suite:

- **No browser or GUI tests** - the application is console-only by design.
- **No performance tests** - the largest fixture is 78 tasks; whole-file saves
  are fine at that size but untested at scale.
- **No timezone tests** - dates are local and naive, which is documented as a
  limitation rather than hidden.
- **Chart tests check existence and file signature**, not pixel content;
  verifying rendered pixels would be brittle for little gain.
- **The seed generator is deterministic**, so there is no randomised
  property-based testing of the analytics.

These are deliberate scope choices for a 100-mark capstone, and each is listed
in the README's future-work section.
