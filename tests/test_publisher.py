from datetime import datetime, timezone
import json

import httpx
import pytest

from dahan_os.social import Media, Post, Publisher

ACCTS = {
    "fb": {"platform": "facebook", "page_id": "P1", "token_env": "T_META"},
    "ig": {"platform": "instagram", "ig_user_id": "IG1", "token_env": "T_META"},
    "yt": {"platform": "youtube", "token_env": "T_GOOG"},
    "gbp": {"platform": "gbp", "account_id": "A1", "location_id": "L1", "token_env": "T_GOOG"},
}
IMG = Media("image", url="https://x.test/a.jpg")


@pytest.fixture(autouse=True)
def tokens(monkeypatch):
    monkeypatch.setenv("T_META", "meta-secret")
    monkeypatch.setenv("T_GOOG", "goog-secret")


def live(handler):
    seen = []

    def h(req):
        seen.append(req)
        return handler(req)
    return Publisher(ACCTS, client=httpx.Client(transport=httpx.MockTransport(h)),
                     dry_run=False, sleep=lambda s: None), seen


def test_dry_run_sends_nothing_and_hides_tokens():
    def boom(req):
        raise AssertionError("network used in dry run")
    pub = Publisher(ACCTS, client=httpx.Client(transport=httpx.MockTransport(boom)))
    [r] = pub.publish(Post("hi", ["fb"], media=[IMG]))
    assert r.ok and "meta-secret" not in " ".join(r.plan) and "***" in r.plan[0]


def test_facebook_scheduled_photo():
    pub, seen = live(lambda r: httpx.Response(200, json={"id": "ph1", "post_id": "P1_9"}))
    when = datetime(2027, 1, 5, 17, tzinfo=timezone.utc)
    [r] = pub.publish(Post("hello", ["fb"], media=[IMG], publish_at=when))
    assert r.ok and r.id == "P1_9"
    body = dict(httpx.QueryParams(seen[0].content.decode()))
    assert seen[0].url.path == "/v23.0/P1/photos"
    assert body["published"] == "false" and body["scheduled_publish_time"] == str(int(when.timestamp()))


def test_instagram_waits_for_container():
    states = iter(["IN_PROGRESS", "FINISHED"])

    def h(req):
        if req.method == "GET":
            return httpx.Response(200, json={"status_code": next(states)})
        if req.url.path.endswith("/media"):
            return httpx.Response(200, json={"id": "C1"})
        return httpx.Response(200, json={"id": "M1"})
    pub, seen = live(h)
    [r] = pub.publish(Post("cap", ["ig"], media=[IMG]))
    assert r.ok and r.id == "M1"
    assert [q.method for q in seen] == ["POST", "GET", "GET", "POST"]
    assert "creation_id=C1" in seen[-1].content.decode()


def test_instagram_carousel_builds_children():
    n = iter(range(100))

    def h(req):
        if req.method == "GET":
            return httpx.Response(200, json={"status_code": "FINISHED"})
        return httpx.Response(200, json={"id": f"id{next(n)}"})
    pub, seen = live(h)
    [r] = pub.publish(Post("cap", ["ig"], media=[IMG, IMG]))
    assert r.ok
    parent = dict(httpx.QueryParams(seen[4].content.decode()))
    assert parent["media_type"] == "CAROUSEL" and parent["children"] == "id0,id1"


def test_youtube_resumable_upload(tmp_path):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x" * 10)

    def h(req):
        if req.method == "POST":
            return httpx.Response(200, headers={"location": "https://www.googleapis.com/upload/s/1"})
        return httpx.Response(200, json={"id": "VID"})
    pub, seen = live(h)
    when = datetime(2027, 1, 5, 17, tzinfo=timezone.utc)
    [r] = pub.publish(Post("desc", ["yt"], media=[Media("video", path=str(f))], title="T", publish_at=when))
    assert r.ok and r.id == "VID"
    meta = json.loads(seen[0].content)
    assert meta["status"]["privacyStatus"] == "private" and meta["status"]["publishAt"]
    assert seen[0].headers["authorization"] == "Bearer goog-secret"
    assert seen[1].method == "PUT" and seen[1].content == b"x" * 10


def test_gbp_post_with_cta():
    pub, seen = live(lambda r: httpx.Response(200, json={"name": "accounts/A1/locations/L1/localPosts/9"}))
    [r] = pub.publish(Post("news", ["gbp"], media=[IMG], link="https://p5.test"))
    body = json.loads(seen[0].content)
    assert r.ok and body["callToAction"]["url"].startswith("https://p5.test?utm_source=google_business") and body["media"][0]["sourceUrl"]


def test_one_failure_does_not_stop_others():
    def h(req):
        if "graph.facebook.com" in req.url.host:
            return httpx.Response(400, json={"error": {"message": "bad token"}})
        return httpx.Response(200, json={"name": "x"})
    pub, _ = live(h)
    fb, gbp = pub.publish(Post("hi", ["fb", "gbp"], media=[IMG]))
    assert not fb.ok and "bad token" in fb.error and gbp.ok


def test_checks_block_bad_posts():
    pub = Publisher(ACCTS)
    with pytest.raises(ValueError) as e:
        pub.publish(Post("#a " * 31, ["ig", "yt", "nope"]))
    msg = str(e.value)
    assert "hashtags" in msg and "needs at least one" in msg and "title" in msg and "nope" in msg


def test_missing_token_live(monkeypatch):
    monkeypatch.delenv("T_META")
    pub, _ = live(lambda r: httpx.Response(200, json={"id": "1"}))
    [r] = pub.publish(Post("hi", ["fb"]))
    assert not r.ok and "$T_META" in r.error
