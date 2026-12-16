"""Read allowlisted YouTube channel RSS feeds and filter by a UTC time window.

Plain module of small pure functions, standard library only.
"""

import argparse
import difflib
import html
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "media": "http://search.yahoo.com/mrss/",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}


def parse_iso(value: str) -> datetime:
    """Parse an ISO 8601 timestamp into an aware UTC datetime.

    Accepts a trailing Z. Raises ValueError when naive or malformed.
    """
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"timestamp has no timezone offset: {value!r}")
    return parsed.astimezone(timezone.utc)


def in_window(published_at: datetime | None, start: datetime, end: datetime) -> bool:
    """True when published_at is within [start, end], inclusive. None is False."""
    if published_at is None:
        return False
    return start <= published_at <= end


def _text(node: ET.Element, path: str) -> str:
    found = node.find(path, NS)
    return (found.text or "").strip() if found is not None else ""


def _published(entry: ET.Element) -> datetime | None:
    raw = _text(entry, "atom:published")
    if not raw:
        return None
    try:
        return parse_iso(raw)
    except ValueError:
        return None


def _views(entry: ET.Element) -> int | None:
    stats = entry.find("media:group/media:community/media:statistics", NS)
    if stats is None:
        return None
    try:
        return int(stats.get("views", ""))
    except ValueError:
        return None


def parse_feed(xml_text: str) -> list[dict]:
    """Parse a channel Atom feed into a list of video dicts.

    Raises ValueError when the XML cannot be parsed.
    """
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"feed is not valid XML: {exc}") from exc

    videos = []
    for entry in root.findall("atom:entry", NS):
        link = entry.find("atom:link[@rel='alternate']", NS)
        videos.append(
            {
                "video_id": _text(entry, "yt:videoId"),
                "title": html.unescape(_text(entry, "atom:title")),
                "url": link.get("href", "") if link is not None else "",
                "channel": _text(entry, "atom:author/atom:name"),
                "published_at": _published(entry),
                "views": _views(entry),
                "description": html.unescape(_text(entry, "media:group/media:description")),
            }
        )
    return videos


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

_LENGTH_RE = re.compile(r'"lengthSeconds"\s*:\s*"(\d+)"')
_LIVE_RE = re.compile(r'"isLiveContent"\s*:\s*(true|false)')
_SUBS_RE = re.compile(
    r"^\s*([\d][\d,]*(?:\.\d+)?)\s*(K|M|B|thousand|million|billion)?"
    r"(?:\s+subscribers?)?\s*$",
    re.IGNORECASE,
)
_SCALE = {
    "k": 1_000,
    "thousand": 1_000,
    "m": 1_000_000,
    "million": 1_000_000,
    "b": 1_000_000_000,
    "billion": 1_000_000_000,
}
# The channel's own header carries "4.36 million subscribers, 877 videos".
# subscriberCountText on the same page belongs to related channels, so it is
# deliberately not used.
_CHANNEL_LABEL_RE = re.compile(r'"accessibilityLabel"\s*:\s*"([^"]*?subscribers?),\s*[\d.,]+[KMB]?\s+videos?"')


def parse_watch_page(html_text: str) -> dict:
    """Read duration and live flag from a watch page. Missing values are None."""
    length = _LENGTH_RE.search(html_text)
    live = _LIVE_RE.search(html_text)
    return {
        "duration_seconds": int(length.group(1)) if length else None,
        "is_live": (live.group(1) == "true") if live else None,
    }


def parse_subscribers(text: str) -> int | None:
    """Turn '461K', '1.2M', '12,345 subscribers' or '4.36 million subscribers' into an int.

    Returns None for anything else.
    """
    match = _SUBS_RE.match(text or "")
    if not match:
        return None
    number, suffix = match.groups()
    try:
        value = float(number.replace(",", ""))
    except ValueError:
        return None
    return int(round(value * _SCALE[suffix.lower()])) if suffix else int(value)


