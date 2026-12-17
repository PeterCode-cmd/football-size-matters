# Does size matter in football?

I wanted to know whether big countries are better at football, so I took every international match since 1872
(about 50,000 of them), built my own Elo rating for 206 national teams and compared their strength in the 21st century
with population, land area and wealth. Later I added player data from Transfermarkt to see *why* the patterns look the
way they do.

**[Interactive explorer](https://PeterCode-cmd.github.io/football-size-matters/)**: a world map of who plays above their size, a profile for every national team (rating history, squad value, coaches at each tournament), the main findings and a sortable ranking.

<p align="center"><img src="reports/figures/01_size_vs_elo.png" width="780" alt="Population vs mean Elo rating"></p>

## What I found

**1. Size helps, but only up to about 10 million people.** In smaller countries, ten times more people means roughly
+200 Elo points. Above 10 million, population stops mattering and money takes over. Small nations are short of
people; big nations are short of investment.

<p align="center"><img src="reports/figures/03_two_regimes.png" width="700" alt="Effect of population and wealth below and above 10M people"></p>

**2. It's really about producing players.** About two thirds of the size effect runs through the value of a country's
26 best players. Small countries produce talent roughly in proportion to their population; past 10 million, they don't.
In Europe, the market value of those 26 players explains 94% of the differences in national-team strength.

**3. Talent drives results, not the other way round.** When a country's squad gets more valuable, its rating goes up
the following year. The reverse (good results making players more expensive) barely shows up once you compare a
country with itself over time.

**4. Being good doesn't need size. Winning trophies does.** Croatia (4M people) and Uruguay play at the top level,
but every World Cup since 2002 was won by a country with more than 42 million people, and 50 of 57 continental titles
went to countries above 10 million.

**5. Small countries aren't catching up.** Despite academies, transfers and naturalisation, the gap between big and
small nations hasn't shrunk since 2000. If anything, it grew a little.

**6. Firing the coach is normal, but stability doesn't pay off.** Coaches are replaced after 78% of the worst
tournaments and 52% of the best. Teams with a new coach actually do slightly better than their rating predicts.

**7. "Choking at tournaments" is mostly luck.** Whether a team beats its rating at one tournament says nothing about
the next one.

Smaller results: South American teams play well above their size and wealth (Brazil, Uruguay, Argentina top the
list), countries where cricket dominates (Sri Lanka, Pakistan, Bangladesh) are far below, the women's game follows
the same rules as the men's, and Morocco and Algeria build their squads mostly from players born abroad.

## What about Poland?

- **Compared with the world, Poland is exactly average** for its size and wealth (+9 Elo vs expected, 92nd of 163).
- **Compared with Europe, it underachieves**, and the reason isn't a lack of players. Poland produces as much talent
  as a European country of its size and wealth should, but its squad (worth about €253M) has played like a €196M one.
  Only 14 of 46 European countries make worse use of their players.
- **Ukraine is the obvious comparison:** a similar population, a cheaper squad, and better results.
- Poland had the most coaching changes of any regular tournament team (7 coaches at 8 tournaments), but the data
  doesn't show that stability would have helped. Its poor tournament record (below expectation at 6 of 8) is within
  the range of bad luck.
- Polish talent is almost entirely homegrown: only 6% of the squad's value comes from players born abroad.

<p align="center"><img src="reports/figures/11_talent_vs_conversion.png" width="700" alt="European countries: talent production vs how well they use it"></p>

## How it works

1. **Data download.** Match results, population and GDP (World Bank, Our World in Data), country data and the
   Transfermarkt player dataset. Every file is logged with a checksum.
2. **DuckDB warehouse.** Plain SQL files clean the data, work out tournament winners from match results and build
   one table per country.
3. **Elo ratings.** Computed from scratch over every match since 1872 using the World Football Elo formula. The ratings
   are well calibrated: the favourite wins 79% of decisive competitive games.
4. **Analysis.** Regressions with robust errors, bootstrapped confidence intervals, a random forest as a check that
   doesn't assume any shape, mediation analysis and panel models with country fixed effects.
5. **Output.** 15 charts in `reports/figures/`, every number in `reports/*.json`, and the interactive page in `docs/`.

Tests (49 of them) check the Elo maths, the SQL on small made-up datasets, and the real results against an independent
World Cup database. CI reruns everything weekly.

```bash
git clone https://github.com/PeterCode-cmd/football-size-matters
cd football-size-matters
pip install -e ".[dev]"
make all    # download data, build, analyse, draw charts (a few minutes the first time)
make test
```

## Data

| Source | What I used it for |
|---|---|
| [martj42/international_results](https://github.com/martj42/international_results) | Men's and women's international results since 1872 |
| World Bank (via [datasets/population](https://github.com/datasets/population), [datasets/gdp](https://github.com/datasets/gdp)) | Population and GDP |
| [Our World in Data](https://github.com/owid/co2-data) | Filling World Bank gaps |
| [mledoze/countries](https://github.com/mledoze/countries) | Area, coordinates, ISO codes |
| [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) | Players, appearances, market values, coaches (snapshot from July 2026) |
| [jfjelstul/worldcup](https://github.com/jfjelstul/worldcup) | Only for testing my results against |

## Caveats

- These are correlations across countries. Size, money and football culture are tangled together, so I can't say
  what would happen if a country simply got bigger or richer.
- Transfermarkt market values are estimates, they favour players in European leagues, and each player is counted
  under one citizenship only.
- Pacific island teams mostly play each other, which inflates their ratings, so countries under 1 million people are
  left out of the rankings.
- The exact 10 million threshold is approximate. The data clearly shows a bend, but can't pin down exactly where it is.

The full numbers behind every claim are in [`reports/results.json`](reports/results.json),
[`results_talent.json`](reports/results_talent.json) and [`results_deepdive.json`](reports/results_deepdive.json).

MIT licence.
