"""Static site for the AI News Swarm (GitHub Pages). Standard library only, no external assets.

Input:  <site>/data/runs/<run_id>.json   (one file per swarm run, kept forever = the history)
Output: <site>/index.html                (latest run)
        <site>/runs/<run_id>.html        (one page per run, tabs per collector)
        <site>/assets/style.css, <site>/assets/app.js
        <site>/data/search.js            (search index over every run, loaded by the search bar)
        <site>/demo.html                 (the whole site in ONE self-contained file: every run, styles,
                                          search and script inlined; download it and open it anywhere)

All text from runs is untrusted web content: it is HTML-escaped here, links are limited to http(s),
and the search script builds results with textContent, never innerHTML.

Usage: python swarm/pages.py <site_dir>
"""

import hashlib
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

TITLE = "AI News Swarm"

# Content hashes for the asset links (?v=...); set by build_site before any page is written.
ASSET_VERSIONS = {"css": "0", "js": "0", "search": "0"}

# Our own diagram from docs/ (trusted, not run data). Inlined so it also works inside demo.html.
ARCH_SVG = Path(__file__).resolve().parent.parent / "docs" / "architecture.svg"


def arch_parts() -> tuple:
    """(sidebar button, pop-up dialog) for the architecture diagram; empty if the SVG is missing."""
    if not ARCH_SVG.exists():
        return "", ""
    svg = ARCH_SVG.read_text(encoding="utf-8")
    start, end = svg.find("<svg"), svg.find(">", svg.find("<svg"))
    root = re.sub(r'\s(?:width|height)="\d+"', "", svg[start:end])  # scale with the dialog
    svg = svg[:start] + root + svg[end:]
    button = '<button type="button" class="arch-btn" id="arch-btn">View the architecture</button>'
    dialog = ('<dialog id="arch" class="arch" aria-label="AI News Swarm architecture">'
              '<div class="arch-bar"><b>How the AI News Swarm works</b>'
              '<button type="button" class="arch-close">Close</button></div>'
              f'{svg}</dialog>')
    return button, dialog

COLLECTOR_LABELS = {"social_media": "Social Media", "gpu_pricing": "GPU Pricing", "stocks": "Stocks",
                    "news": "News", "video": "Video", "ai_announcements": "AI Announcements"}

ROSTER_NOTES = {
    "planned": "Planned: this collector is designed but not built yet, so the Swarmmaster doesn't call it.",
    "called": "Called in this run, but the Swarmmaster's report has no section for it. See the Checks tab.",
    "absent": "Not part of the swarm for this run.",
}


def esc(x) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def safe_url(u) -> str:
    u = (u or "").strip()
    return esc(u) if u.lower().startswith(("http://", "https://")) else "#"


