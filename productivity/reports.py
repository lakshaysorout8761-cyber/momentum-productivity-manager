"""Report generation: plain-text dashboard and a self-contained HTML report."""

from __future__ import annotations

import base64
import html
from pathlib import Path

import pandas as pd

from .analytics import AnalyticsResult
from .charts import CHART_SPECS

LINE = "=" * 70
THIN = "-" * 70


def _score_bar(score: float, width: int = 30) -> str:
    filled = int(round(max(0.0, min(100.0, score)) / 100 * width))
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def summary_text(result: AnalyticsResult, store_label: str = "data/tasks.json") -> str:
    """Build the plain-text dashboard printed by the analysis screen."""
    metrics = result.metrics
    lines: list[str] = [
        LINE,
        "  MOMENTUM PRODUCTIVITY REPORT",
        f"  Generated {result.generated_at}   |   Store: {store_label}",
        LINE,
        "",
        "  OVERVIEW",
        f"  {THIN}",
        f"  Total tasks .............. {metrics['total']:>5}      "
        f"Completion rate ......... {metrics['completion_rate']:>5.1f}%",
        f"  Completed ................ {metrics['completed']:>5}      "
        f"On-time completion ...... {metrics['on_time_rate']:>5.1f}%",
        f"  Still open ............... {metrics['open']:>5}      "
        f"Average cycle time ...... {metrics['avg_cycle_days']:>5.1f} d",
        f"  Cancelled ................ {metrics['cancelled']:>5}      "
        f"Focus time logged ....... {metrics['focus_hours']:>5.1f} h",
        f"  Overdue .................. {metrics['overdue']:>5}      "
        f"Estimate accuracy ....... {metrics['estimate_accuracy']:>5.0f}%",
        "",
        f"  PRODUCTIVITY SCORE  {_score_bar(metrics['productivity_score'])}  "
        f"{metrics['productivity_score']:.1f} / 100",
        "",
        "  CATEGORY BREAKDOWN",
        f"  {THIN}",
        f"  {'Category':<12}{'Total':>6}{'Done':>6}{'Open':>6}"
        f"{'Late':>6}{'Focus h':>9}{'Rate':>7}",
    ]
    for row in result.category.itertuples():
        lines.append(
            f"  {row.category:<12}{int(row.total):>6}{int(row.completed):>6}"
            f"{int(row.open):>6}{int(row.overdue):>6}"
            f"{row.focus_minutes / 60:>9.1f}{row.completion_rate:>6.0f}%"
        )
    lines += ["", "  INSIGHTS", f"  {THIN}"]
    for index, insight in enumerate(result.insights, start=1):
        lines.append(f"  {index}. {insight}")

    upcoming = _next_actions(result)
    if upcoming:
        lines += ["", "  NEXT ACTIONS (highest focus score first)", f"  {THIN}"]
        for task in upcoming:
            lines.append(
                f"  [{task['focus']:>5.1f}] {task['id']}  {task['title'][:40]:<42}"
                f"{task['category']:<10} due {task['due_date']}"
            )
    lines += ["", LINE]
    return "\n".join(lines)


def _next_actions(result: AnalyticsResult, limit: int = 6) -> list[dict]:
    tasks = result.tasks
    if tasks.empty:
        return []
    open_rows = tasks[tasks["is_open"]].copy()
    if open_rows.empty:
        return []
    reference = pd.Timestamp(result.generated_at) if result.generated_at else pd.Timestamp.today()
    importance = open_rows["priority"] / 5
    days = (open_rows["due_dt"] - reference.normalize()).dt.days
    urgency = days.map(
        lambda value: 1.0 if value < 0 else 0.8 if value <= 2 else 0.5 if value <= 7 else 0.2
    )
    effort = open_rows["estimated_minutes"].map(
        lambda value: 1.0 if value <= 30 else 0.8 if value <= 60 else 0.6 if value <= 120 else 0.4
    )
    open_rows["focus"] = (0.5 * importance + 0.3 * urgency + 0.2 * effort) * 100
    open_rows = open_rows.sort_values(["focus", "due_dt"], ascending=[False, True])
    return open_rows.head(limit).to_dict("records")


