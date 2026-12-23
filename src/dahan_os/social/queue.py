"""Content queue: post files in a folder, published when due, never twice.

Each post file is TOML (same format as `dahan-os post`). State lives in a JSON file
next to the queue: for every (file, target) it records the platform id on success,
or the error and attempt count on failure. Reruns skip what's done and retry
failures up to MAX_ATTEMPTS, so it's safe to run from cron every few minutes.

Platforms with native scheduling (Facebook, YouTube) are still sent at due time
here, so one clock (this runner) decides when everything goes out.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from .models import Post, Result
from .publisher import Publisher

MAX_ATTEMPTS = 3


@dataclass
class Item:
    file: str
    target: str
    due: datetime | None
    status: str  # pending | due | done | failed | gave_up
    detail: str = ""


class Queue:
    def __init__(self, folder: str | Path, loader, state_file: str | Path | None = None):
        self.folder = Path(folder)
        self.loader = loader  # path -> Post
        self.state_path = Path(state_file) if state_file else self.folder / "state.json"
        self.state: dict = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}

    def save(self) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2, sort_keys=True))
        tmp.replace(self.state_path)

    def posts(self) -> list[tuple[str, Post]]:
        return [(p.name, self.loader(str(p))) for p in sorted(self.folder.glob("*.toml"))]

    def items(self, now: datetime) -> list[Item]:
        out = []
        for name, post in self.posts():
            for t in post.targets:
                s = self.state.get(name, {}).get(t, {})
                if s.get("id"):
                    out.append(Item(name, t, post.publish_at, "done", s["id"]))
                elif s.get("attempts", 0) >= MAX_ATTEMPTS:
                    out.append(Item(name, t, post.publish_at, "gave_up", s.get("error", "")))
                elif post.publish_at is None or post.publish_at <= now:
                    st = "failed" if s.get("attempts") else "due"
                    out.append(Item(name, t, post.publish_at, st, s.get("error", "")))
                else:
                    out.append(Item(name, t, post.publish_at, "pending"))
        return out

    def run(self, pub: Publisher, now: datetime | None = None) -> list[Result]:
        now = now or datetime.now(timezone.utc)
        posts = dict(self.posts())
        results = []
        for it in self.items(now):
            if it.status not in ("due", "failed"):
                continue
            post = replace(posts[it.file], targets=[it.target], publish_at=None)
            try:
                [r] = pub.publish(post)
            except ValueError as e:  # failed content checks: don't retry, it won't change
                r = Result(it.target, False, error=str(e))
                if not pub.dry_run:
                    self._record(it, r, give_up=True)
                results.append(r)
                continue
            if not pub.dry_run:
                self._record(it, r)
            results.append(r)
        return results

    def _record(self, it: Item, r: Result, give_up: bool = False) -> None:
        s = self.state.setdefault(it.file, {}).setdefault(it.target, {})
        if r.ok:
            s.update(id=r.id, at=datetime.now(timezone.utc).isoformat())
            s.pop("error", None)
        else:
            s["attempts"] = MAX_ATTEMPTS if give_up else s.get("attempts", 0) + 1
            s["error"] = (r.error or "")[:500]
        self.save()  # after every target, so a crash mid-run can't cause a repost
