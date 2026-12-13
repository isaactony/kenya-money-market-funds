"""Draw the article's charts from the warehouse.

Usage: python -I analysis/charts.py docs/charts

Colours: blue for money market funds and the Treasury bill, orange for whatever the story is about (the funds
taking money from them, bank savings), grey for everyone else, and a single blue ramp for magnitudes. Every chart
has a plain title and a source line.
"""
import os
import sys
import warnings
from decimal import Decimal
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import psycopg  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

warnings.filterwarnings("ignore", message="pandas only supports SQLAlchemy")
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

INK, INK_2, RULE = "#191919", "#666666", "#e3e3e0"
BLUE, ORANGE, MUTED, LIGHT, GREY = "#2370cd", "#f47230", "#b6d5f8", "#84b9f3", "#c9c9c6"
RAMP = ["#f4f8fd", "#b6d5f8", "#84b9f3", "#519ced", "#2370cd", "#1757ac", "#0e3d7e"]
CIS = "Source: Capital Markets Authority, quarterly Collective Investment Schemes reports, 2019 to 2026."
BUL = "Source: Capital Markets Authority, quarterly statistical bulletins, 2017 to 2026."
RATES = ("Source: Capital Markets Authority statistical bulletins (Central Bank of Kenya rates), checked against the "
         "IMF. Inflation: IMF consumer price index for Kenya.")
BUL_RATES = "Source: Capital Markets Authority, quarterly statistical bulletins, 2012 to 2026."
BOTH = "Source: Capital Markets Authority, quarterly statistical bulletins and CIS reports, 2017 to 2026."

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 10, "text.color": INK, "axes.labelcolor": INK_2, "xtick.color": INK_2, "ytick.color": INK_2,
    "axes.edgecolor": RULE, "figure.dpi": 100, "savefig.dpi": 200,
})


def query(sql):
    with psycopg.connect(host=os.environ["WAREHOUSE_HOST"], port=os.environ["WAREHOUSE_PORT"],
                         dbname=os.environ["WAREHOUSE_DB"], user=os.environ["WAREHOUSE_USER"],
                         password=os.environ["WAREHOUSE_PASSWORD"]) as conn:
        d = pd.read_sql(sql, conn)
    for c in d.columns:
        if c == "as_of" or c.endswith("_as_of"):
            d[c] = pd.to_datetime(d[c])
        elif d[c].map(lambda v: isinstance(v, Decimal)).any():
            d[c] = d[c].astype(float)  # numeric columns arrive as Decimal
    return d


def titles(fig, title, subtitle, source):
    h = fig.get_figheight()
    fig.text(0.02, 1 - 0.12 / h, title, fontsize=14, fontweight="bold", va="top")
    fig.text(0.02, 1 - 0.42 / h, subtitle, fontsize=10, color=INK_2, va="top")
    fig.text(0.02, 0.015, source, fontsize=8, color=INK_2, va="bottom")


def plain_axes(ax, grid_axis="y"):
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.grid(axis=grid_axis, color=RULE, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def years(ax, step=2):
    ax.xaxis.set_major_locator(mdates.YearLocator(step))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))


def millions(v, _=None):
    return f"{v / 1e6:,.0f}m"


def quarter(ts):
    return ts.strftime("%b %Y")


def year_ticks(ax, qs, step=1):
    """Label a quarterly grid with years, each tick at the left edge of the year's first quarter."""
    ticks = [i for i, q in enumerate(qs) if q.month == 3 and q.year % step == 0]
    ax.set_xticks(ticks, [qs[i].year for i in ticks])
    ax.tick_params(axis="x", length=4, color=INK_2)


def save(fig, out, name):
    fig.savefig(out / f"{name}.png")
    plt.close(fig)




