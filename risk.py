"""No-show risk score: a simple, explainable score from 0 to 100 with the reasons behind it.

Each factor adds points. The weights come from common patterns in appointment businesses and can
be checked on the Insights page, which compares predicted risk with what actually happened."""
import pandas as pd

FACTORS = [  # (label, points)
    ("Has missed appointments before", 30),
    ("Not confirmed yet", 22),
    ("Booked 2+ weeks ahead", 14),
    ("Booked 1–2 weeks ahead", 8),
    ("First visit", 12),
    ("Early-morning or evening slot", 7),
    ("Monday appointment", 5),
]
POINTS = dict(FACTORS)


def level(score):
    return "High" if score >= 45 else "Medium" if score >= 25 else "Low"


def score_bookings(b: pd.DataFrame, hist: pd.DataFrame, exclude_self=False) -> pd.DataFrame:
    """Adds risk, risk_level and risk_reasons columns. With exclude_self, a past booking's own
    outcome is not counted in the customer's history (used when checking the score on past data)."""
    b = b.copy()
    if b.empty:
        for col in ["risk", "risk_level", "risk_reasons"]:
            b[col] = pd.Series(dtype=object)
        return b
    h = hist.set_index("customer_id")
    visits = b["customer_id"].map(h["visits"]).fillna(0)
    misses = b["customer_id"].map(h["no_shows"]).fillna(0)
    if exclude_self:
        visits = visits - b["status"].isin(["Completed", "Checked-in"]).astype(int)
        misses = misses - (b["status"] == "No-show").astype(int)
    lead_days = (b["start"] - b["created_at"]).dt.total_seconds() / 86400
    confirmed = b["confirmed_at"].notna() | b["status"].isin(["Confirmed", "Checked-in"])
    hour = b["start"].dt.hour

    rows = []
    for i in range(len(b)):
        reasons = []
        if misses.iloc[i] > 0:
            reasons.append(f"Has missed appointments before ({int(misses.iloc[i])})")
        if not confirmed.iloc[i]:
            reasons.append("Not confirmed yet")
        if lead_days.iloc[i] >= 14:
            reasons.append("Booked 2+ weeks ahead")
        elif lead_days.iloc[i] >= 7:
            reasons.append("Booked 1–2 weeks ahead")
        if visits.iloc[i] <= 0 and misses.iloc[i] <= 0:
            reasons.append("First visit")
        if hour.iloc[i] < 10 or hour.iloc[i] >= 17:
            reasons.append("Early-morning or evening slot")
        if b["start"].iloc[i].weekday() == 0:
            reasons.append("Monday appointment")
        pts = 0
        for r in reasons:
            key = r.split(" (")[0]
            pts += POINTS.get(key, 0) + (10 if key.startswith("Has missed") and misses.iloc[i] > 1 else 0)
        rows.append((min(pts, 100), reasons))
    b["risk"] = [r[0] for r in rows]
    b["risk_level"] = [level(r[0]) for r in rows]
    b["risk_reasons"] = ["; ".join(r[1]) if r[1] else "No risk signals" for r in rows]
    return b
