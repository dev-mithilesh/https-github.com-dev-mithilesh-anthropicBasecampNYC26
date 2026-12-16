# Collectors

Each collector is a small, focused agent the coordinator will call later. Until the coordinator exists, each of us builds and tests our collector on its own with `run_collector.py`.

> **Status: prototype (beta).** The Social Media Collector is the first build and the reference for how we build collectors. Its build style and method (minimal agent, knowledge in the skill, weighted top 5, own summary, window since the last run, output check) are meant to be reviewed and reused by the other collectors, which apply the same methodology to different subjects and news intake parameters (sources, weighting, caps). Expect the method to change after that review.

## Our goal, the template's rigor

We are not using the template's RFP intake (Deal Desk) scenario. Our goal is our own: a daily AI news report from a coordinator plus collector agents. What we keep from the template is its process and guardrails:

| Template guardrail | How the collectors keep it |
|---|---|
| Coordinator plus focused specialists, one skill each | One minimal collector agent per source type, each with one skill |
| Skills attached before the coordinator is created (the coordinator pins agent versions) | `run_collector.py` uploads the skill and attaches it when it creates or updates the agent; build the coordinator only after the collectors exist |
| Safe to re-run | Environment, skill and agent are reused when unchanged, updated when changed, never duplicated |
| Deliverables only from `/mnt/session/outputs/` | Each collector writes exactly one JSON file there |
| Verify the output, don't trust that it ran | `run_collector.py` checks the output (5 items max, URL and in-window date on each, summary present) and only a passing run advances the window |
| Synthetic data so the demo always works | To do: save one passing output per collector as a frozen sample for the demo |
| Fictional or public data only, no secrets in the repo | Public sources only; `.env` and per-person ID files are git-ignored |

## Conventions every collector follows

- **Minimal agent, knowledge in the skill.** The agent spec (`collectors/<name>.py`) holds only a short system prompt, the model and the tools. How to collect lives in `skills/<name>-collector/SKILL.md`.
- **Model:** Claude Haiku 5.5 at **medium effort with reasoning** is the team standard: `"model": {"id": "claude-haiku-5-5", "effort": "medium"}`. Managed Agents runs reasoning (adaptive thinking) by default, and effort is pinned explicitly so it doesn't drift. Sonnet 5.5 (`claude-sonnet-5-5`) only if a collector really needs more judgment.
- **Window:** the run message gives `WINDOW_START` and `WINDOW_END` in UTC. Nothing outside the window is reported. The window runs from the end of the last successful run to now; the first run (manual or queued) covers the last 24 hours. `run_collector.py` keeps this per collector for testing; the coordinator should own it later and pass one window to every collector.
- **Full pass every time:** check every source in the skill on every run, whoever calls the collector and however the task is worded. List each in `sources_checked` (`ok`, `empty` or `failed`) under the name the skill gives it; the spec's `required_sources` makes the check fail if one is missing. (Added after the first coordinator test, where the collector did a much thinner pass when called by the coordinator.)
- **Weighted, max 5:** score every candidate with the skill's weighting and return only the 5 best. Fewer is fine; never pad. Only these 5 items and the collector's summary go to the coordinator.
- **Lane minimums when the team asks for them:** a spec can require a minimum number of items of one kind (`min_items_where`), for example at least 2 retail items for GPU pricing.
- **Own summary:** each collector writes a 2 to 3 sentence `collector_summary` of its findings.
- **De-duplicate by story, not by link:** one real-world event is one item, whatever the number of outlets, threads and headlines. Pick the primary source as the link, list the others in `also_seen_at`, and give every item a `story_key` (an `org-event` slug) so the coordinator can also remove a story two collectors both report. `run_collector.py` fails a run with a shared `story_key` or a shared link, and warns (without failing) when two titles share most of their words, because two different launches from one company can read alike.
- **Call contract:** every collector accepts the same task message, `WINDOW_START`, `WINDOW_END` and optional `OUTPUT_PATH`, and replies with `Wrote <OUTPUT_PATH>` plus the same JSON in one json code block. The full text is `CALL_CONTRACT` in `collectors/registry.py`.
- **A `description` the coordinator can read:** the coordinator chooses whom to call from each agent's name and description, so the description says what the collector covers and what to send it.
- **One output file** in `/mnt/session/outputs/<name>.json` with the shape below, so the coordinator can merge collectors without special cases. The coordinator shares the collectors' filesystem, so it can read the file directly.

