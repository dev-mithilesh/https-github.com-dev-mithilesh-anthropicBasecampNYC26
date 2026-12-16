# Video Collector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the team's video collector: a Haiku 5.5 agent plus one skill that returns at most 5 de-duplicated, top-level AI YouTube topics from the last window, with no YouTube API key.

**Architecture:** Follows the team's collector convention (PR #3): `collectors/video.py` holds the agent spec, `skills/video-collector/` holds the knowledge. The skill ships a stdlib-only script that reads allowlisted channels' RSS feeds, applies the window and filters in code, and prints a candidate pack. Haiku groups candidates by story, writes the summaries, and writes `/mnt/session/outputs/video.json`; the same script validates that file before the agent finishes.

**Tech Stack:** Python 3 stdlib only in the skill script (`urllib`, `xml`, `re`, `difflib`, `json`, `html`). `pytest` for tests, run with `uv run --with pytest pytest`. Anthropic Managed Agents via the team's existing `collectors/run_collector.py`.

**Spec:** `docs/superpowers/specs/2026-12-16-video-collector-design.md` (the "Update 2" section wins where it conflicts with earlier sections).

## Global Constraints

- Window comes from the run message as `WINDOW_START` and `WINDOW_END` (UTC ISO, `Z` suffix). A video qualifies when `start <= published_at <= end`.
- At most **5 items**, one per topic, ranked by **views per hour** since publication, with **at most one item per channel** (a mix of sources; never relax the cap to reach five). The allowlist itself is a mix: no more than about a quarter of channels from AI labs, and no single company or creator dominating.
- Subscriber floor **100,000**. Minimum duration **180 seconds**. No Shorts, no live or live-replay content.
- Model: `claude-haiku-5-5`, medium effort (confirm whether the agent spec accepts an effort setting; if not, say so in the README row).
- Skill script uses the Python standard library only. No YouTube Data API. No API key for YouTube.
- Output file: exactly `/mnt/session/outputs/video.json`. Plain ASCII in the agent's own text, straight quotes, no em or en dashes (team style).
- Team contract (read from `collectors/README.md`, `collectors/registry.py` and `collectors/run_collector.py` on the base branch `origin/feat/collector-swarm-ready`; it wins over anything below that conflicts): the call message is `WINDOW_START=<UTC ISO>`, `WINDOW_END=<UTC ISO>`, optional `OUTPUT_PATH=/mnt/session/outputs/video.json`; the collector writes the file and replies `Wrote <OUTPUT_PATH>` plus the same JSON in one json code block. Every item has `story_key` (an `org-event` slug, unique within the reply), `title`, `summary`, `url`, `source`, `published_at`, `score`, `score_breakdown`, `why_it_matters`, `also_seen_at` (a list of URL strings; this replaces the earlier `also_covered_by`). The agent spec has `status` ("beta") and a `description` the coordinator reads to choose whom to call. `run_collector.py` also fails a reply when two items share a `story_key`, a URL (including `also_seen_at`), or have titles whose non-stopword word sets overlap by Jaccard >= 0.5.
- Never invent items, dates, links, view counts or subscriber numbers.
- Reason codes for `dropped`: `outside_window`, `no_timestamp`, `below_subscriber_floor`, `hidden_subscribers`, `too_short`, `short_video`, `livestream`, `unverifiable_duration`, `not_ai_related`, `duplicate_topic`, `channel_cap`, `below_top_5`.
- Work on a branch based on `feat/social-media-collector` in a local clone of `dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26`. The user has read-only access: pushing needs a fork and the user's go-ahead (Task 6).
- Commit messages end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

- A channel's feed returns an error, an empty body or malformed XML: that channel is recorded `failed` in `channels_checked`, the others still run, the run does not crash (Task 4).
- A feed entry with a missing or timezone-less timestamp: dropped as `no_timestamp`, never assumed to be in the window (Task 1).
- Titles with HTML entities (`&quot;`, `&amp;`) and differing case or punctuation: unescaped, and still collapsed as duplicates (Tasks 1 and 3).
- Watch page or channel page that can't be parsed (blocked, consent page, layout change): duration unreadable means the item is dropped as `unverifiable_duration` (never passes as "full video"); subscribers unreadable falls back to the allowlist snapshot with `subscribers_verified: false` (Tasks 2 and 3).
- Zero qualifying videos: a valid reply with `items: []` and a summary saying so, and a window shorter than 24 hours is honored (Tasks 4 and 5).

---

