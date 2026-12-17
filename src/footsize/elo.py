"""World Football Elo ratings, computed from scratch over every match since 1872.

Implements the published eloratings.net formula:

    R_new = R_old + K * G * (W - W_e)
    W_e   = 1 / (10 ** (-dr / 400) + 1),   dr = R_a - R_b (+100 for the home side)
    G     = 1 if |goal diff| <= 1, 1.5 if == 2, (11 + N) / 8 if N >= 3
    K     = 60 World Cup finals, 50 continental finals / intercontinental,
            40 qualifiers & Nations Leagues, 30 other tournaments, 20 friendlies

Ratings start at 1500. Because the replay begins in 1872 the 21st-century
values are fully "warmed up".
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

INITIAL_RATING = 1500.0
HOME_ADVANTAGE = 100.0

K_WORLD_CUP = {"FIFA World Cup"}
K_MAJOR = {
    "UEFA Euro",
    "Copa América",
    "African Cup of Nations",
    "AFC Asian Cup",
    "Gold Cup",
    "CONCACAF Championship",
    "Oceania Nations Cup",
    "Confederations Cup",
}


def k_factor(tournament: str) -> float:
    if tournament in K_WORLD_CUP:
        return 60.0
    if tournament in K_MAJOR:
        return 50.0
    if "qualification" in tournament or "Nations League" in tournament:
        return 40.0
    if tournament == "Friendly":
        return 20.0
    return 30.0


def goal_multiplier(goal_diff: int) -> float:
    n = abs(goal_diff)
    if n <= 1:
        return 1.0
    if n == 2:
        return 1.5
    return (11 + n) / 8


def expected_score(rating_diff: float) -> float:
    return 1.0 / (10 ** (-rating_diff / 400) + 1)


def compute_elo(matches: pd.DataFrame) -> pd.DataFrame:
    """Replay matches chronologically.

    ``matches`` needs columns date, home_team, away_team, home_score,
    away_score, tournament, neutral. Returns one row per match with pre- and
    post-match ratings of both teams.
    """
    m = matches.sort_values("date", kind="stable").reset_index(drop=True)
    ratings: dict[str, float] = defaultdict(lambda: INITIAL_RATING)
    n = len(m)
    out = {k: np.empty(n) for k in ("home_pre", "away_pre", "home_post", "away_post", "home_exp")}

    home = m.home_team.to_numpy()
    away = m.away_team.to_numpy()
    hs = m.home_score.to_numpy()
    as_ = m.away_score.to_numpy()
    tour = m.tournament.to_numpy()
    neutral = m.neutral.to_numpy()

    for i in range(n):
        h, a = home[i], away[i]
        rh, ra = ratings[h], ratings[a]
        dr = rh - ra + (0.0 if neutral[i] else HOME_ADVANTAGE)
        we = expected_score(dr)
        diff = int(hs[i]) - int(as_[i])
        w = 1.0 if diff > 0 else (0.5 if diff == 0 else 0.0)
        delta = k_factor(tour[i]) * goal_multiplier(diff) * (w - we)
        ratings[h] = rh + delta
        ratings[a] = ra - delta
        out["home_pre"][i], out["away_pre"][i] = rh, ra
        out["home_post"][i], out["away_post"][i] = rh + delta, ra - delta
        out["home_exp"][i] = we

    return m.assign(**{f"elo_{k}": v for k, v in out.items()})


def long_ratings(elo_matches: pd.DataFrame) -> pd.DataFrame:
    """One row per (team, match) with the post-match rating."""
    h = elo_matches[["date", "home_team", "elo_home_post"]].rename(
        columns={"home_team": "team", "elo_home_post": "rating"}
    )
    a = elo_matches[["date", "away_team", "elo_away_post"]].rename(
        columns={"away_team": "team", "elo_away_post": "rating"}
    )
    return pd.concat([h, a], ignore_index=True).sort_values(["team", "date"], kind="stable")


def year_end_ratings(elo_matches: pd.DataFrame, start: int, end: int) -> pd.DataFrame:
    """Rating of every team at the end of each year (carried forward through idle years)."""
    lr = long_ratings(elo_matches)
    lr["year"] = pd.to_datetime(lr.date).dt.year
    last = lr.groupby(["team", "year"]).rating.last().unstack()
    years = list(range(int(last.columns.min()), end + 1))
    last = last.reindex(columns=years).ffill(axis=1)
    out = last.loc[:, start:end].stack().rename("rating").reset_index()
    return out
