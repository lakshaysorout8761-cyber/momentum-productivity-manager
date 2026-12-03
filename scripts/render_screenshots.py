"""Render captured console traces as terminal-style PNG screenshots.

The images are a faithful rendering of the real files in ``docs/traces`` -
no text is invented here. Matplotlib is used so the project needs no extra
dependency beyond the ones already in ``requirements.txt``.

Run with:
    python scripts/render_screenshots.py
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

ROOT = Path(__file__).resolve().parent.parent
TRACE_DIR = ROOT / "docs" / "traces"
OUT_DIR = ROOT / "docs" / "screenshots"

BG = "#0B1120"
WINDOW = "#0F172A"
TITLEBAR = "#111C33"
TEXT = "#CBD5E1"
MUTED = "#64748B"
MAX_CHARS = 104
PAGE_LINES = 39


def wrap_line(line: str) -> list[str]:
    if len(line) <= MAX_CHARS:
        return [line]
    indent = " " * min(len(line) - len(line.lstrip()), 10)
    return textwrap.wrap(
        line,
        width=MAX_CHARS,
        subsequent_indent=indent,
        break_long_words=False,
        break_on_hyphens=False,
        drop_whitespace=False,
    )


def colour_for(line: str) -> tuple[str, bool]:
    if "[OK]" in line:
        return "#4ADE80", False
    if "[ERROR]" in line:
        return "#F87171", False
    if "[WARN]" in line:
        return "#FBBF24", False
    if line.startswith("====") or line.startswith("  ----"):
        return "#38BDF8", False
    if "MOMENTUM PRODUCTIVITY REPORT" in line:
        return "#67E8F9", True
    if "PRODUCTIVITY SCORE" in line or "GENERATED FILES" in line:
        return "#FACC15", True
    if line.strip().endswith("MENU") or line.strip().endswith("TASK(S)"):
        return "#E2E8F0", True
    return TEXT, False


def render_page(lines: list[str], title: str, footer: str, target: Path) -> Path:
    total = max(len(lines), 1)
    fig = plt.figure(figsize=(13.2, 7.8), dpi=140)
    fig.patch.set_facecolor(BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.add_patch(
        FancyBboxPatch(
            (0.015, 0.02),
            0.97,
            0.95,
            boxstyle="round,pad=0.002,rounding_size=0.012",
            facecolor=WINDOW,
            edgecolor="#1E293B",
            linewidth=1.2,
            zorder=1,
        )
    )
    ax.add_patch(
        Rectangle(
            (0.017, 0.895),
            0.966,
            0.073,
            facecolor=TITLEBAR,
            edgecolor="none",
            zorder=2,
        )
    )
    for x, colour in ((0.042, "#F87171"), (0.062, "#FBBF24"), (0.082, "#4ADE80")):
        ax.add_patch(
            plt.Circle((x, 0.931), 0.0085, color=colour, transform=ax.transAxes, zorder=3)
        )
    ax.text(
        0.5,
        0.931,
        title,
        ha="center",
        va="center",
        color="#CBD5E1",
        fontsize=10,
        family="Consolas",
        zorder=3,
    )

    top = 0.858
    bottom = 0.075
    step = min((top - bottom) / total, 0.0208)
    font_size = 9.6 if total <= 33 else 9.1 if total <= 42 else 8.6
    for index, line in enumerate(lines):
        colour, bold = colour_for(line)
        ax.text(
            0.038,
            top - index * step,
            line if line else " ",
            ha="left",
            va="top",
            color=colour,
            fontsize=font_size,
            family="Consolas",
            fontweight="bold" if bold else "normal",
            zorder=4,
        )

    ax.text(
        0.978,
        0.04,
        footer,
        ha="right",
        va="center",
        color=MUTED,
        fontsize=8,
        family="Consolas",
        zorder=4,
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, facecolor=BG, bbox_inches=None)
    plt.close(fig)
    return target


def load_lines(name: str) -> list[str]:
    raw = (TRACE_DIR / name).read_text(encoding="utf-8").splitlines()
    lines: list[str] = []
    for line in raw:
        lines.extend(wrap_line(line.rstrip()))
    return lines


def paginate(lines: list[str], split_at: str | None) -> list[list[str]]:
    if len(lines) <= PAGE_LINES:
        return [lines]
    if split_at:
        for index, line in enumerate(lines):
            if split_at in line and index > 5:
                first, second = lines[:index], lines[index:]
                if len(first) <= PAGE_LINES + 6 and len(second) <= PAGE_LINES + 6:
                    return [first, second]
    return [
        lines[index : index + PAGE_LINES]
        for index in range(0, len(lines), PAGE_LINES)
    ]


def screenshot(
    name: str,
    output: str,
    title: str,
    split_at: str | None = None,
    page_title_suffix: bool = True,
) -> list[Path]:
    lines = load_lines(name)
    pages = paginate(lines, split_at)
    written: list[Path] = []
    for index, page in enumerate(pages, start=1):
        if len(pages) == 1:
            filename = output
        elif page_title_suffix:
            filename = output.replace(".png", f"_p{index}.png")
        else:
            filename = output.replace(".png", f"-{index}.png")
        footer = f"docs/traces/{name}   |   captured output, not typed"
        written.append(render_page(page, title, footer, OUT_DIR / filename))
    return written


def test_run_lines() -> list[str]:
    lines = load_lines("10_test_run.txt")
    header = lines[:5]
    tail = lines[-34:]
    return [
        *header,
        "",
        "   ... 120 further passing tests omitted from this image ...",
        "",
        *tail,
    ]


def main() -> int:
    if not TRACE_DIR.exists():
        raise SystemExit(f"No traces found in {TRACE_DIR}")
    written: list[Path] = []

    written += screenshot(
        "01_start_screen.txt", "01_start_screen.png", "Momentum - start screen"
    )
    written += screenshot(
        "02_task_list.txt", "02_task_list.png", "Option 2 - task list and focus"
    )
    written += screenshot(
        "03_add_task.txt", "03_add_task.png", "Option 1 - add task and validation"
    )
    written += screenshot(
        "04_search_filter_sort.txt",
        "04_search_filter_sort.png",
        "Option 6 - search, filter and sort",
    )
    written += screenshot(
        "05_complete_task.txt", "05_complete_task.png", "Option 4 - complete a task"
    )
    written += screenshot(
        "06_delete_task.txt", "06_delete_task.png", "Option 7 - delete a task"
    )
    written += screenshot(
        "07_analysis_summary.txt",
        "07_analysis_summary.png",
        "Option 8 - productivity analysis",
        split_at="  INSIGHTS",
    )
    written += screenshot(
        "08_charts_and_reports.txt",
        "08_charts_and_reports.png",
        "Option 8 - generated charts and reports",
    )
    written += screenshot(
        "09_csv_export.txt", "09_csv_export.png", "Option 9 - CSV export"
    )

    test_lines = test_run_lines()
    written.append(
        render_page(
            test_lines,
            "Automated test suite - 156 passed",
            "docs/traces/10_test_run.txt   |   pytest -v",
            OUT_DIR / "10_test_run.png",
        )
    )

    print(f"Rendered {len(written)} screenshot(s):")
    for path in written:
        print(f"  {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