def parse_channel_page(html_text: str) -> int | None:
    """Subscriber count of the channel itself, or None when the page lacks it."""
    match = _CHANNEL_LABEL_RE.search(html_text)
    return parse_subscribers(match.group(1)) if match else None


def _request(url: str) -> urllib.request.Request:
    return urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US"}
    )


def fetch_text(url: str, timeout: float = 20) -> str:
    """GET a URL with browser-like headers. Raises on HTTP or network errors."""
    with urllib.request.urlopen(_request(url), timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _is_watch_redirect(location: str | None) -> bool:
    """True when a Location header points at youtube.com/watch (relative or absolute)."""
    if not location:
        return False
    parsed = urlparse(location.strip())
    if parsed.scheme or parsed.netloc:
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https"):
            return False
        if host != "youtube.com" and not host.endswith(".youtube.com"):
            return False
        if host == "consent.youtube.com":
            return False
    return parsed.path == "/watch"


def is_short(video_id: str, timeout: float = 20) -> bool | None:
    """True on 200, False on a redirect to /watch, None for anything else.

    Other redirects (consent page, bot block, other hosts) are unparseable
    and give None rather than a guess.
    """
    opener = urllib.request.build_opener(_NoRedirect)
    url = f"https://www.youtube.com/shorts/{video_id}"
    try:
        with opener.open(_request(url), timeout=timeout) as response:
            return True if response.status == 200 else None
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400 and _is_watch_redirect(exc.headers.get("Location")):
            return False
        return None
    except (urllib.error.URLError, http.client.HTTPException, OSError):
        return None


_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)


def normalize_title(title: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    return " ".join(_PUNCT_RE.sub(" ", title.lower()).split())


def is_feed_short(url: str) -> bool:
    """True when the feed link is a Shorts URL (path starts with /shorts/)."""
    return urlparse(url or "").path.startswith("/shorts/")


_LIVE_TITLE_RE = re.compile(r"\blive\b|livestream|live stream|premiere", re.IGNORECASE)
_LIVE_DESC_RE = re.compile(
    r"^[\W_]*live(?:stream)?\b|this livestream|this live stream|streamed live|premiered|was live",
    re.IGNORECASE)


def looks_live(title: str, description: str) -> bool:
    """Guess a livestream or premiere from text, for when the watch page is unreadable.

    A title with the whole word "live" matches (an accepted false positive,
    for example "We live in ..."); descriptions only match phrases about the
    video itself (starts with "live", "this livestream", "streamed live", ...),
    so a recap that mentions someone else's livestream is kept.
    """
    return bool(_LIVE_TITLE_RE.search(title or "") or _LIVE_DESC_RE.search(description or ""))


AI_KEYWORDS = (
    "ai", "a.i.", "artificial intelligence", "machine learning", "deep learning", "neural",
    "llm", "llms", "gpt", "chatgpt", "openai", "anthropic", "claude", "gemini", "deepmind",
    "copilot", "llama", "mistral", "deepseek", "grok", "agent", "agents", "agentic",
    "model", "models", "transformer", "diffusion", "prompt", "prompting", "chatbot", "rag",
    "fine-tuning", "fine-tune",
)
_AI_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(k) for k in AI_KEYWORDS) + r")(?!\w)", re.IGNORECASE)


def is_ai_related(title: str, description: str) -> bool:
    """True when title plus description contains an AI keyword as a whole word."""
    return bool(_AI_RE.search(f"{title or ''} {description or ''}"))


def _drop(candidate: dict, reason: str) -> dict:
    return {"title": candidate["title"], "url": candidate["url"], "reason": reason}


