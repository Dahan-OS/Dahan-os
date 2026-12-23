import json
import threading
from datetime import datetime, timezone

import httpx
import pytest

from dahan_os.cli import load_post
from dahan_os.social import Publisher
from dahan_os.social.queue import MAX_ATTEMPTS, Queue, QueueBusy

ACCTS = {
    "fb": {"platform": "facebook", "page_id": "P1", "token_env": "T"},
    "gbp": {"platform": "gbp", "account_id": "A", "location_id": "L", "token_env": "T"},
}
NOW = datetime(2027, 1, 5, 12, tzinfo=timezone.utc)
DUE = "2027-01-05T09:00:00+00:00"


def write(folder, name, when=DUE, targets='["fb", "gbp"]', text="hi", extra=""):
    (folder / name).write_text(f'targets = {targets}\ntext = "{text}"\npublish_at = "{when}"\n{extra}')


def pub(handler, monkeypatch, live=True):
    monkeypatch.setenv("T", "x")
    return Publisher(ACCTS, client=httpx.Client(transport=httpx.MockTransport(handler)), dry_run=not live)


def ok(calls):
    def h(req):
        calls.append(req)
        return httpx.Response(200, json={"id": "1", "name": "n"})
    return h


def statuses(folder, now=NOW):
    return {(i.file, i.target, i.status) for i in Queue(folder, load_post).items(now)}


def test_only_due_posts_go_and_never_twice(tmp_path, monkeypatch):
    write(tmp_path, "a.toml")
    write(tmp_path, "b.toml", "2027-01-06T09:00:00+00:00", text="later")
    calls = []
    p = pub(ok(calls), monkeypatch)
    assert len(Queue(tmp_path, load_post).run(p, NOW)) == 2
    assert Queue(tmp_path, load_post).run(p, NOW) == []
    assert len(calls) == 2
    assert {s for _, _, s in statuses(tmp_path) if True} == {"done", "pending"}


def test_rename_or_identical_content_does_not_repost(tmp_path, monkeypatch):
    write(tmp_path, "a.toml")
    calls = []
    p = pub(ok(calls), monkeypatch)
    Queue(tmp_path, load_post).run(p, NOW)
    (tmp_path / "a.toml").rename(tmp_path / "renamed.toml")
    write(tmp_path, "copy.toml")
    assert Queue(tmp_path, load_post).run(p, NOW) == [] and len(calls) == 2
    write(tmp_path, "again.toml", extra='repeat = "jan-2"\n')  # explicit repeat goes out
    assert len(Queue(tmp_path, load_post).run(p, NOW)) == 2


def test_duplicate_target_posts_once(tmp_path, monkeypatch):
    write(tmp_path, "a.toml", targets='["fb", "fb"]')
    calls = []
    Queue(tmp_path, load_post).run(pub(ok(calls), monkeypatch), NOW)
    assert len(calls) == 1


def test_clear_failures_retry_then_give_up(tmp_path, monkeypatch):
    write(tmp_path, "a.toml", targets='["fb"]')
    calls = []

    def h(req):
        calls.append(req)
        return httpx.Response(400, text="bad request")
    p = pub(h, monkeypatch)
    for _ in range(MAX_ATTEMPTS + 2):
        Queue(tmp_path, load_post).run(p, NOW)
    assert len(calls) == MAX_ATTEMPTS
    assert statuses(tmp_path) == {("a.toml", "fb", "gave_up")}


@pytest.mark.parametrize("fail", [
    lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("slow", request=req)),
    lambda req: httpx.Response(502, text="bad gateway"),
])
def test_ambiguous_failure_is_parked_not_retried(tmp_path, monkeypatch, fail):
    write(tmp_path, "a.toml", targets='["fb"]')
    calls = []

    def h(req):
        calls.append(req)
        return fail(req)
    p = pub(h, monkeypatch)
    [r] = Queue(tmp_path, load_post).run(p, NOW)
    assert r.unsure
    for _ in range(3):
        Queue(tmp_path, load_post).run(p, NOW)
    assert len(calls) == 1
    assert statuses(tmp_path) == {("a.toml", "fb", "check")}
    q = Queue(tmp_path, load_post)
    q.resolve("a.toml", "fb", posted_id="P1_77")
    assert statuses(tmp_path) == {("a.toml", "fb", "done")}


