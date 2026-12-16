"""Social Media Collector: agent definition (owner: Gio / thegiomancer).

Status: first build prototype (beta). Its build style and method are the reference for the
other collectors, which reuse the same methodology with different subjects and intake
parameters; expect changes after the team reviews it.

Minimal and focused on purpose. The coordinator calls this agent; it only collects.
How to collect lives in skills/social-media-collector/SKILL.md, not here.
"""

SPEC = {
    "key": "social_media",
    "status": "beta",  # prototype; see collectors/README.md
    "name": "Social Media Collector",
    # The coordinator picks roster members by name and description, so say what to hand it.
    "description": (
        "Collects the top 5 AI general news stories people are discussing (Hacker News, Lobsters, "
        "web search for X/Reddit/LinkedIn chatter) plus Anthropic's official announcements, for a "
        "given UTC window. Give it WINDOW_START and WINDOW_END (and optionally OUTPUT_PATH); it writes "
        "/mnt/session/outputs/social_media.json and replies with the same JSON: scored, de-duplicated "
        "by story, each with a story_key, plus a short collector_summary."
    ),
    # Team standard for collectors: Haiku 5.5 at medium effort, with reasoning (adaptive thinking).
    # Managed Agents runs thinking by default; effort is pinned explicitly so it doesn't drift.
    "model": {"id": "claude-haiku-5-5", "effort": "medium"},
    "skill_dir": "skills/social-media-collector",
    "output_file": "social_media.json",
    "max_anthropic_items": 2,  # checked by run_collector.py; keeps the focus on AI general news
    # Full pass every run: the check fails unless sources_checked names every one of these.
    "required_sources": ["Hacker News", "Lobsters", "Anthropic News", "Claude Blog",
                         "Claude Platform Release Notes", "Claude Code Releases", "Web search"],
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
