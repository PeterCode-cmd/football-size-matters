"""Project-wide configuration: paths, data sources and analysis window."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
SQL_DIR = ROOT / "sql"
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"
DOCS = ROOT / "docs"
WAREHOUSE = DATA_PROCESSED / "warehouse.duckdb"

# Optional Transfermarkt layer (dcaribou/transfermarkt-datasets). Downloaded as
# one zip; only these tables are kept.
TRANSFERMARKT = DATA_RAW / "transfermarkt"
TRANSFERMARKT_URL = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/transfermarkt-datasets.zip"
TRANSFERMARKT_FILES = ("players.csv", "appearances.csv", "games.csv", "player_valuations.csv")
TRANSFERMARKT_OPTIONAL = ("game_lineups.csv",)  # only for the selection analysis

# Analysis window: the 21st century. END_YEAR is inclusive; the last
# season is partial and handled by averaging per year.
START_YEAR = 2000
END_YEAR = 2026


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    filename: str
    licence: str
    description: str


SOURCES: tuple[Source, ...] = (
    Source(
        "results",
        "https://raw.githubusercontent.com/martj42/international_results/master/results.csv",
        "results.csv",
        "CC0",
        "Every men's international match since 1872 (Mart Jürisoo).",
    ),
    Source(
        "shootouts",
        "https://raw.githubusercontent.com/martj42/international_results/master/shootouts.csv",
        "shootouts.csv",
        "CC0",
        "Penalty shoot-out winners for drawn knockout matches.",
    ),
    Source(
        "former_names",
        "https://raw.githubusercontent.com/martj42/international_results/master/former_names.csv",
        "former_names.csv",
        "CC0",
        "Historical team names mapped to their current successor.",
    ),
    Source(
        "women_results",
        "https://raw.githubusercontent.com/martj42/womens-international-results/master/results.csv",
        "women_results.csv",
        "CC0",
        "Every women's international match.",
    ),
    Source(
        "owid",
        "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv",
        "owid_co2.csv",
        "CC BY 4.0",
        "Our World in Data panel: population (UN WPP) and GDP (Maddison Project, PPP).",
    ),
    Source(
        "wb_population",
        "https://raw.githubusercontent.com/datasets/population/main/data/population.csv",
        "wb_population.csv",
        "CC BY 4.0",
        "World Bank population (SP.POP.TOTL), mirrored by datasets/population.",
    ),
    Source(
        "wb_gdp",
        "https://raw.githubusercontent.com/datasets/gdp/main/data/gdp.csv",
        "wb_gdp.csv",
        "CC BY 4.0",
        "World Bank GDP, current US$ (NY.GDP.MKTP.CD), mirrored by datasets/gdp.",
    ),
    Source(
        "countries",
        "https://raw.githubusercontent.com/mledoze/countries/master/countries.json",
        "countries.json",
        "ODbL",
        "Country metadata: ISO codes, names, area, coordinates, region.",
    ),
    Source(
        "wc_standings",
        "https://raw.githubusercontent.com/jfjelstul/worldcup/master/data-csv/tournament_standings.csv",
        "wc_tournament_standings.csv",
        "CC BY-SA 4.0",
        "FIFA World Cup final standings (top 4) 1930-2022.",
    ),
)


def round_floats(obj, digits: int = 6):
    """Recursively round floats to ``digits`` significant digits (stable, diff-friendly JSON)."""
    import math

    if isinstance(obj, float):
        return obj if obj == 0 or not math.isfinite(obj) else float(f"{obj:.{digits}g}")
    if isinstance(obj, dict):
        return {k: round_floats(v, digits) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [round_floats(v, digits) for v in obj]
    if hasattr(obj, "item"):  # numpy scalars
        return round_floats(obj.item(), digits)
    return obj