def test_resolve_retry_sends_again(tmp_path, monkeypatch):
    write(tmp_path, "a.toml", targets='["fb"]')
    state = {"targets": {}}
    from dahan_os.social.queue import content_key
    k = content_key(load_post(str(tmp_path / "a.toml")), "fb")
    state["targets"]["fb"] = {k: {"posting": "2027-01-05T09:00:01+00:00"}}  # crashed mid-publish
    (tmp_path / "state.json").write_text(json.dumps(state))
    calls = []
    p = pub(ok(calls), monkeypatch)
    assert Queue(tmp_path, load_post).run(p, NOW) == [] and statuses(tmp_path) == {("a.toml", "fb", "check")}
    Queue(tmp_path, load_post).resolve("a.toml", "fb", retry=True)
    Queue(tmp_path, load_post).run(p, NOW)
    assert len(calls) == 1


def test_second_runner_is_refused(tmp_path, monkeypatch):
    write(tmp_path, "a.toml", targets='["fb"]')
    gate, release, calls = threading.Event(), threading.Event(), []

    def slow(req):
        calls.append(req)
        gate.set()
        release.wait(5)
        return httpx.Response(200, json={"id": "1"})
    p = pub(slow, monkeypatch)
    t = threading.Thread(target=lambda: Queue(tmp_path, load_post).run(p, NOW))
    t.start()
    gate.wait(5)
    with pytest.raises(QueueBusy):
        Queue(tmp_path, load_post).run(p, NOW)
    release.set()
    t.join()
    assert len(calls) == 1


def test_stale_and_invalid(tmp_path, monkeypatch):
    write(tmp_path, "old.toml", "2027-01-01T09:00:00+00:00", targets='["fb"]')
    (tmp_path / "broken.toml").write_text("targets = [")
    write(tmp_path, "ok.toml", targets='["fb"]', text="fine")
    calls = []
    p = pub(ok(calls), monkeypatch)
    Queue(tmp_path, load_post).run(p, NOW)
    assert len(calls) == 1  # only ok.toml; broken file didn't abort the run
    st = statuses(tmp_path)
    assert ("old.toml", "fb", "stale") in st and ("broken.toml", "-", "invalid") in st
    Queue(tmp_path, load_post).run(p, NOW, include_stale=True)
    assert len(calls) == 2


def test_dry_run_records_nothing(tmp_path, monkeypatch):
    write(tmp_path, "a.toml")
    p = pub(lambda r: httpx.Response(200, json={}), monkeypatch, live=False)
    assert all(r.ok for r in Queue(tmp_path, load_post).run(p, NOW))
    assert not (tmp_path / "state.json").exists()


def test_bad_content_is_not_retried(tmp_path, monkeypatch):
    (tmp_path / "a.toml").write_text('targets = ["gbp"]\ntext = """' + "x" * 1600 + '"""\n')
    calls = []
    p = pub(lambda r: calls.append(r) or httpx.Response(200, json={}), monkeypatch)
    [r] = Queue(tmp_path, load_post).run(p, NOW)
    assert not r.ok and "1500" in r.error and not calls
    assert statuses(tmp_path) == {("a.toml", "gbp", "gave_up")}


def test_error_before_publish_write_is_retryable(tmp_path, monkeypatch):
    """IG: a timeout creating the container (before media_publish) is safe to retry."""
    monkeypatch.setenv("T", "x")
    accts = {"ig": {"platform": "instagram", "ig_user_id": "I", "token_env": "T"}}
    (tmp_path / "a.toml").write_text(
        f'targets = ["ig"]\ntext = "c"\npublish_at = "{DUE}"\n[[media]]\nkind = "image"\nurl = "https://x/a.jpg"\n')

    def h(req):
        raise httpx.ConnectTimeout("no", request=req)
    p = Publisher(accts, client=httpx.Client(transport=httpx.MockTransport(h)), dry_run=False)
    [r] = Queue(tmp_path, load_post).run(p, NOW)
    assert not r.ok and not r.unsure
    assert statuses(tmp_path) == {("a.toml", "ig", "failed")}
