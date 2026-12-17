# Does size matter in football?

**How much do population, land area and wealth explain about which national teams were strong in the 21st century?**
An end-to-end data project: a reproducible pipeline over 50,000 international matches, an Elo engine written from scratch,
a DuckDB warehouse, statistical models with robustness checks and an interactive explorer.

<p align="center"><img src="reports/figures/01_size_vs_elo.png" width="820" alt="Population vs mean Elo rating for 206 national teams"></p>

**[→ Interactive explorer](https://YOUR-USERNAME.github.io/football-size-matters/)** (hover any country, compare Elo histories, sort the over-performance ranking)

---

## Key findings

| # | Finding | Evidence |
|---|---------|----------|
| 1 | **Size matters, but only up to about 10M inhabitants.** Below that, a 10× larger population is worth **+196 Elo** (95% CI 147–245). Above it, population has **no measurable effect** (−16 Elo, CI −116 to +84, p = 0.76). | [Two regimes](#2-two-regimes-small-nations-need-people-big-nations-need-money) |
| 2 | **Small nations are limited by people, big nations by money.** In countries ≥10M, GDP per capita is what separates the strong from the weak (+242 Elo per 10×). | same |
| 3 | **Tradition and economic size beat headcount.** Internationals played before 2000 (ρ = 0.70) and total GDP (ρ = 0.66) correlate with strength more than population (0.48) or area (0.42). | [Which "big"?](#1-which-kind-of-big-matters) |
| 4 | **Trophies are a big-country game.** Every World Cup since 2002 went to a country with **42M+** people; 50 of 57 continental titles went to countries above 10M. Croatia (4M) is the smallest finalist. | [Trophies](#5-trophies-are-a-big-country-game) |
| 5 | **Small countries are not catching up.** The standardised size effect was 0.62 SD in 2000 and 0.68 SD in 2026; between 2000–08 and 2018–26, big countries gained +36 Elo on average while small ones lost 4. | [Over time](#4-globalisation-has-not-shrunk-the-size-advantage) |
| 6 | **The women's game follows the same rules.** Population and wealth have statistically indistinguishable effects for women's teams. | [Men vs women](#6-the-womens-game) |
| 7 | **Poland is the textbook "average" country:** mean Elo 1779 vs an expected 1770 (+9), **#92 of 163** in the over-performance ranking. | [Who punches above their weight](#3-who-punches-above-their-weight) |

---

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        A[martj42/international_results<br>50k men's + 12k women's matches]
        B[World Bank via GitHub mirrors<br>population, GDP]
        C[Our World in Data<br>population, PPP GDP gap-fill]
        D[mledoze/countries<br>area, coordinates]
    end
    A & B & C & D --> I[ingest.py<br>download + SHA-256 manifest]
    I --> S[01_staging.sql<br>types, historical names]
    S --> E[elo.py<br>Elo replay since 1872]
    S --> T[02_tournaments.sql<br>gaps-and-islands, finals]
    E & T --> M[03_marts.sql<br>ASOF joins, country mart]
    M --> AN[analysis.py<br>OLS, segmented regression,<br>random forest, bootstrap]
    AN --> R[results.json<br>figures, tables]
    AN --> DASH[docs/index.html<br>interactive explorer]
```

| Layer | Tech | Notes |
|-------|------|-------|
| Ingestion | Python stdlib | Cached downloads, `MANIFEST.json` with URL, size, SHA-256 and retrieval time for every file |
| Warehouse | **DuckDB** + plain SQL files | Staging → tournaments → marts. Window functions, `QUALIFY`, gaps-and-islands, `ASOF JOIN`, macros |
| Rating engine | Python / NumPy | World Football Elo formula, ~1 s for all 50k matches |
| Entity resolution | Python | 211 FIFA teams mapped to ISO codes; UK home nations, territories and historical names handled explicitly |
| Modelling | statsmodels, scikit-learn, SciPy | HC3 robust SEs, bootstrap CIs, segmented regression, random forest + permutation importance + partial dependence |
| Output | matplotlib, Plotly.js | 8 static figures for this README, one self-contained interactive HTML page for GitHub Pages |
| Quality | pytest, ruff, GitHub Actions | 35 tests: unit tests on synthetic fixtures + integration tests that cross-check results against an independent dataset |

### Reproduce

```bash
git clone https://github.com/YOUR-USERNAME/football-size-matters && cd football-size-matters
pip install -e ".[dev]"
make all     # download → warehouse → analysis → figures → dashboard (≈ 30 s)
make test
```

Every number in this README comes from [`reports/results.json`](reports/results.json), which the pipeline regenerates.
CI re-runs the full pipeline every week on fresh data.

---

## Data

| Source | What | Licence |
|--------|------|---------|
| [martj42/international_results](https://github.com/martj42/international_results) | Every men's international since 1872 (50,093 played matches up to Nov 2026), shoot-outs, former team names | CC0 |
| [martj42/womens-international-results](https://github.com/martj42/womens-international-results) | 11,910 women's internationals | CC0 |
| World Bank, via [datasets/population](https://github.com/datasets/population) & [datasets/gdp](https://github.com/datasets/gdp) | Population, GDP in current US$ | CC BY 4.0 |
| [Our World in Data](https://github.com/owid/co2-data) | Population and PPP GDP, used only to fill World Bank gaps | CC BY 4.0 |
| [mledoze/countries](https://github.com/mledoze/countries) | ISO codes, names, land area, coordinates | ODbL |
| [jfjelstul/worldcup](https://github.com/jfjelstul/worldcup) | World Cup standings, used **only as an independent test oracle** | CC BY-SA 4.0 |

**Universe:** the 211 teams that entered FIFA World Cup qualifying between 2000 and 2026. 206 have complete
population / GDP / area data and enter the models (Anguilla, British Virgin Islands, Cook Islands, Gibraltar and Montserrat lack GDP).

**Measuring "strength":** the mean of each team's year-end Elo rating, 2000–2026. Elo is computed in this repo from
every match since 1872 so that 21st-century values are fully warmed up. It uses the
[World Football Elo](https://www.eloratings.net/about) formula: K = 60 World Cup, 50 continental finals, 40 qualifiers
and Nations Leagues, 30 other tournaments, 20 friendlies; goal-difference multiplier; +100 home advantage.
Elo beats the FIFA ranking here because FIFA's method changed in 2006 and 2018, which would break any time series.

---

## Results

### 1. Which kind of "big" matters?

<img src="reports/figures/02_which_size_matters.png" width="760" alt="Spearman correlations of size dimensions with Elo">

"Size" has several dimensions. Raw headcount (ρ = 0.48) and land area (0.42) matter, but **football history**
(how many internationals a country had played before 2000, ρ = 0.70) and **economic size** (total GDP, 0.66) matter
more. Density is slightly *negative*: city-states and small islands are crowded but tiny.

The OLS ladder shows how the explanation builds up (HC3 robust SEs, n = 206):

| Model | R² | Population ×10 | GDP per capita ×10 |
|-------|---:|---:|---:|
| Population only | 0.25 | +136*** | |
| + GDP per capita | 0.41 | +173*** | +168*** |
| + latitude | 0.42 | +164*** | +134*** |
| + football history | 0.53 | +88*** | +51 |
| + confederation fixed effects | 0.67 | +137*** | +79** |

### 2. Two regimes: small nations need people, big nations need money

<img src="reports/figures/03_two_regimes.png" width="760" alt="Effects of population and wealth below and above 10 million people">

This is the central result. Fitting the same model separately on both sides of 10M inhabitants gives a mirror image:

* **Below 10M (n = 119):** population is the bottleneck (+196 Elo per 10×, r = 0.58). Wealth helps much less.
* **Above 10M (n = 87):** population is irrelevant (r = 0.07) and wealth decides (+242 Elo per 10×).

A plausible reading: to field 23 international-class players, a country needs a minimum talent pool. Once that pool
exists, extra millions add little, and what matters is turning people into players: academies, coaching, leagues,
pitches. That is money and organisation.

<img src="reports/figures/04_rf_partial_dependence.png" width="760" alt="Random forest partial dependence of Elo on population">

A random forest (cross-validated R² = 0.50) makes no assumption about the shape of the relationship and finds the
same thing: a steep climb from 1M to 10M people, then an almost flat line. In permutation importance, population and
GDP per capita are tied far ahead of area, density and latitude.

> **Honest caveat:** a formal segmented regression cannot pin down *where* the break is (90% bootstrap CI ≈ 7M–200M).
> The 10M threshold is a round number that the split regressions and the random forest support, not a precisely
> estimated parameter.

### 3. Who punches above their weight?

<img src="reports/figures/05_overperformance.png" width="760" alt="Over- and under-performing countries">

A "structural" model predicts each country's Elo from population (spline), GDP per capita and latitude only
(R² = 0.47). Football history and confederation are deliberately *left out*: they are the "football culture"
that the residual is meant to measure.

* **Over-performers:** South America dominates (Brazil +417, Uruguay +348, Argentina +335, plus Colombia, Paraguay and Ecuador).
  Then Croatia (+294), Senegal, Portugal and Spain.
* **Under-performers:** South and South-East Asia, where cricket or other sports dominate (Sri Lanka, Pakistan, Bangladesh)
  or football infrastructure is young (Cambodia, Laos). Taiwan is last (−610).
* **Poland:** +9, #92 of 163, almost exactly what its size and wealth predict. Neighbours on the list: Scotland (+18),
  Wales (+17), the USA (+26). Germany (+144), Italy (+139) and the Netherlands (+199) over-perform clearly.

Countries under 1M people are excluded from the ranking: Pacific island teams mostly play each other, so their Elo
is calibrated within an isolated pool and inflated relative to the rest of the world. A within-confederation version
of the residual is in [`reports/overperformance.csv`](reports/overperformance.csv).

### 4. Globalisation has not shrunk the size advantage

<img src="reports/figures/06_size_effect_over_time.png" width="760" alt="Standardised effect of population and wealth by year">

One might expect freer player movement, academies and naturalisation to help small nations close the gap. The data say
no. The standardised effect of population was **0.62 SD in 2000 and 0.68 SD in 2026**, stable throughout. Comparing each
team's mean Elo in 2000–08 with 2018–26, countries ≥10M gained **+36 Elo** on average while smaller ones lost 4. A larger
population predicts a *larger* gain (+44 Elo per 10×, p < 0.001).

### 5. Trophies are a big-country game

<img src="reports/figures/07_trophies.png" width="900" alt="Titles by population quintile and World Cup finals">

Being *good* is possible at any size above a few million. *Winning* is not. Every World Cup winner since 2002 had
at least 42M people, and the largest population quintile won 35 of 57 continental titles. The smaller countries that
came close are well known: Croatia (2018 final), the Netherlands (2010 final), and Uruguay's 2011 Copa América.

Tournament winners are derived from match results in SQL (gaps-and-islands for editions, semi-final logic for finals
played on the same day as the 3rd-place match, shoot-outs for draws). An integration test checks them against the
independent Fjelstul World Cup database.

### 6. The women's game

<img src="reports/figures/08_men_vs_women.png" width="760" alt="Population and wealth effects, men vs women">

Running the same model on women's Elo (same 202 countries, computed with the same engine) gives nearly identical
population effects (0.64 vs 0.61 SD per 10×). Wealth matters slightly more for women (0.64 vs 0.53 SD), consistent
with women's football depending more on funded structures, but the confidence intervals overlap.

---

## Limitations

* **Correlation, not causation.** Size, wealth and football culture are intertwined. History is partly a *result* of
  size, so the models show associations, not effects of interventions.
* **Elo across confederations** is only calibrated through inter-confederation matches; isolated pools (OFC especially)
  are the weakest link. Results are robust to confederation fixed effects (R² 0.67, population still +137***).
* **Home nations:** England, Scotland, Wales and Northern Ireland get a constant share of UK population (ONS 2022) and
  UK GDP per capita.
* **GDP gaps** (Taiwan, Cuba, North Korea, parts of Yemen's series) are imputed from OWID PPP data with a log-log
  mapping estimated on countries that have both series. Taiwan's last place depends partly on this.
* **No player-level data.** The natural next step, players in top-5 leagues per million people, needs Transfermarkt
  data (see roadmap).

## Roadmap

- [ ] Player export: players in Europe's top 5 leagues per capita ([transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets))
- [ ] Naturalisation and diaspora: where national-team players were born (e.g. Morocco 2022)
- [ ] Football popularity proxy (e.g. registered players, search interest) as a control
- [ ] Hierarchical model with confederation random effects

## Repository layout

```
├── src/footsize/          Python package (pipeline, Elo, entity resolution, analysis, plots, dashboard)
├── sql/                   DuckDB SQL: staging, tournaments, marts
├── tests/                 unit tests on synthetic fixtures + integration tests on real data
├── data/processed/        small CSV extracts (the DuckDB file and raw data are rebuilt, not committed)
├── reports/               results.json, tables/, figures/, overperformance.csv
├── docs/index.html        interactive explorer (GitHub Pages)
└── .github/workflows/     CI: lint, tests, full pipeline weekly
```

---

### Po polsku (TL;DR)

Projekt sprawdza, czy wielkość kraju wpływa na siłę reprezentacji piłkarskiej w XXI wieku: 206 drużyn, ponad 50 tys.
meczów, własny ranking Elo i pipeline w DuckDB. **Najważniejszy wniosek:** liczba ludności ma znaczenie tylko do
około 10 mln mieszkańców. Powyżej tego progu decyduje zamożność, a nie liczba ludzi. Małe kraje nie doganiają dużych,
a wszystkie mundiale od 2002 roku wygrały kraje powyżej 42 mln mieszkańców. Polska wypada dokładnie tak, jak
przewiduje model (+9 Elo, 92. miejsce na 163).

---

MIT licence · Data licences as listed above
