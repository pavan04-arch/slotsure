from datetime import timedelta

import streamlit as st

import store
from risk import score_bookings
from ui import badge, hero, when

cfg = store.settings()
now = store.now()
hero("Reminders", "Keep customers coming: the right message, at the right time, riskiest first.", cfg["business_name"])
st.caption("Reminders that are due now, riskiest first. **WhatsApp** opens the chat with the message ready; "
           "press send, then **Mark sent**. When the customer replies YES, click **Confirmed**.")

active = store.bookings_df("b.status IN ('Booked','Confirmed') AND b.start > ? AND b.start <= ?",
                           (now.strftime(store.FMT), (now + timedelta(hours=28)).strftime(store.FMT)))
active = score_bookings(active, store.customer_history())

due_24 = active[active.reminder_24.isna() & (active.start > now + timedelta(hours=3))]
due_2 = active[active.reminder_2.isna() & (active.start <= now + timedelta(hours=3))]

k = st.columns(3)
k[0].metric("Day-before reminders due", len(due_24))
k[1].metric("2-hour reminders due", len(due_2))
k[2].metric("Not confirmed yet (next 28 h)", int((active.status == "Booked").sum()))


def section(title, rows, which, template):
    st.subheader(title)
    if rows.empty:
        st.caption("All done. Nothing due right now.")
        return
    rows = rows.sort_values(["risk", "start"], ascending=[False, True])
    for r in rows.itertuples():
        msg = cfg[template].format(name=r.customer.split()[0], service=r.service, business=cfg["business_name"],
                                   when=when(r.start), time=f"{r.start:%I:%M %p}".lstrip("0"), code=r.code)
        a, b, c, d = st.columns([4, 1.1, 1.1, 1.1])
        a.markdown(f"**{when(r.start)}** · {r.customer} · {r.service} &nbsp; {badge(r.risk_level)}  \n"
                   f"<small style='color:#4B635B'>{msg}</small>", unsafe_allow_html=True)
        b.link_button("WhatsApp", store.wa_link(r.phone, msg), width="stretch")
        if c.button("Mark sent", key=f"s{which}{r.id}", width="stretch"):
            store.mark_reminder(int(r.id), which)
            st.rerun()
        if r.status == "Booked":
            if d.button("Confirmed", key=f"c{which}{r.id}", width="stretch"):
                store.set_status(int(r.id), "Confirmed")
                store.mark_reminder(int(r.id), which)
                st.rerun()
        else:
            d.markdown("✅ confirmed")
    if st.button(f"Mark all {len(rows)} as sent", key=f"all{which}"):
        for r in rows.itertuples():
            store.mark_reminder(int(r.id), which)
        st.rerun()


section("Due in the next 2–3 hours", due_2, "2h", "msg_2h")
section("Day-before reminders", due_24, "24h", "msg_24h")

with st.expander("Send reminders automatically"):
    st.markdown(
        "This page uses WhatsApp click-to-chat links, so staff press send themselves. It needs no setup and "
        "no cost. To send reminders automatically, connect a WhatsApp Business API provider "
        "(for example Meta's Cloud API, Twilio, Gupshup or WATI) and send the same messages on a schedule. "
        "Change the wording under **Setup → Message templates**.")
