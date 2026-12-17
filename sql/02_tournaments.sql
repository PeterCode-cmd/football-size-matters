-- Tournament editions and winners (depends only on the staging layer).

-- 1. Tournament editions via gaps-and-islands (a gap > 90 days starts a new
--    edition, so tournaments straddling New Year stay one edition).
CREATE OR REPLACE TABLE tournament_editions AS
WITH m AS (
    SELECT * FROM stg_matches
    WHERE tournament IN ('FIFA World Cup', 'UEFA Euro', 'Copa América', 'African Cup of Nations',
                         'AFC Asian Cup', 'Gold Cup', 'Oceania Nations Cup', 'Confederations Cup')
),
flagged AS (
    SELECT *, CASE WHEN match_date - lag(match_date) OVER w > 90 THEN 1 ELSE 0 END AS is_new
    FROM m WINDOW w AS (PARTITION BY tournament ORDER BY match_date, match_id)
),
numbered AS (
    SELECT *, sum(is_new) OVER (PARTITION BY tournament ORDER BY match_date, match_id
                                ROWS UNBOUNDED PRECEDING) AS edition_no
    FROM flagged
)
SELECT tournament, edition_no, match_id, match_date, home_team, away_team, home_score, away_score,
       max(match_year) OVER (PARTITION BY tournament, edition_no) AS edition_year,
       row_number() OVER (PARTITION BY tournament, edition_no ORDER BY match_date DESC, match_id DESC) AS rev_rank,
       count(*) OVER (PARTITION BY tournament, edition_no, match_date) AS matches_same_day
FROM numbered;

-- 2. Winners. The final is the edition's last match; when the 3rd-place match
--    is played the same day, the final is the last-day match whose two teams
--    both won their previous match (the semi-final winners). Editions where
--    this is still ambiguous (round-robin finishes) are excluded, not guessed.
CREATE OR REPLACE TABLE tournament_winners AS
WITH decided AS (
    SELECT e.*,
        CASE WHEN e.home_score > e.away_score THEN e.home_team
             WHEN e.home_score < e.away_score THEN e.away_team
             ELSE s.winner END AS winner,
        CASE WHEN e.home_score > e.away_score THEN e.away_team
             WHEN e.home_score < e.away_score THEN e.home_team
             WHEN s.winner = e.home_team THEN e.away_team
             WHEN s.winner = e.away_team THEN e.home_team END AS loser,
        max(e.match_date) OVER (PARTITION BY e.tournament, e.edition_no) AS last_day
    FROM tournament_editions e
    LEFT JOIN stg_shootouts s
      ON s.match_date = e.match_date AND s.home_team = e.home_team AND s.away_team = e.away_team
),
team_games AS (
    SELECT tournament, edition_no, match_date, home_team AS team, winner FROM decided
    UNION ALL
    SELECT tournament, edition_no, match_date, away_team, winner FROM decided
),
prev_win AS (   -- did the team win its last match before the final day?
    SELECT g.tournament, g.edition_no, g.team,
           arg_max(g.winner = g.team, g.match_date) AS won_previous
    FROM team_games g
    JOIN (SELECT DISTINCT tournament, edition_no, last_day FROM decided) d USING (tournament, edition_no)
    WHERE g.match_date < d.last_day
    GROUP BY ALL
),
candidates AS (
    SELECT d.*
    FROM decided d
    LEFT JOIN prev_win ph ON ph.tournament = d.tournament AND ph.edition_no = d.edition_no AND ph.team = d.home_team
    LEFT JOIN prev_win pa ON pa.tournament = d.tournament AND pa.edition_no = d.edition_no AND pa.team = d.away_team
    WHERE d.match_date = d.last_day
      AND (d.matches_same_day = 1 OR (ph.won_previous AND pa.won_previous))
),
unique_final AS (
    SELECT * FROM candidates
    QUALIFY count(*) OVER (PARTITION BY tournament, edition_no) = 1
)
SELECT tournament, edition_year, winner, loser AS runner_up
FROM unique_final
WHERE winner IS NOT NULL
  -- 2007-08 OFC Nations Cup was a home-and-away league, not a knockout:
  -- its last match (Fiji 2-0 New Zealand) did not decide the title.
  AND NOT (tournament = 'Oceania Nations Cup' AND edition_year = 2008);

