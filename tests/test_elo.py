import pandas as pd
import pytest

from footsize import elo


def _matches(rows):
    return pd.DataFrame(rows, columns=["date", "home_team", "away_team", "home_score", "away_score",
                                       "tournament", "neutral"])


def test_expected_score_is_symmetric_and_bounded():
    assert elo.expected_score(0) == pytest.approx(0.5)
    assert elo.expected_score(200) + elo.expected_score(-200) == pytest.approx(1.0)
    # eloratings.net reference: +400 rating difference -> ~0.909 expected score
    assert elo.expected_score(400) == pytest.approx(0.9091, abs=1e-4)


@pytest.mark.parametrize("diff,mult", [(0, 1.0), (1, 1.0), (-1, 1.0), (2, 1.5), (3, 1.75), (5, 2.0), (-4, 1.875)])
def test_goal_multiplier(diff, mult):
    assert elo.goal_multiplier(diff) == pytest.approx(mult)


@pytest.mark.parametrize("tournament,k", [
    ("FIFA World Cup", 60), ("UEFA Euro", 50), ("Copa América", 50),
    ("FIFA World Cup qualification", 40), ("UEFA Nations League", 40),
    ("Friendly", 20), ("King's Cup", 30),
])
def test_k_factor(tournament, k):
    assert elo.k_factor(tournament) == k


def test_single_match_update_matches_hand_calculation():
    # Equal teams, neutral venue, A wins 2-0 at a World Cup:
    # delta = K * G * (W - We) = 60 * 1.5 * (1 - 0.5) = 45
    out = elo.compute_elo(_matches([("2000-01-01", "A", "B", 2, 0, "FIFA World Cup", True)]))
    assert out.elo_home_post.iloc[0] == pytest.approx(1545)
    assert out.elo_away_post.iloc[0] == pytest.approx(1455)


def test_home_advantage_lowers_reward_for_home_win():
    neutral = elo.compute_elo(_matches([("2000-01-01", "A", "B", 1, 0, "Friendly", True)]))
    home = elo.compute_elo(_matches([("2000-01-01", "A", "B", 1, 0, "Friendly", False)]))
    assert home.elo_home_post.iloc[0] < neutral.elo_home_post.iloc[0]


def test_ratings_are_zero_sum_and_chronological():
    rows = [
        ("2000-03-01", "B", "C", 0, 0, "Friendly", False),
        ("2000-01-01", "A", "B", 3, 1, "Friendly", False),   # out of order on purpose
        ("2000-02-01", "C", "A", 2, 2, "Friendly", True),
    ]
    out = elo.compute_elo(_matches(rows))
    assert list(out.date) == sorted(out.date)
    final = elo.long_ratings(out).groupby("team").rating.last()
    assert final.sum() == pytest.approx(3 * elo.INITIAL_RATING)


def test_year_end_ratings_carry_forward_idle_years():
    rows = [("2000-06-01", "A", "B", 1, 0, "Friendly", True),
            ("2002-06-01", "A", "B", 1, 0, "Friendly", True)]
    ye = elo.year_end_ratings(elo.compute_elo(_matches(rows)), 2000, 2002)
    a = ye[ye.team == "A"].set_index("year").rating
    assert a[2001] == a[2000]           # no match in 2001 -> carried forward
    assert a[2002] > a[2001]
