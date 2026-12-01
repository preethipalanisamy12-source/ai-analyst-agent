"""Analysis functions: ALL numbers come from pandas, never from the AI.

Every function takes the standardized table `df` (columns named date, revenue,
customer, ...) and returns a dict:
    title  - heading shown to the user
    table  - small pandas table (or None)
    chart  - plotly figure (or None)
    facts  - list of plain sentences with the key numbers (the AI explains these)
"""
from collections import Counter
from itertools import combinations
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

TPL, BLUE, RED, GREY = "plotly_white", "#1f4e79", "#c0392b", "#7f8c8d"


def _res(title, table=None, chart=None, facts=None):
    if chart is not None:
        chart.update_layout(template=TPL, margin=dict(l=10, r=10, t=40, b=10), title=title)
    return {"title": title, "table": table, "chart": chart, "facts": facts or []}


def _dated(df):
    return df.dropna(subset=["date"])


def _monthly(df, col="revenue"):
    return _dated(df).set_index("date")[col].resample("MS").sum()


def _complete_months(df):
    """Monthly revenue without a partial last month (so trends are not distorted)."""
    d = _dated(df)
    m = d.set_index("date")["revenue"].resample("MS").sum()
    last = d["date"].max()
    partial = last.normalize() < (last + pd.offsets.MonthEnd(0)).normalize()
    return (m.iloc[:-1] if partial and len(m) > 1 else m), partial


def _pct(a, b):
    return (a / b - 1) * 100 if b else float("nan")


def _group_bar(df, col, label, top=10):
    g = df.groupby(col)["revenue"].sum().sort_values(ascending=False)
    share = g / g.sum() * 100
    t = pd.DataFrame({label: g.index, "Revenue": g.values.round(0), "Share %": share.values.round(1)}).head(top)
    fig = px.bar(t, x=label, y="Revenue", text="Share %", color_discrete_sequence=[BLUE])
    fig.update_traces(texttemplate="%{text}%", textposition="outside")
    return g, share, t, fig


# ---------------------------------------------------------------- sales
def kpi_summary(df):
    rev = df["revenue"].sum()
    orders = df["order_id"].nunique() if "order_id" in df else len(df)
    rows = [("Total revenue", f"{rev:,.0f}"), ("Orders", f"{orders:,}"), ("Average order value", f"{rev / orders:,.2f}")]
    facts = [f"Total revenue is {rev:,.0f} across {orders:,} orders (average order value {rev / orders:,.2f})."]
    if "customer" in df:
        c = df["customer"].nunique()
        rows.append(("Customers", f"{c:,}"))
        facts.append(f"There are {c:,} distinct customers; revenue per customer is {rev / c:,.2f}.")
    if "cost" in df and df["cost"].notna().any():
        profit = rev - df["cost"].sum()
        rows.append(("Gross profit", f"{profit:,.0f}"))
        rows.append(("Gross margin", f"{profit / rev:.1%}"))
        facts.append(f"Gross profit is {profit:,.0f}, a margin of {profit / rev:.1%}.")
    d = _dated(df)
    if len(d):
        rows.append(("Period", f"{d['date'].min():%d %b %Y} to {d['date'].max():%d %b %Y}"))
    return _res("Business snapshot", pd.DataFrame(rows, columns=["Metric", "Value"]), None, facts)


def revenue_trend(df):
    m = _monthly(df)
    cm, partial = _complete_months(df)
    t = m.rename("Revenue").round(0).reset_index().rename(columns={"date": "Month"})
    fig = px.line(t, x="Month", y="Revenue", markers=True, color_discrete_sequence=[BLUE])
    facts = [f"Best month: {cm.idxmax():%b %Y} ({cm.max():,.0f}); weakest month: {cm.idxmin():%b %Y} ({cm.min():,.0f})."]
    if len(cm) >= 6:
        a, b = cm.iloc[-3:].sum(), cm.iloc[-6:-3].sum()
        facts.append(f"The last 3 complete months total {a:,.0f}, {_pct(a, b):+.1f}% versus the 3 months before.")
    if len(cm) >= 13:
        a, b = cm.iloc[-1], cm.iloc[-13]
        facts.append(f"Latest complete month ({cm.index[-1]:%b %Y}) is {_pct(a, b):+.1f}% versus the same month a year earlier.")
    if partial:
        facts.append("The most recent month is incomplete, so it is shown but left out of comparisons.")
    return _res("Revenue trend by month", t, fig, facts)


