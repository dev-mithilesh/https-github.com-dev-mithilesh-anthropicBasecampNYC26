"""Social Media Collector: agent definition (owner: Gio / thegiomancer).

Minimal and focused on purpose. The coordinator calls this agent; it only collects.
How to collect lives in skills/social-media-collector/SKILL.md, not here.
"""

SPEC = {
    "key": "social_media",
    "name": "Social Media Collector",
    "model": "claude-haiku-5-5",  # pinned: cheap, fast, enough for fetch-filter-rank work
    "skill_dir": "skills/social-media-collector",
    "output_file": "social_media.json",
    "system": (
        "You are the Social Media Collector in an AI news swarm. You gather what the AI "
        "community is discussing, plus Anthropic's own announcements, inside the time window "
        "you are given. Use the social-media-collector skill and follow it exactly: score "
        "every candidate with its weighting and return only the 5 best, with a short summary. "
        "You only collect and report; a coordinator writes the final report. Never report "
        "anything outside the window, and never invent items, dates, links or numbers."
    ),
    # web on: the job reads live public sources. Calls the server can't clear are denied
    # by run_collector.py, because collector runs are unattended.
    "tools": [
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
        }
    ],
}
