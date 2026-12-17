"""Entity resolution: football team names -> country keys with size attributes.

Football and geography disagree in a few places:

* The four UK home nations are separate FIFA members but not ISO countries.
  They get synthetic keys (GB-ENG, ...) and population / area shares of the UK.
* Several FIFA members are territories (Faroe Islands, Gibraltar, Tahiti,
  Hong Kong, ...). They keep their own ISO code; some lack GDP data and are
  dropped from the regression models (but kept in descriptive tables).
* Historical names (e.g. "Serbia and Montenegro") are folded into their
  successor using the ``former_names`` table from the results dataset.
"""

from __future__ import annotations

import json
import unicodedata

import numpy as np
import pandas as pd

from .config import DATA_RAW

# Team names whose spelling does not match any country name/alt-spelling.
TEAM_OVERRIDES: dict[str, str] = {
    "England": "GB-ENG",
    "Scotland": "GB-SCT",
    "Wales": "GB-WLS",
    "Northern Ireland": "GB-NIR",
    "Tahiti": "PYF",
    "Turkey": "TUR",
    "Republic of Ireland": "IRL",
    "DR Congo": "COD",
    "Congo": "COG",
    "Ivory Coast": "CIV",
    "Cape Verde": "CPV",
    "Kosovo": "UNK",
    "Palestine": "PSE",
    "Chinese Taipei": "TWN",
    "South Korea": "KOR",
    "North Korea": "PRK",
    "United States": "USA",
    "Macau": "MAC",
    # Transfermarkt spellings of citizenship
    "Korea, South": "KOR",
    "Korea, North": "PRK",
    "The Gambia": "GMB",
    "Neukaledonien": "NCL",
    "St. Kitts & Nevis": "KNA",
}

# UK home nations: mid-2022 population (ONS) and land area (km2).
# Their population is modelled as a constant share of the UK series.
HOME_NATIONS = {
    "GB-ENG": ("England", 57_106_000, 130_279),
    "GB-SCT": ("Scotland", 5_448_000, 77_910),
    "GB-WLS": ("Wales", 3_132_000, 20_779),
    "GB-NIR": ("Northern Ireland", 1_911_000, 14_130),
}
UK_POP_2022 = sum(v[1] for v in HOME_NATIONS.values())


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()


def load_countries() -> pd.DataFrame:
    """Country metadata (one row per ISO3 + the four home nations)."""
    raw = json.loads((DATA_RAW / "countries.json").read_text(encoding="utf-8"))
    rows = []
    for c in raw:
        lat, lng = (c.get("latlng") or [None, None])[:2]
        rows.append(
            dict(
                country_key=c["cca3"],
                country_name=c["name"]["common"],
                area_km2=c.get("area"),
                lat=lat,
                lng=lng,
                region=c.get("region"),
                subregion=c.get("subregion"),
                landlocked=bool(c.get("landlocked")),
                independent=bool(c.get("independent")),
            )
        )
    df = pd.DataFrame(rows)
    gbr = df.loc[df.country_key == "GBR"].iloc[0]
    extra = [
        dict(gbr.to_dict(), country_key=k, country_name=name, area_km2=area, independent=False)
        for k, (name, _pop, area) in HOME_NATIONS.items()
    ]
    return pd.concat([df, pd.DataFrame(extra)], ignore_index=True)


def build_name_index(countries_json: list[dict] | None = None) -> dict[str, str]:
    """Normalised country name / alt spelling -> ISO3."""
    if countries_json is None:
        countries_json = json.loads((DATA_RAW / "countries.json").read_text(encoding="utf-8"))
    idx: dict[str, str] = {}
    for c in countries_json:
        names = [c["name"]["common"], c["name"]["official"], *c.get("altSpellings", [])]
        for s in names:
            idx.setdefault(_norm(s), c["cca3"])
    return idx


def resolve_team(name: str, index: dict[str, str]) -> str | None:
    if name in TEAM_OVERRIDES:
        return TEAM_OVERRIDES[name]
    return index.get(_norm(name))


def team_map(team_names) -> pd.DataFrame:
    """DataFrame(team, country_key) for the given team names; raises if any is unresolved."""
    index = build_name_index()
    out = pd.DataFrame({"team": sorted(set(team_names))})
    out["country_key"] = [resolve_team(t, index) for t in out.team]
    missing = out[out.country_key.isna()].team.tolist()
    if missing:
        raise ValueError(f"Unresolved team names: {missing}")
    dupes = out[out.country_key.duplicated(keep=False)]
    if not dupes.empty:
        raise ValueError(f"Several teams map to one country: {dupes.to_dict('records')}")
    return out


def _wb(filename: str, col: str) -> pd.DataFrame:
    df = pd.read_csv(DATA_RAW / filename).rename(
        columns={"Country Code": "country_key", "Year": "year", "Value": col}
    )
    df["country_key"] = df.country_key.replace({"XKX": "UNK"})  # Kosovo
    return df[["country_key", "year", col]]


def population_gdp_panel() -> pd.DataFrame:
    """Yearly population and nominal GDP (current US$) per country_key.

    Primary source is the World Bank (best coverage of small territories).
    Gaps are filled from Our World in Data:
      * population: OWID (UN WPP) directly;
      * GDP: OWID PPP GDP per capita mapped to nominal US$ with a log-log fit
        estimated on countries that have both series (documented in README).
    Home nations get a constant share of the UK series.
    """
    wb = _wb("wb_population.csv", "population").merge(
        _wb("wb_gdp.csv", "gdp"), on=["country_key", "year"], how="outer"
    )
    owid = pd.read_csv(
        DATA_RAW / "owid_co2.csv", usecols=["iso_code", "year", "population", "gdp"]
    ).dropna(subset=["iso_code"])
    owid = owid[~owid.iso_code.str.startswith("OWID")].rename(
        columns={"iso_code": "country_key", "population": "pop_owid", "gdp": "gdp_ppp_owid"}
    )
    df = wb.merge(owid, on=["country_key", "year"], how="outer")
    df["population"] = df.population.fillna(df.pop_owid)

    # PPP -> nominal mapping for GDP gaps (e.g. Taiwan, which the World Bank omits).
    both = df.dropna(subset=["gdp", "gdp_ppp_owid", "population"]).query("year >= 2000")
    x = np.log(both.gdp_ppp_owid / both.population)
    y = np.log(both.gdp / both.population)
    slope, intercept = np.polyfit(x, y, 1)
    est = np.exp(intercept + slope * np.log(df.gdp_ppp_owid / df.population)) * df.population
    df["gdp_imputed"] = df.gdp.isna() & est.notna()
    df["gdp"] = df.gdp.fillna(est)
    df = df[["country_key", "year", "population", "gdp", "gdp_imputed"]]

    uk = df[df.country_key == "GBR"]
    parts = []
    for key, (_name, pop, _area) in HOME_NATIONS.items():
        share = pop / UK_POP_2022
        parts.append(uk.assign(country_key=key, population=uk.population * share, gdp=uk.gdp * share))
    return pd.concat([df, *parts], ignore_index=True)
