"""Query the history stored in the database.

    python history.py                  last runs with all scores
    python history.py --summary        average / best score per activity
    python history.py --hour surf      average score per hour of day
    python history.py --html           HTML page, opens in the browser
"""
import argparse
import sqlite3
import sys
from contextlib import closing

from seaconditions.database import DB_PATH, connect
from seaconditions.history_report import save_history_html
from seaconditions.report import is_good

RECENT_READINGS = """
SELECT id, timestamp, wave_height, wind_speed_kn
FROM readings
ORDER BY timestamp DESC
LIMIT ?
"""

# is_good() is the Python function from report.py, registered in summary()
SUMMARY = """
SELECT activity,
       COUNT(*)                  AS runs,
       ROUND(AVG(score), 1)      AS avg_score,
       MAX(score)                AS best,
       SUM(is_good(score))       AS good_runs
FROM scores
GROUP BY activity
ORDER BY avg_score DESC
"""

BY_HOUR = """
SELECT s.activity,
       strftime('%H', r.timestamp) AS hour,
       ROUND(AVG(s.score), 1)      AS avg_score,
       COUNT(*)                    AS runs
FROM scores s
JOIN readings r ON r.id = s.reading_id
WHERE s.activity LIKE ?
GROUP BY s.activity, hour
ORDER BY s.activity, hour
"""


def show(value) -> str:
    return "-" if value is None else str(value)


def last_runs(conn, limit: int) -> None:
    readings = conn.execute(RECENT_READINGS, (limit,)).fetchall()
    if not readings:
        print("No data yet. Run: python main.py --cli")
        return

    # The "?" marks are generated, the values are still passed as parameters
    ids = [r[0] for r in readings]
    marks = ",".join("?" * len(ids))
    rows = conn.execute(
        f"SELECT reading_id, activity, score FROM scores "
        f"WHERE reading_id IN ({marks}) ORDER BY id", ids).fetchall()

    # Build one dict per reading: {activity: score}, activities in first-seen order
    activities: list[str] = []
    table: dict[int, dict[str, int]] = {}
    for reading_id, activity, score in rows:
        table.setdefault(reading_id, {})[activity] = score
        if activity not in activities:
            activities.append(activity)

    print(f"{'Time':<18}{'Wave':>6}{'Wind':>6}"
          + "".join(f"{a[:10]:>12}" for a in activities))
    for reading_id, ts, wave, wind in readings:
        scores = table.get(reading_id, {})
        print(f"{ts.replace('T', ' '):<18}{wave:>6.2f}{wind:>6.0f}"
              + "".join(f"{show(scores.get(a)):>12}" for a in activities))


def summary(conn) -> None:
    conn.create_function("is_good", 1, lambda score: int(is_good(score)),
                         deterministic=True)
    rows = conn.execute(SUMMARY).fetchall()
    if not rows:
        print("No data yet. Run: python main.py --cli")
        return
    print(f"{'Activity':<28}{'Runs':>6}{'Avg':>8}{'Best':>6}{'Good':>6}")
    for activity, runs, avg, best, good in rows:
        print(f"{activity:<28}{runs:>6}{avg:>8}{best:>6}{good:>6}")


def by_hour(conn, term: str) -> None:
    rows = conn.execute(BY_HOUR, (f"%{term}%",)).fetchall()
    if not rows:
        print(f"No data for '{term}'.")
        return
    print(f"{'Activity':<28}{'Hour':>6}{'Avg':>8}{'Runs':>6}")
    for activity, hour, avg, runs in rows:
        print(f"{activity:<28}{hour + ':00':>6}{avg:>8}{runs:>6}")


def html_page(open_browser: bool) -> int:
    print("Creating HTML history report...")
    try:
        path = save_history_html(DB_PATH, open_browser=open_browser)
    except sqlite3.Error as exc:
        print(f"Database error: {exc}")
        return 1
    if path is None:
        print("No data yet. Run: python main.py --cli")
        return 1
    print(f"HTML history report saved: {path}")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", action="store_true",
                        help="average / best score per activity")
    parser.add_argument("--hour", metavar="ACTIVITY",
                        help="average score per hour of day, e.g. --hour surf")
    parser.add_argument("--limit", type=int, default=10,
                        help="how many recent runs to show (default 10)")
    parser.add_argument("--html", action="store_true",
                        help="create output/history.html and open it in the browser")
    parser.add_argument("--no-open", action="store_true",
                        help="with --html: don't open the browser automatically")
    args = parser.parse_args()

    if not DB_PATH.exists():
        print("No database yet. Run: python main.py --cli")
        # An error code keeps the run_history.bat window open
        return 1 if args.html else 0

    if args.html:
        return html_page(open_browser=not args.no_open)

    with closing(connect()) as conn:
        if args.summary:
            summary(conn)
        elif args.hour:
            by_hour(conn, args.hour)
        else:
            last_runs(conn, args.limit)
    return 0


if __name__ == "__main__":
    sys.exit(main())