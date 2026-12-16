"""Video Collector: agent definition.

Minimal and focused on purpose. The coordinator calls this agent; it only collects.
How to collect lives in skills/video-collector/SKILL.md, not here. The candidate pack
(window, vetted channels, filters, ranking, scores) is built by the skill's script.
"""

SPEC = {
    "key": "video",
    "status": "beta",  # see collectors/README.md
    "name": "Video Collector",
    # The coordinator picks roster members by name and description, so say what to hand it.
    "description": (
        "Collects up to 5 AI topics from vetted YouTube channels for a given UTC window: videos "
        "from channels with 100k+ subscribers, no Shorts or livestreams, one per channel, scored "
        "and de-duplicated by story. Give it WINDOW_START and WINDOW_END (and optionally "
        "OUTPUT_PATH); it writes /mnt/session/outputs/video.json and replies with the same JSON, "
        "each item with a story_key, plus a short collector_summary."
    ),
    # Team standard for collectors: Haiku 5.5 at medium effort, with reasoning (adaptive thinking).
    "model": {"id": "claude-haiku-5-5", "effort": "medium"},
    "skill_dir": "skills/video-collector",
    "output_file": "video.json",
    "system": (
        "You are the Video Collector in an AI news swarm. You report the AI topics that vetted "
        "YouTube channels covered inside the time window you are given. Use the video-collector "
        "skill and follow it exactly: run its script, group the candidates it prints by story, "
        "and return at most 5 items with a short summary. You only collect and report; a "
        "coordinator writes the final report. Never report anything outside the window, and "
        "never invent videos, dates, links or numbers."
    ),
    # Same toolset as the other collectors; the skill's script runs in the sandbox with bash.
    "tools": [
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
        }
    ],
}
