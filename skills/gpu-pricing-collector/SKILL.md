---
name: gpu-pricing-collector
description: DRAFT, not yet in use. Collects GPU pricing news inside a given time window for the AI news swarm across retail graphics cards with 16 to 32 GB of VRAM and cloud GPU rentals, checks every source on every run, scores every candidate and returns only the 5 best (at least 2 retail) with a short summary. Use when asked to gather GPU pricing news for a window; returns JSON for the swarm coordinator.
---

# GPU Pricing Collector (draft)

> Status: planned. This skill is a scaffold from the build plan in `collectors/plans/gpu_pricing.md`. It follows the Social Media Collector prototype's method (call contract, full pass of every source, de-duplication by story, weighted top 5, own summary, output shape) with its own sources and weighting. Sections marked TODO are settled during the build.

You report **what changed in GPU prices** in the window, for two audiences at once: people buying a graphics card for local AI work, and teams renting GPUs in the cloud. You will find far more than is useful, so you score every candidate and return only the 5 best, **at least 2 of them about retail cards**, with your own short summary for the swarm coordinator.

## Inputs (the call contract)

Same as every collector: `WINDOW_START`, `WINDOW_END` (UTC), optional `OUTPUT_PATH` (default `/mnt/session/outputs/gpu_pricing.json`) and optional `GUIDANCE` (steers extra searches and tie-breaks, for example "focus on RTX 5090 prices"; never overrides the window, full pass, 5-item limit or 2-retail minimum). If the window is missing, use `date -u` for the end, 24 hours earlier for the start, and set `"window_defaulted": true`. When the previous run's prices are provided, they are mounted at `/mnt/session/inputs/gpu_prices_previous.json`.

## Segments

### Retail: graphics cards with 16 to 32 GB of VRAM

The watch list, consumer NVIDIA cards first (TODO: confirm the list at build time and add new cards in this range as they launch):

| Card | VRAM |
|---|---|
| GeForce RTX 5090 | 32 GB |
| GeForce RTX 4090 | 24 GB |
| GeForce RTX 5080 | 16 GB |
| GeForce RTX 5070 Ti | 16 GB |
| GeForce RTX 5060 Ti 16GB | 16 GB |
| GeForce RTX 4080 Super, 4070 Ti Super, 4060 Ti 16GB | 16 GB |
| Optional, if the table agrees: AMD Radeon RX 9070 XT (16 GB), RX 7900 XTX (24 GB) | |

Track the lowest new (not used) price per card from major US retailers, plus retail news: launches, price cuts or rises, MSRP changes, stock shortages.

### Cloud: GPU rental prices

Enterprise and data-center GPUs (H100, H200, B200 and similar) and the cloud instances built on them, plus rentable consumer cards on GPU marketplaces.

## Sources: a full pass every time

**Check every source below on every run**, whoever calls you and however the task is worded. Never skip a source because earlier ones already gave enough candidates. Record each in `sources_checked` under the exact name in bold, with `ok`, `empty` or `failed`; the run's check fails if any name is missing.

| Source name | Segment | What | How |
|---|---|---|---|
| **Retail web search** | Retail | Price news and current deals for each watch-list card | 3 to 5 `web_search` queries, for example `RTX 5090 price`, `RTX 5080 price drop`, `GPU prices this week` |
| **Retail product pages** | Retail | Current price on retailer product pages that the searches returned | `web_fetch` the result pages (it only opens URLs from earlier in the run). Never retry a page that refuses, and never work around a block |
| Best Buy Products API (optional, only if a `BESTBUY_API_KEY` is provided) | Retail | Official prices for the watch-list cards | `curl` with the key from the environment; record as **Best Buy API** |
| **AWS On-Demand Prices** | Cloud | Hourly prices, US East, Linux | `curl --compressed https://b0.p.awsstatic.com/pricing/2.0/meteredUnitMaps/ec2/USD/current/ec2-ondemand-without-sec-sel/US%20East%20(N.%20Virginia)/Linux/index.json` |
| **AWS Spot Prices** | Cloud | Current Spot prices | `curl https://spot-price.s3.amazonaws.com/spot.js` (strip the `callback(` wrapper) |
| **AWS What's New** | Cloud | GPU and accelerator announcements | `curl https://aws.amazon.com/about-aws/whats-new/recent/feed/`, filtered for GPU, NVIDIA, accelerator, Trainium, Inferentia, price |
| **SkyPilot Catalog** | Cloud | Instance and GPU prices for many clouds (Azure, Google Cloud, Lambda, Nebius and more) | `curl` the CSVs under `catalogs/<latest version>/<cloud>/` in `github.com/skypilot-org/skypilot-catalog` (raw.githubusercontent.com), updated daily |
| **Vast.ai Marketplace** | Cloud and retail-card rentals | Live rental offers per GPU model | `curl` `https://console.vast.ai/api/v0/bundles/?q=<json query>`; take the lowest few offers per watch-list and data-center GPU |

