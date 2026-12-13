"""Small shared helpers for the pages."""
from datetime import date, timedelta

import streamlit as st

import store

RISK_ICON = {"High": "● High", "Medium": "● Medium", "Low": "● Low"}
BADGE = {"High": ("#FFE9E5", "#C2412D"), "Medium": ("#FFF4DD", "#A86400"), "Low": ("#E3F5EE", "#0E7C61")}

CSS = """<style>
.block-container{padding-top:1.4rem;max-width:1240px}
.hero{background:radial-gradient(120% 140% at 100% 0%,#14A07C 0%,#0E7C61 45%,#08523F 100%);
  color:#fff;border-radius:22px;padding:30px 34px;margin:4px 0 22px;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;right:-60px;top:-60px;width:240px;height:240px;border-radius:50%;
  background:rgba(255,255,255,.07)}
.hero .eyebrow{font:600 13px 'DM Sans',sans-serif;opacity:.85;margin-bottom:6px}
.hero h1{color:#fff;font-size:2.3rem;margin:0;padding:0;line-height:1.1}
.hero p{margin:8px 0 0;opacity:.9;font-size:1.02rem;max-width:46em}
[data-testid="stMetric"]{background:#F2F7F5;border-radius:18px;padding:16px 18px}
[data-testid="stMetricLabel"] p{color:#4B635B;font-weight:600;font-size:.85rem}
[data-testid="stMetricValue"]{font-size:1.9rem;letter-spacing:-.02em;color:#0B1F1A}
.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.78rem;font-weight:700}
.slotcard{border:1px solid #DCEAE4;border-radius:16px;padding:12px 16px;margin-bottom:8px;background:#fff}
h2,h3{letter-spacing:-.02em}
</style>"""


def hero(title, subtitle="", eyebrow=""):
    st.markdown(f'<div class="hero">{f"<div class=eyebrow>{eyebrow}</div>" if eyebrow else ""}'
                f'<h1>{title}</h1>{f"<p>{subtitle}</p>" if subtitle else ""}</div>', unsafe_allow_html=True)


def badge(level):
    bg, fg = BADGE.get(level, ("#EEF2F1", "#4B635B"))
    return f'<span class="badge" style="background:{bg};color:{fg}">{level} risk</span>'


def money(x, cur=None):
    cur = cur or store.settings().get("currency", "₹")
    if cur == "₹" and abs(x) >= 1e7:
        return f"₹{x / 1e7:.2f} Cr"
    if cur == "₹" and abs(x) >= 1e5:
        return f"₹{x / 1e5:.2f} L"
    if abs(x) >= 1e6:
        return f"{cur}{x / 1e6:.2f}M"
    return f"{cur}{x:,.0f}"


def when(dt):
    return dt.strftime("%a %d %b, %I:%M %p").replace(" 0", " ")


def day_label(d: date, today: date):
    if d == today:
        return "Today"
    if d == today + timedelta(days=1):
        return "Tomorrow"
    return d.strftime("%a %d %b")


def open_days_ahead(n=14):
    cfg = store.settings()
    today = store.now().date()
    days = [today + timedelta(days=i) for i in range(n + 7)]
    return [d for d in days if store.is_open(d, cfg)][:n]


def pick_slot(service_id, staff_id, key, ignore_booking=None):
    """Date pills, then time pills. Returns (start, staff_id, staff_name, day) or (None,…, day)."""
    today = store.now().date()
    days = open_days_ahead(14)
    if not days:
        st.warning("No opening days are set up yet.")
        return None, None, None, None
    labels = {day_label(d, today): d for d in days}
    # start on the first day that still has free times
    first = next((l for l, d in labels.items() if store.free_slots(d, service_id, staff_id, ignore_booking)), list(labels)[0])
    pick = st.pills("Date", list(labels), default=first, key=f"{key}_day_{service_id}_{staff_id}")
    day = labels.get(pick or first)
    slots = store.free_slots(day, service_id, staff_id, ignore_booking=ignore_booking)
    if not slots:
        return None, None, None, day
    groups = {"Morning": [], "Afternoon": [], "Evening": []}
    for t, sid, sname in slots:
        g = "Morning" if t.hour < 12 else "Afternoon" if t.hour < 16 else "Evening"
        groups[g].append((t, sid, sname))
    chosen = None
    for g, items in groups.items():
        if not items:
            continue
        opts = {t.strftime("%I:%M %p").lstrip("0"): (t, sid, sname) for t, sid, sname in items}
        p = st.pills(g, list(opts), key=f"{key}_{day}_{g}")
        if p:
            chosen = opts[p]
    if chosen is None:
        return None, None, None, day
    return chosen[0], chosen[1], chosen[2], day
