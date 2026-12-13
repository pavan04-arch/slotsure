import streamlit as st

import store
from ui import hero, money, pick_slot, when

cfg = store.settings()
hero("Book an appointment", "Pick a service and a time. You're done in under a minute.", cfg["business_name"])

svc = store.services()
people = store.staff()
if svc.empty or people.empty:
    st.info("No services or staff are set up yet. Open **Setup** to add them, or load sample data there.")
    st.stop()

ss = st.session_state
if ss.get("just_booked"):
    b = store.find_booking(ss["just_booked"])
    if b is not None:
        st.success(f"### You're booked! ✅\n"
                   f"**{b.service}** with **{b.staff}** on **{when(b.start)}**.\n\n"
                   f"Your booking code is **{b.code}**. Use it on **My booking** to confirm, reschedule or cancel.")
        st.caption("We'll send you a reminder the day before and 2 hours before your appointment.")
    if st.button("Book another appointment"):
        del ss["just_booked"]
        st.rerun()
    st.stop()

c1, c2 = st.columns(2)
labels = {f"{r.name} · {r.minutes} min · {money(r.price)}": int(r.id) for r in svc.itertuples()}
service_id = labels[c1.selectbox("Service", list(labels))]
staff_opts = {"Any available": None, **{r.name: int(r.id) for r in people.itertuples()}}
staff_id = staff_opts[c2.selectbox("With", list(staff_opts))]

start, sid, sname, day = pick_slot(service_id, staff_id, key="book")

if day is not None and not store.free_slots(day, service_id, staff_id):
    st.warning("No free times on this day. Pick another day, or join the waitlist and we'll message you "
               "if a slot opens up.")
    with st.form("wait", clear_on_submit=True):
        a, b = st.columns(2)
        name = a.text_input("Your name")
        phone = b.text_input("Mobile number", placeholder="10-digit mobile")
        if st.form_submit_button("Join the waitlist"):
            err = store.add_waitlist(name, phone, service_id, day)
            st.error(err) if err else st.success("You're on the waitlist. We'll WhatsApp you if a slot opens.")
    st.stop()

if start is None:
    st.info("Choose a time above.")
    st.stop()

st.markdown(f"**{when(start)}** with **{sname}**")
with st.form("details"):
    a, b = st.columns(2)
    name = a.text_input("Your name")
    phone = b.text_input("Mobile number (WhatsApp)", placeholder="10-digit mobile")
    notes = st.text_input("Anything we should know? (optional)")
    if st.form_submit_button("Confirm booking", type="primary"):
        if not name.strip():
            st.error("Please enter your name.")
        else:
            code, err = store.create_booking(name, phone, service_id, sid, start, "Online", notes)
            if err:
                st.error(err)
            else:
                ss["just_booked"] = code
                st.rerun()