# --------------------------------------------------------------------------------------------------
def industry_growth(out):
    """Total assets, in shillings of the day and in June 2026 shillings."""
    d = query("select quarter_end, total_aum_bn, total_aum_real_bn from marts.mart_industry_quarterly order by 1")
    d["quarter_end"] = pd.to_datetime(d["quarter_end"])
    fig, ax = plt.subplots(figsize=(10, 5.2))
    fig.subplots_adjust(left=0.07, right=0.88, top=0.8, bottom=0.12)
    ax.fill_between(d["quarter_end"], d["total_aum_bn"], color=MUTED, linewidth=0)
    ax.plot(d["quarter_end"], d["total_aum_bn"], color=BLUE, linewidth=2)
    ax.plot(d["quarter_end"], d["total_aum_real_bn"], color=INK_2, linewidth=1.5, linestyle=(0, (4, 2)))
    last = d.iloc[-1]
    ax.text(last["quarter_end"] + pd.Timedelta(days=40), last["total_aum_bn"], f"{last['total_aum_bn']:,.0f}bn",
            va="center", fontsize=10, fontweight="bold")
    first = d.iloc[0]
    ax.text(first["quarter_end"], first["total_aum_real_bn"] + 45, "In June 2026 shillings", fontsize=9,
            color=INK_2)
    ax.text(first["quarter_end"] + pd.Timedelta(days=60), first["total_aum_bn"] - 30, "As reported", fontsize=9,
            color=BLUE)
    plain_axes(ax)
    years(ax, 1)
    ax.set_ylim(0, 1000)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}bn")
    ax.set_xlim(d["quarter_end"].min() - pd.Timedelta(days=30), d["quarter_end"].max() + pd.Timedelta(days=30))
    titles(fig, "Kenya's unit trusts grew from 57 to 949 billion shillings in eight years",
           "Assets under management of all collective investment schemes, KSh billion, end of each quarter",
           CIS + " Prices: IMF consumer price index.")
    save(fig, out, "industry_growth")


def fund_type_share(out):
    d = query("""select quarter_end, money_market_share, fixed_income_share, equity_bn / total_aum_bn as equity_share,
                        everything_else_share from marts.mart_industry_quarterly
                 where money_market_bn is not null order by 1""")
    d["quarter_end"] = pd.to_datetime(d["quarter_end"])
    fig, ax = plt.subplots(figsize=(10, 5.2))
    fig.subplots_adjust(left=0.07, right=0.8, top=0.8, bottom=0.12)
    cols = ["money_market_share", "fixed_income_share", "everything_else_share", "equity_share"]
    colours = [BLUE, LIGHT, ORANGE, GREY]
    labels = ["Money market", "Fixed income", "Special and other", "Equity"]
    ax.stackplot(d["quarter_end"], *[d[c] * 100 for c in cols], colors=colours, edgecolor="white", linewidth=0.8)
    last = d.iloc[-1]
    base = 0
    for c, lab in zip(cols, labels):
        v = last[c] * 100
        ax.text(d["quarter_end"].max() + pd.Timedelta(days=50), base + v / 2, f"{lab}  {v:.0f}%", va="center",
                fontsize=9.5)
        base += v
    plain_axes(ax)
    years(ax, 1)
    ax.set_ylim(0, 100)
    ax.set_xlim(d["quarter_end"].min(), d["quarter_end"].max())
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    titles(fig, "Money market funds went from nine shillings in ten to under half",
           "Share of unit trust assets by type of fund, end of each quarter",
           CIS + " Special and other is the total less the three named types.")
    save(fig, out, "fund_type_share")


def growth_waterfall(out):
    """Where the growth since December 2021 went, by fund type."""
    d = query("""select quarter_end, total_aum_bn, money_market_bn, fixed_income_bn, equity_bn, everything_else_bn
                 from marts.mart_industry_quarterly where quarter_end in ('2021-12-31', '2026-06-30') order by 1""")
    a, b = d.iloc[0], d.iloc[1]
    steps = [("Money market", b["money_market_bn"] - a["money_market_bn"]),
             ("Special and other", b["everything_else_bn"] - a["everything_else_bn"]),
             ("Fixed income", b["fixed_income_bn"] - a["fixed_income_bn"]),
             ("Equity", b["equity_bn"] - a["equity_bn"])]
    fig, ax = plt.subplots(figsize=(10, 5.2))
    fig.subplots_adjust(left=0.07, right=0.98, top=0.8, bottom=0.12)
    x = 0
    ax.bar(x, a["total_aum_bn"], color=GREY, width=0.62)
    ax.text(x, a["total_aum_bn"] + 15, f"{a['total_aum_bn']:,.0f}", ha="center", fontsize=10)
    level = a["total_aum_bn"]
    for i, (lab, v) in enumerate(steps, start=1):
        colour = BLUE if lab == "Money market" else ORANGE if lab == "Special and other" else LIGHT
        ax.bar(i, v, bottom=level, color=colour, width=0.62)
        ax.plot([i - 1 + 0.31, i - 0.31], [level, level], color=INK_2, linewidth=0.8)
        ax.text(i, level + v + 15, f"+{v:,.0f}", ha="center", fontsize=10)
        level += v
    ax.plot([len(steps) - 0.69 + 0.38, len(steps) + 0.69], [level, level], color=INK_2, linewidth=0.8)
    ax.bar(len(steps) + 1, b["total_aum_bn"], color=INK, width=0.62)
    ax.text(len(steps) + 1, b["total_aum_bn"] + 15, f"{b['total_aum_bn']:,.0f}", ha="center", fontsize=10,
            fontweight="bold")
    ax.set_xticks(range(len(steps) + 2), ["December 2021"] + [s[0] for s in steps] + ["June 2026"])
    plain_axes(ax)
    ax.set_ylim(0, 1050)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}bn")
    share = steps[0][1] / (b["total_aum_bn"] - a["total_aum_bn"]) * 100
    added = b["total_aum_bn"] - a["total_aum_bn"]
    titles(fig, f"Money market funds took only {share:.0f}% of the {added:,.0f} billion shillings added since 2021",
           "Change in unit trust assets by type of fund, December 2021 to June 2026, KSh billion", CIS)
    save(fig, out, "growth_waterfall")


