"""Pricing, bookings and quotes for a fictional studio. SQLite storage."""
import re
import sqlite3
import uuid
from datetime import date, timedelta
from email.message import EmailMessage
from pathlib import Path

# Prices are in cents so that no arithmetic is done with floating point.
SERVICES = {
    "product": {"name": "Product photography", "blurb": "Clean shots for a shop or catalogue.",
                "base": 150000, "hourly": 65000, "min": 2, "max": 8},
    "event": {"name": "Event coverage", "blurb": "Photos from a launch, function or party.",
              "base": 220000, "hourly": 80000, "min": 3, "max": 10},
    "video": {"name": "Short promo video", "blurb": "Filming and a one minute edit.",
              "base": 480000, "hourly": 95000, "min": 4, "max": 10},
}
EXTRAS = {
    "rush": {"name": "Delivery within 48 hours", "price": 120000},
    "drone": {"name": "Drone footage", "price": 180000},
    "retouch": {"name": "Advanced retouching", "price": 90000},
}
EMAIL = re.compile(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+")
MAX_PENDING = 200


def money(cents):
    return f"R {cents // 100:,}.{cents % 100:02d}".replace(",", " ")


def estimate(service, hours, extras):
    if service not in SERVICES:
        raise ValueError("Choose a service")
    item = SERVICES[service]
    if type(hours) is not int or not item["min"] <= hours <= item["max"]:
        raise ValueError(f"{item['name']} takes {item['min']} to {item['max']} hours")
    if not isinstance(extras, list) or any(e not in EXTRAS for e in extras):
        raise ValueError("Unknown extra")
    lines = [[f"{item['name']} setup", item["base"]],
             [f"{hours} hours at {money(item['hourly'])}", hours * item["hourly"]]]
    lines += [[EXTRAS[e]["name"], EXTRAS[e]["price"]] for e in EXTRAS if e in extras]
    return {"lines": lines, "total": sum(amount for _, amount in lines)}


def clean(value, label, limit, required=True):
    if not isinstance(value, str):
        raise ValueError(f"{label} must be text")
    value = value.strip()
    if required and not value:
        raise ValueError(f"{label} is required")
    if len(value) > limit:
        raise ValueError(f"{label} is too long")
    return value


class Desk:
    def __init__(self, db_path, outbox, today=date.today):
        self.outbox, self.today = Path(outbox), today
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY, name TEXT, email TEXT, service TEXT, day TEXT,
            hours INTEGER, extras TEXT, notes TEXT, estimate INTEGER, quote INTEGER,
            message TEXT DEFAULT '', status TEXT DEFAULT 'pending')""")
        # The database enforces one approved job per day, whatever the code does.
        self.db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_job_per_day
            ON bookings(day) WHERE status = 'approved'""")
        self.db.commit()

    def booked_days(self):
        rows = self.db.execute("SELECT day FROM bookings WHERE status='approved' ORDER BY day")
        return [r["day"] for r in rows]

    def catalogue(self):
        today = self.today()
        return {"services": SERVICES, "extras": EXTRAS, "booked": self.booked_days(),
                "first": (today + timedelta(days=2)).isoformat(),
                "last": (today + timedelta(days=180)).isoformat()}

    def request(self, name, email, service, day, hours, extras, notes=""):
        name = clean(name, "Name", 80)
        email = clean(email, "Email", 120)
        notes = clean(notes, "Notes", 1000, required=False)
        if any(c in name + email for c in "\r\n"):
            raise ValueError("Name and email must be on one line")
        if not EMAIL.fullmatch(email):
            raise ValueError("Enter a valid email address")
        total = estimate(service, hours, extras)["total"]
        try:
            wanted = date.fromisoformat(day)
        except (ValueError, TypeError):
            raise ValueError("Choose a date") from None
        window = self.catalogue()
        if not window["first"] <= wanted.isoformat() <= window["last"]:
            raise ValueError("Choose a date from two days to six months ahead")
        if wanted.isoformat() in window["booked"]:
            raise ValueError("That date is already booked")
        pending = self.db.execute("SELECT COUNT(*) FROM bookings WHERE status='pending'").fetchone()[0]
        if pending >= MAX_PENDING:
            raise ValueError("The request list is full. Try again later")
        cursor = self.db.execute(
            "INSERT INTO bookings (name,email,service,day,hours,extras,notes,estimate,quote)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (name, email, service, wanted.isoformat(), hours,
             ",".join(e for e in EXTRAS if e in extras), notes, total, total))
        self.db.commit()
        return {"reference": f"BK-{cursor.lastrowid:04d}", "total": total}

    def all(self):
        rows = self.db.execute("SELECT * FROM bookings ORDER BY status != 'pending', day, id")
        result = []
        for row in rows:
            b = dict(row)
            b["extras"] = [e for e in b["extras"].split(",") if e]
            b["reference"] = f"BK-{b['id']:04d}"
            b["service_name"] = SERVICES[b["service"]]["name"]
            b["lines"] = estimate(b["service"], b["hours"], b["extras"])["lines"]
            b["clash"] = b["status"] == "pending" and b["day"] in self.booked_days()
            result.append(b)
        return result

    def _get(self, booking_id):
        for booking in self.all():
            if booking["id"] == booking_id:
                return booking
        raise ValueError("Booking not found")

    def decide(self, booking_id, approve, quote=None, message=""):
        booking = self._get(booking_id)
        if booking["status"] != "pending":
            raise ValueError("This request has already been decided")
        message = clean(message, "Message", 1000, required=False)
        quote = booking["quote"] if quote is None else quote
        if type(quote) is not int or not 0 < quote <= 100_000_000:
            raise ValueError("Enter a quote above zero")
        if approve and booking["clash"]:
            raise ValueError("Another job is already approved for that date")
        status = "approved" if approve else "declined"
        mail = EmailMessage()
        mail["To"] = booking["email"]
        mail["From"] = "bookings@studio.example"
        mail["Subject"] = f"{booking['reference']}: your booking request was {status}"
        body = [f"Hi {booking['name']},", ""]
        if approve:
            body += [f"Your {booking['service_name'].lower()} booking on {booking['day']} is approved.",
                     f"Quote: {money(quote)}"]
        else:
            body += [f"We are not able to take the booking on {booking['day']}."]
        if message:
            body += ["", message]
        mail.set_content("\n".join(body + ["", "Regards,", "The studio"]))
        # Write the email first; the status only changes if that succeeds.
        self.outbox.mkdir(parents=True, exist_ok=True)
        path = self.outbox / f"{booking['reference']}-{uuid.uuid4().hex[:6]}.eml"
        path.write_bytes(bytes(mail))
        self.db.execute("UPDATE bookings SET status=?, quote=?, message=? WHERE id=?",
                        (status, quote, message, booking_id))
        self.db.commit()

    def seed(self):
        if self.db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]:
            return
        day = lambda n: (self.today() + timedelta(days=n)).isoformat()
        self.request("Aisha Patel", "aisha@patel.example", "product", day(6), 4, ["retouch"],
                     "About 30 items, white background.")
        self.request("Johan van Wyk", "johan@vanwyk.example", "event", day(12), 5, [],
                     "Shop opening in the afternoon.")
        self.request("Refilwe Dlamini", "refilwe@dlamini.example", "video", day(20), 6,
                     ["drone", "rush"], "Promo for a new sports field.")
        self.request("Zanele Khumalo", "zanele@khumalo.example", "product", day(9), 2, [])
        self.request("Daniel Okafor", "daniel@okafor.example", "event", day(9), 3, [])
        self.decide(5, True, message="See you there.")
