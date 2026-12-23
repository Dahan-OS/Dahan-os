import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("har_map", Path(__file__).parents[1] / "tools/har_map.py")
har_map = importlib.util.module_from_spec(spec)
spec.loader.exec_module(har_map)


def entry(method, url, status=200, post=None, headers=()):
    req = {"method": method, "url": url, "headers": [{"name": h, "value": "SECRET"} for h in headers]}
    if post:
        req["postData"] = post
    return {"request": req, "response": {"status": status}}


def test_groups_templates_and_strips_values():
    har = {"log": {"entries": [
        entry("GET", "https://graph.facebook.com/v23.0/12345/feed?fields=id&access_token=SECRET"),
        entry("GET", "https://graph.facebook.com/v23.0/67890/feed?limit=5", headers=["Cookie"]),
        entry("POST", "https://graph.facebook.com/v23.0/12345/media", 400,
              {"mimeType": "application/x-www-form-urlencoded", "text": "image_url=SECRET&caption=SECRET"}),
        entry("GET", "https://static.test/app.js"),
    ]}}
    eps = har_map.build(har)
    assert len(eps) == 2
    feed = next(e for e in eps if e["path"].endswith("/feed"))
    assert feed["path"] == "/v23.0/{id}/feed" and feed["count"] == 2
    assert feed["query"] == ["access_token", "fields", "limit"]
    assert set(feed["auth"]) == {"cookie", "access_token param"}
    media = next(e for e in eps if e["path"].endswith("/media"))
    assert media["body"] == ["caption", "image_url"] and media["status"] == [400]
    assert "SECRET" not in har_map.markdown(eps)


def test_no_values_leak():
    secrets = ["eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOjF9.c2ln", "jane.doe@example.com", "sk_live_abc123",
               "hunter2", "c2VjcmV0dG9rZW4", "bob@x.io"]
    har = {"log": {"entries": [
        entry("GET", "https://user:hunter2@api.test/v2/users/jane.doe@example.com/keys/sk_live_abc123?c2VjcmV0dG9rZW4"),
        entry("POST", "https://api.test/v2/tokens/eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOjF9.c2ln", 200,
              {"mimeType": "application/json", "text": '{"bob@x.io": 1, "scope": "read"}'}),
        entry("POST", "https://api.test/v2/raw", 200,
              {"mimeType": "application/x-www-form-urlencoded", "text": "c2VjcmV0dG9rZW4"}),
    ]}}
    eps = har_map.build(har)
    out = har_map.markdown(eps) + str(eps)
    for s in secrets:
        assert s not in out, s
    paths = {e["path"] for e in eps}
    assert "/v2/users/{id}/keys/{id}" in paths and "/v2/tokens/{id}" in paths
    tok = next(e for e in eps if e["path"] == "/v2/tokens/{id}")
    assert tok["body"] == ["<key>", "scope"]