```json
{
  "collector": "<name>",
  "window": {"start": "...", "end": "..."},
  "collector_summary": "...",
  "candidates_considered": 0,
  "items": [{"story_key": "org-event-slug", "title": "", "summary": "", "url": "", "source": "", "published_at": "", "score": 0, "score_breakdown": {}, "why_it_matters": "", "also_seen_at": []}],
  "sources_checked": [{"source": "", "status": "ok | failed | empty", "items_in_window": 0}]
}
```

## Add your collector

1. Copy `collectors/social_media.py` to `collectors/<name>.py` and change `key`, `status`, `name`, `description`, `skill_dir`, `output_file` and the system prompt. Use `status: "planned"` until it's ready to run.
2. Write `skills/<name>-collector/SKILL.md` (YAML header with `name` and `description`, then the call contract, sources, de-duplication, weighting, rules, output and reply). `skills/social-media-collector/SKILL.md` is the reference.
3. Add the module name to `COLLECTORS` in `collectors/registry.py`.
4. Run it alone: `python collectors/run_collector.py <name>`. It reports `CHECK: passed` when the output has at most 5 items, no duplicate stories, a URL, `story_key` and in-window date on each item, plus a summary.
5. Test it the way the coordinator will call it: `python collectors/test_coordinator_call.py <name>`. A small test coordinator delegates to your collector with the call contract and checks the result; it reports `TEST: passed`.

## For the swarmmaster coordinator (later)

- Build the coordinator only after the collectors exist, and re-save it whenever a collector changes; it pins each collector's version when it is saved (template rule).
- Roster: `registry.roster_entries()` gives `multiagent.subagents.predefined_agents` for every built collector.
- Prompt: include `registry.CALL_CONTRACT`, send every collector the same window, then de-duplicate across collectors by `story_key` and URL.
- `collectors/test_coordinator_call.py` shows a working roster and delegation in a few lines.

## Plans

- `collectors/plans/gpu_pricing.md`: GPU Pricing Collector (planned): retail cards with 16 to 32 GB of VRAM plus cloud GPU rentals, not only Amazon.

## Collectors

| Collector | Owner | Model | Sources | Status |
|---|---|---|---|---|
| `social_media` | Gio | Haiku 5.5, medium, reasoning | Hacker News, Lobsters, Anthropic News, Claude Blog, Claude Platform release notes, Claude Code releases, web search for X / Reddit / LinkedIn chatter | Prototype (beta), test runs passing; Anthropic capped at 2 of 5 |
| `gpu_pricing` | Gio | Haiku 5.5, medium, reasoning | Retail cards with 16 to 32 GB of VRAM (web search plus retailer pages, optional Best Buy API) and cloud GPU rentals (AWS price files and What's New, SkyPilot catalog, Vast.ai); at least 2 of 5 items retail | Beta: live test passing; current prices reported as baseline items until price history (plan step G2) is wired |
| `stocks` | Mithilesh (skill), Gio (spec) | Haiku 5.5, medium, reasoning | `skills/stocks-collector/` unchanged: price script for the whole universe plus themed web searches | Beta wrapper: replies in the call contract; news and moves only, no buy or sell picks |
| `news` | pavan4awsus-debug (skill), Gio (spec) | Haiku 5.5, medium, reasoning | `skills/news-collector/` unchanged: model releases, research and benchmarks, open source, industry and policy, original sources | Beta wrapper: replies in the call contract; full pass of all four areas |
| `video` | Kevin | Haiku 5.5, medium, reasoning | 29 vetted AI YouTube channels via RSS (independent news, research explainers, tool reviewers, official labs); descriptions; subscriber counts from channel pages | Beta, live test run passing; one item per channel; lengths unverified in the cloud sandbox (YouTube blocks watch pages there) |

### Video collector notes

- One item per channel by design, so the top 5 is a mix of sources.
- Shorts are detected from the feed's `/shorts/` link and dropped as `short_video`.
- In the cloud sandbox YouTube returns a bot check for watch pages, so durations are unverified (`duration_verified: false`) and livestreams are caught by title and description wording.
- Off-topic videos are dropped as `not_ai_related`.
- Extra item fields beyond the team contract: `topic`, `channel`, `subscribers`, `subscribers_verified`, `views`, `duration_seconds`, `duration_verified`, plus top-level `dropped` and `dropped_counts` (out-of-window videos are only counted).
