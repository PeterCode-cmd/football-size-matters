"""Statistical analysis: does country size explain 21st-century football strength?

Every number quoted in the README is produced here and written to
reports/results.json, so the write-up can be regenerated, never hand-typed.
"""

from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats
from sklearn.ensemble import RandomForestRegressor
from sklearn.inspection import partial_dependence, permutation_importance
from sklearn.model_selection import KFold, cross_val_score

from .config import DATA_PROCESSED, END_YEAR, REPORTS, START_YEAR, round_floats

log = logging.getLogger(__name__)

BIG_COUNTRY = 10_000_000  # threshold separating the two regimes (see README)
MIN_POP_RANKING = 1_000_000  # micro-states excluded from the headline ranking
SEED = 42
RANK_COLS = ["team", "population", "elo_mean", "elo_expected", "overperformance"]


# --------------------------------------------------------------------------- data
def load_country() -> pd.DataFrame:
    m = pd.read_csv(DATA_PROCESSED / "mart_country.csv")
    m = m.dropna(subset=["population", "gdp_pc", "area_km2", "elo_mean"]).copy()
    m["log_pop"] = np.log10(m.population)
    m["log_area"] = np.log10(m.area_km2)
    m["log_gdp"] = np.log10(m.gdp)
    m["log_gdp_pc"] = np.log10(m.gdp_pc)
    m["log_density"] = np.log10(m.density)
    m["abs_lat"] = m.lat.abs()
    m["log_history"] = np.log1p(m.matches_before_window)
    m["regime"] = np.where(m.population >= BIG_COUNTRY, "big", "small")
    return m.sort_values("team").reset_index(drop=True)


def load_panel() -> pd.DataFrame:
    f = pd.read_csv(DATA_PROCESSED / "fct_team_year.csv").dropna(subset=["population", "gdp_pc"])
    f["log_pop"] = np.log10(f.population)
    f["log_gdp_pc"] = np.log10(f.gdp_pc)
    return f.sort_values(["team", "year"]).reset_index(drop=True)


# ----------------------------------------------------------------------- analyses
SIZE_DIMENSIONS = {
    "log_pop": "Population",
    "log_area": "Land area",
    "log_gdp": "Total GDP",
    "log_gdp_pc": "GDP per capita",
    "log_density": "Population density",
    "abs_lat": "Distance from equator",
    "log_history": "Internationals played before 2000",
}


def correlations(m: pd.DataFrame, n_boot: int = 2000) -> pd.DataFrame:
    """Spearman correlation of each 'size' dimension with mean Elo, bootstrap 95% CI."""
    rng = np.random.default_rng(SEED)
    rows = []
    y = m.elo_mean.to_numpy()
    for col, label in SIZE_DIMENSIONS.items():
        x = m[col].to_numpy()
        rho = stats.spearmanr(x, y).statistic
        idx = rng.integers(0, len(m), (n_boot, len(m)))
        boots = [stats.spearmanr(x[i], y[i]).statistic for i in idx]
        lo, hi = np.percentile(boots, [2.5, 97.5])
        rows.append(dict(variable=col, label=label, rho=rho, ci_low=lo, ci_high=hi))
    return pd.DataFrame(rows).sort_values("rho", ascending=False, ignore_index=True)


def ols_ladder(m: pd.DataFrame) -> pd.DataFrame:
    """A sequence of nested OLS models (HC3 robust SEs)."""
    specs = {
        "1. population only": "elo_mean ~ log_pop",
        "2. + wealth": "elo_mean ~ log_pop + log_gdp_pc",
        "3. + latitude": "elo_mean ~ log_pop + log_gdp_pc + abs_lat",
        "4. + football history": "elo_mean ~ log_pop + log_gdp_pc + abs_lat + log_history",
        "5. + confederation FE": "elo_mean ~ log_pop + log_gdp_pc + abs_lat + log_history + C(confederation)",
    }
    rows = []
    for name, f in specs.items():
        r = smf.ols(f, m).fit(cov_type="HC3")
        row = dict(model=name, n=int(r.nobs), r2=r.rsquared, adj_r2=r.rsquared_adj)
        for v in ("log_pop", "log_gdp_pc", "abs_lat", "log_history"):
            if v in r.params:
                row[f"b_{v}"] = r.params[v]
                row[f"p_{v}"] = r.pvalues[v]
        rows.append(row)
    return pd.DataFrame(rows)