### Task 1: Clone the team repo and parse RSS feeds with the window filter

**Files:**
- Create: `skills/video-collector/scripts/video_feed.py`
- Create: `tests/fixtures/feed_sample.xml`
- Test: `tests/test_video_feed.py`

Setup (do first): `git clone https://github.com/dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26 team-repo` inside `day2/hackathon/`, then `git switch -c feat/video-collector origin/feat/social-media-collector`. All later paths are relative to `team-repo/`. Add `tests/` to the repo if absent.

**Interfaces:**
- Produces:
  - `parse_feed(xml_text: str) -> list[dict]`. Each dict: `video_id: str`, `title: str` (HTML-unescaped), `url: str`, `channel: str`, `published_at: datetime | None` (timezone-aware UTC, `None` when missing or naive), `views: int | None`.
  - `parse_iso(value: str) -> datetime` (accepts `Z` suffix, returns aware UTC; raises `ValueError` when naive or malformed).
  - `in_window(published_at: datetime | None, start: datetime, end: datetime) -> bool` (inclusive both ends; `None` is `False`).

- [ ] **Step 1: Save a fixture** `tests/fixtures/feed_sample.xml` copied from a real feed (fetch one channel's feed with `curl`) and edit it by hand to contain 4 entries: one normal, one with `&quot;` in the title, one with no `<published>` element, one with a `<published>` that has no timezone offset.
- [ ] **Step 2: Write failing tests** in `tests/test_video_feed.py`: `test_parse_feed_extracts_fields` (id, url, channel, aware UTC time, int views), `test_parse_feed_unescapes_title` (no `&quot;` left), `test_parse_feed_missing_or_naive_timestamp_is_none`, `test_in_window_inclusive_bounds` (exactly start and exactly end are `True`; one second outside is `False`), `test_in_window_none_is_false`, `test_parse_iso_rejects_naive`.
- [ ] **Step 3: Run** `uv run --with pytest pytest tests/test_video_feed.py -v`. Expected: FAIL (module not found).
- [ ] **Step 4: Implement** the three functions in `video_feed.py` with `xml.etree.ElementTree` and the Atom and `media`/`yt` namespaces. A feed that fails to parse raises `ValueError` (Task 4 catches it).
- [ ] **Step 5: Run the tests.** Expected: all PASS.
- [ ] **Step 6: Commit** `feat(video): parse channel RSS feeds and window filter`.

### Task 2: Page parsers for duration, live status, Shorts and subscribers

**Files:**
- Modify: `skills/video-collector/scripts/video_feed.py`
- Create: `tests/fixtures/watch_sample.html`, `tests/fixtures/channel_sample.html` (trimmed real pages: only the JSON fragments the parsers read, plus one blocked/consent-page variant each)
- Test: `tests/test_video_feed.py`

**Interfaces:**
- Produces:
  - `parse_watch_page(html: str) -> dict` returning `{"duration_seconds": int | None, "is_live": bool | None}` from `"lengthSeconds":"N"` and `"isLiveContent":true|false`.
  - `parse_subscribers(text: str) -> int | None` for `"461K"`, `"1.2M"`, `"12,345 subscribers"`, `"3.4K subscribers"`; `None` for anything else.
  - `parse_channel_page(html: str) -> int | None` (subscriber count from the page's `subscriberCountText`).
  - `fetch_text(url: str, timeout: float = 20) -> str` (browser-like User-Agent, `Accept-Language: en-US`; raises on HTTP error).
  - `is_short(video_id: str) -> bool | None`: requests `https://www.youtube.com/shorts/<id>` without following redirects; `True` on 200, `False` on 3xx, `None` on any other outcome.

- [ ] **Step 1: Write failing tests:** `test_parse_watch_page_duration_and_live`, `test_parse_watch_page_blocked_returns_nones`, `test_parse_subscribers_variants` (`"461K"` is 461000, `"1.2M"` is 1200000, `"12,345 subscribers"` is 12345, `"hidden"` is `None`), `test_parse_channel_page_reads_count_and_handles_consent_page`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** the parsers as pure functions with regexes; implement `fetch_text` and `is_short` with `urllib.request` (a small `HTTPRedirectHandler` subclass that returns `None` from `redirect_request` is the way to observe the 303).
- [ ] **Step 4: Run, expect PASS.** Then run one live check by hand: `python -c` calling `is_short`, `parse_watch_page(fetch_text(...))` and `parse_channel_page(...)` against a real video and channel; expect duration, `is_live` false, `is_short` false and a subscriber count.
- [ ] **Step 5: Commit** `feat(video): page parsers for duration, shorts and subscribers`.

### Task 3: Filtering, de-duplication, ranking and the five-item cap

**Files:**
- Modify: `skills/video-collector/scripts/video_feed.py`
- Test: `tests/test_video_feed.py`

**Interfaces:**
- Consumes: Task 1 and 2 dict shapes. A candidate dict extends a feed entry with `subscribers: int | None`, `subscribers_verified: bool`, `duration_seconds: int | None`, `is_live: bool | None`, `is_short: bool | None`.
- Produces:
  - `normalize_title(title: str) -> str` (lowercase, strip punctuation, collapse whitespace).
  - `dedupe(candidates: list[dict], threshold: float = 0.85) -> tuple[list[dict], list[dict]]` returns `(kept, dropped)`. Same `video_id`, or `difflib.SequenceMatcher` ratio on normalized titles at or above `threshold`, collapses to the entry with the most views. Dropped entries get `reason: "duplicate_topic"`.
  - `views_per_hour(views: int | None, published_at: datetime, now: datetime) -> float` (`0.0` for `None` views; minimum age of 1 hour to avoid divide-by-zero spikes).
  - `apply_filters(candidates, start, end, floor=100_000, min_duration=180) -> tuple[list[dict], list[dict]]` returns `(passed, dropped)`. Each dropped item is `{"title", "url", "reason"}` using the reason codes in Global Constraints; order of checks: `no_timestamp`, `outside_window`, `short_video`, `livestream`, `unverifiable_duration`, `too_short`, `hidden_subscribers`, `below_subscriber_floor`.
  - `rank_and_cap(candidates, now, n=5, per_channel=1) -> tuple[list[dict], list[dict]]`: sort by `views_per_hour` descending, then walk the list keeping a video only if its channel has fewer than `per_channel` kept items (otherwise dropped as `channel_cap`) and fewer than `n` items are kept (otherwise `below_top_5`).

- [ ] **Step 1: Write failing tests:** `test_dedupe_same_video_id`, `test_dedupe_near_identical_titles_keeps_most_viewed`, `test_dedupe_distinct_titles_untouched`, `test_filters_each_reason_code` (one fixture candidate per reason, asserting the exact code), `test_unverifiable_duration_is_dropped_not_passed`, `test_rank_and_cap_returns_exactly_5_of_12` (12 videos from 12 channels), `test_rank_and_cap_one_per_channel` (three top-ranked videos from one channel plus four other channels yield five items from five channels, the two extra videos dropped as `channel_cap`), `test_rank_and_cap_never_pads_when_few_channels` (videos from only two channels yield two items, not five), `test_rank_orders_by_views_per_hour_not_raw_views` (older video with more raw views ranks below a newer one with higher views per hour), `test_window_shorter_than_24h_is_honored`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** the four functions.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat(video): filters, de-duplication, ranking and five-item cap`.

### Task 4: Allowlist, candidate pack and command line

**Files:**
- Create: `skills/video-collector/channels.json`
- Modify: `skills/video-collector/scripts/video_feed.py`
- Test: `tests/test_video_feed.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `channels.json`: `[{"name": str, "channel_id": str, "subscribers_snapshot": int, "snapshot_date": "YYYY-MM-DD"}]`, about 20 to 30 channels known for AI news coverage.
  - `build_candidate(entry: dict, channel: dict, fetch=fetch_text, shorts=is_short) -> dict` (adds enrichment; takes the fetch functions as parameters so tests pass fakes; live subscriber count when `parse_channel_page` succeeds, otherwise `channel["subscribers_snapshot"]` with `subscribers_verified: False`).
  - `collect(start: datetime, end: datetime, channels: list[dict], now: datetime | None = None, fetch=fetch_text, shorts=is_short) -> dict` returning `{"window": {"start", "end"}, "candidates": [...], "dropped": [...], "channels_checked": [{"source": name, "status": "ok|failed|empty", "items_in_window": int, "note": str}], "candidates_considered": int}`. Enrichment (page fetches) runs only for entries inside the window. `candidates` are the filtered, de-duplicated, ranked list (up to 10, so Haiku can group by story before cutting to 5).
  - CLI: `python video_feed.py --start <ISO> --end <ISO> [--channels PATH]` prints the `collect` result as JSON. (The `--check FILE --start <ISO> --end <ISO>` flag, which prints each problem on its own line and exits 1 when there are any, is added in Task 5 together with `check_reply`.) `collect` keeps up to 10 candidates: it applies the filters, then `dedupe`, then `rank_and_cap(n=10, per_channel=1)`.

- [ ] **Step 1: Build the allowlist.** Pick candidate AI-news channel handles from a deliberate mix (independent news and analysis creators, research explainers and tool reviewers, and official AI lab channels, with labs at most about a quarter of the list and no single company or creator more than once), resolve each to a channel ID and subscriber count with `fetch_text` and `parse_channel_page` (never from memory), keep those at or above 100,000, and write `channels.json`. Report any handle that failed to resolve.
- [ ] **Step 2: Write failing tests:** `test_collect_failed_feed_does_not_stop_others` (fake `fetch` raises for one channel; result lists it `failed` and still returns the other's candidates), `test_collect_malformed_xml_marks_channel_failed`, `test_collect_only_enriches_in_window_entries` (fake `fetch` counts watch-page calls), `test_collect_empty_window_returns_valid_empty_pack`, `test_build_candidate_uses_snapshot_when_channel_page_unreadable`, `test_collect_dedupes_three_channels_on_one_story`, `test_collect_candidates_have_at_most_one_per_channel` (so Haiku only ever sees a mixed candidate list).
- [ ] **Step 3: Run, expect FAIL.**
- [ ] **Step 4: Implement** `build_candidate`, `collect`, `main` with `argparse`.
- [ ] **Step 5: Run the tests, expect PASS.** Then a live smoke run: `python skills/video-collector/scripts/video_feed.py --start <24h ago> --end <now>`; expect valid JSON with a `channels_checked` entry per channel and every candidate inside the window.
- [ ] **Step 6: Commit** `feat(video): channel allowlist, candidate pack and CLI`.

### Task 5: Reply validator, skill and agent spec

**Contract update (controller ruling, supersedes conflicting text in this task):**
- `SPEC` also has `status: "beta"` and a `description` (what it covers, what to send it: `WINDOW_START`, `WINDOW_END`, optional `OUTPUT_PATH`; it writes `/mnt/session/outputs/video.json` and replies with the same JSON; at most 5 AI YouTube topics from vetted channels, one per channel, scored, de-duplicated by story).
- `check_reply` additionally mirrors the team validator: it flags an item with no `story_key`, two items sharing a `story_key`, two items sharing a URL (an item's `url` or any entry of `also_seen_at`), and two items whose titles have non-stopword word sets (words longer than 2 letters) with Jaccard similarity >= 0.5. It uses `also_seen_at` (list of URL strings), not `also_covered_by`.
- New pure function `score_candidate(candidate: dict, now: datetime, start: datetime) -> tuple[int, dict]` returning `(score, score_breakdown)` with `score_breakdown = {"traction": int, "authority": int, "freshness": int}` and `score` their sum, max 100: traction up to 50 from views per hour (tiers: >= 50000 is 50; >= 10000 is 40; >= 2000 is 30; >= 500 is 20; >= 100 is 10; else 5), authority up to 30 from subscribers (>= 2,000,000 is 30; >= 1,000,000 is 25; >= 500,000 is 20; >= 250,000 is 15; else 10), freshness up to 20 (linear from 20 at `now` to 0 at `start`, rounded). Ranking stays views per hour then the channel cap (user's chosen rule); the score is a reporting field so the coordinator can compare across collectors. `collect()` adds `score` and `score_breakdown` to every candidate it returns, with a test.
- The SKILL.md Steps follow the call contract: read the three lines of the task message; write the file to `OUTPUT_PATH` (default `/mnt/session/outputs/video.json`); reply `Wrote <OUTPUT_PATH>` then the same JSON in one json code block. The agent writes `story_key` (a short `org-event` slug such as `openai-gpt-6-launch`) per topic and puts the URLs of other channels' videos on the same story in `also_seen_at`.
- The `--check FILE --start --end` flag stays as planned.

**Files:**
- Modify: `skills/video-collector/scripts/video_feed.py` (add `check_reply`)
- Create: `skills/video-collector/SKILL.md`
- Create: `collectors/video.py`
- Test: `tests/test_video_feed.py`, `tests/test_video_spec.py`

**Interfaces:**
- Consumes: Task 4 CLI and the team's output shape from `collectors/README.md`.
- Produces:
  - `check_reply(reply: dict, start: datetime, end: datetime) -> list[str]` returning problem strings. It flags: two items from the same `channel`; more than 5 items; an item without a URL; a missing or out-of-window `published_at`; a duplicate `video_id` (taken from the URL) across items; an item URL that also appears in another item's `also_covered_by`; a missing `collector_summary`; missing `topic`.
  - `SPEC` in `collectors/video.py` with keys `key: "video"`, `name: "Video Collector"`, `model: {"id": "claude-haiku-5-5", "effort": "medium"}` (the team standard, see `collectors/social_media.py` on the current base), `skill_dir: "skills/video-collector"`, `output_file: "video.json"`, `system`, `tools` (same toolset block as `collectors/social_media.py`).

- [ ] **Step 1: Write failing tests:** `test_check_reply_flags_each_problem` (one case per problem above, asserting a problem string is returned), `test_check_reply_accepts_valid_and_empty_reply`, `test_spec_matches_team_convention` (required keys present; `model == {"id": "claude-haiku-5-5", "effort": "medium"}`; `skill_dir` contains a `SKILL.md`; `output_file == "video.json"`).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement `check_reply` and `collectors/video.py`.**
- [ ] **Step 4: Write `SKILL.md`** with the YAML header (`name: video-collector`, a `description` in the style of the social-media skill) and sections: Inputs (`WINDOW_START`/`WINDOW_END`), Steps (1: run `scripts/video_feed.py` with the window and read its JSON; 2: group candidates by story, keep the best per story by views per hour, put others in `also_covered_by` and in `dropped` as `duplicate_topic`; 3: keep at most 5; 4: write each `topic`, 1 to 2 sentence `summary` and `why_it_matters` from the title and what the pack shows, never invent facts; 5: write `/mnt/session/outputs/video.json`; 6: run the script with `--check` and fix any problems before replying), the filter rules and reason codes, the Rules (window is absolute; no invention; failures reported in `sources_checked`; nothing new is a valid answer; style), and the Output JSON example (team shape plus `topic`, `also_covered_by`, `subscribers`, `subscribers_verified`, `views`, `duration_seconds`, `dropped`, `date_precision: "time"`). The SKILL.md must state how the script path is found in the sandbox; confirm the real mount path in Task 6 and correct it there.
- [ ] **Step 5: Run the tests, expect PASS.**
- [ ] **Step 6: Commit** `feat(video): reply validator, skill and agent spec`.

### Task 6: Live run, team docs and pull request

**Contract update (controller ruling):** also add `"video"` to `COLLECTORS` in `collectors/registry.py`; after the passing `run_collector.py video` run, run `python collectors/test_coordinator_call.py video` and expect `TEST: passed` (needs multi-agent access on the key's workspace; if the workspace lacks it, say so and stop that step). The branch is rebased onto `origin/feat/collector-swarm-ready`; `main` already has PR #3 and a stocks commit, so before opening a PR rebase onto `origin/main` if swarm-ready has merged, otherwise base the PR on `feat/collector-swarm-ready`.

**Files:**
- Modify: `collectors/README.md` (add a `video` row to the Collectors table and note the extra output fields), `BUILD_PLAN.md` (add a Video collector row to the collectors table and set its owner)
- Create: `collectors/samples/video.sample.json` (from the first passing run)

- [ ] **Step 1: Ask the user before using their key.** The live run creates a skill and agent in their Anthropic workspace. With their go-ahead, load the key from the basecamp repo's `.env` into the shell without printing it, then run `python collectors/run_collector.py video --hours 24` from the repo root. Expected: `CHECK: passed`.
- [ ] **Step 2: If the run fails,** use the session trace to fix the cause (most likely: the skill script path in the sandbox, YouTube pages blocked from the sandbox, or the effort setting). Update `SKILL.md` accordingly and rerun. Do not weaken the filters to get a pass.
- [ ] **Step 3: Verify the output by hand:** at most 5 items, every `published_at` inside the window, no two items on the same story, each channel at or above 100,000 subscribers. Save it as `collectors/samples/video.sample.json`.
- [ ] **Step 4: Update the two docs** and run the full test suite once more.
- [ ] **Step 5: Commit** `docs(video): add video collector to collectors README and build plan`.
- [ ] **Step 6: Ask the user before anything outward-facing.** With their go-ahead: `gh repo fork --remote`, push `feat/video-collector` to the fork, open a PR whose base is `feat/social-media-collector` (stacked on PR #3; retarget to `main` once #3 merges). Describe the 5-topic cap, the de-duplication, the no-key approach and the sample run.

### Task 7: Descriptions and the sandbox fallback (added after the live run)

Why: the Managed Agents sandbox gets "Sign in to confirm you're not a bot" from every YouTube watch page and player endpoint, so durations, live flags and (usually) live subscriber counts are unreadable there. RSS feeds and their descriptions work. The user approved: collect descriptions, and keep `/watch` videos whose length can't be read, marked unverified. See spec "Update 3".

**Files:**
- Modify: `skills/video-collector/scripts/video_feed.py`, `skills/video-collector/SKILL.md`, `tests/fixtures/feed_sample.xml` (only if a fixture entry needs a description or a `/shorts/` link)
- Test: `tests/test_video_feed.py`, `tests/test_video_spec.py`

**Interfaces:**
- Consumes: everything from Tasks 1 to 5.
- Produces:
  - `parse_feed` entries gain `description: str` (from `media:group/media:description`, HTML-unescaped, `""` when missing).
  - `is_feed_short(url: str) -> bool`: True when the URL path starts with `/shorts/`.
  - `looks_live(title: str, description: str) -> bool`: case-insensitive; True when the title matches `\blive\b`, `livestream`, `live stream` or `premiere`, or the description matches `livestream`, `live stream`, `streamed live` or `premiered`.
  - `is_ai_related(title: str, description: str) -> bool`: case-insensitive whole-word match on title plus description against this list: `ai`, `a.i.`, `artificial intelligence`, `machine learning`, `deep learning`, `neural`, `llm`, `llms`, `gpt`, `chatgpt`, `openai`, `anthropic`, `claude`, `gemini`, `deepmind`, `copilot`, `llama`, `mistral`, `deepseek`, `grok`, `agent`, `agents`, `agentic`, `model`, `models`, `transformer`, `diffusion`, `prompt`, `prompting`, `chatbot`, `rag`, `fine-tuning`, `fine-tune`.
  - `build_candidate`: when `is_feed_short(entry["url"])`, set `is_short=True` and skip the network `shorts()` call; otherwise unchanged. `is_live` is the page flag when the watch page was readable, otherwise `looks_live(title, description)`. New key `duration_verified: bool` (True only when `duration_seconds` was read).
  - `apply_filters(candidates, start, end, floor=100_000, min_duration=180, allow_unverified_duration=True)`. Check order: `no_timestamp`, `outside_window`, `short_video`, `livestream`, `not_ai_related`, then duration: `None` is kept when `allow_unverified_duration` is True, otherwise dropped as `unverifiable_duration`; a readable duration under `min_duration` is `too_short`; then `hidden_subscribers`, `below_subscriber_floor`.
  - `collect()` candidates carry `description` (first 500 characters) and `duration_verified`.

- [ ] **Step 1: Write failing tests:** `test_parse_feed_extracts_description` (and `""` when missing), `test_is_feed_short`, `test_looks_live_variants` (title "LIVE: ..." is True; title "We live in interesting times" is True by design of `\blive\b` only for titles, so instead use description "we live in" which must be False), `test_is_ai_related_variants` (an AI title is True; "Why Distributed Systems Crash Under Load" with a non-AI description is False; "said" or "rain" must not match `ai`), `test_unreadable_duration_kept_unverified_by_default`, `test_unreadable_duration_dropped_when_not_allowed`, `test_not_ai_related_dropped`, `test_build_candidate_feed_short_skips_network_check` (fake `shorts` asserts it is not called), `test_build_candidate_live_from_text_when_page_unreadable`, and update `test_collect_failed_watch_fetch_is_dropped_unverifiable` into `test_collect_failed_watch_fetch_keeps_watch_video_unverified` (the video is a candidate with `duration_verified` False). Update any earlier test that compared whole entry dicts.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Update SKILL.md:** summaries, `why_it_matters` and story grouping use title plus `description` (never claim anything beyond them); items carry `duration_verified`; when any kept item has `duration_verified` false, `collector_summary` says lengths could not be verified from the sandbox; `not_ai_related` is listed among reason codes the script applies. Add `duration_verified` to the SKILL output example and assert it in `tests/test_video_spec.py`.
- [ ] **Step 5: Run `uv run --with pytest pytest tests -q`, expect PASS.** Then a local smoke run of the CLI for the last 24 hours: report counts, and confirm descriptions are present.
- [ ] **Step 6: Commit** `feat(video): use RSS descriptions and keep unverified-length videos when YouTube blocks the sandbox`.
