# Plan: GPU Pricing Collector

**Owner:** Gio. **Status:** beta since 2026-12-16 (steps G1, G3, G4 and G5 done; G2 price history, G6, G7 and G8 still open, so current prices are reported as baseline items). **Method:** same as the Social Media Collector prototype (beta): minimal agent on Haiku 5.5 at medium effort with reasoning, knowledge in the skill, the standard call contract, a full pass of every source on every run, de-duplication by story, weighted top 5 with its own summary, output checked by `run_collector.py`.

Files scaffolded:

- `collectors/gpu_pricing.py`: the agent spec, with `status: "planned"` so `run_collector.py` won't run it yet. It declares the required sources (full pass) and the retail minimum, which the check enforces.
- `skills/gpu-pricing-collector/SKILL.md`: the draft skill.
- This plan.

## Scope (decided by Gio, 2026-12-16)

- **Not just Amazon, and not just enterprise cards.** Two segments:
  - **Retail graphics cards with 16 to 32 GB of VRAM**, consumer NVIDIA cards first (RTX 5090, 4090, 5080, 5070 Ti, 5060 Ti 16GB and similar).
  - **Cloud GPU rental prices**: AWS plus other clouds and GPU marketplaces.
- **At least 2 of the 5 items are retail-card items.** The check fails a run with fewer.
- **Only the top 5 weighted items plus a short summary go to the swarm coordinator**, the same as every collector.
- **Full pass:** every source is checked on every run, whoever calls the collector.

## Sources (each checked on 2026-12-16 with plain requests)

| Source | Segment | Access | Result |
|---|---|---|---|
| Web search for retail price news, then opening the result pages | Retail | Agent tools | Not yet tested at build time; the agent's web fetch only opens URLs a search returned |
| Best Buy Products API | Retail | Free developer key | Optional add-on if someone gets a key (stored as a vault credential, never in the repo) |
| eBay Browse API | Retail (used) | Free developer key | Later option for used-card prices |
| AWS on-demand price file (US East) | Cloud | Public | 82 GPU and accelerator rows |
| AWS Spot price feed | Cloud | Public | 51 GPU and accelerator sizes in US East |
| AWS What's New RSS | Cloud | Public | GPU and accelerator announcements |
| SkyPilot catalog (open GitHub dataset) | Cloud | Public | Many clouds in one dataset, updated daily |
| Vast.ai marketplace search | Cloud and consumer-card rentals | Public | Live offers, for example RTX 4090 from about $0.40 an hour |
| Azure Retail Prices API, Oracle price list API | Cloud | Public | Available if SkyPilot isn't enough |

Not used, and why:

| Source | Why not |
|---|---|
| Amazon.com retail pages | Refuse plain requests (503), and Amazon's terms forbid scraping |
| Newegg search pages | Refuse plain requests (403), even though Newegg's `llms.txt` invites AI assistants to read product pages. We don't work around blocks |
| PCPartPicker | Its crawl rules block AI crawlers by name |
| Keepa | Paid |

## How price "news" works

Prices are a state, not a feed, so the collector needs the previous run's prices to report what changed:

1. Every run writes a full snapshot to `/mnt/session/outputs/gpu_prices_snapshot.json`.
2. `run_collector.py` keeps the last passing snapshot locally and, on the next run, uploads it with the Files API and mounts it at `/mnt/session/inputs/gpu_prices_previous.json`.
3. The first run has nothing to compare, so retail slots are filled with baseline items such as "lowest RTX 5090 price today".
4. When the coordinator exists, it passes the previous snapshot the same way (or the team moves this to a memory store).

## Build steps

| Step | What | Done when |
|---|---|---|
| G1. Confirm the watch list | Table confirms the retail cards (and whether AMD is in) and the cloud GPUs to track | Lists final in the skill |
| G2. Snapshot plumbing | Add optional `inputs` (Files API upload plus session `resources` mount) and snapshot saving to `run_collector.py`, used only by collectors that declare them | A test run mounts a file and saves the snapshot |
| G3. Retail lane test | Check that web search plus opening result pages yields dated retail prices for the watch list without hitting blocks | At least 2 retail items with a price and URL |
| G4. Finish the skill | Thresholds, regions, weighting tuned on real data | No TODOs left |
| G5. First run | `status` to `beta`; run once to save the baseline | Check passes, including the 2-retail minimum and the full pass |
| G6. Second run | Run again after prices move | At least one price-change item with old and new price |
| G7. Coordinator call | `python collectors/test_coordinator_call.py gpu_pricing` | Test passes |
| G8. Demo sample | Save a passing output to `collectors/samples/gpu_pricing.sample.json` | Sample committed |

## Checks for this collector

Already enforced by `run_collector.py` from the spec:

- Every required source is in `sources_checked` (full pass).
- At least 2 items have `segment: retail`.
- At most 5 items, no duplicate stories, every item has a URL, `story_key` and in-window date, and a summary is present.

To add during the build:

- Every price-change item has `old_price`, `new_price` and `change_pct`, and the percentage matches the two prices.
- No item reports a change below its threshold.
- The snapshot file exists and parses.

## Open questions

1. Is AMD in the retail watch list, or NVIDIA only?
2. New cards only, or also used-card prices (eBay)?
3. Which cloud regions matter: US East only, or the main US and EU regions?
4. Does anyone at the table want to get a free Best Buy developer key for official retail prices?