def write_summary(result: AnalyticsResult, path: Path | str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(summary_text(result) + "\n", encoding="utf-8")
    return target


def write_html(
    result: AnalyticsResult,
    figure_paths: list[Path | str],
    path: Path | str,
    title: str = "Momentum productivity dashboard",
) -> Path:
    """Write a portable single-file HTML dashboard with embedded charts."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    metrics = result.metrics

    cards = [
        ("Productivity score", f"{metrics['productivity_score']:.1f}", "out of 100"),
        ("Completion rate", f"{metrics['completion_rate']:.1f}%", f"{metrics['completed']} of {metrics['total']} tasks"),
        ("On-time rate", f"{metrics['on_time_rate']:.1f}%", f"{metrics['on_time_count']} met the deadline"),
        ("Focus time", f"{metrics['focus_hours']:.1f} h", f"{metrics['current_streak']}-day streak"),
        ("Overdue", str(metrics["overdue"]), "need attention"),
        ("Avg. cycle", f"{metrics['avg_cycle_days']:.1f} d", "creation to completion"),
    ]
    card_html = "\n".join(
        f"""<div class="card"><span class="card-label">{html.escape(label)}</span>
        <span class="card-value">{html.escape(value)}</span>
        <span class="card-note">{html.escape(note)}</span></div>"""
        for label, value, note in cards
    )

    insight_html = "\n".join(
        f"<li>{html.escape(item)}</li>" for item in result.insights
    )

    category_rows = "\n".join(
        f"""<tr><td>{html.escape(str(row.category))}</td><td>{int(row.total)}</td>
        <td>{int(row.completed)}</td><td>{int(row.open)}</td><td>{int(row.overdue)}</td>
        <td>{row.focus_minutes / 60:.1f} h</td><td>{row.completion_rate:.0f}%</td></tr>"""
        for row in result.category.itertuples()
    )

    figures = []
    captions = dict(CHART_SPECS)
    for figure_path in figure_paths:
        figure = Path(figure_path)
        if not figure.exists():
            continue
        encoded = base64.b64encode(figure.read_bytes()).decode("ascii")
        caption = captions.get(figure.name, figure.stem.replace("_", " ").title())
        figures.append(
            f"""<figure><img src="data:image/png;base64,{encoded}" alt="{html.escape(caption)}">
            <figcaption>{html.escape(caption)}</figcaption></figure>"""
        )

    document = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
  :root {{ --ink:#1f2937; --muted:#6b7280; --blue:#2563eb; --green:#16a34a; --line:#e5e7eb; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family: "Segoe UI", Arial, sans-serif; color:var(--ink);
         background:#f8fafc; line-height:1.55; }}
  header {{ background:linear-gradient(135deg,#0f172a,#1e3a8a); color:#fff; padding:42px 8vw 34px; }}
  header h1 {{ margin:0 0 6px; font-size:30px; letter-spacing:-0.4px; }}
  header p {{ margin:0; color:#c7d2fe; }}
  main {{ max-width:1100px; margin:0 auto; padding:28px 24px 60px; }}
  section {{ background:#fff; border:1px solid var(--line); border-radius:14px;
             padding:24px 26px; margin-bottom:22px; box-shadow:0 1px 2px rgba(15,23,42,.04); }}
  h2 {{ font-size:19px; margin:0 0 16px; }}
  .cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:14px; }}
  .card {{ border:1px solid var(--line); border-radius:12px; padding:16px 18px;
           display:flex; flex-direction:column; background:#fff; }}
  .card-label {{ font-size:12px; text-transform:uppercase; letter-spacing:.6px; color:var(--muted); }}
  .card-value {{ font-size:28px; font-weight:700; color:var(--blue); margin:4px 0 2px; }}
  .card-note {{ font-size:12px; color:var(--muted); }}
  ul.insights {{ margin:0; padding-left:20px; }}
  ul.insights li {{ margin-bottom:8px; }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid var(--line); }}
  th {{ font-size:12px; text-transform:uppercase; letter-spacing:.4px; color:var(--muted); }}
  tr:last-child td {{ border-bottom:none; }}
  .figures {{ display:grid; grid-template-columns:1fr; gap:18px; }}
  figure {{ margin:0; border:1px solid var(--line); border-radius:12px; padding:12px; background:#fff; }}
  figure img {{ width:100%; height:auto; display:block; border-radius:6px; }}
  figcaption {{ font-size:13px; color:var(--muted); padding-top:8px; }}
  footer {{ text-align:center; color:var(--muted); font-size:12px; padding:10px 20px 40px; }}
</style>
</head>
<body>
<header>
  <h1>Momentum productivity dashboard</h1>
  <p>Generated {html.escape(result.generated_at)} &middot; {metrics['total']} tasks analysed</p>
</header>
<main>
  <section>
    <h2>Key metrics</h2>
    <div class="cards">{card_html}</div>
  </section>
  <section>
    <h2>What the numbers say</h2>
    <ul class="insights">{insight_html}</ul>
  </section>
  <section>
    <h2>Category breakdown</h2>
    <table>
      <thead><tr><th>Category</th><th>Total</th><th>Done</th><th>Open</th>
      <th>Overdue</th><th>Focus</th><th>Rate</th></tr></thead>
      <tbody>{category_rows}</tbody>
    </table>
  </section>
  <section>
    <h2>Charts</h2>
    <div class="figures">{''.join(figures)}</div>
  </section>
</main>
<footer>Momentum 1.0 &middot; generated with Python, pandas and matplotlib</footer>
</body>
</html>
"""
    target.write_text(document, encoding="utf-8")
    return target
