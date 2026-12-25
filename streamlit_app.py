import pathlib, re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
BANDS = ["Night (00-04)", "Morning (04-12)", "Afternoon (12-17)", "Evening (17-22)", "Late (22-24)"]

@st.cache_data
def load():
    d = pd.read_csv(pathlib.Path(__file__).parent / "orders.csv.gz")
    d["band"] = pd.cut(d.hour, [-1, 3, 11, 16, 21, 23], labels=BANDS).astype(str)
    d["margin"] = d.net_revenue - d.rider_cost - d.packaging_cost - d.store_cost
    d["group"] = d.experiment_group
    return d

def kpis(x):
    if len(x) == 0:
        return dict(orders=0, gmv=0.0, aov=0.0, margin=0.0, repeat=0.0, ontime=0.0)
    per_customer = x.groupby("customer_id").size()
    return dict(orders=len(x), gmv=x.gmv.sum(), aov=x.gmv.mean(), margin=x.margin.mean(),
                repeat=100 * (per_customer >= 2).mean(), ontime=100 * x.on_time.mean())

def table(x, by):
    return pd.DataFrame([{by: k, **kpis(g)} for k, g in x.groupby(by)]).round(2)

data = load()
st.title("Zippto Night Owl: are late-night orders making money?")

st.sidebar.header("Filters")
cities = sorted(data.city.unique())
city = st.sidebar.multiselect("City", cities, default=cities)
band = st.sidebar.multiselect("Hour band (IST)", BANDS, default=BANDS)
weeks = st.sidebar.slider("Week (night delivery starts in week 9)", 1, 16, (9, 16))
groups = ["control", "free_delivery"]
group = st.sidebar.multiselect("Experiment group", groups, default=groups)

f = data[data.city.isin(city) & data.band.isin(band) & data.week.between(*weeks) & data.group.isin(group)]
k = kpis(f)
cols = st.columns(6)
for c, (label, value) in zip(cols, [
        ("Orders", f"{k['orders']:,}"), ("GMV", f"₹{k['gmv']/1e6:,.2f}M"), ("AOV", f"₹{k['aov']:,.2f}"),
        ("Margin / order", f"₹{k['margin']:,.2f}"), ("Repeat rate", f"{k['repeat']:.2f}%"),
        ("On-time", f"{k['ontime']:.2f}%")]):
    c.metric(label, value)
st.caption("Delivered orders, cleaned. Margin = 22% of (GMV - discount) + delivery fee - rider - ₹7 packaging - "
           "night store cost (₹2,300 per store-night, shared across that store-night's orders; refunds not deducted). "
           "Repeat rate = share of customers with 2+ orders inside the current selection.")

if len(f) == 0:
    st.info("No orders match these filters.")
    st.stop()

overview, drill, ask = st.tabs(["Trends", "Drill-down", "Ask the data"])
with overview:
    w = table(f, "week").set_index("week")
    st.subheader("Orders per week")
    st.bar_chart(w["orders"])
    st.subheader("Contribution margin per order (₹)")
    st.line_chart(w["margin"])
    st.subheader("Margin per order (₹): city × hour band")
    st.dataframe(f.pivot_table(index="city", columns="band", values="margin").round(2))
    st.subheader("By city")
    st.dataframe(table(f, "city"), hide_index=True)
    st.subheader("By hour band")
    st.dataframe(table(f, "band"), hide_index=True)
    st.subheader("By experiment group")
    st.dataframe(table(f, "group"), hide_index=True)

with drill:
    c1 = st.selectbox("1. Choose a city", sorted(f.city.unique()))
    in_city = f[f.city == c1]
    st.dataframe(table(in_city, "store_id"), hide_index=True)
    s1 = st.selectbox("2. Choose a store", sorted(in_city.store_id.unique()))
    in_store = in_city[in_city.store_id == s1]
    st.dataframe(table(in_store, "order_date"), hide_index=True)
    st.subheader("3. Orders by hour for this store")
    st.bar_chart(in_store.groupby("hour").size())

with ask:
    st.write("Ask about orders, GMV, AOV, margin, repeat rate or on-time %. You can add a city, night or day, "
             "free delivery or control, and a week number. This is a simple keyword matcher, not a language model; "
             "it uses all 16 weeks unless you name a week or say 'since launch', and ignores the sidebar filters.")
    q = st.text_input("Question", placeholder="margin for night orders in Mumbai since launch")
    if q:
        t = q.lower()
        metric = next((m for words, m in [(("margin", "profit", "money"), "margin"), (("aov", "average order"), "aov"),
                      (("gmv", "sales", "revenue"), "gmv"), (("repeat",), "repeat"),
                      (("on-time", "on time", "ontime"), "ontime"), (("order",), "orders")]
                      if any(w in t for w in words)), None)
        if metric is None:
            st.info("I did not find a metric in that question.")
        else:
            x, used = data, []
            for name in cities:
                if name.lower() in t:
                    x, used = x[x.city == name], used + [name]
            if re.search(r"\bnight\b", t):
                x, used = x[x.hour < 4], used + ["night"]
            elif re.search(r"\bday(time)?\b", t):
                x, used = x[x.hour >= 4], used + ["day"]
            if "free" in t:
                x, used = x[x.group == "free_delivery"], used + ["free delivery group"]
            elif "control" in t:
                x, used = x[x.group == "control"], used + ["control group"]
            m = re.search(r"week\s*(\d+)", t)
            if m:
                x, used = x[x.week == int(m.group(1))], used + [f"week {m.group(1)}"]
            elif "launch" in t:
                x, used = x[x.week >= 9], used + ["since launch"]
            if len(x) == 0:
                st.info("No orders match that question.")
            else:
                st.success(f"{metric}: {kpis(x)[metric]:,.2f}  ({', '.join(used) or 'all orders'}; {len(x):,} orders)")