def growth_mom(df):
    cm, _ = _complete_months(df)
    g = (cm.pct_change() * 100).dropna()
    t = pd.DataFrame({"Month": g.index, "Growth %": g.values.round(1)})
    fig = px.bar(t, x="Month", y="Growth %", color_discrete_sequence=[BLUE])
    facts = [f"Average month-over-month growth is {g.mean():+.1f}% (median {g.median():+.1f}%).",
             f"{int((g > 0).sum())} of {len(g)} months grew versus the previous month.",
             f"Strongest jump: {g.idxmax():%b %Y} ({g.max():+.1f}%); sharpest fall: {g.idxmin():%b %Y} ({g.min():+.1f}%)."]
    if len(cm) >= 13:
        yoy = _pct(cm.iloc[-6:].sum(), cm.iloc[-18:-12].sum()) if len(cm) >= 18 else None
        if yoy is not None and not np.isnan(yoy):
            facts.append(f"The latest 6 months are {yoy:+.1f}% versus the same 6 months a year earlier (this removes seasonality).")
    return _res("Month-over-month growth", t.tail(24), fig, facts)


def aov_trend(df):
    d = _dated(df)
    m = d.set_index("date").resample("MS").agg(revenue=("revenue", "sum"), orders=("order_id", "nunique"))
    m["AOV"] = (m["revenue"] / m["orders"]).round(2)
    t = m["AOV"].reset_index().rename(columns={"date": "Month"})
    fig = px.line(t, x="Month", y="AOV", markers=True, color_discrete_sequence=[BLUE])
    facts = [f"Average order value ranges from {m['AOV'].min():,.2f} to {m['AOV'].max():,.2f}; latest is {m['AOV'].iloc[-1]:,.2f}.",
             f"Overall average order value is {d['revenue'].sum() / d['order_id'].nunique():,.2f}."]
    return _res("Average order value by month", t, fig, facts)


def weekday_pattern(df):
    d = _dated(df)
    daily = d.groupby(d["date"].dt.normalize())["revenue"].sum()
    by = daily.groupby(daily.index.day_name()).mean()
    order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    by = by.reindex(order)
    t = pd.DataFrame({"Day": by.index, "Avg daily revenue": by.values.round(0)})
    fig = px.bar(t, x="Day", y="Avg daily revenue", color_discrete_sequence=[BLUE])
    facts = [f"Best day: {by.idxmax()} (average {by.max():,.0f}); slowest: {by.idxmin()} (average {by.min():,.0f}).",
             f"{by.idxmax()} sells {_pct(by.max(), by.min()):.0f}% more than {by.idxmin()}."]
    return _res("Average revenue by day of week", t, fig, facts)


def seasonality(df):
    cm, _ = _complete_months(df)
    by = cm.groupby(cm.index.month).mean()
    idx = (by / by.mean() * 100).round(0)
    names = [pd.Timestamp(2000, m, 1).strftime("%b") for m in idx.index]
    t = pd.DataFrame({"Month": names, "Index (100 = average month)": idx.values})
    fig = px.bar(t, x="Month", y="Index (100 = average month)", color_discrete_sequence=[BLUE])
    fig.add_hline(y=100, line_dash="dot", line_color=GREY)
    top, low = idx.sort_values(ascending=False), idx.sort_values()
    nm = lambda m: pd.Timestamp(2000, m, 1).strftime("%B")
    facts = [f"Peak months: {nm(top.index[0])} (index {top.iloc[0]:.0f}), {nm(top.index[1])} ({top.iloc[1]:.0f}), {nm(top.index[2])} ({top.iloc[2]:.0f}).",
             f"Slowest months: {nm(low.index[0])} ({low.iloc[0]:.0f}) and {nm(low.index[1])} ({low.iloc[1]:.0f}). An index of 100 equals an average month."]
    return _res("Seasonality by calendar month", t, fig, facts)


