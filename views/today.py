from datetime import timedelta

import pandas as pd
import streamlit as st

import store
from risk import score_bookings
from ui import RISK_ICON, badge, hero, money, when

cfg = store.settings()
now = store.now()
hero("Today's schedule", "Who's coming, who might not, and what to do about it.",
     f"{cfg['business_name']} · {now:%A %d %B, %I:%M %p}".replace(" 0", " "))

c1, _ = st.columns([1, 3])
day = c1.date_input("Day", now.date())

# overdue check-ins → no-show
overdue = store.bookings_df("b.status IN ('Booked','Confirmed') AND b.start < ?",
                            ((now - timedelta(minutes=15)).strftime(store.FMT),))
if len(overdue):
    a, b = st.columns([3, 1])
    a.warning(f"{len(overdue)} appointment(s) started over 15 minutes ago and were never checked in.")
    if b.button("Mark them as no-show", width="stretch"):
        st.toast(f"Marked {store.mark_overdue_no_shows()} as no-show.")
        st.rerun()

df = store.bookings_df("substr(b.start,1,10)=?", (day.isoformat(),))
df = score_bookings(df, store.customer_history())
live = df[df.status != "Cancelled"]
upcoming = live[live.status.isin(["Booked", "Confirmed"]) & (live.start >= now)]

k = st.columns(5)
k[0].metric("Appointments", len(live))
k[1].metric("Confirmed", f"{int((upcoming.status == 'Confirmed').sum())} / {len(upcoming)}",
            help="Upcoming customers who confirmed they will come, out of all upcoming")
k[2].metric("High no-show risk", int((upcoming.risk_level == "High").sum()), help="Upcoming, not checked in")
k[3].metric("Showed up", int(live.status.isin(["Checked-in", "Completed"]).sum()))
k[4].metric("Expected revenue", money(live[live.status != "No-show"].price.sum()))

if df.empty:
    st.info("No appointments on this day.")
    st.stop()

# ------------------------------------------------------------------ at-risk
if day == now.date():  # today: look at everything coming up in the next 24 hours
    nxt = store.bookings_df("b.status IN ('Booked','Confirmed') AND b.start >= ? AND b.start < ?",
                            (now.strftime(store.FMT), (now + timedelta(hours=24)).strftime(store.FMT)))
    risky = score_bookings(nxt, store.customer_history())
else:
    risky = upcoming
risky = risky[risky.risk_level == "High"].sort_values("start")
if len(risky):
    st.subheader(f"Call or message these {len(risky)} customers first")
    st.caption("High chance of not showing up" + (" in the next 24 hours" if day == now.date() else "")
               + ". A quick personal message usually saves the slot.")
    for r in risky.itertuples():
        a, b, c = st.columns([4, 1.2, 1.2])
        a.markdown(f"**{when(r.start)}** · {r.customer} · {r.service} with {r.staff} &nbsp; {badge(r.risk_level)}  \n"
                   f"<small style='color:#4B635B'>Why: {r.risk_reasons}</small>", unsafe_allow_html=True)
        msg = cfg["msg_2h"].format(name=r.customer.split()[0], time=f"{r.start:%I:%M %p}",
                                   service=r.service, business=cfg["business_name"], code=r.code,
                                   when=when(r.start))
        b.link_button("WhatsApp", store.wa_link(r.phone, msg), width="stretch")
        if c.button("Confirmed ✓", key=f"conf{r.id}", width="stretch"):
            store.set_status(int(r.id), "Confirmed")
            st.rerun()

# ------------------------------------------------------------------ schedule
st.subheader("Schedule")
st.caption("Update the status as customers arrive, then click **Save changes**.")
view = df.sort_values(["start", "staff"])[["id", "start", "customer", "phone", "service", "staff",
                                            "status", "risk_level", "risk_reasons"]].reset_index(drop=True)
view["time"] = view.start.dt.strftime("%I:%M %p")
view["risk_level"] = view.risk_level.map(RISK_ICON)
view.loc[~view.status.isin(["Booked", "Confirmed"]), ["risk_level", "risk_reasons"]] = ["", ""]
staff_f = st.multiselect("Staff", sorted(view.staff.dropna().unique()))
if staff_f:
    view = view[view.staff.isin(staff_f)].reset_index(drop=True)
edited = st.data_editor(
    view[["id", "time", "customer", "phone", "service", "staff", "status", "risk_level", "risk_reasons"]],
    hide_index=True, width="stretch", key=f"sched_{day}",
    disabled=["id", "time", "customer", "phone", "service", "staff", "risk_level", "risk_reasons"],
    column_config={"id": None, "time": "Time", "customer": "Customer", "phone": "Mobile", "service": "Service",
                   "staff": "With", "risk_level": "No-show risk", "risk_reasons": "Why",
                   "status": st.column_config.SelectboxColumn("Status", options=store.STATUSES, required=True)})
changes = [(int(a.id), b.status) for (_, a), (_, b) in zip(view.iterrows(), edited.iterrows()) if a.status != b.status]
if st.button(f"Save changes ({len(changes)})", type="primary", disabled=not changes):
    for bid, status in changes:
        store.set_status(bid, status)
    st.toast(f"Saved {len(changes)} change(s).")
    st.rerun()

# ------------------------------------------------------------------ waitlist
wl = store.waitlist_df(day)
st.subheader("Fill empty slots from the waitlist")
if wl.empty:
    st.caption("Nobody is on the waitlist for this day. When a cancellation or no-show frees a slot, "
               "customers who joined the waitlist will show here.")
else:
    for w in wl.itertuples():
        free = store.free_slots(day, int(w.service_id))
        a, b, c = st.columns([4, 1.2, 1.2])
        if free:
            t, sid, sname = free[0]
            a.markdown(f"**{w.name}** wants **{w.service}** · first free slot: **{t:%I:%M %p}** with {sname}")
            msg = cfg["msg_waitlist"].format(name=w.name.split()[0], service=w.service,
                                             business=cfg["business_name"], when=when(t), time="", code="")
            b.link_button("Offer on WhatsApp", store.wa_link(w.phone, msg), width="stretch")
        else:
            a.markdown(f"**{w.name}** wants **{w.service}** · no free slot yet")
        if c.button("Done", key=f"wl{w.id}", width="stretch", help="Remove from the waitlist"):
            store.close_waitlist(int(w.id))
            st.rerun()
