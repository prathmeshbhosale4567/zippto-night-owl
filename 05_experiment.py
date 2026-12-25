"""Zippto Night Owl - step 5 (M4): did free night delivery work?
Run from the repo root after 03_margin.py:  python 05_experiment.py      (optional: pip install matplotlib for the chart)
Creates experiment_results.csv, experiment_weekly.csv and novelty_chart.png.

Method in one line: compare ALL assigned users (whether or not they ever ordered at night) in the
free_delivery group against the control group, since launch (28 Sep), using per-user numbers.
"""
import math
import duckdb
import numpy as np
import pandas as pd

LAUNCH = "DATE '2026-09-28'"
B = 2000                                   # bootstrap repeats
rng = np.random.default_rng(42)

con = duckdb.connect()
for name, f in [('o', 'clean_orders'), ('ex', 'experiment_assignment'), ('cu', 'customers'), ('m', 'order_margin')]:
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_csv('data/{f}.csv')")

# ---- one row per assigned user (42,000) --------------------------------------------------------
users = con.execute(f"""
SELECT e.customer_id, e.experiment_group AS grp, cu.city,
       date_diff('day', cu.signup_date, {LAUNCH}) AS tenure_days,
       COALESCE(p.orders, 0) AS pre_orders, COALESCE(p.gmv, 0) AS pre_gmv,
       COALESCE(n.orders, 0) AS night_orders, COALESCE(n.gmv, 0) AS night_gmv, COALESCE(n.margin, 0) AS night_margin,
       COALESCE(d.orders, 0) AS day_orders, COALESCE(d.margin, 0) AS day_margin
FROM ex e JOIN cu USING (customer_id)
LEFT JOIN (SELECT customer_id, COUNT(*) AS orders, SUM(gmv) AS gmv FROM o
           WHERE status = 'DELIVERED' AND order_date < {LAUNCH} GROUP BY 1) p USING (customer_id)
-- margin here = contribution BEFORE the fixed night store bill (that bill is the same whichever group a user is in)
LEFT JOIN (SELECT customer_id, COUNT(*) AS orders, SUM(gmv) AS gmv, SUM(contribution + store_cost) AS margin
           FROM m WHERE is_night GROUP BY 1) n USING (customer_id)
LEFT JOIN (SELECT customer_id, COUNT(*) AS orders, SUM(contribution) AS margin
           FROM m WHERE NOT is_night AND order_date >= {LAUNCH} GROUP BY 1) d USING (customer_id)
ORDER BY customer_id""").df()
users['converted'] = (users.night_orders > 0).astype(float)
is_free = (users.grp == 'free_delivery').to_numpy()
free, ctrl = users[is_free], users[~is_free]

def compare(a, b):
    """difference in means, 95% confidence interval and p-value (normal approximation, fine for 21,000 users per group)"""
    d = a.mean() - b.mean()
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return d, d - 1.96 * se, d + 1.96 * se, math.erfc(abs(d / se) / math.sqrt(2))

rows = []
def record(section, metric, a, b, d, lo, hi, p, note=""):
    rows.append(dict(section=section, metric=metric, control=b, free_delivery=a, difference=d,
                     ci_low=lo, ci_high=hi, p_value=p, note=note))

# ---- 1. was the split fair? ----------------------------------------------------------------------
n_free, n = len(free), len(users)
z = (n_free - n / 2) / math.sqrt(n * 0.25)
print(f"1. RANDOMISATION\n   group sizes: control {len(ctrl):,}, free_delivery {n_free:,}; z = {z:.2f} (|z| < 1.96 means no sign of a broken 50/50 split)")
record('randomisation', 'group size (free_delivery vs 21,000 expected)', n_free, n / 2, n_free - n / 2, None, None, math.erfc(abs(z) / math.sqrt(2)))
ct = pd.crosstab(users.city, users.grp).to_numpy()
exp = ct.sum(1, keepdims=True) * ct.sum(0, keepdims=True) / ct.sum()
chi = ((ct - exp) ** 2 / exp).sum()                                   # 3 degrees of freedom (4 cities)
p_city = math.erfc(math.sqrt(chi / 2)) + math.sqrt(2 * chi / math.pi) * math.exp(-chi / 2)
print(f"   city mix: chi-square = {chi:.2f}, p = {p_city:.2f}")
record('randomisation', 'city mix (chi-square test)', None, None, chi, None, None, p_city)
for col, label in [('pre_orders', 'orders per user BEFORE launch'), ('pre_gmv', 'GMV per user BEFORE launch'), ('tenure_days', 'days since signup')]:
    d, lo, hi, p = compare(free[col], ctrl[col])
    print(f"   {label}: control {ctrl[col].mean():.2f}, free {free[col].mean():.2f}, difference {d:+.2f}, p = {p:.3f}")
    record('randomisation', label, free[col].mean(), ctrl[col].mean(), d, lo, hi, p)