# ------------------------------------------------------------- products
def top_products(df):
    g, share, t, fig = _group_bar(df, "product", "Product")
    facts = [f"Top product is {g.index[0]} with {g.iloc[0]:,.0f} revenue ({share.iloc[0]:.1f}% of total).",
             f"The top 3 products ({', '.join(g.index[:3])}) bring {share.iloc[:3].sum():.1f}% of revenue.",
             f"There are {len(g)} products in total."]
    return _res("Best-selling products", t, fig, facts)


def bottom_products(df):
    g = df.groupby("product")["revenue"].sum().sort_values()
    share = g / g.sum() * 100
    t = pd.DataFrame({"Product": g.index, "Revenue": g.values.round(0), "Share %": share.values.round(2)}).head(10)
    fig = px.bar(t, x="Product", y="Revenue", color_discrete_sequence=[RED])
    facts = [f"Weakest product is {g.index[0]} ({g.iloc[0]:,.0f}, {share.iloc[0]:.2f}% of revenue).",
             f"{int((share < 2).sum())} of {len(g)} products each bring less than 2% of revenue."]
    return _res("Weakest products by revenue", t, fig, facts)


def category_share(df):
    g, share, t, _ = _group_bar(df, "category", "Category")
    fig = px.pie(t, names="Category", values="Revenue", hole=0.45)
    facts = [f"{g.index[0]} is the largest category at {share.iloc[0]:.1f}% of revenue.",
             "Share by category: " + "; ".join(f"{k} {v:.1f}%" for k, v in share.head(6).items()) + "."]
    return _res("Revenue share by category", t, fig, facts)


def basket_pairs(df):
    baskets = df.dropna(subset=["order_id", "product"]).groupby("order_id")["product"].apply(lambda s: sorted(set(s)))
    multi = baskets[baskets.str.len().between(2, 8)]
    if multi.empty:
        return _res("Products bought together", None, None, ["No orders contain more than one product, so no bought-together pairs exist."])
    cnt = Counter(p for items in multi for p in combinations(items, 2))
    single = Counter(p for items in baskets for p in items)
    rows = []
    for (a, b), n in cnt.most_common(10):
        lift = n * len(baskets) / (single[a] * single[b])
        rows.append((f"{a} + {b}", n, round(n / len(multi) * 100, 1), round(lift, 2)))
    t = pd.DataFrame(rows, columns=["Pair", "Orders together", "% of multi-item orders", "Lift"])
    fig = px.bar(t, x="Orders together", y="Pair", orientation="h", color_discrete_sequence=[BLUE])
    fig.update_yaxes(autorange="reversed")
    facts = [f"{len(multi):,} of {len(baskets):,} orders ({len(multi) / len(baskets):.0%}) contain 2 or more products.",
             f"Most common pair: {t.iloc[0, 0]} ({t.iloc[0, 1]} orders, lift {t.iloc[0, 3]}).",
             "Lift above 1 means the two products are bought together more often than chance; above 1.5 is a good bundle candidate."]
    return _res("Products bought together", t, fig, facts)


# ------------------------------------------------------------ customers
def new_customers_trend(df):
    d = _dated(df).dropna(subset=["customer"])
    first = d.groupby("customer")["date"].min().dt.to_period("M").dt.to_timestamp()
    cm, _ = _complete_months(df)
    m = first.value_counts().sort_index()
    m = m[m.index.isin(cm.index)]
    t = pd.DataFrame({"Month": m.index, "New customers": m.values})
    fig = px.bar(t, x="Month", y="New customers", color_discrete_sequence=[BLUE])
    facts = [f"{int(first.shape[0]):,} customers have bought at least once; on average {m.mean():,.0f} are new each month.",
             f"Most new customers: {m.idxmax():%b %Y} ({m.max()}); fewest: {m.idxmin():%b %Y} ({m.min()})."]
    facts.append("Note: in the first months of the data, every buyer looks new because earlier history is not included.")
    return _res("New customers per month", t, fig, facts)


