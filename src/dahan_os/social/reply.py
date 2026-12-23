"""Reply to one comment or review by its ref (from `dahan-os inbox --json`). Dry run unless live."""
from __future__ import annotations

from .base import Adapter
from .meta import graph

LIMITS = {"facebook": 8000, "instagram": 2200, "gbp": 4096}


class Replier(Adapter):
    def reply(self, ref: str, text: str):
        p = self.account["platform"]
        self.platform = p
        if p not in LIMITS:
            raise ValueError(f"{self.name}: replies not supported for {p}")
        if not text.strip() or len(text) > LIMITS[p]:
            raise ValueError(f"{p}: reply must be 1-{LIMITS[p]} chars")
        if p == "facebook":
            r = self.call("POST", f"{graph()}/{ref}/comments", data={"message": text, "access_token": self.token()}, commit=True)
            return self.body(r)["id"]
        if p == "instagram":
            r = self.call("POST", f"{graph()}/{ref}/replies", data={"message": text, "access_token": self.token()}, commit=True)
            return self.body(r)["id"]
        if not ref.startswith("accounts/") or "/reviews/" not in ref:
            raise ValueError("gbp: ref must be the review name, accounts/…/locations/…/reviews/…")
        self.call("PUT", f"https://mybusiness.googleapis.com/v4/{ref}/reply", json={"comment": text},
                  headers=self.bearer(), fake={}, commit=True)
        return ref + "/reply"
