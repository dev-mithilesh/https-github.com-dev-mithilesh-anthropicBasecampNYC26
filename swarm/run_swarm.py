"""Run the AI News Swarm once, by hand. Not scheduled.

    python swarm/run_swarm.py                          # asks once for optional guidance, then runs
    python swarm/run_swarm.py "focus on AI regulation" # guidance given up front, no questions
    python swarm/run_swarm.py --yes                    # no guidance, no questions: just the latest AI news
    python swarm/run_swarm.py --no-publish             # run and print, but don't update the site

What happens, with no further input from you:
1. Provisions (or reuses) the cloud environment, every built collector and the Swarmmaster coordinator.
   The coordinator is re-saved every run so it pins the collectors' latest versions (template rule).
2. Starts one session on the Swarmmaster with the window and your guidance. The Swarmmaster calls
   every collector in parallel, checks each returned at most 5 items, removes cross-collector
   duplicates and writes report.json.
3. Downloads the report and every collector's file, and re-checks them here (at most 5 items per
   collector, no duplicate stories, full pass, in-window dates).
4. Adds the run to the GitHub Pages site (gh-pages branch): a new page for this run, the run history,
   search and sidebar are rebuilt, plus demo.html (the whole site in one file), then committed and pushed.
5. Prints the news.

Window: from the end of the last successful swarm run to now; the first run covers 24 hours.
Needs ANTHROPIC_API_KEY (shell or local .env) and multi-agent access on the key's workspace.
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "collectors"))
sys.path.insert(0, str(HERE))
import registry  # noqa: E402
import run_collector as rc  # noqa: E402
import pages as swarm_site  # noqa: E402  (not "site": that name is Python's own startup module)
import swarmmaster  # noqa: E402
from anthropic import Anthropic  # noqa: E402

ROOT = rc.ROOT
SITE_DIR = ROOT / ".swarm-site"          # git worktree of the gh-pages branch (git-ignored)
PAGES_BRANCH = "gh-pages"


def ask_once(args) -> str:
    if args.guidance:
        return " ".join(args.guidance).strip()
    if args.yes or not sys.stdin.isatty():
        return ""
    print("AI News Swarm. Press Enter to gather the latest AI news, or type what to focus on.")
    return input("Guidance (optional): ").strip()


def provision(client: Anthropic, all_state: dict):
    """Environment, every non-planned collector, then the Swarmmaster with the built roster."""
    environment_id = rc.ensure_environment(client)
    specs = registry.load_specs()
    collectors = {}
    for key, spec in specs.items():
        if spec.get("status") == "planned":
            print(f"Skipping {spec['name']} (planned)")
            continue
        state = all_state.setdefault(key, {})
        skill_id = rc.ensure_skill(client, spec, state)
        agent = rc.ensure_agent(client, spec, state, skill_id)
        collectors[key] = {"spec": spec, "agent": agent}
    rc.STATE.write_text(json.dumps(all_state, indent=2))
    if not collectors:
        raise SystemExit("No collectors are ready (all planned). Nothing to run.")
    roster = [{"type": "agent", "id": c["agent"].id} for c in collectors.values()]
    spec = swarmmaster.SPEC
    fields = dict(name=spec["name"], description=spec["description"], model=spec["model"], system=spec["system"],
                  tools=spec["tools"], multiagent=swarmmaster.multiagent_config(roster),
                  metadata={"hackathon": "partner-basecamp-2026", "track": "specialist-swarm", "role": "coordinator"})
    st = all_state.setdefault("_swarmmaster", {})
    if st.get("agent_id"):
        current = client.beta.agents.retrieve(st["agent_id"])
        coord = client.beta.agents.update(st["agent_id"], version=current.version, **fields)
        print(f"Swarmmaster updated: {coord.id} (version {coord.version}), roster: {', '.join(collectors)}")
    else:
        coord = client.beta.agents.create(**fields)
        st["agent_id"] = coord.id
        print(f"Swarmmaster created: {coord.id}, roster: {', '.join(collectors)}")
    rc.STATE.write_text(json.dumps(all_state, indent=2))
    return environment_id, collectors, coord


def kickoff(collectors: dict, start: datetime, end: datetime, guidance: str) -> str:
    lines = [f"- {c['spec']['name']} (key {k}): OUTPUT_PATH=/mnt/session/outputs/{c['spec']['output_file']}"
             for k, c in collectors.items()]
    g = " ".join(guidance.split())
    return ("Gather the latest AI news now.\n"
            f"WINDOW_START={rc.iso_z(start)}\nWINDOW_END={rc.iso_z(end)}\n"
            + (f"GUIDANCE={g}\n" if g else "GUIDANCE=(none: general AI news)\n")
            + "Collectors to call, all in parallel:\n" + "\n".join(lines))


def stream(client: Anthropic, session_id: str, message: str) -> None:
    with client.beta.sessions.events.stream(session_id=session_id) as s:
        client.beta.sessions.events.send(
            session_id=session_id,
            events=[{"type": "user.message", "content": [{"type": "text", "text": message}]}])
        for event in s:
            t = event.type
            if t == "session.thread_created":
                print(f"  [collector thread] {event.agent_name}")
            elif t == "agent.thread_message_sent":
                print(f"  [swarmmaster -> {event.to_agent_name}]")
            elif t == "agent.thread_message_received":
                print(f"  [{event.from_agent_name} -> swarmmaster]")
            elif t in ("agent.tool_use", "agent.mcp_tool_use") and getattr(event, "evaluated_permission", None) == "ask":
                client.beta.sessions.events.send(session_id=session_id, events=[
                    {"type": "user.tool_confirmation", "tool_use_id": event.id, "result": "deny"}])
                print(f"  [denied paused call: {getattr(event, 'name', '?')}]")
            elif t == "session.status_idle":
                if getattr(getattr(event, "stop_reason", None), "type", None) != "requires_action":
                    break
            elif t == "session.status_terminated":
                print("  [session terminated]")
                break


def download(client: Anthropic, session_id: str, out_dir: Path) -> list:
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for _ in range(5):
        files = [f for f in client.beta.files.list(scope_id=session_id, betas=["managed-agents-2026-04-01"]).data
                 if getattr(f, "downloadable", True)]
        if any(f.filename == "report.json" for f in files):
            break
        time.sleep(2)
    for f in files:
        client.beta.files.download(f.id).write_to_file(str(out_dir / f.filename))
    return [f.filename for f in files]


def client_checks(collectors: dict, report: dict, out_dir: Path) -> dict:
    """Re-check every collector's own file here, independent of what the Swarmmaster says."""
    results = {}
    for key, c in collectors.items():
        path = out_dir / c["spec"]["output_file"]
        if not path.exists():
            results[key] = {"passed": False, "problems": ["no output file from this collector"]}
            continue
        problems = rc.validate_output(c["spec"], json.loads(path.read_text()))
        results[key] = {"passed": not problems, "problems": problems}
    for s in report.get("sections") or []:
        if len(s.get("items") or []) > 5:
            results.setdefault(s.get("collector", "?"), {"passed": False, "problems": []})
            results[s.get("collector", "?")]["passed"] = False
            results[s.get("collector", "?")]["problems"].append(f"report section has {len(s['items'])} items, max is 5")
    return results


