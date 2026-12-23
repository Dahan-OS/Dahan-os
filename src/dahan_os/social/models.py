from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

MediaKind = Literal["image", "video"]


@dataclass
class Media:
    kind: MediaKind
    url: str | None = None  # public URL (required by Meta and GBP)
    path: str | None = None  # local file (required by YouTube upload)


@dataclass
class Post:
    text: str
    targets: list[str]  # account names from accounts.toml
    media: list[Media] = field(default_factory=list)
    link: str | None = None
    title: str | None = None  # YouTube title
    publish_at: datetime | None = None  # timezone-aware; None = now
    overrides: dict[str, str] = field(default_factory=dict)  # per-target text
    campaign: str | None = None  # utm_campaign; links get utm_source per platform
    utm: bool = True


@dataclass
class Result:
    target: str
    ok: bool
    id: str | None = None
    error: str | None = None
    plan: list[str] = field(default_factory=list)  # requests made / to be made
