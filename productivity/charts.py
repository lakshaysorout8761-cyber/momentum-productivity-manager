"""Matplotlib visualisations.

Six labelled charts are produced from an :class:`AnalyticsResult`:

1. weekly completion trend
2. category performance
3. priority vs completion
4. weekday x hour completion heatmap
5. estimate vs actual effort
6. status distribution donut

Every function is defensive: with an empty dataset it still writes a clearly
labelled placeholder so the report never references a missing image.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless rendering, works on servers and CI

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import MaxNLocator

from .analytics import AnalyticsResult

PALETTE = {
    "Study": "#2563EB",
    "Work": "#7C3AED",
    "Health": "#16A34A",
    "Personal": "#F59E0B",
    "Finance": "#0D9488",
    "Errands": "#DB2777",
    "Learning": "#EA580C",
}
STATUS_COLORS = {
    "todo": "#94A3B8",
    "in_progress": "#2563EB",
    "completed": "#16A34A",
    "cancelled": "#DC2626",
}
STATUS_LABELS = {
    "todo": "To Do",
    "in_progress": "In Progress",
    "completed": "Completed",
    "cancelled": "Cancelled",
}
INK = "#1F2937"
MUTED = "#6B7280"
GRID = "#E5E7EB"
BLUE = "#2563EB"
GREEN = "#16A34A"
AMBER = "#F59E0B"

CHART_SPECS = [
    ("weekly_completion_trend.png", "Weekly completion trend"),
    ("category_performance.png", "Category performance"),
    ("priority_vs_completion.png", "Priority vs completion"),
    ("weekday_hour_heatmap.png", "Weekday and hour heatmap"),
    ("estimate_vs_actual.png", "Estimate vs actual effort"),
    ("status_donut.png", "Status distribution"),
]


def _prepare() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.edgecolor": "#CBD5E1",
            "axes.labelcolor": INK,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "axes.titlecolor": INK,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
        }
    )


def _style(ax, ylabel: str | None = None, xlabel: str | None = None) -> None:
    ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    if ylabel:
        ax.set_ylabel(ylabel)
    if xlabel:
        ax.set_xlabel(xlabel)


def _footer(fig, generated_at: str) -> None:
    fig.text(
        0.99,
        0.012,
        f"Momentum  |  generated {generated_at}",
        ha="right",
        va="bottom",
        fontsize=7,
        color=MUTED,
    )


def _save(fig, path: Path | str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return target


def _placeholder(path: Path | str, message: str) -> Path:
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.axis("off")
    ax.text(
        0.5,
        0.55,
        "Not enough data yet",
        ha="center",
        va="center",
        fontsize=16,
        fontweight="bold",
        color=INK,
    )
    ax.text(
        0.5,
        0.42,
        message,
        ha="center",
        va="center",
        fontsize=10,
        color=MUTED,
        wrap=True,
    )
    return _save(fig, path)


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def weekly_completion_trend(result: AnalyticsResult, path: Path | str) -> Path:
    weekly = result.weekly
    if weekly.empty:
        return _placeholder(
            path, "Complete a few tasks over different weeks to see the trend."
        )

    fig, ax = plt.subplots(figsize=(10, 4.8))
    weeks = pd.to_datetime(weekly["week"])
    ax.plot(
        weeks,
        weekly["completed"],
        color=GREEN,
        marker="o",
        markersize=4,
        linewidth=1.8,
        label="Completed",
        zorder=3,
    )
    ax.plot(
        weeks,
        weekly["created"],
        color=BLUE,
        linestyle="--",
        linewidth=1.6,
        label="Created",
        zorder=3,
    )
    ax.plot(
        weeks,
        weekly["rolling"],
        color=AMBER,
        linewidth=2.4,
        alpha=0.85,
        label="3-week average",
        zorder=2,
    )
    last_week = weeks.iloc[-1]
    last_value = int(weekly["completed"].iloc[-1])
    ax.annotate(
        f"{last_value}",
        xy=(last_week, last_value),
        xytext=(8, 10),
        textcoords="offset points",
        fontsize=9,
        color=GREEN,
        fontweight="bold",
    )
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO, interval=1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    _style(ax, ylabel="Tasks", xlabel="Week starting (Monday)")
    ax.set_title("Weekly task completion trend", loc="left")
    ax.legend(frameon=False, loc="upper left", ncol=3, fontsize=9)
    ax.margins(x=0.03)
    _footer(fig, result.generated_at)
    return _save(fig, path)


def category_performance(result: AnalyticsResult, path: Path | str) -> Path:
    category = result.category
    if category.empty:
        return _placeholder(path, "Add tasks in different categories to compare them.")

    order = category.sort_values("total", ascending=True)
    y = np.arange(len(order))
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.barh(
        y,
        order["completed"],
        color=GREEN,
        height=0.62,
        label="Completed",
        zorder=3,
    )
    ax.barh(
        y,
        order["open"],
        left=order["completed"],
        color="#CBD5E1",
        height=0.62,
        label="Still open",
        zorder=3,
    )
    for index, row in enumerate(order.itertuples()):
        total = int(row.total)
        rate = row.completion_rate
        ax.text(
            total + 0.25,
            index,
            f"{rate:.0f}%  ({int(row.completed)}/{total})",
            va="center",
            fontsize=9,
            color=INK,
        )
    ax.set_yticks(y)
    ax.set_yticklabels(order["category"])
    _style(ax, xlabel="Number of tasks")
    ax.set_title("Tasks by category and completion rate", loc="left")
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    ax.set_xlim(0, max(order["total"].max() * 1.35, 4))
    _footer(fig, result.generated_at)
    return _save(fig, path)


def priority_vs_completion(result: AnalyticsResult, path: Path | str) -> Path:
    priority = result.priority
    if priority["total"].sum() == 0:
        return _placeholder(path, "Priority analysis appears once tasks are recorded.")

    labels = [f"P{int(row.priority)}" for row in priority.itertuples()]
    x = np.arange(len(priority))
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.bar(
        x,
        priority["completed"],
        color=GREEN,
        width=0.62,
        label="Completed",
        zorder=3,
    )
    ax.bar(
        x,
        priority["other"],
        bottom=priority["completed"],
        color="#E2E8F0",
        width=0.62,
        label="Still open",
        zorder=3,
    )
    for index, row in enumerate(priority.itertuples()):
        if row.total:
            ax.text(
                index,
                row.total + 0.4,
                f"{row.completion_rate:.0f}%",
                ha="center",
                fontsize=9,
                color=INK,
                fontweight="bold",
            )
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_ylim(0, max(int(priority["total"].max()) * 1.18, 4))
    _style(ax, ylabel="Tasks", xlabel="Priority (1 = minimal, 5 = critical)")
    ax.set_title("Do high-priority tasks get finished?", loc="left")
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    _footer(fig, result.generated_at)
    return _save(fig, path)


def weekday_hour_heatmap(result: AnalyticsResult, path: Path | str) -> Path:
    matrix = result.heatmap
    if matrix.empty or int(matrix.to_numpy().sum()) == 0:
        return _placeholder(path, "Completion times appear after tasks are completed.")

    fig, ax = plt.subplots(figsize=(11, 4.6))
    data = matrix.to_numpy()
    image = ax.imshow(data, aspect="auto", cmap="YlGnBu", interpolation="nearest")
    ax.set_xticks(np.arange(len(matrix.columns)))
    ax.set_xticklabels([f"{hour:02d}" for hour in matrix.columns], fontsize=8)
    ax.set_yticks(np.arange(len(matrix.index)))
    ax.set_yticklabels(matrix.index)
    for row in range(data.shape[0]):
        for column in range(data.shape[1]):
            value = int(data[row, column])
            if value:
                ax.text(
                    column,
                    row,
                    str(value),
                    ha="center",
                    va="center",
                    fontsize=8,
                    color="white" if value >= max(data.max() * 0.6, 2) else INK,
                )
    colourbar = fig.colorbar(image, ax=ax, pad=0.015)
    colourbar.set_label("Tasks completed", color=MUTED)
    colourbar.ax.tick_params(labelsize=8)
    ax.set_title("When do you actually finish tasks?", loc="left")
    ax.set_xlabel("Hour of day (24h)")
    ax.set_ylabel("")
    ax.grid(False)
    _footer(fig, result.generated_at)
    return _save(fig, path)


def estimate_vs_actual(result: AnalyticsResult, path: Path | str) -> Path:
    scatter = result.scatter
    scatter = scatter[scatter["actual_minutes"] > 0]
    if scatter.empty:
        return _placeholder(
            path, "Record actual minutes on completed tasks to compare estimates."
        )

    fig, ax = plt.subplots(figsize=(8.6, 6))
    limit = max(
        int(scatter["estimated_minutes"].max()), int(scatter["actual_minutes"].max())
    )
    limit = max(limit, 30)
    ax.plot(
        [0, limit],
        [0, limit],
        linestyle="--",
        color=MUTED,
        linewidth=1.2,
        label="Perfect estimate",
        zorder=2,
    )
    for category, group in scatter.groupby("category"):
        ax.scatter(
            group["estimated_minutes"],
            group["actual_minutes"],
            s=48,
            alpha=0.78,
            color=PALETTE.get(category, BLUE),
            edgecolor="white",
            linewidth=0.6,
            label=category,
            zorder=3,
        )
    ax.set_xlim(0, limit * 1.08)
    ax.set_ylim(0, limit * 1.08)
    _style(ax, ylabel="Actual minutes", xlabel="Estimated minutes")
    ax.set_title("Estimated vs actual effort", loc="left")
    ax.legend(frameon=False, fontsize=8, loc="upper left", ncol=2)
    _footer(fig, result.generated_at)
    return _save(fig, path)


def status_donut(result: AnalyticsResult, path: Path | str) -> Path:
    counts = result.status
    if counts.sum() == 0:
        return _placeholder(path, "Status distribution needs at least one task.")

    labels = [STATUS_LABELS[key] for key in counts.index]
    colours = [STATUS_COLORS[key] for key in counts.index]
    fig, ax = plt.subplots(figsize=(7.4, 5.4))
    wedges, _, autotexts = ax.pie(
        counts.to_numpy(),
        colors=colours,
        startangle=90,
        counterclock=False,
        autopct=lambda pct: f"{pct:.0f}%" if pct >= 4 else "",
        pctdistance=0.78,
        wedgeprops=dict(width=0.42, edgecolor="white", linewidth=2),
        textprops=dict(color="white", fontsize=9, fontweight="bold"),
    )
    ax.text(
        0,
        0.06,
        str(int(counts.sum())),
        ha="center",
        va="center",
        fontsize=24,
        fontweight="bold",
        color=INK,
    )
    ax.text(0, -0.14, "tasks", ha="center", va="center", fontsize=9, color=MUTED)
    legend_labels = [
        f"{label}  ({int(value)})" for label, value in zip(labels, counts.to_numpy())
    ]
    ax.legend(
        wedges,
        legend_labels,
        loc="center left",
        bbox_to_anchor=(0.95, 0.5),
        frameon=False,
        fontsize=9,
    )
    ax.set_title("Status distribution", loc="left")
    _footer(fig, result.generated_at)
    return _save(fig, path)


# ---------------------------------------------------------------------------
# Batch helper
# ---------------------------------------------------------------------------
def generate_all(result: AnalyticsResult, out_dir: Path | str) -> list[Path]:
    """Render every chart and return the paths that were written."""
    _prepare()
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    builders = {
        "weekly_completion_trend.png": weekly_completion_trend,
        "category_performance.png": category_performance,
        "priority_vs_completion.png": priority_vs_completion,
        "weekday_hour_heatmap.png": weekday_hour_heatmap,
        "estimate_vs_actual.png": estimate_vs_actual,
        "status_donut.png": status_donut,
    }
    written: list[Path] = []
    for filename, builder in builders.items():
        written.append(builder(result, directory / filename))
    return written
