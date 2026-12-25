"""Experiment readout and bonus analyses. Run after run_sql.py:  python analysis.py"""
import json, pathlib, sqlite3
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

ROOT = pathlib.Path(__file__).parent; OUT = ROOT
db = sqlite3.connect(OUT / "zippto.db")
o = pd.read_sql("select * from orders_econ", db, parse_dates=["ts_ist", "order_date"])
e = pd.read_sql("select customer_id, experiment_group g from experiment", db)
cust = pd.read_sql("select * from customers", db)
o["var_cm"] = o.net_revenue - o.rider_cost - o.packaging_cost      # excludes fixed store cost
o["cm"] = o.var_cm - o.store_cost
post, pre = o[o.since_launch == 1], o[o.since_launch == 0]
night = post[post.is_night == 1]
R = {}

# ---------- randomisation ----------
n = e.g.value_counts()
R["srm"] = dict(free=int(n.free_delivery), control=int(n.control),
                p=stats.chisquare([n.free_delivery, n.control]).pvalue)
u = e.merge(cust, on="customer_id")
u["tenure"] = (pd.Timestamp("2026-09-28") - pd.to_datetime(u.signup_date)).dt.days
pu = pre.groupby("customer_id").agg(pre_orders=("gmv", "size"), pre_gmv=("gmv", "sum"))
u = u.join(pu, on="customer_id").fillna({"pre_orders": 0, "pre_gmv": 0})
u["pre_active"] = (u.pre_orders > 0).astype(float)
bal = []
for col, label in [("pre_orders","Orders per user, 8 weeks before"),("pre_gmv","GMV per user before (INR)"),
                   ("pre_active","Share who ordered before"),("tenure","Days since signup")]:
    a, b = u[u.g=="free_delivery"][col], u[u.g=="control"][col]
    bal.append(dict(check=label, free=a.mean(), control=b.mean(), p=stats.ttest_ind(a,b,equal_var=False).pvalue))
bal.append(dict(check="City mix (chi-square)", free=np.nan, control=np.nan,
                p=stats.chi2_contingency(pd.crosstab(u.city,u.g))[1]))
R["balance"] = bal

# ---------- per-user outcomes (intention to treat: every assigned user counts) ----------
def per_user(df, name, col=None):
    g = df.groupby("customer_id")
    return (g.size() if col is None else g[col].sum()).rename(name)
for s_ in [per_user(night,"night_orders"), per_user(night,"night_gmv","gmv"),
           per_user(night,"night_var","var_cm"), per_user(night,"night_cm","cm"),
           per_user(post,"all_orders"), per_user(post,"all_cm","cm"), per_user(post,"all_var","var_cm"),
           per_user(post[post.is_night==0],"day_orders")]:
    u = u.join(s_, on="customer_id")
cols = ["night_orders","night_gmv","night_var","night_cm","all_orders","all_cm","all_var","day_orders"]
u[cols] = u[cols].fillna(0)
u["converted"] = (u.night_orders > 0).astype(float)
F, C = u[u.g=="free_delivery"], u[u.g=="control"]

def diff(a, b, label):
    a, b = np.asarray(a,float), np.asarray(b,float)
    ma, mb = a.mean(), b.mean(); va, vb = a.var(ddof=1)/len(a), b.var(ddof=1)/len(b)
    d = ma-mb; se = np.sqrt(va+vb)
    lift = ma/mb-1; se_l = np.sqrt(va/mb**2 + ma**2*vb/mb**4)          # delta method
    return dict(metric=label, free=ma, control=mb, diff=d, lo=d-1.96*se, hi=d+1.96*se,
                lift=100*lift, lift_lo=100*(lift-1.96*se_l), lift_hi=100*(lift+1.96*se_l),
                p=2*stats.norm.sf(abs(d/se)))

# ratio metrics (per order) with users as the unit: bootstrap over users
rng = np.random.default_rng(42)
def ratio(num, den, label, B=4000):
    def boot(df):
        x, y = df[num].to_numpy(), df[den].to_numpy()
        out = np.empty(B)
        for i in range(B):
            k = rng.integers(0, len(x), len(x)); out[i] = x[k].sum()/y[k].sum()
        return x.sum()/y.sum(), out
    a, ba = boot(F); b, bb = boot(C); d = ba-bb; l = (ba/bb-1)*100
    se = d.std(ddof=1)
    return dict(metric=label, free=a, control=b, diff=a-b, lo=np.quantile(d,.025), hi=np.quantile(d,.975),
                lift=100*(a/b-1), lift_lo=np.quantile(l,.025), lift_hi=np.quantile(l,.975),
                p=2*stats.norm.sf(abs((a-b)/se)))

