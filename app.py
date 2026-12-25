"""Local web app: the routes and the server. Start it with: python main.py"""
import socket
import sqlite3
import webbrowser
from datetime import date
from threading import Timer

import requests
from flask import Flask, render_template, send_file, send_from_directory

from seaconditions.data_client import DataFetchError, get_conditions
from seaconditions.database import DB_PATH, store_run
from seaconditions.excel_export import build_excel
from seaconditions.history_report import build_history_html, load_history
from seaconditions.html_report import TEMPLATES_DIR, build_html
from seaconditions.scoring import score_all

HOST = "127.0.0.1"   # this computer only
PORT = 5000
URL = f"http://{HOST}:{PORT}/"
APP_NAME = "Haifa Marine Monitor"   # the title of home.html

BACK_LINK = '<a class="back" href="/">&larr; Home</a>'
EXPORT_LINK = '<a class="export" href="/export">Export to Excel</a>'
NOT_SAVED = '<p class="notice">This reading could not be saved to the database.</p>'

app = Flask(__name__, template_folder=str(TEMPLATES_DIR))


def message_page(title: str, text: str, status: int):
    return render_template("message.html", title=title, text=text), status


@app.get("/")
def home():
    return render_template("home.html")


def no_data_page():
    return message_page("No history yet",
                        "Open \"Current conditions\" once to store the first reading.", 200)


def database_error_page(exc: sqlite3.Error):
    app.logger.error("Reading the history failed: %s", exc)
    return message_page("Can't read the history",
                        "There is a problem with the database file.", 500)


@app.get("/current")
def current():
    """Fetch fresh data, save it and show the live report."""
    try:
        conditions = get_conditions()
    except DataFetchError as exc:
        app.logger.error("Fetching data failed: %s", exc)
        return message_page("Can't get the sea data right now",
                            "The weather service didn't answer as expected. Check your "
                            "internet connection and try again in a minute.", 502)
    scores = score_all(conditions)

    # A database problem shouldn't hide the report, so only add a notice
    top = BACK_LINK
    try:
        store_run(conditions, scores)   # skips a reading that is already saved
    except (sqlite3.Error, OSError) as exc:
        app.logger.error("Saving failed: %s", exc)
        top += NOT_SAVED
    return build_html(conditions, scores, top=top)


@app.get("/history")
def history():
    """Build the history report from the database."""
    try:
        data = load_history(DB_PATH) if DB_PATH.exists() else None
    except sqlite3.Error as exc:
        return database_error_page(exc)
    if data is None:
        return no_data_page()
    return build_history_html(data, top=BACK_LINK + EXPORT_LINK)


@app.get("/export")
def export():
    """Download the whole history as an Excel file, built in memory."""
    try:
        file = build_excel(DB_PATH) if DB_PATH.exists() else None
    except sqlite3.Error as exc:
        return database_error_page(exc)
    if file is None:
        return no_data_page()
    return send_file(file, as_attachment=True,
                     download_name=f"sea_history_{date.today():%Y-%m-%d}.xlsx")


@app.get('/<any("style.css", "history.css", "home.css"):filename>')
def stylesheet(filename: str):
    return send_from_directory(TEMPLATES_DIR, filename)


@app.errorhandler(404)
def not_found(_error):
    return message_page("Page not found", "This page doesn't exist.", 404)


@app.errorhandler(500)
def server_error(_error):
    # Flask has already written the details to the terminal
    return message_page("Something went wrong",
                        "The details are in the terminal window of the app.", 500)


def port_in_use() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex((HOST, PORT)) == 0


def already_running() -> bool:
    """True if the program on our port is this app (and not something else)."""
    try:
        return APP_NAME in requests.get(URL, timeout=2).text
    except requests.RequestException:
        return False


def run_app(open_browser: bool = True) -> int:
    """Start the server and open the home page. Called by main.py."""
    if port_in_use():
        if not already_running():
            print(f"Port {PORT} is used by another program. Close it and try again.")
            return 1
        print(f"The app is already running: {URL}")
        if open_browser:
            webbrowser.open(URL)
        return 0

    print(f"Sea conditions app: {URL}  (press Ctrl+C to stop)")
    if open_browser:
        # app.run() blocks, so the browser is opened a moment later from a timer
        Timer(1, webbrowser.open, [URL]).start()
    app.run(host=HOST, port=PORT, debug=False)
    return 0
