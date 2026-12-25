"""Entry point of the project.

    python main.py            open the web app (home page) in the browser
    python main.py --cli      terminal report + output/report.html, without the web app
"""
import argparse
import sqlite3
import sys

from seaconditions.data_client import DataFetchError, get_conditions
from seaconditions.database import store_run
from seaconditions.html_report import save_html
from seaconditions.report import print_report
from seaconditions.scoring import score_all


def web_app(open_browser: bool) -> int:
    # Imported here so that --cli also works without Flask and openpyxl
    try:
        from app import run_app
    except ModuleNotFoundError as exc:
        if exc.name not in ("flask", "openpyxl"):
            raise
        print(f"{exc.name} is not installed. Run: pip install -r requirements.txt")
        return 1
    return run_app(open_browser)


def cli_report(args: argparse.Namespace) -> int:
    print("Fetching data...")
    try:
        conditions = get_conditions()
    except DataFetchError as exc:
        print(f"Error: {exc}")
        return 1

    scores = score_all(conditions)
    print_report(conditions, scores)

    if not args.no_save:
        try:
            saved, removed = store_run(conditions, scores)
            if saved:
                print("Saved to database.")
            else:
                print("This reading is already in the database - skipped.")
            if removed:
                print(f"Removed {removed} old readings.")
        except sqlite3.Error as exc:
            print(f"Database error: {exc}")

    if not args.no_html:
        print("Creating HTML report...")
        path = save_html(conditions, scores,
                         open_browser=not args.no_open, theme=args.theme)
        print(f"HTML report saved: {path}")
    return 0


def main() -> int:
    # Make sure the Windows console can print the bar characters
    sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser()
    parser.add_argument("--no-open", action="store_true",
                        help="don't open the browser automatically")
    parser.add_argument("--cli", action="store_true",
                        help="terminal report instead of the web app")
    cli = parser.add_argument_group("options for --cli")
    cli.add_argument("--no-html", action="store_true",
                     help="terminal report only, don't create output/report.html")
    cli.add_argument("--theme", choices=["day", "sunset", "night"],
                     help="force a background theme (default: based on time of day)")
    cli.add_argument("--no-save", action="store_true",
                     help="don't store this run in the database")
    args = parser.parse_args()

    if args.cli:
        return cli_report(args)
    if args.no_html or args.theme or args.no_save:
        parser.error("--no-html, --theme and --no-save only work together with --cli")
    return web_app(open_browser=not args.no_open)


if __name__ == "__main__":
    sys.exit(main())
