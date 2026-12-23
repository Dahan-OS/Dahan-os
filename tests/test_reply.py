import json

import httpx
import pytest

from dahan_os.social.reply import Replier

A = {"fb": {"platform": "facebook", "page_id": "P", "token_env": "T"},
     "ig": {"platform": "instagram", "ig_user_id": "I", "token_env": "T"},
     "gbp": {"platform": "gbp", "account_id": "A", "location_id": "L", "token_env": "T"}}


def make(name, live, handler=None):
    c = httpx.Client(transport=httpx.MockTransport(handler or (lambda r: pytest.fail("network"))))
    return Replier(name, A[name], c, dry_run=not live)


def test_dry_run_plans_only(monkeypatch):
    r = make("fb", live=False)
    r.reply("123_456", "Thanks!")
    assert r.plan[0].startswith("POST https://graph.facebook.com/v23.0/123_456/comments")


def test_live_endpoints(monkeypatch):
    monkeypatch.setenv("T", "tok")
    seen = []

    def h(req):
        seen.append(req)
        return httpx.Response(200, json={"id": "new"})
    make("ig", True, h).reply("C9", "Thank you")
    make("gbp", True, h).reply("accounts/A/locations/L/reviews/R1", "Thanks for the review")
    assert seen[0].url.path.endswith("/C9/replies")
    assert seen[1].method == "PUT" and seen[1].url.path == "/v4/accounts/A/locations/L/reviews/R1/reply"
    assert json.loads(seen[1].content) == {"comment": "Thanks for the review"}


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        make("gbp", False).reply("R1", "hi")
    with pytest.raises(ValueError):
        make("ig", False).reply("C", "x" * 3000)
