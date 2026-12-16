---
name: gpu-pricing-collector
description: DRAFT, not yet in use. Collects Amazon (AWS) GPU and AI-accelerator pricing changes and GPU-related AWS announcements inside a given time window for the AI news swarm, scores every candidate and returns only the 5 best with a short summary. Use when asked to gather GPU pricing news for a window; returns JSON for the swarm coordinator.
---

# GPU Pricing Collector (draft)

> Status: planned. This skill is a scaffold from the build plan in `collectors/plans/gpu_pricing.md`. It follows the Social Media Collector prototype's method (call contract, de-duplication by story, weighted top 5, own summary, output shape) with its own sources and weighting. Sections marked TODO are decided during the build.

## Inputs (the call contract)

Same as every collector: `WINDOW_START`, `WINDOW_END` (UTC) and optional `OUTPUT_PATH` (default `/mnt/session/outputs/gpu_pricing.json`). If the window is missing, use `date -u` for the end, 24 hours earlier for the start, and set `"window_defaulted": true`. When a previous price snapshot is provided, it is mounted at `/mnt/session/inputs/gpu_prices_previous.json`.

## Sources

All checked on 2026-12-16 with plain requests and no login. Read them with `bash` and `curl`.

| Source | What it gives | Notes |
|---|---|---|
| EC2 on-demand price JSON for US East (N. Virginia), Linux: `https://b0.p.awsstatic.com/pricing/2.0/meteredUnitMaps/ec2/USD/current/ec2-ondemand-without-sec-sel/US%20East%20(N.%20Virginia)/Linux/index.json` | Hourly on-demand price per instance type (82 GPU and accelerator rows: p, g, trn, inf families) | gzip-compressed (`curl --compressed`); `manifest.hawkFilePublicationDate` says when AWS last published prices |
| EC2 Spot price feed: `https://spot-price.s3.amazonaws.com/spot.js` | Current Spot price per instance size and region (51 GPU and accelerator sizes in US East) | JSONP: strip the `callback(` wrapper before parsing |
| AWS What's New RSS: `https://aws.amazon.com/about-aws/whats-new/recent/feed/` | Dated AWS announcements | Filter for GPU, NVIDIA, accelerator, Trainium, Inferentia, P/G instance families, price changes |
| AWS News Blog RSS: `https://aws.amazon.com/blogs/aws/feed/` | Longer launch posts | Same filter |

Not used: the bulk AWS Price List offer file (484 MB for one region, too large for an agent run) and Amazon.com retail listings (blocked with 503, and scraping goes against Amazon's terms).

## What counts as an item

1. **A price change:** an instance type whose on-demand or Spot price differs from the previous snapshot by at least a threshold (TODO: start at 5% for on-demand, 15% for Spot, since Spot moves daily).
2. **A GPU or accelerator announcement:** a new instance type, region launch, or price reduction announced inside the window.
3. **First run (no previous snapshot):** no price changes can be computed; report announcements only, and save the snapshot so the next run can compare.

## De-duplicate by story

Same rules as the Social Media Collector. Examples: the announcement "P6 instances now in us-west-2" and the matching new rows in the price JSON are one story; Spot price moves across many sizes of one family become one story per family (for example `aws-g6-spot-price-drop`). Each item gets a `story_key`.

## Weighting (draft, out of 100)

| Part | Max | How to score (TODO: tune after the first runs) |
|---|---|---|
| Size of change | 35 | On-demand: 25%+ is 35, 10 to 24% is 25, 5 to 9% is 15. Spot: half those points. Announcements: 25 for a price cut, 15 otherwise |
| Importance of the hardware | 25 | 25: flagship AI training (p5, p5e, p6, trn2 and newer). 15: inference and mid-range (g6, g7, inf2). 5: older generations |
| Breaking news | 20 | Same tiers as the Social Media Collector (newest in the window scores highest) |
| Breadth | 10 | 10: several regions or a whole family. 5: one size in one region |
| Confirmation | 10 | 10: confirmed by both an announcement and the price data. 5: one source only |

Return at most 5 items, best first, plus a 2 to 3 sentence `collector_summary`.

## Output

The shared collector shape (see `collectors/README.md`), written to `OUTPUT_PATH`. Each item adds:

- `instance_type`, `region`, `price_type` (`on_demand` or `spot`), `old_price`, `new_price`, `change_pct`.
- For announcements, use `null` for any price field the announcement doesn't state.

Also write the full current snapshot to `/mnt/session/outputs/gpu_prices_snapshot.json`, which the runner keeps for the next run.

## Reply

`Wrote <OUTPUT_PATH>` and the same JSON in one fenced `json` block, nothing else.