def rates(out):
    """The 91-day Treasury bill, bank savings rate and inflation, with the CMA's own money market fund yields."""
    d = query("select month, tbill_91, savings, inflation from marts.mart_rates_monthly order by 1")
    d["month"] = pd.to_datetime(d["month"])
    y = query("""select as_of, effective_annual_rate_pct, repeats_previous_report from marts.mart_mmf_yields
                 where currency = 'KES' order by 1""")
    y["as_of"] = pd.to_datetime(y["as_of"])
    fig, ax = plt.subplots(figsize=(10, 5.4))
    fig.subplots_adjust(left=0.06, right=0.86, top=0.8, bottom=0.12)
    ax.plot(d["month"], d["tbill_91"], color=BLUE, linewidth=2)
    ax.plot(d["month"], d["savings"], color=ORANGE, linewidth=2)
    ax.plot(d["month"], d["inflation"], color=INK_2, linewidth=1.4, linestyle=(0, (4, 2)))
    first = y[~y["repeats_previous_report"]]
    ax.scatter(first["as_of"], first["effective_annual_rate_pct"], s=46, color=INK, zorder=4,
               edgecolor="white", linewidth=1.5)
    ax.annotate("Average money market fund\nyield, as the CMA printed it", xy=(first["as_of"].iloc[1], 8.9),
                xytext=(pd.Timestamp("2017-01-01"), 15.5), fontsize=9,
                arrowprops=dict(arrowstyle="-", color=INK_2, linewidth=0.8))
    last = d.dropna(subset=["tbill_91"]).iloc[-1]
    for col, lab, colour in [("tbill_91", "91-day T-bill", BLUE), ("savings", "Bank savings", ORANGE),
                             ("inflation", "Inflation", INK_2)]:
        v = d.dropna(subset=[col]).iloc[-1]
        ax.text(d["month"].max() + pd.Timedelta(days=60), v[col], f"{lab}  {v[col]:.1f}%", va="center",
                fontsize=9.5, color=colour if col != "inflation" else INK_2)
    plain_axes(ax)
    years(ax, 2)
    ax.set_ylim(0, 22)
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(4))
    ax.set_xlim(d["month"].min(), d["month"].max())
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    titles(fig, "The Treasury bill beat inflation in most months, bank savings almost never did",
           "Annual rates, monthly, January 2012 to September 2026", RATES)
    save(fig, out, "rates")


def real_rates_heatmap(out):
    d = query("""select extract(year from month)::int as year, extract(month from month)::int as m,
                        real_tbill_91, real_savings from marts.mart_rates_monthly
                 where inflation is not null order by 1, 2""")
    yrs = sorted(d["year"].unique())
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 5.4), sharey=True)
    fig.subplots_adjust(left=0.07, right=0.9, top=0.78, bottom=0.1, wspace=0.08)
    from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
    cmap = LinearSegmentedColormap.from_list("div", [ORANGE, "#fbd3bd", "#f1f1ef", MUTED, BLUE, "#0e3d7e"])
    norm = TwoSlopeNorm(vmin=-8, vcenter=0, vmax=12)
    for ax, col, lab in [(axes[0], "real_tbill_91", "91-day Treasury bill"), (axes[1], "real_savings", "Bank savings")]:
        grid = np.full((len(yrs), 12), np.nan)
        for _, r in d.iterrows():
            grid[yrs.index(r["year"]), int(r["m"]) - 1] = r[col]
        mesh = ax.pcolormesh(np.ma.masked_invalid(grid), cmap=cmap, norm=norm, edgecolors="white", linewidth=1)
        ax.invert_yaxis()
        ax.set_xticks(np.arange(12) + 0.5, list("JFMAMJJASOND"))
        ax.set_yticks(np.arange(len(yrs)) + 0.5, yrs)
        ax.tick_params(length=0)
        neg = (d[col] < 0).sum()
        ax.set_title(f"{lab}: below inflation in {neg} of {d[col].notna().sum()} months", fontsize=10,
                     loc="left", color=INK)
        for sp in ax.spines.values():
            sp.set_visible(False)
    cax = fig.add_axes([0.92, 0.2, 0.015, 0.5])
    cb = fig.colorbar(mesh, cax=cax)
    cb.outline.set_visible(False)
    cb.ax.tick_params(length=0, labelsize=8.5)
    cb.ax.yaxis.set_major_formatter(lambda v, _: f"{v:+.0f}")
    n_sav = int((d["real_savings"] < 0).sum())
    titles(fig, f"After inflation, a bank savings account lost money in {n_sav} of {d['real_savings'].notna().sum()} months",
           "Real annual rate, percentage points above (blue) or below (orange) twelve-month inflation", RATES)
    save(fig, out, "real_rates_heatmap")


