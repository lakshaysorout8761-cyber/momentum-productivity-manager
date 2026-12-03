"""Application paths and shared constants."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

APP_NAME = "Momentum"
APP_TAGLINE = "Plan the work. Track the progress. See the pattern."


@dataclass(frozen=True)
class AppPaths:
    """All directories used by the application, resolved in one place."""

    root: Path
    data_dir: Path
    reports_dir: Path
    figures_dir: Path
    logs_dir: Path

    @classmethod
    def create(
        cls,
        root: Path | str | None = None,
        data_dir: Path | str | None = None,
    ) -> "AppPaths":
        root_path = Path(root) if root else PROJECT_ROOT
        env_data = os.environ.get("MOMENTUM_DATA_DIR")
        if data_dir is not None:
            data_path = Path(data_dir)
        elif env_data:
            data_path = Path(env_data)
        else:
            data_path = root_path / "data"
        reports = root_path / "reports"
        return cls(
            root=root_path,
            data_dir=data_path,
            reports_dir=reports,
            figures_dir=reports / "figures",
            logs_dir=root_path / "logs",
        )

    # ------------------------------------------------------------------
    # Files
    # ------------------------------------------------------------------
    @property
    def tasks_file(self) -> Path:
        return self.data_dir / "tasks.json"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def export_dir(self) -> Path:
        return self.data_dir / "exports"

    @property
    def sample_csv(self) -> Path:
        return self.data_dir / "samples" / "tasks.csv"

    @property
    def summary_file(self) -> Path:
        return self.reports_dir / "summary.txt"

    @property
    def dashboard_file(self) -> Path:
        return self.reports_dir / "dashboard.html"

    @property
    def log_file(self) -> Path:
        return self.logs_dir / "app.log"

    def ensure(self) -> "AppPaths":
        """Create every directory the application writes to."""
        for directory in (
            self.data_dir,
            self.backup_dir,
            self.export_dir,
            self.reports_dir,
            self.figures_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        return self
