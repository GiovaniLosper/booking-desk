#!/usr/bin/env python3
"""Start the Booking Desk demo: python3 run.py"""
import argparse
import os
import secrets
import webbrowser
from pathlib import Path

from booking.core import Desk
from booking.server import Auth, make_server

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="Take booking requests and approve quotes.")
    parser.add_argument("--port", type=int, default=8795)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "bookings.db")
    parser.add_argument("--outbox", type=Path, default=ROOT / "outbox")
    parser.add_argument("--no-sample", action="store_true", help="start with an empty database")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    password = os.environ.get("BOOKING_ADMIN_PASSWORD") or secrets.token_urlsafe(9)
    if len(password) < 8:
        raise SystemExit("BOOKING_ADMIN_PASSWORD must be at least 8 characters")
    args.db.parent.mkdir(parents=True, exist_ok=True)
    desk = Desk(args.db, args.outbox)
    if not args.no_sample:
        desk.seed()
    server = make_server(desk, Auth(password), args.port)
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"Booking page:  {url}\nAdmin page:    {url}/admin")
    if "BOOKING_ADMIN_PASSWORD" not in os.environ:
        print(f"Admin password for this run: {password}")
    print("Ctrl+C to stop")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