def git(*a, cwd=ROOT, check=True):
    return subprocess.run(["git", *a], cwd=cwd, check=check, text=True, capture_output=True)


def publish(record: dict) -> str:
    """Adds this run to the gh-pages worktree, rebuilds the site, commits and pushes."""
    have_remote = git("ls-remote", "--exit-code", "--heads", "origin", PAGES_BRANCH, check=False).returncode == 0
    if not (SITE_DIR / ".git").exists():
        if have_remote:
            git("fetch", "origin", f"{PAGES_BRANCH}:{PAGES_BRANCH}", check=False)
            git("worktree", "add", str(SITE_DIR), PAGES_BRANCH)
        else:
            git("worktree", "add", "--orphan", "-b", PAGES_BRANCH, str(SITE_DIR))
    elif have_remote:
        git("pull", "--ff-only", "origin", PAGES_BRANCH, cwd=SITE_DIR, check=False)
    runs_dir = SITE_DIR / "data" / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    (runs_dir / f"{record['run_id']}.json").write_text(json.dumps(record, indent=2))
    swarm_site.build_site(SITE_DIR)
    git("add", "-A", cwd=SITE_DIR)
    git("commit", "-m", f"News run {record['run_id']}", cwd=SITE_DIR, check=False)
    push = git("push", "-u", "origin", PAGES_BRANCH, cwd=SITE_DIR, check=False)
    return "pushed" if push.returncode == 0 else f"push failed: {push.stderr.strip()[:300]}"


def print_news(report: dict) -> None:
    print("\n" + "=" * 72)
    print("AI NEWS")
    print("=" * 72)
    print(report.get("headline_summary", "") + "\n")
    for i, s in enumerate(report.get("top_stories") or [], 1):
        print(f"{i}. {s.get('title')}  [{s.get('collector')}, score {s.get('score')}]\n   {s.get('url')}")
    for sec in report.get("sections") or []:
        print(f"\n-- {sec.get('name') or sec.get('collector')} ({sec.get('status')}) --")
        print(sec.get("collector_summary", ""))
        for it in sec.get("items") or []:
            print(f"  * {it.get('title')} ({it.get('score')})  {it.get('url')}")