def dedupe(candidates: list[dict], threshold: float = 0.85) -> tuple[list[dict], list[dict]]:
    """Collapse same video_id or near-identical titles to the most-viewed entry.

    Returns (kept, dropped); dropped entries carry reason duplicate_topic.
    """
    # Most views first so the first member of each group is the one to keep.
    ordered = sorted(candidates, key=lambda c: c.get("views") or 0, reverse=True)
    kept: list[dict] = []
    norms: list[str] = []
    dropped: list[dict] = []
    for cand in ordered:
        norm = normalize_title(cand["title"])
        duplicate = any(
            cand["video_id"] == k["video_id"]
            or difflib.SequenceMatcher(None, norm, n).ratio() >= threshold
            for k, n in zip(kept, norms)
        )
        if duplicate:
            dropped.append(_drop(cand, "duplicate_topic"))
        else:
            kept.append(cand)
            norms.append(norm)
    return kept, dropped


def views_per_hour(views: int | None, published_at: datetime, now: datetime) -> float:
    """Views divided by age in hours; age is at least 1 hour. None views is 0.0."""
    if views is None:
        return 0.0
    hours = max((now - published_at).total_seconds() / 3600, 1.0)
    return views / hours


def apply_filters(
    candidates: list[dict],
    start: datetime,
    end: datetime,
    floor: int = 100_000,
    min_duration: int = 180,
    allow_unverified_duration: bool = True,
) -> tuple[list[dict], list[dict]]:
    """Return (passed, dropped); dropped items are {title, url, reason}.

    Live and upcoming videos report duration 0, so is_live and is_short are
    checked before any duration test. An unreadable duration (None) is kept
    when allow_unverified_duration is True (the candidate then has
    duration_verified False), otherwise dropped as unverifiable_duration.
    A readable duration under min_duration is too_short.
    """
    passed: list[dict] = []
    dropped: list[dict] = []
    for c in candidates:
        reason = None
        if c.get("published_at") is None:
            reason = "no_timestamp"
        elif not in_window(c["published_at"], start, end):
            reason = "outside_window"
        elif c.get("is_short") is True:
            reason = "short_video"
        elif c.get("is_live") is True:
            reason = "livestream"
        elif not is_ai_related(c.get("title", ""), c.get("description", "")):
            reason = "not_ai_related"
        elif c.get("duration_seconds") is None and not allow_unverified_duration:
            reason = "unverifiable_duration"
        elif c.get("duration_seconds") is not None and c["duration_seconds"] < min_duration:
            reason = "too_short"
        elif c.get("subscribers") is None:
            reason = "hidden_subscribers"
        elif c["subscribers"] < floor:
            reason = "below_subscriber_floor"
        if reason:
            dropped.append(_drop(c, reason))
        else:
            passed.append(c)
    return passed, dropped


def rank_and_cap(
    candidates: list[dict], now: datetime, n: int = 5, per_channel: int = 1
) -> tuple[list[dict], list[dict]]:
    """Rank by views per hour, keep at most per_channel per channel and n overall.

    Dropped reasons: channel_cap, and below_top_5 once n items are kept (this
    code is used for the n-cap even when n is not 5). Never pads.
    """
    ranked = sorted(
        candidates,
        key=lambda c: views_per_hour(c.get("views"), c["published_at"], now),
        reverse=True,
    )
    kept: list[dict] = []
    dropped: list[dict] = []
    per_count: dict[str, int] = {}
    for c in ranked:
        if per_count.get(c["channel"], 0) >= per_channel:
            dropped.append(_drop(c, "channel_cap"))
        elif len(kept) >= n:
            dropped.append(_drop(c, "below_top_5"))
        else:
            kept.append(c)
            per_count[c["channel"]] = per_count.get(c["channel"], 0) + 1
    return kept, dropped


# ---- Scoring and reply validation ----

def score_candidate(candidate: dict, now: datetime, start: datetime) -> tuple[int, dict]:
    """Return (score, breakdown), max 100: traction 50, authority 30, freshness 20.

    Reporting only: ranking is still views per hour and the channel cap.
    """
    vph = views_per_hour(candidate.get("views"), candidate["published_at"], now)
    traction = 5
    for floor, points in ((50_000, 50), (10_000, 40), (2_000, 30), (500, 20), (100, 10)):
        if vph >= floor:
            traction = points
            break
    subs = candidate.get("subscribers") or 0
    authority = 10
    for floor, points in ((2_000_000, 30), (1_000_000, 25), (500_000, 20), (250_000, 15)):
        if subs >= floor:
            authority = points
            break
    span = (now - start).total_seconds()
    age = (now - candidate["published_at"]).total_seconds()
    freshness = round(20 * (1 - age / span)) if span > 0 else 0
    freshness = max(0, min(20, freshness))
    breakdown = {"traction": traction, "authority": authority, "freshness": freshness}
    return sum(breakdown.values()), breakdown


