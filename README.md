# SeaConditions – Haifa Marine Monitor

A Python system that collects real-time sea and weather data for Haifa, scores
current conditions (0–100) for several marine activities with a custom rules
engine, stores the history in a database, and generates an HTML report.

## Features

- **Local web app** (Flask): one home page for the live report and the history.
- **Data collection** from the free [Open-Meteo](https://open-meteo.com/) Marine
  and Forecast APIs: wave height/direction/period, swell, wind speed, wind
  direction, gusts and sunset time.
- **Scoring rules engine** for four activities: surfing, windsurf/kite,
  free diving and sailing.
  - Weighted factors via piecewise-linear score tables (easy to tune).
  - Wind-direction tables per activity (offshore / onshore / sea breeze).
  - Safety ceilings, e.g. strong offshore wind caps kite and sailing scores.
- **Terminal report** with ranked activities and explanatory notes.
- **HTML report** (separate HTML template and CSS) with a background that
  changes by time of day: day, sunset or night.
- **History in SQLite**: every run is stored (2 tables, foreign key, constraints)
  and can be queried with SQL: averages, best scores, score by hour of day.
- **HTML history page**: a summary card per activity and a color-coded table of
  the last 20 runs.
- **Excel export**: all stored data as a filterable table that is ready for a pivot
  table, plus a summary and the average score by hour.

## Diagrams

How data flows through the system:

![Level 0 data flow diagram](Diagrams/Data_Flow_Diagram_Level_0.png)

## Project structure

```
main.py                  entry point: opens the web app, or the terminal report with --cli
app.py                   the web app (Flask): routes and server
history.py               SQL queries over the stored history
seaconditions/
  config.py              coordinates and API URLs
  models.py              data model (one snapshot of conditions)
  data_client.py         API requests and error handling
  scoring.py             scoring rules engine
  report.py              terminal report
  html_report.py         HTML report generator
  history_report.py      HTML history page generator
  excel_export.py        Excel (.xlsx) export
  database.py            SQLite storage
  templates/             report.html + style.css, history.html + history.css,
                         home.html, message.html + home.css (web app)
```

## Setup

```bash
python -m venv venv
venv\Scripts\activate          # Windows PowerShell: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Usage

### Web app

Double-click `run_report.bat`, press Run on `main.py` in VS Code, or run:

```bash
python main.py             # start the web app and open the home page
python main.py --no-open   # start the server without opening the browser
```

The app runs at http://127.0.0.1:5000 and is only reachable from this computer.
Close the terminal window or press Ctrl+C to stop it.

- **Current conditions** fetches fresh data, saves it and shows the live report.
- **History report** is built from the database each time you open it.
- **Export to Excel**, a button on the history page, downloads an .xlsx file with three sheets:
  - *Data*: one row per run and activity. To analyze it, click inside the table
    and choose Insert > PivotTable.
  - *Summary*: average score, best score and share of good runs per activity.
  - *By hour*: average score by hour and activity, with a color scale.
- **Forecast report** is coming soon.

If you installed an earlier version of the project, run
`pip install -r requirements.txt` again to get the new packages.

### Command line

The terminal report doesn't need the web app. `run_history.bat` creates the
history page as a file and opens it (it doesn't fetch new data).

```bash
python main.py --cli                  # terminal report + output/report.html, opens it in the browser
python main.py --cli --no-html        # terminal report only
python main.py --cli --no-open        # create the HTML report without opening the browser
python main.py --cli --theme sunset   # force a background theme
python main.py --cli --no-save        # don't store this run

python history.py               # last runs with all scores
python history.py --summary     # average / best score per activity
python history.py --hour surf   # average score by hour of day
python history.py --html        # output/history.html, opens it in the browser
python history.py --html --no-open   # create the page without opening the browser
```

## Data source and limitations

- Data comes from Open-Meteo model forecasts for a grid point, not from a
  buoy or station at a specific beach.
- Water clarity is not available from Open-Meteo, so swell height is used as
  a rough proxy for free diving.
- The scoring thresholds are heuristics that I tuned by hand. This tool is a
  learning project and **must not be used as a safety tool** – always check
  conditions yourself before going into the sea.

## Roadmap

- Unit tests (pytest) for the scoring engine
- Forecast for the next 24 hours
- Scheduled runs and charts of the stored history