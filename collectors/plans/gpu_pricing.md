# Plan: Amazon GPU Pricing Collector

**Owner:** Gio. **Status:** planned (scaffold only). **Method:** same as the Social Media Collector prototype (beta): minimal agent on Haiku 5.5 at medium effort with reasoning, knowledge in the skill, the standard call contract, de-duplication by story, weighted top 5, own summary, output checked by `run_collector.py`.

Files scaffolded in this PR:

- `collectors/gpu_pricing.py`: the agent spec, with `status: "planned"` so `run_collector.py` won't run it yet.
- `skills/gpu-pricing-collector/SKILL.md`: the draft skill (sources, items, weighting, output).
- This plan.

## Decision needed first: which "Amazon GPU pricing"?

| Option | What it covers | Feasibility (checked 2026-12-16) | Recommendation |
|---|---|---|---|
| **AWS cloud GPU pricing** | Hourly on-demand and Spot prices for GPU and accelerator instances (p, g, trn, inf families), plus AWS GPU announcements | Public JSON feeds work without a login: 82 on-demand rows and 51 Spot sizes in US East, plus What's New RSS | **Recommended** |
| Amazon.com retail GPUs | Prices of graphics cards sold on Amazon.com | Blocked (HTTP 503), and scraping goes against Amazon's terms; would need a paid product API | Not recommended for the hackathon |

The scaffold assumes AWS cloud pricing. If the table picks retail, the sources and weighting sections change; the method stays the same.

## How "news" works for prices

Prices are a state, not a feed, so the collector needs the previous run's prices to report what changed:

1. The collector writes a full snapshot to `/mnt/session/outputs/gpu_prices_snapshot.json` on every run.
2. `run_collector.py` keeps the last passing snapshot locally and, on the next run, uploads it with the Files API and mounts it at `/mnt/session/inputs/gpu_prices_previous.json`.
3. The first run has nothing to compare, so it reports announcements only and saves the baseline.
4. When the coordinator exists, it should pass the previous snapshot the same way (or the team moves this to a memory store).

## Build steps

| Step | What | Done when |
|---|---|---|
| G1. Confirm scope | Table agrees on AWS cloud pricing (or not) | Decision noted in `BUILD_PLAN.md` |
| G2. Snapshot plumbing | Add optional `inputs` (Files API upload plus session `resources` mount) and snapshot save to `run_collector.py`, used only by collectors that declare them in their spec | A test run mounts a file and saves the snapshot |
| G3. Finish the skill | Thresholds, region list (start with us-east-1 and us-west-2), family list, weighting tuned on real data | Skill has no TODOs left |
| G4. First run | `status` to `beta`; run once to save the baseline | Check passes with announcements only |
| G5. Second run | Run again after prices or announcements change | At least one price-change item, with old and new price, passes the check |
| G6. Coordinator call | `python collectors/test_coordinator_call.py gpu_pricing` | Test passes |
| G7. Demo sample | Save a passing output to `collectors/samples/gpu_pricing.sample.json` | Sample committed |

## Checks to add for this collector

- Every price-change item has `old_price`, `new_price` and `change_pct`, and the percentage matches the two prices.
- No item reports a change below the threshold.
- The snapshot file exists and parses.

## Open questions

1. Which regions matter to the report: US East only, or the main US and EU regions?
2. Spot prices move every day. Do we report Spot at all, or only on-demand changes and announcements?
3. Should Trainium and Inferentia count as "GPU" for this report? The scaffold includes them as AI accelerators.
