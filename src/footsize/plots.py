"""Static figures for the README (PNG, light mode).

Palette: the validated default categorical slots (blue, orange, aqua) and a
blue <-> red diverging pair with a grey midpoint. Text always uses text inks,
never series colours.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mticker  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from statsmodels.nonparametric.smoothers_lowess import lowess  # noqa: E402

from .analysis import BIG_COUNTRY  # noqa: E402
from .config import FIGURES  # noqa: E402

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
RED, GREY_MID = "#ec4647", "#efefef"
INK, INK_2, GRID, MUTED = "#191919", "#666666", "#e6e6e6", "#b8b8b8"

plt.rcParams.update({
    "figure.dpi": 150, "savefig.dpi": 150, "savefig.bbox": "tight", "savefig.facecolor": "white",
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
    "axes.edgecolor": MUTED, "axes.labelcolor": INK_2, "axes.titlesize": 13,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlepad": 24, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "xtick.color": INK_2, "ytick.color": INK_2,
    "legend.frameon": False,
})


def _pop_axis(ax, which="x"):
    axis = ax.xaxis if which == "x" else ax.yaxis
    (ax.set_xscale if which == "x" else ax.set_yscale)("log")
    axis.set_major_formatter(mticker.FuncFormatter(
        lambda v, _: f"{v/1e9:g}B" if v >= 1e9 else (f"{v/1e6:g}M" if v >= 1e6 else f"{v/1e3:g}k")))


def _subtitle(ax, text):
    ax.text(0, 1.012, text, transform=ax.transAxes, color=INK_2, fontsize=9.5, va="bottom")


def _source(fig, text="Data: martj42/international_results, World Bank, OWID · Elo computed in this repo"):
    fig.text(0.01, -0.06, text, color=INK_2, fontsize=7.5, transform=fig.transFigure)


def fig_size_vs_elo(m: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9, 5.6))
    ax.scatter(m.population, m.elo_mean, s=26, color=BLUE, alpha=0.55, edgecolor="white", linewidth=0.8, zorder=3)
    sm = lowess(m.elo_mean, np.log10(m.population), frac=0.45)
    ax.plot(10 ** sm[:, 0], sm[:, 1], color=INK, lw=2, zorder=4)
    ax.axvline(BIG_COUNTRY, color=INK_2, lw=1, ls=(0, (4, 3)), zorder=2)
    ax.text(BIG_COUNTRY * 1.08, m.elo_mean.min() + 10, "10M", color=INK_2, fontsize=9)
    labels = ["Brazil", "Uruguay", "Croatia", "Iceland", "Poland", "China", "India", "Spain",
              "England", "United States", "Pakistan", "San Marino", "Faroe Islands", "Morocco", "Indonesia"]
    nudge = {"Uruguay": (-52, 4), "Croatia": (6, -3), "Morocco": (6, -10)}
    for _, r in m[m.team.isin(labels)].iterrows():
        ax.annotate(r.team, (r.population, r.elo_mean), xytext=nudge.get(r.team, (5, 4)), textcoords="offset points",
                    fontsize=8.5, color=INK, weight="bold" if r.team == "Poland" else "normal")
    _pop_axis(ax)
    ax.set_xlabel("Population, average 2000–2025 (log scale)")
    ax.set_ylabel("Mean Elo rating 2000–2026")
    ax.set_title("Size helps — up to about 10 million people")
    _subtitle(ax, "Each dot is a national team (206). Black line: LOWESS trend. "
                  "Above 10M the remaining rise is explained by wealth (chart 3).")
    _source(fig)
    fig.savefig(FIGURES / "01_size_vs_elo.png")
    plt.close(fig)


def fig_correlations(corr: pd.DataFrame) -> None:
    c = corr.iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    y = np.arange(len(c))
    ax.hlines(y, c.ci_low, c.ci_high, color=MUTED, lw=2, zorder=2)
    ax.scatter(c.rho, y, s=60, color=BLUE, zorder=3, edgecolor="white", linewidth=1.5)
    for yi, (_, r) in zip(y, c.iterrows()):
        if r.rho >= 0:
            ax.text(r.ci_high + 0.02, yi, f"{r.rho:.2f}", va="center", fontsize=9, color=INK)
        else:
            ax.text(r.ci_low - 0.02, yi, f"{r.rho:.2f}", va="center", ha="right", fontsize=9, color=INK)
    ax.set_yticks(y, c.label)
    ax.axvline(0, color=INK_2, lw=1)
    ax.set_xlim(-0.5, 1)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Spearman correlation with mean Elo 2000–2026 (95% bootstrap CI)")
    ax.set_title("Which kind of 'big' matters?")
    _subtitle(ax, "Football tradition and economic size beat headcount; density doesn't help.")
    _source(fig)
    fig.savefig(FIGURES / "02_which_size_matters.png")
    plt.close(fig)


def fig_two_regimes(reg: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    groups = [("small", "Below 10M people"), ("big", "10M people and above")]
    colors = {"log_pop": BLUE, "log_gdp_pc": ORANGE}
    for gi, (key, _label) in enumerate(groups):
        for vi, var in enumerate(["log_pop", "log_gdp_pc"]):
            r = reg[(reg.regime == key) & (reg.variable == var)].iloc[0]
            yy = gi * 1.0 + (0.18 if vi == 0 else -0.18)
            ax.hlines(yy, r.ci_low, r.ci_high, color=colors[var], lw=2.2, alpha=0.6)
            ax.scatter(r.coef, yy, s=70, color=colors[var], edgecolor="white", linewidth=1.5, zorder=3)
            name = "Population ×10" if var == "log_pop" else "GDP per capita ×10"
            ax.text(r.ci_high + 8, yy, f"{name}: {r.coef:+.0f} Elo", va="center", fontsize=9, color=INK)
    ax.set_yticks([0, 1], [f"{g[1]}\n(n={int(reg[reg.regime == g[0]].n.iloc[0])})" for g in groups])
    ax.axvline(0, color=INK_2, lw=1)
    ax.set_xlim(-150, 560)
    ax.set_ylim(-0.6, 1.6)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Effect on mean Elo (OLS, HC3 95% CI, controlling for latitude)")
    ax.set_title("Two regimes: small nations need people, big nations need money")
    _subtitle(ax, "Below 10M, a 10× larger population is worth ~+200 Elo. Above 10M it is worth nothing.")
    _source(fig)
    fig.savefig(FIGURES / "03_two_regimes.png")
    plt.close(fig)


def fig_partial_dependence(pdp: pd.DataFrame, cv_r2: float) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    ax.plot(pdp.population, pdp.elo, color=BLUE, lw=2)
    ax.axvline(BIG_COUNTRY, color=INK_2, lw=1, ls=(0, (4, 3)))
    _pop_axis(ax)
    ax.set_xlabel("Population (log scale)")
    ax.set_ylabel("Predicted mean Elo")
    ax.set_title("A model with no shape assumptions: steep below 10M, nearly flat above")
    _subtitle(ax, "Random-forest partial dependence on population (holding wealth, area, density, latitude). "
                  f"CV R² = {cv_r2:.2f}")
    _source(fig)
    fig.savefig(FIGURES / "04_rf_partial_dependence.png")
    plt.close(fig)


def fig_overperformance(over: pd.DataFrame) -> None:
    ranked = over[over.in_ranking]
    top, bottom = ranked.head(15), ranked.tail(10)
    pol = ranked[ranked.team == "Poland"]
    d = pd.concat([top, pol, bottom]).drop_duplicates("team")
    d = d.sort_values("overperformance")
    fig, ax = plt.subplots(figsize=(8.5, 8))
    colors = [BLUE if v > 0 else RED for v in d.overperformance]
    colors = [INK if t == "Poland" else c for t, c in zip(d.team, colors)]
    ax.barh(d.team, d.overperformance, color=colors, height=0.72)
    for i, (_, r) in enumerate(d.iterrows()):
        x = r.overperformance
        ax.text(x + (8 if x >= 0 else -8), i, f"{x:+.0f}", va="center", ha="left" if x >= 0 else "right",
                fontsize=8.5, color=INK)
    ax.axvline(0, color=INK_2, lw=1)
    ax.grid(axis="y", visible=False)
    ax.set_xlim(d.overperformance.min() - 90, d.overperformance.max() + 70)
    ax.set_xlabel("Actual minus expected mean Elo (expected = f(population, GDP per capita, latitude))")
    ax.set_title("Who punches above their weight? (countries ≥ 1M people)")
    pr = int(pol["rank"].iloc[0])
    _subtitle(ax, f"Top 15, bottom 10, and Poland (#{pr} of {len(ranked)}: exactly where its size and wealth predict)")
    _source(fig)
    fig.savefig(FIGURES / "05_overperformance.png")
    plt.close(fig)


def fig_over_time(t: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    for var, color, label in (("log_pop", BLUE, "Population ×10"), ("log_gdp_pc", ORANGE, "GDP per capita ×10")):
        d = t[t.variable == var]
        ax.fill_between(d.year, d.ci_low, d.ci_high, color=color, alpha=0.10, lw=0)
        ax.plot(d.year, d.coef, color=color, lw=2)
        ax.text(d.year.iloc[-1] + 0.4, d.coef.iloc[-1], label, color=INK, va="center", fontsize=9)
    ax.set_xlim(t.year.min() - 0.5, t.year.max() + 6)
    ax.set_xticks(range(2000, int(t.year.max()) + 1, 5))
    ax.set_ylim(0, 1)
    ax.set_ylabel("Effect on year-end Elo (in SDs)")
    ax.set_title("Globalisation has not shrunk the size advantage")
    _subtitle(ax, "Yearly cross-sectional regressions on standardised Elo, 95% CI")
    _source(fig)
    fig.savefig(FIGURES / "06_size_effect_over_time.png")
    plt.close(fig)


def fig_trophies(by_q: pd.DataFrame, finals: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), gridspec_kw={"width_ratios": [1.1, 1]})
    ax = axes[0]
    x = np.arange(len(by_q))
    w = 0.38
    ax.bar(x - w / 2 - 0.01, by_q.continental_titles, w, color=BLUE, label="Continental titles")
    ax.bar(x + w / 2 + 0.01, by_q.world_cups, w, color=ORANGE, label="World Cups")
    for xi, (_, r) in zip(x, by_q.iterrows()):
        ax.text(xi - w / 2, r.continental_titles + 0.6, int(r.continental_titles), ha="center", fontsize=8.5)
        if r.world_cups:
            ax.text(xi + w / 2, r.world_cups + 0.6, int(r.world_cups), ha="center", fontsize=8.5)
    def fmt(v):
        return f"{v/1e9:.1f}B" if v >= 1e9 else (f"{v/1e6:.0f}M" if v >= 1e7 else f"{v/1e6:.1f}M")
    lab = [f"{q.split()[0]}\n{'<' + fmt(b) if i == 0 else fmt(a) + '–' + fmt(b)}"
           for i, (q, a, b) in enumerate(zip(by_q.quintile, by_q.pop_from, by_q.pop_to))]
    ax.set_xticks(x, lab, fontsize=8.5)
    ax.set_xlabel("Population quintile (smallest → largest)")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left")
    ax.set_ylabel("Titles 2000–2026")
    ax.set_title("Trophies go to big countries")
    _subtitle(ax, "Population quintiles, ~41 countries each")

    ax = axes[1]
    f = finals.sort_values("edition_year")
    for i, (_, r) in enumerate(f.iterrows()):
        ax.plot([r.runner_up_pop, r.winner_pop], [i, i], color=MUTED, lw=1.5, zorder=1)
        ax.scatter(r.winner_pop, i, s=70, color=ORANGE, zorder=3, edgecolor="white", linewidth=1.5)
        ax.scatter(r.runner_up_pop, i, s=55, color="white", edgecolor=BLUE, linewidth=1.8, zorder=3)
        ax.text(1.3e8 * 2.4, i, f"{r.winner} – {r.runner_up}", va="center", fontsize=8.5)
    ax.set_yticks(range(len(f)), f.edition_year.astype(int))
    _pop_axis(ax)
    ax.set_xlim(2e6, 1.3e8 * 2.2)
    ax.axvline(BIG_COUNTRY, color=INK_2, lw=1, ls=(0, (4, 3)))
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Population (log)")
    ax.set_title("World Cup finals")
    _subtitle(ax, "● winner   ○ runner-up")
    fig.tight_layout(w_pad=10)
    _source(fig)
    fig.savefig(FIGURES / "07_trophies.png")
    plt.close(fig)


def fig_men_women(mw: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    ys = {("Men", "log_pop"): 1.17, ("Women", "log_pop"): 0.83, ("Men", "log_gdp_pc"): 0.17, ("Women", "log_gdp_pc"): -0.17}
    colors = {"Men": BLUE, "Women": AQUA}
    for _, r in mw.iterrows():
        y = ys[(r.game, r.variable)]
        ax.hlines(y, r.ci_low, r.ci_high, color=colors[r.game], lw=2.2, alpha=0.6)
        ax.scatter(r.coef, y, s=65, color=colors[r.game], zorder=3, edgecolor="white", linewidth=1.5)
        ax.text(r.ci_high + 0.03, y, f"{r.game}: {r.coef:.2f}", va="center", fontsize=9)
    ax.set_yticks([1, 0], ["Population ×10", "GDP per capita ×10"])
    ax.set_ylim(-0.5, 1.5)
    ax.set_xlim(0, 1.3)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Effect on mean Elo, in standard deviations (95% CI)")
    ax.set_title("The women's game follows the same rules")
    _subtitle(ax, "Same model, same 202 countries; wealth matters slightly more for women")
    _source(fig, "Data: martj42/international_results + womens-international-results, World Bank · Elo computed in this repo")
    fig.savefig(FIGURES / "08_men_vs_women.png")
    plt.close(fig)


def make_all(out: dict) -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig_size_vs_elo(out["m"])
    fig_correlations(out["corr"])
    fig_two_regimes(out["regimes"])
    fig_partial_dependence(out["rf"]["pdp"], out["rf"]["cv_r2_mean"])
    fig_overperformance(out["over"])
    fig_over_time(out["time"])
    fig_trophies(out["troph"]["by_quintile"], out["troph"]["world_cup_finals"])
    fig_men_women(out["mw"])


# --------------------------------------------------------------------- talent layer
def _eur(v: float) -> str:
    return f"€{v/1e9:.1f}B" if v >= 1e9 else f"€{v/1e6:.0f}M"


def fig_talent_plateau(t: pd.DataFrame, reg: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9, 5.6))
    d = t[t.best26_value_eur >= 1e6]
    ax.scatter(d.population, d.best26_value_eur, s=26, color=BLUE, alpha=0.55, edgecolor="white", linewidth=0.8, zorder=3)
    sm = lowess(np.log10(d.best26_value_eur), np.log10(d.population), frac=0.45)
    ax.plot(10 ** sm[:, 0], 10 ** sm[:, 1], color=INK, lw=2, zorder=4)
    ax.axvline(BIG_COUNTRY, color=INK_2, lw=1, ls=(0, (4, 3)), zorder=2)
    labels = {"Brazil": (5, 4), "Spain": (5, 4), "Portugal": (6, 4), "Croatia": (-46, 4), "Uruguay": (-50, -10),
              "Serbia": (5, -10), "Iceland": (5, 4), "Poland": (5, -12), "China": (-34, 6), "India": (5, 4),
              "United States": (5, -10), "Ukraine": (5, 4)}
    for _, r in d[d.team.isin(labels)].iterrows():
        dx, dy = labels[r.team]
        ax.annotate(r.team, (r.population, r.best26_value_eur), xytext=(-6 if dx < 0 else dx, dy),
                    textcoords="offset points", ha="right" if dx < 0 else "left", va="center",
                    fontsize=8.5, color=INK, weight="bold" if r.team == "Poland" else "normal")
    _pop_axis(ax)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: _eur(v)))
    ax.set_xlabel("Population (log scale)")
    ax.set_ylabel("Market value of best 26 players, avg 2012–2025 (log)")
    e = reg.set_index(["regime", "variable"]).elasticity
    ax.set_title("The plateau is in player production")
    _subtitle(ax, f"Holding wealth fixed: below 10M, squad value grows ~1:1 with population (elasticity "
                  f"{e[('small', 'log_pop')]:.2f}); above 10M it doesn't ({e[('big', 'log_pop')]:+.2f}), "
                  f"wealth does ({e[('big', 'log_gdp_pc')]:.2f}).")
    _source(fig, "Data: Transfermarkt via dcaribou/transfermarkt-datasets, World Bank · countries with ≥ €1M squad value")
    fig.savefig(FIGURES / "09_talent_plateau.png")
    plt.close(fig)


def fig_europe_value_vs_elo(eu: pd.DataFrame, meta: dict) -> None:
    fig, ax = plt.subplots(figsize=(9, 5.8))
    ax.scatter(eu.best26_value_eur, eu.elo_2012_2026, s=34, color=BLUE, alpha=0.7, edgecolor="white", linewidth=0.8, zorder=3)
    xs = np.linspace(np.log10(eu.best26_value_eur.min()), np.log10(eu.best26_value_eur.max()), 50)
    b = meta["elo_per_10x_value"]
    a = (eu.elo_2012_2026 - b * np.log10(eu.best26_value_eur)).mean()
    ax.plot(10 ** xs, a + b * xs, color=INK, lw=1.6, zorder=2)
    pol = eu[eu.team == "Poland"].iloc[0]
    ax.scatter(pol.best26_value_eur, pol.elo_2012_2026, s=70, color=INK, zorder=5, edgecolor="white", linewidth=1.5)
    ax.annotate("", xy=(pol.best26_value_eur, pol.elo_from_squad), xytext=(pol.best26_value_eur, pol.elo_2012_2026),
                arrowprops=dict(arrowstyle="-", color=INK, lw=1.2, ls=(0, (2, 2))))
    ax.annotate(f"Poland: {_eur(pol.best26_value_eur)} squad,\nplays like {_eur(pol.plays_like_value_eur)}",
                (pol.best26_value_eur, pol.elo_2012_2026), xytext=(14, -34), textcoords="offset points",
                fontsize=9, weight="bold", color=INK)
    labels = {"Spain": (-1, 0), "France": (7, 0), "Portugal": (-1, 0), "Croatia": (7, 0), "Switzerland": (-1, 0),
              "Ukraine": (-1, 4), "Serbia": (7, 0), "Hungary": (-1, 0), "Kazakhstan": (7, 0), "Turkey": (7, -8)}
    for _, r in eu[eu.team.isin(labels)].iterrows():
        dx, dy = labels[r.team]
        ax.annotate(r.team, (r.best26_value_eur, r.elo_2012_2026), xytext=(-6 if dx < 0 else dx, dy),
                    textcoords="offset points", ha="right" if dx < 0 else "left", va="center", fontsize=8.5, color=INK)
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: _eur(v)))
    ax.set_xlabel("Market value of best 26 players, avg 2012–2025 (log)")
    ax.set_ylabel("Mean Elo 2012–2026")
    ax.set_title(f"In Europe, squad value explains {meta['r2_conversion']:.0%} of national-team strength")
    _subtitle(ax, f"UEFA countries with ≥ 1M people (n = {meta['n']}). Every 10× in squad value ≈ +{b:.0f} Elo.")
    _source(fig, "Data: Transfermarkt via dcaribou/transfermarkt-datasets · Elo computed in this repo")
    fig.savefig(FIGURES / "10_europe_value_vs_elo.png")
    plt.close(fig)


def fig_talent_conversion_map(eu: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9, 6.4))
    x = np.log10(1 + eu.talent_vs_expected)
    ax.axvline(0, color=INK_2, lw=1)
    ax.axhline(0, color=INK_2, lw=1)
    ax.scatter(x, eu.conversion, s=np.clip(np.sqrt(eu.population) / 60, 14, 140), color=BLUE, alpha=0.55,
               edgecolor="white", linewidth=0.8, zorder=3)
    pol = eu.team == "Poland"
    ax.scatter(x[pol], eu.conversion[pol], s=110, color=INK, zorder=5, edgecolor="white", linewidth=1.5)
    show = eu[(eu.population >= 8e6) | eu.team.isin(["Croatia", "Serbia", "Switzerland", "Denmark", "Norway",
                                                     "Scotland", "Wales", "Iceland", "Montenegro"])]
    nudge = {"Russia": (6, -10), "Germany": (6, 4), "France": (6, -13), "Italy": (6, -10), "England": (6, -10),
             "Sweden": (6, -10), "Greece": (-44, -12), "Czech Republic": (6, -4), "Austria": (6, -10),
             "Ukraine": (6, 9), "Belgium": (6, 4), "Netherlands": (6, 4), "Wales": (6, -10)}
    for _, r in show.iterrows():
        ax.annotate(r.team, (np.log10(1 + r.talent_vs_expected), r.conversion),
                    xytext=nudge.get(r.team, (6, 2)), textcoords="offset points", fontsize=8.3,
                    color=INK, weight="bold" if r.team == "Poland" else "normal")
    ticks = [-0.75, -0.5, 0, 1, 2, 4]
    ax.set_xticks([np.log10(1 + v) for v in ticks], [f"{v:+.0%}" if v else "as expected" for v in ticks])
    lim = max(abs(eu.conversion).max(), 1) * 1.15
    ax.set_ylim(-lim, lim)
    kw = dict(fontsize=8.5, color=INK_2, style="italic")
    ax.text(0.99, 0.98, "more talent, used well", transform=ax.transAxes, ha="right", va="top", **kw)
    ax.text(0.01, 0.98, "less talent, used well", transform=ax.transAxes, ha="left", va="top", **kw)
    ax.text(0.99, 0.02, "more talent, under-used", transform=ax.transAxes, ha="right", va="bottom", **kw)
    ax.text(0.01, 0.02, "less talent, under-used", transform=ax.transAxes, ha="left", va="bottom", **kw)
    ax.set_xlabel("Talent production: squad value vs what population & wealth predict (European model)")
    ax.set_ylabel("Conversion: Elo above / below what squad value predicts")
    ax.set_title("Poland's gap is conversion, not talent")
    _subtitle(ax, "UEFA countries with ≥ 1M people, 2012–2026. Dot size ∝ population. Labels: ≥ 8M people and selected others.")
    _source(fig, "Data: Transfermarkt via dcaribou/transfermarkt-datasets, World Bank · Elo computed in this repo")
    fig.savefig(FIGURES / "11_talent_vs_conversion.png")
    plt.close(fig)


def make_talent(out: dict) -> None:
    fig_talent_plateau(out["t"], out["regimes"])
    fig_europe_value_vs_elo(out["europe"], out["results"]["europe"])
    fig_talent_conversion_map(out["europe"])


# ---------------------------------------------------------------------- deep dive
def fig_coaches(res: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), gridspec_kw={"width_ratios": [1, 1]})
    ax = axes[0]
    t = pd.DataFrame(res["change_rate_by_tercile"])
    ax.bar(range(len(t)), t["mean"] * 100, color=[RED, MUTED, BLUE], width=0.6)
    for i, v in enumerate(t["mean"]):
        ax.text(i, v * 100 + 2, f"{v:.0%}", ha="center", fontsize=9.5)
    ax.set_xticks(range(len(t)), ["Worst third", "Middle", "Best third"])
    ax.set_ylim(0, 100)
    ax.set_ylabel("Coach replaced before next tournament (%)")
    ax.set_xlabel("Tournament result vs Elo expectation")
    ax.grid(axis="x", visible=False)
    ax.set_title("Bad tournaments get coaches fired")
    _subtitle(ax, f"{res['n_team_tournaments']} team-tournaments since 2006")

    ax = axes[1]
    b = pd.DataFrame(res["by_new_coach"]).sort_values("new_coach")
    for i, (_, r) in enumerate(b.iterrows()):
        ax.errorbar(i, r["mean"], yerr=1.96 * r["sem"], fmt="o", color=BLUE if r.new_coach else ORANGE,
                    markersize=8, capsize=0, elinewidth=2.2)
        ax.text(i + 0.08, r["mean"], f"{r['mean']:+.3f}", va="center", fontsize=9)
    ax.axhline(0, color=INK_2, lw=1)
    ax.set_xticks([0, 1], ["Same coach\nas last time", "New coach"])
    ax.set_xlim(-0.5, 1.6)
    ax.set_ylabel("Points per game vs Elo expectation (95% CI)")
    ax.grid(axis="x", visible=False)
    ax.set_title("…but stability doesn't help")
    _subtitle(ax, f"New-coach effect {res['new_coach_effect']:+.3f} (p = {res['new_coach_p']:.3f}), "
                  f"controlling for the previous tournament")
    fig.tight_layout(w_pad=6)
    _source(fig, "Data: coaches from Transfermarkt; results from martj42/international_results · Elo computed in this repo")
    fig.savefig(FIGURES / "12_coaches.png")
    plt.close(fig)


def fig_diaspora(d: pd.DataFrame) -> None:
    show = ["Morocco", "Algeria", "Scotland", "Republic of Ireland", "Wales", "Croatia", "Switzerland",
            "Portugal", "Serbia", "Ukraine", "Spain", "France", "England", "Poland", "Germany", "Brazil"]
    s = d[d.team.isin(show)].set_index("team").loc[[t for t in show if t in set(d.team)]].iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 6.2))
    y = np.arange(len(s))
    ax.hlines(y, 0, s.born_abroad_share * 100, color=BLUE, lw=2, alpha=0.35)
    ax.scatter(s.born_abroad_share * 100, y, s=60, color=BLUE, zorder=3, edgecolor="white", linewidth=1.5,
               label="Imported: share of best-26 value born abroad")
    ax.scatter(s.exported_share * 100, y, s=60, color="white", edgecolor=ORANGE, linewidth=2, zorder=3,
               label="Exported: share of home-born best-26 value playing for others")
    ax.set_yticks(y, s.index)
    for lbl in ax.get_yticklabels():
        if lbl.get_text() == "Poland":
            lbl.set_fontweight("bold"); lbl.set_color(INK)
    ax.set_xlim(-2, 100)
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right", fontsize=8.5)
    ax.set_xlabel("% of squad value, average 2012–2025")
    ax.set_title("Diaspora: who imports talent, who loses it")
    _subtitle(ax, "Poland is a closed system: ~6% of its talent was born abroad, ~4% of its home-born talent plays for others")
    _source(fig, "Data: Transfermarkt (citizenship, place of birth, valuations); USSR/Yugoslavia/ČSSR births count as home-born")
    fig.savefig(FIGURES / "13_diaspora.png")
    plt.close(fig)


def fig_panel(cross: pd.DataFrame, res: dict) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    specs = ["pooled", "country FE"]
    for di, (direction, color) in enumerate((("talent → Elo", BLUE), ("Elo → talent", ORANGE))):
        for si, spec in enumerate(specs):
            r = cross[(cross.spec == spec) & (cross.direction == direction)].iloc[0]
            yy = si + (0.15 if di == 0 else -0.15)
            ax.hlines(yy, r.ci_low, r.ci_high, color=color, lw=2.2, alpha=0.6)
            ax.scatter(r.coef, yy, s=65, color=color, zorder=3, edgecolor="white", linewidth=1.5)
            ax.text(r.ci_high + 0.004, yy, f"{direction}: {r.coef:.3f}" + ("" if r.p < 0.05 else " (n.s.)"),
                    va="center", fontsize=9)
    ax.set_yticks([0, 1], ["Pooled", "Within country\n(country fixed effects)"])
    ax.axvline(0, color=INK_2, lw=1)
    ax.set_xlim(-0.04, 0.24)
    ax.set_ylim(-0.6, 1.6)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Effect of last year's predictor on this year's outcome (in SDs, 95% CI)")
    ax.set_title("Talent drives results, not the other way round")
    _subtitle(ax, f"Cross-lagged panel, {res['n_teams']} countries × 2013–2025. "
                  "Year-to-year GDP changes have no effect on Elo.")
    _source(fig, "Data: Transfermarkt valuations, World Bank · Elo computed in this repo")
    fig.savefig(FIGURES / "14_talent_drives_results.png")
    plt.close(fig)


def fig_calibration(cal: pd.DataFrame, res: dict) -> None:
    fig, ax = plt.subplots(figsize=(5.6, 5.2))
    ax.plot([0, 1], [0, 1], color=MUTED, lw=1.2, ls=(0, (4, 3)))
    ax.plot(cal.expected, cal.actual, color=BLUE, lw=2, marker="o", markersize=7, markeredgecolor="white")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Elo expected score (home side)")
    ax.set_ylabel("Actual score (W = 1, D = 0.5)")
    ax.set_title("The Elo engine is well calibrated")
    _subtitle(ax, f"{res['n']:,} competitive games since 2000 · "
                  f"favourite wins {res['favourite_wins_share']:.0%} of decisive ones")
    _source(fig, "Data: martj42/international_results · Elo computed in this repo")
    fig.savefig(FIGURES / "15_elo_calibration.png")
    plt.close(fig)


def make_deepdive(out: dict) -> None:
    fig_coaches(out["results"]["coaches"])
    fig_diaspora(out["diaspora"])
    fig_panel(out["cross"], out["results"]["panel"])
    fig_calibration(out["calibration"], out["results"]["elo_calibration"])
