from __future__ import annotations

import tomllib
from pathlib import Path

import httpx

from .base import Adapter
from .google import BusinessProfile, YouTube
from dataclasses import replace

from .limits import check
from .links import direct_media_url, tag, tag_text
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

    @staticmethod
    def prepare(post: Post, platform: str, text: str) -> tuple[Post, str]:
        """Per-platform copy: direct media URLs, UTM-tagged link (also inside the text)."""
        media = [replace(m, url=direct_media_url(m.url)) for m in post.media]
        link = post.link
        if post.utm and link:
            link = tag(link, platform, post.campaign)
            text = tag_text(text, post.link, link)
        return replace(post, media=media, link=link), text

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
            p, text = self.prepare(post, acct["platform"], post.overrides.get(t, post.text))
            out.append(a.publish(p, text))
        return out