def yield_dumbbell(out):
    d = query("""select as_of, effective_annual_rate_pct, tbill_91, savings, inflation, repeats_previous_report,
                        date_printed
                 from marts.mart_mmf_yields where currency = 'KES' order by report_period""")
    d["as_of"] = pd.to_datetime(d["as_of"])
    fig, ax = plt.subplots(figsize=(10, 4.6))
    fig.subplots_adjust(left=0.2, right=0.97, top=0.74, bottom=0.14)
    for i, r in d.iterrows():
        yv = len(d) - 1 - i
        ax.plot([r["savings"], r["effective_annual_rate_pct"]], [yv, yv], color=RULE, linewidth=3, zorder=1)
        ax.scatter(r["savings"], yv, s=70, color=ORANGE, zorder=3)
        ax.scatter(r["inflation"], yv, s=160, marker="|", color=INK, linewidth=2, zorder=5)
        ax.scatter(r["tbill_91"], yv, s=70, color=LIGHT, zorder=3)
        ax.scatter(r["effective_annual_rate_pct"], yv, s=70, color=BLUE, zorder=3)
        ax.text(r["effective_annual_rate_pct"] + 0.12, yv, f"{r['effective_annual_rate_pct']:.2f}%", va="center",
                fontsize=9)
        label = r["as_of"].strftime("%-d %b %Y") if r["date_printed"] else r["as_of"].strftime("%b %Y") + "*"
        if r["repeats_previous_report"]:
            label = "Mar 2020, repeated"
        ax.text(-0.02, yv, label, transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=9.5)
    ax.set_yticks([])
    plain_axes(ax, "x")
    ax.set_xlim(3.5, 10)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.legend(handles=[plt.Line2D([], [], marker="o", color="w", markerfacecolor=ORANGE, markersize=8, label="Bank savings"),
                       plt.Line2D([], [], marker="|", color=INK, linestyle="none", markersize=11, mew=2, label="Inflation"),
                       plt.Line2D([], [], marker="o", color="w", markerfacecolor=LIGHT, markersize=8, label="91-day T-bill"),
                       plt.Line2D([], [], marker="o", color="w", markerfacecolor=BLUE, markersize=8,
                                  label="Money market funds")],
              loc="lower left", bbox_to_anchor=(0, 1.0), ncol=4, frameon=False, fontsize=9)
    titles(fig, "In the year the CMA printed it, the average fund paid 1.3 to 2.3 points over the T-bill",
           "Effective annual yield of shilling money market funds against the month's rates",
           "Source: Capital Markets Authority CIS reports, 2019 and 2020, and statistical bulletins. "
           "*No observation date printed, so the quarter end is used.")
    save(fig, out, "yield_dumbbell")


def scheme_dumbbell(out):
    d = query("""select scheme, quarter_end, share from marts.mart_scheme_quarterly
                 where quarter_end in ('2019-12-31', '2026-06-30')""")
    w = d.pivot(index="scheme", columns="quarter_end", values="share") * 100
    w.columns = ["then", "now"]
    w["new"] = w["then"].isna() | (w["then"] < 0.05)
    w = w.fillna(0)
    w = w[(w["then"] >= 2) | (w["now"] >= 2.5)].sort_values("now")
    fig, ax = plt.subplots(figsize=(10, 6.2))
    fig.subplots_adjust(left=0.28, right=0.97, top=0.82, bottom=0.1)
    for i, (name, r) in enumerate(w.iterrows()):
        up = r["now"] > r["then"]
        ax.plot([r["then"], r["now"]], [i, i], color=RULE, linewidth=3, zorder=1)
        ax.scatter(r["then"], i, s=60, color=GREY, zorder=3)
        ax.scatter(r["now"], i, s=70, color=BLUE if not up else ORANGE, zorder=3)
        label = f"new, now {r['now']:.1f}%" if r["new"] else f"{r['then']:.1f}% to {r['now']:.1f}%"
        ax.text(max(r["then"], r["now"]) + 0.7, i, label, va="center", fontsize=8.5, color=INK_2)
    ax.set_yticks(range(len(w)), [n.replace("Standard Investment Bank", "Standard Investment Bank (Mansa-X)")
                                  for n in w.index])
    plain_axes(ax, "x")
    ax.set_xlim(0, 46)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.legend(handles=[plt.Line2D([], [], marker="o", color="w", markerfacecolor=GREY, markersize=8, label="December 2019"),
                       plt.Line2D([], [], marker="o", color="w", markerfacecolor=ORANGE, markersize=8, label="June 2026, gained"),
                       plt.Line2D([], [], marker="o", color="w", markerfacecolor=BLUE, markersize=8, label="June 2026, lost")],
              loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, frameon=False, fontsize=9)
    titles(fig, "CIC went from 39% of the industry to 11% while Sanlam and Mansa-X took the lead",
           "Each scheme's share of unit trust assets, December 2019 and June 2026", BUL)
    save(fig, out, "scheme_dumbbell")