R["effects"] = [
    diff(F.converted, C.converted, "Night conversion (share of users with a night order)"),
    diff(F.night_orders, C.night_orders, "Night orders per assigned user"),
    ratio("night_gmv","night_orders","Night AOV (INR)"),
    ratio("night_var","night_orders","Night margin per order, before store cost (INR)"),
    ratio("night_cm","night_orders","Night margin per order, after store cost (INR)"),
    diff(F.night_var, C.night_var, "Night margin per user, before store cost (INR)"),
    diff(F.night_cm, C.night_cm, "Night margin per user, after store cost (INR)"),
    diff(F.all_var, C.all_var, "All-day margin per user, before store cost (INR)"),
    diff(F.day_orders, C.day_orders, "Day orders per user"),
    diff(F.all_orders, C.all_orders, "All orders per user"),
]
R["freq_among_night_buyers"] = diff(F[F.converted==1].night_orders, C[C.converted==1].night_orders,
                                    "Night orders per night buyer")

# covariate-adjusted lift (checks the small pre-period imbalance)
import statsmodels.formula.api as smf
u["free"] = (u.g=="free_delivery").astype(int)
mod = smf.ols("night_orders ~ free + pre_orders + pre_active + tenure + city", u).fit(cov_type="HC1")
base = C.night_orders.mean(); ci = mod.conf_int().loc["free"]
R["adjusted"] = dict(diff=mod.params["free"], lift=100*mod.params["free"]/base, lo=100*ci[0]/base, hi=100*ci[1]/base)

# ---------- novelty: lift by week ----------
weeks = []
for w, d in night.groupby("week"):
    c = d.groupby("customer_id").size()
    x = diff(F.customer_id.map(c).fillna(0), C.customer_id.map(c).fillna(0), int(w))
    weeks.append(dict(week=int(w)-8, free=x["free"], control=x["control"], lift=x["lift"],
                      lo=x["lift_lo"], hi=x["lift_hi"]))
R["weekly"] = weeks
wk = pd.DataFrame(weeks)
slope = stats.linregress(wk.week, wk.lift)
R["novelty"] = dict(slope=slope.slope, p=slope.pvalue, first2=wk.lift[:2].mean(), last4=wk.lift[-4:].mean())
# per-user change between weeks 1-2 and weeks 7-8, compared across groups
early = night[night.week.isin([9,10])].groupby("customer_id").size()
late = night[night.week.isin([15,16])].groupby("customer_id").size()
chg = lambda G: G.customer_id.map(late).fillna(0) - G.customer_id.map(early).fillna(0)
R["novelty"]["did"] = diff(chg(F), chg(C), "change")

# ---------- incremental economics of free delivery ----------
R["night_total"] = dict(
    orders=len(night), cm_total=float(night.cm.sum()), var_total=float(night.var_cm.sum()),
    store_total=float(night.store_cost.sum()), cm=float(night.cm.mean()), var=float(night.var_cm.mean()))
# Scenario: everyone behaves like control (fee charged), same store cost
for name, G in [("control_scenario", C), ("free_scenario", F)]:
    orders = G.night_orders.mean()*len(u); var = G.night_var.mean()*len(u)
    R[name] = dict(orders=orders, total=var-R["night_total"]["store_total"],
                   per_order=(var-R["night_total"]["store_total"])/orders)
R["breakeven_orders_per_store_night"] = float(2300/C.night_var.sum()*C.night_orders.sum())
R["current_orders_per_store_night"] = len(night)/896
R["city"] = (night.groupby("city").agg(orders=("cm","size"), var=("var_cm","mean"), store=("store_cost","mean"), cm=("cm","mean"), total=("cm","sum"))
             .reset_index().to_dict("records"))
ctl = night[night.experiment_group=="control"]
R["city_control_var"] = ctl.groupby("city").var_cm.mean().to_dict()
R["refund_sensitivity"] = dict(base=float(night.cm.mean()), margin_lost=float((night.cm-0.22*night.refunded).mean()),
                               full_lost=float((night.cm-night.refunded).mean()))

# scenario: fee charged to everyone, by city (control-group behaviour scaled to all users)
sc = []
for city, G in C.groupby("city"):
    n_all = (u.city==city).sum(); orders = G.night_orders.mean()*n_all; var = G.night_var.mean()*n_all
    store = 2300.0*len(night[night.city==city][["store_id","order_date"]].drop_duplicates())
    sc.append(dict(city=city, orders=orders, total=var-store, per_order=(var-store)/orders,
                   per_store_night=orders/(store/2300), breakeven=2300/(var/orders)))
R["city_fee_scenario"] = sc

