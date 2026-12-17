-- Talent layer (Transfermarkt, seasons 2012/13-2025/26).
-- Expects: citizenship_map(citizenship, team) written by the pipeline.
-- {tm} is the folder with the Transfermarkt CSVs.

-- 1. Minutes and players in Europe's big five leagues, per team and season.
CREATE OR REPLACE TABLE fct_top5_season AS
WITH apps AS (
    SELECT a.player_id, a.minutes_played, g.season
    FROM read_csv('{tm}/appearances.csv', header = true) a
    JOIN read_csv('{tm}/games.csv', header = true) g USING (game_id)
    WHERE a.competition_id IN ('GB1', 'ES1', 'IT1', 'L1', 'FR1')     -- PL, LaLiga, Serie A, Bundesliga, Ligue 1
),
players AS (
    SELECT player_id, country_of_citizenship AS citizenship
    FROM read_csv('{tm}/players.csv', header = true)
)
SELECT cm.team, a.season,
       count(DISTINCT a.player_id)       AS top5_players,
       sum(a.minutes_played)             AS top5_minutes,
       sum(a.minutes_played) / (38 * 90) AS top5_fte          -- full-season-equivalent players
FROM apps a
JOIN players p USING (player_id)
JOIN citizenship_map cm ON cm.citizenship = p.citizenship
WHERE a.season BETWEEN 2012 AND 2025
GROUP BY ALL;

-- 2. Market value of each country's best 26 players (a "best possible squad"),
--    using every player's last valuation in each calendar year.
CREATE OR REPLACE TABLE fct_squad_value AS
WITH vals AS (
    SELECT player_id, year(date) AS year,
           arg_max(market_value_in_eur, date) AS value_eur
    FROM read_csv('{tm}/player_valuations.csv', header = true)
    WHERE year(date) BETWEEN 2012 AND 2025
    GROUP BY ALL
),
ranked AS (
    SELECT cm.team, v.year, v.value_eur,
           row_number() OVER (PARTITION BY cm.team, v.year ORDER BY v.value_eur DESC, v.player_id) AS rk
    FROM vals v
    JOIN read_csv('{tm}/players.csv', header = true) p USING (player_id)
    JOIN citizenship_map cm ON cm.citizenship = p.country_of_citizenship
)
SELECT team, year,
       sum(value_eur) FILTER (WHERE rk <= 26) AS best26_value_eur,
       sum(value_eur)                         AS total_value_eur,
       count(*)                               AS valued_players
FROM ranked
GROUP BY ALL;

-- 3. Team-level talent mart, joined to Elo over the same years (2012-2026).
CREATE OR REPLACE TABLE mart_talent AS
WITH t5 AS (
    SELECT team, avg(top5_players) AS top5_players, avg(top5_fte) AS top5_fte
    FROM fct_top5_season GROUP BY team
),
sv AS (
    SELECT team, avg(best26_value_eur) AS best26_value_eur, avg(total_value_eur) AS total_value_eur
    FROM fct_squad_value GROUP BY team
),
elo AS (
    SELECT team, avg(elo) AS elo_2012_2026 FROM fct_team_year WHERE year BETWEEN 2012 AND 2026 GROUP BY team
)
SELECT m.team, m.country_key, m.confederation, m.population, m.gdp_pc,
       COALESCE(t5.top5_players, 0) AS top5_players,
       COALESCE(t5.top5_fte, 0)     AS top5_fte,
       COALESCE(t5.top5_fte, 0) / (m.population / 1e6) AS top5_fte_per_million,
       COALESCE(sv.best26_value_eur, 0) AS best26_value_eur,
       COALESCE(sv.total_value_eur, 0)  AS total_value_eur,
       e.elo_2012_2026
FROM mart_country m
LEFT JOIN t5 USING (team)
LEFT JOIN sv USING (team)
LEFT JOIN elo e USING (team);
