"""SlotSure: smart appointment booking with no-show reduction.
Run:  streamlit run app.py
"""
import os

import streamlit as st

import store


def env(name, default=""):
    try:
        return st.secrets.get(name, os.getenv(name, default))
    except Exception:
        return os.getenv(name, default)


HERE = os.path.dirname(os.path.abspath(__file__))
st.set_page_config(page_title="SlotSure · Appointments", page_icon=os.path.join(HERE, "static", "icon.svg"),
                   layout="wide")
st.logo(os.path.join(HERE, "static", "logo.svg"), size="large")
from ui import CSS
st.markdown(CSS, unsafe_allow_html=True)

import plotly.graph_objects as go
import plotly.io as pio
pio.templates["slotsure"] = go.layout.Template(layout=dict(
    font=dict(family="DM Sans, sans-serif", color="#2F4A42", size=12),
    title=dict(font=dict(family="Manrope, DM Sans, sans-serif", size=15, color="#0B1F1A")),
    colorway=["#0E7C61", "#FF6B57", "#38BDF8", "#F5A524", "#7C3AED", "#64748B"],
    xaxis=dict(gridcolor="#EDF3F0", linecolor="#DCEAE4", zeroline=False),
    yaxis=dict(gridcolor="#EDF3F0", linecolor="#DCEAE4", zeroline=False),
    hoverlabel=dict(bgcolor="#0B1F1A", font=dict(color="#fff", family="DM Sans")),
    bargap=0.35,
))
pio.templates.default = "plotly_white+slotsure"

store.init()
DEMO = str(env("DEMO_MODE", "")).lower() in ("1", "true", "yes")
ss = st.session_state
ss["demo"] = DEMO

# In the public demo, refresh the sample bookings once a day so "today" always has appointments
if DEMO:
    today = store.now().date().isoformat()
    if store.settings().get("sample_date") != today:
        store.clear_all()
        store.load_sample()
        store.save_settings({"sample_date": today})

cfg = store.settings()
if DEMO:
    st.caption("Demo with sample bookings (made-up customers). Bookings you make here are visible to other visitors.")

pg = st.navigation([
    st.Page("views/today.py", title="Today", icon=":material/today:", default=store.has_data() or DEMO),
    st.Page("views/reminders.py", title="Reminders", icon=":material/notifications_active:"),
    st.Page("views/insights.py", title="Insights", icon=":material/insights:"),
    st.Page("views/book.py", title="Book", icon=":material/event_available:", default=not store.has_data() and not DEMO),
    st.Page("views/my_booking.py", title="My booking", icon=":material/confirmation_number:"),
    st.Page("views/setup.py", title="Setup", icon=":material/settings:"),
], position="top")
pg.run()