def repeat_rate(df):
    d = df.dropna(subset=["customer", "order_id"])
    n = d.groupby("customer")["order_id"].nunique()
    rate = (n > 1).mean() * 100
    t = n.clip(upper=8).value_counts().sort_index().rename_axis("Orders (8 = 8 or more)").reset_index(name="Customers")
    fig = px.bar(t, x="Orders (8 = 8 or more)", y="Customers", color_discrete_sequence=[BLUE])
    rev = d.groupby("customer")["revenue"].sum()
    rep_share = rev[n[n > 1].index].sum() / rev.sum() * 100
    facts = [f"{rate:.1f}% of customers bought more than once; the average customer placed {n.mean():.2f} orders.",
             f"Repeat customers generate {rep_share:.1f}% of revenue.",
             f"{(n == 1).sum():,} customers bought only once."]
    return _res("Repeat purchase behaviour", t, fig, facts)


def top_customers_pareto(df):
    c = df.dropna(subset=["customer"]).groupby("customer")["revenue"].sum().sort_values(ascending=False)
    cum = c.cumsum() / c.sum() * 100
    n10 = max(1, int(len(c) * 0.10))
    n_80 = int((cum < 80).sum()) + 1
    t = pd.DataFrame({"Customer": c.index[:10], "Revenue": c.values[:10].round(0),
                      "Share %": (c.values[:10] / c.sum() * 100).round(2)})
    x = np.arange(1, len(c) + 1) / len(c) * 100
    fig = go.Figure(go.Scatter(x=x, y=cum.values, mode="lines", line=dict(color=BLUE)))
    fig.update_layout(xaxis_title="% of customers (best first)", yaxis_title="% of revenue")
    facts = [f"The top 10% of customers ({n10:,}) generate {cum.iloc[n10 - 1]:.1f}% of revenue.",
             f"{n_80:,} customers ({n_80 / len(c):.1%}) make up 80% of revenue.",
             f"The single biggest customer accounts for {c.iloc[0] / c.sum():.2%} of revenue."]
    return _res("Customer concentration (Pareto)", t, fig, facts)


def _rfm_table(df):
    d = _dated(df).dropna(subset=["customer"])
    now = d["date"].max()
    g = d.groupby("customer").agg(last=("date", "max"), revenue=("revenue", "sum"),
                                  freq=("order_id", "nunique") if "order_id" in d else ("date", "nunique"))
    g["recency"] = (now - g["last"]).dt.days
    sc = lambda s, asc: pd.qcut(s.rank(method="first", ascending=asc), 5, labels=False) + 1
    g["R"], g["F"], g["M"] = sc(g["recency"], False), sc(g["freq"], True), sc(g["revenue"], True)

    def seg(r):
        if r.R >= 4 and r.F >= 4: return "Champions"
        if r.F >= 4: return "Loyal"
        if r.R <= 2 and r.F >= 3: return "At risk"
        if r.R >= 4 and r.F <= 2: return "New / recent"
        if r.R <= 2: return "Hibernating"
        return "Regular"
    g["segment"] = g.apply(seg, axis=1)
    return g


def rfm_segments(df):
    g = _rfm_table(df)
    if len(g) < 20:
        return _res("Customer segments", None, None, ["Fewer than 20 customers: segmentation would not be reliable."])
    s = g.groupby("segment").agg(Customers=("revenue", "size"), Revenue=("revenue", "sum"),
                                 AvgRecencyDays=("recency", "mean")).sort_values("Revenue", ascending=False)
    s["Revenue share %"] = (s["Revenue"] / s["Revenue"].sum() * 100).round(1)
    t = s.reset_index().round({"Revenue": 0, "AvgRecencyDays": 0})
    fig = px.bar(t, x="segment", y="Revenue", text="Customers", color_discrete_sequence=[BLUE])
    fig.update_traces(texttemplate="%{text} customers", textposition="outside")
    ch = t.set_index("segment")
    facts = ["RFM scores every customer on Recency (how recently), Frequency (how often) and Monetary value (how much) from 1 to 5."]
    for name in ["Champions", "Loyal", "At risk", "Hibernating", "New / recent"]:
        if name in ch.index:
            facts.append(f"{name}: {int(ch.loc[name, 'Customers']):,} customers, {ch.loc[name, 'Revenue share %']:.1f}% of revenue, last purchase on average {ch.loc[name, 'AvgRecencyDays']:.0f} days ago.")
    return _res("Customer segments (RFM)", t, fig, facts)


