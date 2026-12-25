"""Local web app: the main way to use the project.

    python app.py              start the server and open the browser
    python app.py --no-open    start the server only
"""
import argparse
import socket
import sqlite3
import sys
import webbrowser
from threading import Timer

from flask import Flask, render_template, send_from_directory

from seaconditions.data_client import DataFetchError, get_conditions
from seaconditions.database import DB_PATH, prune_old, save_run
from seaconditions.history_report import build_history_html, load_history
from seaconditions.html_report import TEMPLATES_DIR, build_html
from seaconditions.scoring import score_all

HOST = "127.0.0.1"   # this computer only
PORT = 5000

BACK_LINK = '<a class="back" href="/">&larr; Home</a>'
NOT_SAVED = '<p class="notice">This reading could not be saved to the database.</p>'

app = Flask(__name__, template_folder=str(TEMPLATES_DIR))


def message_page(title: str, text: str, status: int):
    return render_template("message.html", title=title, text=text), status


@app.get("/")
def home():
    return render_template("home.html")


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
        save_run(conditions, scores)   # skips a reading that is already saved
        prune_old()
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
        app.logger.error("Reading the history failed: %s", exc)
        return message_page("Can't read the history",
                            "There is a problem with the database file.", 500)
    if data is None:
        return message_page("No history yet",
                            "Open \"Current conditions\" once to store the first reading.", 200)
    return build_history_html(data, top=BACK_LINK)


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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-open", action="store_true",
                        help="don't open the browser automatically")
    args = parser.parse_args()

    url = f"http://{HOST}:{PORT}/"
    if port_in_use():
        print(f"Port {PORT} is already in use. If the app is already running, open {url}")
        return 1

    print(f"Sea conditions app: {url}  (press Ctrl+C to stop)")
    if not args.no_open:
        # app.run() blocks, so the browser is opened a moment later from a timer
        Timer(1, webbrowser.open, [url]).start()
    app.run(host=HOST, port=PORT, debug=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