def concentration(out):
    d = query("select quarter_end, hhi, top_scheme_share, top_three_share, top_scheme from marts.mart_concentration order by 1")
    d["quarter_end"] = pd.to_datetime(d["quarter_end"])
    fig, ax = plt.subplots(figsize=(10, 5))
    fig.subplots_adjust(left=0.07, right=0.86, top=0.8, bottom=0.12)
    ax.plot(d["quarter_end"], d["top_three_share"] * 100, color=LIGHT, linewidth=2)
    ax.plot(d["quarter_end"], d["top_scheme_share"] * 100, color=BLUE, linewidth=2)
    for _, g in d.groupby((d["top_scheme"] != d["top_scheme"].shift()).cumsum()):
        mid = g.iloc[len(g) // 2]
        ax.text(mid["quarter_end"], mid["top_scheme_share"] * 100 - 4, g["top_scheme"].iloc[0].replace(
            "Standard Investment Bank", "Mansa-X"), ha="center", fontsize=9, color=BLUE)
    last = d.iloc[-1]
    ax.text(last["quarter_end"] + pd.Timedelta(days=50), last["top_three_share"] * 100, "Largest three", va="center",
            fontsize=9.5)
    ax.text(last["quarter_end"] + pd.Timedelta(days=50), last["top_scheme_share"] * 100, "Largest scheme",
            va="center", fontsize=9.5)
    plain_axes(ax)
    years(ax, 1)
    ax.set_ylim(0, 75)
    ax.set_xlim(d["quarter_end"].min(), d["quarter_end"].max())
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    titles(fig, "No scheme has held more than a fifth of the industry since CIC lost its lead",
           f"Share of unit trust assets held by the largest scheme and the largest three. "
           f"HHI fell from {d['hhi'].max():,.0f} to {last['hhi']:,.0f}", BUL)
    save(fig, out, "concentration")


def scheme_multiples(out):
    d = query("""select scheme, quarter_end, aum_bn from marts.mart_scheme_quarterly
                 where scheme in (select scheme from marts.mart_scheme_quarterly where quarter_end = '2026-06-30'
                                  order by aum_bn desc limit 12)
                   and quarter_end >= '2019-12-31' order by 1, 2""")
    d["quarter_end"] = pd.to_datetime(d["quarter_end"])
    order = d[d["quarter_end"] == d["quarter_end"].max()].sort_values("aum_bn", ascending=False)["scheme"].tolist()
    fig, axes = plt.subplots(3, 4, figsize=(10.5, 6.6), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.06, right=0.98, top=0.82, bottom=0.08, hspace=0.42, wspace=0.12)
    for ax, s in zip(axes.flat, order):
        for other in order:
            g = d[d["scheme"] == other]
            ax.plot(g["quarter_end"], g["aum_bn"], color="#ececea", linewidth=0.8)
        g = d[d["scheme"] == s]
        ax.fill_between(g["quarter_end"], g["aum_bn"], color=MUTED, linewidth=0)
        ax.plot(g["quarter_end"], g["aum_bn"], color=BLUE, linewidth=1.8)
        name = s.replace("Standard Investment Bank", "Mansa-X (SIB)")
        ax.set_title(f"{name}  {g['aum_bn'].iloc[-1]:,.0f}bn", fontsize=9.5, loc="left")
        plain_axes(ax)
        ax.xaxis.set_major_locator(mdates.YearLocator(2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("'%y"))
        ax.set_ylim(0, 200)
    titles(fig, "Most of the big schemes took off in 2024, Mansa-X from nothing",
           "Assets of the twelve largest schemes in June 2026, KSh billion, December 2019 to June 2026", BUL)
    save(fig, out, "scheme_multiples")


def mmf_funds(out):
    d = query("""select fund_key, fund, scheme, currency, quarter_end, aum_bn from marts.mart_mmf_funds
                 where quarter_end in ('2025-03-31', '2026-06-30')""")
    names = d.sort_values("quarter_end").groupby("fund_key")["fund"].last()
    w = d.pivot_table(index=["fund_key", "currency"], columns="quarter_end", values="aum_bn", aggfunc="sum").fillna(0)
    w.columns = ["then", "now"]
    w = w.sort_values("now").tail(16)
    w.index = pd.MultiIndex.from_tuples([(names[k], c) for k, c in w.index])
    fig, ax = plt.subplots(figsize=(10, 6.4))
    fig.subplots_adjust(left=0.33, right=0.97, top=0.82, bottom=0.08)
    for i, ((fund, cur), r) in enumerate(w.iterrows()):
        ax.barh(i, r["now"], color=ORANGE if "Ziidi" in fund else BLUE if cur == "KES" else LIGHT, height=0.62)
        ax.scatter(r["then"], i, s=30, color=INK, zorder=3, marker="|", linewidth=2)
        ax.text(r["now"] + 1.5, i, f"{r['now']:.1f}", va="center", fontsize=8.5)
    ax.set_yticks(range(len(w)), [f for f, _ in w.index], fontsize=9)
    plain_axes(ax, "x")
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}bn")
    ax.legend(handles=[Patch(color=BLUE, label="Shilling fund, June 2026"), Patch(color=LIGHT, label="Dollar fund"),
                       Patch(color=ORANGE, label="Ziidi (M-Pesa)"),
                       plt.Line2D([], [], marker="|", color=INK, linestyle="none", markersize=9, mew=2,
                                  label="March 2025")],
              loc="lower left", bbox_to_anchor=(0, 1.0), ncol=4, frameon=False, fontsize=9)
    titles(fig, "SanlamAllianz's fund grew by 55 billion shillings in fifteen months while CIC's shrank by 11",
           "Largest money market funds, KSh billion, June 2026 against March 2025", CIS)
    save(fig, out, "mmf_funds")


def asset_mix(out):
    d = query("select quarter_end, asset_class, share from marts.mart_asset_mix order by 1")
    d["quarter_end"] = pd.to_datetime(d["quarter_end"])
    w = d.pivot(index="quarter_end", columns="asset_class", values="share").fillna(0) * 100
    groups = {"Government securities": ["government_securities"],
              "Fixed deposits": ["fixed_deposits"], "Cash and demand deposits": ["cash_and_demand_deposits"],
              "Offshore": ["offshore"],
              "Everything else": ["listed_securities", "unlisted_securities", "other_schemes", "property", "alternative"]}
    g = pd.DataFrame({k: w[[c for c in v if c in w]].sum(axis=1) for k, v in groups.items()})
    colours = [BLUE, LIGHT, MUTED, ORANGE, GREY]
    fig, ax = plt.subplots(figsize=(10.5, 5.4))
    fig.subplots_adjust(left=0.06, right=0.78, top=0.8, bottom=0.12)
    allq = pd.date_range(g.index.min(), g.index.max(), freq="QE")
    x = np.array([list(allq).index(q) for q in g.index])
    base = np.zeros(len(g))
    for (name, col), colour in zip(g.items(), colours):
        ax.bar(x, col, bottom=base, color=colour, width=0.8, edgecolor="white", linewidth=0.6)
        ax.text(x[-1] + 0.6, base[-1] + col.iloc[-1] / 2, f"  {name}  {col.iloc[-1]:.0f}%", va="center",
                fontsize=9)
        base += col.values
    ticks = [i for i, q in enumerate(allq) if q.month == 12]
    ax.set_xticks(ticks, [allq[i].strftime("%b %Y") for i in ticks], fontsize=8.5)
    plain_axes(ax)
    ax.set_ylim(0, 100)
    ax.set_xlim(-0.6, len(allq) - 0.4)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    titles(fig, "Offshore investments went from almost nothing in mid-2024 to 14% of the money",
           "What unit trusts held at the end of each quarter, share of assets. Gaps are quarters with no usable table",
           "Source: Capital Markets Authority, statistical bulletins to December 2024 and CIS reports from March 2025.")
    save(fig, out, "asset_mix")


def rate_printings(out):
    """How many different values the bulletins printed for each month's T-bill rate."""
    d = query("""select period as month, printings as all_printings,
                        case when restated then 2 else 1 end as distinct_values
                 from marts.mart_restatements where dataset = 'interest rate' and item = 'tbill_91'
                 union all
                 select month, 1, 1 from intermediate.int_rates__monthly
                 where measure = 'tbill_91' and all_printings = 1 order by 1""")
    d["month"] = pd.to_datetime(d["month"])
    yrs = sorted(d["month"].dt.year.unique())
    grid = np.full((len(yrs), 12), np.nan)
    counts = np.full((len(yrs), 12), np.nan)
    for _, r in d.iterrows():
        grid[yrs.index(r["month"].year), r["month"].month - 1] = r["distinct_values"]
        counts[yrs.index(r["month"].year), r["month"].month - 1] = r["all_printings"]
    fig, ax = plt.subplots(figsize=(10, 5.6))
    fig.subplots_adjust(left=0.07, right=0.98, top=0.76, bottom=0.08)
    cmap = ListedColormap(["#f1f1ef", ORANGE])
    ax.pcolormesh(np.ma.masked_invalid(grid), cmap=cmap, vmin=0.5, vmax=2.5, edgecolors="white", linewidth=1.2)
    for i in range(len(yrs)):
        for j in range(12):
            if not np.isnan(counts[i, j]):
                ax.text(j + 0.5, i + 0.5, f"{counts[i, j]:.0f}", ha="center", va="center", fontsize=7.5,
                        color=INK if grid[i, j] < 2 else "white")
            elif pd.Timestamp(yrs[i], j + 1, 1) < d["month"].max():
                ax.text(j + 0.5, i + 0.5, "none", ha="center", va="center", fontsize=7, color=INK_2)
    ax.invert_yaxis()
    ax.set_xlim(0, 12)
    ax.set_ylim(len(yrs), 0)
    ax.set_xticks(np.arange(12) + 0.5, ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
                                        "Nov", "Dec"])
    ax.set_yticks(np.arange(len(yrs)) + 0.5, yrs)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.legend(handles=[Patch(color="#f1f1ef", label="Same value every time"),
                       Patch(color=ORANGE, label="Printed with different values")],
              loc="lower left", bbox_to_anchor=(0, 1.0), ncol=4, frameon=False, fontsize=9)
    n = (d["distinct_values"] > 1).sum()
    titles(fig, f"The bulletins printed {n} months of T-bill rates with more than one value",
           "Number in each cell: how many bulletins printed that month's 91-day Treasury bill rate", BUL_RATES)
    save(fig, out, "rate_printings")


