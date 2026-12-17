"""Deep-dive analyses on top of the talent layer.

1. Coaches        - does tournament under-performance get coaches fired, and do new coaches do better?
2. Selection      - do teams that field their most valuable XI beat their Elo? (needs game_lineups.csv)
3. Diaspora       - how much of each country's talent was born abroad, and how much talent it "exports"
4. Panel          - within-country changes and cross-lagged models: does talent drive Elo or vice versa?
5. Elo calibration and how unusual Poland's tournament record is

Tournament performance is always measured against Elo: points won (W=1, D=0.5)
minus the sum of pre-match Elo expected scores.
"""

from __future__ import annotations

import json
import logging

import duckdb
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

from . import entities, pipeline
from .config import DATA_PROCESSED, REPORTS, TRANSFERMARKT, WAREHOUSE, round_floats

log = logging.getLogger(__name__)

TOURNAMENTS = {"FIWC": "FIFA World Cup", "EURO": "UEFA Euro", "COPA": "Copa América",
               "AFAC": "AFC Asian Cup", "AFCN": "African Cup of Nations"}
TM_TEAM_NAMES = {"Turkiye": "Turkey", "Democratic Republic of the Congo": "DR Congo",
                 "Korea, South": "South Korea", "Bosnia-Herzegovina": "Bosnia and Herzegovina",
                 "Serbia and Montenegro": "Serbia"}
# Birth places recorded under a predecessor state count as home-born for its successors.
_USSR = ["Russia", "Ukraine", "Belarus", "Georgia", "Armenia", "Azerbaijan", "Kazakhstan", "Uzbekistan",
         "Kyrgyzstan", "Tajikistan", "Turkmenistan", "Estonia", "Latvia", "Lithuania", "Moldova"]
_YUG = ["Serbia", "Croatia", "Slovenia", "Bosnia and Herzegovina", "Montenegro", "North Macedonia", "Kosovo"]
HISTORIC_BIRTHPLACES = {
    "UdSSR": _USSR, "Jugoslawien (SFR)": _YUG, "Yugoslavia (Republic)": _YUG, "Serbia and Montenegro": _YUG,
    "CSSR": ["Czech Republic", "Slovakia"], "East Germany (GDR)": ["Germany"], "Zaire": ["DR Congo"],
    "People's republic of the Congo": ["Congo"], "Crimea": ["Ukraine", "Russia"],
    "Netherlands Antilles": ["Curaçao", "Aruba"], "Sint Maarten": ["Curaçao"], "Hongkong": ["Hong Kong"],
    "United Kingdom": ["England", "Scotland", "Wales", "Northern Ireland"],
    "Réunion": ["France"], "Guadeloupe": ["France"], "Martinique": ["France"], "French Guiana": ["France"],
    "Mayotte": ["France"], "St. Lucia": ["Saint Lucia"], "St. Vincent & Grenadinen": ["Saint Vincent and the Grenadines"],
}


def is_born_abroad(team: str | None, birth: str, birth_to_team: dict[str, str | None]) -> bool:
    """True if a player representing ``team`` was born outside it (predecessor states count as home)."""
    if birth in HISTORIC_BIRTHPLACES:
        return team not in HISTORIC_BIRTHPLACES[birth]
    return birth_to_team.get(birth) != team


def available() -> bool:
    return WAREHOUSE.exists() and (TRANSFERMARKT / "games.csv").exists()


def _tm(name: str) -> str:
    return (TRANSFERMARKT / name).as_posix()


def _resolver():
    tm = pd.read_csv(DATA_PROCESSED / "mart_country.csv")[["team", "country_key"]]
    idx = entities.build_name_index()
    key_to_team = dict(zip(tm.country_key, tm.team))
    return tm, (lambda name: TM_TEAM_NAMES.get(name) or key_to_team.get(entities.resolve_team(name, idx)))


def _cluster(d: pd.DataFrame) -> dict:
    return dict(cov_type="cluster", cov_kwds={"groups": pd.factorize(d.team)[0]})


