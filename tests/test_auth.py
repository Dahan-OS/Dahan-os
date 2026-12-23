import os

import httpx

from dahan_os import auth
from dahan_os.social import Post, Publisher


def test_meta_pages_and_snippet():
    def h(req):
        if req.url.path.endswith("/oauth/access_token"):
            assert req.url.params["fb_exchange_token"] == "short"
            return httpx.Response(200, json={"access_token": "long"})
        assert req.url.params["access_token"] == "long"
        return httpx.Response(200, json={"data": [
            {"id": "1", "name": "Prime Five Homes", "access_token": "pt1",
             "instagram_business_account": {"id": "17", "username": "primefivehomes"}},
            {"id": "2", "name": "The Dream Builders Project", "access_token": "pt2"}]})
    c = httpx.Client(transport=httpx.MockTransport(h))
    pages = auth.meta_pages(c, auth.meta_long_lived(c, "app", "sec", "short"))
    toml, toks = auth.accounts_snippet(pages)
    assert toks == {"META_TOKEN_PRIME_FIVE_HOMES": "pt1", "META_TOKEN_THE_DREAM_BUILDERS_PROJECT": "pt2"}
    assert "[prime_five_homes_ig]" in toml and 'ig_user_id = "17"' in toml
    assert "pt1" not in toml


def test_secrets_roundtrip(tmp_path, monkeypatch):
    f = tmp_path / ".secrets.env"
    auth.save_secrets({"A_X": "1"}, f)
    auth.save_secrets({"B_X": "2"}, f)
    assert oct(f.stat().st_mode & 0o777) == "0o600"
    monkeypatch.delenv("A_X", raising=False)
    monkeypatch.setenv("B_X", "keep")
    auth.load_secrets(f)
    assert os.environ["A_X"] == "1" and os.environ["B_X"] == "keep"


def test_google_refresh_used_by_adapter(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "sec")
    monkeypatch.setenv("RT", "refresh")
    from dahan_os.social.base import Adapter
    Adapter._google_cache.clear()
    seen = []

    def h(req):
        seen.append(req)
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "fresh", "expires_in": 3599})
        return httpx.Response(200, json={"name": "p"})
    acct = {"gbp": {"platform": "gbp", "account_id": "A", "location_id": "L", "refresh_token_env": "RT"}}
    pub = Publisher(acct, client=httpx.Client(transport=httpx.MockTransport(h)), dry_run=False)
    pub.publish(Post("a", ["gbp"]))
    pub.publish(Post("b", ["gbp"]))
    assert [r.url.host for r in seen].count("oauth2.googleapis.com") == 1  # cached
    assert seen[-1].headers["authorization"] == "Bearer fresh"


def test_dry_run_never_refreshes_google(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "sec")
    monkeypatch.setenv("RT", "refresh")
    from dahan_os.social.base import Adapter
    Adapter._google_cache.clear()

    def h(req):
        raise AssertionError(f"network in dry run: {req.url}")
    acct = {"gbp": {"platform": "gbp", "account_id": "A", "location_id": "L", "refresh_token_env": "RT"}}
    [r] = Publisher(acct, client=httpx.Client(transport=httpx.MockTransport(h))).publish(Post("a", ["gbp"]))
    assert r.ok


def test_secrets_file_never_world_readable(tmp_path, monkeypatch):
    import stat as st
    seen = []
    real_open = os.open

    def spy(path, flags, mode=0o777, *a, **k):
        seen.append(mode)
        return real_open(path, flags, mode, *a, **k)
    monkeypatch.setattr(os, "open", spy)
    auth.save_secrets({"K": "v"}, tmp_path / ".secrets.env")
    assert seen and all(m & (st.S_IRWXG | st.S_IRWXO) == 0 for m in seen)
