-- Staging layer: typed, cleaned, historical names folded into successors.
-- {raw} is substituted by the pipeline with the absolute path to data/raw.

CREATE OR REPLACE TABLE stg_former_names AS
SELECT current, former, start_date::DATE AS start_date, end_date::DATE AS end_date
FROM read_csv('{raw}/former_names.csv', header = true);

CREATE OR REPLACE MACRO canonical_team(team, d) AS (
    COALESCE(
        (SELECT f.current FROM stg_former_names f
          WHERE f.former = team AND d BETWEEN f.start_date AND f.end_date LIMIT 1),
        team)
);

CREATE OR REPLACE TABLE stg_matches AS
WITH raw AS (
    SELECT * FROM read_csv('{raw}/{results_file}', header = true, nullstr = 'NA',
        columns = {
            'date': 'DATE', 'home_team': 'VARCHAR', 'away_team': 'VARCHAR',
            'home_score': 'INTEGER', 'away_score': 'INTEGER', 'tournament': 'VARCHAR',
            'city': 'VARCHAR', 'country': 'VARCHAR', 'neutral': 'BOOLEAN'})
)
SELECT
    row_number() OVER (ORDER BY date, home_team, away_team) AS match_id,
    date                              AS match_date,
    year(date)                        AS match_year,
    canonical_team(home_team, date)   AS home_team,
    canonical_team(away_team, date)   AS away_team,
    home_score,
    away_score,
    tournament,
    country                           AS host_country,
    neutral
FROM raw
WHERE home_score IS NOT NULL AND away_score IS NOT NULL;   -- drop fixtures not yet played

CREATE OR REPLACE TABLE stg_shootouts AS
SELECT
    date::DATE                         AS match_date,
    canonical_team(home_team, date::DATE) AS home_team,
    canonical_team(away_team, date::DATE) AS away_team,
    canonical_team(winner, date::DATE)    AS winner
FROM read_csv('{raw}/shootouts.csv', header = true, nullstr = 'NA');
