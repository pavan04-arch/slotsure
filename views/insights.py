from datetime import timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

import store
from risk import score_bookings
from ui import hero, money

C = {"ink": "#0B1F1A", "teal": "#0E7C61", "orange": "#F5A524", "red": "#FF6B57", "soft": "#9FD8C4"}
cfg = store.settings()
now = store.now()
hero("Insights", "How many customers show up, what no-shows cost, and what causes them.", cfg["business_name"])

rng = st.date_input("Appointments between", (now.date() - timedelta(days=60), now.date()))
rng = list(rng) if isinstance(rng, (list, tuple)) else [rng]
d0, d1 = rng[0], rng[-1]

b = store.bookings_df("substr(b.start,1,10) BETWEEN ? AND ? AND b.start < ?",
                      (d0.isoformat(), d1.isoformat(), now.strftime(store.FMT)))
done = b[b.status.isin(["Completed", "Checked-in", "No-show"])].copy()
if done.empty:
    st.info("No finished appointments in this period yet.")
    st.stop()
done["no_show"] = done.status == "No-show"
cancels = int((b.status == "Cancelled").sum())

# utilisation: booked minutes vs available staff minutes on open days
open_min = (pd.Timestamp(cfg["close"]) - pd.Timestamp(cfg["open"])).seconds / 60
days = [d.date() for d in pd.date_range(d0, d1) if store.is_open(d.date(), cfg)]
capacity = open_min * len(store.staff()) * len(days)
used = done[~done.no_show].minutes.sum()

st.markdown(f"**{100 * (1 - done.no_show.mean()):.0f}% of customers showed up**. "
            f"No-shows cost **{money(done[done.no_show].price.sum())}** in this period.")
k = st.columns(5)
k[0].metric("Appointments", len(done) + cancels)
k[1].metric("Show-up rate", f"{100 * (1 - done.no_show.mean()):.1f}%")
k[2].metric("No-shows", f"{int(done.no_show.sum())} · {100 * done.no_show.mean():.0f}%")
k[3].metric("Revenue earned", money(done[~done.no_show].price.sum()))
k[4].metric("Chair time used", f"{100 * used / capacity:.0f}%" if capacity else "–",
            help="Minutes of appointments that happened, out of all staff working minutes")


