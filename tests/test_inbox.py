from datetime import datetime, timedelta, timezone

import httpx

from dahan_os.social.inbox import collect, post_stats, render, render_stats

NOW = datetime.now(timezone.utc)
RECENT = (NOW - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S+0000")
OLD = (NOW - timedelta(days=60)).strftime("%Y-%m-%dT%H:%M:%SZ")
ACCTS = {
    "fb": {"platform": "facebook", "page_id": "P1", "token_env": "T"},
    "ig": {"platform": "instagram", "ig_user_id": "IG", "token_env": "T", "username": "primefivehomes"},
    "gbp": {"platform": "gbp", "account_id": "A", "location_id": "L", "token_env": "T"},
    "yt": {"platform": "youtube", "token_env": "T"},
}


def handler(req):
    p = req.url.path
    if p.endswith("/P1/posts") and "comments.limit(50)" in req.url.params["fields"]:
        return httpx.Response(200, json={"data": [{"id": "p", "permalink_url": "https://fb/p", "comments": {"data": [
            {"id": "c1", "from": {"id": "u", "name": "Ann"}, "message": "How much for an ADU?", "created_time": RECENT,
             "comments": {"data": [{"from": {"id": "someone"}}]}},
            {"id": "c2", "from": {"id": "u2", "name": "Bo"}, "message": "Nice", "created_time": RECENT,
             "comments": {"data": [{"from": {"id": "P1"}}]}},
            {"id": "c3", "from": {"id": "P1", "name": "Prime Five"}, "message": "ours", "created_time": RECENT}]}}]})
    if p.endswith("/P1/posts"):
        return httpx.Response(200, json={"data": [{"id": "p", "message": "Framing up", "created_time": RECENT,
            "reactions": {"summary": {"total_count": 12}}, "comments": {"summary": {"total_count": 3}}, "shares": {"count": 2}}]})
    if p.endswith("/IG/media") and "like_count" in req.url.params["fields"]:
        return httpx.Response(200, json={"data": [{"id": "m", "caption": "Reel", "timestamp": RECENT, "media_type": "VIDEO", "like_count": 40, "comments_count": 5}]})
    if p.endswith("/IG/media"):
        return httpx.Response(200, json={"data": [{"id": "m", "permalink": "https://ig/m", "comments": {"data": [
            {"id": "i1", "username": "carl", "text": "Where is this?", "timestamp": RECENT,
             "replies": {"data": [{"username": "someoneelse"}]}},
            {"id": "i2", "username": "dee", "text": "old", "timestamp": OLD}]}}]})
    if p.endswith("/reviews"):
        assert req.headers["authorization"] == "Bearer tok"
        return httpx.Response(200, json={"reviews": [
            {"name": "r1", "reviewer": {"displayName": "Eve"}, "starRating": "FIVE", "comment": "Great",
             "createTime": RECENT.replace("+0000", "Z"), "reviewReply": {"comment": "Thanks"}},
            {"name": "r2", "reviewer": {"displayName": "Fay"}, "starRating": "TWO", "comment": "Late",
             "createTime": RECENT.replace("+0000", "Z")}]})
    raise AssertionError(p)


def test_inbox_merges_and_flags(monkeypatch):
    monkeypatch.setenv("T", "tok")
    items = collect(ACCTS, httpx.Client(transport=httpx.MockTransport(handler)))
    by = {i.ref: i for i in items}
    assert set(by) == {"c1", "c2", "i1", "r1", "r2"}  # old IG comment dropped, youtube skipped
    assert not by["c1"].answered and by["c2"].answered
    assert not by["i1"].answered  # reply exists but not from our account
    assert by["r1"].answered and not by["r2"].answered and by["r2"].rating == 2
    out = render(items)
    assert "3 unanswered" in out and "★★" in out


def test_one_account_error_is_reported(monkeypatch):
    monkeypatch.setenv("T", "tok")
    c = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403, text="nope")))
    items = collect({"fb": ACCTS["fb"]}, c)
    assert items[0].kind == "error" and "403" in items[0].text


def test_stats(monkeypatch):
    monkeypatch.setenv("T", "tok")
    rows = post_stats(ACCTS, httpx.Client(transport=httpx.MockTransport(handler)))
    assert {r["account"]: r["likes"] for r in rows} == {"fb": 12, "ig": 40}
    assert "Framing up" in render_stats(rows)