def two_regimes(m: pd.DataFrame) -> pd.DataFrame:
    """Size and wealth effects estimated separately below/above 10M inhabitants."""
    rows = []
    for regime, d in m.groupby("regime"):
        r = smf.ols("elo_mean ~ log_pop + log_gdp_pc + abs_lat", d).fit(cov_type="HC3")
        ci = r.conf_int()
        for v, label in (("log_pop", "Population (×10)"), ("log_gdp_pc", "GDP per capita (×10)")):
            rows.append(
                dict(regime=regime, n=int(r.nobs), variable=v, label=label, coef=r.params[v],
                     ci_low=ci.loc[v, 0], ci_high=ci.loc[v, 1], p=r.pvalues[v])
            )
        rows[-1]["r2"] = rows[-2]["r2"] = r.rsquared
    return pd.DataFrame(rows)


def breakpoint_search(m: pd.DataFrame, n_boot: int = 300) -> dict:
    """Segmented regression: where does the population slope change? (bootstrap CI)."""
    grid = np.arange(5.5, 8.51, 0.05)
    base = np.column_stack([np.ones(len(m)), m.log_pop, m.log_gdp_pc, m.abs_lat])
    y_all = m.elo_mean.to_numpy()
    lp = m.log_pop.to_numpy()

    def best(idx: np.ndarray) -> float:
        X0, y, x = base[idx], y_all[idx], lp[idx]
        sse = []
        for b in grid:
            X = np.column_stack([X0, np.maximum(x - b, 0)])
            _, res, *_ = np.linalg.lstsq(X, y, rcond=None)
            sse.append(res[0] if res.size else np.sum((y - X @ np.linalg.lstsq(X, y, rcond=None)[0]) ** 2))
        return float(grid[int(np.argmin(sse))])

    rng = np.random.default_rng(SEED)
    point = best(np.arange(len(m)))
    boots = [best(rng.integers(0, len(m), len(m))) for _ in range(n_boot)]
    lo, med, hi = np.percentile(boots, [5, 50, 95])
    return dict(point_pop=10**point, ci90_low_pop=10**lo, ci90_high_pop=10**hi, median_pop=10**med)


def random_forest(m: pd.DataFrame) -> dict:
    """Non-parametric check: CV R², permutation importance, partial dependence on population."""
    feats = ["log_pop", "log_area", "log_density", "log_gdp_pc", "abs_lat"]
    X, y = m[feats], m.elo_mean
    rf = RandomForestRegressor(n_estimators=600, min_samples_leaf=3, random_state=SEED)
    cv = cross_val_score(rf, X, y, cv=KFold(5, shuffle=True, random_state=SEED), scoring="r2")
    rf.fit(X, y)
    pi = permutation_importance(rf, X, y, n_repeats=30, random_state=SEED)
    pdp = partial_dependence(rf, X, ["log_pop"], grid_resolution=40)
    return dict(
        cv_r2_mean=float(cv.mean()),
        cv_r2_std=float(cv.std()),
        importance={f: float(v) for f, v in zip(feats, pi.importances_mean)},
        pdp=pd.DataFrame(
            {"population": 10 ** pdp["grid_values"][0], "elo": pdp["average"][0]}
        ),
    )


