"""Checks against the real, built warehouse (run `python -m footsize all` first)."""

import duckdb
import pandas as pd
import pytest

from footsize.config import DATA_RAW, WAREHOUSE

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def con():
    if not WAREHOUSE.exists():
        pytest.skip("warehouse not built")
    c = duckdb.connect(str(WAREHOUSE), read_only=True)
    yield c
    c.close()


def test_world_cup_winners_match_independent_source(con):
    """Winners derived from match results must agree with the Fjelstul World Cup database."""
    ours = con.sql("SELECT edition_year, winner FROM tournament_winners "
                   "WHERE tournament = 'FIFA World Cup' AND edition_year BETWEEN 1930 AND 2022").df()
    ref = pd.read_csv(DATA_RAW / "wc_tournament_standings.csv").query("position == 1")
    ref = ref.assign(edition_year=ref.tournament_name.str[:4].astype(int))
    ref = ref[ref.edition_year.isin(ours.edition_year)]
    rename = {"West Germany": "Germany"}
    merged = ours.merge(ref, on="edition_year")
    assert len(merged) >= 15
    assert (merged.winner == merged.team_name.replace(rename)).all()


@pytest.mark.parametrize("year,winner", [(2004, "Greece"), (2016, "Portugal"), (2021, "Italy"), (2024, "Spain")])
def test_euro_winners(con, year, winner):
    got = con.sql(f"SELECT winner FROM tournament_winners WHERE tournament='UEFA Euro' "
                  f"AND edition_year={year}").fetchall()
    assert got == [(winner,)]


def test_mart_is_complete_and_unique(con):
    m = con.table("mart_country").df()
    assert m.team.is_unique and m.country_key.is_unique
    assert len(m) >= 205
    assert m.population.notna().all()
    assert m.elo_mean.notna().all()
    assert m.confederation.notna().all()
    assert m.gdp.notna().mean() > 0.97


def test_confederation_counts_are_plausible(con):
    c = dict(con.sql("SELECT confederation, count(*) FROM dim_confederation GROUP BY 1").fetchall())
    assert c["CONMEBOL"] == 10
    assert 50 <= c["UEFA"] <= 56
    assert 50 <= c["CAF"] <= 56


def test_elo_top_is_sane(con):
    top = con.sql("SELECT team FROM fct_team_year WHERE year = (SELECT max(year) FROM fct_team_year) "
                  "ORDER BY elo DESC LIMIT 12").df().team.tolist()
    assert {"Spain", "Argentina", "France"} <= set(top)


def test_talent_layer_is_plausible(con):
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    if "mart_talent" not in tables:
        pytest.skip("talent layer not built")
    t = con.table("mart_talent").df().set_index("team")
    top = t.top5_fte.sort_values(ascending=False).head(5).index
    assert set(top) == {"Spain", "France", "Italy", "Germany", "England"}   # host nations lead raw counts
    assert t.loc["Poland", "top5_players"] > 10
    assert t.best26_value_eur.loc[["Brazil", "France", "England"]].min() > 5e8


def test_deepdive_results_are_sane():
    from footsize.config import REPORTS
    path = REPORTS / "results_deepdive.json"
    if not path.exists():
        pytest.skip("deep-dive not run")
    import json
    r = json.loads(path.read_text())
    assert 0.8 < r["elo_calibration"]["slope"] < 1.1
    assert r["coaches"]["n_team_tournaments"] > 300
    directions = {(x["spec"], x["direction"]) for x in r["panel"]["cross_lagged"]}
    assert ("country FE", "talent → Elo") in directions
    assert r["diaspora"]["countries"]["Brazil"]["born_abroad"] < 0.05
