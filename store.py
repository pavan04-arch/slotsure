"""SlotSure data layer: one SQLite file holds services, staff, customers, bookings and the waitlist.
All times are stored as the business's local time, 'YYYY-MM-DD HH:MM'."""
import os
import random
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

DB_PATH = os.getenv("SLOTSURE_DB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "slotsure.db")
FMT = "%Y-%m-%d %H:%M"
ACTIVE = ("Booked", "Confirmed", "Checked-in")          # statuses that hold a slot
STATUSES = ["Booked", "Confirmed", "Checked-in", "Completed", "No-show", "Cancelled"]

DEFAULT_SETTINGS = {
    "business_name": "BrightSmile Dental Clinic",
    "open": "09:00", "close": "18:00", "slot_minutes": "30",
    "open_days": "0,1,2,3,4,5,6",                        # Mon=0 … Sun=6
    "timezone": "Asia/Kolkata", "currency": "₹", "country_code": "91",
    "msg_24h": "Hi {name}, reminder of your {service} at {business} tomorrow, {when}. "
               "Reply YES to confirm, or use code {code} to reschedule.",
    "msg_2h": "Hi {name}, see you at {time} today for your {service} at {business}. "
              "Running late or can't make it? Reply here so we can help.",
    "msg_waitlist": "Hi {name}, a slot just opened at {business}: {service} on {when}. "
                    "Reply YES within 30 minutes to take it.",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS services (id INTEGER PRIMARY KEY, name TEXT UNIQUE, minutes INTEGER, price REAL, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS staff (id INTEGER PRIMARY KEY, name TEXT UNIQUE, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS customers (id INTEGER PRIMARY KEY, name TEXT, phone TEXT UNIQUE, created TEXT);
CREATE TABLE IF NOT EXISTS bookings (
  id INTEGER PRIMARY KEY, code TEXT UNIQUE, customer_id INTEGER, service_id INTEGER, staff_id INTEGER,
  start TEXT, end TEXT, status TEXT, created_at TEXT, confirmed_at TEXT,
  reminder_24 TEXT, reminder_2 TEXT, source TEXT, notes TEXT, sample INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_b_start ON bookings(start);
CREATE TABLE IF NOT EXISTS waitlist (
  id INTEGER PRIMARY KEY, name TEXT, phone TEXT, service_id INTEGER, day TEXT,
  created_at TEXT, status TEXT DEFAULT 'Waiting', sample INTEGER DEFAULT 0);
"""


@contextmanager
def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init():
    with db() as c:
        c.executescript(SCHEMA)
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings VALUES (?,?)", (k, v))


def q(sql, params=()):
    with db() as c:
        return pd.read_sql_query(sql, c, params=params)


# ------------------------------------------------------------------ settings
def settings():
    with db() as c:
        return {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings")}


def save_settings(d):
    with db() as c:
        for k, v in d.items():
            c.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (k, str(v)))


def now():
    """Current time in the business's time zone (naive, minute precision)."""
    tz = settings().get("timezone", "Asia/Kolkata")
    try:
        n = datetime.now(ZoneInfo(tz))
    except Exception:
        n = datetime.now()
    return n.replace(tzinfo=None, second=0, microsecond=0)


def phone_clean(p, cc=None):
    digits = "".join(ch for ch in str(p or "") if ch.isdigit())
    cc = cc or settings().get("country_code", "91")
    if len(digits) == 10:  # local number → add country code
        digits = cc + digits
    return digits


def wa_link(phone, text):
    from urllib.parse import quote
    return f"https://wa.me/{phone_clean(phone)}?text={quote(text)}"


# ------------------------------------------------------------------ services / staff
def services(active_only=True):
    return q("SELECT * FROM services" + (" WHERE active=1" if active_only else "") + " ORDER BY name")


def staff(active_only=True):
    return q("SELECT * FROM staff" + (" WHERE active=1" if active_only else "") + " ORDER BY name")


def save_services(df):
    with db() as c:
        c.execute("UPDATE services SET active=0")
        for r in df.itertuples():
            if not str(r.name or "").strip():
                continue
            c.execute("INSERT INTO services(name, minutes, price, active) VALUES (?,?,?,1) "
                      "ON CONFLICT(name) DO UPDATE SET minutes=excluded.minutes, price=excluded.price, active=1",
                      (r.name.strip(), int(r.minutes or 30), float(r.price or 0)))


def save_staff(names):
    with db() as c:
        c.execute("UPDATE staff SET active=0")
        for n in names:
            if n.strip():
                c.execute("INSERT INTO staff(name, active) VALUES (?,1) ON CONFLICT(name) DO UPDATE SET active=1",
                          (n.strip(),))


# ------------------------------------------------------------------ availability
def is_open(day: date, s=None):
    s = s or settings()
    return str(day.weekday()) in s["open_days"].split(",")


def free_slots(day: date, service_id: int, staff_id=None, ignore_booking=None):
    """List of (start_datetime, staff_id, staff_name) that are free for this service."""
    s = settings()
    if not is_open(day, s):
        return []
    svc = q("SELECT minutes FROM services WHERE id=?", (service_id,))
    if svc.empty:
        return []
    dur = int(svc.minutes[0])
    step = int(s["slot_minutes"])
    open_t = datetime.combine(day, time.fromisoformat(s["open"]))
    close_t = datetime.combine(day, time.fromisoformat(s["close"]))
    people = staff()
    if staff_id:
        people = people[people.id == staff_id]
    busy = q(f"SELECT staff_id, start, end, id FROM bookings WHERE substr(start,1,10)=? "
             f"AND status IN {ACTIVE}", (day.isoformat(),))
    if ignore_booking:
        busy = busy[busy.id != ignore_booking]
    busy["s"] = pd.to_datetime(busy["start"])
    busy["e"] = pd.to_datetime(busy["end"])
    cutoff = now() + timedelta(minutes=30)  # no booking for a slot starting within 30 minutes
    out = []
    t = open_t
    while t + timedelta(minutes=dur) <= close_t:
        if t >= cutoff:
            end = t + timedelta(minutes=dur)
            for p in people.itertuples():
                b = busy[busy.staff_id == p.id]
                if not ((b.s < end) & (b.e > t)).any():
                    out.append((t, int(p.id), p.name))
                    if not staff_id:
                        break  # "any staff": one free person is enough for this time
        t += timedelta(minutes=step)
    return out


# ------------------------------------------------------------------ customers & bookings
def get_or_create_customer(c, name, phone):
    ph = phone_clean(phone)
    row = c.execute("SELECT id FROM customers WHERE phone=?", (ph,)).fetchone()
    if row:
        if name:
            c.execute("UPDATE customers SET name=? WHERE id=?", (name.strip(), row["id"]))
        return row["id"]
    cur = c.execute("INSERT INTO customers(name, phone, created) VALUES (?,?,?)",
                    (name.strip() or "Customer", ph, now().strftime(FMT)))
    return cur.lastrowid


def new_code(c):
    while True:
        code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
        if not c.execute("SELECT 1 FROM bookings WHERE code=?", (code,)).fetchone():
            return code


def create_booking(name, phone, service_id, staff_id, start: datetime, source="Online", notes=""):
    """Books a slot if it is still free. Returns (code, error)."""
    if len(phone_clean(phone)) < 10:
        return None, "Please enter a valid mobile number."
    free = {(t, sid) for t, sid, _ in free_slots(start.date(), service_id, staff_id)}
    if (start, staff_id) not in free:
        return None, "Sorry, that slot was just taken. Please pick another time."
    dur = int(q("SELECT minutes FROM services WHERE id=?", (service_id,)).minutes[0])
    with db() as c:
        cid = get_or_create_customer(c, name, phone)
        code = new_code(c)
        c.execute("INSERT INTO bookings(code, customer_id, service_id, staff_id, start, end, status, created_at, source, notes)"
                  " VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (code, cid, service_id, staff_id, start.strftime(FMT),
                   (start + timedelta(minutes=dur)).strftime(FMT), "Booked", now().strftime(FMT), source, notes))
    return code, None


def find_booking(code, phone_last4=None):
    df = bookings_df(where="b.code=?", params=(code.strip().upper(),))
    if df.empty:
        return None
    r = df.iloc[0]
    if phone_last4 and not str(r.phone).endswith(phone_last4.strip()):
        return None
    return r


def set_status(booking_id, status):
    with db() as c:
        extra = ", confirmed_at=?" if status == "Confirmed" else ""
        params = (status, now().strftime(FMT), booking_id) if extra else (status, booking_id)
        c.execute(f"UPDATE bookings SET status=?{extra} WHERE id=?", params)


def reschedule(booking_id, new_start: datetime, staff_id):
    b = q("SELECT service_id FROM bookings WHERE id=?", (booking_id,))
    sid = int(b.service_id[0])
    free = {(t, s) for t, s, _ in free_slots(new_start.date(), sid, staff_id, ignore_booking=booking_id)}
    if (new_start, staff_id) not in free:
        return "Sorry, that slot was just taken. Please pick another time."
    dur = int(q("SELECT minutes FROM services WHERE id=?", (sid,)).minutes[0])
    with db() as c:
        c.execute("UPDATE bookings SET start=?, end=?, staff_id=?, status='Confirmed', confirmed_at=?, "
                  "reminder_24=NULL, reminder_2=NULL WHERE id=?",
                  (new_start.strftime(FMT), (new_start + timedelta(minutes=dur)).strftime(FMT), staff_id,
                   now().strftime(FMT), booking_id))
    return None


def mark_reminder(booking_id, which):
    col = "reminder_24" if which == "24h" else "reminder_2"
    with db() as c:
        c.execute(f"UPDATE bookings SET {col}=? WHERE id=?", (now().strftime(FMT), booking_id))


def bookings_df(where="1=1", params=()):
    df = q(f"""SELECT b.*, c.name AS customer, c.phone, s.name AS service, s.price, s.minutes,
                      st.name AS staff
               FROM bookings b JOIN customers c ON c.id=b.customer_id
               JOIN services s ON s.id=b.service_id LEFT JOIN staff st ON st.id=b.staff_id
               WHERE {where} ORDER BY b.start""", params)
    for col in ["start", "end", "created_at", "confirmed_at"]:
        df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def customer_history():
    """Per customer: past visits that happened and past no-shows (for the risk score)."""
    return q("""SELECT customer_id,
                       SUM(CASE WHEN status IN ('Completed','Checked-in') THEN 1 ELSE 0 END) AS visits,
                       SUM(CASE WHEN status='No-show' THEN 1 ELSE 0 END) AS no_shows
                FROM bookings GROUP BY customer_id""")


def mark_overdue_no_shows(grace_minutes=15):
    """Bookings whose start passed more than the grace period ago and never checked in."""
    cutoff = (now() - timedelta(minutes=grace_minutes)).strftime(FMT)
    with db() as c:
        cur = c.execute("UPDATE bookings SET status='No-show' WHERE status IN ('Booked','Confirmed') AND start < ?",
                        (cutoff,))
        return cur.rowcount


# ------------------------------------------------------------------ waitlist
def add_waitlist(name, phone, service_id, day: date):
    if len(phone_clean(phone)) < 10:
        return "Please enter a valid mobile number."
    with db() as c:
        c.execute("INSERT INTO waitlist(name, phone, service_id, day, created_at) VALUES (?,?,?,?,?)",
                  (name.strip() or "Customer", phone_clean(phone), service_id, day.isoformat(), now().strftime(FMT)))
    return None


def waitlist_df(day=None):
    sql = """SELECT w.*, s.name AS service FROM waitlist w JOIN services s ON s.id=w.service_id
             WHERE w.status='Waiting'""" + (" AND w.day=?" if day else "") + " ORDER BY w.created_at"
    return q(sql, (day.isoformat(),) if day else ())


def close_waitlist(wid, status="Offered"):
    with db() as c:
        c.execute("UPDATE waitlist SET status=? WHERE id=?", (status, wid))


# ------------------------------------------------------------------ sample data
SAMPLE_SERVICES = [("Consultation", 30, 500), ("Teeth cleaning", 30, 1200), ("Filling", 60, 2500),
                   ("Root canal", 90, 7000), ("Teeth whitening", 60, 6000), ("Braces check-up", 30, 800)]
SAMPLE_STAFF = ["Dr. Ananya Rao", "Dr. Imran Shaikh", "Dr. Meera Iyer"]
FIRST = ["Ravi", "Neha", "Arjun", "Sara", "Kiran", "Priya", "Rahul", "Fatima", "Vikram", "Divya", "Ahmed",
         "Sneha", "Karthik", "Ayesha", "Rohit", "Lakshmi", "Suresh", "Pooja", "Imran", "Anil", "Meena", "Varun"]
LAST = ["Reddy", "Sharma", "Khan", "Iyer", "Patel", "Nair", "Gupta", "Das", "Rao", "Menon", "Verma", "Joseph"]


def has_data():
    return int(q("SELECT COUNT(*) n FROM bookings").n[0]) > 0


def load_sample(days_back=75, days_ahead=10, seed=5):
    """Realistic bookings for a dental clinic. No-shows follow believable patterns: unconfirmed,
    booked far ahead, first visits, early/late slots, Mondays, and repeat no-showers."""
    rng = random.Random(seed)
    if services().empty:
        with db() as c:
            for n, m, p in SAMPLE_SERVICES:
                c.execute("INSERT OR IGNORE INTO services(name, minutes, price) VALUES (?,?,?)", (n, m, p))
    if staff().empty:
        save_staff(SAMPLE_STAFF)
    s = settings()
    svc, people = services(), staff()
    today = now().date()
    # customers, some of them habitual no-showers
    custs = []
    with db() as c:
        for i in range(260):
            ph = f"{s['country_code']}9{rng.randint(100000000, 999999999)}"
            nm = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            cur = c.execute("INSERT OR IGNORE INTO customers(name, phone, created) VALUES (?,?,?)",
                            (nm, ph, (today - timedelta(days=days_back + 30)).isoformat() + " 09:00"))
            if cur.lastrowid:
                custs.append((cur.lastrowid, rng.random() < 0.12))  # 12% are unreliable
    seen = set()
    open_t, close_t, step = time.fromisoformat(s["open"]), time.fromisoformat(s["close"]), int(s["slot_minutes"])
    with db() as c:
        for d in range(-days_back, days_ahead + 1):
            day = today + timedelta(days=d)
            if not is_open(day, s):
                continue
            busy = {p: [] for p in people.id}
            fill = rng.uniform(0.55, 0.85) * (0.6 if d > 3 else 1.0)
            t = datetime.combine(day, open_t)
            while t < datetime.combine(day, close_t):
                for p in people.itertuples():
                    if rng.random() > fill / 2.2:
                        continue
                    v = svc.iloc[rng.choices(range(len(svc)), weights=[30, 25, 15, 8, 7, 15])[0]]
                    end = t + timedelta(minutes=int(v.minutes))
                    if end > datetime.combine(day, close_t) or any(a < end and b > t for a, b in busy[p.id]):
                        continue
                    busy[p.id].append((t, end))
                    cid, unreliable = rng.choice(custs)
                    lead = rng.choice([0, 1, 1, 2, 3, 5, 7, 10, 14, 21])
                    created = datetime.combine(day - timedelta(days=lead), time(rng.randint(8, 21), 0))
                    first = cid not in seen
                    seen.add(cid)
                    confirmed = rng.random() < (0.45 if unreliable else 0.68)
                    p_ns = 0.04 + 0.05 * (lead >= 7) + 0.05 * (lead >= 14) + 0.06 * first \
                        + 0.07 * (not confirmed) + 0.25 * unreliable + 0.04 * (t.hour < 10 or t.hour >= 17) \
                        + 0.03 * (day.weekday() == 0)
                    past = end < now()
                    if past:
                        r = rng.random()
                        status = "Cancelled" if r < 0.06 else "No-show" if r < 0.06 + p_ns else "Completed"
                    else:
                        status = "Confirmed" if confirmed and d <= 2 else "Booked"
                    r24 = (datetime.combine(day - timedelta(days=1), time(10, 0))).strftime(FMT) \
                        if past and lead >= 1 else None
                    conf_at = (created + timedelta(hours=rng.randint(1, 30))).strftime(FMT) \
                        if confirmed and status != "Cancelled" and (past or status == "Confirmed") else None
                    c.execute("INSERT INTO bookings(code, customer_id, service_id, staff_id, start, end, status, "
                              "created_at, confirmed_at, reminder_24, source, sample) VALUES (?,?,?,?,?,?,?,?,?,?,?,1)",
                              (new_code(c), cid, int(v.id), int(p.id), t.strftime(FMT), end.strftime(FMT), status,
                               created.strftime(FMT), conf_at, r24, rng.choice(["Online", "Online", "Phone", "Walk-in"])))
                t += timedelta(minutes=step)
        for i in range(4):
            day = today + timedelta(days=rng.randint(0, 3))
            c.execute("INSERT INTO waitlist(name, phone, service_id, day, created_at, sample) VALUES (?,?,?,?,?,1)",
                      (f"{rng.choice(FIRST)} {rng.choice(LAST)}", f"{s['country_code']}9{rng.randint(100000000, 999999999)}",
                       int(svc.id.iloc[rng.randrange(len(svc))]), day.isoformat(), now().strftime(FMT)))


def clear_all():
    with db() as c:
        for t in ["bookings", "waitlist", "customers"]:
            c.execute(f"DELETE FROM {t}")
