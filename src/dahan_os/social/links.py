"""Link helpers: direct media URLs from share links, and UTM tagging per platform."""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

UTM_SOURCE = {"facebook": "facebook", "instagram": "instagram", "youtube": "youtube", "gbp": "google_business"}


def direct_media_url(url: str | None) -> str | None:
    """Turn Dropbox / Google Drive share links into URLs that return the file itself."""
    if not url:
        return url
    u = urlsplit(url)
    host = u.netloc.lower()
    if host.endswith("dropbox.com") and ("/s/" in u.path or "/scl/" in u.path):
        q = [(k, v) for k, v in parse_qsl(u.query) if k not in ("dl", "raw")] + [("raw", "1")]
        return urlunsplit((u.scheme, u.netloc, u.path, urlencode(q), ""))
    if host in ("drive.google.com", "docs.google.com"):
        m = re.search(r"/d/([\w-]{10,})", u.path) or re.search(r"[?&]id=([\w-]{10,})", "?" + u.query)
        if m:
            return f"https://drive.usercontent.google.com/download?id={m.group(1)}&export=view"
    return url


def tag(url: str | None, platform: str, campaign: str | None = None) -> str | None:
    """Add utm_source/medium/campaign unless the link already has UTM params."""
    if not url or platform not in UTM_SOURCE:
        return url
    u = urlsplit(url)
    q = parse_qsl(u.query, keep_blank_values=True)
    if any(k.startswith("utm_") for k, _ in q):
        return url
    q += [("utm_source", UTM_SOURCE[platform]), ("utm_medium", "organic_social")]
    if campaign:
        q.append(("utm_campaign", campaign))
    return urlunsplit((u.scheme, u.netloc, u.path, urlencode(q), u.fragment))


def tag_text(text: str, link: str | None, tagged: str | None) -> str:
    """Swap the plain link for the tagged one where it appears whole in the caption
    (not where it is the start of a longer URL)."""
    if not (link and tagged) or link == tagged:
        return text
    pat = re.escape(link.rstrip("/")) + r"/?(?=$|[\s)\]>,!;\"']|[.?](?:\s|$))"
    return re.sub(pat, lambda m: tagged, text)
