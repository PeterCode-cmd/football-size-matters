import pytest

from footsize import entities

COUNTRIES = [
    {"cca3": "POL", "name": {"common": "Poland", "official": "Republic of Poland"}, "altSpellings": ["PL"]},
    {"cca3": "CUW", "name": {"common": "Curaçao", "official": "Country of Curaçao"}, "altSpellings": []},
    {"cca3": "CIV", "name": {"common": "Ivory Coast", "official": "Republic of Côte d'Ivoire"},
     "altSpellings": ["Côte d'Ivoire"]},
]


def test_name_index_normalises_accents_and_case():
    idx = entities.build_name_index(COUNTRIES)
    assert entities.resolve_team("curacao", idx) == "CUW"
    assert entities.resolve_team("Côte d'Ivoire", idx) == "CIV"
    assert entities.resolve_team("Republic of Poland", idx) == "POL"


def test_overrides_take_precedence():
    idx = entities.build_name_index(COUNTRIES)
    assert entities.resolve_team("England", idx) == "GB-ENG"
    assert entities.resolve_team("Kosovo", idx) == "UNK"
    assert entities.resolve_team("Atlantis", idx) is None


def test_home_nations_sum_to_uk():
    assert entities.UK_POP_2022 == sum(v[1] for v in entities.HOME_NATIONS.values())
    assert 66e6 < entities.UK_POP_2022 < 69e6


def test_team_map_rejects_unknown_names(monkeypatch):
    monkeypatch.setattr(entities, "build_name_index", lambda: {"poland": "POL"})
    with pytest.raises(ValueError, match="Unresolved"):
        entities.team_map(["Poland", "Atlantis"])


def test_team_map_rejects_two_teams_on_one_country(monkeypatch):
    monkeypatch.setattr(entities, "build_name_index", lambda: {"poland": "POL", "polska": "POL"})
    with pytest.raises(ValueError, match="Several teams"):
        entities.team_map(["Poland", "Polska"])
