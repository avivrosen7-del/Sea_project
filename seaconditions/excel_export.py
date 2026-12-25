"""Builds the Excel export (.xlsx) from the database: Data, Summary and By hour."""
from contextlib import closing
from datetime import datetime
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.worksheet import Worksheet

from .database import DB_PATH
from .history_report import History, _connect_readonly, load_history
from .report import deg_to_compass, is_good, rating

ALL_SCORES = """
SELECT r.timestamp, s.activity, s.score, r.wave_height, r.wave_period,
       r.swell_height, r.wind_speed_kn, r.wind_gust_kn, r.wind_direction
FROM scores s
JOIN readings r ON r.id = s.reading_id
ORDER BY r.timestamp, s.id
"""

AVERAGE_BY_HOUR = """
SELECT CAST(strftime('%H', r.timestamp) AS INTEGER) AS hour,
       s.activity,
       AVG(s.score)
FROM scores s
JOIN readings r ON r.id = s.reading_id
GROUP BY hour, s.activity
ORDER BY hour
"""

# Data sheet columns: (header, number format or None, width)
DATA_COLUMNS = [
    ("Date and time", "dd/mm/yyyy hh:mm", 18),
    ("Date", "dd/mm/yyyy", 12),
    ("Hour", "0", 9),
    ("Activity", None, 18),
    ("Score", "0", 10),
    ("Rating", None, 20),
    ("Good", None, 9),
    ("Wave height (m)", "0.00", 18),
    ("Wave period (s)", "0.0", 18),
    ("Swell height (m)", "0.00", 18),
    ("Wind speed (knots)", "0.0", 21),
    ("Gusts (knots)", "0.0", 16),
    ("Wind direction", None, 17),
]


def _header(ws: Worksheet, names: list[str], bold: bool = True) -> None:
    """Write a header row that stays visible while scrolling."""
    ws.append(names)
    for cell in ws[1]:
        if bold:
            cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    ws.freeze_panes = "A2"


def _format_column(ws: Worksheet, column: int, number_format: str | None,
                   width: float) -> None:
    letter = get_column_letter(column)
    ws.column_dimensions[letter].width = width
    if number_format:
        for cell in ws[letter][1:]:   # skip the header
            cell.number_format = number_format


def _data_sheet(ws: Worksheet, rows: list[tuple]) -> None:
    """One row per run and activity, as an Excel table (ready for a pivot table)."""
    # The table style already formats the header (white on blue)
    _header(ws, [name for name, _, _ in DATA_COLUMNS], bold=False)
    for ts, activity, score, wave, period, swell, wind, gust, direction in rows:
        time = datetime.fromisoformat(ts)
        ws.append([
            time, time.date(), time.hour, activity, score, rating(score),
            "yes" if is_good(score) else "no", wave, period, swell, wind, gust,
            None if direction is None else deg_to_compass(direction),
        ])
    for i, (_, number_format, width) in enumerate(DATA_COLUMNS, start=1):
        _format_column(ws, i, number_format, width)

    table = Table(displayName="SeaData", ref=ws.dimensions)   # includes the filters
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(table)


def _summary_sheet(ws: Worksheet, history: History) -> None:
    """The same numbers as the cards on the history page."""
    _header(ws, ["Activity", "Average score", "Best score", "Good runs"])
    for a in history.activities:
        ws.append([a.name, a.average, a.best, a.good_percent / 100])
    for i, (number_format, width) in enumerate(
            [(None, 20), ("0.0", 16), ("0", 13), ("0%", 13)], start=1):
        _format_column(ws, i, number_format, width)


def _by_hour_sheet(ws: Worksheet, rows: list[tuple], activities: list[str]) -> None:
    """Average score: one row per hour, one column per activity."""
    hours: dict[int, dict[str, float]] = {}
    for hour, activity, average in rows:
        hours.setdefault(hour, {})[activity] = average

    _header(ws, ["Hour", *activities])
    for hour, averages in hours.items():
        ws.append([hour, *(averages.get(a) for a in activities)])
    _format_column(ws, 1, "0", 9)
    for i in range(2, len(activities) + 2):
        _format_column(ws, i, "0.0", 18)

    # Fixed to the 0-100 score range, so a color means the same in every export
    scores = f"B2:{get_column_letter(ws.max_column)}{ws.max_row}"
    ws.conditional_formatting.add(scores, ColorScaleRule(
        start_type="num", start_value=0, start_color="F8696B",
        mid_type="num", mid_value=50, mid_color="FFEB84",
        end_type="num", end_value=100, end_color="63BE7B"))


def build_excel(db_path: Path = DB_PATH) -> BytesIO | None:
    """Build the workbook in memory. Returns None if there are no scores yet."""
    history = load_history(db_path)
    if history is None or not history.activities:
        return None
    with closing(_connect_readonly(db_path)) as conn:
        scores = conn.execute(ALL_SCORES).fetchall()
        by_hour = conn.execute(AVERAGE_BY_HOUR).fetchall()

    workbook = Workbook()
    _data_sheet(workbook.active, scores)
    workbook.active.title = "Data"
    _summary_sheet(workbook.create_sheet("Summary"), history)
    _by_hour_sheet(workbook.create_sheet("By hour"), by_hour,
                   [a.name for a in history.activities])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output
