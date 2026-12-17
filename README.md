# Does size matter in football?

**How much do population, land area and wealth explain about which national teams were strong in the 21st century?**
An end-to-end data project: a reproducible pipeline over 50,000 international matches, an Elo engine written from scratch,
a DuckDB warehouse, a player-level talent layer from Transfermarkt (1.9M appearances, 3.2M lineup rows),
panel and causal-direction models, robustness checks and an interactive explorer.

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
| 7 | **Size works mostly through producing players.** About **two thirds** of the population and wealth effects run through the market value of a country's best 26 players, and the 10M plateau appears in player production itself. | [Talent](#7-talent-where-the-size-effect-comes-from) |
| 8 | **In Europe, squad value explains 94% of national-team strength.** Every 10× in the value of the best 26 players is worth ≈ +324 Elo. | same |
| 9 | **Poland: average globally, below par in Europe, and the gap is conversion, not talent.** Poland produces exactly the talent a European country of its size and wealth should (−1%), but its results match a €196M squad, not the €253M one it has (#32 of 46 in conversion). | [Poland](#poland-talent-is-not-the-problem) |
| 10 | **Talent drives results, not the reverse.** Within countries, last year's squad value predicts this year's Elo, while last year's Elo does not predict squad value (p = 0.68). Year-to-year GDP changes do not move Elo at all. | [Panel](#8-talent-drives-results-not-the-other-way-round) |
| 11 | **Firing the coach after a bad tournament is the norm, and stability is not rewarded.** Coaches are replaced after 78% of the worst tournaments vs 52% of the best; teams with a new coach do slightly *better* relative to Elo. Poland had the highest turnover of any regular qualifier: 7 coaches at 8 tournaments. | [Coaches](#9-coaches-fired-after-bad-tournaments-but-stability-does-not-pay) |
| 12 | **"Choking at tournaments" is mostly luck.** Teams' results relative to Elo do not persist from one tournament to the next (split-half r = 0.04). Poland's below-expectation record (6 of 8 tournaments) is well within chance (p = 0.39). | same |
| 13 | **Diaspora fills gaps; it doesn't create giants.** Morocco (84%) and Algeria (79%) build squads from players born abroad; Poland (6%) is almost entirely homegrown and loses only 4% of its home-born talent to other countries. | [Diaspora](#10-diaspora-who-imports-talent-who-loses-it) |

---

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        A[martj42/international_results<br>50k men's + 12k women's matches]
        B[World Bank via GitHub mirrors<br>population, GDP]
        C[Our World in Data<br>population, PPP GDP gap-fill]
        D[mledoze/countries<br>area, coordinates]
        TM[Transfermarkt datasets<br>players, 1.9M appearances,<br>market values]
    end
    A & B & C & D & TM --> I[ingest.py<br>download + SHA-256 manifest]
    I --> S[01_staging.sql<br>types, historical names]
    S --> E[elo.py<br>Elo replay since 1872]
    S --> T[02_tournaments.sql<br>gaps-and-islands, finals]
    E & T --> M[03_marts.sql<br>ASOF joins, country mart]
    M --> TL[04_talent.sql<br>big-five minutes,<br>best-26 squad value]
    M --> AN[analysis.py<br>OLS, segmented regression,<br>random forest, bootstrap]
    TL --> TA[talent.py<br>mediation, European<br>talent vs conversion]
    TA --> DD[deepdive.py<br>coaches, selection, diaspora,<br>panel, Elo calibration]
    TA --> R
    DD --> R
    AN --> R[results.json<br>figures, tables]
    AN --> DASH[docs/index.html<br>interactive explorer]
```

| Layer | Tech | Notes |
|-------|------|-------|
| Ingestion | Python stdlib | Cached downloads, `MANIFEST.json` with URL, size, SHA-256 and retrieval time for every file |
| Warehouse | **DuckDB** + plain SQL files | Staging → tournaments → marts. Window functions, `QUALIFY`, gaps-and-islands, `ASOF JOIN`, macros |
| Rating engine | Python / NumPy | World Football Elo formula, ~1 s for all 50k matches |
| Entity resolution | Python | 211 FIFA teams mapped to ISO codes; UK home nations, territories and historical names handled explicitly |
| Modelling | statsmodels, scikit-learn, SciPy | HC3 / clustered SEs, bootstrap CIs, segmented regression, random forest, mediation, two-way fixed effects, cross-lagged panel, long differences, logit |
| Output | matplotlib, Plotly.js | 8 static figures for this README, one self-contained interactive HTML page for GitHub Pages |
| Quality | pytest, ruff, GitHub Actions | 49 tests: unit tests on synthetic fixtures + integration tests that cross-check results against an independent dataset |

### Reproduce

```bash
git clone https://github.com/YOUR-USERNAME/football-size-matters && cd football-size-matters
pip install -e ".[dev]"
make all     # download (incl. Transfermarkt bundle) → warehouse → analysis → figures → dashboard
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
| [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) | Players (citizenship, place of birth), 1.9M appearances 2012–2026, market valuations, national-team coaches at 742 tournament games since 2006, lineups. Snapshot of July 2026: upstream updates are paused, so the 2026/27 season is not included | CC0 |
| [jfjelstul/worldcup](https://github.com/jfjelstul/worldcup) | World Cup standings, used **only as an independent test oracle** | CC BY-SA 4.0 |

**Universe:** the 211 teams that entered FIFA World Cup qualifying between 2000 and 2026. 206 have complete
population / GDP / area data and enter the models (Anguilla, British Virgin Islands, Cook Islands, Gibraltar and Montserrat lack GDP).

**Measuring "strength":** the mean of each team's year-end Elo rating, 2000–2026. Elo is computed in this repo from
every match since 1872 so that 21st-century values are fully warmed up. It uses the
[World Football Elo](https://www.eloratings.net/about) formula: K = 60 World Cup, 50 continental finals, 40 qualifiers
and Nations Leagues, 30 other tournaments, 20 friendlies; goal-difference multiplier; +100 home advantage.
Elo beats the FIFA ranking here because FIFA's method changed in 2006 and 2018, which would break any time series.

<img src="reports/figures/15_elo_calibration.png" width="420" align="right" alt="Elo calibration">

**Does the engine work?** Across 17,614 competitive matches since 2000 the Elo expected score tracks actual results
closely (calibration slope 0.92), and the higher-rated side wins 79% of decisive games. It is slightly
over-confident about big favourites, as Elo systems usually are.
<br clear="right">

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

### 7. Talent: where the size effect comes from

Why does size stop mattering at about 10M people? The Transfermarkt layer measures **talent** for each country,
seasons 2012/13–2025/26:

* **minutes in Europe's big five leagues** by citizenship (Premier League, LaLiga, Serie A, Bundesliga, Ligue 1),
  expressed as full-season-equivalent players;
* the **market value of the country's 26 most valuable players** (each player's last valuation of the year),
  i.e. the value of the best squad a coach could pick. This is the main talent measure because it does not
  favour the five countries that host those leagues.

<img src="reports/figures/09_talent_plateau.png" width="820" alt="Population vs best-26 squad value">

**The plateau is in player production.** Holding wealth fixed, below 10M people squad value grows almost one-for-one
with population (elasticity 0.95, CI 0.73–1.17). Above 10M population has no effect (−0.05, CI −0.44 to +0.34) and
wealth takes over (elasticity 1.01).

**Most of the size effect runs through talent.** Adding squad value to the Elo model (2012–2026) shrinks the population
coefficient from +188 to +60 Elo per 10×: **68% of the effect is mediated** (bootstrap 95% CI 56–81%), and 64% of
the wealth effect (CI 51–81%). Squad value alone explains R² = 0.71 of Elo worldwide, against 0.41 for population
and wealth together.

<img src="reports/figures/10_europe_value_vs_elo.png" width="820" alt="Europe: squad value vs Elo">

In Europe the relationship is almost deterministic: **squad value explains 94% of the differences in Elo**
between the 46 UEFA countries with at least 1M people. That makes the residual meaningful. It measures how
much a national team gets *out of* its players (coaching, tactics, federation, cohesion and luck), which this
README calls **conversion**.

#### Poland: talent is not the problem

<img src="reports/figures/11_talent_vs_conversion.png" width="820" alt="Talent production vs conversion, European countries">

Splitting each European country's result into two parts:

| | Poland | Rank (of 46) |
|---|---:|---:|
| Talent production: best-26 value vs what a European country of its size and wealth produces | **−1%** (€253M vs €256M expected) | 25 |
| Conversion: Elo vs what that squad value predicts | **−36 Elo** | 32 |
| Squad value its results correspond to | **€196M** | |

Poland produces exactly as much talent as it should (about 26 players per season in the big five leagues), but turns
it into results less well than most of Europe. Its Elo since 2012 matches a €196M squad, not the €253M squad it had.
The comparison with **Ukraine** is the sharpest: a similar population, a squad worth less (€209M), and a higher Elo (1837 vs 1802),
because Ukraine converts at +26. The best converters are Estonia (+118), Finland (+75), Switzerland (+73) and
Spain (+72); the weakest are Armenia (−83), Norway (−74) and Kosovo (−72), with Turkey (−62) the weakest large country.

Caveats specific to this layer: market values could partly be *caused* by national-team performance (World Cup
exposure raises prices); section 8 tests this and finds the effect runs mainly from talent to results; Transfermarkt uses one primary citizenship per player,
so dual nationals count only once; valuations favour players in European leagues, which is why the Poland analysis
uses a Europe-only benchmark rather than the global model.

### 8. Talent drives results, not the other way round

The obvious objection to section 7: maybe players are valuable *because* their national team is good
(a World Cup run raises prices). A panel of 164 countries × 2013–2025 lets us check the direction.

<img src="reports/figures/14_talent_drives_results.png" width="760" alt="Cross-lagged panel: talent to Elo vs Elo to talent">

* **Within countries** (two-way fixed effects), a 10× rise in squad value goes with +82 Elo (p < 0.001).
* **Cross-lagged models:** last year's squad value predicts this year's Elo (0.12 SD within countries), but last year's
  Elo does **not** predict this year's squad value (0.007, p = 0.68). Without country fixed effects both directions are
  positive, but talent → Elo is twice as strong.
* **Long differences** (2012–14 vs 2023–25, 131 countries): countries whose squad value grew gained Elo (+115 per 10×, p < 0.001).
* **GDP changes do not matter in the short run** (fixed effects p = 0.78, long differences p = 0.48). Wealth works
  slowly, by building the talent base, not year to year.

Poland fits the pattern: from 2012–14 to 2023–25 its squad value rose 1.7× and its Elo by +58.

### 9. Coaches: fired after bad tournaments, but stability does not pay

Transfermarkt records the coach at every World Cup, Euro and recent continental tournament (376 team-tournaments
since 2006). Performance is measured as points won minus Elo-expected points.

<img src="reports/figures/12_coaches.png" width="900" alt="Coach replacement rates and new-coach performance">

* **Bad tournaments get coaches fired.** After the worst third of tournaments (relative to Elo) the coach is gone by the
  next one 78% of the time, after the best third 52% (logit p = 0.003).
* **Stability is not rewarded.** Teams with a new coach score **+0.05 points per game** more relative to Elo than teams
  keeping their coach (95% CI 0.02–0.08, p = 0.003), even controlling for the previous tournament. This is not
  regression to the mean: over/under-performance does not carry over between tournaments (r = −0.05). A plausible
  explanation is that a coach who stays tends to keep an ageing squad that Elo, built on past results, still overrates.
* **Tournament over-performance is not a team trait.** Splitting each team's tournaments into alternating halves gives
  r = 0.04 (34 teams with ≥ 5 tournaments). "Big-tournament teams" and "chokers" are mostly noise.

**Poland** had the highest coaching turnover of all 24 countries with six or more tournaments: **7 coaches at 8
tournaments** (France: 3 at 11, Germany: 4 at 11). It finished below Elo expectation at 6 of 8 tournaments, a total
of −1.7 points over 27 games. That is unlucky but **statistically unremarkable (z = −0.86, p = 0.39)**. So the data
do not support "Poland chokes at tournaments" or "Poland needs more coaching stability". Its real gap is the long-run
conversion in section 7, which is measured over hundreds of matches, not 27.

**Selection (a null result).** Lineups for Copa América 2024, the Asian Cup 2024, AFCON 2025 and the 2026 World Cup
group stage (111 team-tournaments) show that coaches field a starting XI worth a median **68%** of the best possible XI
(1 goalkeeper + 10 outfield players by market value, among players valued in the previous 12 months). Teams that pick
closer to "the most expensive XI" do **not** beat their Elo more often (p = 0.41). Market value is a good guide to a
country's talent pool, not to the coach's best line-up.

### 10. Diaspora: who imports talent, who loses it

Transfermarkt records each player's place of birth. Players born in the USSR, Yugoslavia or Czechoslovakia count as
home-born for the successor states; players born in French overseas regions as home-born for France.

<img src="reports/figures/13_diaspora.png" width="760" alt="Share of squad value born abroad and exported">

* **Importers:** Morocco (84% of best-26 value born abroad: mainly France, the Netherlands and Spain) and Algeria (79%, mainly France);
  Scotland (38%), Ireland (36%) and Wales (34%), mainly England; Croatia (25%), Switzerland (19%), Portugal (18%).
* **Exporters:** Switzerland (27% of its home-born top talent plays for other countries), France (22%), Morocco (19%).
* **Smaller and poorer countries rely more on diaspora** (both p < 0.01). Countries relying on it more have *less*
  talent than their size and wealth predict (p = 0.046): diaspora fills gaps rather than creating giants.
* **Poland is a closed system:** 6% of its talent was born abroad and 4% of its home-born talent plays for others
  (the best known being Lukas Podolski). Almost all Polish talent is developed at home.

Caveat: Transfermarkt stores one primary citizenship per player, so dual nationals appear only under that one.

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

## Roadmap

- [x] Player export and squad value per country (Transfermarkt talent layer)
- [ ] Monte Carlo simulation of the 2030 World Cup from Elo, back-tested on 2014–2026
- [x] Diaspora, coaches, selection and a causal-direction panel (deep dive)
- [ ] Age structure (young-male population) and football-popularity proxies as controls
- [ ] Football popularity proxy (e.g. registered players, search interest) as a control
- [ ] Hierarchical model with confederation random effects

## Repository layout

```
├── src/footsize/          Python package (pipeline, Elo, entities, analysis, talent, deep dive, plots, dashboard)
├── sql/                   DuckDB SQL: staging, tournaments, marts, talent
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
przewiduje model (+9 Elo, 92. miejsce na 163). Na tle Europy jest jednak gorzej, a dane o piłkarzach z Transfermarktu
pokazują dlaczego: Polska „produkuje” dokładnie tyle talentu, ile powinna (−1% względem normy europejskiej), ale
reprezentacja gra na poziomie kadry wartej 196 mln €, a nie 253 mln €, które realnie ma. Problemem nie są piłkarze,
tylko przekładanie ich jakości na wyniki.

Kolejne analizy pokazują, że to talent napędza wyniki, a nie odwrotnie: wzrost wartości kadry poprzedza wzrost Elo, a
odwrotnej zależności nie ma. Polska miała najwięcej selekcjonerów spośród regularnych uczestników turniejów (7 na 8
imprez), ale dane nie potwierdzają, że stabilność trenera pomaga. Słabe występy Polski na turniejach (6 z 8 poniżej
oczekiwań) mieszczą się w granicach pecha (p = 0,39). Polski talent jest niemal w całości „domowy”: tylko 6% wartości
kadry to piłkarze urodzeni za granicą.

---

MIT licence · Data licences as listed above
