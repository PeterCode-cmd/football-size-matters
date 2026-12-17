"""Generate docs/index.html: a self-contained interactive explorer for GitHub Pages.

The page is built from templates/dashboard.html plus one JSON blob with every
country's profile and the data behind the headline findings. All numbers come
from the pipeline outputs (data/processed, reports), never typed by hand.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DATA_PROCESSED, DATA_RAW, DOCS, REPORTS

HERE = Path(__file__).parent
TABLES = REPORTS / "tables"
HOME_NATION_MAP = {"GB-ENG": "826", "UNK": "XK"}  # UK outline shown as England; Kosovo has no ISO number


def _r(x, nd=1):
    """Round for JSON; NaN -> None."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    return round(float(x), nd)


def _ccn3() -> dict[str, str]:
    raw = json.loads((DATA_RAW / "countries.json").read_text(encoding="utf-8"))
    return {c["cca3"]: c.get("ccn3") for c in raw if c.get("ccn3")}


def _read(path: Path) -> pd.DataFrame | None:
    return pd.read_csv(path) if path.exists() else None


def build_data(repo: str) -> dict:
    mart = pd.read_csv(DATA_PROCESSED / "mart_country.csv")
    over = pd.read_csv(REPORTS / "overperformance.csv").set_index("team")
    panel = pd.read_csv(DATA_PROCESSED / "fct_team_year.csv").sort_values("year")
    talent = _read(TABLES / "talent_by_country.csv")
    europe = _read(TABLES / "europe_talent_conversion.csv")
    coaches = _read(TABLES / "coaches_by_tournament.csv")
    diaspora = _read(TABLES / "diaspora.csv")
    res = json.loads((REPORTS / "results.json").read_text())
    p = REPORTS / "results_talent.json"
    res_t = json.loads(p.read_text()) if p.exists() else None
    p = REPORTS / "results_deepdive.json"
    res_d = json.loads(p.read_text()) if p.exists() else None
    ccn3 = _ccn3()

    talent = talent.set_index("team") if talent is not None else None
    europe = europe.set_index("team") if europe is not None else None
    diaspora = diaspora.set_index("team") if diaspora is not None else None
    hist = dict(tuple(panel.groupby("team")))
    tours = {t: g.sort_values("edition_year") for t, g in coaches.groupby("team")} if coaches is not None else {}

    countries = {}
    for _, m in mart.dropna(subset=["elo_mean"]).iterrows():
        t = m.team
        o = over.loc[t] if t in over.index else None
        h = hist.get(t)
        c = dict(
            key=m.country_key,
            map=HOME_NATION_MAP.get(m.country_key) or ccn3.get(m.country_key),
            conf=m.confederation,
            pop=_r(m.population, 0), gdp=_r(m.gdp_pc, 0),
            elo=_r(m.elo_mean), elo_late=_r(m.elo_late),
            exp=_r(o.elo_expected) if o is not None else None,
            over=_r(o.overperformance) if o is not None else None,
            rank=int(o["rank"]) if o is not None and pd.notna(o["rank"]) else None,
            wc=int(m.wc_matches or 0), wcs=int(m.world_cups or 0), cont=int(m.continental_titles or 0),
            hy=h.year.astype(int).tolist() if h is not None else [],
            he=[_r(v, 0) for v in h.elo] if h is not None else [],
        )
        if talent is not None and t in talent.index:
            tr = talent.loc[t]
            c.update(val=_r(tr.best26_value_eur, -5), top5=_r(tr.top5_players))
        if europe is not None and t in europe.index:
            er = europe.loc[t]
            c.update(val_exp=_r(er.value_expected, -5), conv=_r(er.conversion), conv_rank=int(er.conversion_rank),
                     plays_like=_r(er.plays_like_value_eur, -5), talent_rank=int(er.talent_rank),
                     elo12=_r(er.elo_2012_2026))
        if diaspora is not None and t in diaspora.index and pd.notna(diaspora.loc[t, "born_abroad_share"]):
            dr = diaspora.loc[t]
            c.update(abroad=_r(dr.born_abroad_share, 3), exported=_r(dr.exported_share, 3))
        if t in tours:
            c["tours"] = [dict(t=r.tournament, y=int(r.edition_year), coach=r.coach, g=int(r.games),
                               pts=_r(r.pts, 1), over=_r(r.over, 2)) for r in tours[t].itertuples()]
        countries[t] = c

    reg = pd.DataFrame(res["regimes"]).set_index(["regime", "variable"]).coef
    findings = dict(
        small_pop=_r(reg[("small", "log_pop")], 0), big_pop=_r(reg[("big", "log_pop")], 0),
        big_gdp=_r(reg[("big", "log_gdp_pc")], 0),
        n_countries=res["n_countries"], ranked_of=res["poland"]["ranked_of"],
        size_std=[_r(res["size_coef_std_start"], 2), _r(res["size_coef_std_end"], 2)],
        catch_up=[_r(res["catch_up"]["mean_change_big"], 0), _r(res["catch_up"]["mean_change_small"], 0)],
        wc_finals=res["world_cup_finals"],
        cont_titles=res["trophies"]["continental_titles"],
        cont_under_10m=res["trophies"]["continental_titles_under_10m"],
    )
    if res_t:
        findings.update(europe_r2=_r(res_t["europe"]["r2_conversion"], 2),
                        europe_n=res_t["europe"]["n"],
                        elo_per_10x=_r(res_t["europe"]["elo_per_10x_value"], 0),
                        mediated=_r(res_t["mediation"]["share_pop"], 2))
    if res_d:
        c = res_d["coaches"]
        findings.update(fired=[_r(x["mean"], 3) for x in c["change_rate_by_tercile"]],
                        new_coach=_r(c["new_coach_effect"], 3), new_coach_p=_r(c["new_coach_p"], 3),
                        split_half=_r(c["split_half_r"], 2),
                        pol_luck=res_d["poland_tournaments"],
                        fav_wins=_r(res_d["elo_calibration"]["favourite_wins_share"], 2))
    return dict(countries=countries, findings=findings, repo=repo)


def build(repo: str = "YOUR-USERNAME/football-size-matters") -> None:
    DOCS.mkdir(exist_ok=True)
    data = build_data(repo)
    world = (HERE / "assets" / "world-110m.json").read_text()
    html = (HERE / "templates" / "dashboard.html").read_text(encoding="utf-8")
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    html = html.replace("__REPO__", repo).replace("__DATA__", payload).replace("__WORLD__", world)
    (DOCS / "index.html").write_text(html, encoding="utf-8")