def restatements(out):
    d = query("""select dataset, item, period, spread, revision, restated from marts.mart_restatements""")
    order = ["industry total", "fund type", "scheme", "interest rate"]
    labels = {"industry total": "Industry total", "fund type": "Fund type", "scheme": "Scheme assets",
              "interest rate": "Interest rate"}
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.6), gridspec_kw={"width_ratios": [1.1, 1]})
    fig.subplots_adjust(left=0.13, right=0.97, top=0.74, bottom=0.14, wspace=0.35)
    ax = axes[0]
    rng = np.random.default_rng(7)
    for i, ds in enumerate(order[:3]):
        g = d[(d["dataset"] == ds) & d["restated"]]
        x = g["revision"] * 100
        ax.scatter(x, i + rng.uniform(-0.18, 0.18, len(g)), s=36, color=ORANGE, alpha=0.9, edgecolor="white",
                   linewidth=0.8)
        same = d[(d["dataset"] == ds) & ~d["restated"]]
        ax.text(-34, i, f"{len(g)} of {len(g) + len(same)}", va="center", ha="left", fontsize=8.5, color=INK_2)
    ax.axvline(0, color=INK_2, linewidth=0.8)
    ax.set_yticks(range(3), [labels[o] for o in order[:3]])
    ax.invert_yaxis()
    plain_axes(ax, "x")
    ax.set_xlim(-35, 25)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:+.0f}%")
    ax.set_title("Last printing against first, revised figures only", fontsize=9.5, loc="left", color=INK_2)
    ax = axes[1]
    g = d[d["dataset"] == "interest rate"]
    names = {"tbill_91": "91-day T-bill", "deposit": "Deposit", "lending": "Lending", "overdraft": "Overdraft",
             "savings": "Savings", "cbr": "Central Bank Rate"}
    summary = g.groupby("item").agg(months=("restated", "size"), restated=("restated", "sum")).sort_values("restated")
    ax.barh(range(len(summary)), summary["months"], color="#f1f1ef", height=0.6)
    ax.barh(range(len(summary)), summary["restated"], color=ORANGE, height=0.6)
    for i, (k, r) in enumerate(summary.iterrows()):
        ax.text(r["months"] + 2, i, f"{r['restated']:.0f} of {r['months']:.0f}", va="center", fontsize=8.5)
    ax.set_yticks(range(len(summary)), [names[k] for k in summary.index])
    plain_axes(ax, "x")
    ax.set_xlim(0, 200)
    ax.set_title("Months printed more than once with different values", fontsize=9.5, loc="left", color=INK_2)
    titles(fig, "The CMA rarely revises its fund figures, but its rate tables disagree with themselves",
           "Every figure printed in more than one document, after allowing for rounding", BOTH)
    save(fig, out, "restatements")