def main() -> None:
    p = argparse.ArgumentParser(description="Run the AI News Swarm once, by hand.")
    p.add_argument("guidance", nargs="*", help="optional guidance that steers the news (one input, no follow-up questions)")
    p.add_argument("--yes", action="store_true", help="don't ask for guidance; just gather the latest AI news")
    p.add_argument("--hours", type=float, default=None, help="override the window: last N hours")
    p.add_argument("--no-publish", action="store_true", help="don't update the GitHub Pages site")
    args = p.parse_args()

    guidance = ask_once(args)          # the only input the person gives
    rc.load_key()
    client = Anthropic()
    all_state = json.loads(rc.STATE.read_text()) if rc.STATE.exists() else {}
    environment_id, collectors, coord = provision(client, all_state)

    end = datetime.now(timezone.utc).replace(microsecond=0)
    last = all_state.get("_swarmmaster", {}).get("last_window_end")
    if args.hours is not None:
        start = end - timedelta(hours=args.hours)
        window_mode = f"manual: the last {args.hours:g} hours (--hours)"
    elif last:
        start = datetime.fromisoformat(last.replace("Z", "+00:00"))
        window_mode = f"since the last successful run, which ended {last}"
    else:
        start = end - timedelta(hours=24)
        window_mode = "first run: the last 24 hours"
    run_id = end.strftime("%Y%m%dT%H%MZ")
    print(f"\nRun {run_id}: window {rc.iso_z(start)} to {rc.iso_z(end)}; guidance: {guidance or '(none)'}")

    session = client.beta.sessions.create(
        agent={"type": "agent", "id": coord.id, "version": coord.version},
        environment_id=environment_id, async_tools={"type": "enabled"},
        title=f"AI News Swarm run {run_id}")
    print(f"Session {session.id}\nTrace: https://platform.claude.com/workspaces/default/agents/sessions/{session.id}")
    stream(client, session.id, kickoff(collectors, start, end, guidance))

    out_dir = ROOT / "outputs" / "swarm" / run_id
    names = download(client, session.id, out_dir)
    print(f"\nDownloaded: {', '.join(names) or 'nothing'}")
    report_path = out_dir / "report.json"
    if not report_path.exists():
        raise SystemExit("No report.json from the Swarmmaster. Check the trace link above. The window was not advanced.")
    report = json.loads(report_path.read_text())
    checks = client_checks(collectors, report, out_dir)
    for k, c in checks.items():
        print(f"CHECK {k}: " + ("passed" if c["passed"] else "FAILED: " + "; ".join(c["problems"])))

    record = {"run_id": run_id, "created_at": rc.iso_z(end), "window": {"start": rc.iso_z(start), "end": rc.iso_z(end)},
              "guidance": guidance, "session_id": session.id, "report": report,
              "collectors": {k: json.loads((out_dir / c["spec"]["output_file"]).read_text())
                             for k, c in collectors.items() if (out_dir / c["spec"]["output_file"]).exists()},
              "client_checks": checks,
              # Every registered collector, so the site can show a tab for ones not in this run.
              "roster": {k: {"name": s["name"], "status": s.get("status", ""), "in_run": k in collectors}
                         for k, s in registry.load_specs().items()},
              # The settings this run used, shown on the site's Checks tab.
              "params": {"window_mode": window_mode, "run_by": "hand (python swarm/run_swarm.py); there is no schedule",
                         "swarmmaster_model": swarmmaster.SPEC["model"],
                         "collectors": {k: {"name": c["spec"]["name"], "model": c["spec"]["model"],
                                            "required_sources": c["spec"].get("required_sources", []),
                                            "max_anthropic_items": c["spec"].get("max_anthropic_items"),
                                            "min_items_where": c["spec"].get("min_items_where") or {}}
                                        for k, c in collectors.items()}}}
    (out_dir / "run.json").write_text(json.dumps(record, indent=2))

    if all(c["passed"] for c in checks.values()):
        all_state.setdefault("_swarmmaster", {})["last_window_end"] = rc.iso_z(end)
        rc.STATE.write_text(json.dumps(all_state, indent=2))
    else:
        print("Some checks failed: the run is still published (marked on its Checks tab), but the window is not advanced.")

    if not args.no_publish:
        print(f"Site: {publish(record)} (branch {PAGES_BRANCH}, run page runs/{run_id}.html)")
    print_news(report)


if __name__ == "__main__":
    main()