def cohort_retention(df):
    d = _dated(df).dropna(subset=["customer"]).copy()
    d["month"] = d["date"].dt.to_period("M")
    d["cohort"] = d.groupby("customer")["month"].transform("min")
    d["period"] = (d["month"] - d["cohort"]).apply(lambda x: x.n)
    cnt = d.groupby(["cohort", "period"])["customer"].nunique().unstack(fill_value=0)
    cnt = cnt[[c for c in cnt.columns if c <= 12]]
    last = d["month"].max()
    ret = cnt.div(cnt[0], axis=0) * 100
    for coh in ret.index:                       # months not yet observed stay blank
        for p in ret.columns:
            if coh + p > last:
                ret.loc[coh, p] = np.nan
    ret = ret[ret.index >= ret.index.min() + 1] if len(ret) > 6 else ret   # skip first partial cohort
    ret.index = ret.index.astype(str)
    fig = px.imshow(ret.round(0), aspect="auto", color_continuous_scale="Blues", text_auto=".0f",
                    labels=dict(x="Months since first purchase", y="Cohort", color="% active"))
    facts = []
    for p in (1, 3, 6):
        if p in ret.columns and ret[p].notna().any():
            facts.append(f"On average {ret[p].mean():.1f}% of a cohort buys again {p} month(s) after their first purchase.")
    facts.append("Each row is a group of customers by first-purchase month; each cell is the share still buying later.")
    return _res("Cohort retention", ret.round(1).reset_index().rename(columns={"cohort": "Cohort"}).head(12), fig, facts)


def churn_risk(df):
    d = _dated(df).dropna(subset=["customer"])
    now = d["date"].max()
    days = d.groupby("customer")["date"].apply(lambda s: np.sort(s.dt.normalize().unique()))
    rows = []
    for c, arr in days.items():
        if len(arr) >= 2:
            gaps = np.diff(arr).astype("timedelta64[D]").astype(int)
            rows.append((c, float(np.median(gaps)), (now - pd.Timestamp(arr[-1])).days))
    if not rows:
        return _res("Churn risk", None, None, ["No customer has bought twice, so buying rhythm cannot be measured."])
    g = pd.DataFrame(rows, columns=["customer", "typical_gap_days", "days_since_last"]).set_index("customer")
    g["lapsed"] = g["days_since_last"] > np.maximum(30, 2 * g["typical_gap_days"])
    g["revenue"] = d.groupby("customer")["revenue"].sum().reindex(g.index)
    lapsed = g[g["lapsed"]].sort_values("revenue", ascending=False)
    t = lapsed.head(10).reset_index().round(0).rename(columns={"customer": "Customer", "typical_gap_days": "Typical gap (days)",
                                                              "days_since_last": "Days since last order", "revenue": "Lifetime revenue"})
    t = t.drop(columns="lapsed")
    cnt = g["lapsed"].value_counts().rename({True: "Lapsed", False: "Active"})
    fig = px.bar(x=cnt.index, y=cnt.values, labels={"x": "", "y": "Customers"}, color_discrete_sequence=[BLUE])
    facts = [f"{len(lapsed):,} of {len(g):,} repeat customers ({len(lapsed) / len(g):.0%}) look lapsed: they have been silent for more than twice their usual gap between orders (minimum 30 days).",
             f"Lapsed customers have spent {lapsed['revenue'].sum():,.0f} in total ({lapsed['revenue'].sum() / g['revenue'].sum():.0%} of repeat-customer revenue): the win-back opportunity.",
             "The table lists the highest-value lapsed customers to contact first."]
    return _res("Customers who may have stopped buying", t, fig, facts)


