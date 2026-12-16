# AI News Swarm

An **AI news reporter built as a swarm of Claude agents**, made by our table at the Anthropic Partner Basecamp (NYC, December 2026), Specialist Swarm track.

Run it by hand whenever you want the latest AI news. A **Swarmmaster** coordinator calls a set of small, focused **collector** agents in parallel. Each collector checks every one of its sources, scores what it finds and returns only its **5 best items** with a short summary. The Swarmmaster checks what came back, removes stories two collectors both found, picks the top stories, and the run is published to our **GitHub Pages news site**, which keeps every past run with search and a sidebar.

- **Site:** https://dev-mithilesh.github.io/https-github.com-dev-mithilesh-anthropicBasecampNYC26/ (live once Pages is switched on; see [`DEPLOY.md`](DEPLOY.md)). For a demo without Pages, download `demo.html` from the latest release (or the `gh-pages` branch) and open it: the whole site in one file
- **Full plan:** [`BUILD_PLAN.md`](BUILD_PLAN.md), the single source of truth for goal, design, checks, owners, decisions and open questions
- **What's left:** [`TODO.md`](TODO.md), open actions against the build plan
- **Releases:** https://github.com/dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26/releases, one per milestone of the build, each linking what it added

## How it works

![AI News Swarm architecture: run_swarm.py starts the Swarmmaster, which calls the Social Media, Video, Stocks and News collectors in parallel (GPU Pricing planned); each returns its top 5, the results are checked twice and published to the GitHub Pages site and demo.html](docs/architecture.svg)

The diagram source is [`docs/architecture.svg`](docs/architecture.svg).

| Part | Status | What it does |
|---|---|---|
| Swarmmaster (`swarm/`) | Beta | Calls every collector in parallel, checks each returns at most 5 items, removes cross-collector duplicates, writes the report |
| Social Media Collector | Beta, the reference build | Top AI general news people are discussing (Hacker News, Lobsters, web search for X, Reddit and LinkedIn chatter) plus Anthropic's official announcements, at most 2 of them |
| Video Collector | Beta | Top AI topics from 29 vetted AI YouTube channels (public RSS feeds), at most one video per channel; built by Kevin |
| GPU Pricing Collector | Beta | Retail graphics cards with 16 to 32 GB of VRAM (consumer NVIDIA) and cloud GPU rental prices (AWS, SkyPilot catalog, Vast.ai); at least 2 of 5 items retail. Reports current prices as baseline items until price history is wired |
| Stocks Collector | Beta, wraps the team skill | AI stock moves with their causes and market-moving AI industry news, from Mithilesh's `skills/stocks-collector/` (price script plus themed searches). News only: no buy or sell picks |
| News Collector | Beta, wraps the team skill | Source-backed AI news: model releases, research, open source, industry and policy, from `skills/news-collector/` (pavan4awsus-debug) |
| News site (`swarm/pages.py`) | Beta | One page per run, full run history, search, sidebar, dark AI theme; a tab for every collector (ones not in a run say why); `demo.html` is the whole site in one file |

## Run it

Use WSL or Linux, with your own Basecamp key. Never commit it: `.env` is git-ignored.

```bash
pip install -r requirements.txt
cp .env.example .env 2>/dev/null; nano .env      # ANTHROPIC_API_KEY=...
set -a; source .env; set +a
python swarm/run_swarm.py                        # asks one optional question, then runs hands-off
```

- `python swarm/run_swarm.py "focus on AI regulation"` steers the news with guidance and asks nothing.
- `python swarm/run_swarm.py --yes` gathers general AI news with no questions.
- `--no-publish` runs and prints without updating the site; `--hours 12` sets the window. By default the window runs from the last successful run, and the first run covers 24 hours.
- Test one collector on its own with `python collectors/run_collector.py social_media`, or test how the Swarmmaster calls it with `python collectors/test_coordinator_call.py social_media`.

## Repo layout

| Path | What |
|---|---|
| `swarm/` | Swarmmaster agent, the run command, the site generator |
| `collectors/` | One spec per collector, the registry, the runner and checks, a coordinator-call test, plans, and sample outputs |
| `skills/<name>-collector/` | Each collector's skill: sources, de-duplication, weighting, output |
| `BUILD_PLAN.md` | The plan |
| `DEPLOY.md` | Switching on GitHub Pages (repo admin, once) |
| `archive/` | Dated copies of replaced docs |
| `setup_environment.py`, `create_*.py`, `upload_skills.py`, `run_deal_desk.py`, `stretch_*`, `scenario-cards.md`, `synthetic-data/`, `skills/pricing-playbook` and the other Deal Desk skills | The track's original starter template (Deal Desk). Kept untouched for reference; our build doesn't use them |

## Built on the starter template's method, not its scenario

The repo began as the track's **Specialist Swarm starter**: a coordinator plus specialists with one skill each, wired for an RFP "Deal Desk". The original instructions are archived as [`archive/README_starter-template_2026-12-16.md`](archive/README_starter-template_2026-12-16.md).

We built our own goal on it, a news swarm, but kept the template's process and guardrails:

- A coordinator plus focused specialists, each with one skill.
- Skills are attached before the coordinator is created, because the coordinator pins agent versions; ours is re-saved on every run.
- Setup is safe to re-run.
- Deliverables come only from `/mnt/session/outputs/`.
- Every output is verified rather than assumed.
- Sample data keeps the demo working.
- The parallel fan-out is what the demo shows.

`BUILD_PLAN.md` section 9 maps each guardrail to how we keep it.

## Team rules

- Work on a branch and open a pull request; don't push to `main`. The run command only pushes run pages to the `gh-pages` branch.
- Never commit keys or per-person agent ID files (all git-ignored). Each of us provisions our own agents with our own Basecamp key.
- New collector: follow "Adding a collector" in `BUILD_PLAN.md` section 8.
