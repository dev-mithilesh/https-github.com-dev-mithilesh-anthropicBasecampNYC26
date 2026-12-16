# Video collector: design

Date: 2026-12-16
Status: draft, awaiting approval
Owner: Kevin (video collector). Teammates own the other collectors and the swarmmaster.

## Intent and why

Hackathon project: an "AI news reporter" swarm. A swarmmaster (coordinator) agent
calls collector agents (news, stocks, social media, video, plus others in
`BUILD_PLAN.md` in the team repo
`dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26`). Each collector
finds AI content from the **last 24 hours**, summarizes it, and replies to the
coordinator. The coordinator builds an AI-themed website from the replies.

This design covers only the **video collector**, which gets its content from **YouTube**.
The reply is what the coordinator reads, so it has to be reliable, correctly dated and
easy to parse. Judges see the events stream, so the collector's filters should be
visible.

## Goals

- Return only videos published in the last 24 hours, with the cutoff enforced in code,
  not by the model's judgment.
- Return only "top-level" content (see Filters).
- Reply to the coordinator in a fixed JSON shape.
- Be testable without the coordinator: `python retrieve_videos.py` runs the retrieval
  and prints results.
- Report what was dropped and why.

## Non-goals

- No committing result files to the repo as the integration path. The collector runs
  only when the coordinator calls it and answers in its reply.
- No scheduling. The coordinator decides when to run.
- No sources other than YouTube.
- No website building. That belongs to the swarmmaster owner.
- No transcript summarization in the first cut (stretch goal).

## Anti-goals (failures even if it technically works)

- An item older than 24 hours, or with no verifiable `published_at`, appears in the results.
- Padding the reply with older or low-quality videos when little is new. The reply says
  "nothing new" instead.
- The API key appears in the agent's prompt, sandbox, logs, the repo or the reply.

## Constraints

- Retrieval source: YouTube Data API v3. Quota is 10,000 units a day. `search.list`
  costs 100 units, `playlistItems.list` and `channels.list`/`videos.list` cost 1.
- The API key stays on the local machine. `.env` is gitignored in the team repo.
- Built on the team repo's Managed Agents multi-agent starter (specialist agent plus
  skill, called by the coordinator). Agents are created through `client.beta.agents`
  with beta header `managed-agents-2026-04-01`.
- Hackathon time budget. Keep the first cut small.

## Filters ("top-level content")

Decided with the user:

1. **Channel AI focus.** A curated allowlist of about 20 to 30 channels known for AI
   news coverage. Channel IDs are looked up through the API at build time, not typed
   from memory. A video from a channel not on the list passes only if it also meets the
   subscriber floor and a keyword check on its title and description. (Builder's call:
   the keyword list.)
2. **Subscriber floor.** Default 100,000 subscribers (`channels.list`
   `statistics.subscriberCount`). Configurable. Channels that hide their subscriber
   count are dropped.
3. **Full videos only.** No Shorts (duration under 3 minutes is the default cutoff,
   configurable), no livestream re-uploads, no clips.
4. **Five topics per 24 hours, no duplicates.** The reply contains at most **5 items,
   one per topic**. This is a hard cap, set by the user. Duplicates are removed in two
   steps:
   - In code: the same video ID, and near-identical titles (normalized text
     similarity), are collapsed.
   - By the model: several channels often cover the same story (for example, one model
     launch). The collector groups videos by story and keeps the single best one per
     story (highest views per hour). The others are listed under that item's
     `also_covered_by` (channel and URL) and in `dropped` as `duplicate_topic`.
   A final code check rejects any reply where two items share a video ID, or where an
   item's URL also appears in another item's `also_covered_by`.
