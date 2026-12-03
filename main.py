#!/usr/bin/env python3
"""Momentum - personal productivity manager.

Usage
-----
    python main.py                 interactive menu application
    python main.py demo            scripted walkthrough, writes docs/traces
    python main.py seed --force    (re)load the sample dataset
    python main.py report          rebuild analysis, charts and dashboard

Options
-------
    --data-dir PATH   use a different data folder (handy for tests)
    --no-color        disable ANSI colours (used for screenshots)
"""

from __future__ import annotations

import argparse
import logging
import sys
import traceback
from pathlib import Path

from productivity.analytics import analyse
from productivity.app import App
from productivity.config import APP_NAME, AppPaths
from productivity.errors import ExitRequested, MomentumError
from productivity.manager import TaskManager
from productivity.reports import summary_text, write_html, write_summary
from productivity.seed import seed_manager, write_sample_csv
from productivity.storage import JsonStorage
from productivity.ui import Console
from productivity.demo import run_demo


def setup_logging(path: Path, verbose: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s  %(levelname)-8s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.DEBUG if verbose else logging.INFO)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="momentum",
        description=f"{APP_NAME} - tasks, productivity analysis and visual reports.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="menu",
        choices=["menu", "demo", "seed", "report"],
        help="what to run (default: menu)",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        help="folder holding tasks.json (default: ./data)",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colours in the console",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite existing tasks when using the seed command",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=78,
        help="number of sample tasks to generate (20-80, default 78)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="write DEBUG level entries to logs/app.log",
    )
    return parser


def command_seed(paths: AppPaths, console: Console, count: int, force: bool) -> int:
    count = max(20, min(80, count))
    storage = JsonStorage(paths.tasks_file, paths.backup_dir)
    manager = TaskManager(storage)
    if manager.tasks and not force:
        console.warning(
            f"There are already {len(manager.tasks)} task(s) in {paths.tasks_file}."
        )
        if not console.confirm("Replace them with the sample dataset?", default=False):
            console.info("Seed cancelled. Nothing was changed.")
            return 1
    tasks = seed_manager(manager, count=count)
    csv_path = write_sample_csv(tasks, paths.sample_csv)
    console.success(f"Loaded {len(tasks)} sample tasks into {paths.tasks_file}.")
    console.success(f"Sample records written to {csv_path}.")
    return 0


def command_report(paths: AppPaths, console: Console) -> int:
    storage = JsonStorage(paths.tasks_file, paths.backup_dir)
    manager = TaskManager(storage)
    app = App(paths, console, manager)
    if not manager.tasks:
        console.error(
            "No tasks found. Run 'python main.py seed --force' first, or add tasks "
            "through the menu."
        )
        return 1
    result = analyse(manager.tasks)
    console.print(summary_text(result, app._relative(paths.tasks_file)))
    figures = app.generate_outputs(result)
    console.print()
    console.success(
        f"Wrote {len(figures)} charts to {paths.figures_dir}"
    )
    console.success(f"Text summary: {paths.summary_file}")
    console.success(f"HTML dashboard: {paths.dashboard_file}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    paths = AppPaths.create(data_dir=args.data_dir).ensure()
    setup_logging(paths.log_file, verbose=args.verbose)
    logger = logging.getLogger("momentum")
    logger.info("Starting %s (command=%s)", APP_NAME, args.command)

    console = Console(color=not args.no_color)

    try:
        if args.command == "demo":
            console.header("Momentum demo", "real application code, scripted input")
            traces = run_demo(paths, console)
            print()
            console.success(f"{len(traces)} trace files written to docs/traces/.")
            console.info("Charts and dashboard refreshed in reports/.")
            return 0

        if args.command == "seed":
            return command_seed(paths, console, args.count, args.force)

        if args.command == "report":
            return command_report(paths, console)

        app = App(paths, console)
        return app.run()

    except ExitRequested:
        console.print()
        console.info("Session closed. Your data is safe.")
        return 0
    except KeyboardInterrupt:
        console.print()
        console.info("Interrupted - progress saved. Goodbye.")
        return 0
    except MomentumError as exc:
        logger.error("Handled error: %s", exc)
        console.error(str(exc))
        return 1
    except Exception:  # pragma: no cover - unexpected, keep the log useful
        logger.error("Fatal error:\n%s", traceback.format_exc())
        console.error(
            "An unexpected error occurred. Details were written to logs/app.log."
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