_STOPWORDS = {"the", "and", "for", "with", "from", "that", "this", "its", "new", "into", "over",
              "after", "about", "are", "was", "will", "has", "have", "now", "how", "why", "what"}


def _title_words(title: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", (title or "").lower())
            if len(w) > 2 and w not in _STOPWORDS}


def _video_id(url: str) -> str:
    ids = parse_qs(urlparse(url or "").query).get("v")
    return ids[0] if ids else ""


def check_reply(reply: dict, start: datetime, end: datetime) -> list[str]:
    """Return problem strings for a collector reply; an empty list means valid.

    Mirrors the team validator (story_key, shared links, similar titles) plus
    the video rules. Subscriber floor and other filters are applied in code
    before the agent sees candidates, so they are not re-checked here.
    """
    problems: list[str] = []
    window = reply.get("window")
    if not isinstance(window, dict):
        problems.append("window is missing or not an object")
    else:
        for name, want in (("start", start), ("end", end)):
            raw_bound = window.get(name)
            if not raw_bound:
                problems.append(f"window.{name} is missing")
                continue
            try:
                got = parse_iso(raw_bound)
            except (ValueError, TypeError, AttributeError):
                problems.append(f"window.{name} '{raw_bound}' is unreadable")
                continue
            if got != want:
                problems.append(f"window.{name} '{raw_bound}' does not match the requested {name}")
    for field in ("collector", "candidates_considered", "sources_checked"):
        if field not in reply:
            problems.append(f"{field} is missing")
    items = reply.get("items")
    if not isinstance(items, list):
        problems.append("items is missing or not a list")
        items = []
    if len(items) > 5:
        problems.append(f"{len(items)} items, at most 5 allowed")
    if not (reply.get("collector_summary") or "").strip():
        problems.append("collector_summary is missing")
    seen_channel: dict = {}
    seen_vid: dict = {}
    seen_key: dict = {}
    seen_url: dict = {}
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            problems.append(f"item {i} is not an object")
            continue
        for field in ("title", "summary", "source", "score", "why_it_matters"):
            if it.get(field) in (None, ""):
                problems.append(f"item {i} has no {field}")
        if not (it.get("topic") or "").strip():
            problems.append(f"item {i} has no topic")
        url = it.get("url") or ""
        if not url.strip():
            problems.append(f"item {i} has no url")
        raw = it.get("published_at")
        if not raw:
            problems.append(f"item {i} has no published_at")
        else:
            try:
                when = parse_iso(raw)
                if not in_window(when, start, end):
                    problems.append(f"item {i} published_at {raw} is outside the window")
            except (ValueError, TypeError, AttributeError):
                problems.append(f"item {i} has an unreadable published_at '{raw}'")
        channel = (it.get("channel") or "").strip().lower()
        if channel:
            if channel in seen_channel:
                problems.append(f"items {seen_channel[channel]} and {i} are from the same channel '{it['channel']}'")
            else:
                seen_channel[channel] = i
        key = (it.get("story_key") or "").strip().lower()
        if not key:
            problems.append(f"item {i} has no story_key")
        elif key in seen_key:
            problems.append(f"items {seen_key[key]} and {i} share story_key '{key}'")
        else:
            seen_key[key] = i
        for link in [url] + list(it.get("also_seen_at") or []):
            u = (link or "").rstrip("/").lower()
            if not u:
                continue
            if u in seen_url and seen_url[u] != i:
                problems.append(f"items {seen_url[u]} and {i} share the link {u}")
            seen_url.setdefault(u, i)
        vid = _video_id(url)
        if vid:
            if vid in seen_vid:
                problems.append(f"items {seen_vid[vid]} and {i} share video id {vid}")
            else:
                seen_vid[vid] = i
    for a in range(len(items)):
        for b in range(a + 1, len(items)):
            if not (isinstance(items[a], dict) and isinstance(items[b], dict)):
                continue
            wa, wb = _title_words(items[a].get("title")), _title_words(items[b].get("title"))
            if wa and wb and len(wa & wb) / len(wa | wb) >= 0.5:
                problems.append(f"items {a + 1} and {b + 1} look like the same story (similar titles)")
    return problems