def nice_time(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%b %d, %Y %H:%M UTC")
    except Exception:
        return iso or ""


def label(key: str, name: str = "") -> str:
    return COLLECTOR_LABELS.get(key) or name or key.replace("_", " ").title()


def load_runs(site: Path) -> list:
    runs = []
    for p in sorted((site / "data" / "runs").glob("*.json")):
        try:
            runs.append(json.loads(p.read_text()))
        except Exception as e:
            print(f"skipping {p.name}: {e}")
    return sorted(runs, key=lambda r: r.get("run_id", ""), reverse=True)


def anchor(collector: str, story_key: str) -> str:
    return f"{collector}--{story_key}" if story_key else ""


def domain(u) -> str:
    host = urlparse((u or "").strip()).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def citation(it: dict) -> str:
    """Source citation for every item: who published it, a link to it, and who else reported the story."""
    url = (it.get("url") or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        return '<p class="cite">Source: <span class="muted">no link was given for this item</span></p>'
    name = it.get("source") or domain(url)
    cite = (f'<p class="cite">Source: <a href="{safe_url(url)}" target="_blank" rel="noopener noreferrer">{esc(name)}</a>'
            f' <span class="mono small muted">{esc(domain(url))}</span>')
    others = [u for u in (it.get("also_seen_at") or []) if str(u).lower().startswith(("http://", "https://"))]
    if others:
        cite += "; also reported by " + ", ".join(
            f'<a href="{safe_url(u)}" target="_blank" rel="noopener noreferrer">{esc(domain(u))}</a>' for u in others)
    return cite + "</p>"


def item_card(it: dict, collector: str, idp: str = "") -> str:
    """idp prefixes the card id; demo.html holds every run in one page, so ids need the run id."""
    chips = []
    if it.get("source"):
        chips.append(f'<span class="chip">{esc(it["source"])}</span>')
    if it.get("ticker"):
        chips.append(f'<span class="chip seg mono">{esc(it["ticker"])}</span>')
    if it.get("area"):
        chips.append(f'<span class="chip">{esc(it["area"])}</span>')
    if it.get("published_at"):
        chips.append(f'<span class="chip mono">{esc(nice_time(it["published_at"]))}</span>')
    if it.get("segment"):
        chips.append(f'<span class="chip seg">{esc(it["segment"])}</span>')
    if it.get("status"):
        cls = "ok" if str(it["status"]).lower() == "confirmed" else "warn"
        chips.append(f'<span class="chip {cls}">{esc(it["status"])}</span>')
    if it.get("anthropic"):
        chips.append('<span class="chip ant">Anthropic</span>')
    price = ""
    if it.get("new_price") is not None:
        old = f'{esc(it.get("old_price"))} &rarr; ' if it.get("old_price") is not None else ""
        pct = f' ({esc(it.get("change_pct"))}%)' if it.get("change_pct") is not None else ""
        price = f'<p class="price mono">{old}{esc(it.get("new_price"))} {esc(it.get("currency") or "")}{pct}</p>'
    also_html = citation(it)
    score = it.get("score")
    return f"""
<article class="card" id="{esc(idp + anchor(collector, it.get('story_key') or ''))}">
  <div class="card-head">
    <h3><a href="{safe_url(it.get('url'))}" target="_blank" rel="noopener noreferrer">{esc(it.get('title'))}</a></h3>
    {f'<span class="score" title="Weighted score out of 100">{esc(score)}</span>' if score is not None else ''}
  </div>
  <p>{esc(it.get('summary'))}</p>
  {f'<p class="why"><span>Why it matters</span> {esc(it.get("why_it_matters"))}</p>' if it.get('why_it_matters') else ''}
  {price}
  <div class="chips">{''.join(chips)}<span class="chip mono key">{esc(it.get('story_key'))}</span></div>
  {also_html}
</article>"""


# What every run is checked against (BUILD_PLAN section 7). Shown on each run's Checks tab.
CHECKS_EXPLAINED = [
    ("At most 5 items per collector", "Swarmmaster and run_swarm.py",
     "The Swarmmaster asks a collector once to cut a longer list, then truncates; run_swarm.py re-counts every file and report section."),
    ("Full pass of every source", "run_swarm.py (from each collector's spec)",
     "Every required source must appear in the collector's sources_checked list as ok, empty or failed."),
    ("No duplicate stories", "run_swarm.py and the Swarmmaster",
     "Inside a collector, two items may not share a story_key or a link. Across collectors, the Swarmmaster removes a story two collectors both found. Similar titles only warn."),
    ("Every item usable and in the window", "run_swarm.py",
     "Each item needs a link, a story_key and a published date that is not before the window start."),
    ("Lane rules", "run_swarm.py (from each collector's spec)",
     "Social Media: at most 2 Anthropic items. GPU Pricing: at least 2 retail-card items."),
    ("Summary present", "run_swarm.py", "Each collector returns its own short summary."),
    ("Report present", "run_swarm.py", "No report.json from the Swarmmaster means nothing is published and the window stays put."),
    ("Window only moves on success", "run_swarm.py",
     "The next run starts where the last fully passing run ended, so a failed run's window is retried, never skipped."),
    ("Nothing invented, nothing worked around", "Every collector's skill",
     "Every item cites the source it was read from in that run; sites that block automated requests are skipped and reported, never bypassed."),
]


def hours_between(a: str, b: str):
    try:
        t0 = datetime.fromisoformat(a.replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(b.replace("Z", "+00:00"))
        return round((t1 - t0).total_seconds() / 3600, 1)
    except Exception:
        return None


def run_settings(run: dict, window: dict, guidance: str) -> str:
    """The parameters this run used. Runs saved before params existed show what can be derived."""
    p = run.get("params") or {}
    hrs = hours_between(window.get("start", ""), window.get("end", ""))
    mode = p.get("window_mode") or ("since the last successful run; the first run and manual runs cover the last 24 hours"
                                    if hrs else "")
    rows = [("Window", f'{nice_time(window.get("start", ""))} to {nice_time(window.get("end", ""))}'
                       + (f" ({hrs:g} hours)" if hrs is not None else "")),
            ("How the window was chosen", mode),
            ("Guidance", guidance or "none: general AI news"),
            ("Run by", p.get("run_by") or "hand (python swarm/run_swarm.py); there is no schedule")]
    if p.get("swarmmaster_model"):
        m = p["swarmmaster_model"]
        rows.append(("Swarmmaster", f'{m.get("id")}, {m.get("effort")} effort; calls every collector in parallel with the same window'))
    for key, c in (p.get("collectors") or {}).items():
        m = c.get("model") or {}
        bits = [f'{m.get("id")}, {m.get("effort")} effort']
        if c.get("required_sources"):
            bits.append("full pass of " + ", ".join(c["required_sources"]))
        if c.get("max_anthropic_items") is not None:
            bits.append(f'at most {c["max_anthropic_items"]} Anthropic items')
        for field, rule in (c.get("min_items_where") or {}).items():
            bits.append(f"at least {rule[2]} {field} items")
        rows.append((label(key, c.get("name")), "; ".join(bits)))
    if not p:
        rows.append(("Collectors", "Haiku 5.5, medium effort, each returning at most 5 items (per-collector details are saved with newer runs)"))
    rows.append(("Published to", "the gh-pages branch of the repo (GitHub Pages); every run is kept"))
    body = "".join(f"<tr><td>{esc(k)}</td><td>{esc(v)}</td></tr>" for k, v in rows if v)
    return f'<h4>Run settings</h4><table class="checks settings"><tbody>{body}</tbody></table>'


def checks_explained(run: dict) -> str:
    body = "".join(f"<tr><td>{esc(n)}</td><td>{esc(w)}</td><td>{esc(d)}</td></tr>" for n, w, d in CHECKS_EXPLAINED)
    return (f'<h4>Checks every run goes through</h4><table class="checks"><thead><tr><th>Check</th><th>Where</th>'
            f'<th>What it means</th></tr></thead><tbody>{body}</tbody></table>')


def run_body(run: dict, idp: str = "") -> str:
    rep = run.get("report") or {}
    window = rep.get("window") or run.get("window") or {}
    guidance = rep.get("guidance") if rep.get("guidance") is not None else run.get("guidance", "")
    sections = rep.get("sections") or []
    tabs, panels = [], []

    top = rep.get("top_stories") or []
    tabs.append('<button class="tab active" data-tab="top">Top stories</button>')
    panels.append(f'<section class="panel active" data-panel="top">'
                  f'<p class="lede">{esc(rep.get("headline_summary"))}</p>'
                  f'{"".join(item_card(i, "top", idp) for i in top) or "<p class=empty>No top stories in this run.</p>"}'
                  f'</section>')
    for s in sections:
        key = s.get("collector", "")
        items = s.get("items") or []
        status = s.get("status", "")
        tabs.append(f'<button class="tab" data-tab="{esc(key)}">{esc(label(key, s.get("name")))}'
                    f'<span class="count">{len(items)}</span></button>')
        notes = f'<p class="notes">{esc(s.get("notes"))}</p>' if s.get("notes") else ""
        panels.append(f'<section class="panel" data-panel="{esc(key)}">'
                      f'<div class="section-head"><span class="status {esc(status)}">{esc(status)}</span></div>'
                      f'<p class="lede">{esc(s.get("collector_summary"))}</p>{notes}'
                      f'{"".join(item_card(i, key, idp) for i in items) or "<p class=empty>Nothing new in this window.</p>"}'
                      f'</section>')
    # Every registered collector gets a tab, so the page shows the whole swarm, not only who reported.
    reported = {s.get("collector", "") for s in sections}
    for key, info in (run.get("roster") or {}).items():
        if key in reported:
            continue
        kind = "planned" if info.get("status") == "planned" else ("called" if info.get("in_run") else "absent")
        tag = "planned" if kind == "planned" else ("missing" if kind == "called" else "off")
        tabs.append(f'<button class="tab dim" data-tab="{esc(key)}">{esc(label(key, info.get("name")))}'
                    f'<span class="count off">{tag}</span></button>')
        panels.append(f'<section class="panel" data-panel="{esc(key)}">'
                      f'<div class="section-head"><span class="status">{esc(kind)}</span></div>'
                      f'<p class="empty">{esc(ROSTER_NOTES[kind])}</p></section>')

    rows = []
    for c in rep.get("checks") or []:
        ok = c.get("within_limit") and c.get("replied", True)
        rows.append(f'<tr><td>{esc(label(c.get("collector", "")))}</td><td>{esc(c.get("items_received"))}</td>'
                    f'<td class="{"ok" if ok else "bad"}">{"yes" if ok else "no"}</td><td>{esc(c.get("action"))}</td></tr>')
    for key, cc in (run.get("client_checks") or {}).items():
        res = "passed" if cc.get("passed") else "failed: " + "; ".join(cc.get("problems") or [])
        rows.append(f'<tr><td>{esc(label(key))} (runner check)</td><td></td><td class="{"ok" if cc.get("passed") else "bad"}">'
                    f'{"yes" if cc.get("passed") else "no"}</td><td>{esc(res)}</td></tr>')
    dups = rep.get("duplicates_removed") or []
    dup_html = "".join(f'<li><span class="mono">{esc(d.get("story_key"))}</span>: kept in {esc(label(d.get("kept_in", "")))}, '
                       f'removed from {esc(label(d.get("removed_from", "")))}</li>' for d in dups)
    tabs.append('<button class="tab" data-tab="checks">Checks</button>')
    panels.append(f'<section class="panel" data-panel="checks">'
                  f'<h4>Results for this run</h4><table class="checks"><thead><tr><th>Collector</th>'
                  f'<th>Items received</th><th>Within 5</th><th>Action</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
                  f'<h4>Duplicates removed across collectors</h4><ul class="dups">{dup_html or "<li>None</li>"}</ul>'
                  f'{run_settings(run, window, guidance)}{checks_explained(run)}'
                  f'<p class="mono small">Session {esc(run.get("session_id"))}</p></section>')

    guide = f'<span class="guidance">Guidance: {esc(guidance)}</span>' if guidance else '<span class="guidance muted">No guidance: general AI news</span>'
    return f"""
<header class="run-head">
  <p class="eyebrow mono">Run {esc(run.get('run_id'))}</p>
  <h1>{esc(nice_time(run.get('created_at', '')))}</h1>
  <p class="window mono">Window: {esc(nice_time(window.get('start', '')))} to {esc(nice_time(window.get('end', '')))}</p>
  {guide}
</header>
<nav class="tabs">{''.join(tabs)}</nav>
{''.join(panels)}"""


def page(title: str, body: str, runs: list, current: str, prefix: str) -> str:
    nav = []
    for r in runs:
        rid = r.get("run_id", "")
        n = sum(len(s.get("items") or []) for s in (r.get("report") or {}).get("sections") or [])
        g = (r.get("report") or {}).get("guidance") or r.get("guidance") or ""
        nav.append(f'<a class="run-link{" current" if rid == current else ""}" href="{prefix}runs/{esc(rid)}.html">'
                   f'<span class="when">{esc(nice_time(r.get("created_at", "")))}</span>'
                   f'<span class="meta mono">{n} items{" | " + esc(g[:40]) if g else ""}</span></a>')
    arch_button, arch_dialog = arch_parts()
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<link rel="stylesheet" href="{prefix}assets/style.css?v={ASSET_VERSIONS['css']}">
</head>
<body>
<div class="bg-grid"></div>
<aside class="sidebar">
  <a class="brand" href="{prefix}index.html"><span class="orb"></span><span>{TITLE}</span></a>
  <p class="tagline mono">Coordinator + collector agents, run on demand</p>
  {arch_button}
  <h2 class="side-h">All runs <span class="count">{len(runs)}</span></h2>
  <nav class="runs">{''.join(nav) or '<p class="empty">No runs yet.</p>'}</nav>
</aside>
<main>
  <div class="topbar">
    <input id="search" type="search" placeholder="Search every run: titles, summaries, sources, story keys" autocomplete="off">
    <div id="results" class="results" hidden></div>
  </div>
  {body}
  <footer class="mono small">Generated {esc(datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))} by swarm/pages.py. Items come from public sources; check links before relying on them.</footer>
</main>
{arch_dialog}
<script>window.SWARM_PREFIX = {json.dumps(prefix)};</script>
<script src="{prefix}data/search.js?v={ASSET_VERSIONS['search']}"></script>
<script src="{prefix}assets/app.js?v={ASSET_VERSIONS['js']}"></script>
</body>
</html>"""


CSS = """
:root{--bg:#07080f;--panel:rgba(18,20,38,.72);--line:rgba(140,150,255,.16);--text:#e7e9ff;--muted:#9aa0c7;
--a1:#8b5cf6;--a2:#22d3ee;--a3:#f472b6;--ok:#34d399;--warn:#fbbf24;--bad:#f87171;--r:14px}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Inter,Roboto,sans-serif}
a{color:inherit}.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}.small{font-size:12px}.muted{color:var(--muted)}
.bg-grid{position:fixed;inset:0;z-index:-1;background:
radial-gradient(60rem 30rem at 80% -10%,rgba(139,92,246,.25),transparent 60%),
radial-gradient(50rem 30rem at -10% 110%,rgba(34,211,238,.18),transparent 60%),
linear-gradient(var(--line) 1px,transparent 1px) 0 0/40px 40px,linear-gradient(90deg,var(--line) 1px,transparent 1px) 0 0/40px 40px;
mask-image:radial-gradient(ellipse at center,#000 55%,transparent 100%)}
.sidebar{position:fixed;top:0;left:0;bottom:0;width:290px;padding:22px 16px;border-right:1px solid var(--line);
background:rgba(10,11,22,.85);backdrop-filter:blur(12px);overflow-y:auto}
.brand{display:flex;gap:10px;align-items:center;text-decoration:none;font-weight:700;font-size:19px;letter-spacing:.3px}
.orb{width:22px;height:22px;border-radius:50%;background:conic-gradient(from 180deg,var(--a1),var(--a2),var(--a3),var(--a1));
box-shadow:0 0 18px rgba(139,92,246,.8);animation:spin 8s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}
.tagline{color:var(--muted);font-size:11.5px;margin:6px 0 20px}
.side-h{font-size:12px;text-transform:uppercase;letter-spacing:.14em;color:var(--muted);display:flex;justify-content:space-between}
.runs{display:flex;flex-direction:column;gap:6px}
.run-link{display:block;padding:10px 12px;border-radius:10px;border:1px solid transparent;text-decoration:none}
.run-link:hover{border-color:var(--line);background:rgba(139,92,246,.08)}
.run-link.current{border-color:rgba(139,92,246,.6);background:linear-gradient(90deg,rgba(139,92,246,.18),rgba(34,211,238,.06))}
.run-link .when{display:block;font-weight:600;font-size:13.5px}.run-link .meta{display:block;color:var(--muted);font-size:11.5px}
main{margin-left:290px;padding:22px 36px 60px;max-width:1180px}
.topbar{position:sticky;top:0;z-index:5;padding:10px 0 16px;background:linear-gradient(var(--bg) 70%,transparent)}
#search{width:100%;padding:13px 16px;border-radius:12px;border:1px solid var(--line);background:var(--panel);color:var(--text);
font-size:15px;outline:none;box-shadow:0 0 0 0 rgba(139,92,246,0);transition:box-shadow .2s}
#search:focus{box-shadow:0 0 0 3px rgba(139,92,246,.35)}
.results{margin-top:8px;max-height:60vh;overflow:auto;border:1px solid var(--line);border-radius:12px;background:rgba(12,13,26,.97)}
.result{display:block;padding:11px 14px;border-bottom:1px solid var(--line);text-decoration:none}.result:hover{background:rgba(34,211,238,.07)}
.result b{display:block}.result span{color:var(--muted);font-size:12px}
.eyebrow{color:var(--a2);font-size:12px;letter-spacing:.12em;text-transform:uppercase;margin:8px 0 0}
h1{margin:4px 0 6px;font-size:30px;background:linear-gradient(90deg,#fff,#c4b5fd 45%,#67e8f9);-webkit-background-clip:text;background-clip:text;color:transparent}
.window{color:var(--muted);font-size:12.5px;margin:0 0 10px}
.guidance{display:inline-block;padding:5px 12px;border-radius:999px;border:1px solid rgba(244,114,182,.45);background:rgba(244,114,182,.1);font-size:13px}
.guidance.muted{border-color:var(--line);background:transparent}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:22px 0 16px;border-bottom:1px solid var(--line);padding-bottom:10px}
.tab{cursor:pointer;padding:8px 14px;border-radius:10px;border:1px solid var(--line);background:transparent;color:var(--muted);font-size:14px}
.tab.active,.tab:hover{color:var(--text);border-color:rgba(139,92,246,.6);background:rgba(139,92,246,.14)}
.count{margin-left:8px;padding:0 7px;border-radius:999px;background:rgba(34,211,238,.15);color:var(--a2);font-size:11.5px}
.panel{display:none}.panel.active{display:block}
.lede{font-size:16px;color:#d6d9ff;margin:6px 0 18px;max-width:900px}.notes{color:var(--warn)}
.card{position:relative;margin:0 0 14px;padding:18px 20px;border-radius:var(--r);background:var(--panel);border:1px solid var(--line);
backdrop-filter:blur(8px);transition:transform .15s,border-color .15s}
.card:hover{transform:translateY(-2px);border-color:rgba(139,92,246,.55)}
.card:target{border-color:var(--a2);box-shadow:0 0 0 2px rgba(34,211,238,.35)}
.card-head{display:flex;justify-content:space-between;gap:16px;align-items:flex-start}
.card h3{margin:0 0 6px;font-size:17px}.card h3 a{text-decoration:none}.card h3 a:hover{color:var(--a2)}
.card p{margin:6px 0}.why span{color:var(--a3);font-weight:600;margin-right:6px}.price{color:var(--a2)}
.score{flex:none;min-width:44px;text-align:center;padding:4px 8px;border-radius:10px;font-weight:700;
background:linear-gradient(135deg,var(--a1),var(--a2));color:#0b0b17}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.chip{padding:2px 9px;border-radius:999px;border:1px solid var(--line);font-size:11.5px;color:var(--muted)}
.chip.ok{color:var(--ok);border-color:rgba(52,211,153,.4)}.chip.warn{color:var(--warn);border-color:rgba(251,191,36,.4)}
.chip.ant{color:#fdba74;border-color:rgba(253,186,116,.45)}.chip.seg{color:var(--a2)}.chip.key{opacity:.7}
.also{font-size:12.5px;color:var(--muted)}.also a{color:var(--a2);margin-right:4px}
.section-head{margin-bottom:4px}.status{font-size:12px;padding:2px 10px;border-radius:999px;border:1px solid var(--line)}
.status.ok{color:var(--ok)}.status.failed,.status.truncated{color:var(--bad)}.status.corrected{color:var(--warn)}
table.checks{width:100%;border-collapse:collapse;background:var(--panel);border-radius:var(--r);overflow:hidden}
.checks th,.checks td{padding:10px 12px;border-bottom:1px solid var(--line);text-align:left;font-size:14px}
.checks td.ok{color:var(--ok)}.checks td.bad{color:var(--bad)}.dups{color:var(--muted)}
.empty{color:var(--muted)}footer{margin-top:40px;color:var(--muted)}
@media(max-width:860px){.sidebar{position:static;width:auto;border-right:0;border-bottom:1px solid var(--line)}main{margin-left:0;padding:16px}}
.cite{font-size:13px;color:var(--muted);margin-top:8px}.cite a{color:var(--a2)}
.panel h4{margin:22px 0 8px;color:#d6d9ff}.settings td:first-child{width:230px;color:var(--muted)}
.tab.dim{opacity:.62}.count.off{background:rgba(154,160,199,.14);color:var(--muted)}
.arch-btn{display:block;width:100%;margin:0 0 20px;padding:9px 12px;border-radius:10px;cursor:pointer;color:var(--text);
font-size:13.5px;border:1px solid rgba(139,92,246,.6);background:linear-gradient(90deg,rgba(139,92,246,.22),rgba(34,211,238,.12))}
.arch-btn:hover{box-shadow:0 0 16px rgba(139,92,246,.5)}
dialog.arch{width:min(1220px,96vw);max-height:94vh;padding:0;border:1px solid var(--line);border-radius:16px;background:#07080f;color:var(--text);overflow:auto}
dialog.arch::backdrop{background:rgba(3,3,10,.78);backdrop-filter:blur(3px)}
.arch-bar{position:sticky;top:0;z-index:1;display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 16px;
background:rgba(10,11,22,.96);border-bottom:1px solid var(--line)}
.arch-close{cursor:pointer;padding:6px 12px;border-radius:8px;border:1px solid var(--line);background:transparent;color:var(--text)}
.arch-close:hover{border-color:rgba(139,92,246,.6)}
dialog.arch svg{display:block;width:100%;height:auto}
.demo-banner{margin:0 0 12px;padding:8px 12px;border:1px solid var(--line);border-radius:10px;font-size:12.5px;color:var(--muted)}
"""

JS = r"""
(function(){
  document.querySelectorAll('.tab').forEach(function(t){
    t.addEventListener('click',function(){
      var root=t.closest('.run-view')||document;  // demo.html holds several runs; tabs act on their own run
      root.querySelectorAll('.tab').forEach(function(x){x.classList.remove('active');});
      root.querySelectorAll('.panel').forEach(function(x){x.classList.remove('active');});
      t.classList.add('active');
      var p=root.querySelector('.panel[data-panel="'+t.getAttribute('data-tab')+'"]');
      if(p){p.classList.add('active');}
    });
  });
  // Open the tab that holds a linked story (#story_key)
  if(location.hash){
    var target=document.getElementById(decodeURIComponent(location.hash.slice(1)));
    var panel=target&&target.closest('.panel');
    if(panel){var tab=document.querySelector('.tab[data-tab="'+panel.getAttribute('data-panel')+'"]');if(tab){tab.click();}target.scrollIntoView();}
  }
  var input=document.getElementById('search'),box=document.getElementById('results');
  var index=window.SWARM_INDEX||[],prefix=window.SWARM_PREFIX||'';
  input.addEventListener('input',function(){
    var q=input.value.trim().toLowerCase();
    while(box.firstChild){box.removeChild(box.firstChild);}
    if(q.length<2){box.hidden=true;return;}
    var terms=q.split(/\s+/),hits=index.filter(function(e){return terms.every(function(w){return e.text.indexOf(w)>=0;});}).slice(0,60);
    if(!hits.length){var none=document.createElement('div');none.className='result';none.textContent='No matches in any run.';box.appendChild(none);}
    hits.forEach(function(e){
      var a=document.createElement('a');a.className='result';
      a.href=window.SWARM_DEMO?'#'+encodeURIComponent(e.run_id+'~'+(e.anchor||'')):prefix+'runs/'+e.run_id+'.html#'+encodeURIComponent(e.anchor||'');
      var b=document.createElement('b');b.textContent=e.title;var s=document.createElement('span');
      s.textContent=e.run_label+' | '+e.collector+(e.source?' | '+e.source:'')+(e.score!=null?' | score '+e.score:'');
      a.appendChild(b);a.appendChild(s);box.appendChild(a);
    });
    box.hidden=false;
  });
  // Architecture diagram pop-up: the sidebar button opens it; Close, Esc or a click outside closes it.
  var ab=document.getElementById('arch-btn'),ad=document.getElementById('arch');
  if(ab&&ad){
    ab.addEventListener('click',function(){if(ad.showModal){ad.showModal();}else{ad.setAttribute('open','');}});
    ad.addEventListener('click',function(ev){if(ev.target===ad||(ev.target.closest&&ev.target.closest('.arch-close'))){if(ad.close){ad.close();}else{ad.removeAttribute('open');}}});
  }
  document.addEventListener('keydown',function(ev){if(ev.key==='/'&&document.activeElement!==input&&!(ad&&ad.open)){ev.preventDefault();input.focus();}
    if(ev.key==='Escape'){box.hidden=true;}});
})();
"""


DEMO_JS = r"""
(function(){
  // demo.html: every run is in this one page; links switch runs and open the story's tab in script,
  // so nothing depends on other files or on URL navigation (some viewers block it for local files).
  var box=document.getElementById('results');
  function showRun(id){
    document.querySelectorAll('.run-view').forEach(function(v){v.hidden=v.getAttribute('data-run')!==id;});
    document.querySelectorAll('.run-link').forEach(function(a){a.classList.toggle('current',a.getAttribute('data-run')===id);});
  }
  function go(h){
    box.hidden=true;
    var rid=h.split('~')[0],t=document.getElementById(h);
    if(document.querySelector('.run-view[data-run="'+rid+'"]')){showRun(rid);}
    if(t){var p=t.closest('.panel'),root=t.closest('.run-view');
      if(p&&root){var b=root.querySelector('.tab[data-tab="'+p.getAttribute('data-panel')+'"]');if(b){b.click();}}
      t.scrollIntoView();}
    else{window.scrollTo(0,0);}
  }
  document.addEventListener('click',function(ev){
    var a=ev.target.closest&&ev.target.closest('a[href^="#"]');if(!a){return;}
    ev.preventDefault();
    go(a.getAttribute('data-run')||decodeURIComponent(a.getAttribute('href').slice(1)));
  });
  if(location.hash){go(decodeURIComponent(location.hash.slice(1)));}
})();
"""


def inline_js(text: str) -> str:
    """Safe inside an inline <script>: no '</' can close the tag early (run text is untrusted)."""
    return text.replace("</", "<\\/")


def demo_page(runs: list, index: list) -> str:
    """The whole site in ONE file: every run (newest shown first), styles, search and script inlined."""
    latest = runs[0].get("run_id", "") if runs else ""
    nav, views = [], []
    for i, r in enumerate(runs):
        rid = r.get("run_id", "")
        n = sum(len(s.get("items") or []) for s in (r.get("report") or {}).get("sections") or [])
        g = (r.get("report") or {}).get("guidance") or r.get("guidance") or ""
        nav.append(f'<a class="run-link{" current" if i == 0 else ""}" href="#" data-run="{esc(rid)}">'
                   f'<span class="when">{esc(nice_time(r.get("created_at", "")))}</span>'
                   f'<span class="meta mono">{n} items{" | " + esc(g[:40]) if g else ""}</span></a>')
        views.append(f'<div class="run-view" data-run="{esc(rid)}"{"" if i == 0 else " hidden"}>{run_body(r, rid + "~")}</div>')
    body = "".join(views) or '<header class="run-head"><h1>No runs yet</h1></header>'
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    arch_button, arch_dialog = arch_parts()
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{TITLE} (demo, {len(runs)} run{"" if len(runs) == 1 else "s"})</title>
<style>{CSS}</style>
</head>
<body>
<div class="bg-grid"></div>
<aside class="sidebar">
  <a class="brand" href="#" data-run="{esc(latest)}"><span class="orb"></span><span>{TITLE}</span></a>
  <p class="tagline mono">Coordinator + collector agents, run on demand</p>
  {arch_button}
  <h2 class="side-h">All runs <span class="count">{len(runs)}</span></h2>
  <nav class="runs">{''.join(nav) or '<p class="empty">No runs yet.</p>'}</nav>
</aside>
<main>
  <p class="demo-banner mono">demo.html: the whole AI News Swarm site in one file. Open it in any browser; nothing else to load.</p>
  <div class="topbar">
    <input id="search" type="search" placeholder="Search every run: titles, summaries, sources, story keys" autocomplete="off">
    <div id="results" class="results" hidden></div>
  </div>
  {body}
  <footer class="mono small">Generated {esc(stamp)} by swarm/pages.py. Items come from public sources; check links before relying on them.</footer>
</main>
{arch_dialog}
<script>window.SWARM_DEMO = true; window.SWARM_PREFIX = ""; window.SWARM_INDEX = {inline_js(json.dumps(index, ensure_ascii=True))};</script>
<script>{inline_js(JS)}</script>
<script>{inline_js(DEMO_JS)}</script>
</body>
</html>"""


def content_version(text: str) -> str:
    """Short hash of a file's content, added to its link (?v=...) so a changed file is never served from an
    old browser cache. GitHub Pages lets browsers keep each file for 10 minutes, so without this a new page
    can run next to an old cached app.js (e.g. a new button with no script behind it)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]


def build_site(site: Path) -> list:
    runs = load_runs(site)
    (site / "assets").mkdir(parents=True, exist_ok=True)
    (site / "runs").mkdir(parents=True, exist_ok=True)
    (site / "data").mkdir(exist_ok=True)
    (site / "assets" / "style.css").write_text(CSS)
    (site / "assets" / "app.js").write_text(JS)
    (site / ".nojekyll").write_text("")
    index = []
    for r in runs:
        rid = r.get("run_id", "")
        rl = nice_time(r.get("created_at", ""))
        for s in (r.get("report") or {}).get("sections") or []:
            for it in s.get("items") or []:
                text = " ".join(str(it.get(k) or "") for k in ("title", "summary", "source", "story_key", "why_it_matters", "product"))
                index.append({"run_id": rid, "run_label": rl, "collector": label(s.get("collector", ""), s.get("name")),
                              "anchor": anchor(s.get("collector", ""), it.get("story_key") or ""), "title": it.get("title") or "", "source": it.get("source") or "",
                              "score": it.get("score"), "text": (text + " " + rl + " " + s.get("collector", "")).lower()})
    search_js = "window.SWARM_INDEX = " + json.dumps(index, ensure_ascii=True) + ";\n"
    (site / "data" / "search.js").write_text(search_js)
    ASSET_VERSIONS.update(css=content_version(CSS), js=content_version(JS), search=content_version(search_js))
    for r in runs:
        rid = r.get("run_id", "")
        rl = nice_time(r.get("created_at", ""))
        (site / "runs" / f"{rid}.html").write_text(page(f"{TITLE}: {rl}", run_body(r), runs, rid, "../"))
    if runs:
        body = run_body(runs[0])
        current = runs[0].get("run_id", "")
    else:
        body, current = '<header class="run-head"><h1>No runs yet</h1><p class="lede">Run python swarm/run_swarm.py to gather the news.</p></header>', ""
    (site / "index.html").write_text(page(TITLE, body, runs, current, ""))
    (site / "demo.html").write_text(demo_page(runs, index))
    return runs


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "site")
    built = build_site(target)
    print(f"Built {len(built)} run page(s) in {target}")
