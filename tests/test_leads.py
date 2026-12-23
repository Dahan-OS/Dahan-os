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


# ---- regressions from code review ----

def eml(body, headers="From: Squarespace <form-submission@squarespace.info>\n", ctype="text/plain"):
    return (f"{headers}Subject: Form\nContent-Type: {ctype}; charset=utf-8\n\n{body}").encode()


def test_form_sender_is_never_the_lead():
    lead = classify(from_email(eml("Name: Pat Q\nPhone: 310-555-0100\nMessage: ADU\n")))
    assert lead.email == "" and lead.name == "Pat Q" and lead.phone == "+13105550100"
    fwd = classify(from_email(eml("Phone: 310-555-0100\nMessage: kitchen remodel\n",
                                  "From: Mayer <mayer@primefivehomes.com>\n"), ("primefivehomes.com",)))
    assert fwd.email == "" and fwd.name == ""


def test_multiline_message_kept():
    body = "Name: Ann\nEmail: ann@x.com\nMessage: We want to build an ADU.\nBudget is about $400k.\n\nNeed it ASAP.\n\n(Sent via primefivehomes.com)\n"
    lead = classify(from_email(eml(body)))
    assert "$400k" in lead.message and "ASAP" in lead.message and "Sent via" not in lead.message
    assert lead.budget == 400_000 and "wants to start soon" in lead.reasons


def test_free_text_label_lines_stay_in_message():
    body = "Email: ann@x.com\nMessage: Hi there\nNote: the lot is steep\nAlso - we have plans\n"
    lead = from_email(eml(body))
    assert "lot is steep" in lead.message and "we have plans" in lead.message


def test_html_notification():
    body = ("<html><head><style>p{color:red}</style></head><body><p>Name:&nbsp;Jordan O&#39;Neil</p>"
            "<p>Email: j@x.com</p><p>Message: Kitchen &amp; bath remodel</p></body></html>")
    lead = from_email(eml(body, ctype="text/html"))
    assert lead.name == "Jordan O'Neil" and lead.message == "Kitchen & bath remodel" and "color" not in lead.message


def test_field_misfiling():
    wf = from_fields({"payload": {"name": "Contact Form", "data": {"Name": "Jane Doe", "Email": "j@x.com"}}})
    assert wf.name == "Jane Doe"
    co = from_fields({"Name": "Jane Doe", "Company name": "Acme LLC", "Email": "j@x.com"})
    assert co.name == "Jane Doe"
    nl = from_fields({"Name": "Jane", "Last name": "Doe"})
    assert nl.name == "Jane Doe"
    pt = from_fields({"Property type": "Single family", "IP address": "73.1.2.3", "City": "Encino"})
    assert pt.location == "Encino"
    em = from_fields({"Email me updates": "Yes", "Email": "real@x.com"})
    assert em.email == "real@x.com"
    assert classify(from_fields({"email": "a@b.com\nBcc: x", "phone": "3105550100"})).email == ""


def test_numbers():
    assert parse_budget("3m x 4m room", strict=True) is None
    assert parse_budget("2k sq ft house", strict=True) is None
    assert parse_budget("$1.000.000") == 1_000_000
    assert parse_budget("around $1.2M") == 1_200_000
    from dahan_os.workflow.leads import norm_phone
    assert norm_phone("(310) 555-0142 ext 12") == "+13105550142;ext=12"
    assert norm_phone("555-0142") == "5550142"
    assert not classify(from_fields({"phone": "555-0142", "message": "remodel"})).spam


def test_gmail_skipped_for_repeat_and_bad_email_does_not_crash(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "n")

    def h(req):
        if req.url.path.endswith("/query"):
            return httpx.Response(200, json={"results": [{"url": "https://notion/x"}]})
        raise AssertionError(f"unexpected {req.url}")
    cfg = {"log": str(tmp_path / "l.jsonl"), "notion": {"database_id": "DB"}, "gmail": {}}
    _, steps = Intake(cfg, httpx.Client(transport=httpx.MockTransport(h)), live=True).process(
        from_fields({"name": "A", "email": "a@x.com", "message": "again"}))
    assert [s.name for s in steps] == ["log", "notion"]


def test_server_rejects_negative_length_and_odd_secret(tmp_path):
    import http.client
    intake = Intake({"log": str(tmp_path / "l.jsonl")}, live=False)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(intake, "sekret"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
    c.putrequest("POST", "/lead")
    c.putheader("X-Dahan-Secret", "sekret")
    c.putheader("Content-Length", "-1")
    c.endheaders()
    assert c.getresponse().status == 400
    c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
    c.putrequest("POST", "/lead")
    c.putheader("X-Dahan-Secret", "s\u00e9kret".encode("latin-1"))
    c.putheader("Content-Length", "0")
    c.endheaders()
    assert c.getresponse().status == 401
    srv.shutdown()
