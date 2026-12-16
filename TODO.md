# TODO: AI News Swarm

What is left against the goals in [`BUILD_PLAN.md`](BUILD_PLAN.md), as of 2026-12-16 (end of the Partner Basecamp build day). Pick an item, put your name on it in a PR, and work on a branch.

## Where we stand against the build plan

| Goal (BUILD_PLAN section) | Status |
|---|---|
| Swarmmaster calls collectors in parallel, run by hand with one optional input (1, 5) | Done, beta. Run `20261216T2111Z` called all five collectors and every check passed |
| Every collector returns at most 5 weighted items with its own summary, full pass, de-duplicated by story (4) | Done for all five collectors (all beta) |
| Window: since the last successful run, first run 24 hours (1, 3) | Done; the window only moves forward when every check passes |
| Checks (7) | Done in `run_collector.py`, `run_swarm.py` and the Swarmmaster; shown on each run's Checks tab |
| GitHub Pages site: page per run, history, search, sidebar, AI theme (6) | Live at https://dev-mithilesh.github.io/https-github.com-dev-mithilesh-anthropicBasecampNYC26/ with a tab per collector, source citations, run settings, the architecture pop-up and `demo.html` |
| Collectors and owners (8) | Social Media (Gio), Video (Kevin), GPU Pricing (Gio), Stocks (Mithilesh's skill, wrapper spec by Gio), News (pavan4awsus-debug's skill, wrapper spec by Gio). AI announcements: not started |
| Open questions (11) | All still open; see the last table |

## Open actions

| # | Action | Why | Owner | Done when |
|---|---|---|---|---|
| 1 | GPU Pricing: price history (plan step G2) | Today it reports current prices as baseline items; real price changes need the previous run's prices | Gio | `run_collector.py` and `run_swarm.py` upload the last snapshot and the collector reports changes with old and new prices |
| 2 | GPU Pricing: plan steps G6 to G8 | Second run with a real price change, a coordinator test call, a demo sample | Gio | Steps marked done in `collectors/plans/gpu_pricing.md` |
| 3 | Review the Stocks and News wrapper specs | `collectors/stocks.py` and `collectors/news.py` were written by Gio around the teammates' skills so they could join the swarm | Mithilesh (Stocks), pavan4awsus-debug (News) | Each owner approves or changes their spec in a PR |
| 4 | News Collector depth | Live tests returned 3 items from 7 candidates; one swarm run failed its full-pass check ("Model releases" missing), the next passed | pavan4awsus-debug, with Gio | Several runs in a row return 5 items and pass the full-pass check |
| 5 | Demo samples for every collector | `collectors/samples/` only has Social Media and Video, so a demo without a key can't show the others | Each collector owner | A passing sample per collector in `collectors/samples/` |
| 6 | Interim run on the site | Run `20261216T2055Z` was assembled from each collector's latest passing run (labeled as interim) while the first full run finished; it stays in the history | Gio | Keep it, or remove it from `gh-pages` in a commit |
| 7 | AI announcements collector | Listed in the plan, not started; may overlap with News and Social Media | open | Decided: build it, or fold it into News |
| 8 | Tests and CI | Only the Video Collector has unit tests; nothing runs on PRs | open | Tests for `swarm/pages.py` and the checks in `run_collector.py`, run by a GitHub Action |
| 9 | Flaky sources | AWS Spot Prices and the SkyPilot catalog failed in some GPU runs (recorded as failed, never hidden) | Gio | Fallbacks or clearer error notes in the GPU skill |
| 10 | Similar-title warnings | The GPU collector's items often share words (several prices for one product family); the check only warns | Gio | Titles name the product and seller so they read differently |
| 11 | Releases | README says one release per milestone; there is one release (`v0.1.0-basecamp-demo`) | Gio | A release for the five-collector build with the new `demo.html` |
| 12 | Delete merged topic branches | Old branches stay on GitHub after their PRs merged | Repo admin (Mithilesh) | Only active branches remain |

## Open questions from BUILD_PLAN section 11

| Question | Status |
|---|---|
| Swarmmaster model: Opus 5.5 (current) or Sonnet 5.5 to save cost? | Open. Runs work on Opus 5.5 at medium effort |
| Multi-agent access: has every teammate's key passed it? | Open. `python collectors/test_coordinator_call.py <collector>` shows it in a minute |
| GPU Pricing: AMD in or out? Used prices (eBay)? Regions? A Best Buy developer key? | Open. Now: consumer NVIDIA (AMD only for real news), new prices only, US East by default, no Best Buy key |
| Remaining collectors: who builds AI announcements, and how do News, Social Media and announcements split lab news? | Open (action 7) |
| Delivery beyond the site: post the headline to Slack or email? | Open |