# ---------- bonus 1: do night users order more in the day too? ----------
night_users = set(night.customer_id)
u["is_night_user"] = u.customer_id.isin(night_users)
pre_day = pre[pre.is_night==0].groupby("customer_id").size()
u["pre_day"] = u.customer_id.map(pre_day).fillna(0)
R["habit"] = (u.groupby("is_night_user")[["pre_day","day_orders"]].mean()
              .assign(users=u.groupby("is_night_user").size()).reset_index().to_dict("records"))

# ---------- bonus 2: 4-week night demand forecast ----------
daily = night.groupby("order_date").size().asfreq("D", fill_value=0).astype(float)
def fit(train, horizon, trend):
    t = np.arange(len(train)); dow = train.index.dayofweek
    X = np.column_stack([np.eye(7)[dow]] + ([t] if trend else []))
    beta = np.linalg.lstsq(X, train.values, rcond=None)[0]
    fut = pd.date_range(train.index[-1]+pd.Timedelta("1D"), periods=horizon)
    Xf = np.column_stack([np.eye(7)[fut.dayofweek]] + ([np.arange(len(train), len(train)+horizon)] if trend else []))
    return pd.Series(Xf@beta, fut), train.values - X@beta
def level(train, horizon):
    # day-of-week pattern, level taken from the last 28 days
    dow = train/train.rolling(7, center=True).mean(); f = dow.groupby(dow.index.dayofweek).mean(); f /= f.mean()
    base = (train[-28:]/f.reindex(train[-28:].index.dayofweek).values).mean()
    fut = pd.date_range(train.index[-1]+pd.Timedelta("1D"), periods=horizon)
    return pd.Series(base*f.reindex(fut.dayofweek).values, fut), train[-28:].values - base*f.reindex(train[-28:].index.dayofweek).values
models = {"weekday + trend": lambda tr,h: fit(tr,h,True), "weekday, flat": lambda tr,h: fit(tr,h,False),
          "weekday, last-28-day level": level}
test = daily[-14:]
R["backtest"] = {k: float((abs(m(daily[:-14],14)[0]-test)/test).mean()*100) for k,m in models.items()}
best = min(R["backtest"], key=R["backtest"].get)
fc, res = models[best](daily, 28); band = 1.96*np.std(res, ddof=1)
pd.DataFrame({"date":fc.index.date, "forecast":fc.round(0).values, "low":(fc-band).round(0).values,
              "high":(fc+band).round(0).values}).to_csv(OUT/"forecast.csv", index=False)
R["forecast"] = dict(model=best, weekly=[round(float(fc[i:i+7].sum())) for i in range(0,28,7)],
                     last_week=float(daily[-7:].sum()), band=float(band))
R["weekly_orders"] = night.groupby("week").size().tolist()

# ---------- charts ----------
plt.rcParams.update({"font.size":9, "axes.spines.top":False, "axes.spines.right":False})
def save(name): plt.tight_layout(); plt.savefig(OUT/name, dpi=170); plt.close()
plt.figure(figsize=(6.5,2.8))
plt.errorbar(wk.week, wk.lift, yerr=[wk.lift-wk.lo, wk.hi-wk.lift], marker="o", capsize=3, color="#1f5bf0")
plt.axhline(0, color="grey", lw=.8); plt.xlabel("Week since launch"); plt.ylabel("Lift in night orders/user (%)"); save("weekly_lift.png")
c = pd.DataFrame(R["city"]).sort_values("cm")
plt.figure(figsize=(6.5,2.6)); plt.barh(c.city, c.cm, color=["#c0392b" if v<0 else "#1e8449" for v in c.cm])
plt.axvline(0,color="black",lw=.8); plt.xlabel("Night contribution margin per order (INR)"); save("city_margin.png")
plt.figure(figsize=(6.5,2.6)); plt.plot(daily.index, daily.values, color="#444", label="Actual")
plt.plot(fc.index, fc.values, color="#1f5bf0", label="Forecast")
plt.fill_between(fc.index, fc-band, fc+band, alpha=.2, color="#1f5bf0"); plt.legend(frameon=False)
plt.ylabel("Night orders per day"); plt.gcf().autofmt_xdate(); save("forecast.png")

(OUT/"results.json").write_text(json.dumps(R, indent=2, default=float))

# compact files for the dashboard (ids replaced by integers)
app = o[["customer_id","store_id","store_cost","order_date","week","city","is_night","experiment_group","gmv","refunded","on_time","net_revenue","rider_cost","packaging_cost","hour"]].copy()
app["customer_id"] = pd.factorize(app.customer_id)[0]
app["order_date"] = app.order_date.dt.date
app.round(2).to_csv(ROOT/"orders.csv.gz", index=False)
