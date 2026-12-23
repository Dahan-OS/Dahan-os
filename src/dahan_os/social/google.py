"""YouTube Data API v3 and Google Business Profile local posts.

Both take an OAuth access token (Bearer). See integrations/social/youtube.md and gbp.md.
"""
from __future__ import annotations

from pathlib import Path

from .base import Adapter, ApiError
from .models import Post




class YouTube(Adapter):
    platform = "youtube"
    UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"

    def _publish(self, post: Post, text: str) -> str:
        video = next(m for m in post.media if m.kind == "video")
        path = Path(video.path)
        size = path.stat().st_size if path.exists() else 0
        status = {"privacyStatus": self.account.get("privacy", "public"),
                  "selfDeclaredMadeForKids": False}
        if post.publish_at:  # YouTube requires private + publishAt for scheduling
            status = {**status, "privacyStatus": "private",
                      "publishAt": post.publish_at.isoformat()}
        meta = {"snippet": {"title": post.title, "description": text,
                            "categoryId": self.account.get("category_id", "26")},
                "status": status}
        h = {**self.bearer(),
             "X-Upload-Content-Type": "video/*", "X-Upload-Content-Length": str(size)}
        r = self.call("POST", self.UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"},
                      json=meta, headers=h, fake={"location": "<upload-session-url>"})
        session = r["location"] if isinstance(r, dict) else r.headers.get("location")
        if not session:
            raise ApiError("youtube: no resumable session url returned")
        if self.dry_run:
            self.plan.append(f"PUT <upload-session-url> ({size} bytes from {path.name})")
            return "<youtube-video-id>"
        self.committing = True
        r = self.client.put(session, content=path.read_bytes(),
                            headers={**self.bearer(), "Content-Type": "video/*"}, timeout=None)
        if r.status_code >= 400:
            raise ApiError(f"youtube upload -> {r.status_code}: {r.text[:500]}", r.status_code)
        return r.json()["id"]


class BusinessProfile(Adapter):
    platform = "gbp"
    BASE = "https://mybusiness.googleapis.com/v4"

    def _publish(self, post: Post, text: str) -> str:
        if post.publish_at:
            raise ApiError("gbp: local posts publish immediately; run this at publish time")
        a, loc = self.account["account_id"], self.account["location_id"]
        body: dict = {"languageCode": "en-US", "summary": text, "topicType": "STANDARD"}
        if post.media:
            body["media"] = [{"mediaFormat": "PHOTO", "sourceUrl": m.url} for m in post.media]
        if post.link:
            body["callToAction"] = {"actionType": self.account.get("cta", "LEARN_MORE"), "url": post.link}
        r = self.call("POST", f"{self.BASE}/accounts/{a}/locations/{loc}/localPosts", json=body,
                      headers=self.bearer(),
                      fake={"name": f"accounts/{a}/locations/{loc}/localPosts/<id>"}, commit=True)
        return self.body(r)["name"]
