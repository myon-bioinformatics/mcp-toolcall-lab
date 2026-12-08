-- Input: team_games, the validated two-perspective rows from to_team_games().
-- No engine-specific functions; SQLite and DuckDB share this statement.
WITH margins AS (
    SELECT *, rf - ra AS margin FROM team_games
), totals AS (
    SELECT season, team, MIN(team_name) AS team_name, MIN(league) AS league,
           COUNT(*) AS G,
           SUM(CASE WHEN margin > 0 THEN 1 ELSE 0 END) AS W,
           SUM(CASE WHEN margin < 0 THEN 1 ELSE 0 END) AS L,
           SUM(CASE WHEN margin = 0 THEN 1 ELSE 0 END) AS T,
           COALESCE(SUM(rf), 0) AS RF, COALESCE(SUM(ra), 0) AS RA,
           SUM(CASE WHEN margin IS NULL THEN 1 ELSE 0 END) AS missing_scores,
           SUM(CASE WHEN margin = 1 THEN 1 ELSE 0 END) AS w_1,
           SUM(CASE WHEN margin = -1 THEN 1 ELSE 0 END) AS l_1,
           SUM(CASE WHEN margin = 2 THEN 1 ELSE 0 END) AS w_2,
           SUM(CASE WHEN margin = -2 THEN 1 ELSE 0 END) AS l_2,
           SUM(CASE WHEN margin = 3 THEN 1 ELSE 0 END) AS w_3,
           SUM(CASE WHEN margin = -3 THEN 1 ELSE 0 END) AS l_3,
           SUM(CASE WHEN margin >= 4 THEN 1 ELSE 0 END) AS w_4plus,
           SUM(CASE WHEN margin <= -4 THEN 1 ELSE 0 END) AS l_4plus,
           AVG(CASE WHEN is_home THEN margin END) AS rd_home_g,
           AVG(CASE WHEN NOT is_home THEN margin END) AS rd_away_g
    FROM margins GROUP BY season, team
), rates AS (
    SELECT *, CAST(W AS DOUBLE) / NULLIF(W + L, 0) AS wpct,
           CAST(w_1 AS DOUBLE) / NULLIF(w_1 + l_1, 0) AS wpct_1run,
           CAST(w_2 AS DOUBLE) / NULLIF(w_2 + l_2, 0) AS wpct_2run
    FROM totals
), ranked AS (
    SELECT *, CASE WHEN wpct IS NOT NULL THEN
               RANK() OVER (PARTITION BY season, league ORDER BY wpct DESC NULLS LAST)
           END AS rank,
           wpct IS NOT NULL AND COUNT(*) OVER (PARTITION BY season, league, wpct) > 1 AS rank_tie,
           COUNT(*) OVER (PARTITION BY season, league) AS league_size
    FROM rates
)
SELECT *, rank <= league_size / 2.0 AS upper_half
FROM ranked ORDER BY season, league, rank NULLS LAST, team;
