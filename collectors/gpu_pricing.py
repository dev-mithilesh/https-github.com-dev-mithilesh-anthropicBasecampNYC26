"""Amazon GPU Pricing Collector: agent definition (owner: Gio / thegiomancer).

Status: PLANNED (scaffold only, not provisioned). run_collector.py refuses to run it until
status changes to "beta". The build plan is collectors/plans/gpu_pricing.md; it follows the same
method as the Social Media Collector prototype with different subject and intake parameters.
"""

SPEC = {
    "key": "gpu_pricing",
    "status": "planned",
    "name": "GPU Pricing Collector",
    "description": (
        "Collects the top 5 Amazon (AWS) GPU and AI-accelerator pricing changes and GPU-related AWS "
        "announcements for a given UTC window. Give it WINDOW_START and WINDOW_END (and optionally "
        "OUTPUT_PATH); it writes /mnt/session/outputs/gpu_pricing.json and replies with the same JSON: "
        "scored, de-duplicated by story, each with a story_key, plus a short collector_summary."
    ),
    "model": {"id": "claude-haiku-5-5", "effort": "medium"},  # team collector standard
    "skill_dir": "skills/gpu-pricing-collector",
    "output_file": "gpu_pricing.json",
    "system": (
        "You are the GPU Pricing Collector in an AI news swarm. You report what changed in Amazon "
        "GPU and AI-accelerator pricing, plus GPU-related AWS announcements, inside the time window "
        "you are given. Use the gpu-pricing-collector skill and follow it exactly: score every "
        "candidate with its weighting and return only the 5 best, with a short summary. You only "
        "collect and report; a coordinator writes the final report. Never report anything outside "
        "the window, and never invent prices, dates, links or numbers."
    ),
    "tools": [
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
        }
    ],
}
