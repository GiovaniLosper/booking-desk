# Booking Desk

A booking and quote web app for a fictional photo and video studio. Clients get a live estimate and
request a date. The studio signs in, adjusts the quote, and approves or declines.

![Booking page](docs/booking.png)

## Features

- Live estimate, calculated on the server in whole cents
- Password-protected admin area
- One approved job per day, enforced by the database itself
- Approval or decline writes an email file for the client; nothing is actually sent
- Works on phones and in light and dark mode
- Python standard library and SQLite only: nothing to install

## Run it

```bash
python3 run.py
```

The booking page opens at http://127.0.0.1:8795 and the admin page is at `/admin`. A new admin
password is printed in the terminal on each run. To choose your own (8 characters or more), set
the `BOOKING_ADMIN_PASSWORD` environment variable.

Sample requests are added to an empty database. Use `--no-sample` to skip them, and delete
`data/bookings.db` to start over.

## Tests

```bash
python3 -m unittest
```

## Walkthrough

See [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) for screenshots, how it works and its limits.

## Credits

Built by Giovani Losper with Claude (Anthropic).