# ---- 2. effects ------------------------------------------------------------------------------------
print("\n2. EFFECT OF FREE DELIVERY (per assigned user, since launch)")
metrics = [('night conversion (share with 1+ night order)', 'converted'),
           ('night orders per user', 'night_orders'),
           ('night GMV per user', 'night_gmv'),
           ('night margin per user, before store bill', 'night_margin'),
           ('day orders per user (does it steal day orders?)', 'day_orders'),
           ('day margin per user', 'day_margin')]
for label, col in metrics:
    d, lo, hi, p = compare(free[col], ctrl[col])
    print(f"   {label}: control {ctrl[col].mean():.4f}, free {free[col].mean():.4f}, diff {d:+.4f} (95% CI {lo:+.4f} to {hi:+.4f}), p = {p:.4f}")
    record('effect', label, free[col].mean(), ctrl[col].mean(), d, lo, hi, p)
total = users.night_margin + users.day_margin
d, lo, hi, p = compare(total[is_free], total[~is_free])
print(f"   total margin per user (night + day), before store bill: control {total[~is_free].mean():.2f}, free {total[is_free].mean():.2f}, diff {d:+.2f} (95% CI {lo:+.2f} to {hi:+.2f}), p = {p:.4f}")
record('effect', 'total margin per user (night + day), before store bill', total[is_free].mean(), total[~is_free].mean(), d, lo, hi, p)
per_buyer = lambda g: g.night_orders[g.night_orders > 0].mean()
print(f"   night orders per night customer: control {per_buyer(ctrl):.2f}, free {per_buyer(free):.2f}  (descriptive only)")

# adjusted check: same comparison after allowing for city, tenure and past orders (OLS, robust standard errors)
X = np.column_stack([np.ones(n), is_free, pd.get_dummies(users.city, drop_first=True).to_numpy(float),
                     users.tenure_days, users.pre_orders])
y = users.night_orders.to_numpy(float)
XtX_inv = np.linalg.inv(X.T @ X)
beta = XtX_inv @ X.T @ y
res = y - X @ beta
cov = XtX_inv @ (X.T * res ** 2) @ X @ XtX_inv * n / (n - X.shape[1])
se_adj = math.sqrt(cov[1, 1])
print(f"   adjusted night orders per user: {beta[1]:+.4f} (95% CI {beta[1]-1.96*se_adj:+.4f} to {beta[1]+1.96*se_adj:+.4f}) vs unadjusted {free.night_orders.mean()-ctrl.night_orders.mean():+.4f}")
record('check', 'night orders per user, adjusted for city, tenure, past orders', None, None, beta[1], beta[1] - 1.96 * se_adj, beta[1] + 1.96 * se_adj,
       math.erfc(abs(beta[1] / se_adj) / math.sqrt(2)))

# ---- 3. bootstrap: confidence intervals for lifts and ratios, plus the week-by-week (novelty) check --------
wk = con.execute("""SELECT customer_id, week_start, COUNT(*) AS orders, SUM(contribution + store_cost) AS margin
                    FROM m WHERE is_night GROUP BY 1, 2""").df()
weeks = sorted(wk.week_start.unique())
def by_week(col):
    t = wk.pivot_table(index='customer_id', columns='week_start', values=col, fill_value=0)
    return t.reindex(users.customer_id, fill_value=0)[weeks].to_numpy(float)
ow, mw = by_week('orders'), by_week('margin')
W = len(weeks)
cols = np.column_stack([users.night_orders, users.night_gmv, users.night_margin, ow, mw])   # 0,1,2 | orders by week | margin by week
F, C = cols[is_free], cols[~is_free]

def boot_stats(F, C):
    mf, mc = F.mean(0), C.mean(0)
    lift = mf[0] / mc[0] - 1
    aov_diff = F[:, 1].sum() / F[:, 0].sum() - C[:, 1].sum() / C[:, 0].sum()
    first = (mf[3] + mf[4]) / (mc[3] + mc[4]) - 1                  # weeks 1-2 after launch
    last = (mf[3 + W - 2] + mf[3 + W - 1]) / (mc[3 + W - 2] + mc[3 + W - 1]) - 1   # last 2 weeks
    weekly = mf[3:3 + W] / mc[3:3 + W] - 1
    return np.concatenate([[lift, aov_diff, first, last, first - last], weekly])

