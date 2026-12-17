"""Talent layer analysis (Transfermarkt): does size work *through* producing players?

Talent is measured as the market value of a country's 26 most valuable players
("best possible squad"), averaged over 2012-2025. It is league-independent,
unlike counts of players in the big-five leagues, which favour the five host
countries.
"""

from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from .analysis import BIG_COUNTRY, SEED
from .config import DATA_PROCESSED, REPORTS, round_floats

log = logging.getLogger(__name__)
VALUE_FLOOR = 1e5  # € - countries with (almost) no valued players


def available() -> bool:
    return (DATA_PROCESSED / "mart_talent.csv").exists()


def load() -> pd.DataFrame:
    t = pd.read_csv(DATA_PROCESSED / "mart_talent.csv")
    t = t.dropna(subset=["population", "gdp_pc", "elo_2012_2026"]).sort_values("team").reset_index(drop=True)
    t["log_pop"] = np.log10(t.population)
    t["log_gdp_pc"] = np.log10(t.gdp_pc)
    t["log_value"] = np.log10(t.best26_value_eur.clip(lower=VALUE_FLOOR))
    t["regime"] = np.where(t.population >= BIG_COUNTRY, "big", "small")
    return t


def talent_regimes(t: pd.DataFrame) -> pd.DataFrame:
    """Elasticity of squad value w.r.t. population and wealth, below / above 10M."""
    rows = []
    for regime, d in t.groupby("regime"):
        r = smf.ols("log_value ~ log_pop + log_gdp_pc", d).fit(cov_type="HC3")
        ci = r.conf_int()
        for v in ("log_pop", "log_gdp_pc"):
            rows.append(dict(regime=regime, n=int(r.nobs), variable=v, elasticity=r.params[v],
                             ci_low=ci.loc[v, 0], ci_high=ci.loc[v, 1], p=r.pvalues[v]))
    return pd.DataFrame(rows)


def mediation(t: pd.DataFrame, n_boot: int = 1000) -> dict:
    """Share of the population / wealth effect on Elo that runs through squad value."""
    def shares(d: pd.DataFrame) -> tuple[float, float, float, float]:
        total = smf.ols("elo_2012_2026 ~ log_pop + log_gdp_pc", d).fit().params
        direct = smf.ols("elo_2012_2026 ~ log_pop + log_gdp_pc + log_value", d).fit().params
        return (1 - direct.log_pop / total.log_pop, 1 - direct.log_gdp_pc / total.log_gdp_pc,
                total.log_pop, direct.log_pop)

    point = shares(t)
    rng = np.random.default_rng(SEED)
    boots = np.array([shares(t.iloc[rng.integers(0, len(t), len(t))]) for _ in range(n_boot)])
    lo, hi = np.percentile(boots[:, :2], [2.5, 97.5], axis=0)
    r_value = smf.ols("elo_2012_2026 ~ log_value", t).fit()
    full = smf.ols("elo_2012_2026 ~ log_pop + log_gdp_pc + log_value", t).fit()
    base = smf.ols("elo_2012_2026 ~ log_pop + log_gdp_pc", t).fit()
    return dict(
        share_pop=point[0], share_pop_ci=[lo[0], hi[0]],
        share_gdp_pc=point[1], share_gdp_pc_ci=[lo[1], hi[1]],
        pop_effect_total=point[2], pop_effect_direct=point[3],
        r2_value_only=r_value.rsquared, r2_size_wealth=base.rsquared, r2_all=full.rsquared,
    )


def europe(t: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """European benchmark (UEFA, >= 1M people): talent production and conversion residuals."""
    u = t[(t.confederation == "UEFA") & (t.population >= 1e6)].copy()
    prod = smf.ols("log_value ~ bs(log_pop, df=3) + log_gdp_pc", u).fit()
    conv = smf.ols("elo_2012_2026 ~ log_value", u).fit()
    u["value_expected"] = 10 ** prod.fittedvalues
    u["talent_vs_expected"] = u.best26_value_eur / u.value_expected - 1          # e.g. -0.01 = 1% below
    u["elo_from_squad"] = conv.fittedvalues
    u["conversion"] = u.elo_2012_2026 - u.elo_from_squad                         # Elo above/below squad value
    a, b = conv.params.Intercept, conv.params.log_value
    u["plays_like_value_eur"] = 10 ** ((u.elo_2012_2026 - a) / b)              # squad value its results imply
    u["talent_rank"] = u.talent_vs_expected.rank(ascending=False).astype(int)
    u["conversion_rank"] = u.conversion.rank(ascending=False).astype(int)
    meta = dict(n=len(u), r2_production=prod.rsquared, r2_conversion=conv.rsquared,
                elo_per_10x_value=b)
    return u.sort_values("conversion", ascending=False, ignore_index=True), meta


def run() -> dict | None:
    if not available():
        log.warning("talent analysis skipped (no mart_talent.csv)")
        return None
    t = load()
    reg = talent_regimes(t)
    med = mediation(t)
    eu, eu_meta = europe(t)
    tables = REPORTS / "tables"
    reg.to_csv(tables / "talent_regimes.csv", index=False)
    eu.drop(columns=["log_pop", "log_gdp_pc", "log_value"]).to_csv(
        tables / "europe_talent_conversion.csv", index=False, float_format="%.4g")
    t.to_csv(tables / "talent_by_country.csv", index=False, float_format="%.4g")

    pol = eu.set_index("team").loc["Poland"]
    ukr = eu.set_index("team").loc["Ukraine"]
    res = dict(
        n=len(t),
        regimes=reg.round(3).to_dict("records"),
        mediation=med,
        europe=eu_meta,
        poland=dict(best26_value_eur=pol.best26_value_eur, value_expected=pol.value_expected,
                    talent_vs_expected=pol.talent_vs_expected, talent_rank=int(pol.talent_rank),
                    conversion=pol.conversion, conversion_rank=int(pol.conversion_rank),
                    plays_like_value_eur=pol.plays_like_value_eur, elo=pol.elo_2012_2026,
                    top5_players_per_season=pol.top5_players, ranked_of=eu_meta["n"]),
        ukraine=dict(best26_value_eur=ukr.best26_value_eur, conversion=ukr.conversion, elo=ukr.elo_2012_2026),
    )
    (REPORTS / "results_talent.json").write_text(json.dumps(round_floats(res), indent=2, default=float))
    return dict(results=res, t=t, regimes=reg, europe=eu)
