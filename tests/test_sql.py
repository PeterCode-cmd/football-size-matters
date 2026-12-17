"""SQL layer tested on small synthetic fixtures (no network, no real data)."""

import duckdb
import pytest

from footsize import pipeline

RESULTS = """date,home_team,away_team,home_score,away_score,tournament,city,country,neutral
2001-06-01,Alpha,Beta,1,0,Test Cup,X,X,TRUE
2001-06-01,Gamma,Delta,2,2,Test Cup,X,X,TRUE
2001-06-05,Alpha,Gamma,3,1,Test Cup,X,X,TRUE
2001-06-05,Beta,Delta,0,1,Test Cup,X,X,TRUE
2001-06-09,Gamma,Beta,1,0,Test Cup,X,X,TRUE
2001-06-09,Alpha,Delta,1,1,Test Cup,X,X,TRUE
2003-01-01,Old Name,Alpha,0,0,Friendly,X,X,FALSE
2026-12-31,Alpha,Beta,NA,NA,Friendly,X,X,FALSE
"""

# A knockout edition where the 3rd-place match is played on the same day as the final,
# straddling New Year, and the final is decided on penalties.
KNOCKOUT = """date,home_team,away_team,home_score,away_score,tournament,city,country,neutral
2023-12-20,Alpha,Beta,2,0,UEFA Euro,X,X,TRUE
2023-12-21,Gamma,Delta,1,0,UEFA Euro,X,X,TRUE
2024-01-05,Beta,Delta,1,1,UEFA Euro,X,X,TRUE
2024-01-05,Alpha,Gamma,0,0,UEFA Euro,X,X,TRUE
"""
SHOOTOUTS = """date,home_team,away_team,winner,first_shooter
2024-01-05,Alpha,Gamma,Gamma,
2024-01-05,Beta,Delta,Delta,
"""
FORMER = """current,former,start_date,end_date
New Name,Old Name,1990-01-01,2005-12-31
"""


@pytest.fixture
def raw_dir(tmp_path, monkeypatch):
    (tmp_path / "former_names.csv").write_text(FORMER)
    (tmp_path / "shootouts.csv").write_text(SHOOTOUTS)
    (tmp_path / "results.csv").write_text(RESULTS)
    (tmp_path / "knockout.csv").write_text(KNOCKOUT)
    monkeypatch.setattr(pipeline, "DATA_RAW", tmp_path)
    return tmp_path


def test_staging_drops_unplayed_and_renames(raw_dir):
    con = duckdb.connect()
    pipeline._run_sql(con, "01_staging.sql", results_file="results.csv")
    df = con.table("stg_matches").df()
    assert len(df) == 7                                    # fixture without score dropped
    assert "Old Name" not in set(df.home_team)
    assert "New Name" in set(df.home_team)
    assert df.match_id.is_unique


def test_final_found_when_third_place_same_day_and_penalties(raw_dir):
    con = duckdb.connect()
    pipeline._run_sql(con, "01_staging.sql", results_file="knockout.csv")
    pipeline._run_sql(con, "02_tournaments.sql")
    w = con.table("tournament_winners").df()
    assert len(w) == 1
    row = w.iloc[0]
    assert row.edition_year == 2024                        # one edition across New Year
    assert row.winner == "Gamma" and row.runner_up == "Alpha"


def test_round_robin_finish_is_not_guessed(raw_dir):
    con = duckdb.connect()
    (raw_dir / "rr.csv").write_text(RESULTS.replace("Test Cup", "Copa América"))
    pipeline._run_sql(con, "01_staging.sql", results_file="rr.csv")
    pipeline._run_sql(con, "02_tournaments.sql")
    # last day has two matches and no pair of previous-match winners -> excluded
    assert con.table("tournament_winners").df().empty
