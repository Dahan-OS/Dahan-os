import json
import threading
import urllib.request
from pathlib import Path

import httpx
import pytest

from dahan_os.workflow.leads import Intake, classify, from_email, from_fields, parse_budget, parse_source
from dahan_os.workflow.server import ThreadingHTTPServer, make_handler

FIX = Path(__file__).parent / "fixtures"


def test_email_form_notification():
    lead = classify(from_email((FIX / "squarespace_lead.eml").read_bytes()))
    assert lead.name == "Jordan Lee" and lead.email == "jordan.lee@example.com"
    assert lead.phone == "+13105550142" and lead.budget == 400_000
    assert lead.project_type == "adu" and not lead.spam
    assert {"phone given", "adu", "wants to start soon", "in service area"} <= set(lead.reasons)
    assert lead.score >= 75 and lead.received_at.startswith("2026-12-22")


def test_json_any_key_names():
    lead = classify(from_fields({"First Name": "sam", "Last Name": "ortiz", "Your Email": "s@x.com",
                                 "Tell us about your project": "Kitchen remodel, around $80k",
                                 "zip_code": "91403"}))
    assert lead.name == "sam ortiz".title() and lead.phone == ""
    assert lead.project_type == "remodel" and lead.budget == 80_000 and lead.location == "91403"


def test_zip_is_not_a_budget():
    assert parse_budget("we live in 90046 and want a new custom home", strict=True) is None
    assert parse_budget("1.2M") == 1_200_000 and parse_budget("150,000") == 150_000


def test_spam():
    lead = classify(from_fields({"name": "Rank Pro", "email": "a@b.co",
                                 "message": "We offer SEO and backlink packages to increase your ranking"}))
    assert lead.spam and lead.score == 0
    assert classify(from_fields({"message": "hello"})).spam  # no contact info


def test_intake_dry_run_touches_nothing(tmp_path):
    cfg = {"log": str(tmp_path / "l.jsonl"), "notion": {"database_id": "DB"}, "gmail": {}}
    c = httpx.Client(transport=httpx.MockTransport(lambda r: pytest.fail("network in dry run")))
    lead, steps = Intake(cfg, c, live=False).process(from_fields({"name": "A", "email": "a@x.com", "message": "ADU"}))
    assert [s.name for s in steps] == ["log", "notion", "gmail"] and all(s.ok for s in steps)
    assert not (tmp_path / "l.jsonl").exists()


def test_intake_live_dedupes_in_notion_and_drafts(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "n")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "c")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "s")
    monkeypatch.setenv("GOOGLE_REFRESH_GMAIL", "r")
    seen, existing = [], {"hit": False}

    def h(req):
        seen.append(req)
        if req.url.path.endswith("/query"):
            return httpx.Response(200, json={"results": [{"url": "https://notion/x"}] if existing["hit"] else []})
        if req.url.path == "/v1/pages":
            props = json.loads(req.content)["properties"]
            assert props["Email"] == {"email": "a@x.com"} and props["Status"]["select"]["name"] == "New"
            return httpx.Response(200, json={"url": "https://notion/new"})
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 3600})
        if req.url.path.endswith("/drafts"):
            return httpx.Response(200, json={"id": "d1"})
        raise AssertionError(req.url)
    cfg = {"log": str(tmp_path / "l.jsonl"), "notion": {"database_id": "DB"}, "gmail": {}}
    intake = Intake(cfg, httpx.Client(transport=httpx.MockTransport(h)), live=True)
    _, steps = intake.process(from_fields({"name": "A", "email": "a@x.com", "message": "ADU please"}))
    assert [s.detail for s in steps][1:] == ["https://notion/new", "draft d1 (not sent)"]
    assert not any("/send" in str(r.url) for r in seen)
    existing["hit"] = True
    _, steps = intake.process(from_fields({"name": "A", "email": "a@x.com", "message": "again"}))
    assert steps[1].detail.startswith("already in Notion")
    assert len((tmp_path / "l.jsonl").read_text().splitlines()) == 2


def test_webhook_server(tmp_path):
    intake = Intake({"log": str(tmp_path / "l.jsonl")}, live=False)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(intake, "sekret"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/lead"
    body = json.dumps({"name": "Kim", "phone": "310 555 0100", "message": "new custom home in Brentwood"}).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json", "X-Dahan-Secret": "sekret"})
    with urllib.request.urlopen(req) as r:
        out = json.loads(r.read())
    assert r.status == 202 and out["type"] == "new_build" and out["score"] > 0
    bad = urllib.request.Request(url, body, {"X-Dahan-Secret": "wrong"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(bad)
    assert e.value.code == 401
    srv.shutdown()


def test_parse_source_detects_format():
    assert parse_source(b'{"email": "a@x.com"}').email == "a@x.com"
    assert parse_source((FIX / "squarespace_lead.eml").read_bytes()).source == "email"


def test_followup_skips_answered_questions():
    from dahan_os.workflow.leads import draft_followup
    known = classify(from_email((FIX / "squarespace_lead.eml").read_bytes()))
    _, body = draft_followup(known, {})
    assert "start" not in body and "budget" not in body and "property address" in body
    bare = classify(from_fields({"name": "A", "email": "a@x.com", "message": "Interested"}))
    _, body = draft_followup(bare, {})
    assert "(or neighborhood)" in body and "start" in body and "budget range" in body
