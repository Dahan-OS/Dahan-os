from __future__ import annotations

import tomllib
from pathlib import Path

import httpx

from .base import Adapter
from .google import BusinessProfile, YouTube
from .limits import check
from .meta import FacebookPage, Instagram
from .models import Post, Result

ADAPTERS: dict[str, type[Adapter]] = {
    "facebook": FacebookPage,
    "instagram": Instagram,
    "youtube": YouTube,
    "gbp": BusinessProfile,
}


def load_accounts(path: str | Path) -> dict[str, dict]:
    """accounts.toml: one table per account, e.g. [primefive_fb] platform="facebook" ..."""
    return tomllib.loads(Path(path).read_text())


class Publisher:
    def __init__(self, accounts: dict[str, dict], client: httpx.Client | None = None,
                 dry_run: bool = True, sleep=None):
        self.accounts = accounts
        self.client = client or httpx.Client()
        self.dry_run = dry_run
        self.sleep = sleep

    def validate(self, post: Post) -> list[str]:
        errs = []
        for t in post.targets:
            acct = self.accounts.get(t)
            if acct is None:
                errs.append(f"{t}: not in accounts file")
                continue
            if acct["platform"] not in ADAPTERS:
                errs.append(f"{t}: unknown platform {acct['platform']!r}")
                continue
            errs += [f"{t}: {e}" for e in check(acct["platform"], post, post.overrides.get(t, post.text))]
        return errs

    def publish(self, post: Post) -> list[Result]:
        errs = self.validate(post)
        if errs:
            raise ValueError("post failed checks:\n  " + "\n  ".join(errs))
        out = []
        for t in post.targets:
            acct = self.accounts[t]
            kw = {"sleep": self.sleep} if self.sleep else {}
            a = ADAPTERS[acct["platform"]](t, acct, self.client, dry_run=self.dry_run, **kw)
            out.append(a.publish(post, post.overrides.get(t, post.text)))
        return out
