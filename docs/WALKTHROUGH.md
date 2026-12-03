# Booking Desk walkthrough

All names, prices and bookings are made up.

## 1. A client asks for a quote

They pick a service, date, hours and extras. The estimate updates as they go.

![Booking page](booking.png)

On sending, they get a reference number. A request is not yet a booking.

![Request sent](request-sent.png)

## 2. The studio signs in

![Sign in](sign-in.png)

## 3. Review and decide

Waiting requests are listed first. The studio can change the quote, add a message, then approve or
decline. Either choice writes an `.eml` file to `outbox/`.

![Admin](admin.png)

## 4. Date clashes

Only one job can be approved per day. Other requests for that day are flagged and cannot be
approved, and new clients cannot choose it.

![Date clash](date-clash.png)

## 5. Dark mode and phones

![Dark mode](dark.png)

<img src="mobile.png" alt="Phone view" width="320">

## How it works

| Part | File |
|---|---|
| Prices, rules and database | `booking/core.py` |
| Web server and sign-in | `booking/server.py` |
| Client and admin pages | `web/` |
| Tests | `tests/test_booking.py` |

Security measures in the demo:

- The password is hashed with scrypt, and sign-in pauses for a minute after five wrong attempts
- The session cookie is `HttpOnly` and `SameSite=Strict`, and lasts eight hours
- The server only listens on this computer, checks the Host header and accepts only JSON posts
- Client text is displayed as text, never as HTML

## What it does not do

- It is not ready to put on the internet: no HTTPS, a single admin account, and sessions end on restart
- It does not send email or take payment
- It books whole days only
- The five-attempt pause applies to everyone at once, which suits a local demo only
- A live version would need proper hosting, spam protection and a privacy notice