# ------------------------------------------------------------- channels
def revenue_by_channel(df):
    g, share, t, fig = _group_bar(df, "channel", "Channel")
    facts = [f"{g.index[0]} is the biggest channel ({share.iloc[0]:.1f}% of revenue); {g.index[-1]} is the smallest ({share.iloc[-1]:.1f}%).",
             "Share by channel: " + "; ".join(f"{k} {v:.1f}%" for k, v in share.items()) + ".",
             "Revenue alone does not show channel efficiency; compare with margin when cost data is available."]
    return _res("Revenue by channel", t, fig, facts)


def revenue_by_region(df):
    g, share, t, fig = _group_bar(df, "region", "Region")
    facts = [f"{g.index[0]} is the biggest region ({share.iloc[0]:.1f}%); {g.index[-1]} is the smallest ({share.iloc[-1]:.1f}%).",
             "Share by region: " + "; ".join(f"{k} {v:.1f}%" for k, v in share.head(8).items()) + "."]
    return _res("Revenue by region", t, fig, facts)


# --------------------------------------------------------- profitability
def _margin(df, col, label, top=12):
    d = df.dropna(subset=[col, "cost"])
    g = d.groupby(col)[["revenue", "cost"]].sum()
    g["profit"] = g["revenue"] - g["cost"]
    g["margin"] = g["profit"] / g["revenue"] * 100
    g = g.sort_values("profit", ascending=False)
    t = pd.DataFrame({label: g.index, "Revenue": g["revenue"].round(0).values, "Profit": g["profit"].round(0).values,
                      "Margin %": g["margin"].round(1).values}).head(top)
    fig = px.bar(t, x=label, y="Profit", text="Margin %", color_discrete_sequence=[BLUE])
    fig.update_traces(texttemplate="%{text}%", textposition="outside")
    overall = g["profit"].sum() / g["revenue"].sum() * 100
    return g, t, fig, overall


def profit_by_product(df):
    g, t, fig, overall = _margin(df, "product", "Product", 15)
    loss = g[g["profit"] < 0]
    facts = [f"Overall gross margin is {overall:.1f}%.",
             f"Most profitable product: {g.index[0]} ({g['profit'].iloc[0]:,.0f} profit, {g['margin'].iloc[0]:.1f}% margin).",
             f"Highest margin: {g['margin'].idxmax()} ({g['margin'].max():.1f}%); lowest margin: {g['margin'].idxmin()} ({g['margin'].min():.1f}%)."]
    if len(loss):
        facts.append(f"{len(loss)} product(s) lose money: " + ", ".join(f"{i} ({r.margin:.1f}%)" for i, r in loss.iterrows()) + ".")
    else:
        facts.append("No product is loss-making.")
    return _res("Profit by product", t, fig, facts)


def margin_by_category(df):
    g, t, fig, overall = _margin(df, "category", "Category")
    facts = [f"Overall gross margin is {overall:.1f}%.",
             f"Best margin category: {g['margin'].idxmax()} ({g['margin'].max():.1f}%); weakest: {g['margin'].idxmin()} ({g['margin'].min():.1f}%).",
             f"Biggest profit pool: {g.index[0]} ({g['profit'].iloc[0]:,.0f})."]
    return _res("Margin by category", t, fig, facts)


def margin_by_channel(df):
    g, t, fig, overall = _margin(df, "channel", "Channel")
    facts = [f"Overall gross margin is {overall:.1f}% (before ad spend, which is not in the data).",
             f"Best margin channel: {g['margin'].idxmax()} ({g['margin'].max():.1f}%); weakest: {g['margin'].idxmin()} ({g['margin'].min():.1f}%).",
             f"Biggest profit pool: {g.index[0]} ({g['profit'].iloc[0]:,.0f})."]
    return _res("Margin by channel", t, fig, facts)


