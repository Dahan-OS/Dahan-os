from __future__ import annotations

import os
import time
from typing import Any

import httpx

from .models import Post, Result

SECRET_KEYS = {"access_token", "key"}


class ApiError(RuntimeError):
    pass


class Adapter:
    platform: str = ""

    def __init__(self, name: str, account: dict[str, Any], client: httpx.Client,
                 dry_run: bool = True, sleep=time.sleep):
        self.name = name
        self.account = account
        self.client = client
        self.dry_run = dry_run
        self.sleep = sleep
        self.plan: list[str] = []
        self._fake = 0

    def call(self, method: str, url: str, *, params: dict | None = None,
             json: Any = None, data: dict | None = None, headers: dict | None = None,
             content: bytes | None = None, fake: dict | None = None) -> httpx.Response | dict:
        shown = {k: ("***" if k in SECRET_KEYS else v) for k, v in (params or data or {}).items()}
        self.plan.append(f"{method} {url} {shown or ''}{' json' if json is not None else ''}".rstrip())
        if self.dry_run:
            self._fake += 1
            return fake if fake is not None else {"id": f"<{self.platform}-{self._fake}>"}
        r = self.client.request(method, url, params=params, json=json, data=data,
                                headers=headers, content=content, timeout=120)
        if r.status_code >= 400:
            raise ApiError(f"{method} {url} -> {r.status_code}: {r.text[:500]}")
        return r

    _google_cache: dict[str, tuple[str, float]] = {}

    def token(self) -> str:
        if "refresh_token_env" in self.account:
            return self._google_token()
        env = self.account["token_env"]
        val = os.environ.get(env)
        if val:
            return val
        if self.dry_run:
            return "<dry-run>"
        raise ApiError(f"{self.name}: set ${env} (token_env in accounts.toml)")

    def _google_token(self) -> str:
        """Mint an access token from a stored refresh token (cached until near expiry)."""
        env = self.account["refresh_token_env"]
        rt = os.environ.get(env)
        cid, sec = os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")
        if not (rt and cid and sec):
            if self.dry_run:
                return "<dry-run>"
            raise ApiError(f"{self.name}: set ${env}, $GOOGLE_CLIENT_ID and $GOOGLE_CLIENT_SECRET")
        hit = self._google_cache.get(env)
        if hit and hit[1] > time.time():
            return hit[0]
        from ..auth import google_refresh  # local import: auth imports social
        tok = google_refresh(self.client, cid, sec, rt)
        self._google_cache[env] = tok
        return tok[0]

    def bearer(self) -> dict:
        return {"Authorization": f"Bearer {self.token()}"}

    @staticmethod
    def body(r: httpx.Response | dict) -> dict:
        return r if isinstance(r, dict) else r.json()

    def publish(self, post: Post, text: str) -> Result:
        try:
            pid = self._publish(post, text)
            return Result(self.name, True, id=pid, plan=self.plan)
        except Exception as e:  # report per target, keep going with the others
            return Result(self.name, False, error=str(e), plan=self.plan)

    def _publish(self, post: Post, text: str) -> str:
        raise NotImplementedError
