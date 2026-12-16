import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "video-collector" / "scripts"))

import video_feed  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "feed_sample.xml"


@pytest.fixture
def entries():
    return video_feed.parse_feed(FIXTURE.read_text(encoding="utf-8"))


def test_parse_feed_extracts_fields(entries):
    assert len(entries) == 4
    first = entries[0]
    assert first["video_id"] == "clJCDHml2cA"
    assert first["url"] == "https://www.youtube.com/watch?v=clJCDHml2cA"
    assert first["channel"] == "Beyond Fireship"
    assert first["published_at"] == datetime(2025, 1, 28, 20, 57, 56, tzinfo=timezone.utc)
    assert first["published_at"].utcoffset() == timedelta(0)
    assert first["views"] == 667027
    assert isinstance(first["views"], int)


def test_parse_feed_unescapes_title(entries):
    title = entries[1]["title"]
    assert "&quot;" not in title
    assert title == 'Is Next.js 15 any good? "use cache" API first look'


def test_parse_feed_missing_or_naive_timestamp_is_none(entries):
    assert entries[2]["published_at"] is None
    assert entries[3]["published_at"] is None


def test_parse_feed_malformed_raises_value_error():
    with pytest.raises(ValueError):
        video_feed.parse_feed("<feed><entry>")


def test_in_window_inclusive_bounds():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = datetime(2026, 1, 8, tzinfo=timezone.utc)
    one = timedelta(seconds=1)
    assert video_feed.in_window(start, start, end) is True
    assert video_feed.in_window(end, start, end) is True
    assert video_feed.in_window(start - one, start, end) is False
    assert video_feed.in_window(end + one, start, end) is False


def test_in_window_none_is_false():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = datetime(2026, 1, 8, tzinfo=timezone.utc)
    assert video_feed.in_window(None, start, end) is False


def test_parse_iso_accepts_z_suffix():
    assert video_feed.parse_iso("2026-01-01T00:00:00Z") == datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_parse_iso_rejects_naive():
    with pytest.raises(ValueError):
        video_feed.parse_iso("2026-01-01T00:00:00")
    with pytest.raises(ValueError):
        video_feed.parse_iso("not a date")


FIXTURES = Path(__file__).parent / "fixtures"


