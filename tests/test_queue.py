from datetime import datetime, timezone

import httpx

from dahan_os.cli import load_post
from dahan_os.social import Publisher
from dahan_os.social.queue import MAX_ATTEMPTS, Queue

ACCTS = {
    "fb": {"platform": "facebook", "page_id": "P1", "token_env": "T"},
    "gbp": {"platform": "gbp", "account_id": "A", "location_id": "L", "token_env": "T"},
}
NOW = datetime(2027, 1, 5, 12, tzinfo=timezone.utc)


def write(folder, name, when, targets='["fb", "gbp"]'):
    (folder / name).write_text(f'targets = {targets}\ntext = "hi"\npublish_at = "{when}"\n')


def pub(handler, monkeypatch, live=True):
    monkeypatch.setenv("T", "x")
    return Publisher(ACCTS, client=httpx.Client(transport=httpx.MockTransport(handler)), dry_run=not live)


def test_only_due_posts_go_and_never_twice(tmp_path, monkeypatch):
    write(tmp_path, "a.toml", "2027-01-05T09:00:00+00:00")
    write(tmp_path, "b.toml", "2027-01-06T09:00:00+00:00")
    calls = []

    def h(req):
        calls.append(req)
        return httpx.Response(200, json={"id": "1", "name": "n"})
    p = pub(h, monkeypatch)
    q = Queue(tmp_path, load_post)
    assert len(q.run(p, NOW)) == 2
    assert len(calls) == 2
    assert Queue(tmp_path, load_post).run(p, NOW) == []  # rerun from saved state
    assert len(calls) == 2
    statuses = {(i.file, i.status) for i in Queue(tmp_path, load_post).items(NOW)}
    assert statuses == {("a.toml", "done"), ("b.toml", "pending")}


def test_failures_retry_then_give_up(tmp_path, monkeypatch):
    write(tmp_path, "a.toml", "2027-01-05T09:00:00+00:00", '["fb"]')
    p = pub(lambda r: httpx.Response(500, text="down"), monkeypatch)
    for _ in range(MAX_ATTEMPTS + 2):
        Queue(tmp_path, load_post).run(p, NOW)
    [it] = Queue(tmp_path, load_post).items(NOW)
    assert it.status == "gave_up" and "500" in it.detail


def test_dry_run_records_nothing(tmp_path, monkeypatch):
    write(tmp_path, "a.toml", "2027-01-05T09:00:00+00:00")
    p = pub(lambda r: httpx.Response(200, json={}), monkeypatch, live=False)
    assert all(r.ok for r in Queue(tmp_path, load_post).run(p, NOW))
    assert not (tmp_path / "state.json").exists()


def test_bad_content_is_not_retried(tmp_path, monkeypatch):
    (tmp_path / "a.toml").write_text('targets = ["gbp"]\ntext = """' + "x" * 1600 + '"""\n')
    calls = []
    p = pub(lambda r: calls.append(r) or httpx.Response(200, json={}), monkeypatch)
    [r] = Queue(tmp_path, load_post).run(p, NOW)
    assert not r.ok and "1500" in r.error and not calls
    [it] = Queue(tmp_path, load_post).items(NOW)
    assert it.status == "gave_up"
