"""Per-platform content rules checked before anything is sent."""
from __future__ import annotations

import re

from .models import Post

LIMITS = {
    "facebook": {"text": 63206},
    "instagram": {"text": 2200, "hashtags": 30, "carousel": 10},
    "youtube": {"text": 5000, "title": 100},
    "gbp": {"text": 1500},
}


def check(platform: str, post: Post, text: str) -> list[str]:
    rules = LIMITS[platform]
    errs: list[str] = []
    if len(text) > rules["text"]:
        errs.append(f"{platform}: text is {len(text)} chars, max {rules['text']}")
    if platform == "instagram":
        tags = len(re.findall(r"#\w+", text))
        if tags > rules["hashtags"]:
            errs.append(f"instagram: {tags} hashtags, max {rules['hashtags']}")
        if not post.media:
            errs.append("instagram: needs at least one image or video")
        if len(post.media) > rules["carousel"]:
            errs.append(f"instagram: {len(post.media)} items, carousel max {rules['carousel']}")
        if any(m.url is None for m in post.media):
            errs.append("instagram: media must have a public url")
    if platform == "youtube":
        vids = [m for m in post.media if m.kind == "video"]
        if len(vids) != 1 or vids[0].path is None:
            errs.append("youtube: needs exactly one video with a local path")
        if not post.title:
            errs.append("youtube: needs a title")
        elif len(post.title) > rules["title"]:
            errs.append(f"youtube: title is {len(post.title)} chars, max {rules['title']}")
    if platform == "gbp":
        if any(m.kind == "video" for m in post.media):
            errs.append("gbp: local posts take photos only")
        if any(m.url is None for m in post.media):
            errs.append("gbp: media must have a public url")
    if platform == "facebook" and any(m.url is None for m in post.media):
        errs.append("facebook: media must have a public url")
    return errs
