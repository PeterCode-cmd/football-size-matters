-- Mart layer. Expects these tables written by the Python pipeline:
--   elo_year(team, year, rating)          year-end Elo
--   team_map(team, country_key)           entity resolution
--   dim_country(country_key, ...)         geography
--   pop_gdp(country_key, year, population, gdp, gdp_imputed)
-- {start} / {end} are the analysis window.

-- 1. Team universe: every side that entered FIFA World Cup qualifying in the window.
CREATE OR REPLACE TABLE dim_team AS
SELECT DISTINCT team
FROM (
    SELECT home_team AS team FROM stg_matches
     WHERE tournament = 'FIFA World Cup qualification' AND match_year BETWEEN {start} AND {end}
    UNION ALL
    SELECT away_team FROM stg_matches
     WHERE tournament = 'FIFA World Cup qualification' AND match_year BETWEEN {start} AND {end}
);

-- 2. Match results from each team's point of view (long format).
CREATE OR REPLACE VIEW team_matches AS
SELECT m.match_id, m.match_date, m.match_year, m.tournament, m.home_team AS team, m.away_team AS opponent,
       m.home_score AS gf, m.away_score AS ga, NOT m.neutral AS at_home
FROM stg_matches m
UNION ALL
SELECT m.match_id, m.match_date, m.match_year, m.tournament, m.away_team, m.home_team,
       m.away_score, m.home_score, FALSE
FROM stg_matches m;

-- 3. Confederation: CONMEBOL and OFC are fixed lists; everyone else is the
--    confederation whose continental competitions the team entered most since 2010.
CREATE OR REPLACE TABLE dim_confederation AS
WITH hits AS (
    SELECT team,
        CASE
            WHEN tournament IN ('UEFA Euro', 'UEFA Euro qualification', 'UEFA Nations League') THEN 'UEFA'
            WHEN tournament IN ('African Cup of Nations', 'African Cup of Nations qualification') THEN 'CAF'
            WHEN tournament IN ('AFC Asian Cup', 'AFC Asian Cup qualification') THEN 'AFC'
            WHEN tournament IN ('Gold Cup', 'Gold Cup qualification', 'CONCACAF Nations League',
                                'CONCACAF Nations League qualification', 'CFU Caribbean Cup qualification') THEN 'CONCACAF'
        END AS conf
    FROM team_matches
    WHERE match_year >= 2010
),
ranked AS (
    SELECT team, conf, count(*) AS n,
           row_number() OVER (PARTITION BY team ORDER BY count(*) DESC) AS rk
    FROM hits WHERE conf IS NOT NULL GROUP BY team, conf
)
SELECT t.team,
    CASE
        WHEN t.team IN ('Argentina', 'Bolivia', 'Brazil', 'Chile', 'Colombia', 'Ecuador',
                        'Paraguay', 'Peru', 'Uruguay', 'Venezuela') THEN 'CONMEBOL'
        WHEN t.team IN ('New Zealand', 'Fiji', 'Papua New Guinea', 'Solomon Islands', 'Vanuatu',
                        'Tahiti', 'New Caledonia', 'Samoa', 'American Samoa', 'Tonga',
                        'Cook Islands') THEN 'OFC'
        ELSE r.conf
    END AS confederation
FROM dim_team t
LEFT JOIN ranked r ON r.team = t.team AND r.rk = 1;

-- 4. Team x year fact table (Elo + size), restricted to the team universe.
-- ASOF joins carry the latest available population / GDP year forward, so the
-- newest seasons (where World Bank data lags) still get socio-economic values.
CREATE OR REPLACE TABLE fct_team_year AS
WITH base AS (
    SELECT d.team, tm.country_key, c.confederation, y.year, y.rating AS elo
    FROM dim_team d
    JOIN team_map tm USING (team)
    LEFT JOIN dim_confederation c USING (team)
    JOIN elo_year y ON y.team = d.team AND y.year BETWEEN {start} AND {end}
),
pop AS (SELECT country_key, year, population FROM pop_gdp WHERE population IS NOT NULL),
gdp AS (SELECT country_key, year, gdp FROM pop_gdp WHERE gdp IS NOT NULL)
SELECT b.*, p.population, g.gdp, g.gdp / p.population AS gdp_pc
FROM base b
ASOF LEFT JOIN pop p ON p.country_key = b.country_key AND b.year >= p.year
ASOF LEFT JOIN gdp g ON g.country_key = b.country_key AND b.year >= g.year;

-- 5. Country mart: one row per team, everything the models need.
CREATE OR REPLACE TABLE mart_country AS
WITH perf AS (
    SELECT team,
        count(*) FILTER (WHERE tournament <> 'Friendly')                         AS competitive_matches,
        avg(CASE WHEN gf > ga THEN 1 WHEN gf = ga THEN 0.5 ELSE 0 END)
            FILTER (WHERE tournament <> 'Friendly')                              AS competitive_points_share,
        count(*) FILTER (WHERE tournament = 'FIFA World Cup')                   AS wc_matches,
        count(DISTINCT match_year) FILTER (WHERE tournament = 'FIFA World Cup') AS wc_appearances
    FROM team_matches WHERE match_year BETWEEN {start} AND {end}
    GROUP BY team
),
history AS (
    SELECT team, min(match_year) AS first_international,
           count(*) FILTER (WHERE match_year < {start}) AS matches_before_window
    FROM team_matches GROUP BY team
),
titles AS (
    SELECT winner AS team,
        count(*) FILTER (WHERE tournament = 'FIFA World Cup') AS world_cups,
        count(*) FILTER (WHERE tournament NOT IN ('FIFA World Cup', 'Confederations Cup')) AS continental_titles
    FROM tournament_winners WHERE edition_year BETWEEN {start} AND {end}
    GROUP BY winner
),
elo AS (
    SELECT team, avg(elo) AS elo_mean, max(elo) AS elo_max,
           avg(elo) FILTER (WHERE year BETWEEN {start} AND {start} + 8)  AS elo_early,
           avg(elo) FILTER (WHERE year BETWEEN {end} - 8 AND {end})      AS elo_late,
           avg(population) AS population, avg(gdp) AS gdp
    FROM fct_team_year GROUP BY team
)
SELECT d.team, tm.country_key, cn.country_name, c.confederation,
       cn.area_km2, cn.lat, cn.lng, cn.region, cn.subregion, cn.landlocked, cn.independent,
       e.population, e.gdp, e.gdp / e.population AS gdp_pc, e.population / cn.area_km2 AS density,
       e.elo_mean, e.elo_max, e.elo_early, e.elo_late,
       p.competitive_matches, p.competitive_points_share, p.wc_matches, p.wc_appearances,
       COALESCE(t.world_cups, 0) AS world_cups, COALESCE(t.continental_titles, 0) AS continental_titles,
       h.first_international, h.matches_before_window,
       COALESCE(g.gdp_imputed, FALSE) AS gdp_imputed
FROM dim_team d
JOIN team_map tm USING (team)
LEFT JOIN dim_country cn ON cn.country_key = tm.country_key
LEFT JOIN dim_confederation c USING (team)
LEFT JOIN elo e USING (team)
LEFT JOIN perf p USING (team)
LEFT JOIN history h USING (team)
LEFT JOIN titles t USING (team)
LEFT JOIN (SELECT country_key, bool_or(gdp_imputed) AS gdp_imputed FROM pop_gdp
            WHERE year BETWEEN {start} AND {end} GROUP BY country_key) g ON g.country_key = tm.country_key;
