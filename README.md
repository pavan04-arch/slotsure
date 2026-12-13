# SlotSure: Smart Appointment Booking with No-Show Reduction

Clinics, salons, counselling centres and sales teams booking site visits lose a lot of revenue when customers don't turn up. Staff also spend hours on reminder calls.
SlotSure lets customers book online, reminds them on WhatsApp, flags who is likely to miss their appointment and why, and refills freed slots from a waitlist.

![Today's schedule](SlotSure_today.png)

## What it does

**For customers**
- **Book an appointment:** pick a service, a person (or "any available"), a day and a free time. Booking takes under a minute, and the customer gets a booking code.
- **Waitlist:** if a day is full, customers join the waitlist and get a WhatsApp offer when a slot opens.
- **My booking:** with the booking code and the last 4 digits of their mobile, customers confirm, reschedule or cancel. No account needed.

**For staff**
- **Today's schedule:** the day's appointments with live status (Booked → Confirmed → Checked-in → Completed, or No-show / Cancelled). It lists high-risk customers to call first, with the reasons, flags overdue check-ins as no-shows, and shows waitlist offers for free slots.
- **Reminders:** day-before and 2-hour reminders that are due, riskiest first. **WhatsApp** opens the chat with the message ready (click-to-chat, no API or cost). One click marks the reminder sent or the booking confirmed.
- **Insights:** show-up rate, revenue lost to no-shows, chair time used, and what drives no-shows (confirmation, booking lead time, time of day, weekday). Also a check that the risk score works, and a list of repeat no-showers.
- **Setup:** business hours, slot length, open days, services and prices, staff, message templates, and sample data.

## The no-show risk score

Each upcoming booking gets a score from 0 to 100, with the reasons in plain words:

| Signal | Points |
|---|---|
| Has missed appointments before | 30 (+10 if more than once) |
| Not confirmed yet | 22 |
| Booked 2+ weeks ahead / 1–2 weeks ahead | 14 / 8 |
| First visit | 12 |
| Early-morning or evening slot | 7 |
| Monday appointment | 5 |

45 or more is **High**, 25–44 **Medium**, and below that **Low**. The Insights page checks the score against what actually happened. On the sample data, High-risk bookings were missed about **3× as often** as Low-risk ones.

## Run it on your computer

You need Python 3.10 or newer ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick **"Add Python to PATH"** during install.

```bash
cd slotsure
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Mac / Linux
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501. Go to **Setup → Load sample bookings** to try it with a made-up dental clinic, or enter your own business, services and staff.

## Online demo (Streamlit Community Cloud)

1. Upload this folder to a public GitHub repository.
2. At share.streamlit.io: **Create app → Deploy a public app from GitHub**, with main file `app.py` and Python 3.12.
3. Under **Advanced settings → Secrets**, add:
   ```
   DEMO_MODE = "true"
   ```

Demo mode loads fresh sample bookings every day, so the schedule always has appointments, and the Setup page is read-only.

## Files

| File | What it does |
|---|---|
| `app.py` | Page navigation and demo mode |
| `store.py` | Database: settings, services, staff, customers, bookings, free slots, waitlist, sample data |
| `risk.py` | No-show risk score with reasons |
| `ui.py` | Shared helpers (date and time pickers, money format) |
| `views/` | Book an appointment, My booking, Today's schedule, Reminders, Insights, Setup |

## Ideas to extend it

- Automatic WhatsApp or SMS reminders through a WhatsApp Business API provider, using the same message templates
- Deposits for customers with repeat no-shows, through a payment link
- Staff login, and calendar sync with Google or Outlook
- Postgres in place of SQLite when hosting for a real business