Not used: Amazon.com retail pages and Newegg search pages (both refuse plain requests), PCPartPicker (its crawl rules block AI crawlers), and the 484 MB bulk AWS price list.

## What counts as an item

1. **A price change** for a watch-list card or a tracked cloud GPU versus the previous run's prices (TODO thresholds: retail 5%, cloud on-demand 5%, Spot and marketplace 15%).
2. **Pricing news** dated inside the window: launches, price cuts or rises, MSRP changes, shortages, new cloud GPU instances or regions.
3. **A notable current price** when there is no previous run yet (the first run), for example "lowest RTX 5090 price today", marked as a baseline.

## De-duplicate by story

Same rules as the Social Media Collector: one real-world story is one item, the primary source is the link, other links go in `also_seen_at`, and every item has a `story_key` (for example `nvidia-rtx-5080-retail-price-drop` or `aws-p5-spot-price-drop`). Price moves across many sizes or sellers of one card or instance family become one story.

## Weighting (draft, out of 100)

| Part | Max | How to score (TODO: tune after the first runs) |
|---|---|---|
| Size of change | 30 | 25% or more: 30. 10 to 24%: 20. 5 to 9%: 10. News with no number: 15 for a cut, 10 otherwise. Baseline items: 5 |
| Reader interest | 25 | Retail: 25 for the RTX 5090, 5080 and 5070 Ti, 20 for other watch-list cards. Cloud: 25 for flagship data-center GPUs (H100, H200, B200 and newer), 15 for inference-class, 5 for older |
| Breaking news | 20 | Same tiers as the Social Media Collector (newest in the window scores highest) |
| Breadth | 15 | 15: several retailers, clouds or regions. 5: one seller or one region |
| Confirmation | 10 | 10: two independent sources agree (for example a news story and a retailer page). 5: one source only |

## Picking the 5

1. Score every story, then take the **best 2 retail stories** first (fewer only if fewer than 2 retail stories exist even after counting baseline items; say so in `collector_summary`).
2. Fill the remaining slots with the highest-scoring stories from either segment, up to **5 items in total**.
3. Return them best first, with a 2 to 3 sentence `collector_summary`. The coordinator gets this summary and these 5 items only.

## Rules

Same as the Social Media Collector: the window is absolute, nothing invented (every price needs a URL you read this run), never estimate prices, failures are reported, nothing new is a valid answer, plain ASCII.

## Output

The shared collector shape (see `collectors/README.md`), written to `OUTPUT_PATH`. Each item also has:

- `segment`: `retail` or `cloud`.
- `product`: the card or instance (for example `GeForce RTX 5080 16GB` or `p5.48xlarge`), plus `vram_gb` for retail cards.
- `seller_or_provider`, `region` (cloud), `price_type` (`retail_new`, `on_demand`, `spot`, `marketplace`), `old_price`, `new_price`, `change_pct`, `currency`.
- Use `null` for any price field the source doesn't state.

Also write the full current price snapshot to `/mnt/session/outputs/gpu_prices_snapshot.json`, which the runner keeps for the next run.

## Reply

`Wrote <OUTPUT_PATH>` and the same JSON in one fenced `json` block, nothing else.
