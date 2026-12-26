"""Zippto Night Owl dashboard (Streamlit).
Run locally:  streamlit run app.py        Live version: Streamlit Community Cloud, main file = app.py
Reads dashboard_data.parquet (made by 06_prepare_dashboard_data.py) and the experiment CSVs from step 5.
"""
import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", page_icon="🦉", layout="wide")

BANDS = ["Night 00-04", "Morning 06-12", "Afternoon 12-17", "Evening 17-22", "Late evening 22-24"]
LAUNCH_WEEK, STORE_NIGHT_COST = 9, 2300
GREEN, RED, NIGHT, DAY = "#2e7d32", "#c62828", "#c2185b", "#546e7a"
PART_COLOR = alt.Color("part:N", title=None, scale=alt.Scale(domain=["Night", "Day"], range=[NIGHT, DAY]))


@st.cache_data
def load():
    df = pd.read_parquet("dashboard_data.parquet")
    df["week_number"] = ((pd.to_datetime(df["week_start"]) - pd.Timestamp("2026-08-03")).dt.days // 7 + 1).astype(int)
    df["part"] = df["is_night"].map({True: "Night", False: "Day"})
    return df


@st.cache_data
def load_experiment():
    return pd.read_csv("experiment_results.csv"), pd.read_csv("experiment_weekly.csv")


def inr(x, decimals=1):
    return f"{'-' if x < 0 else ''}₹{abs(x):,.{decimals}f}"


df = load()

# ---------------------------------------------------------------- filters
st.sidebar.header("Filters")
period = st.sidebar.radio("Period", ["All 16 weeks", "Since night launch (28 Sep)", "Pick weeks"])
if period == "All 16 weeks":
    weeks = (1, 16)
elif period.startswith("Since"):
    weeks = (LAUNCH_WEEK, 16)
else:
    weeks = st.sidebar.slider("Weeks (1 = week of 3 Aug, 9 = night launch)", 1, 16, (1, 16))
all_cities = sorted(df.city.unique())
cities = st.sidebar.multiselect("City", all_cities, default=all_cities)
bands = st.sidebar.multiselect("Hour band", BANDS, default=BANDS)
groups = st.sidebar.multiselect("Experiment group", ["control", "free_delivery"], default=["control", "free_delivery"])
refund_mode = st.sidebar.radio(
    "Refunds in margin", ["Not deducted", "Deducted in full"],
    help="Not deducted = net revenue minus rider, packaging and store cost (the definition in business question 6). "
         "Deducted in full = refunded money also counts as a cost.")


def with_margin(d):
    d = d.copy()
    d["margin"] = d.net_revenue - d.packaging - d.rider_cost - d.store_cost
    if refund_mode == "Deducted in full":
        d["margin"] -= d.refund
    return d


def kpis(d):
    n = len(d)
    return dict(orders=n, gmv=d.gmv.sum(), aov=d.gmv.sum() / n, margin_po=d.margin.sum() / n, margin_total=d.margin.sum(),
                repeat=(d.groupby("customer_id").size() >= 2).mean() * 100, ontime=d.on_time.mean() * 100)


# ---------------------------------------------------------------- headline (not affected by the filters)
st.title("🦉 Zippto Night Owl: are late-night orders making or losing money?")
st.caption("Delivered orders only, on cleaned data. Night = 00:00-04:00 IST. Night delivery launched 28 Sep 2026 (week 9).")
base = with_margin(df[df.week_number >= LAUNCH_WEEK])
nb, db = base[base.is_night], base[~base.is_night]
st.info(f"**Since launch, all cities:** a night order makes **{inr(nb.margin.mean())}** and a day order **{inr(db.margin.mean())}** "
        f"(refunds: {refund_mode.lower()}). Night orders add up to **{inr(nb.margin.sum() / 1e5, 1)} lakh** after the fixed store bill.")

f = df[df.week_number.between(*weeks) & df.city.isin(cities) & df.hour_band.isin(bands) & df.experiment_group.isin(groups)]
if f.empty:
    st.warning("No orders match these filters.")
    st.stop()
f = with_margin(f)
k = kpis(f)
cols = st.columns(6)
cols[0].metric("Orders", f"{k['orders']:,}")
cols[1].metric("GMV", f"₹{k['gmv'] / 1e7:,.2f} cr")
cols[2].metric("Average order value", inr(k["aov"], 0))
cols[3].metric("Margin per order", inr(k["margin_po"]), help=f"Total margin in this view: {inr(k['margin_total'] / 1e5, 1)} lakh")
cols[4].metric("Repeat rate", f"{k['repeat']:.1f}%", help="Share of customers in this view with 2 or more orders in this view")
cols[5].metric("On-time", f"{k['ontime']:.1f}%", help="Delivered within the promised minutes")

tab1, tab2, tab3 = st.tabs(["Overview", "Drill-down: city to store", "Free-delivery experiment"])

# ---------------------------------------------------------------- tab 1
with tab1:
    left, right = st.columns(2)
    band = f.groupby("hour_band").agg(orders=("gmv", "size"), margin=("margin", "sum")).reset_index()
    band["margin_po"] = band.margin / band.orders
    left.subheader("Margin per order by hour band")
    left.altair_chart(
        alt.Chart(band).mark_bar().encode(
            x=alt.X("hour_band:N", sort=BANDS, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("margin_po:Q", title="Margin per order (₹)"),
            color=alt.condition(alt.datum.margin_po < 0, alt.value(RED), alt.value(GREEN)),
            tooltip=[alt.Tooltip("hour_band:N", title="Hour band"), alt.Tooltip("orders:Q", title="Orders", format=","),
                     alt.Tooltip("margin_po:Q", title="Margin per order (₹)", format=".1f")]),
        width="stretch")
    w = f.groupby(["week_number", "part"], as_index=False).agg(orders=("gmv", "size"), margin=("margin", "sum"))
    w["margin_po"] = w.margin / w.orders
    right.subheader("Orders per week")
    right.altair_chart(
        alt.Chart(w).mark_bar().encode(
            x=alt.X("week_number:O", title="Week (9 = night launch)"), y=alt.Y("orders:Q", title="Orders"), color=PART_COLOR,
            tooltip=["week_number", "part", alt.Tooltip("orders:Q", format=",")]),
        width="stretch")
    st.subheader("Margin per order by week")
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="grey").encode(y="y:Q")
    st.altair_chart(
        alt.Chart(w).mark_line(point=True).encode(
            x=alt.X("week_number:O", title="Week (9 = night launch)"), y=alt.Y("margin_po:Q", title="Margin per order (₹)"),
            color=PART_COLOR, tooltip=["week_number", "part", alt.Tooltip("margin_po:Q", format=".1f")]) + zero,
        width="stretch")

# ---------------------------------------------------------------- tab 2
with tab2:
    st.subheader("City × hour band")
    t = f.groupby(["city", "hour_band"]).agg(orders=("gmv", "size"), gmv=("gmv", "sum"), margin=("margin", "sum"),
                                            on_time=("on_time", "mean")).reset_index()
    t["aov"], t["margin_po"], t["on_time"] = t.gmv / t.orders, t.margin / t.orders, t.on_time * 100
    t["order"] = t.hour_band.map({b: i for i, b in enumerate(BANDS)})
    t = t.sort_values(["city", "order"])
    st.dataframe(t[["city", "hour_band", "orders", "aov", "margin_po", "margin", "on_time"]], hide_index=True, width="stretch",
                 column_config={"city": "City", "hour_band": "Hour band", "orders": st.column_config.NumberColumn("Orders", format="%d"),
                                "aov": st.column_config.NumberColumn("AOV (₹)", format="%.0f"),
                                "margin_po": st.column_config.NumberColumn("Margin per order (₹)", format="%.1f"),
                                "margin": st.column_config.NumberColumn("Total margin (₹)", format="%.0f"),
                                "on_time": st.column_config.NumberColumn("On-time %", format="%.1f")})

    st.subheader("Night volume vs break-even")
    n = f[f.is_night].copy()
    if n.empty:
        st.caption("Include the Night hour band and a period since launch to see store volumes.")
    else:
        n["before_store"] = n.margin + n.store_cost
        nights = n.order_date.nunique()
        v = n.groupby("city").agg(orders=("gmv", "size"), stores=("store_id", "nunique"), before_store=("before_store", "mean")).reset_index()
        v["per_store_night"] = v.orders / (v.stores * nights)
        v["break_even"] = (STORE_NIGHT_COST / v.before_store).where(v.before_store > 0)
        st.dataframe(v[["city", "orders", "stores", "per_store_night", "before_store", "break_even"]], hide_index=True, width="stretch",
                     column_config={"city": "City", "orders": st.column_config.NumberColumn("Night orders", format="%d"),
                                    "stores": st.column_config.NumberColumn("Night stores", format="%d"),
                                    "per_store_night": st.column_config.NumberColumn("Orders per store per night", format="%.1f"),
                                    "before_store": st.column_config.NumberColumn("Margin per order before store bill (₹)", format="%.1f"),
                                    "break_even": st.column_config.NumberColumn("Break-even orders per store per night", format="%.1f")})
        st.caption("Each night store costs ₹2,300 a night. Break-even = 2,300 ÷ margin per order before the store bill. "
                   "Filter to the control group to see it with the ₹25 night fee.")

    st.subheader("Drill into a city")
    pick = st.selectbox("City", sorted(f.city.unique()))
    cdf = f[f.city == pick]
    s = cdf.groupby("store_id").agg(orders=("gmv", "size"), gmv=("gmv", "sum"), margin=("margin", "sum"), on_time=("on_time", "mean")).reset_index()
    s["aov"], s["margin_po"], s["on_time"] = s.gmv / s.orders, s.margin / s.orders, s.on_time * 100
    st.dataframe(s[["store_id", "orders", "aov", "margin_po", "margin", "on_time"]], hide_index=True, width="stretch",
                 column_config={"store_id": "Store", "orders": st.column_config.NumberColumn("Orders", format="%d"),
                                "aov": st.column_config.NumberColumn("AOV (₹)", format="%.0f"),
                                "margin_po": st.column_config.NumberColumn("Margin per order (₹)", format="%.1f"),
                                "margin": st.column_config.NumberColumn("Total margin (₹)", format="%.0f"),
                                "on_time": st.column_config.NumberColumn("On-time %", format="%.1f")})
    cw = cdf.groupby(["week_number", "part"], as_index=False).agg(orders=("gmv", "size"), margin=("margin", "sum"))
    cw["margin_po"] = cw.margin / cw.orders
    st.altair_chart(
        alt.Chart(cw).mark_line(point=True).encode(
            x=alt.X("week_number:O", title="Week (9 = night launch)"), y=alt.Y("margin_po:Q", title=f"{pick}: margin per order (₹)"),
            color=PART_COLOR, tooltip=["week_number", "part", alt.Tooltip("margin_po:Q", format=".1f")]) + zero,
        width="stretch")

# ---------------------------------------------------------------- tab 3
with tab3:
    res, wk = load_experiment()
    row = lambda m: res[res.metric == m].iloc[0]
    lift, mar, conv = row("lift in night orders per user"), row("night margin per user, before store bill"), row("night conversion (share with 1+ night order)")
    a, b, c = st.columns(3)
    a.metric("Night orders per user vs control", f"{lift.difference * 100:+.1f}%", help=f"95% CI {lift.ci_low * 100:+.1f}% to {lift.ci_high * 100:+.1f}%")
    b.metric("Night customers (share of users)", f"{conv.difference * 100:+.2f} pts", help=f"95% CI {conv.ci_low * 100:+.2f} to {conv.ci_high * 100:+.2f} points: includes zero, so no clear effect")
    c.metric("Margin per user, before store bill", inr(mar.difference, 2), help=f"95% CI {inr(mar.ci_low, 2)} to {inr(mar.ci_high, 2)}")
    st.subheader("The lift fades week by week")
    x = alt.X("week_number:O", title="Week since night launch")
    band_chart = alt.Chart(wk).mark_area(opacity=0.2, color=NIGHT).encode(x=x, y=alt.Y("lift_ci_low:Q", title="% more night orders per user than control"), y2="lift_ci_high:Q")
    line_chart = alt.Chart(wk).mark_line(point=True, color=NIGHT).encode(x=x, y="lift_pct:Q", tooltip=["week_number", alt.Tooltip("lift_pct:Q", format=".1f")])
    st.altair_chart(band_chart + line_chart + zero, width="stretch")
    st.markdown("Free delivery gave a lift of about 15% over the 8 weeks, but it shrank from roughly +37% in week 1 to about 0% in week 8, "
                "which points to a novelty effect. It loses margin every week, and it would need about 101% more night orders to pay for itself.")
    st.subheader("Groups side by side (uses the filters on the left)")
    gt = f.groupby("experiment_group").agg(orders=("gmv", "size"), gmv=("gmv", "sum"), margin=("margin", "sum"), on_time=("on_time", "mean")).reset_index()
    gt["aov"], gt["margin_po"], gt["on_time"] = gt.gmv / gt.orders, gt.margin / gt.orders, gt.on_time * 100
    st.dataframe(gt[["experiment_group", "orders", "aov", "margin_po", "on_time"]], hide_index=True, width="stretch",
                 column_config={"experiment_group": "Group", "orders": st.column_config.NumberColumn("Orders", format="%d"),
                                "aov": st.column_config.NumberColumn("AOV (₹)", format="%.0f"),
                                "margin_po": st.column_config.NumberColumn("Margin per order (₹)", format="%.1f"),
                                "on_time": st.column_config.NumberColumn("On-time %", format="%.1f")})

with st.expander("Definitions"):
    st.markdown("""
- **Orders**: delivered orders only. Cancelled orders and test orders are excluded, and each refund is linked to its original order.
- **Hour band**: by the time the order was placed, in IST. Night = 00:00-04:00.
- **Net revenue** = 22% × (GMV − discount) + delivery fee. **Margin per order** = net revenue − rider cost − packaging − night store cost (₹2,300 per night-enabled store per night, shared by that store's night orders). Refunds are deducted only if you choose so on the left.
- **Repeat rate**: share of customers with 2 or more orders inside the current filters.
- **On-time**: delivered within the promised minutes (15 at night, 10 by day).
- **Experiment**: control customers pay the ₹25 night fee; free_delivery customers pay nothing. Results are per assigned user, since launch.
""")