FEED_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={}"
CHANNEL_URL = "https://www.youtube.com/channel/{}"
DEFAULT_CHANNELS = Path(__file__).resolve().parent.parent / "channels.json"


def _retry(call, sleep=time.sleep, attempts: int = 2, delay: float = 1.0):
    """Run call(); retry once on transient network errors (not parse errors or HTTP 4xx)."""
    for attempt in range(attempts):
        last = attempt == attempts - 1
        try:
            return call()
        except urllib.error.HTTPError as exc:
            if last or 400 <= exc.code < 500:
                raise
        except OSError:  # URLError, timeouts and connection errors
            if last:
                raise
        sleep(delay)


def _channel_subs(channel: dict, fetch, sleep) -> int | None:
    """Live subscriber count from the channel page, or None when unreadable."""
    try:
        return parse_channel_page(_retry(lambda: fetch(CHANNEL_URL.format(channel["channel_id"])), sleep))
    except Exception:
        return None


def build_candidate(
    entry: dict,
    channel: dict,
    fetch=fetch_text,
    shorts=is_short,
    subs_cache: dict | None = None,
    sleep=time.sleep,
) -> dict:
    """Add watch-page, channel-page and shorts data to a feed entry.

    Subscribers come from the live channel page; when that is unreadable the
    allowlist snapshot is used and subscribers_verified is False. subs_cache
    (channel_id -> int or None) avoids fetching one channel page twice.
    """
    try:
        page = parse_watch_page(_retry(lambda: fetch(entry["url"]), sleep))
    except Exception:
        # Unreadable page (for example YouTube's bot check): no duration or live flag.
        page = {"duration_seconds": None, "is_live": None}

    cid = channel["channel_id"]
    if subs_cache is not None and cid in subs_cache:
        live_subs = subs_cache[cid]
    else:
        live_subs = _channel_subs(channel, fetch, sleep)
        if subs_cache is not None:
            subs_cache[cid] = live_subs

    if is_feed_short(entry["url"]):
        short = True
    else:
        try:
            short = shorts(entry["video_id"])
        except Exception:
            # Unknown is not treated as a Short: /watch links in the feed are
            # not Shorts, and a readable duration under 180 is still too_short.
            short = None

    if page["is_live"] is None:
        is_live = looks_live(entry.get("title", ""), entry.get("description", ""))
    else:
        is_live = page["is_live"]

    verified = live_subs is not None
    return {
        **entry,
        "subscribers": live_subs if verified else channel.get("subscribers_snapshot"),
        "subscribers_verified": verified,
        "duration_seconds": page["duration_seconds"],
        "duration_verified": page["duration_seconds"] is not None,
        "is_live": is_live,
        "is_short": short,
    }


