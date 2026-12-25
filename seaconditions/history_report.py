"""Generates the HTML history report from templates/history.html and templates/history.css."""
import shutil
import sqlite3
import webbrowser
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from string import Template

from .database import DB_PATH
from .html_report import TEMPLATES_DIR, _stat
from .report import RATING_BANDS, deg_to_compass, is_good, rating_band

RECENT_LIMIT = 20   # rows in the "last runs" table

OVERVIEW = "SELECT COUNT(*), MIN(timestamp), MAX(timestamp) FROM readings"

# is_good() is the Python function from report.py, registered in _connect_readonly().
# If the best score happened more than once, the most recent time is shown.
ACTIVITY_SUMMARY = """
WITH ranked AS (
    SELECT s.activity, s.score, r.timestamp,
           ROW_NUMBER() OVER (PARTITION BY s.activity
                              ORDER BY s.score DESC, r.timestamp DESC) AS best_rank,
           ROW_NUMBER() OVER (PARTITION BY s.activity
                              ORDER BY r.timestamp DESC)               AS latest_rank
    FROM scores s
    JOIN readings r ON r.id = s.reading_id
)
SELECT activity,
       ROUND(AVG(score), 1)                              AS avg_score,
       MAX(score)                                        AS best,
       MAX(CASE WHEN best_rank = 1 THEN timestamp END)   AS best_at,
       100.0 * SUM(is_good(score)) / COUNT(*)            AS good_percent,
       MAX(CASE WHEN latest_rank = 1 THEN score END)     AS latest
FROM ranked
GROUP BY activity
ORDER BY AVG(score) DESC, activity
"""

# One row per run and activity, so the LIMIT must apply to the runs only
RECENT_RUNS = """
SELECT r.id, r.timestamp, r.wave_height, r.wind_speed_kn, r.wind_direction,
       s.activity, s.score
FROM (SELECT * FROM readings ORDER BY timestamp DESC LIMIT ?) r
LEFT JOIN scores s ON s.reading_id = r.id
ORDER BY r.timestamp DESC
"""


@dataclass
class ActivitySummary:
    name: str
    average: float
    best: int
    best_at: str
    good_percent: float
    latest: int


@dataclass
class Run:
    timestamp: str
    wave_height: float
    wind_speed_kn: float
    wind_direction: float | None
    scores: dict[str, int]    # activity -> score


@dataclass
class History:
    runs: int
    first: str
    last: str
    activities: list[ActivitySummary]   # best average first
    recent: list[Run]                   # newest first


# ---------- data ----------

def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    # mode=ro: read-only, the report can't change the data
    conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    conn.create_function("is_good", 1, lambda score: int(is_good(score)),
                         deterministic=True)
    return conn


def load_history(db_path: Path = DB_PATH) -> History | None:
    """Read everything the page needs. Returns None if there are no runs yet."""
    with closing(_connect_readonly(db_path)) as conn:
        # A database file without tables is just as empty as one without rows
        if not conn.execute("SELECT 1 FROM sqlite_master "
                            "WHERE type = 'table' AND name = 'readings'").fetchone():
            return None
        runs, first, last = conn.execute(OVERVIEW).fetchone()
        if not runs:
            return None
        activities = [ActivitySummary(*row) for row in conn.execute(ACTIVITY_SUMMARY)]

        recent: dict[int, Run] = {}
        for run_id, ts, wave, wind, direction, activity, score in conn.execute(
                RECENT_RUNS, (RECENT_LIMIT,)):
            run = recent.setdefault(run_id, Run(ts, wave, wind, direction, {}))
            if activity is not None:
                run.scores[activity] = score
    return History(runs, first, last, activities, list(recent.values()))


# ---------- HTML ----------

def _time(timestamp: str) -> str:
    return f"{datetime.fromisoformat(timestamp):%d/%m/%Y %H:%M}"


def _card(a: ActivitySummary) -> str:
    band = rating_band(a.average)
    return f"""
    <div class="card" style="--c:{band.color}">
      <div class="card-head"><h2>{escape(a.name)}</h2><span class="badge">{escape(band.label)}</span></div>
      <div class="score">{a.average:.1f}<small>/100 avg</small></div>
      <div class="bar"><div style="width:{a.average}%"></div></div>
      <ul class="notes">
        <li>Best score: <b>{a.best}</b> on {_time(a.best_at)}</li>
        <li>Runs rated good: <b>{a.good_percent:.0f}%</b></li>
        <li>Last run score: <b>{a.latest}</b></li>
      </ul>
    </div>"""


def _legend() -> str:
    items = []
    top = 100
    for band in RATING_BANDS:   # sorted from the highest band to the lowest
        items.append(f'<li><span class="swatch" style="--c:{band.color}"></span>'
                     f"{band.min_score}-{top} {escape(band.label)}</li>")
        top = band.min_score - 1
    return "".join(items)


def _score_cell(score: int | None) -> str:
    if score is None:
        return "<td>-</td>"
    band = rating_band(score)
    return (f'<td><span class="score-chip" style="--c:{band.color}" '
            f'title="{escape(band.label)}">{score}</span></td>')


def _row(run: Run, activities: list[str]) -> str:
    direction = "-" if run.wind_direction is None else deg_to_compass(run.wind_direction)
    cells = "".join(_score_cell(run.scores.get(a)) for a in activities)
    return (f'<tr><th scope="row">{_time(run.timestamp)}</th>'
            f"<td>{run.wave_height:.2f}</td><td>{run.wind_speed_kn:.0f}</td>"
            f'<td class="divider">{direction}</td>{cells}</tr>\n')


def build_history_html(h: History, top: str = "") -> str:
    """`top` is optional HTML above the title (the web app's back link)."""
    stats = "".join([
        _stat("Runs", str(h.runs)),
        _stat("First run", _time(h.first)),
        _stat("Last run", _time(h.last)),
    ])
    # The table columns follow the same order as the cards
    names = [a.name for a in h.activities]

    template = Template((TEMPLATES_DIR / "history.html").read_text(encoding="utf-8"))
    return template.substitute(
        top=top,
        stats=stats,
        cards="".join(_card(a) for a in h.activities),
        legend=_legend(),
        activity_count=len(names),
        activity_headers="".join(f'<th scope="col">{escape(n)}</th>' for n in names),
        rows="".join(_row(run, names) for run in h.recent),
    )


def save_history_html(db_path: Path = DB_PATH, out_dir: str = "output",
                      open_browser: bool = True) -> Path | None:
    """Create history.html. Returns None (and writes nothing) if there are no runs yet."""
    history = load_history(db_path)
    if history is None:
        return None

    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    report = out / "history.html"
    report.write_text(build_history_html(history), encoding="utf-8")
    shutil.copy(TEMPLATES_DIR / "history.css", out / "history.css")

    if open_browser:
        webbrowser.open(report.as_uri())
    return report
