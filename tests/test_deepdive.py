import pandas as pd
import pytest

from footsize import deepdive


@pytest.mark.parametrize("team,birth,expected", [
    ("Serbia", "Jugoslawien (SFR)", False),      # born in Yugoslavia -> home-born for a successor
    ("Ukraine", "UdSSR", False),
    ("Germany", "UdSSR", True),                  # USSR-born German international -> abroad
    ("France", "Guadeloupe", False),             # overseas region
    ("Scotland", "England", True),
    ("Poland", "Poland", False),
    ("Morocco", "France", True),
])
def test_is_born_abroad(team, birth, expected):
    births = {"England": "England", "Poland": "Poland", "France": "France"}
    assert deepdive.is_born_abroad(team, birth, births) is expected


def test_poland_luck_z_score():
    perf = pd.DataFrame({"team": ["Poland"] * 2 + ["Spain"], "edition_year": [2016, 2021, 2021],
                         "over": [-1.0, -1.0, 2.0], "games": [4, 4, 7]})
    perf.attrs["match_resid_var"] = 0.25
    r = deepdive.poland_luck(perf)
    assert r["tournaments"] == 2 and r["below"] == 2 and r["games"] == 8
    assert r["z"] == pytest.approx(-2 / (0.25 * 8) ** 0.5)
    assert 0 < r["p_two_sided"] < 1
