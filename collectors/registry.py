"""Collector registry: the one place the swarmmaster coordinator learns which collectors exist
and how to call them.

- COLLECTORS lists every collector module in collectors/ (built or planned).
- roster_entries() turns the built collectors in .collector_ids.json into the coordinator's
  `multiagent.subagents.predefined_agents` list.
- CALL_CONTRACT is the task shape every collector accepts; put it in the coordinator's prompt.

Template rule kept: create or update the coordinator only AFTER the collectors (and their skills)
exist, and re-save the coordinator whenever a collector changes, because the coordinator pins
each roster agent's version when it is saved.
"""

import importlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / ".collector_ids.json"

COLLECTORS = ["social_media", "gpu_pricing", "video", "stocks", "news"]

CALL_CONTRACT = """\
Every collector accepts one task message with these lines:
  WINDOW_START=<UTC ISO time, e.g. 2026-12-15T19:49:40Z>
  WINDOW_END=<UTC ISO time>
  OUTPUT_PATH=/mnt/session/outputs/<collector>.json
  GUIDANCE=<optional free text from the user, on one line; omit the line when there is none>
GUIDANCE steers what a collector looks for and how it weighs relevance (extra searches, topics to
favor). It never overrides the collector's rules: the window, the full pass, the 5-item limit and
any lane minimums or caps.
It writes its JSON to OUTPUT_PATH (the coordinator shares the same filesystem) and replies with
'Wrote <OUTPUT_PATH>' plus the same JSON in one json code block. The JSON always has: collector,
window, collector_summary, candidates_considered, items (at most 5, each with story_key, title,
summary, url, source, published_at, score, why_it_matters), sources_checked.
Send every collector the SAME window. Every collector does a full pass of all its sources on every
call, so never ask a collector to shorten, sample or skip sources. Each collector returns only its
top 5 weighted items plus its own short summary. Use story_key and URLs to remove the same story
reported by two collectors."""


def load_specs() -> dict:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    return {name: importlib.import_module(name).SPEC for name in COLLECTORS}


def built_collectors() -> dict:
    """Collectors that are provisioned (have an agent ID) and are not just a plan."""
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    specs = load_specs()
    return {k: {"spec": specs[k], "agent_id": state[k]["agent_id"]}
            for k in specs
            if specs[k].get("status") != "planned" and state.get(k, {}).get("agent_id")}


def roster_entries() -> list:
    """For the coordinator: multiagent.subagents.predefined_agents. No version pins the latest
    collector version at the moment the coordinator is saved."""
    return [{"type": "agent", "id": c["agent_id"]} for c in built_collectors().values()]


if __name__ == "__main__":
    for name, spec in load_specs().items():
        print(f"{name:14s} status={spec.get('status', '?'):8s} {spec['name']}")
    print("roster:", roster_entries())