def checks(out):
    d = query("select check_name, status from marts.mart_checks")
    labels = {"schemes_add_up_to_total": "Schemes add up to the total",
              "fund_types_add_up": "Fund types add up to the total",
              "mmf_funds_add_up": "Money market funds add up",
              "asset_classes_add_up": "Asset classes add up",
              "asset_table_repeats_previous_quarter": "Asset table is new each quarter",
              "bulletin_total_matches_cis_report": "Bulletin total matches CIS report",
              "fund_type_swaps_back": "No fund type jumps and swaps back",
              "yield_repeats_previous_report": "Yield is new each report",
              "rate_dated_consistently": "Rate row and heading agree on the year",
              "deposit_rate_above_savings": "Deposit rate is above the savings rate",
              "rate_matches_imf": "Rate matches the IMF within a point"}
    order = list(labels)
    fig, ax = plt.subplots(figsize=(10.5, 5.6))
    fig.subplots_adjust(left=0.31, right=0.83, top=0.8, bottom=0.08)
    for i, name in enumerate(order):
        g = d[d["check_name"] == name]
        n, ok = len(g), int((g["status"] == "pass").sum())
        fail_w = max((n - ok) / n * 100, 0.8) if n > ok else 0
        ax.barh(i, 100 - fail_w, color=BLUE, height=0.56)
        if fail_w:
            ax.barh(i, fail_w, left=100 - fail_w, color=ORANGE, height=0.56)
        ax.text(101.5, i, f"{ok:,} of {n:,}", va="center", fontsize=9)
    ax.set_yticks(range(len(order)), [labels[o] for o in order], fontsize=9.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)
    ax.legend(handles=[Patch(color=BLUE, label="Passed"), Patch(color=ORANGE, label="Failed, cause recorded in the repo")],
              loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=2, frameon=False, fontsize=9)
    n_fail = (d["status"] != "pass").sum()
    titles(fig, f"{len(d) - n_fail:,} of {len(d):,} checks pass, and all {n_fail} failures have a known cause", "",
           BOTH + " IMF International Financial Statistics.")
    save(fig, out, "checks")