# ---------------------------------------------------------------- tournament performance
def tournament_performance(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Points vs Elo expectation for each team at each major tournament since 2006."""
    m = con.sql("""
        SELECT s.match_id, s.match_date, s.tournament, s.home_team, s.away_team, s.home_score, s.away_score,
               e.elo_home_exp, t.edition_year
        FROM stg_matches s
        JOIN elo_matches e USING (match_id)
        JOIN tournament_editions t ON t.match_id = s.match_id AND t.tournament = s.tournament
        WHERE s.tournament IN ('FIFA World Cup', 'UEFA Euro', 'Copa América', 'AFC Asian Cup', 'African Cup of Nations')
          AND s.match_year >= 2006
    """).df()
    m["res"] = np.sign(m.home_score - m.away_score) * 0.5 + 0.5
    long = pd.concat([
        m.assign(team=m.home_team, score=m.res, exp=m.elo_home_exp),
        m.assign(team=m.away_team, score=1 - m.res, exp=1 - m.elo_home_exp),
    ])
    long["match_date"] = pd.to_datetime(long.match_date)
    p = long.groupby(["team", "tournament", "edition_year"]).agg(
        games=("score", "size"), pts=("score", "sum"), exp=("exp", "sum"), date=("match_date", "min")).reset_index()
    p["over"] = p.pts - p.exp
    p["over_pg"] = p.over / p.games
    # per-match residual variance, used for "how unusual is this record?" z-scores
    p.attrs["match_resid_var"] = float(np.var(long.score - long.exp))
    return p


# ------------------------------------------------------------------------------ coaches
def coaches(perf: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    _, resolve = _resolver()
    g = duckdb.sql(f"""
        SELECT competition_id, date, home_club_name AS name, home_club_manager_name AS coach
        FROM read_csv('{_tm("games.csv")}', header = true) WHERE competition_type = 'national_team_competition'
        UNION ALL
        SELECT competition_id, date, away_club_name, away_club_manager_name
        FROM read_csv('{_tm("games.csv")}', header = true) WHERE competition_type = 'national_team_competition'
    """).df().dropna(subset=["coach"])
    g["team"] = g.name.map(resolve)
    g["tournament"] = g.competition_id.map(TOURNAMENTS)
    g["date"] = pd.to_datetime(g.date)
    g["yr"] = g.date.dt.year
    co = (g.dropna(subset=["team"]).groupby(["team", "tournament", "yr"])
          .agg(coach=("coach", lambda s: s.mode().iat[0]), date=("date", "min")).reset_index())
    j = pd.merge_asof(perf.sort_values("date"), co.sort_values("date")[["team", "tournament", "date", "coach"]],
                      on="date", by=["team", "tournament"], tolerance=pd.Timedelta("60D"), direction="nearest")
    j = j.dropna(subset=["coach"]).sort_values(["team", "date"]).reset_index(drop=True)
    grp = j.groupby("team")
    j["prev_coach"] = grp.coach.shift()
    j["next_coach"] = grp.coach.shift(-1)
    j["prev_over_pg"] = grp.over_pg.shift()
    j["new_coach"] = ((j.coach != j.prev_coach) & j.prev_coach.notna()).astype(int)
    j["changed_after"] = ((j.coach != j.next_coach) & j.next_coach.notna()).astype(int)

    a = j[j.next_coach.notna()].copy()
    fired = smf.logit("changed_after ~ over_pg", a).fit(disp=0)
    a["tercile"] = pd.qcut(a.over_pg, 3, labels=["worst third", "middle", "best third"])
    by_tercile = a.groupby("tercile", observed=True).changed_after.agg(["mean", "count"]).reset_index()

    b = j.dropna(subset=["prev_over_pg"]).copy()
    new = smf.ols("over_pg ~ new_coach + prev_over_pg", b).fit(**_cluster(b))
    by_new = b.groupby("new_coach").over_pg.agg(["mean", "sem", "count"]).reset_index()
    autocorr = float(b[["over_pg", "prev_over_pg"]].corr().iloc[0, 1])

    # persistence of a team's tournament over-performance (split-half on alternating tournaments)
    j["half"] = j.groupby("team").cumcount() % 2
    halves = j.groupby(["team", "half"]).over_pg.mean().unstack().dropna()
    halves = halves[j.groupby("team").size().reindex(halves.index) >= 5]
    split_half_r = float(halves.corr().iloc[0, 1])

    per_team = j.groupby("team").agg(tournaments=("coach", "size"), coaches=("coach", "nunique"),
                                     over=("over", "sum"), games=("games", "sum")).reset_index()
    per_team["turnover"] = (per_team.coaches - 1) / (per_team.tournaments - 1)
    res = dict(
        n_team_tournaments=len(j),
        fired_logit_coef=fired.params.over_pg, fired_logit_p=fired.pvalues.over_pg,
        change_rate_by_tercile=by_tercile.round(3).to_dict("records"),
        new_coach_effect=new.params.new_coach, new_coach_p=new.pvalues.new_coach,
        new_coach_ci=new.conf_int().loc["new_coach"].tolist(),
        prev_over_effect=new.params.prev_over_pg, prev_over_p=new.pvalues.prev_over_pg,
        over_autocorr=autocorr, split_half_r=split_half_r, split_half_n=len(halves),
        by_new_coach=by_new.round(4).to_dict("records"),
    )
    j.attrs["per_team"] = per_team
    return j, res


# ---------------------------------------------------------------------------- selection
def selection(perf: pd.DataFrame) -> tuple[pd.DataFrame, dict] | tuple[None, None]:
    if not (TRANSFERMARKT / "game_lineups.csv").exists():
        log.warning("selection analysis skipped: game_lineups.csv not found")
        return None, None
    tm, resolve = _resolver()
    con = duckdb.connect()
    con.register("cm_df", pipeline.citizenship_map(tm))
    names = duckdb.sql(f"""SELECT DISTINCT unnest([home_club_name, away_club_name]) AS nat_name
        FROM read_csv('{_tm("games.csv")}', header = true)
        WHERE competition_type = 'national_team_competition'""").df()
    names["team"] = names.nat_name.map(resolve)
    con.register("nm_df", names.dropna())
    d = con.sql(f"""
        WITH g AS (
            SELECT game_id, competition_id, date, home_club_id, home_club_name, away_club_name
            FROM read_csv('{_tm("games.csv")}', header = true) WHERE competition_type = 'national_team_competition'),
        lineups AS (
            SELECT l.game_id, l.player_id, l.type, g.competition_id, g.date,
                   CASE WHEN l.club_id = g.home_club_id THEN g.home_club_name ELSE g.away_club_name END AS nat_name
            FROM read_csv('{_tm("game_lineups.csv")}', header = true) l JOIN g USING (game_id)),
        editions AS (SELECT competition_id, min(date) AS start_date FROM lineups GROUP BY 1),
        players AS (SELECT player_id, country_of_citizenship AS cit, position
                    FROM read_csv('{_tm("players.csv")}', header = true)),
        vals AS (SELECT player_id, date::DATE AS d, market_value_in_eur AS v
                 FROM read_csv('{_tm("player_valuations.csv")}', header = true)),
        starters AS (SELECT DISTINCT l.competition_id, nm.team, l.player_id
                     FROM lineups l JOIN nm_df nm USING (nat_name) WHERE l.type = 'starting_lineup'),
        eligible AS (                        -- citizens, plus dual nationals who actually started
            SELECT e.competition_id, cm.team, p.player_id
            FROM editions e CROSS JOIN players p JOIN cm_df cm ON cm.citizenship = p.cit
            UNION SELECT competition_id, team, player_id FROM starters),
        pool AS (                            -- value at kick-off; only players valued in the past year
            SELECT el.competition_id, el.team, el.player_id, p.position, arg_max(v.v, v.d) AS value
            FROM eligible el JOIN editions e USING (competition_id) JOIN players p USING (player_id)
            JOIN vals v ON v.player_id = el.player_id AND v.d <= e.start_date AND v.d > e.start_date - INTERVAL 365 DAY
            GROUP BY ALL),
        best AS (
            SELECT competition_id, team,
                   sum(value) FILTER (WHERE (position = 'Goalkeeper' AND rk = 1)
                                       OR (position <> 'Goalkeeper' AND rk <= 10)) AS best_xi
            FROM (SELECT *, row_number() OVER (PARTITION BY competition_id, team, position = 'Goalkeeper'
                                               ORDER BY value DESC, player_id) AS rk FROM pool)
            GROUP BY ALL),
        used AS (
            SELECT competition_id, team, avg(xi) AS used_xi, count(*) AS games FROM (
                SELECT l.competition_id, l.game_id, nm.team, sum(coalesce(pl.value, 0)) AS xi
                FROM lineups l JOIN nm_df nm USING (nat_name)
                LEFT JOIN pool pl ON pl.player_id = l.player_id AND pl.competition_id = l.competition_id
                                 AND pl.team = nm.team
                WHERE l.type = 'starting_lineup' GROUP BY ALL)
            GROUP BY ALL)
        SELECT u.*, b.best_xi, u.used_xi / b.best_xi AS ratio, e.start_date
        FROM used u JOIN best b USING (competition_id, team) JOIN editions e USING (competition_id)
        WHERE b.best_xi > 0
        ORDER BY competition_id, team
    """).df()
    d["tournament"] = d.competition_id.map(TOURNAMENTS)
    d["edition_year"] = pd.to_datetime(d.start_date).dt.year
    d.loc[d.competition_id == "AFCN", "edition_year"] += 1          # Dec-Jan edition: final in the next year
    d = d.merge(perf[["team", "tournament", "edition_year", "over_pg"]], on=["team", "tournament", "edition_year"])
    r = smf.ols("over_pg ~ ratio + C(competition_id)", d).fit(cov_type="HC3")
    res = dict(n=len(d), tournaments=sorted(d.competition_id.unique().tolist()),
               median_ratio=float(d.ratio.median()), iqr=[float(d.ratio.quantile(.25)), float(d.ratio.quantile(.75))],
               effect=r.params.ratio, p=r.pvalues.ratio, ci=r.conf_int().loc["ratio"].tolist())
    return d, res


# ----------------------------------------------------------------------------- diaspora
def diaspora() -> tuple[pd.DataFrame, dict]:
    tm, resolve = _resolver()
    cmap = dict(pipeline.citizenship_map(tm).values)
    pl = duckdb.sql(f"""SELECT player_id, country_of_citizenship AS cit, country_of_birth AS birth
                        FROM read_csv('{_tm("players.csv")}', header = true)
                        WHERE country_of_birth IS NOT NULL""").df()
    pl["team"] = pl.cit.map(cmap)
    births = {b: resolve(b) for b in pl.birth.unique()}
    pl["birth_team"] = [None if b in HISTORIC_BIRTHPLACES else births.get(b) for b in pl.birth]

    pl["abroad"] = [is_born_abroad(t, b, births) for t, b in zip(pl.team, pl.birth)]
    con = duckdb.connect()
    con.register("pl", pl)
    vals = f"""SELECT player_id, year(date) AS y, arg_max(market_value_in_eur, date) AS v
               FROM read_csv('{_tm("player_valuations.csv")}', header = true)
               WHERE year(date) BETWEEN 2012 AND 2025 GROUP BY ALL"""
    imported = con.sql(f"""
        WITH r AS (SELECT pl.team, v.y, v.v, pl.abroad,
                          row_number() OVER (PARTITION BY pl.team, v.y ORDER BY v.v DESC, player_id) AS rk
                   FROM ({vals}) v JOIN pl USING (player_id) WHERE pl.team IS NOT NULL)
        SELECT team, avg(share) AS born_abroad_share FROM (
            SELECT team, y, coalesce(sum(v) FILTER (WHERE rk <= 26 AND abroad), 0) / sum(v) FILTER (WHERE rk <= 26) AS share
            FROM r GROUP BY ALL) GROUP BY team ORDER BY team""").df()
    exported = con.sql(f"""
        WITH x AS (SELECT pl.birth_team, pl.team, v.y, v.v,
                          row_number() OVER (PARTITION BY pl.birth_team, v.y ORDER BY v.v DESC, player_id) AS rk
                   FROM ({vals}) v JOIN pl USING (player_id) WHERE pl.birth_team IS NOT NULL)
        SELECT birth_team AS team,
               avg(coalesce(lost, 0) / best) AS exported_share FROM (
            SELECT birth_team, y, sum(v) FILTER (WHERE rk <= 26) AS best,
                   sum(v) FILTER (WHERE rk <= 26 AND coalesce(team, '?') <> birth_team) AS lost
            FROM x GROUP BY ALL) GROUP BY 1 ORDER BY 1""").df()
    talent = pd.read_csv(REPORTS / "tables" / "talent_by_country.csv")[
        ["team", "population", "log_pop", "log_gdp_pc", "log_value", "best26_value_eur", "confederation"]]
    d = talent.merge(imported, on="team", how="left").merge(exported, on="team", how="left")
    d = d[d.best26_value_eur >= 5e6]                    # tiny pools give 0%/100% artefacts
    size = smf.ols("born_abroad_share ~ log_pop + log_gdp_pc", d.dropna(subset=["born_abroad_share"])).fit(cov_type="HC3")
    comp = smf.ols("log_value ~ log_pop + log_gdp_pc + born_abroad_share",
                   d.dropna(subset=["born_abroad_share"])).fit(cov_type="HC3")
    res = dict(n=len(d),
               size_coef=size.params.log_pop, size_p=size.pvalues.log_pop,
               wealth_coef=size.params.log_gdp_pc, wealth_p=size.pvalues.log_gdp_pc,
               talent_coef=comp.params.born_abroad_share, talent_p=comp.pvalues.born_abroad_share,
               countries={t: dict(born_abroad=float(r.born_abroad_share), exported=float(r.exported_share))
                          for t, r in d.set_index("team").iterrows()
                          if t in ("Poland", "Morocco", "Algeria", "Scotland", "Republic of Ireland", "Wales",
                                   "Croatia", "Switzerland", "France", "Germany", "Brazil", "Ukraine", "Serbia",
                                   "Portugal", "England", "Spain")})
    return d, res


# -------------------------------------------------------------------------------- panel
def panel(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, dict]:
    p = con.sql("""SELECT f.team, f.year, f.elo, f.gdp_pc, s.best26_value_eur AS value
                   FROM fct_team_year f JOIN fct_squad_value s ON s.team = f.team AND s.year = f.year
                   WHERE f.year BETWEEN 2012 AND 2025""").df()
    p = p[p.value >= 1e6].dropna().sort_values(["team", "year"]).reset_index(drop=True)
    p["log_value"] = np.log10(p.value)
    p["log_gdp_pc"] = np.log10(p.gdp_pc)
    g = p.groupby("team")
    for c in ("elo", "log_value"):
        p[c + "_lag"] = g[c].shift()
    p = p.dropna().reset_index(drop=True)
    for c in ("elo", "log_value"):                     # common scale for the two directions
        sd = p[c].std()
        p[c + "_z"], p[c + "_lag_z"] = p[c] / sd, p[c + "_lag"] / sd

    fe = smf.ols("elo ~ log_value + log_gdp_pc + C(team) + C(year)", p).fit(**_cluster(p))
    rows = []
    for spec, extra in (("pooled", ""), ("country FE", " + C(team)")):
        a = smf.ols(f"elo_z ~ elo_lag_z + log_value_lag_z + C(year){extra}", p).fit(**_cluster(p))
        b = smf.ols(f"log_value_z ~ log_value_lag_z + elo_lag_z + C(year){extra}", p).fit(**_cluster(p))
        for direction, m, v in (("talent → Elo", a, "log_value_lag_z"), ("Elo → talent", b, "elo_lag_z")):
            ci = m.conf_int().loc[v]
            rows.append(dict(spec=spec, direction=direction, coef=m.params[v], ci_low=ci[0], ci_high=ci[1],
                             p=m.pvalues[v]))
    cross = pd.DataFrame(rows)

    early = p[p.year <= 2014].groupby("team")[["elo", "log_value", "log_gdp_pc"]].mean()
    late = p[p.year >= 2023].groupby("team")[["elo", "log_value", "log_gdp_pc"]].mean()
    diff = (late - early).dropna()
    ld = smf.ols("elo ~ log_value + log_gdp_pc", diff).fit(cov_type="HC3")
    res = dict(n_obs=len(p), n_teams=int(p.team.nunique()),
               fe_value=fe.params.log_value, fe_value_p=fe.pvalues.log_value,
               fe_gdp=fe.params.log_gdp_pc, fe_gdp_p=fe.pvalues.log_gdp_pc,
               cross_lagged=cross.round(4).to_dict("records"),
               long_diff_value=ld.params.log_value, long_diff_value_p=ld.pvalues.log_value,
               long_diff_gdp=ld.params.log_gdp_pc, long_diff_gdp_p=ld.pvalues.log_gdp_pc, long_diff_n=len(diff),
               poland_change=dict(elo=float(diff.loc["Poland", "elo"]),
                                  value_multiple=float(10 ** diff.loc["Poland", "log_value"]),
                                  gdp_pc_multiple=float(10 ** diff.loc["Poland", "log_gdp_pc"])))
    return cross, res


# ---------------------------------------------------------------------- Elo calibration
def elo_calibration(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, dict]:
    m = con.sql("""SELECT s.home_score, s.away_score, e.elo_home_exp
                   FROM stg_matches s JOIN elo_matches e USING (match_id)
                   WHERE s.match_year >= 2000 AND s.tournament <> 'Friendly'""").df()
    m["score"] = np.sign(m.home_score - m.away_score) * 0.5 + 0.5
    m["bin"] = pd.cut(m.elo_home_exp, np.linspace(0, 1, 11), include_lowest=True)
    cal = m.groupby("bin", observed=True).agg(expected=("elo_home_exp", "mean"), actual=("score", "mean"),
                                               n=("score", "size")).reset_index(drop=True)
    slope = smf.ols("score ~ elo_home_exp", m).fit()
    decisive = m[m.score != 0.5]
    acc = float(((decisive.elo_home_exp > 0.5) == (decisive.score == 1)).mean())
    return cal, dict(n=len(m), slope=slope.params.elo_home_exp, intercept=slope.params.Intercept,
                     favourite_wins_share=acc)


def poland_luck(perf: pd.DataFrame) -> dict:
    pol = perf[(perf.team == "Poland") & (perf.edition_year >= 2006)]
    var = perf.attrs["match_resid_var"]
    z = pol.over.sum() / np.sqrt(var * pol.games.sum())
    return dict(tournaments=len(pol), below=int((pol.over < 0).sum()), games=int(pol.games.sum()),
                points_vs_expected=float(pol.over.sum()), z=float(z), p_two_sided=float(2 * stats.norm.sf(abs(z))))


# -------------------------------------------------------------------------------- runner
def run() -> dict | None:
    if not available():
        log.warning("deep-dive skipped (needs warehouse + Transfermarkt games.csv)")
        return None
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    tables = REPORTS / "tables"
    perf = tournament_performance(con)
    log.info("coaches");   coach_df, coach_res = coaches(perf)
    log.info("selection"); sel_df, sel_res = selection(perf)
    log.info("diaspora");  dia_df, dia_res = diaspora()
    log.info("panel");     cross, panel_res = panel(con)
    cal, cal_res = elo_calibration(con)
    luck = poland_luck(perf)
    con.close()

    coach_df.drop(columns=["half"]).to_csv(tables / "coaches_by_tournament.csv", index=False, float_format="%.4g")
    coach_df.attrs["per_team"].to_csv(tables / "coach_turnover.csv", index=False, float_format="%.4g")
    if sel_df is not None:
        sel_df.to_csv(tables / "selection_efficiency.csv", index=False, float_format="%.4g")
    dia_df.to_csv(tables / "diaspora.csv", index=False, float_format="%.4g")
    cross.to_csv(tables / "panel_cross_lagged.csv", index=False)
    cal.to_csv(tables / "elo_calibration.csv", index=False)

    res = dict(coaches=coach_res, selection=sel_res, diaspora=dia_res, panel=panel_res,
               elo_calibration=cal_res, poland_tournaments=luck)
    (REPORTS / "results_deepdive.json").write_text(json.dumps(round_floats(res), indent=2, default=float))
    return dict(results=res, coaches=coach_df, selection=sel_df, diaspora=dia_df, cross=cross, calibration=cal)
