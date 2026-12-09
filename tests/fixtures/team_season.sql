-- Input: team_games, the validated two-perspective rows from to_team_games().
-- No engine-specific functions; SQLite and DuckDB share this statement.
WITH margins AS (
    SELECT *, rf - ra AS margin FROM team_games
), totals AS (
    SELECT season, team, MIN(team_name) AS team_name, MIN(league) AS league,
           COUNT(*) AS G, COUNT(rf) AS known_rf,
           AVG(CASE WHEN rf <= 0 THEN 0 WHEN rf >= 2 THEN 2 ELSE rf END) AS score_floor,
           AVG(CASE WHEN rf <= 2 THEN 0 WHEN rf >= 5 THEN 3 ELSE rf - 2 END) AS score_mid,
           AVG(CASE WHEN rf <= 5 THEN 0 ELSE rf - 5 END) AS score_ceiling,
           AVG(CASE WHEN rf <= 5 THEN 0 WHEN rf >= 7 THEN 2 ELSE rf - 5 END) AS score_k67,
           AVG(CASE WHEN rf <= 0 THEN 0 ELSE rf END) AS score_total,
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
           COUNT(*) OVER (PARTITION BY season, league) AS league_size,
           SUM(G - known_rf) OVER (PARTITION BY season, league) AS league_missing_rf
    FROM rates
), deficit AS (
    -- A team counts once, irrespective of the number of games played.
    SELECT *,
           CASE WHEN league_missing_rf = 0 THEN score_floor - (SUM(score_floor) OVER lg - score_floor) / NULLIF(league_size - 1, 0) END AS rf_def_floor,
           CASE WHEN league_missing_rf = 0 THEN score_mid - (SUM(score_mid) OVER lg - score_mid) / NULLIF(league_size - 1, 0) END AS rf_def_mid,
           CASE WHEN league_missing_rf = 0 THEN score_ceiling - (SUM(score_ceiling) OVER lg - score_ceiling) / NULLIF(league_size - 1, 0) END AS rf_def_ceiling,
           CASE WHEN league_missing_rf = 0 THEN score_k67 - (SUM(score_k67) OVER lg - score_k67) / NULLIF(league_size - 1, 0) END AS rf_def_k67,
           CASE WHEN league_missing_rf = 0 THEN score_total - (SUM(score_total) OVER lg - score_total) / NULLIF(league_size - 1, 0) END AS rf_def_total
    FROM ranked WINDOW lg AS (PARTITION BY season, league)
)
SELECT season, team, team_name, league, G, W, L, T, RF, RA, missing_scores,
       w_1, l_1, w_2, l_2, w_3, l_3, w_4plus, l_4plus, rd_home_g, rd_away_g,
       wpct, wpct_1run, wpct_2run, rank, rank_tie, league_size, rank <= league_size / 2.0 AS upper_half,
       rf_def_floor, rf_def_mid, rf_def_ceiling, rf_def_k67, rf_def_total,
       rf_def_floor - rf_def_ceiling AS rf_def_floor_minus_ceiling,
       rf_def_floor - rf_def_k67 AS rf_def_floor_minus_k67
FROM deficit ORDER BY season, league, rank NULLS LAST, team;
