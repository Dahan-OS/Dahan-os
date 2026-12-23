"""Content queue: post files in a folder, published when due, never twice.

Safety rules (each one exists because the alternative can double-post):
- One runner at a time: an exclusive lock on <folder>/.lock; a second runner exits.
- State is re-read under the lock and saved after every target.
- Before the publishing request, the target is marked "posting". If the run dies or the
  platform's answer is ambiguous (timeout, dropped connection, 5xx after the publishing
  write started), the target is parked as "check" and never auto-retried: someone looks
  at the account and runs `queue resolve`.
- Only clear failures (4xx, or errors before the publishing write) are retried, up to
  MAX_ATTEMPTS.
- State is keyed by target + a hash of what would be posted, so renaming a file or
  re-running `plan` can't repost the same content.
- Posts more than max_late hours overdue are "stale" and skipped unless asked.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import Post, Result
from .publisher import Publisher

MAX_ATTEMPTS = 3
DEFAULT_MAX_LATE_HOURS = 24


class QueueBusy(RuntimeError):
    pass


def content_key(post: Post, target: str) -> str:
    text = post.overrides.get(target, post.text)
    blob = json.dumps([target, text, [(m.kind, m.url, m.path) for m in post.media],
                       post.link, post.title, post.repeat], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


@dataclass
class Item:
    file: str
    target: str
    due: datetime | None
    status: str  # pending | due | failed | done | check | gave_up | stale | invalid
    detail: str = ""
    key: str = ""


class Queue:
    def __init__(self, folder: str | Path, loader, state_file: str | Path | None = None,
                 max_late_hours: float = DEFAULT_MAX_LATE_HOURS):
        self.folder = Path(folder)
        self.loader = loader  # path -> Post
        self.state_path = Path(state_file) if state_file else self.folder / "state.json"
        self.max_late = timedelta(hours=max_late_hours)
        self.state: dict = {}
        self.reload()

    # ---- state ----
    def reload(self) -> None:
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}
        self.state.setdefault("v", 2)

    def save(self) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2, sort_keys=True))
        tmp.replace(self.state_path)

    def entry(self, target: str, key: str) -> dict:
        return self.state.setdefault("targets", {}).setdefault(target, {}).setdefault(key, {})

    def peek(self, target: str, key: str) -> dict:
        return self.state.get("targets", {}).get(target, {}).get(key, {})

    @contextmanager
    def lock(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.folder / ".lock", "w") as fh:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise QueueBusy("another queue run is in progress") from None
            try:
                self.reload()
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    # ---- reading ----
    def posts(self) -> list[tuple[str, Post | Exception]]:
        out = []
        for p in sorted(self.folder.glob("*.toml")):
            try:
                post = self.loader(str(p))
                post = replace(post, targets=list(dict.fromkeys(post.targets)))  # no dup targets
                out.append((p.name, post))
            except (Exception, SystemExit) as e:  # one bad file must not stop the rest
                out.append((p.name, e))
        return out

    def items(self, now: datetime) -> list[Item]:
        out = []
        for name, post in self.posts():
            if not isinstance(post, Post):
                out.append(Item(name, "-", None, "invalid", str(post)[:200]))
                continue
            for t in post.targets:
                k = content_key(post, t)
                s = self.peek(t, k)
                due = post.publish_at
                if s.get("id"):
                    st, d = "done", s["id"]
                elif s.get("posting") or s.get("unsure"):
                    st, d = "check", s.get("error", "run stopped mid-publish")
                elif s.get("attempts", 0) >= MAX_ATTEMPTS:
                    st, d = "gave_up", s.get("error", "")
                elif due is not None and due > now:
                    st, d = "pending", ""
                elif due is not None and now - due > self.max_late:
                    st, d = "stale", f"{(now - due).total_seconds() / 3600:.0f}h late"
                else:
                    st, d = ("failed" if s.get("attempts") else "due"), s.get("error", "")
                out.append(Item(name, t, due, st, d, k))
        return out

    # ---- running ----
    def run(self, pub: Publisher, now: datetime | None = None,
            include_stale: bool = False) -> list[Result]:
        now = now or datetime.now(timezone.utc)
        with self.lock():
            posts = dict(self.posts())
            results = []
            for it in self.items(now):
                if it.status not in ("due", "failed") and not (include_stale and it.status == "stale"):
                    continue
                post = replace(posts[it.file], targets=[it.target], publish_at=None)
                if not pub.dry_run:
                    e = self.entry(it.target, it.key)
                    e.update(posting=datetime.now(timezone.utc).isoformat(), file=it.file)
                    self.save()
                try:
                    [r] = pub.publish(post)
                    final = False
                except ValueError as e:  # failed content checks: won't change on retry
                    r, final = Result(it.target, False, error=str(e)), True
                if not pub.dry_run:
                    self._record(it, r, give_up=final)
                results.append(r)
            return results

    def _record(self, it: Item, r: Result, give_up: bool = False) -> None:
        s = self.entry(it.target, it.key)
        s.pop("posting", None)
        if r.ok:
            s.update(id=r.id, at=datetime.now(timezone.utc).isoformat())
            s.pop("error", None)
        elif r.unsure:
            s.update(unsure=True, error=(r.error or "")[:500])
        else:
            s["attempts"] = MAX_ATTEMPTS if give_up else s.get("attempts", 0) + 1
            s["error"] = (r.error or "")[:500]
        self.save()  # after every target

    def resolve(self, file: str, target: str, posted_id: str | None = None,
                retry: bool = False) -> str:
        """Clear a 'check' item after looking at the account."""
        with self.lock():
            posts = dict(self.posts())
            post = posts.get(file)
            if not isinstance(post, Post) or target not in post.targets:
                raise KeyError(f"{file} / {target} not in queue")
            s = self.entry(target, content_key(post, target))
            if posted_id:
                s.clear()
                s.update(id=posted_id, at=datetime.now(timezone.utc).isoformat(), file=file,
                         resolved="manual")
            elif retry:
                s.clear()
                s.update(file=file)
            else:
                raise ValueError("give --posted ID (it went out) or --retry (it didn't)")
            self.save()
            return "done" if posted_id else "will retry"