# --------------------------------------------------------- risk & forecast
def anomalies(df):
    d = _dated(df).set_index("date")["revenue"]
    w = d.resample("W").sum()
    if len(w) > 2:
        w = w.iloc[1:-1]                       # drop partial first/last week
    med = w.median()
    mad = (w - med).abs().median() * 1.4826 or w.std()
    z = (w - med) / mad
    flag = z[z.abs() > 3]
    fig = go.Figure(go.Scatter(x=w.index, y=w.values, mode="lines", line=dict(color=BLUE), name="Weekly revenue"))
    if len(flag):
        fig.add_trace(go.Scatter(x=flag.index, y=w[flag.index], mode="markers", marker=dict(color=RED, size=10), name="Unusual"))
    t = pd.DataFrame({"Week ending": flag.index.strftime("%d %b %Y"), "Revenue": w[flag.index].round(0).values,
                      "Vs typical week %": ((w[flag.index] / med - 1) * 100).round(0).values}) if len(flag) else None
    facts = [f"The typical week brings {med:,.0f} revenue."]
    facts.append(f"{len(flag)} week(s) are unusual (very far from the typical level)." if len(flag) else "No week is unusually high or low.")
    for i, v in flag.head(5).items():
        facts.append(f"Week ending {i:%d %b %Y}: {w[i]:,.0f} ({(w[i] / med - 1) * 100:+.0f}% versus typical). Check for a promotion, stock issue or tracking problem.")
    facts.append("Weeks in a normal seasonal peak can also be flagged; look at the date before concluding something went wrong.")
    return _res("Unusual weeks", t, fig, facts)


def forecast(df, horizon=3):
    cm, _ = _complete_months(df)
    n = len(cm)
    x = np.arange(n)
    slope, icpt = np.polyfit(x, cm.values, 1)
    fit = icpt + slope * x
    seas = None
    if n >= 24:
        ratio = pd.Series(cm.values / fit, index=cm.index)
        seas = ratio.groupby(ratio.index.month).mean()
        fit_s = fit * np.array([seas[m] for m in cm.index.month])
    else:
        fit_s = fit
    sigma = float(np.std(cm.values - fit_s))
    fx = np.arange(n, n + horizon)
    idx = pd.date_range(cm.index[-1] + pd.offsets.MonthBegin(1), periods=horizon, freq="MS")
    pred = icpt + slope * fx
    if seas is not None:
        pred = pred * np.array([seas[m] for m in idx.month])
    lo, hi = pred - 1.28 * sigma, pred + 1.28 * sigma
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=cm.index, y=cm.values, name="History", line=dict(color=BLUE)))
    fig.add_trace(go.Scatter(x=idx, y=pred, name="Forecast", line=dict(color=RED, dash="dash")))
    fig.add_trace(go.Scatter(x=list(idx) + list(idx[::-1]), y=list(hi) + list(lo[::-1]), fill="toself",
                             fillcolor="rgba(192,57,43,0.15)", line=dict(width=0), name="Likely range"))
    t = pd.DataFrame({"Month": idx.strftime("%b %Y"), "Forecast": pred.round(0), "Low": lo.round(0), "High": hi.round(0)})
    last3 = cm.iloc[-3:].sum()
    facts = [f"Baseline forecast for the next {horizon} months: {pred.sum():,.0f} in total ({_pct(pred.sum(), last3):+.1f}% versus the last 3 months).",
             "Month by month: " + "; ".join(f"{m:%b %Y} {v:,.0f}" for m, v in zip(idx, pred)) + ".",
             f"Underlying trend: {slope:+,.0f} revenue per month" + (" with seasonal adjustment." if seas is not None else " (no seasonal adjustment: less than 24 months of history)."),
             "This is a statistical baseline (trend and seasonality only). It does not know about planned promotions, price changes or market shocks."]
    return _res("Revenue forecast", t, fig, facts)


def data_health(df, profile=None):
    return _res("Data health", None, None, [])


REGISTRY = {f.__name__: f for f in [
    kpi_summary, revenue_trend, growth_mom, aov_trend, weekday_pattern, seasonality, top_products, bottom_products,
    category_share, basket_pairs, new_customers_trend, repeat_rate, top_customers_pareto, rfm_segments,
    cohort_retention, churn_risk, revenue_by_channel, revenue_by_region, profit_by_product, margin_by_category,
    margin_by_channel, anomalies, forecast, data_health]}


def run(fn_name, std):
    return REGISTRY[fn_name](std)