point = boot_stats(F, C)
draws = np.array([boot_stats(F[rng.integers(0, len(F), len(F))], C[rng.integers(0, len(C), len(C))]) for _ in range(B)])
lo, hi = np.percentile(draws, [2.5, 97.5], axis=0)
names = ['lift in night orders per user', 'night AOV difference (INR)', 'lift, first 2 weeks', 'lift, last 2 weeks', 'first-2-weeks lift minus last-2-weeks lift']
print("\n3. LIFTS WITH BOOTSTRAP 95% CONFIDENCE INTERVALS")
for i, nm in enumerate(names):
    sc = 100 if 'AOV' not in nm else 1
    print(f"   {nm}: {point[i]*sc:+.2f}{'%' if sc == 100 else ''} (95% CI {lo[i]*sc:+.2f} to {hi[i]*sc:+.2f})")
    record('lift', nm, None, None, point[i], lo[i], hi[i], None)

weekly = []
print("\n4. NOVELTY CHECK: night orders per user, week by week since launch")
for k, wstart in enumerate(weeks):
    d, dlo, dhi, p = compare(pd.Series(ow[is_free, k]), pd.Series(ow[~is_free, k]))
    mdiff = mw[is_free, k].mean() - mw[~is_free, k].mean()
    weekly.append(dict(week_start=str(wstart)[:10], week_number=k + 1, control_orders_per_user=ow[~is_free, k].mean(),
                       free_orders_per_user=ow[is_free, k].mean(), lift_pct=point[5 + k] * 100,
                       lift_ci_low=lo[5 + k] * 100, lift_ci_high=hi[5 + k] * 100, p_value=p,
                       conversion_control=(ow[~is_free, k] > 0).mean(), conversion_free=(ow[is_free, k] > 0).mean(),
                       margin_diff_per_user=mdiff))
wdf = pd.DataFrame(weekly)
print(wdf[['week_number', 'week_start', 'control_orders_per_user', 'free_orders_per_user', 'lift_pct', 'lift_ci_low', 'lift_ci_high', 'margin_diff_per_user']].round(3).to_string(index=False))
wdf.to_csv('experiment_weekly.csv', index=False)

# ---- 4. why the margin falls, and what it would take to break even -----------------------------------------
c_ctrl = ctrl.night_margin.sum() / ctrl.night_orders.sum()          # margin per night order, before store bill
c_free = free.night_margin.sum() / free.night_orders.sum()
fee = con.execute("SELECT AVG(delivery_fee) FROM m WHERE is_night AND experiment_group = 'control'").fetchone()[0]
o_f, o_c = free.night_orders.mean(), ctrl.night_orders.mean()
print(f"\n5. WHY THE MARGIN FALLS (per assigned user, before store bill)")
print(f"   margin per night order: control {c_ctrl:.2f}, free {c_free:.2f}")
print(f"   fee given away: {o_f:.3f} orders x {fee:.0f} = -{o_f*fee:.2f};  extra orders: {o_f-o_c:.3f} x {c_ctrl:.2f} = +{(o_f-o_c)*c_ctrl:.2f};  net {(o_f-o_c)*c_ctrl - o_f*fee:+.2f} (measured {free.night_margin.mean()-ctrl.night_margin.mean():+.2f})")
print(f"   break-even: free delivery needs {c_ctrl/c_free-1:+.0%} more night orders to pay for itself; measured lift is {point[0]:+.1%} overall and {point[3]:+.1%} in the last 2 weeks")
record('breakeven', 'lift needed for free delivery to break even', None, None, c_ctrl / c_free - 1, None, None, None)

pd.DataFrame(rows).to_csv('experiment_results.csv', index=False)

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = wdf.week_number
    ax.errorbar(x, wdf.lift_pct, yerr=[wdf.lift_pct - wdf.lift_ci_low, wdf.lift_ci_high - wdf.lift_pct], fmt='o-', capsize=4, color='#c2185b')
    ax.axhline(0, color='grey', lw=1)
    ax.set_xlabel('Week since night launch (1 = week of 28 Sep)')
    ax.set_ylabel('% more night orders per user than control')
    ax.set_title('Free-delivery lift fades week by week (95% CI)')
    fig.savefig('novelty_chart.png', dpi=150, bbox_inches='tight')
    print("\nSaved novelty_chart.png")
except ImportError:
    print("\n(Chart skipped: run  pip install matplotlib  and rerun to get novelty_chart.png)")
