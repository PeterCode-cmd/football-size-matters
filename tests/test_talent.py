"""Talent layer: Transfermarkt extraction and SQL, on synthetic fixtures."""

import gzip
import zipfile

import duckdb
import pandas as pd
import pytest

from footsize import ingest, pipeline

PLAYERS = """player_id,country_of_citizenship
1,Poland
2,Poland
3,Türkiye
4,Atlantis
""" + "".join(f"{100 + i},Spain\n" for i in range(30))

GAMES = """game_id,season
10,2015
11,2015
12,2016
"""

APPEARANCES = """player_id,game_id,competition_id,minutes_played
1,10,GB1,90
1,11,GB1,3330
2,10,PL1,90
3,12,IT1,45
4,12,ES1,90
"""

VALUATIONS = ("player_id,date,market_value_in_eur\n"
              "1,2015-01-01,1000000\n"
              "1,2015-12-31,5000000\n"    # last valuation of the year wins
              "2,2015-06-01,2000000\n"
              + "".join(f"{100 + i},2015-06-01,{(i + 1) * 1000000}\n" for i in range(30)))


@pytest.fixture
def tm_dir(tmp_path):
    for name, body in [("players.csv", PLAYERS), ("games.csv", GAMES),
                       ("appearances.csv", APPEARANCES), ("player_valuations.csv", VALUATIONS)]:
        (tmp_path / name).write_text(body)
    return tmp_path


@pytest.fixture
def con(tm_dir):
    c = duckdb.connect()
    c.execute("CREATE TABLE citizenship_map AS SELECT * FROM (VALUES "
              "('Poland', 'Poland'), ('Türkiye', 'Turkey'), ('Spain', 'Spain')) t(citizenship, team)")
    c.execute("CREATE TABLE fct_team_year AS SELECT * FROM (VALUES ('Poland', 2015, 1800.0)) t(team, year, elo)")
    c.execute("CREATE TABLE mart_country AS SELECT * FROM (VALUES "
              "('Poland', 'POL', 'UEFA', 38e6, 14000.0), ('Spain', 'ESP', 'UEFA', 46e6, 29000.0), "
              "('Turkey', 'TUR', 'UEFA', 76e6, 10000.0)) "
              "t(team, country_key, confederation, population, gdp_pc)")
    pipeline._run_sql(c, "04_talent.sql", tm=tm_dir.as_posix())
    return c


def test_only_big_five_minutes_count(con):
    s = con.table("fct_top5_season").df().set_index(["team", "season"])
    assert s.loc[("Poland", 2015), "top5_minutes"] == 3420          # PL1 (Ekstraklasa) minutes excluded
    assert s.loc[("Poland", 2015), "top5_fte"] == pytest.approx(1.0)  # 3420 min = one full season
    assert s.loc[("Poland", 2015), "top5_players"] == 1
    assert ("Turkey", 2016) in s.index                               # 'Türkiye' resolved via map
    assert "Atlantis" not in set(s.index.get_level_values(0))       # unmapped citizenship dropped


def test_best26_uses_last_valuation_and_top_26(con):
    v = con.table("fct_squad_value").df().set_index(["team", "year"])
    assert v.loc[("Poland", 2015), "best26_value_eur"] == 7_000_000  # 5M (last of year) + 2M
    spain = v.loc[("Spain", 2015)]
    assert spain.valued_players == 30
    assert spain.best26_value_eur == sum(range(5, 31)) * 1_000_000   # the 26 most valuable of 30


def test_talent_mart_has_every_country(con):
    m = con.table("mart_talent").df().set_index("team")
    assert set(m.index) == {"Poland", "Spain", "Turkey"}
    assert m.loc["Spain", "top5_fte"] == 0                           # no Spanish minutes in fixture
    assert m.loc["Poland", "top5_fte_per_million"] == pytest.approx(1 / 38)


def test_download_extracts_nested_and_gzipped(tm_dir, tmp_path_factory, monkeypatch):
    bundle = tmp_path_factory.mktemp("zip") / "bundle.zip"
    with zipfile.ZipFile(bundle, "w") as zf:
        for name in ("players.csv", "games.csv", "appearances.csv"):
            zf.write(tm_dir / name, f"data/{name}")
        zf.writestr("data/player_valuations.csv.gz", gzip.compress((tm_dir / "player_valuations.csv").read_bytes()))
    target = tmp_path_factory.mktemp("raw")
    monkeypatch.setattr(ingest, "TRANSFERMARKT", target / "transfermarkt")
    monkeypatch.setattr(ingest, "MANIFEST", target / "MANIFEST.json")
    ingest.download_transfermarkt(force=True, url=bundle.as_uri())
    got = pd.read_csv(target / "transfermarkt" / "player_valuations.csv")
    assert len(got) == 33
    assert not (target / "transfermarkt" / "bundle.zip.part").exists()
    assert "transfermarkt" in (target / "MANIFEST.json").read_text()
