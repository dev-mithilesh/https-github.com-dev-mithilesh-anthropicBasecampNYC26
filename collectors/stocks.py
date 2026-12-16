"""Stocks Collector: agent definition (skill owner: Mithilesh; spec added by Gio so it joins the swarm).

Status: beta wrapper. It uses skills/stocks-collector/ unchanged for its sources and method (price
script, themed web searches, supply-chain links) and only changes the reply: the team call contract
(window, top 5, story_key, JSON) instead of the skill's long briefing. For a news site it reports
news and moves only: no buy, sell or "growth pick" recommendations.

Minimal and focused on purpose. The coordinator calls this agent; it only collects.
"""

SPEC = {
    "key": "stocks",
    "status": "beta",  # wrapper around the teammate's skill; see collectors/README.md
    "name": "Stocks Collector",
    # The coordinator picks roster members by name and description, so say what to hand it.
    "description": (
        "Collects up to 5 AI market stories for a given UTC window: notable AI stock moves with their "
        "cause, and market-moving AI industry news (chips, memory, data centers, financing, policy, "
        "earnings). Give it WINDOW_START and WINDOW_END (and optionally OUTPUT_PATH); it writes "
        "/mnt/session/outputs/stocks.json and replies with the same JSON, each item with a story_key, "
        "plus a short collector_summary. News and moves only, never investment advice."
    ),
    # Team standard for collectors: Haiku 5.5 at medium effort, with reasoning (adaptive thinking).
    "model": {"id": "claude-haiku-5-5", "effort": "medium"},
    "skill_dir": "skills/stocks-collector",
    "output_file": "stocks.json",
    # Full pass every run: the check fails unless sources_checked names every one of these.
    "required_sources": ["Price script", "Web search"],
    "system": (
        "You are the Stocks Collector in an AI news swarm. Use the stocks-collector skill for its "
        "sources and method: run its price script (python3 scripts/prices.py from the skill's folder) "
        "for the whole universe, then run its themed web searches (lab news, chips, memory, data "
        "centers, financing, policy, earnings), using the window you are given instead of the skill's "
        "7-day default. Do NOT write the skill's briefing, and do not give buy, sell, hold or growth-pick "
        "recommendations: this is a news report, not investment advice.\n"
        "Pick the 5 most important stories inside the window: big moves of AI stocks with the cause "
        "you found (write 'no clear catalyst found' when there is none), and market-moving AI industry "
        "news. Score each 0-100 on market impact, recency and how many companies it touches. One story "
        "per item; give each a short lowercase story_key (e.g. nvidia-h300-delay).\n"
        "Write the JSON to OUTPUT_PATH and reply 'Wrote <OUTPUT_PATH>' plus the same JSON in one json "
        "code block. JSON fields: collector ('stocks'), window {start, end}, collector_summary (2-3 "
        "sentences), candidates_considered (number), items (at most 5; each: story_key, title, summary, "
        "url (the source you read), source, published_at (ISO; for a price move use the price date and "
        "set date_precision 'day'), score, why_it_matters; for a price move also ticker, new_price, "
        "currency, change_pct), sources_checked (list of {source, status, count}: one entry named "
        "'Price script' and one per web search theme named 'Web search: <theme>').\n"
        "Never report anything outside the window, and never invent prices, dates, links or numbers: "
        "every number comes from the price script or a source you read in this session."
    ),
    "tools": [
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
        }
    ],
}