def overperformance(m: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Expected Elo from structure only (size, wealth, geography) -> residual = over/under-performance.

    Football history and confederation are deliberately *not* in this model:
    they are part of the "football culture" the residual is meant to capture.
    """
    f = "elo_mean ~ bs(log_pop, df=4) + log_gdp_pc + abs_lat"
    r = smf.ols(f, m).fit()
    out = m[["team", "country_key", "confederation", "population", "gdp_pc", "elo_mean",
             "world_cups", "continental_titles", "wc_matches"]].copy()
    out["elo_expected"] = r.fittedvalues
    out["overperformance"] = out.elo_mean - out.elo_expected
    out["in_ranking"] = out.population >= MIN_POP_RANKING
    ranked = out[out.in_ranking].sort_values("overperformance", ascending=False)
    out["rank"] = ranked.overperformance.rank(ascending=False, method="first").reindex(out.index)
    # within-confederation residual (robustness: removes regional pool effects)
    out["overperformance_within_conf"] = out.overperformance - out.groupby("confederation").overperformance.transform("mean")
    return out.sort_values("overperformance", ascending=False, ignore_index=True), r.rsquared


def size_effect_over_time(panel: pd.DataFrame) -> pd.DataFrame:
    """Per-year regression on standardised Elo (removes rating-spread drift)."""
    rows = []
    for year, d in panel.groupby("year"):
        d = d.assign(z=(d.elo - d.elo.mean()) / d.elo.std())
        r = smf.ols("z ~ log_pop + log_gdp_pc", d).fit(cov_type="HC3")
        ci = r.conf_int()
        for v in ("log_pop", "log_gdp_pc"):
            rows.append(dict(year=year, variable=v, coef=r.params[v], ci_low=ci.loc[v, 0],
                             ci_high=ci.loc[v, 1], n=int(r.nobs)))
    return pd.DataFrame(rows)


def catch_up(m: pd.DataFrame) -> dict:
    """Did small countries close the gap? Elo change 2000-08 -> 2018-26."""
    d = m.assign(change=m.elo_late - m.elo_early)
    r = smf.ols("change ~ log_pop + log_gdp_pc", d).fit(cov_type="HC3")
    means = d.groupby("regime").change.mean()
    return dict(
        coef_log_pop=r.params.log_pop, p_log_pop=r.pvalues.log_pop,
        mean_change_big=means["big"], mean_change_small=means["small"],
    )


def trophies(m: pd.DataFrame) -> dict:
    winners = pd.read_csv(DATA_PROCESSED / "tournament_winners.csv")
    winners = winners[winners.edition_year.between(START_YEAR, END_YEAR)]
    pop = m.set_index("team").population
    wc = winners[winners.tournament == "FIFA World Cup"].copy()
    wc["winner_pop"] = wc.winner.map(pop)
    wc["runner_up_pop"] = wc.runner_up.map(pop)
    cont = winners[~winners.tournament.isin(["FIFA World Cup", "Confederations Cup"])].copy()
    cont["winner_pop"] = cont.winner.map(pop)
    q = pd.qcut(m.population, 5, labels=["Q1 smallest", "Q2", "Q3", "Q4", "Q5 largest"])
    edges = pd.qcut(m.population, 5, retbins=True)[1]
    by_q = pd.DataFrame({
        "quintile": q.cat.categories,
        "pop_from": edges[:-1], "pop_to": edges[1:],
        "world_cups": m.groupby(q, observed=False).world_cups.sum().to_numpy(),
        "continental_titles": m.groupby(q, observed=False).continental_titles.sum().to_numpy(),
        "wc_matches": m.groupby(q, observed=False).wc_matches.sum().to_numpy(),
        "countries": m.groupby(q, observed=False).size().to_numpy(),
    })
    return dict(
        world_cup_finals=wc[["edition_year", "winner", "winner_pop", "runner_up", "runner_up_pop"]],
        smallest_wc_winner_pop=float(wc.winner_pop.min()),
        smallest_wc_finalist_pop=float(wc[["winner_pop", "runner_up_pop"]].min().min()),
        smallest_wc_finalist=str(wc.loc[wc.runner_up_pop.idxmin(), "runner_up"]),
        continental_titles=len(cont),
        continental_titles_under_10m=int((cont.winner_pop < BIG_COUNTRY).sum()),
        by_quintile=by_q,
    )


def men_vs_women(m: pd.DataFrame) -> pd.DataFrame:
    w = pd.read_csv(DATA_PROCESSED / "mart_country_women.csv")[["team", "elo_women_mean"]]
    d = m.merge(w, on="team")
    rows = []
    for col, label in (("elo_mean", "Men"), ("elo_women_mean", "Women")):
        z = (d[col] - d[col].mean()) / d[col].std()
        r = smf.ols("z ~ log_pop + log_gdp_pc + abs_lat", d.assign(z=z)).fit(cov_type="HC3")
        ci = r.conf_int()
        for v in ("log_pop", "log_gdp_pc"):
            rows.append(dict(game=label, variable=v, coef=r.params[v], ci_low=ci.loc[v, 0],
                             ci_high=ci.loc[v, 1], n=int(r.nobs), r2=r.rsquared))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------ runner
def run() -> dict:
    REPORTS.mkdir(exist_ok=True)
    tables = REPORTS / "tables"
    tables.mkdir(exist_ok=True)
    m, panel = load_country(), load_panel()

    log.info("correlations");  corr = correlations(m)
    log.info("ols ladder");    ladder = ols_ladder(m)
    log.info("regimes");       regimes = two_regimes(m)
    log.info("breakpoint");    bp = breakpoint_search(m)
    log.info("random forest"); rf = random_forest(m)
    log.info("overperformance"); over, over_r2 = overperformance(m)
    log.info("time");          time = size_effect_over_time(panel)
    catch = catch_up(m)
    troph = trophies(m)
    mw = men_vs_women(m)

    corr.to_csv(tables / "correlations.csv", index=False)
    ladder.to_csv(tables / "ols_ladder.csv", index=False)
    regimes.to_csv(tables / "two_regimes.csv", index=False)
    rf["pdp"].to_csv(tables / "rf_partial_dependence.csv", index=False)
    time.to_csv(tables / "size_effect_over_time.csv", index=False)
    troph["world_cup_finals"].to_csv(tables / "world_cup_finals.csv", index=False)
    troph["by_quintile"].to_csv(tables / "trophies_by_population_quintile.csv", index=False)
    mw.to_csv(tables / "men_vs_women.csv", index=False)
    over.to_csv(REPORTS / "overperformance.csv", index=False, float_format="%.4g")

    small = m[m.regime == "small"]
    big = m[m.regime == "big"]
    pol = over.set_index("team").loc["Poland"]
    t0 = time[(time.variable == "log_pop") & (time.year == START_YEAR)].coef.iloc[0]
    t1 = time[(time.variable == "log_pop") & (time.year == END_YEAR)].coef.iloc[0]
    results = dict(
        n_countries=len(m),
        n_team_years=int(pd.read_csv(DATA_PROCESSED / "fct_team_year.csv").shape[0]),
        window=[START_YEAR, END_YEAR],
        correlations=corr.round(3).to_dict("records"),
        ols_ladder=ladder.round(4).to_dict("records"),
        regimes=regimes.round(3).to_dict("records"),
        n_small=len(small), n_big=len(big),
        r_pop_elo_small=float(np.corrcoef(small.log_pop, small.elo_mean)[0, 1]),
        r_pop_elo_big=float(np.corrcoef(big.log_pop, big.elo_mean)[0, 1]),
        breakpoint=bp,
        random_forest=dict(cv_r2_mean=rf["cv_r2_mean"], cv_r2_std=rf["cv_r2_std"],
                           importance=rf["importance"]),
        overperformance_model_r2=over_r2,
        top10=over[over.in_ranking].head(10)[RANK_COLS].round(1).to_dict("records"),
        bottom5=over[over.in_ranking].tail(5)[RANK_COLS].round(1).to_dict("records"),
        poland=dict(elo_mean=pol.elo_mean, elo_expected=pol.elo_expected,
                    overperformance=pol.overperformance, rank=int(pol["rank"]),
                    ranked_of=int(over.in_ranking.sum())),
        size_coef_std_start=t0, size_coef_std_end=t1,
        catch_up=catch,
        trophies={k: v for k, v in troph.items() if not isinstance(v, pd.DataFrame)},
        world_cup_finals=troph["world_cup_finals"].to_dict("records"),
        men_vs_women=mw.round(3).to_dict("records"),
    )
    (REPORTS / "results.json").write_text(json.dumps(round_floats(results), indent=2, default=float))
    return dict(results=results, m=m, corr=corr, regimes=regimes, rf=rf, over=over,
                time=time, troph=troph, mw=mw)