def style(fig, h=300):
    fig.update_layout(height=h, margin=dict(l=10, r=20, t=40, b=10), title_font_size=15,
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", showlegend=False)
    return fig


def rate_by(col, order=None):
    g = done.groupby(col).agg(appointments=("id", "size"), no_show=("no_show", "mean")).reset_index()
    g["no_show"] = (100 * g.no_show).round(1)
    if order:
        g[col] = pd.Categorical(g[col], order, ordered=True)
        g = g.sort_values(col)
    return g


# ------------------------------------------------------------------ trend
done["week"] = done.start.dt.to_period("W-SUN").dt.start_time
w = rate_by("week")
fig = px.line(w, x="week", y="no_show", markers=True, title="No-show rate by week (%)",
              labels={"week": "", "no_show": "No-show %"}, color_discrete_sequence=[C["red"]])
st.plotly_chart(style(fig), width="stretch")

# ------------------------------------------------------------------ what drives no-shows
st.subheader("What drives no-shows")
l, r = st.columns(2)
done["confirmed"] = done.confirmed_at.notna().map({True: "Confirmed", False: "Never confirmed"})
g = rate_by("confirmed")
fig = px.bar(g, x="confirmed", y="no_show", text="no_show", title="Confirmation makes the biggest difference",
             labels={"confirmed": "", "no_show": "No-show %"}, color="confirmed",
             color_discrete_map={"Confirmed": C["teal"], "Never confirmed": C["red"]})
fig.update_traces(texttemplate="%{text:.1f}%", textposition="outside", cliponaxis=False)
l.plotly_chart(style(fig), width="stretch")

lead = (done.start - done.created_at).dt.total_seconds() / 86400
done["lead"] = pd.cut(lead, [-1, 1, 3, 7, 14, 999], labels=["Same/next day", "2–3 days", "4–7 days",
                                                          "1–2 weeks", "2+ weeks"])
g = rate_by("lead")
fig = px.bar(g, x="lead", y="no_show", text="no_show", title="Booked further ahead → more no-shows",
             labels={"lead": "Booked ahead", "no_show": "No-show %"}, color_discrete_sequence=[C["orange"]])
fig.update_traces(texttemplate="%{text:.1f}%", textposition="outside", cliponaxis=False)
r.plotly_chart(style(fig), width="stretch")

l, r = st.columns(2)
done["hour"] = done.start.dt.hour.map(lambda h: f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}")
order = [f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}" for h in range(24)]
g = rate_by("hour", [o for o in order if o in set(done.hour)])
fig = px.bar(g, x="hour", y="no_show", title="No-show rate by time of day (%)",
             labels={"hour": "", "no_show": "No-show %"}, color_discrete_sequence=[C["soft"]])
l.plotly_chart(style(fig), width="stretch")

done["weekday"] = done.start.dt.strftime("%a")
g = rate_by("weekday", ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
fig = px.bar(g, x="weekday", y="no_show", title="No-show rate by day (%)",
             labels={"weekday": "", "no_show": "No-show %"}, color_discrete_sequence=[C["soft"]])
r.plotly_chart(style(fig), width="stretch")

# ------------------------------------------------------------------ risk score check
st.subheader("Does the risk score work?")
scored = score_bookings(done, store.customer_history(), exclude_self=True)
g = rate_by_level = scored.groupby("risk_level").agg(appointments=("id", "size"),
                                                     no_show=("no_show", "mean")).reindex(["Low", "Medium", "High"]).reset_index()
g["no_show"] = (100 * g.no_show).round(1)
l, r = st.columns([3, 2])
fig = px.bar(g, x="risk_level", y="no_show", text="no_show", color="risk_level",
             title="Actual no-show rate by predicted risk",
             labels={"risk_level": "Predicted risk", "no_show": "Actual no-show %"},
             color_discrete_map={"Low": C["teal"], "Medium": C["orange"], "High": C["red"]})
fig.update_traces(texttemplate="%{text:.1f}%", textposition="outside", cliponaxis=False)
l.plotly_chart(style(fig), width="stretch")
hi, lo = g.set_index("risk_level").no_show.get("High", 0), g.set_index("risk_level").no_show.get("Low", 0)
r.markdown(f"Customers flagged **High** risk missed **{hi:.0f}%** of appointments, against **{lo:.0f}%** "
           f"for **Low** risk. Staff can focus calls and reminders on the few bookings that need it.")
r.caption("The score is checked here on past appointments, leaving out each appointment's own outcome.")

# ------------------------------------------------------------------ services and repeat no-showers
l, r = st.columns(2)
lost = done[done.no_show].groupby("service").price.sum().sort_values().reset_index()
fig = px.bar(lost, x="price", y="service", orientation="h", title="Revenue lost to no-shows by service",
             text=[money(v) for v in lost.price], labels={"price": "", "service": ""},
             color_discrete_sequence=[C["red"]])
fig.update_traces(textposition="outside", cliponaxis=False)
l.plotly_chart(style(fig, 320), width="stretch")
rep = done.groupby(["customer", "phone"]).agg(no_shows=("no_show", "sum"), appointments=("id", "size")).reset_index()
rep = rep[rep.no_shows >= 2].sort_values("no_shows", ascending=False).head(10)
r.markdown("**Repeat no-shows**")
r.caption("Consider asking these customers for a small deposit or a confirmation call.")
r.dataframe(rep, hide_index=True, width="stretch",
            column_config={"customer": "Customer", "phone": "Mobile", "no_shows": "No-shows",
                           "appointments": "Appointments"})