def _read(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_parse_watch_page_duration_and_live():
    result = video_feed.parse_watch_page(_read("watch_sample.html"))
    assert result == {"duration_seconds": 422, "is_live": False}


def test_parse_watch_page_blocked_returns_nones():
    result = video_feed.parse_watch_page(_read("watch_blocked.html"))
    assert result == {"duration_seconds": None, "is_live": None}


@pytest.mark.parametrize(
    "text, expected",
    [
        ("461K", 461000),
        ("1.2M", 1200000),
        ("12,345 subscribers", 12345),
        ("3.4K subscribers", 3400),
        ("4.36 million subscribers", 4360000),
        ("461 thousand subscribers", 461000),
        ("hidden", None),
        ("", None),
    ],
)
def test_parse_subscribers_variants(text, expected):
    assert video_feed.parse_subscribers(text) == expected


def test_parse_channel_page_reads_count_and_handles_consent_page():
    # The sample also holds a related channel's subscriberCountText (461K)
    # that must be ignored in favour of the channel's own header count.
    assert video_feed.parse_channel_page(_read("channel_sample.html")) == 4360000
    assert video_feed.parse_channel_page(_read("channel_blocked.html")) is None


@pytest.mark.parametrize("video_count", ["1K", "1.1K", "12.5K", "1 ", "877"])
def test_parse_channel_page_accepts_abbreviated_video_counts(video_count):
    page = '..."accessibilityLabel":"2.19 million subscribers, %svideos","leadingIcon":{}...' % (
        video_count if video_count.endswith(" ") else video_count + " "
    )
    assert video_feed.parse_channel_page(page) == 2190000


class _FakeResponse:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _patch_opener(monkeypatch, status, location=None):
    import urllib.error
    from email.message import Message

    class FakeOpener:
        def open(self, request, timeout=None):
            if status == 200:
                return _FakeResponse(200)
            headers = Message()
            if location is not None:
                headers["Location"] = location
            raise urllib.error.HTTPError(request.full_url, status, "x", headers, None)

    monkeypatch.setattr(video_feed.urllib.request, "build_opener", lambda *a: FakeOpener())


def test_is_short_200_is_true(monkeypatch):
    _patch_opener(monkeypatch, 200)
    assert video_feed.is_short("abc") is True


@pytest.mark.parametrize(
    "location",
    ["/watch?v=abc", "https://www.youtube.com/watch?v=abc", "https://youtube.com/watch?v=abc"],
)
def test_is_short_redirect_to_watch_is_false(monkeypatch, location):
    _patch_opener(monkeypatch, 303, location)
    assert video_feed.is_short("abc") is False


@pytest.mark.parametrize(
    "location",
    [
        "https://consent.youtube.com/m?continue=https://www.youtube.com/shorts/abc",
        "https://example.com/watch?v=abc",
        "https://www.youtube.com/sorry/index",
        None,
    ],
)
def test_is_short_other_redirects_are_none(monkeypatch, location):
    _patch_opener(monkeypatch, 303, location)
    assert video_feed.is_short("abc") is None


def test_is_short_server_error_is_none(monkeypatch):
    _patch_opener(monkeypatch, 500)
    assert video_feed.is_short("abc") is None


def test_is_short_http_exception_is_none(monkeypatch):
    import http.client

    class Boom:
        def open(self, request, timeout=None):
            raise http.client.RemoteDisconnected("closed")

    monkeypatch.setattr(video_feed.urllib.request, "build_opener", lambda *a: Boom())
    assert video_feed.is_short("abc") is None


# ---- Task 3: filters, de-duplication, ranking, cap ----

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


def cand(vid="v1", title="A title", channel="Chan", hours_ago=5, views=1000,
         subs=500_000, verified=True, duration=600, live=False, short=False,
         description="A deep dive on AI models."):
    return {
        "video_id": vid,
        "title": title,
        "url": f"https://www.youtube.com/watch?v={vid}",
        "channel": channel,
        "published_at": None if hours_ago is None else NOW - timedelta(hours=hours_ago),
        "views": views,
        "subscribers": subs,
        "subscribers_verified": verified,
        "duration_seconds": duration,
        "is_live": live,
        "is_short": short,
        "description": description,
    }


def test_dedupe_same_video_id():
    a = cand("same", "First title", views=10)
    b = cand("same", "Totally different words", views=99)
    kept, dropped = video_feed.dedupe([a, b])
    assert [c["views"] for c in kept] == [99]
    assert [d["reason"] for d in dropped] == ["duplicate_topic"]


def test_dedupe_near_identical_titles_keeps_most_viewed():
    a = cand("a", "Claude Opus 5 is HERE!", channel="X", views=100)
    b = cand("b", "claude opus 5 is here", channel="Y", views=900)
    kept, dropped = video_feed.dedupe([a, b])
    assert [c["video_id"] for c in kept] == ["b"]
    assert dropped == [{"title": a["title"], "url": a["url"], "reason": "duplicate_topic"}]


def test_dedupe_distinct_titles_untouched():
    a = cand("a", "Claude Opus 5 launch review")
    b = cand("b", "Building agents with the SDK")
    kept, dropped = video_feed.dedupe([a, b])
    assert len(kept) == 2 and dropped == []


def test_normalize_title():
    assert video_feed.normalize_title("  Hello,   WORLD!! ") == "hello world"


@pytest.mark.parametrize("kwargs,reason", [
    ({"hours_ago": None}, "no_timestamp"),
    ({"hours_ago": 100}, "outside_window"),
    ({"short": True, "duration": 30}, "short_video"),
    ({"live": True, "duration": 0}, "livestream"),
    ({"title": "Why Distributed Systems Crash", "description": "Retries and queues."},
     "not_ai_related"),
    ({"duration": 60}, "too_short"),
    ({"subs": None}, "hidden_subscribers"),
    ({"subs": 99_999}, "below_subscriber_floor"),
])
def test_filters_each_reason_code(kwargs, reason):
    start, end = NOW - timedelta(hours=24), NOW
    good = cand("good")
    bad = cand("bad", **kwargs)
    passed, dropped = video_feed.apply_filters([good, bad], start, end)
    assert [c["video_id"] for c in passed] == ["good"]
    assert dropped == [{"title": bad["title"], "url": bad["url"], "reason": reason}]


def test_unreadable_duration_kept_unverified_by_default():
    c = cand("x", duration=None)
    passed, dropped = video_feed.apply_filters([c], NOW - timedelta(hours=24), NOW)
    assert passed == [c] and dropped == []


def test_unreadable_duration_dropped_when_not_allowed():
    c = cand("x", duration=None)
    passed, dropped = video_feed.apply_filters(
        [c], NOW - timedelta(hours=24), NOW, allow_unverified_duration=False)
    assert passed == []
    assert dropped == [{"title": c["title"], "url": c["url"], "reason": "unverifiable_duration"}]


def test_not_ai_related_dropped():
    c = cand("x", title="Why Distributed Systems Crash Under Load",
             description="Queues, retries and backpressure.")
    passed, dropped = video_feed.apply_filters([c], NOW - timedelta(hours=24), NOW)
    assert passed == []
    assert dropped[0]["reason"] == "not_ai_related"


def test_readable_short_duration_is_too_short_even_when_unverified_allowed():
    passed, dropped = video_feed.apply_filters(
        [cand("x", duration=60)], NOW - timedelta(hours=24), NOW)
    assert passed == [] and dropped[0]["reason"] == "too_short"


def test_floor_is_inclusive_and_verified_flag_does_not_filter():
    c = cand("x", subs=100_000, verified=False)
    passed, dropped = video_feed.apply_filters([c], NOW - timedelta(hours=24), NOW)
    assert passed == [c] and dropped == []
    assert passed[0]["subscribers_verified"] is False


def test_rank_and_cap_returns_exactly_5_of_12():
    cands = [cand(f"v{i}", f"t{i}", channel=f"c{i}", views=i * 100) for i in range(1, 13)]
    kept, dropped = video_feed.rank_and_cap(cands, NOW)
    assert [c["video_id"] for c in kept] == ["v12", "v11", "v10", "v9", "v8"]
    assert len(dropped) == 7
    assert {d["reason"] for d in dropped} == {"below_top_5"}


def test_rank_and_cap_one_per_channel():
    cands = [
        cand("a1", channel="A", views=9000),
        cand("a2", channel="A", views=8000),
        cand("a3", channel="A", views=7000),
        cand("b", channel="B", views=600),
        cand("c", channel="C", views=500),
        cand("d", channel="D", views=400),
        cand("e", channel="E", views=300),
    ]
    kept, dropped = video_feed.rank_and_cap(cands, NOW)
    assert [c["video_id"] for c in kept] == ["a1", "b", "c", "d", "e"]
    assert len({c["channel"] for c in kept}) == 5
    assert [(d["url"][-2:], d["reason"]) for d in dropped] == [
        ("a2", "channel_cap"), ("a3", "channel_cap")]


def test_rank_and_cap_never_pads_when_few_channels():
    cands = [cand(f"v{i}", channel="A" if i % 2 else "B", views=i * 10) for i in range(1, 9)]
    kept, dropped = video_feed.rank_and_cap(cands, NOW)
    assert len(kept) == 2
    assert {c["channel"] for c in kept} == {"A", "B"}
    assert len(dropped) == 6 and {d["reason"] for d in dropped} == {"channel_cap"}


def test_rank_orders_by_views_per_hour_not_raw_views():
    old = cand("old", channel="A", views=100_000, hours_ago=100)
    new = cand("new", channel="B", views=50_000, hours_ago=2)
    kept, _ = video_feed.rank_and_cap([old, new], NOW)
    assert [c["video_id"] for c in kept] == ["new", "old"]


def test_views_per_hour_edges():
    assert video_feed.views_per_hour(None, NOW - timedelta(hours=3), NOW) == 0.0
    assert video_feed.views_per_hour(600, NOW - timedelta(hours=3), NOW) == 200.0
    # under one hour old is clamped to one hour
    assert video_feed.views_per_hour(600, NOW - timedelta(minutes=1), NOW) == 600.0


def test_window_shorter_than_24h_is_honored():
    start, end = NOW - timedelta(hours=6), NOW
    inside = cand("in", hours_ago=5)
    outside = cand("out", hours_ago=7)
    boundary = cand("edge", hours_ago=6)
    passed, dropped = video_feed.apply_filters([inside, outside, boundary], start, end)
    assert [c["video_id"] for c in passed] == ["in", "edge"]
    assert [d["reason"] for d in dropped] == ["outside_window"]


# ---- Task 4: candidate pack, collect and CLI ----

WIN_START = NOW - timedelta(hours=24)
WIN_END = NOW


def feed_xml(entries):
    """entries: (video_id, title, channel, hours_ago or None, views[, description]).

    The default description mentions AI so entries pass the topic filter.
    """
    parts = ['<feed xmlns="http://www.w3.org/2005/Atom" '
             'xmlns:yt="http://www.youtube.com/xml/schemas/2015" '
             'xmlns:media="http://search.yahoo.com/mrss/">']
    for entry in entries:
        vid, title, chan, hours_ago, views = entry[:5]
        desc = entry[5] if len(entry) > 5 else "About AI models."
        pub = ""
        if hours_ago is not None:
            pub = "<published>%s</published>" % (
                (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%S+00:00"))
        parts.append(
            "<entry><yt:videoId>%s</yt:videoId><title>%s</title>"
            '<link rel="alternate" href="https://www.youtube.com/watch?v=%s"/>'
            "<author><name>%s</name></author>%s"
            "<media:group><media:description>%s</media:description>"
            '<media:community><media:statistics views="%d"/>'
            "</media:community></media:group></entry>" % (vid, title, vid, chan, pub, desc, views))
    parts.append("</feed>")
    return "".join(parts)


WATCH_OK = '"lengthSeconds":"600" "isLiveContent":false'
CHANNEL_OK = '"accessibilityLabel":"500K subscribers, 100 videos"'


def channel(name, cid):
    return {"name": name, "channel_id": cid, "subscribers_snapshot": 250_000,
            "snapshot_date": "2026-12-16"}


class FakeNet:
    """Fake fetch: feeds keyed by channel id, counts watch and channel page calls."""

    def __init__(self, feeds, channel_page=CHANNEL_OK):
        self.feeds = feeds
        self.channel_page = channel_page
        self.watch_calls = []
        self.channel_calls = []

    def __call__(self, url, timeout=20):
        if "feeds/videos.xml" in url:
            value = self.feeds[url.split("channel_id=")[1]]
            if isinstance(value, Exception):
                raise value
            return value
        if "/watch?v=" in url:
            self.watch_calls.append(url)
            return WATCH_OK
        self.channel_calls.append(url)
        if isinstance(self.channel_page, Exception):
            raise self.channel_page
        return self.channel_page


STORIES = [
    "Anthropic ships a new coding agent", "Gemini gets a long context upgrade",
    "How diffusion transformers really work", "Mistral raises another huge round",
    "Robotics demo stuns researchers", "Benchmarks are broken and here is why",
    "Local models on a laptop tested", "Nvidia unveils its next GPU generation",
    "Interview with a chip designer", "Regulation of frontier labs explained",
    "Voice assistants finally sound human", "Open weights versus closed weights debate",
]


def no_short(video_id):
    return False


def run_collect(net, channels, **kw):
    return video_feed.collect(WIN_START, WIN_END, channels, now=WIN_END,
                              fetch=net, shorts=no_short, sleep=lambda s: None, **kw)


def test_collect_failed_feed_does_not_stop_others():
    net = FakeNet({
        "UCa": OSError("HTTP Error 429"),
        "UCb": feed_xml([("b1", "Good video about models", "Beta", 3, 9000)]),
    })
    result = run_collect(net, [channel("Alpha", "UCa"), channel("Beta", "UCb")])
    by_name = {c["source"]: c for c in result["channels_checked"]}
    assert by_name["Alpha"]["status"] == "failed"
    assert "429" in by_name["Alpha"]["note"]
    assert by_name["Alpha"]["items_in_window"] == 0
    assert by_name["Beta"]["status"] == "ok"
    assert by_name["Beta"]["items_in_window"] == 1
    assert [c["video_id"] for c in result["candidates"]] == ["b1"]


def test_collect_malformed_xml_marks_channel_failed():
    net = FakeNet({"UCa": "<feed><entry>",
                   "UCb": feed_xml([("b1", "Fine video", "Beta", 3, 9000)])})
    result = run_collect(net, [channel("Alpha", "UCa"), channel("Beta", "UCb")])
    by_name = {c["source"]: c for c in result["channels_checked"]}
    assert by_name["Alpha"]["status"] == "failed"
    assert by_name["Alpha"]["note"]
    assert by_name["Beta"]["status"] == "ok"
    assert len(result["candidates"]) == 1


def test_collect_only_enriches_in_window_entries():
    net = FakeNet({"UCa": feed_xml([
        ("in1", "Inside one", "Alpha", 2, 100),
        ("old", "Too old", "Alpha", 48, 100),
        ("none", "No timestamp", "Alpha", None, 100),
    ])})
    result = run_collect(net, [channel("Alpha", "UCa")])
    assert net.watch_calls == ["https://www.youtube.com/watch?v=in1"]
    assert result["candidates_considered"] == 3
    assert result["dropped"] == []
    assert result["dropped_counts"] == {"outside_window": 1, "no_timestamp": 1}
    assert result["channels_checked"][0]["items_in_window"] == 1


def test_collect_omits_out_of_window_from_dropped_but_counts_them():
    net = FakeNet({"UCa": feed_xml([
        ("in1", "Alpha unique headline here", "Alpha", 2, 100),
        ("in2", "Alpha second distinct story", "Alpha", 3, 100),
        ("old", "Too old", "Alpha", 48, 100),
        ("none", "No timestamp", "Alpha", None, 100),
    ])})
    result = run_collect(net, [channel("Alpha", "UCa")])
    reasons = [d["reason"] for d in result["dropped"]]
    assert reasons == ["channel_cap"]
    assert result["dropped_counts"] == {
        "outside_window": 1, "no_timestamp": 1, "channel_cap": 1}


def test_collect_empty_window_returns_valid_empty_pack():
    net = FakeNet({"UCa": feed_xml([("old", "Too old", "Alpha", 48, 100)])})
    result = run_collect(net, [channel("Alpha", "UCa")])
    assert result["candidates"] == []
    assert result["window"] == {"start": WIN_START, "end": WIN_END}
    assert result["candidates_considered"] == 1
    assert result["channels_checked"] == [
        {"source": "Alpha", "status": "empty", "items_in_window": 0,
         "note": result["channels_checked"][0]["note"]}]
    assert net.watch_calls == []


def test_build_candidate_uses_snapshot_when_channel_page_unreadable():
    entry = {"video_id": "v1", "title": "T", "url": "https://www.youtube.com/watch?v=v1",
             "channel": "Alpha", "published_at": NOW - timedelta(hours=1), "views": 5}
    net = FakeNet({}, channel_page="<html>consent wall</html>")
    got = video_feed.build_candidate(entry, channel("Alpha", "UCa"), fetch=net, shorts=no_short)
    assert got["subscribers"] == 250_000
    assert got["subscribers_verified"] is False
    assert got["duration_seconds"] == 600
    assert got["is_live"] is False
    assert got["is_short"] is False
    assert got["video_id"] == "v1"
    net2 = FakeNet({}, channel_page=OSError("boom"))
    got2 = video_feed.build_candidate(entry, channel("Alpha", "UCa"), fetch=net2, shorts=no_short)
    assert (got2["subscribers"], got2["subscribers_verified"]) == (250_000, False)


def test_build_candidate_live_subscribers_when_page_readable():
    entry = {"video_id": "v1", "title": "T", "url": "u", "channel": "Alpha",
             "published_at": NOW, "views": 5}
    got = video_feed.build_candidate(entry, channel("Alpha", "UCa"),
                                     fetch=FakeNet({}), shorts=no_short)
    assert (got["subscribers"], got["subscribers_verified"]) == (500_000, True)


def test_collect_caches_channel_page_per_channel():
    net = FakeNet({"UCa": feed_xml([
        ("a1", "Alpha first unique story", "Alpha", 2, 100),
        ("a2", "Completely different second topic", "Alpha", 3, 100),
    ])})
    run_collect(net, [channel("Alpha", "UCa")])
    assert len(net.channel_calls) == 1
    assert len(net.watch_calls) == 2


def test_collect_dedupes_three_channels_on_one_story():
    title = "OpenAI releases a brand new model today"
    net = FakeNet({
        "UCa": feed_xml([("a1", title, "Alpha", 2, 1000)]),
        "UCb": feed_xml([("b1", title, "Beta", 2, 5000)]),
        "UCc": feed_xml([("c1", title + "!", "Gamma", 2, 3000)]),
    })
    chans = [channel("Alpha", "UCa"), channel("Beta", "UCb"), channel("Gamma", "UCc")]
    result = run_collect(net, chans)
    assert [c["video_id"] for c in result["candidates"]] == ["b1"]
    dup = [d for d in result["dropped"] if d["reason"] == "duplicate_topic"]
    assert len(dup) == 2


def test_collect_candidates_have_at_most_one_per_channel():
    feeds = {}
    chans = []
    for i in range(3):
        cid = "UC%d" % i
        chans.append(channel("Chan%d" % i, cid))
        feeds[cid] = feed_xml([
            ("v%d_%d" % (i, j), STORIES[i * 4 + j], "Chan%d" % i, 2 + j, 1000 * (j + 1))
            for j in range(4)
        ])
    result = run_collect(FakeNet(feeds), chans)
    names = [c["channel"] for c in result["candidates"]]
    assert len(names) == 3
    assert sorted(names) == ["Chan0", "Chan1", "Chan2"]
    assert sum(1 for d in result["dropped"] if d["reason"] == "channel_cap") == 9


def test_collect_caps_at_ten_candidates():
    feeds = {}
    chans = []
    for i, w in enumerate(STORIES[:12]):
        cid = "UC%d" % i
        chans.append(channel("Chan%d" % i, cid))
        feeds[cid] = feed_xml([("v%d" % i, w,
                                "Chan%d" % i, 2, 100 * (i + 1))])
    result = run_collect(FakeNet(feeds), chans)
    assert len(result["candidates"]) == 10
    assert sum(1 for d in result["dropped"] if d["reason"] == "below_top_5") == 2


def test_cli_prints_json_with_z_timestamps(tmp_path, monkeypatch, capsys):
    chans = tmp_path / "channels.json"
    chans.write_text('[{"name":"Alpha","channel_id":"UCa","subscribers_snapshot":250000,'
                     '"snapshot_date":"2026-12-16"}]', encoding="utf-8")
    net = FakeNet({"UCa": feed_xml([("a1", "A fine video", "Alpha", 2, 100)])})
    monkeypatch.setattr(video_feed, "fetch_text", net)
    monkeypatch.setattr(video_feed, "is_short", no_short)
    code = video_feed.main(["--start", "2026-12-15T12:00:00Z", "--end", "2026-12-16T12:00:00Z",
                            "--channels", str(chans)])
    assert code == 0
    import json
    pack = json.loads(capsys.readouterr().out)
    assert pack["window"] == {"start": "2026-12-15T12:00:00Z", "end": "2026-12-16T12:00:00Z"}
    assert pack["candidates"][0]["published_at"] == "2026-12-16T10:00:00Z"
    assert pack["channels_checked"][0]["status"] == "ok"


def test_default_channels_file_is_valid_allowlist():
    import json
    path = ROOT / "skills" / "video-collector" / "channels.json"
    assert path == (Path(video_feed.__file__).resolve().parent.parent / "channels.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert 15 <= len(data) <= 35
    assert len({c["channel_id"] for c in data}) == len(data)
    assert len({c["name"] for c in data}) == len(data)
    for c in data:
        assert set(c) == {"name", "channel_id", "subscribers_snapshot", "snapshot_date"}
        assert c["channel_id"].startswith("UC") and len(c["channel_id"]) == 24
        assert c["subscribers_snapshot"] >= 100_000


# ---- Task 4 fix round: guards, retry, concurrency ----

def test_build_candidate_raising_shorts_gives_none():
    entry = {"video_id": "v1", "title": "T", "url": "https://www.youtube.com/watch?v=v1", "channel": "Alpha",
             "published_at": NOW, "views": 5}

    def boom(video_id):
        raise RuntimeError("shorts down")

    got = video_feed.build_candidate(entry, channel("Alpha", "UCa"), fetch=FakeNet({}), shorts=boom,
                                     sleep=lambda s: None)
    assert got["is_short"] is None
    assert got["duration_seconds"] == 600


def test_collect_raising_shorts_keeps_other_channels():
    net = FakeNet({
        "UCa": feed_xml([("a1", "Alpha unique headline here", "Alpha", 2, 100)]),
        "UCb": feed_xml([("b1", "Totally different story", "Beta", 2, 100)]),
    })

    def boom(video_id):
        raise RuntimeError("shorts down")

    result = video_feed.collect(WIN_START, WIN_END, [channel("Alpha", "UCa"), channel("Beta", "UCb")],
                                now=WIN_END, fetch=net, shorts=boom, sleep=lambda s: None)
    assert sorted(c["video_id"] for c in result["candidates"]) == ["a1", "b1"]


def test_collect_raising_build_candidate_drops_entry(monkeypatch):
    real = video_feed.build_candidate

    def flaky(entry, *a, **kw):
        if entry["video_id"] == "a1":
            raise RuntimeError("boom")
        return real(entry, *a, **kw)

    monkeypatch.setattr(video_feed, "build_candidate", flaky)
    net = FakeNet({"UCa": feed_xml([("a1", "Alpha unique headline here", "Alpha", 2, 100),
                                    ("a2", "Totally different story", "Alpha", 3, 100)])})
    result = run_collect(net, [channel("Alpha", "UCa")])
    assert [c["video_id"] for c in result["candidates"]] == ["a2"]
    assert {"title": "Alpha unique headline here",
            "url": "https://www.youtube.com/watch?v=a1",
            "reason": "unverifiable_duration"} in result["dropped"]


def test_collect_failed_watch_fetch_keeps_watch_video_unverified():
    class WatchFails(FakeNet):
        def __call__(self, url, timeout=20):
            if url.endswith("a1"):
                raise OSError("watch page down")
            return super().__call__(url, timeout)

    net = WatchFails({
        "UCa": feed_xml([("a1", "Alpha unique headline here", "Alpha", 2, 100)]),
        "UCb": feed_xml([("b1", "Beta own news item", "Beta", 2, 100)]),
    })
    result = run_collect(net, [channel("Alpha", "UCa"), channel("Beta", "UCb")])
    by_id = {c["video_id"]: c for c in result["candidates"]}
    assert set(by_id) == {"a1", "b1"}
    assert by_id["a1"]["duration_seconds"] is None
    assert by_id["a1"]["duration_verified"] is False
    assert by_id["b1"]["duration_verified"] is True
    assert result["dropped"] == []


def test_collect_candidates_carry_description_truncated_to_500():
    long_desc = "AI " + "x" * 800
    net = FakeNet({"UCa": feed_xml([("a1", "Alpha unique headline here", "Alpha", 2, 100, long_desc)])})
    result = run_collect(net, [channel("Alpha", "UCa")])
    got = result["candidates"][0]
    assert got["description"] == long_desc[:500]
    assert got["duration_verified"] is True


class FlakyFeed(FakeNet):
    def __init__(self, feeds, failures):
        super().__init__(feeds)
        self.failures = failures
        self.feed_calls = 0

    def __call__(self, url, timeout=20):
        if "feeds/videos.xml" in url:
            self.feed_calls += 1
            if self.feed_calls <= self.failures:
                raise OSError("temporary network error")
        return super().__call__(url, timeout)


def test_feed_failing_once_is_retried_and_ends_ok():
    sleeps = []
    net = FlakyFeed({"UCa": feed_xml([("a1", "Alpha unique headline here", "Alpha", 2, 100)])}, 1)
    result = video_feed.collect(WIN_START, WIN_END, [channel("Alpha", "UCa")], now=WIN_END,
                                fetch=net, shorts=no_short, sleep=sleeps.append)
    assert result["channels_checked"][0]["status"] == "ok"
    assert [c["video_id"] for c in result["candidates"]] == ["a1"]
    assert net.feed_calls == 2 and len(sleeps) == 1


def test_feed_failing_twice_ends_failed():
    net = FlakyFeed({"UCa": feed_xml([("a1", "Alpha unique headline here", "Alpha", 2, 100)])}, 2)
    result = run_collect(net, [channel("Alpha", "UCa")])
    assert result["channels_checked"][0]["status"] == "failed"
    assert net.feed_calls == 2


def test_http_4xx_is_not_retried():
    import urllib.error
    calls = []

    def fetch(url, timeout=20):
        calls.append(url)
        raise urllib.error.HTTPError(url, 404, "nf", {}, None)

    result = video_feed.collect(WIN_START, WIN_END, [channel("Alpha", "UCa")], now=WIN_END,
                                fetch=fetch, shorts=no_short, sleep=lambda s: None)
    assert result["channels_checked"][0]["status"] == "failed"
    assert len(calls) == 1


def test_results_keep_allowlist_order_when_fetches_finish_in_reverse():
    import time as _time
    chans = [channel("Chan%d" % i, "UC%d" % i) for i in range(4)]
    feeds = {"UC%d" % i: feed_xml([("v%d" % i, STORIES[i], "Chan%d" % i, 2, 100)])
             for i in range(4)}

    class Reverse(FakeNet):
        def __call__(self, url, timeout=20):
            for i in range(4):
                if url.endswith("UC%d" % i) or url.endswith("v%d" % i):
                    _time.sleep(0.02 * (3 - i))  # earlier channels finish last
            return super().__call__(url, timeout)

    result = run_collect(Reverse(feeds), chans)
    assert [c["source"] for c in result["channels_checked"]] == ["Chan0", "Chan1", "Chan2", "Chan3"]
    # equal views and age: rank ties keep input order, so enrichment order is input order
    assert [c["video_id"] for c in result["candidates"]] == ["v0", "v1", "v2", "v3"]


# ---- Task 5: reply validator, scoring, --check ----

import json  # noqa: E402

R_START = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
R_END = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


def r_item(n, **over):
    item = {
        "story_key": "org-event-%d" % n,
        "topic": "Topic %d" % n,
        "title": "Unique%d headline%d words%d" % (n, n, n),
        "url": "https://www.youtube.com/watch?v=vid%d" % n,
        "channel": "Chan%d" % n,
        "published_at": "2026-12-16T06:00:00Z",
        "also_seen_at": [],
        "summary": "S", "source": "YouTube", "score": 50, "why_it_matters": "W",
    }
    item.update(over)
    return item


def r_reply(items, **over):
    reply = {"collector": "video", "collector_summary": "Summary.", "items": items,
             "window": {"start": "2026-12-15T12:00:00Z", "end": "2026-12-16T12:00:00Z"},
             "candidates_considered": 3, "sources_checked": []}
    reply.update(over)
    return reply


def test_check_reply_accepts_valid_and_empty_reply():
    assert video_feed.check_reply(r_reply([r_item(1), r_item(2)]), R_START, R_END) == []
    assert video_feed.check_reply(r_reply([]), R_START, R_END) == []


def test_check_reply_accepts_inclusive_window_bounds():
    items = [r_item(1, published_at="2026-12-15T12:00:00Z"),
             r_item(2, published_at="2026-12-16T12:00:00Z")]
    assert video_feed.check_reply(r_reply(items), R_START, R_END) == []


def test_check_reply_flags_each_problem():
    check = lambda reply: video_feed.check_reply(reply, R_START, R_END)  # noqa: E731
    assert check(r_reply([r_item(1), r_item(2, channel="Chan1")])) == [
        "items 1 and 2 are from the same channel 'Chan1'"]
    assert check(r_reply([r_item(n) for n in range(1, 7)])) == ["6 items, at most 5 allowed"]
    assert check(r_reply([r_item(1, url="")])) == ["item 1 has no url"]
    assert check(r_reply([r_item(1, published_at=None)])) == ["item 1 has no published_at"]
    assert check(r_reply([r_item(1, published_at="2026-12-14T00:00:00Z")])) == [
        "item 1 published_at 2026-12-14T00:00:00Z is outside the window"]
    assert check(r_reply([r_item(1, published_at="garbage")])) == [
        "item 1 has an unreadable published_at 'garbage'"]
    same_vid = r_item(2, url="https://www.youtube.com/watch?v=vid1&t=5s")
    assert check(r_reply([r_item(1), same_vid])) == ["items 1 and 2 share video id vid1"]
    assert check(r_reply([r_item(1), r_item(2, story_key="org-event-1")])) == [
        "items 1 and 2 share story_key 'org-event-1'"]
    assert check(r_reply([r_item(1, story_key="")])) == ["item 1 has no story_key"]
    other = r_item(2, also_seen_at=["https://www.youtube.com/watch?v=vid1"])
    assert check(r_reply([r_item(1), other])) == [
        "items 1 and 2 share the link https://www.youtube.com/watch?v=vid1"]
    similar = r_item(2, title="Unique1 headline1 words1 extra")
    assert check(r_reply([r_item(1), similar])) == [
        "items 1 and 2 look like the same story (similar titles)"]
    assert check(r_reply([r_item(1)], collector_summary="")) == ["collector_summary is missing"]
    assert check(r_reply([r_item(1, topic="")])) == ["item 1 has no topic"]


def test_score_candidate_tiers_and_freshness():
    c = {"views": 100_000, "published_at": R_END - timedelta(hours=2), "subscribers": 2_000_000}
    score, parts = video_feed.score_candidate(c, R_END, R_START)
    assert parts == {"traction": 50, "authority": 30, "freshness": 20 - round(20 * 2 / 24)}
    assert score == sum(parts.values())
    # tier boundaries: views per hour over a 10 hour age
    def traction(vph):
        cc = {"views": vph * 10, "published_at": R_END - timedelta(hours=10), "subscribers": 1}
        return video_feed.score_candidate(cc, R_END, R_START)[1]["traction"]
    assert [traction(v) for v in (50_000, 10_000, 2_000, 500, 100, 99)] == [50, 40, 30, 20, 10, 5]

    def authority(subs):
        cc = {"views": 1, "published_at": R_END, "subscribers": subs}
        return video_feed.score_candidate(cc, R_END, R_START)[1]["authority"]
    assert [authority(s) for s in (2_000_000, 1_000_000, 500_000, 250_000, 100_000)] == [30, 25, 20, 15, 10]
    old = {"views": 0, "published_at": R_START, "subscribers": 100_000}
    assert video_feed.score_candidate(old, R_END, R_START) == (15, {"traction": 5, "authority": 10, "freshness": 0})
    none_views = {"views": None, "published_at": R_END, "subscribers": None}
    assert video_feed.score_candidate(none_views, R_END, R_START)[1] == {
        "traction": 5, "authority": 10, "freshness": 20}


def test_collect_adds_score_and_breakdown():
    net = FakeNet({"UCa": feed_xml([("a1", "A fine video", "Alpha", 2, 100)])})
    result = run_collect(net, [channel("Alpha", "UCa")])
    c = result["candidates"][0]
    assert set(c["score_breakdown"]) == {"traction", "authority", "freshness"}
    assert c["score"] == sum(c["score_breakdown"].values())


def test_cli_check_ok_and_problems(tmp_path, capsys):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(r_reply([r_item(1)])), encoding="utf-8")
    base = ["--start", "2026-12-15T12:00:00Z", "--end", "2026-12-16T12:00:00Z"]
    assert video_feed.main(["--check", str(good)] + base) == 0
    assert capsys.readouterr().out == "OK\n"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(r_reply([r_item(1, topic="")])), encoding="utf-8")
    assert video_feed.main(["--check", str(bad)] + base) == 1
    assert capsys.readouterr().out == "item 1 has no topic\n"


# ---- Task 7: descriptions and the sandbox fallback ----

def test_parse_feed_extracts_description(entries):
    assert entries[0]["description"] == "Sample description."
    assert all("description" in e for e in entries)


def test_parse_feed_description_missing_is_empty_and_unescaped():
    xml = feed_xml([("v1", "T", "C", 1, 5)]).replace(
        "<media:description>About AI models.</media:description>", "")
    assert video_feed.parse_feed(xml)[0]["description"] == ""
    xml2 = feed_xml([("v1", "T", "C", 1, 5, "Tom &amp;amp; Jerry")])
    assert video_feed.parse_feed(xml2)[0]["description"] == "Tom & Jerry"


def test_is_feed_short():
    assert video_feed.is_feed_short("https://www.youtube.com/shorts/abc123") is True
    assert video_feed.is_feed_short("https://www.youtube.com/watch?v=abc123") is False
    assert video_feed.is_feed_short("") is False


def test_looks_live_variants():
    assert video_feed.looks_live("LIVE: OpenAI DevDay", "") is True
    assert video_feed.looks_live("We live in interesting times", "") is True  # accepted false positive
    assert video_feed.looks_live("Claude livestream Q&A", "") is True
    assert video_feed.looks_live("Big live stream today", "") is True
    assert video_feed.looks_live("Premiere: new model", "") is True
    assert video_feed.looks_live("Plain title", "Join my livestream every Friday") is False
    assert video_feed.looks_live("Plain title", "Livestream: Q&A with the team") is True
    assert video_feed.looks_live("Plain title", "  ... Live from the keynote") is True
    assert video_feed.looks_live("Plain title", "In this livestream we test models") is True
    assert video_feed.looks_live("Plain title", "Streamed live on Dec 16") is True
    assert video_feed.looks_live(
        "OpenAI's Skydive Just Changed AI Forever",
        "In this video we are going through OpenAI's launch film, the full launch "
        "livestream, the help pages and more.") is False
    assert video_feed.looks_live("Plain title", "This was streamed live on Friday") is True
    assert video_feed.looks_live("Plain title", "premiered yesterday") is True
    assert video_feed.looks_live("Plain title", "we live in a world of models") is False
    assert video_feed.looks_live("Delivery and olive oil", "") is False


def test_is_ai_related_variants():
    assert video_feed.is_ai_related("Claude Opus 5 review", "") is True
    assert video_feed.is_ai_related("Weekly update", "We cover A.I. news") is True
    assert video_feed.is_ai_related("Weekly update", "Artificial Intelligence today") is True
    assert video_feed.is_ai_related("Why Distributed Systems Crash Under Load",
                                    "Queues and retries explained.") is False
    assert video_feed.is_ai_related("He said it would rain", "We maintain the garden") is False
    assert video_feed.is_ai_related("Fine-tuning tips", "") is True
    assert video_feed.is_ai_related("Building agents", "") is True
    assert video_feed.is_ai_related("Reasoning", "the Gemini family") is True


def test_build_candidate_feed_short_skips_network_check():
    entry = {"video_id": "s1", "title": "T", "url": "https://www.youtube.com/shorts/s1",
             "channel": "Alpha", "published_at": NOW, "views": 5, "description": "d"}

    def must_not_call(video_id):
        raise AssertionError("shorts() must not be called for a /shorts/ link")

    got = video_feed.build_candidate(entry, channel("Alpha", "UCa"), fetch=FakeNet({}),
                                     shorts=must_not_call, sleep=lambda s: None)
    assert got["is_short"] is True


class BlockedWatch(FakeNet):
    def __call__(self, url, timeout=20):
        if "/watch?v=" in url:
            return "<html>Sign in to confirm you're not a bot</html>"
        return super().__call__(url, timeout)


def test_build_candidate_live_from_text_when_page_unreadable():
    base = {"video_id": "v1", "url": "https://www.youtube.com/watch?v=v1", "channel": "Alpha",
            "published_at": NOW, "views": 5}
    live = {**base, "title": "Claude livestream", "description": ""}
    got = video_feed.build_candidate(live, channel("Alpha", "UCa"), fetch=BlockedWatch({}),
                                     shorts=no_short, sleep=lambda s: None)
    assert got["is_live"] is True
    assert got["duration_seconds"] is None and got["duration_verified"] is False
    normal = {**base, "title": "Claude tips", "description": "Tips for AI."}
    got2 = video_feed.build_candidate(normal, channel("Alpha", "UCa"), fetch=BlockedWatch({}),
                                      shorts=no_short, sleep=lambda s: None)
    assert got2["is_live"] is False and got2["duration_verified"] is False


def test_build_candidate_readable_page_flag_wins_over_text():
    entry = {"video_id": "v1", "url": "https://www.youtube.com/watch?v=v1", "channel": "Alpha",
             "published_at": NOW, "views": 5, "title": "LIVE: not really", "description": ""}
    got = video_feed.build_candidate(entry, channel("Alpha", "UCa"), fetch=FakeNet({}),
                                     shorts=no_short, sleep=lambda s: None)
    assert got["is_live"] is False
    assert got["duration_verified"] is True


# --- check_reply hardening ---

START = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
END = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


def _good_reply():
    return {
        "collector": "video",
        "window": {"start": "2026-12-15T12:00:00Z", "end": "2026-12-16T12:00:00Z"},
        "collector_summary": "Summary.",
        "candidates_considered": 3,
        "sources_checked": [],
        "items": [{
            "story_key": "a-b", "topic": "T", "title": "Title one", "summary": "S",
            "url": "https://www.youtube.com/watch?v=abc", "source": "YouTube",
            "channel": "Ch", "published_at": "2026-12-16T06:00:00Z",
            "score": 50, "why_it_matters": "W",
        }],
    }


def test_check_reply_good_reply_is_ok():
    assert video_feed.check_reply(_good_reply(), START, END) == []


def _mutate(fn):
    reply = _good_reply()
    fn(reply)
    return video_feed.check_reply(reply, START, END)


@pytest.mark.parametrize("fn", [
    lambda r: r.pop("window"),
    lambda r: r.update(window="x"),
    lambda r: r["window"].pop("start"),
    lambda r: r["window"].pop("end"),
    lambda r: r["window"].update(start="garbage"),
    lambda r: r["window"].update(end="2026-12-16T13:00:00Z"),
    lambda r: r["window"].update(start="2026-12-15T11:00:00Z"),
    lambda r: r.update(items=None),
    lambda r: r.update(items="nope"),
    lambda r: r.update(items=["x"]),
    lambda r: r["items"][0].update(published_at=12345),
    lambda r: r.pop("collector"),
    lambda r: r.pop("candidates_considered"),
    lambda r: r.pop("sources_checked"),
    lambda r: r["items"][0].pop("title"),
    lambda r: r["items"][0].pop("summary"),
    lambda r: r["items"][0].pop("source"),
    lambda r: r["items"][0].pop("score"),
    lambda r: r["items"][0].pop("why_it_matters"),
])
def test_check_reply_reports_each_problem(fn):
    assert _mutate(fn)


def test_check_reply_sample_matches_team_validator():
    sys.path.insert(0, str(ROOT))
    import json
    from collectors import run_collector
    from collectors.video import SPEC
    data = json.loads((ROOT / "collectors" / "samples" / "video.sample.json").read_text(encoding="utf-8"))
    start = video_feed.parse_iso(data["window"]["start"])
    end = video_feed.parse_iso(data["window"]["end"])
    assert video_feed.check_reply(data, start, end) == []
    assert run_collector.validate_output(SPEC, data) == []
    no_window = json.loads(json.dumps(data))
    del no_window["window"]
    assert video_feed.check_reply(no_window, start, end)
    no_items = json.loads(json.dumps(data))
    no_items["items"] = None
    assert video_feed.check_reply(no_items, start, end)


def test_check_cli_unreadable_file(tmp_path, capsys):
    code = video_feed.main(["--check", str(tmp_path / "missing.json"),
                            "--start", "2026-12-15T12:00:00Z", "--end", "2026-12-16T12:00:00Z"])
    out = capsys.readouterr().out.strip().splitlines()
    assert code == 1 and len(out) == 1 and out[0].startswith("cannot read ")
