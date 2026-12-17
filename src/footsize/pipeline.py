"""Build the DuckDB warehouse: raw -> staging (SQL) -> Elo (Python) -> marts (SQL)."""

from __future__ import annotations

import logging

import duckdb
import pandas as pd

from . import elo, entities
from .config import DATA_PROCESSED, DATA_RAW, END_YEAR, SQL_DIR, START_YEAR, WAREHOUSE

log = logging.getLogger(__name__)


def _run_sql(con: duckdb.DuckDBPyConnection, filename: str, **params) -> None:
    sql = (SQL_DIR / filename).read_text()
    params = {"raw": DATA_RAW.as_posix(), "start": START_YEAR, "end": END_YEAR, **params}
    for k, v in params.items():
        sql = sql.replace("{" + k + "}", str(v))
    con.execute(sql).fetchall()


def _women_year_end(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    _run_sql(con, "01_staging.sql", results_file="women_results.csv")
    con.execute("CREATE OR REPLACE TABLE stg_matches_women AS SELECT * FROM stg_matches").fetchall()
    women = con.table("stg_matches_women").df().rename(columns={"match_date": "date"})
    return elo.year_end_ratings(elo.compute_elo(women), START_YEAR, END_YEAR)


def build(path=WAREHOUSE) -> duckdb.DuckDBPyConnection:
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = duckdb.connect(str(path))

    log.info("staging: women's matches + Elo")
    elo_women = _women_year_end(con)
    con.register("elo_women_df", elo_women)
    con.execute("CREATE OR REPLACE TABLE elo_year_women AS SELECT * FROM elo_women_df").fetchall()

    log.info("staging: men's matches")
    _run_sql(con, "01_staging.sql", results_file="results.csv")

    log.info("elo: replaying %s matches", con.execute("SELECT count(*) FROM stg_matches").fetchall()[0][0])
    matches = con.table("stg_matches").df().rename(columns={"match_date": "date"})
    elo_matches = elo.compute_elo(matches)
    elo_year = elo.year_end_ratings(elo_matches, START_YEAR, END_YEAR)

    teams = con.execute(
        "SELECT DISTINCT home_team FROM stg_matches WHERE tournament = 'FIFA World Cup qualification' "
        f"AND match_year BETWEEN {START_YEAR} AND {END_YEAR} UNION "
        "SELECT DISTINCT away_team FROM stg_matches WHERE tournament = 'FIFA World Cup qualification' "
        f"AND match_year BETWEEN {START_YEAR} AND {END_YEAR}"
    ).df().iloc[:, 0]

    frames = {
        "elo_matches": elo_matches[
            ["match_id", "elo_home_pre", "elo_away_pre", "elo_home_post", "elo_away_post", "elo_home_exp"]
        ],
        "elo_year": elo_year,
        "team_map": entities.team_map(teams),
        "dim_country": entities.load_countries(),
        "pop_gdp": entities.population_gdp_panel(),
    }
    for name, df in frames.items():
        con.register(f"{name}_df", df)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM {name}_df").fetchall()
        con.unregister(f"{name}_df")

    log.info("marts")
    _run_sql(con, "02_tournaments.sql")
    _run_sql(con, "03_marts.sql")

    # Women's Elo joined to the country mart for the men-vs-women comparison.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE mart_country_women AS
        SELECT m.team, m.country_key, avg(w.rating) AS elo_women_mean
        FROM mart_country m JOIN elo_year_women w ON w.team = m.team
        WHERE w.year BETWEEN {START_YEAR} AND {END_YEAR}
        GROUP BY ALL
        """
    ).fetchall()
    return con


def export(con: duckdb.DuckDBPyConnection) -> None:
    """Small, reviewable CSV extracts that are committed to the repo."""
    # explicit ORDER BY: DuckDB scans in parallel, and downstream bootstraps /
    # random forests are only reproducible if row order is fixed
    order = {"mart_country": "team", "fct_team_year": "team, year",
             "tournament_winners": "tournament, edition_year", "mart_country_women": "team"}
    for table, key in order.items():
        df = con.sql(f"SELECT * FROM {table} ORDER BY {key}").df()
        df.to_csv(DATA_PROCESSED / f"{table}.csv", index=False, float_format="%.6g")
        log.info("exported %s (%d rows)", table, len(df))