def collect(
    start: datetime,
    end: datetime,
    channels: list[dict],
    now: datetime | None = None,
    fetch=fetch_text,
    shorts=is_short,
    sleep=time.sleep,
    max_workers: int = 8,
) -> dict:
    """Build the candidate pack for the window [start, end] (inclusive).

    Feeds and in-window entries are fetched concurrently but results are
    handled in allowlist and feed order, so output is deterministic. Only
    entries inside the window are enriched. A channel whose feed cannot be
    fetched or parsed is recorded as failed and the rest still run.
    """
    now = now or datetime.now(timezone.utc)
    checked: list[dict] = []
    dropped: list[dict] = []
    jobs: list[tuple[dict, dict]] = []
    considered = 0

    def read_feed(channel):
        try:
            text = _retry(lambda: fetch(FEED_URL.format(channel["channel_id"])), sleep)
            return parse_feed(text), None
        except Exception as exc:
            return None, exc

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for channel, (entries, error) in zip(channels, pool.map(read_feed, channels)):
            name = channel["name"]
            if error is not None:
                checked.append({"source": name, "status": "failed", "items_in_window": 0,
                                "note": f"feed unavailable: {error}"})
                continue
            considered += len(entries)
            in_win = 0
            for entry in entries:
                if entry["published_at"] is None:
                    dropped.append(_drop(entry, "no_timestamp"))
                elif not in_window(entry["published_at"], start, end):
                    dropped.append(_drop(entry, "outside_window"))
                else:
                    in_win += 1
                    jobs.append((entry, channel))
            checked.append({"source": name, "status": "ok" if in_win else "empty",
                            "items_in_window": in_win,
                            "note": "" if in_win else "no videos in window"})

        # One channel-page lookup per channel, done before the entry fetches so
        # worker threads only ever read the cache.
        wanted = list({c["channel_id"]: c for _, c in jobs}.values())
        subs_cache = dict(zip(
            (c["channel_id"] for c in wanted),
            pool.map(lambda c: _channel_subs(c, fetch, sleep), wanted)))

        def enrich(job):
            entry, channel = job
            try:
                return build_candidate(entry, channel, fetch, shorts, subs_cache, sleep)
            except Exception:
                return None

        enriched = []
        for (entry, _), result in zip(jobs, pool.map(enrich, jobs)):
            if result is None:
                dropped.append(_drop(entry, "unverifiable_duration"))
            else:
                enriched.append(result)

    passed, d1 = apply_filters(enriched, start, end)
    unique, d2 = dedupe(passed)
    ranked, d3 = rank_and_cap(unique, now, n=10, per_channel=1)
    for c in ranked:
        c["description"] = (c.get("description") or "")[:500]
        c["score"], c["score_breakdown"] = score_candidate(c, now, start)
    all_dropped = dropped + d1 + d2 + d3
    counts: dict[str, int] = {}
    for d in all_dropped:
        counts[d["reason"]] = counts.get(d["reason"], 0) + 1
    # Out-of-window entries are only counted: listing them bloats the reply.
    listed = [d for d in all_dropped if d["reason"] not in ("outside_window", "no_timestamp")]
    return {
        "window": {"start": start, "end": end},
        "candidates": ranked,
        "dropped": listed,
        "dropped_counts": counts,
        "channels_checked": checked,
        "candidates_considered": considered,
    }


def _json_default(value):
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect AI video candidates for a UTC window.")
    parser.add_argument("--check", metavar="FILE", help="validate a reply JSON file instead of collecting")
    parser.add_argument("--start", required=True, help="ISO 8601 start, e.g. 2026-12-15T12:00:00Z")
    parser.add_argument("--end", required=True, help="ISO 8601 end (inclusive)")
    parser.add_argument("--channels", default=str(DEFAULT_CHANNELS), help="path to channels.json")
    args = parser.parse_args(argv)
    try:
        start, end = parse_iso(args.start), parse_iso(args.end)
    except ValueError as exc:
        parser.error(str(exc))
    if end < start:
        parser.error("--end is before --start")
    if args.check:
        try:
            reply = json.loads(Path(args.check).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"cannot read {args.check}: {exc}")
            return 1
        if not isinstance(reply, dict):
            print(f"cannot read {args.check}: top level is not a JSON object")
            return 1
        problems = check_reply(reply, start, end)
        print("\n".join(problems) if problems else "OK")
        return 1 if problems else 0
    channels = json.loads(Path(args.channels).read_text(encoding="utf-8"))
    # now = end keeps views per hour reproducible for a given window.
    result = collect(start, end, channels, now=end, fetch=fetch_text, shorts=is_short)
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False, default=_json_default)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
