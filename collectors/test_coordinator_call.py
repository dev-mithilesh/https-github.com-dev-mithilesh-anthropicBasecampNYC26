"""Proves a collector can be called the way the swarmmaster coordinator will call it.

It builds a small TEST coordinator (not the real swarmmaster) whose roster is the built collectors
from registry.py, asks it to delegate to one collector with the standard call contract, then checks
the collector's output file with the same checks run_collector.py uses.

Usage (repo root, ANTHROPIC_API_KEY in the shell or a local .env):
    python collectors/run_collector.py social_media          # build the collector first
    python collectors/test_coordinator_call.py social_media  # then test the coordinator call

Needs multi-agent access on the key's workspace. The test does not move any collector's
saved window forward.
"""

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import registry  # noqa: E402
import run_collector as rc  # noqa: E402
from anthropic import Anthropic  # noqa: E402

TEST_COORDINATOR = {
    "name": "Swarmmaster test harness",
    "description": "Test stand-in for the swarm coordinator. Delegates to collectors and reports whether each answered correctly.",
    # Haiku keeps the test cheap; the real swarmmaster's model is still a team decision.
    "model": {"id": "claude-haiku-5-5", "effort": "medium"},
    "system": (
        "You are a test harness standing in for the AI news swarm coordinator. When you are asked to "
        "call a collector, forward it the task message you were given, word for word, including its "
        "full-pass instruction and the WINDOW_START, WINDOW_END and OUTPUT_PATH lines. Never tell a "
        "collector to shorten, sample or skip sources. Wait for its reply. Then read the file "
        "at OUTPUT_PATH and reply with one line per collector: 'COLLECTOR <name>: OK <n> items' or "
        "'COLLECTOR <name>: FAILED <reason>'. Do not collect anything yourself.\n\n" + registry.CALL_CONTRACT
    ),
    "tools": [{
        "type": "agent_toolset_20260401",
        "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
        "configs": [{"name": "web_fetch", "enabled": False}, {"name": "web_search", "enabled": False}],
    }],
}


def ensure_test_coordinator(client: Anthropic, all_state: dict):
    roster = registry.roster_entries()
    if not roster:
        raise SystemExit("No built collectors found. Run collectors/run_collector.py <collector> first.")
    fields = dict(
        **TEST_COORDINATOR,
        multiagent={
            "type": "multiagent_20261001",
            "subagents": {"type": "enabled", "predefined_agents": roster,
                          "inline_agents": {"type": "disabled"}},  # only the listed collectors
            "workflows": {"type": "disabled"},                    # a single delegation; keep the test cheap
        },
        metadata={"hackathon": "partner-basecamp-2026", "track": "specialist-swarm", "role": "test-coordinator"},
    )
    state = all_state.setdefault("_test_coordinator", {})
    if state.get("agent_id"):
        current = client.beta.agents.retrieve(state["agent_id"])
        # Always re-save, so the roster re-pins the collectors' latest versions.
        agent = client.beta.agents.update(state["agent_id"], version=current.version, **fields)
        print(f"Test coordinator updated: {agent.id} (version {agent.version})")
    else:
        agent = client.beta.agents.create(**fields)
        state["agent_id"] = agent.id
        print(f"Test coordinator created: {agent.id}")
    rc.STATE.write_text(json.dumps(all_state, indent=2))
    return agent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("collector", help="collector to call, e.g. social_media")
    parser.add_argument("--hours", type=float, default=24.0)
    args = parser.parse_args()

    built = registry.built_collectors()
    if args.collector not in built:
        raise SystemExit(f"{args.collector} is not built yet. Run collectors/run_collector.py {args.collector} first.")
    spec = built[args.collector]["spec"]

    rc.load_key()
    client = Anthropic()
    all_state = json.loads(rc.STATE.read_text())
    environment_id = rc.ensure_environment(client)
    coordinator = ensure_test_coordinator(client, all_state)

    end = datetime.now(timezone.utc).replace(microsecond=0)
    start = end - timedelta(hours=args.hours)
    task = f"Call the {spec['name']} with this task:\n{rc.call_message(spec, start, end)}"
    session = client.beta.sessions.create(
        agent={"type": "agent", "id": coordinator.id, "version": coordinator.version},
        environment_id=environment_id,
        async_tools={"type": "enabled"},
        title=f"Coordinator call test: {spec['name']} {end:%Y-%m-%d %H:%M}Z",
    )
    print(f"Session {session.id}\nTrace: https://platform.claude.com/workspaces/default/agents/sessions/{session.id}\n")

    delegated = replied = False
    with client.beta.sessions.events.stream(session_id=session.id) as stream:
        client.beta.sessions.events.send(
            session_id=session.id,
            events=[{"type": "user.message", "content": [{"type": "text", "text": task}]}],
        )
        for event in stream:
            t = event.type
            if t == "session.thread_created":
                print(f"[thread created]  {event.agent_name}")
            elif t == "agent.thread_message_sent":
                delegated = True
                print(f"[delegate ->]     {event.to_agent_name}")
            elif t == "agent.thread_message_received":
                replied = True
                print(f"[reply <-]        {event.from_agent_name}")
            elif t == "agent.message":
                for block in event.content:
                    if getattr(block, "type", None) == "text":
                        print(block.text, end="", flush=True)
            elif t in ("agent.tool_use", "agent.mcp_tool_use") and getattr(event, "evaluated_permission", None) == "ask":
                client.beta.sessions.events.send(
                    session_id=session.id,
                    events=[{"type": "user.tool_confirmation", "tool_use_id": event.id, "result": "deny"}],
                )
                print(f"\n[denied paused call: {getattr(event, 'name', '?')}]")
            elif t == "session.status_idle":
                if getattr(getattr(event, "stop_reason", None), "type", None) != "requires_action":
                    print("\n[coordinator finished]")
                    break
            elif t == "session.status_terminated":
                print("\n[session terminated]")
                break

    out_dir = rc.ROOT / "outputs" / "_coordinator_test" / f"{end:%Y%m%dT%H%MZ}"
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for _ in range(4):
        files = [f for f in client.beta.files.list(scope_id=session.id, betas=["managed-agents-2026-04-01"]).data
                 if getattr(f, "downloadable", True)]
        if files:
            break
        time.sleep(2)
    for f in files:
        client.beta.files.download(f.id).write_to_file(str(out_dir / f.filename))
        print(f"saved {out_dir / f.filename}")

    print(f"\nTEST: coordinator delegated to the collector: {'yes' if delegated else 'NO'}")
    print(f"TEST: collector replied to the coordinator: {'yes' if replied else 'NO'}")
    ok = delegated and replied and rc.check_output(spec, out_dir)
    print("TEST: " + ("passed" if ok else "FAILED"))


if __name__ == "__main__":
    main()
