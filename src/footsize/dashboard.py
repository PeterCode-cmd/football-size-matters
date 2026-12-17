"""Generate docs/index.html: a self-contained interactive explorer for GitHub Pages."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import DATA_PROCESSED, DOCS, REPORTS

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Does size matter in football? · Explorer</title>
<meta name="claude:search" content="Interactive explorer of how population and wealth relate to national football team strength in the 21st century. Hover a scatter plot of 206 teams, compare Elo rating histories, and sort an over-performance ranking table. A data-journalism style football analytics dashboard.">
<script src="https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js"></script>
<style>
  .viz-root{color-scheme:light;--surface:#ffffff;--surface-2:#f7f7f7;--ink:#191919;--ink-2:#666666;
    --rule:#e6e6e6;--blue:#257de0;--orange:#f47230;--aqua:#00b894;--red:#ec4647;--mid:#efefef}
  @media (prefers-color-scheme: dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
    --surface:#191919;--surface-2:#222222;--ink:#efefef;--ink-2:#9c9c9c;--rule:#333333;--blue:#338ced;
    --orange:#e76624;--aqua:#00a888;--red:#eb6263;--mid:#383838}}
  :root[data-theme="dark"] .viz-root{color-scheme:dark;--surface:#191919;--surface-2:#222222;--ink:#efefef;--ink-2:#9c9c9c;
    --rule:#333333;--blue:#338ced;--orange:#e76624;--aqua:#00a888;--red:#eb6263;--mid:#383838}
  *{box-sizing:border-box}
  body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
  .viz-root{background:var(--surface);color:var(--ink);min-height:100vh}
  main{max-width:1080px;margin:0 auto;padding:40px 20px 80px}
  h1{font-size:34px;line-height:1.15;margin:0 0 8px;letter-spacing:-.01em}
  h2{font-size:20px;margin:48px 0 4px}
  p.lead{font-size:17px;color:var(--ink-2);max-width:760px;margin:0 0 28px}
  .sub{color:var(--ink-2);font-size:14px;margin:0 0 14px}
  .tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}
  .tile{background:var(--surface-2);border-radius:10px;padding:16px 18px}
  .tile .n{font-size:34px;font-weight:700;letter-spacing:-.02em}
  .tile .l{font-size:13.5px;color:var(--ink-2);margin-top:4px;line-height:1.35}
  .chart{width:100%;height:520px}
  .controls{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:8px 0 6px;font-size:14px}
  select,input{font:inherit;background:var(--surface);color:var(--ink);border:1px solid var(--rule);
    border-radius:8px;padding:6px 10px}
  table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
  th,td{padding:7px 8px;border-bottom:1px solid var(--rule);text-align:right}
  th:nth-child(2),td:nth-child(2),th:nth-child(3),td:nth-child(3){text-align:left}
  th{cursor:pointer;color:var(--ink-2);font-weight:600;user-select:none;position:sticky;top:0;background:var(--surface)}
  .tbl{max-height:520px;overflow:auto;border:1px solid var(--rule);border-radius:10px}
  .pos{color:var(--blue)} .neg{color:var(--red)}
  tr.hl td{font-weight:700}
  footer{margin-top:56px;color:var(--ink-2);font-size:13px;line-height:1.6}
  a{color:var(--blue)}
</style>
</head>
<body class="viz-root">
<main>
  <h1>Does size matter in football?</h1>
  <p class="lead">206 national teams, every international match since 1872, Elo ratings computed from scratch.
  How much do population, land area and wealth explain about who was good in the 21st century?</p>

  <div class="tiles">
    <div class="tile"><div class="n">+__SMALL_COEF__</div><div class="l">Elo for a 10× bigger population, in countries <b>below 10M</b> people</div></div>
    <div class="tile"><div class="n">__BIG_COEF__</div><div class="l">Elo for a 10× bigger population <b>above 10M</b>: statistically zero</div></div>
    <div class="tile"><div class="n">__WC_MIN__M</div><div class="l">smallest World Cup winner since 2002 (__WC_MIN_TEAM__); Croatia (4M) reached a final</div></div>
    <div class="tile"><div class="n">#__POL_RANK__</div><div class="l">Poland in the over-performance ranking (__POL_OVER__ Elo vs expectation, of __RANKED__ countries ≥1M)</div></div>
    __TALENT_TILE__
  </div>

  <h2>Size vs strength</h2>
  <p class="sub">Hover a dot for details. Colour = over/under-performance versus what population, wealth and latitude predict.</p>
  <div class="controls"><label>Highlight <input id="find" list="teams" placeholder="type a country…"></label>
    <datalist id="teams"></datalist></div>
  <div id="scatter" class="chart" role="img" aria-label="Scatter plot of population against mean Elo rating"></div>

  <h2>Elo history</h2>
  <p class="sub">Year-end Elo rating, 2000–2026. Pick up to three countries.</p>
  <div class="controls">
    <select id="c1"></select><select id="c2"></select><select id="c3"></select>
  </div>
  <div id="history" class="chart" style="height:420px" role="img" aria-label="Line chart of Elo ratings over time"></div>

  <h2>Over-performance ranking</h2>
  <p class="sub">Actual mean Elo minus expected. Click a column to sort. Countries under 1M people are shown but not ranked (isolated regional pools inflate their Elo).</p>
  <div class="tbl"><table id="rank"><thead><tr>
    <th data-k="rank">#</th><th data-k="team">Team</th><th data-k="confederation">Conf.</th>
    <th data-k="population">Population</th><th data-k="gdp_pc">GDP/cap $</th><th data-k="elo_mean">Elo</th>
    <th data-k="elo_expected">Expected</th><th data-k="overperformance">Over/under</th></tr></thead><tbody></tbody></table></div>

  <footer>
    Method, code and caveats: <a href="https://github.com/__REPO__">github.com/__REPO__</a>.<br>
    Data: martj42/international_results (CC0), World Bank via datasets/population &amp; datasets/gdp, Our World in Data, mledoze/countries.
  </footer>
</main>
<script>
const COUNTRIES = __COUNTRIES__;
const HISTORY = __HISTORY__;
const css = n => getComputedStyle(document.body).getPropertyValue(n).trim();
const fmtPop = v => v >= 1e9 ? (v/1e9).toFixed(2)+'B' : v >= 1e6 ? (v/1e6).toFixed(1)+'M' : Math.round(v/1e3)+'k';
const layoutBase = () => ({paper_bgcolor:css('--surface'), plot_bgcolor:css('--surface'),
  font:{family:'system-ui, sans-serif', color:css('--ink-2'), size:12}, margin:{l:60,r:20,t:10,b:50},
  hoverlabel:{bgcolor:css('--surface'), bordercolor:css('--rule'), font:{color:css('--ink')}}});
const axis = (title, extra={}) => Object.assign({title:{text:title}, gridcolor:css('--rule'), zeroline:false,
  linecolor:css('--rule')}, extra);

function drawScatter(highlight){
  const d = COUNTRIES;
  const lim = 400;
  const trace = {type:'scatter', mode:'markers', x:d.map(r=>r.population), y:d.map(r=>r.elo_mean),
    text:d.map(r=>r.team),
    customdata:d.map(r=>[fmtPop(r.population), Math.round(r.gdp_pc).toLocaleString('en'), Math.round(r.elo_expected), Math.round(r.overperformance), r.confederation]),
    hovertemplate:'<b>%{text}</b> (%{customdata[4]})<br>Population %{customdata[0]} · GDP/cap $%{customdata[1]}<br>Mean Elo %{y:.0f} · expected %{customdata[2]}<br>Over/under %{customdata[3]:+}<extra></extra>',
    marker:{size:d.map(r=>r.team===highlight?16:9), color:d.map(r=>Math.max(-lim,Math.min(lim,r.overperformance))),
      cmin:-lim, cmax:lim, colorscale:[[0,css('--red')],[0.5,css('--mid')],[1,css('--blue')]],
      line:{color:d.map(r=>r.team===highlight?css('--ink'):css('--surface')), width:d.map(r=>r.team===highlight?2.5:1.5)},
      colorbar:{title:{text:'Over/under', side:'right'}, thickness:10, outlinewidth:0, tickfont:{color:css('--ink-2')}}}};
  const ann = d.filter(r => r.team===highlight).map(r => ({x:Math.log10(r.population), y:r.elo_mean, text:'<b>'+r.team+'</b>',
    showarrow:true, arrowcolor:css('--ink-2'), ax:30, ay:-30, font:{color:css('--ink')}}));
  Plotly.react('scatter', [trace], Object.assign(layoutBase(), {
    xaxis:axis('Population, average 2000–2025 (log scale)', {type:'log'}), yaxis:axis('Mean Elo 2000–2026'),
    shapes:[{type:'line', x0:1e7, x1:1e7, yref:'paper', y0:0, y1:1, line:{color:css('--ink-2'), dash:'dot', width:1}}],
    annotations:ann}), {displayModeBar:false, responsive:true});
}

function drawHistory(){
  const picks = ['c1','c2','c3'].map(id=>document.getElementById(id).value).filter(Boolean);
  const colors = [css('--blue'), css('--orange'), css('--aqua')];
  const traces = picks.map((t,i)=>({type:'scatter', mode:'lines', name:t, x:HISTORY[t].years, y:HISTORY[t].elo,
    line:{color:colors[i], width:2}, hovertemplate:'<b>'+t+'</b> %{x}: %{y:.0f}<extra></extra>'}));
  Plotly.react('history', traces, Object.assign(layoutBase(), {xaxis:axis(''), yaxis:axis('Year-end Elo'),
    hovermode:'x unified', showlegend:true, legend:{orientation:'h', y:1.1, font:{color:css('--ink')}}}),
    {displayModeBar:false, responsive:true});
}

let sortKey='overperformance', sortDir=-1;
function drawTable(highlight){
  const rows = [...COUNTRIES].sort((a,b)=>{const x=a[sortKey], y=b[sortKey];
    if (x===null) return 1; if (y===null) return -1;
    return (typeof x==='string' ? x.localeCompare(y) : x-y)*sortDir;});
  document.querySelector('#rank tbody').innerHTML = rows.map(r=>`<tr class="${r.team===highlight?'hl':''}">
    <td>${r.rank ?? '–'}</td><td>${r.team}</td><td>${r.confederation}</td><td>${fmtPop(r.population)}</td>
    <td>${Math.round(r.gdp_pc).toLocaleString('en')}</td><td>${Math.round(r.elo_mean)}</td><td>${Math.round(r.elo_expected)}</td>
    <td class="${r.overperformance>=0?'pos':'neg'}">${r.overperformance>=0?'+':''}${Math.round(r.overperformance)}</td></tr>`).join('');
}
document.querySelectorAll('#rank th').forEach(th=>th.addEventListener('click',()=>{
  const k=th.dataset.k; sortDir = (k===sortKey) ? -sortDir : (k==='team'||k==='confederation'||k==='rank' ? 1 : -1); sortKey=k;
  drawTable(document.getElementById('find').value);}));

const names = COUNTRIES.map(r=>r.team).sort();
document.getElementById('teams').innerHTML = names.map(n=>`<option value="${n}">`).join('');
const hnames = Object.keys(HISTORY).sort();
[['c1','Poland'],['c2','Croatia'],['c3','Spain']].forEach(([id,def])=>{
  const s=document.getElementById(id); s.innerHTML='<option value="">—</option>'+hnames.map(n=>`<option${n===def?' selected':''}>${n}</option>`).join('');
  s.addEventListener('change', drawHistory);});
document.getElementById('find').addEventListener('input', e=>{const v=e.target.value;
  const hit = names.includes(v) ? v : null; drawScatter(hit); drawTable(hit);});
drawScatter('Poland'); document.getElementById('find').value='Poland'; drawTable('Poland'); drawHistory();
const redraw = ()=>{drawScatter(document.getElementById('find').value); drawHistory();};
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', redraw);
new MutationObserver(redraw).observe(document.documentElement, {attributes:true, attributeFilter:['data-theme']});
</script>
</body>
</html>
"""