5. **Ranking.** Remaining candidates are ranked by views per hour since publication
   (builder's call: raw view counts under-rank brand-new videos). The top 5 are kept,
   **with at most one item per channel**. Selection walks the ranked list and skips any
   video whose channel already has an item (reason `channel_cap`), so five items means
   five different channels. Fewer than five is fine when fewer channels have qualifying
   videos; the cap is never relaxed to pad. (User concern: one source must not skew
   the news; Gio's collector hit this when 4 of 5 items came from one source.)
   **The allowlist is a mix by design:** independent news and analysis creators,
   research explainers and tool reviewers, plus official lab channels, with no single
   company or creator dominating (at most about a quarter of the list from AI labs).
6. **24-hour window.** `publishedAt` must be within 24 hours of the call time (UTC).
   The retrieval function takes an optional `now` argument so tests can fix the clock.
7. **Once per window.** The chosen five are cached locally for the window, so a repeat
   call within the same 24 hours returns the same five (consistent demos, no extra
   quota). A `refresh` flag bypasses the cache for testing.

Anything that fails a filter goes in `dropped` with a reason code.

## Approaches considered

- **A. Built-in web search and fetch only.** No key, no extra code. Rejected as the
  main path: YouTube pages are JavaScript-heavy, dates are relative, and the 24-hour
  filter would rest on model judgment.
- **B. YouTube Data API behind a custom tool.** The agent calls
  `search_youtube`/`get_channel_uploads`; local code does the calls, applies the
  filters and returns structured data. The key never enters the sandbox. Recommended.
- **C. B plus fallbacks** (a frozen sample in `synthetic-data/` and a web-search
  fallback when the API fails). Added after B works.

The user chose the restrictions and said to proceed with the proposal. Approach B was
the recommendation, with C as a later addition. Open item: the user has not yet
confirmed that they have, or can create, a YouTube Data API key. If they cannot, fall
back to approach A with weaker date filtering.

## Update 3: the sandbox is blocked from YouTube watch pages (2026-12-16)

A diagnostic session showed the Managed Agents sandbox (Google Cloud egress IP) gets
"Sign in to confirm you're not a bot" for every watch page and for the youtubei player
endpoint, even one request every 3 seconds. RSS feeds, including each video's
`media:description`, work from the sandbox. Decided with the user:

- **Description:** collect each video's RSS description and use title plus description for
  summaries, story grouping and AI relevance.
- **Shorts:** the feed links Shorts as `/shorts/<id>`; that link alone marks a Short.
- **Fallback when the length can't be read:** a `/watch` video is kept and marked
  `duration_verified: false` instead of being dropped as `unverifiable_duration`. When the
  length is readable (for example when run from a home connection), the 180-second minimum
  still applies.
- **Livestreams without the page:** dropped when the title or description says live,
  livestream, live stream, streamed live or premiere. Weaker than the page flag; known gap.
- **AI relevance:** a keyword check on title plus description drops off-topic videos from
  AI channels as `not_ai_related`.

## Update 2 (supersedes the sections below where they conflict)

Decided after reading the team repo's draft PR #3 (Gio's social media collector) and
finding the user has no YouTube API key:

- **Follow the team's collector convention.** The video collector is a hosted agent
  (`collectors/video.py`, spec only: short system prompt, `claude-haiku-5-5`, agent
  toolset) plus one skill (`skills/video-collector/`). It is run with
  `python collectors/run_collector.py video`. The coordinator passes `WINDOW_START` and
  `WINDOW_END` (UTC). The collector writes `/mnt/session/outputs/video.json` in the team's
  output shape (`collector`, `window`, `collector_summary`, `candidates_considered`,
  `items`, `sources_checked`), plus our extra fields (`topic`, `also_covered_by`,
  `subscribers`, `views`, `duration_seconds`, `dropped`). At most 5 items.
- **No API key.** Discovery uses each allowlisted channel's public RSS feed
  (`youtube.com/feeds/videos.xml?channel_id=...`): exact `published` time, title, URL,
  views. A stdlib-only script in the skill (`scripts/video_feed.py`) runs in the sandbox
  (networking is unrestricted there) and also reads each candidate's watch page for
  `lengthSeconds` and `isLiveContent`, a Shorts check (`/shorts/<id>` answers 303 for a
  normal video), and the channel page for the subscriber count. No YouTube Data API, no
  custom tool, no local handler. The custom-tool section below is obsolete.
- **Discovery is allowlist-only.** The "unlisted channel passes if large enough" path is
  removed. The allowlist (`channels.json`) stores a subscribers snapshot taken when it was
  built, with a 100,000 floor applied at curation time. At runtime the live count is used
  when readable; otherwise the snapshot is used and the item is marked
  `subscribers_verified: false`.
- **Dropped: the once-per-window cache.** The window now comes from the coordinator and
  advances after each successful run, which already prevents repeats. Open: if the
  coordinator runs more than once a day, the "five per 24 hours" total is not enforced
  across runs.
- Page scraping can break or be blocked. When a page can't be parsed, the item is kept
  and marked unverified, except that an unreadable duration or Shorts check is never
  treated as "passes": see the plan's Review Focus.

## Update from the user: skills run locally

The user said the collectors "will be skills that will run locally on whomever has
access to the repo." This replaces the custom-tool wiring below as the primary design:

- The video collector is a **skill in the repo** (`skills/video-collector/SKILL.md`
  plus `scripts/retrieve_videos.py`). Anyone with the repo runs it on their own
  machine, with their own `YOUTUBE_API_KEY` in a gitignored `.env`. No shared key, no
  tool-call loop in the swarmmaster's runner.
- The retrieval core, filters, five-topic cap and de-duplication stay as designed. The
  script prints the reply JSON, which the skill's instructions tell the agent to use.
- Open: how the coordinator invokes it. If the coordinator also runs locally (for
  example a local agent that runs the skill's script), this works as described. If the
  coordinator is a hosted Managed Agent, skills uploaded through `upload_skills.py` run
  in the hosted sandbox, not locally, and the custom-tool wiring below applies instead.

The section below is kept as the fallback for the hosted case.

## How the custom tool is wired (checked against the Managed Agents docs)

- Managed Agents support custom tools run by the developer's code. The tool is declared
  on the agent as `{"type": "custom", "name": ..., "description": ..., "input_schema":
  ...}`. When the agent calls it, the session stream emits `agent.custom_tool_use`, and
  the client replies with a `user.custom_tool_result` event carrying the matching
  `custom_tool_use_id`.
- In a swarm, a sub-agent's custom tool call is cross-posted to the **coordinator's
  (primary) session stream**. So **whichever script runs the swarmmaster session must
  answer it.** The video collector therefore ships a single function,
  `handle_tool_call(name, input)`, that the swarmmaster's runner calls when it sees an
  `agent.custom_tool_use` event. The API key lives with whoever runs that session.
- Not confirmed by the docs: a full example of declaring a custom tool on a sub-agent.
  The first build step is a small test that proves a collector's custom tool call
  reaches the coordinator stream and the result routes back.
- Fallback if that fails: a script inside the sandbox calls the YouTube API directly.
  This needs `*.googleapis.com` in the environment's `allowed_hosts` and the key
  delivered through a vault credential. Not verified for the YouTube API (unknown
  whether it accepts the key in a header), so it stays a fallback.

## Design

Components:

- `retrieval/youtube.py`: the retrieval core. Reads the channel allowlist, fetches each
  channel's uploads playlist, keeps items published in the last 24 hours, fetches video
  details (duration, views, channel subscriber count), applies the filters, ranks, and
  returns `{items, dropped}`.
- `retrieval/channels.json`: the allowlist (name, channel ID, notes). Hand-editable.
- `retrieve_videos.py`: a command-line runner for testing. It calls the core, prints
  results, and checks that every item is inside the window.
- Agent definition: a "Video Collector" specialist (Haiku 5.5, `claude-haiku-5-5`,
  medium effort, set by the user) with a system prompt and a `video-collector` skill
  (`SKILL.md`: what to look for, the 24-hour rule, the reply shape).
- Custom tool handler: runs the core when the agent calls the tool, so the model only
  sees results.
- Synthetic sample (C): `synthetic-data/videos-sample.json`, in the same shape.

Flow: the coordinator calls the Video Collector with today's window. The collector
calls the tool, receives filtered items, writes 1 to 2 sentence summaries and a
"why it matters" line per item, and a short overall summary, then replies with the JSON
below.

Reply shape (the same fields teammates should use, so the coordinator can loop over
all collectors):

```json
{
  "agent": "video",
  "generated_at": "2026-12-16T14:30:00Z",
  "window_hours": 24,
  "summary": "3-4 sentence roundup of the day in AI video",
  "items": [
    {
      "title": "...",
      "url": "https://www.youtube.com/watch?v=...",
      "channel": "...",
      "subscribers": 250000,
      "views": 48000,
      "duration_seconds": 742,
      "published_at": "2026-12-16T09:12:00Z",
      "topic": "short label for the story, e.g. 'Model X launch'",
      "summary": "1-2 sentences",
      "why_it_matters": "...",
      "also_covered_by": [ { "channel": "...", "url": "..." } ]
    }
  ],
  "dropped": [
    { "title": "...", "url": "...", "reason": "below_subscriber_floor" }
  ]
}
```

Reason codes: `outside_window`, `no_timestamp`, `below_subscriber_floor`,
`hidden_subscribers`, `too_short`, `livestream_or_clip`, `not_ai_related`,
`duplicate_topic`, `below_top_5`. The reply has 0 to 5 items. When nothing passes,
`items` is empty and `summary` says so. The "source": "synthetic" marker (approach C)
is an optional top-level field, present only for fallback data.

Error handling: if the API fails or quota is exhausted, the tool returns an error and
the agent replies with `items: []` and a `summary` stating the failure. It must not
fill in videos from memory. With approach C, the collector falls back to the synthetic
sample and marks the reply `"source": "synthetic"`.

## Testing

- Unit tests for the filters and window check, using fixture API responses (no network).
- Tests for the five-topic cap and de-duplication: fixtures with the same video ID,
  near-identical titles, and three channels covering one story must yield one item,
  with the rest in `also_covered_by`/`dropped`. A test with 12 distinct qualifying
  topics must return exactly 5.
- `python retrieve_videos.py` against the live API for a manual check. Every item must
  have `published_at` within 24 hours.
- One end-to-end run of the agent alone, then with the swarmmaster once a teammate's
  coordinator exists.

## Decided by the user

- Model for the collector: Haiku, medium effort.
- At most five topics per 24 hours, with no duplicates.
- Collectors are skills that run locally for anyone with repo access.

- Video collector, YouTube as the source.
- Runs only when the coordinator asks. Replies directly.
- Filters: top-level content means both top-ranked and full original videos; a
  channel AI-focus filter; a subscriber floor.

## My calls (please check)

- Subscriber floor default 100,000; minimum duration 3 minutes.
- Ranking by views per hour; window measured from call time in UTC; the day's five are
  cached; channel and subscriber lookups are cached.
- Code lives in a `video_collector/` folder in the team repo (Python, `anthropic`
  package, scripts at the repo root like the starter), on a branch and PR.
- Allowlist plus keyword check, instead of searching across all of YouTube.
- Reply JSON shape, including `dropped` with reason codes.
- Haiku's story grouping is the weakest link, so the code-level duplicate check stays as
  the backstop. Whether the effort setting can be passed for a Managed Agents agent or
  only for direct API calls is left to the builder to verify.
- Custom tool so the API key stays local.

## Left to the builder

- The channel list (look up IDs through the API), the keyword list, exact tool names,
  file layout and how the custom tool is wired into Managed Agents.
- Whether to add transcript-based summaries after the core works.

## Open items

- Does the user have a YouTube Data API key? (Decides B versus A.)
- Whether teammates agree to the reply shape above.
- Where the code lives: this working folder is inside the basecamp training repo, and
  the team's code is in the hackathon repo. The code should go on a branch and PR in
  the team repo.
