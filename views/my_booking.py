import streamlit as st

import store
from ui import hero, pick_slot, when

hero("My booking", "Confirm, reschedule or cancel with your booking code. No account needed.",
     store.settings()["business_name"])

ss = st.session_state
if ss.get("flash"):
    st.success(ss.pop("flash"))
a, b = st.columns(2)
code = a.text_input("Booking code", value=ss.get("just_booked", ""), placeholder="e.g. K7QX2M").strip().upper()
last4 = b.text_input("Last 4 digits of your mobile", max_chars=4)

if not code or len(last4) != 4:
    st.info("Enter your booking code and the last 4 digits of your mobile number.")
    st.stop()

bk = store.find_booking(code, last4)
if bk is None:
    st.error("We couldn't find that booking. Check the code and the mobile digits.")
    st.stop()

st.markdown(f"### {bk.service} with {bk.staff}\n**{when(bk.start)}** · Status: **{bk.status}**")

now = store.now()
if bk.status in ("Cancelled", "No-show", "Completed"):
    st.info(f"This appointment is {bk.status.lower()}. Book a new one on **Book an appointment**.")
    st.stop()
if bk.start <= now:
    st.info("This appointment has already started.")
    st.stop()

c1, c2, c3 = st.columns(3)
if bk.status == "Booked":
    if c1.button("✅ Yes, I'll be there", type="primary", width="stretch"):
        store.set_status(int(bk.id), "Confirmed")
        ss["flash"] = "Thanks for confirming! See you then."
        st.rerun()
else:
    c1.success("You've confirmed. See you then!")

resched = c2.toggle("Change time")
cancel = c3.toggle("Cancel appointment")

if resched:
    st.subheader("Pick a new time")
    start, sid, sname, day = pick_slot(int(bk.service_id), None, key="resched", ignore_booking=int(bk.id))
    if start:
        st.markdown(f"New time: **{when(start)}** with **{sname}**")
        if st.button("Move my appointment", type="primary"):
            err = store.reschedule(int(bk.id), start, sid)
            if err:
                st.error(err)
            else:
                ss["flash"] = f"Done! Your appointment is now on {when(start)} with {sname}."
                st.rerun()

if cancel:
    st.warning("Cancelling frees your slot for someone else. You can book again any time.")
    if st.button("Yes, cancel my appointment"):
        store.set_status(int(bk.id), "Cancelled")
        ss["flash"] = "Your appointment is cancelled."
        st.rerun()