def _talent_tile() -> str:
    path = REPORTS / "results_talent.json"
    if not path.exists():
        return ""
    p = json.loads(path.read_text())["poland"]
    return (f'<div class="tile"><div class="n">€{p["plays_like_value_eur"]/1e6:.0f}M</div><div class="l">'
            f'Poland&rsquo;s squad is worth €{p["best26_value_eur"]/1e6:.0f}M, but since 2012 it has played like a '
            f'€{p["plays_like_value_eur"]/1e6:.0f}M squad would in Europe</div></div>')


def build(repo: str = "YOUR-USERNAME/football-size-matters") -> None:
    DOCS.mkdir(exist_ok=True)
    res = json.loads((REPORTS / "results.json").read_text())
    over = pd.read_csv(REPORTS / "overperformance.csv")
    cols = ["team", "confederation", "population", "gdp_pc", "elo_mean", "elo_expected", "overperformance", "rank"]
    countries = over[cols].replace({np.nan: None}).to_dict("records")
    for r in countries:
        if r["rank"] is not None:
            r["rank"] = int(r["rank"])

    panel = pd.read_csv(DATA_PROCESSED / "fct_team_year.csv")
    history = {t: {"years": g.year.tolist(), "elo": g.elo.round(1).tolist()}
               for t, g in panel.sort_values("year").groupby("team")}

    reg = pd.DataFrame(res["regimes"]).set_index(["regime", "variable"]).coef
    wc = pd.DataFrame(res["world_cup_finals"])
    wc_min = wc.loc[wc.winner_pop.idxmin()]
    html = (TEMPLATE
            .replace("__SMALL_COEF__", f"{reg[('small', 'log_pop')]:.0f}")
            .replace("__BIG_COEF__", f"{reg[('big', 'log_pop')]:+.0f}")
            .replace("__WC_MIN__", f"{wc_min.winner_pop/1e6:.0f}")
            .replace("__WC_MIN_TEAM__", wc_min.winner)
            .replace("__POL_RANK__", str(res["poland"]["rank"]))
            .replace("__POL_OVER__", f"{res['poland']['overperformance']:+.0f}")
            .replace("__RANKED__", str(res["poland"]["ranked_of"]))
            .replace("__TALENT_TILE__", _talent_tile())
            .replace("__REPO__", repo)
            .replace("__COUNTRIES__", json.dumps(countries, separators=(",", ":")))
            .replace("__HISTORY__", json.dumps(history, separators=(",", ":"))))
    (DOCS / "index.html").write_text(html, encoding="utf-8")
