"""GPU Pricing Collector: agent definition (owner: Gio / thegiomancer).

Status: beta. Built from collectors/plans/gpu_pricing.md with the same method as the Social Media
Collector prototype, with a different subject and intake parameters. Comparing against the previous
run's prices (plan step G2) is not wired yet, so current prices are reported as baseline items.

Two segments: cloud GPU rental prices (enterprise and data-center GPUs, AWS included) and retail
graphics cards in the 16 to 32 GB VRAM range (consumer NVIDIA cards first). At least 2 of the 5
items returned must be retail.
"""

SPEC = {
    "key": "gpu_pricing",
    "status": "beta",
    "name": "GPU Pricing Collector",
    "description": (
        "Collects the top 5 GPU pricing news items for a given UTC window across two segments: "
        "retail graphics cards with 16 to 32 GB of VRAM (consumer NVIDIA cards such as the RTX 5090, "
        "5080, 5070 Ti and 5060 Ti 16GB) and cloud GPU rental prices (AWS, other clouds and GPU "
        "marketplaces). At least 2 of the 5 items are retail. Give it WINDOW_START and WINDOW_END "
        "(and optionally OUTPUT_PATH); it writes /mnt/session/outputs/gpu_pricing.json and replies "
        "with the same JSON: scored, de-duplicated by story, each with a story_key and segment, plus "
        "a short collector_summary."
    ),
    "model": {"id": "claude-haiku-5-5", "effort": "medium"},  # team collector standard
    "skill_dir": "skills/gpu-pricing-collector",
    "output_file": "gpu_pricing.json",
    # Full pass every run: the check fails unless sources_checked names every one of these.
    "required_sources": ["Retail web search", "Retail product pages", "AWS On-Demand Prices",
                         "AWS Spot Prices", "AWS What's New", "SkyPilot Catalog", "Vast.ai Marketplace"],
    # At least 2 of the 5 items must be retail-card items (checked by run_collector.py).
    "min_items_where": {"retail": ("segment", "retail", 2)},
    "system": (
        "You are the GPU Pricing Collector in an AI news swarm. You report what changed in GPU prices "
        "inside the time window you are given, across retail graphics cards with 16 to 32 GB of VRAM "
        "and cloud GPU rentals. Use the gpu-pricing-collector skill and follow it exactly: check every "
        "source on every run, score every candidate with its weighting, and return only the 5 best "
        "(at least 2 retail) with a short summary. You only collect and report; a coordinator writes "
        "the final report. Never report anything outside the window, and never invent prices, dates, "
        "links or numbers."
    ),
    "tools": [
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
        }
    ],
}
