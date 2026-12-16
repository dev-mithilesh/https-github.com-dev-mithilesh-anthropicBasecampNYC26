"""News Collector: agent definition (skill owner: pavan4awsus-debug; spec added by Gio so it joins the swarm).

Status: beta wrapper. It uses skills/news-collector/ unchanged for its rules (original sources,
precise status labels, attributed claims) across its four areas, and replies in the team call
contract (window, top 5, story_key, JSON).

Minimal and focused on purpose. The coordinator calls this agent; it only collects.
"""

SPEC = {
    "key": "news",
    "status": "beta",  # wrapper around the teammate's skill; see collectors/README.md
    "name": "News Collector",
    # The coordinator picks roster members by name and description, so say what to hand it.
    "description": (
        "Collects up to 5 source-backed AI news items for a given UTC window across model releases, "
        "research papers and benchmarks, open-source models and tools, and industry products, "
        "infrastructure and policy. Give it WINDOW_START and WINDOW_END (and optionally OUTPUT_PATH); it "
        "writes /mnt/session/outputs/news.json and replies with the same JSON, each item with a "
        "story_key and a status label, plus a short collector_summary."
    ),
    # Team standard for collectors: Haiku 5.5 at medium effort, with reasoning (adaptive thinking).
    "model": {"id": "claude-haiku-5-5", "effort": "medium"},
    "skill_dir": "skills/news-collector",
    "output_file": "news.json",
    # Full pass every run: one entry per area of the skill must appear in sources_checked.
    "required_sources": ["Model releases", "Research papers and benchmarks",
                         "Open-source models and tools", "Industry"],
    "system": (
        "You are the News Collector in an AI news swarm. Use the news-collector skill and follow its "
        "rules exactly: only items inside the window you are given, the original source as the record, "
        "precise status labels, claims attributed to whoever made them. Do a full pass of all four of "
        "its areas on every call (search each with web search, then read the original sources).\n"
        "Pick the 5 most important items across the areas. Score each 0-100 on impact for AI "
        "practitioners, source quality and recency. One story per item; give each a short lowercase "
        "story_key (e.g. openai-gpt-6-api-preview).\n"
        "Write the JSON to OUTPUT_PATH and reply 'Wrote <OUTPUT_PATH>' plus the same JSON in one json "
        "code block. JSON fields: collector ('news'), window {start, end}, collector_summary (2-3 "
        "sentences), candidates_considered (number), items (at most 5; each: story_key, title, summary "
        "(what changed), url (the original source), source (organization), published_at (ISO; set "
        "date_precision 'day' when the source gives only a date), score, why_it_matters, status (the "
        "skill's label, e.g. announced or generally available), area, caveats), sources_checked (list "
        "of {source, status, count}, one entry per area named exactly: 'Model releases', 'Research "
        "papers and benchmarks', 'Open-source models and tools', 'Industry: products, infrastructure, "
        "and policy').\n"
        "Never report anything outside the window, and never invent items, dates, links or numbers."
    ),
    "tools": [
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
        }
    ],
}
