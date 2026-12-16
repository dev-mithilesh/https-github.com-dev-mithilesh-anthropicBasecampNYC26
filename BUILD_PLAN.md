# Build plan: AI News Swarm

**Status (2026-12-16):** working build. The Swarmmaster coordinator and the Social Media Collector (beta) run end to end; the GPU Pricing Collector is planned; the Stocks Collector skill is in progress. This file is the single, complete plan. The original primer and the starter template's design are kept only as appendices at the end.

**Repo:** `dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26`. **Track:** Anthropic Partner Basecamp, Specialist Swarm.

## Contents

1. [Goal](#1-goal)
2. [How it works](#2-how-it-works)
3. [Running it](#3-running-it)
4. [Collector method](#4-collector-method)
5. [Swarmmaster design](#5-swarmmaster-design)
6. [The news site](#6-the-news-site)
7. [Checks](#7-checks)
8. [Collectors and owners](#8-collectors-and-owners)
9. [Template guardrails we keep](#9-template-guardrails-we-keep)
10. [Decisions](#10-decisions)
11. [Open questions](#11-open-questions)
12. [Working together](#12-working-together)
13. [Appendix A: original primer](#appendix-a-original-primer)
14. [Appendix B: original starter template design](#appendix-b-original-starter-template-design)

## 1. Goal

An **AI news reporter**, run by hand whenever someone wants the latest AI news. One request in, one report out:

- A **Swarmmaster** coordinator calls a set of small **collector** agents, each focused on one kind of source.
- Each collector returns only its **5 best weighted items** from the window, with its own short summary.
- The Swarmmaster checks what came back, removes stories that two collectors both reported, picks the top stories and writes one report.
- The report is published as a new run page on the team's **GitHub Pages news site**, which keeps every past run, has a search bar and a sidebar, and is printed in the terminal.

The window is everything since the last successful run; the first run covers the last 24 hours.

## 2. How it works

![AI News Swarm architecture diagram](docs/architecture.svg)

```
person --(one input: optional guidance)--> swarm/run_swarm.py
                                              |  provisions agents, starts one session
                                              v
                                      Swarmmaster (coordinator agent)
        +---------------+---------------+---------------+---------------+---------------+
        v               v               v               v               v               v
  Social Media        Video           Stocks           News        GPU Pricing    (more collectors)
     (beta)           (beta)      (beta, wrapper)  (beta, wrapper)    (beta)
        +---------- each writes /mnt/session/outputs/<key>.json -----------+
                                              |  Swarmmaster checks, de-duplicates, writes report.json
                                              v
         run_swarm.py re-checks, publishes to gh-pages (site + demo.html), prints the news
```

- Everything runs on **Claude Managed Agents**. The Swarmmaster lists the collectors in its roster (`multiagent_20261001`, predefined agents only, no inline agents, no workflow runs) and delegates to all of them in parallel in one turn.
- Agents in one session share a filesystem, so the Swarmmaster reads each collector's JSON file directly.
- Code layout:

| Path | What |
|---|---|
| `swarm/run_swarm.py` | The one command to run the swarm |
| `swarm/swarmmaster.py` | The coordinator agent: prompt, report shape, roster config |
| `swarm/pages.py` | Builds the static news site, including `demo.html` (the whole site in one file) |
| `docs/architecture.svg` | The architecture diagram above |
| `collectors/<key>.py` | One spec per collector: name, description, model, prompt, tools, required sources, limits |
| `skills/<key>-collector/SKILL.md` | How each collector collects: sources, de-duplication, weighting, output |
| `collectors/registry.py` | Which collectors exist, the call contract, the coordinator roster |
| `collectors/run_collector.py` | Builds and test-runs one collector on its own; holds the output checks |
| `collectors/test_coordinator_call.py` | Proves a collector answers a coordinator's call correctly |
| `collectors/plans/` | Plans for collectors not built yet |

## 3. Running it

Run from the repo root in WSL, with your own Basecamp key in a local `.env` (git-ignored) or loaded into the shell:

```bash
pip install -r requirements.txt
set -a; source .env; set +a
python swarm/run_swarm.py
```

- **One input, then hands-off.** With no arguments it asks one question, "Guidance (optional)". Press Enter for general AI news, or type what to focus on. It never asks anything else.
- **Guidance up front:** `python swarm/run_swarm.py "focus on AI regulation and open-weight models"`.
- **No questions at all:** `python swarm/run_swarm.py --yes`.
- **Test without publishing:** add `--no-publish`. **Other window:** `--hours 12`.
- Each run: provisions or reuses the agents, runs the Swarmmaster session, downloads and re-checks everything, publishes a new run page to the site, and prints the news.
- One collector on its own: `python collectors/run_collector.py social_media`. Coordinator call test: `python collectors/test_coordinator_call.py social_media`.

## 4. Collector method

Every collector follows the same method. The Social Media Collector is the **first build prototype (beta)** and the reference; the others reuse the method with different subjects and intake parameters (sources, weighting, caps), and the method may change after team review.

- **Minimal agent, knowledge in the skill.** The spec holds a short prompt, the model and tools; the skill holds sources, rules and the output shape.
- **Model:** Claude Haiku 5.5 at medium effort with reasoning, `{"id": "claude-haiku-5-5", "effort": "medium"}`. Sonnet 5.5 only if a collector really needs more judgment.
- **Call contract** (the same for every collector; the full text is `CALL_CONTRACT` in `collectors/registry.py`):
  - `WINDOW_START`, `WINDOW_END` (UTC), `OUTPUT_PATH`, and an optional one-line `GUIDANCE`.
  - Guidance steers extra searches and tie-breaks; it never overrides the window, the full pass, the 5-item limit or any lane minimum or cap.
  - With no window, the collector uses the sandbox clock (never memory) and marks `window_defaulted`.
  - The reply is `Wrote <OUTPUT_PATH>` plus the same JSON in one json code block.
- **Full pass every time:** every source in the skill is checked on every run, whoever calls the collector. `sources_checked` lists each one as `ok`, `empty` or `failed`.
- **De-duplicate by story, not by link:** one real-world event is one item. The primary source is the link, other links go in `also_seen_at`, and each item has a `story_key` (an `org-event` slug). Titles are specific (product and what happened).
- **Weighted, at most 5:** every candidate story is scored out of 100 with the skill's weighting; only the best 5 are returned, fewer if fewer qualify, never padded.
- **Own summary:** a 2 to 3 sentence `collector_summary`.
- **Description for the coordinator:** each agent has a `description` saying what it covers and what to send it; the coordinator picks roster members by name and description.
- **Output shape:**

```json
{
  "collector": "<key>",
  "window": {"start": "...", "end": "..."},
  "window_defaulted": false,
  "guidance": "",
  "collector_summary": "...",
  "candidates_considered": 0,
  "items": [{"story_key": "", "title": "", "summary": "", "url": "", "source": "", "published_at": "",
             "score": 0, "score_breakdown": {}, "why_it_matters": "", "also_seen_at": []}],
  "sources_checked": [{"source": "", "status": "ok | failed | empty", "items_in_window": 0}]
}
```

## 5. Swarmmaster design

- **Run by hand only.** No schedule. `swarm/run_swarm.py` is the entry point.
- **One input.** The run message carries the window, the optional guidance and the list of collectors. The Swarmmaster never asks the person anything back. With no guidance it gathers general AI news; with guidance it passes it to every collector and favors matching stories when picking the top stories.
- **Model:** Claude Opus 5.5 at medium effort (starting choice; see open questions). Web tools are off: news only comes from collectors.
- **Procedure:**
  1. Call every collector in one turn, in parallel, with the call contract.
  2. Wait for every reply.
  3. **Check each collector:** read its JSON file and count its items. More than 5, or a missing or broken file, gets one follow-up asking for the top 5 only. Still wrong: keep its 5 highest-scoring items (`truncated`). No file at all: `failed`. Every collector is recorded in `checks` with `items_received` and the action taken.
  4. **Remove duplicates across collectors** (same `story_key`, same link, or clearly the same event): keep the story where it scored higher; record it in `duplicates_removed`.
  5. Pick up to 5 `top_stories`, write a 3 to 4 sentence `headline_summary`.
  6. Write `/mnt/session/outputs/report.json` and reply with the headline and top stories.
- **Report shape:** `window`, `guidance`, `headline_summary`, `top_stories` (at most 5), `sections` (one per collector, at most 5 items each, with status `ok`, `corrected`, `truncated` or `failed`), `checks`, `duplicates_removed`. The exact shape is `REPORT_SHAPE` in `swarm/swarmmaster.py`.
- **Re-saved every run** so its roster pins each collector's latest version.
- **Window:** from the end of the last successful run to now (first run: 24 hours). A run with a failed check is still published, but doesn't move the window.

## 6. The news site

- **GitHub Pages**, served from the `gh-pages` branch. `swarm/run_swarm.py` keeps a git worktree of that branch in `.swarm-site/` (git-ignored), adds the run, rebuilds the site and pushes.
- **History:** every run is stored as `data/runs/<run_id>.json` on `gh-pages` and never deleted, so the history travels with the repo.
- **Pages:**
  - `index.html` shows the latest run.
  - `runs/<run_id>.html` is one page per run, with tabs: Top stories, one tab per collector, and Checks. Every registered collector gets a tab: one that wasn't in a run says why (planned, not called, or called but missing from the report). This needs the `roster` field that `run_swarm.py` saves with each run, so older runs show only the collectors that reported.
  - `demo.html` is the whole site in one self-contained file (every run, styles, search and script inlined). Download it and open it anywhere, no Pages needed; it is attached to the releases as the demo.
- **Sources cited:** every item shows "Source:" with the publisher, a link to the article and its web address, plus any other outlets that reported the same story.
- **Checks tab:** the results for the run, the cross-collector duplicates removed, the run's settings (window and how it was chosen, guidance, models, each collector's required sources and lane rules) and the list of checks every run goes through.
- **Remaining work:** see [`TODO.md`](TODO.md).
- **Architecture pop-up:** a "View the architecture" button at the top of the sidebar opens `docs/architecture.svg` in a pop-up (inlined, so it works in `demo.html` too); Close, Esc or a click outside closes it.
- **Navigation:** a sidebar lists every run (newest first, with item count and guidance), and a search bar searches every item of every run (title, summary, source, story key). Results link straight to the story on its run page. Press `/` to search.
- **Look:** dark AI theme (violet and cyan glow, grid background, glass cards, score badges, source and status chips). There are no external fonts, scripts or trackers.
- **Safety:** all text comes from public web sources, so the site escapes it, allows only http(s) links, and builds search results without `innerHTML`.
- **Setup (repo admin, once):** Settings > Pages > Source: Deploy from a branch > `gh-pages` / root. Then set the repo's website to the Pages URL, `https://dev-mithilesh.github.io/https-github.com-dev-mithilesh-anthropicBasecampNYC26/`.

## 7. Checks

| Check | Where | Fails when |
|---|---|---|
| At most 5 items per collector | Swarmmaster and `run_swarm.py` | More than 5 in a collector's file or report section |
| Full pass | `run_collector.py` (from the spec's `required_sources`) | A required source is missing from `sources_checked` |
| No duplicate stories | `run_collector.py` | Two items share a `story_key` or a link (similar titles only warn) |
| Every item usable | `run_collector.py` | Missing URL, `story_key` or `published_at`, or a date before the window |
| Lane limits | `run_collector.py` (from the spec) | Social: more than 2 Anthropic items. GPU: fewer than 2 retail items |
| Summary present | `run_collector.py` | No `collector_summary` |
| Coordinator call | `test_coordinator_call.py` | The coordinator doesn't delegate, the collector doesn't reply, or its output fails the checks above |
| Report present | `run_swarm.py` | No `report.json` (the run isn't published and the window doesn't move) |

## 8. Collectors and owners

| Collector | Owner | Status | Model | Sources | Lane rules |
|---|---|---|---|---|---|
| Social Media (`social_media`) | Gio | Beta: prototype and reference | Haiku 5.5, medium, reasoning | Hacker News, Lobsters, Anthropic News, Claude Blog, Claude Platform release notes, Claude Code releases, web search for X, Reddit and LinkedIn chatter | At most 2 Anthropic items; the best official Anthropic item keeps a reserved slot |
| GPU Pricing (`gpu_pricing`) | Gio | Beta: skill finished, live test passing; price history (plan step G2) not wired yet, so current prices are baseline items (`collectors/plans/gpu_pricing.md`) | Haiku 5.5, medium, reasoning | Retail cards with 16 to 32 GB of VRAM via web search and retailer pages (optional Best Buy API); cloud GPU prices from AWS price files and What's New, the SkyPilot catalog and Vast.ai | At least 2 of 5 items retail |
| Stocks (`stocks`) | Mithilesh (skill); spec by Gio | Beta wrapper: `collectors/stocks.py` uses `skills/stocks-collector/` unchanged and replies in the call contract | Haiku 5.5, medium, reasoning | The skill's price script (whole universe) plus its themed web searches (labs, chips, memory, data centers, financing, policy, earnings) | News and moves only, no buy, sell or growth picks; every number from the script or a source read in the session |
| Video (`video`) | Kevin | Beta: live run and coordinator test passing | Haiku 5.5, medium, reasoning | 29 vetted AI YouTube channels via RSS (independent news, research explainers, tool reviewers, 4 official labs), with descriptions; subscriber counts from channel pages | At most 1 item per channel; Shorts, livestreams and off-topic videos dropped; lengths unverified in the cloud sandbox (YouTube bot check) |
| News (`news`) | `pavan4awsus-debug` (skill); spec by Gio | Beta wrapper: `collectors/news.py` uses `skills/news-collector/` (PR #5) unchanged and replies in the call contract | Haiku 5.5, medium, reasoning | Model releases, research papers and benchmarks, open-source models and tools, industry, infrastructure and policy; original sources as the record | Only items inside the window; secondary-only reports labeled |
| AI announcements | open | Not started | | | |
| Swarmmaster | Gio | Beta: scaffold running | Opus 5.5, medium | Collectors only | Checks at most 5 items per collector |
| Demo | open | | | | |

Adding a collector: copy `collectors/social_media.py`, write its skill (use `skills/social-media-collector/SKILL.md` as the reference), add it to `COLLECTORS` in `collectors/registry.py`, then run `collectors/run_collector.py <key>` and `collectors/test_coordinator_call.py <key>`. The Swarmmaster picks it up on its next run.

## 9. Template guardrails we keep

We don't use the starter template's RFP scenario (Appendix B), but we keep its process and rigor:

| Template guardrail | How we keep it |
|---|---|
| Coordinator plus focused specialists, one skill each | Swarmmaster plus one minimal collector per source type, one skill each |
| Skills attached before the coordinator is created; the coordinator pins agent versions | Collectors and skills are provisioned first; the Swarmmaster is re-saved every run |
| Safe to re-run | Environment, skills and agents are reused when unchanged and updated when changed, never duplicated |
| Deliverables only from `/mnt/session/outputs/` | Every collector and the Swarmmaster write there |
| Verify the output, don't trust that it ran | The checks in section 7, on both the agent side and the runner side |
| Sample data so the demo always works | `collectors/samples/` keeps a passing output per collector; the site keeps every run |
| Public or fictional data only, no secrets | Public sources only; `.env` and per-person ID files are git-ignored; keys never printed |
| The visible fan-out is the demo | `run_swarm.py` prints every delegation and reply as it happens |

## 10. Decisions

| Date | Decision |
|---|---|
| 2026-12-16 | Track: Specialist Swarm. Goal: AI News Reporter, our own scenario instead of the template's RFP intake |
| 2026-12-16 | Each teammate builds one collector first; the coordinator follows |
| 2026-12-16 | Collector model: Haiku 5.5 at medium effort with reasoning |
| 2026-12-16 | Every collector: weighted, at most 5 items, own summary, full pass of every source on every run, de-duplicated by story |
| 2026-12-16 | Window: since the last successful run; the first run covers 24 hours |
| 2026-12-16 | Social Media: focus on AI general news; Anthropic capped at 2 of 5; first build prototype (beta) and reference method |
| 2026-12-16 | GPU Pricing: retail cards with 16 to 32 GB of VRAM plus cloud rentals, not only Amazon; at least 2 of 5 retail. No scraping that works around blocks (Amazon.com and Newegg search refuse plain requests) |
| 2026-12-16 | Swarmmaster: run by hand, one input, optional guidance; checks at most 5 items per collector; publishes to GitHub Pages with run history, search and sidebar |

## 11. Open questions

1. **Swarmmaster model:** Opus 5.5 (current) or Sonnet 5.5 to save cost?
2. **Multi-agent access:** has every teammate's key passed it? `collectors/test_coordinator_call.py` shows it in a minute.
3. **GPU Pricing:** AMD cards in or out? Used prices (eBay)? Which cloud regions? Will someone get a free Best Buy developer key?
4. **Remaining collectors:** who builds News and AI announcements, and how do they divide Anthropic and lab announcements with Social Media?
5. **Delivery beyond the site:** also post the headline to Slack or email?

## 12. Working together

- Work on a branch and open a PR; don't push to `main` directly. The site is the exception: `run_swarm.py` pushes run pages to `gh-pages` only.
- Never commit a key. `.gitignore` covers `.env`, `outputs/`, `.swarm-site/` and the per-person ID files (`.environment_id`, `.coordinator_id`, `.specialist_ids.json`, `.skill_ids.json`, `.last_session_id`, `.collector_ids.json`).
- Each of us provisions our own agents with our own key; IDs stay local.

---

## Appendix A: original primer

Kept for reference; superseded by sections 1 to 12. These were Gio's first notes from the table discussion, before any build:

> We are making an AI news reporter. It is led by a swarmmaster coordinator agent and several collector agents that focus on specific sources. Some examples mentioned are: News; Stocks; Social media; General info and announcements around AI; Pricing of GPUs from Amazon. The goal is to report once a day and only report the news from the past 24 hours each day. The collector swarm members report to the coordinator and it summarizes and sends out the user reply. Each collector agent uses a skill to gather the information.

What changed since: the swarm runs by hand instead of on a daily schedule; the window is "since the last run"; every collector returns at most 5 weighted items; GPU pricing covers retail cards and other clouds, not only Amazon; results go to a GitHub Pages site with history and search.

The first-cut open questions were delivery, scheduling, live versus synthetic data, models, multi-agent access and ownership. All are answered in sections 3 to 11 except those still listed in section 11.

## Appendix B: original starter template design

Kept for reference; we don't use this scenario. The repo started from the track's starter, wired for "Card A: Deal Desk":

| Starter piece | What it did |
|---|---|
| `setup_environment.py` | Creates the cloud environment (`.environment_id`) |
| `create_specialists.py` | Four specialists: Pricing, Legal Reviewer, Technical Fit, Competitive Intel |
| `upload_skills.py` | Uploads `skills/pricing-playbook`, `legal-checklist`, `competitive-intel` and attaches each to its specialist |
| `create_coordinator.py` | "Deal Desk Senior Partner" coordinator with the specialists in its roster (older `coordinator` multiagent type) |
| `run_deal_desk.py` | Sends the synthetic Acme RFP, streams the parallel fan-out, saves `outputs/proposal-response.docx` |
| `stretch_critic_subagent.py`, `stretch-goals.md`, `scenario-cards.md` | Critic agent, stretch ideas, Cards A to C |
| `synthetic-data/` | Acme RFP, past wins, product overview |

Known issues found while reviewing it:

- The README and scripts disagree on whether skills are uploaded before or after the coordinator is created. Skills must come first, because the coordinator pins agent versions.
- The setup scripts create new agents on every run.
- `upload_skills.py` uses an older Skills API shape (`beta.skills.create(display_title=...)`) that the current SDK replaced with `skills.create(display_name=...)`.
- It has no output checker. Ours is in `collectors/run_collector.py` and `swarm/run_swarm.py`.

These files are still in the repo, untouched, and our build doesn't use them.