def lineage(out):
    d = query("select quarter_end, dataset, covered from marts.mart_source_coverage")
    d["quarter_end"] = pd.to_datetime(d["quarter_end"])
    names = ["Scheme assets (bulletin)", "Asset classes (bulletin)", "Interest rates (bulletin)",
             "Asset classes (CIS report)",
             "Industry total (CIS report)", "Fund types (CIS report)", "Fund by fund (CIS report)",
             "Average yield (CIS report)"]
    qs = sorted(d["quarter_end"].unique())
    qs = [pd.Timestamp(q) for q in qs]
    grid = np.zeros((len(names), len(qs)))
    for _, r in d.iterrows():
        if r["dataset"] in names:
            grid[names.index(r["dataset"]), qs.index(r["quarter_end"])] = 1 + (" (CIS" in r["dataset"]) if r["covered"] else 0
    fig, ax = plt.subplots(figsize=(10.5, 4.2))
    fig.subplots_adjust(left=0.25, right=0.98, top=0.74, bottom=0.12)
    ax.pcolormesh(grid, cmap=ListedColormap(["#f1f1ef", BLUE, LIGHT]), vmin=0, vmax=2, edgecolors="white",
                  linewidth=1.2)
    ax.invert_yaxis()
    ax.tick_params(which="both", length=0)
    ax.set_yticks(np.arange(len(names)) + 0.5, names)
    year_ticks(ax, qs, 1)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.legend(handles=[Patch(color=BLUE, label="Statistical bulletin"), Patch(color=LIGHT, label="CIS report"),
                       Patch(color="#f1f1ef", label="Not available")],
              loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, frameon=False, fontsize=9)
    titles(fig, "The CMA printed fund yields for four quarters and fund-by-fund figures for five", "", BOTH)
    save(fig, out, "lineage")


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/charts")
    out.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[2:])
    for f in [industry_growth, fund_type_share, growth_waterfall, rates, real_rates_heatmap, yield_dumbbell,
              scheme_dumbbell, concentration, scheme_multiples, mmf_funds, asset_mix, rate_printings, restatements,
              checks, lineage]:
        if not only or f.__name__ in only:
            f(out)
            print("drew", f.__name__)


if __name__ == "__main__":
    main()
