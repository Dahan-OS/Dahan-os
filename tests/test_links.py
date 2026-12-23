import json

import httpx

from dahan_os.social import Media, Post, Publisher
from dahan_os.social.links import direct_media_url, tag


def test_direct_media_urls():
    assert direct_media_url("https://www.dropbox.com/scl/fi/abc/x.jpg?rlkey=k&dl=0") == \
        "https://www.dropbox.com/scl/fi/abc/x.jpg?rlkey=k&raw=1"
    assert direct_media_url("https://drive.google.com/file/d/1AbCdEfGhIjK/view?usp=sharing") == \
        "https://drive.usercontent.google.com/download?id=1AbCdEfGhIjK&export=view"
    assert direct_media_url("https://cdn.test/a.jpg") == "https://cdn.test/a.jpg"


def test_tag_keeps_existing_utm():
    assert tag("https://p5.test/x?utm_source=me", "facebook") == "https://p5.test/x?utm_source=me"
    assert tag("https://p5.test/x", "gbp", "849curson") == \
        "https://p5.test/x?utm_source=google_business&utm_medium=organic_social&utm_campaign=849curson"


def test_publisher_applies_per_platform(monkeypatch):
    monkeypatch.setenv("T", "x")
    seen = []

    def h(req):
        seen.append(req)
        return httpx.Response(200, json={"id": "1", "name": "n"})
    accts = {"fb": {"platform": "facebook", "page_id": "P", "token_env": "T"},
             "gbp": {"platform": "gbp", "account_id": "A", "location_id": "L", "token_env": "T"}}
    pub = Publisher(accts, client=httpx.Client(transport=httpx.MockTransport(h)), dry_run=False)
    post = Post("See https://p5.test/849", ["fb", "gbp"], link="https://p5.test/849", campaign="849curson",
                media=[Media("image", url="https://www.dropbox.com/s/k/a.jpg?dl=0")])
    pub.publish(post)
    fb = dict(httpx.QueryParams(seen[0].content.decode()))
    assert "utm_source=facebook" in fb["message"] and fb["url"].endswith("raw=1")
    g = json.loads(seen[1].content)
    assert "utm_source=google_business" in g["callToAction"]["url"] and "utm_source=google_business" in g["summary"]
    assert post.link == "https://p5.test/849"  # original untouched


def test_tag_text_only_whole_links():
    from dahan_os.social.links import tag_text
    t = tag_text("Home: https://p5.test and project https://p5.test/849curson.", "https://p5.test", "https://p5.test?utm_source=x")
    assert t == "Home: https://p5.test?utm_source=x and project https://p5.test/849curson."
    assert tag_text("See https://p5.test/849.", "https://p5.test/849", "T") == "See T."
