from datetime import time

import pandas as pd
import streamlit as st

import store

ss = st.session_state
cfg = store.settings()
from ui import hero
hero("Setup", "Your business hours, services, team and message templates.", cfg["business_name"])
if ss.get("demo"):
    st.info("Settings are read-only in the public demo. Download the app to set up your own business.")

ro = bool(ss.get("demo"))
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

st.subheader("Business")
with st.form("biz"):
    a, b, c = st.columns(3)
    name = a.text_input("Business name", cfg["business_name"])
    opens = b.time_input("Opens at", time.fromisoformat(cfg["open"]), step=1800)
    closes = c.time_input("Closes at", time.fromisoformat(cfg["close"]), step=1800)
    a, b, c = st.columns(3)
    slot = a.selectbox("Booking slots every", [15, 20, 30, 45, 60], index=[15, 20, 30, 45, 60].index(int(cfg["slot_minutes"])),
                       format_func=lambda m: f"{m} minutes")
    days = b.multiselect("Open on", DAYS, [DAYS[int(i)] for i in cfg["open_days"].split(",") if i != ""])
    tz = c.text_input("Time zone", cfg["timezone"], help="For example Asia/Kolkata or Asia/Dubai")
    a, b, _ = st.columns(3)
    cur = a.text_input("Currency symbol", cfg["currency"])
    cc = b.text_input("Country code for mobiles", cfg["country_code"], help="91 for India, 971 for UAE")
    if st.form_submit_button("Save", disabled=ro):
        store.save_settings({"business_name": name, "open": opens.strftime("%H:%M"), "close": closes.strftime("%H:%M"),
                             "slot_minutes": slot, "open_days": ",".join(str(DAYS.index(d)) for d in days),
                             "timezone": tz, "currency": cur, "country_code": cc})
        st.success("Saved.")

st.subheader("Services")
svc = store.services()[["name", "minutes", "price"]] if not store.services().empty else \
    pd.DataFrame({"name": [""], "minutes": [30], "price": [0.0]})
edited = st.data_editor(svc, num_rows="dynamic", hide_index=True, width="stretch", disabled=ro,
                        column_config={"name": "Service", "minutes": st.column_config.NumberColumn("Minutes", min_value=5, step=5),
                                       "price": st.column_config.NumberColumn("Price", min_value=0)})
if st.button("Save services", disabled=ro):
    store.save_services(edited)
    st.success("Services saved.")

st.subheader("Staff")
names = st.text_area("One person per line (doctors, stylists, counsellors…)",
                     "\n".join(store.staff().name), height=120, disabled=ro)
if st.button("Save staff", disabled=ro):
    store.save_staff(names.splitlines())
    st.success("Staff saved.")

st.subheader("Message templates")
st.caption("You can use {name}, {service}, {business}, {when}, {time} and {code}.")
with st.form("msgs"):
    m24 = st.text_area("Day-before reminder", cfg["msg_24h"])
    m2 = st.text_area("2-hour reminder", cfg["msg_2h"])
    mw = st.text_area("Waitlist offer", cfg["msg_waitlist"])
    if st.form_submit_button("Save templates", disabled=ro):
        store.save_settings({"msg_24h": m24, "msg_2h": m2, "msg_waitlist": mw})
        st.success("Templates saved.")

st.subheader("Data")
a, b = st.columns(2)
if a.button("Load sample bookings (dental clinic)", disabled=ro, width="stretch"):
    store.load_sample()
    st.success("Sample bookings loaded (made-up customers).")
if b.button("Delete all bookings and customers", disabled=ro, width="stretch"):
    store.clear_all()
    st.success("All bookings, customers and waitlist entries deleted.")
