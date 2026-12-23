"""Facebook Pages and Instagram (Graph API, Facebook Login flow).

See integrations/social/meta.md for the endpoint map.
"""
from __future__ import annotations

import os

from .base import Adapter, ApiError
from .models import Post

GRAPH_VERSION = os.environ.get("META_GRAPH_VERSION", "v23.0")


def graph(host: str = "graph.facebook.com") -> str:
    return f"https://{host}/{GRAPH_VERSION}"


class FacebookPage(Adapter):
    platform = "facebook"

    def _publish(self, post: Post, text: str) -> str:
        page, token = self.account["page_id"], self.token()
        sched = {}
        if post.publish_at:
            sched = {"published": "false",
                     "scheduled_publish_time": str(int(post.publish_at.timestamp()))}
        images = [m for m in post.media if m.kind == "image"]
        videos = [m for m in post.media if m.kind == "video"]
        if videos:
            r = self.call("POST", f"{graph('graph-video.facebook.com')}/{page}/videos",
                          data={"file_url": videos[0].url, "description": text,
                                "access_token": token, **sched}, commit=True)
            return self.body(r)["id"]
        if len(images) == 1:
            r = self.call("POST", f"{graph()}/{page}/photos",
                          data={"url": images[0].url, "message": text,
                                "access_token": token, **sched}, commit=True)
            b = self.body(r)
            return b.get("post_id", b["id"])
        data = {"message": text, "access_token": token, **sched}
        if post.link:
            data["link"] = post.link
        # multi-photo: upload each unpublished, then attach to one feed post
        for i, m in enumerate(images):
            extra = {"temporary": "true"} if sched else {}  # required for scheduled multi-photo
            r = self.call("POST", f"{graph()}/{page}/photos",
                          data={"url": m.url, "published": "false", "access_token": token, **extra})
            data[f"attached_media[{i}]"] = '{"media_fbid":"%s"}' % self.body(r)["id"]
        r = self.call("POST", f"{graph()}/{page}/feed", data=data, commit=True)
        return self.body(r)["id"]


class Instagram(Adapter):
    """Two-step publish: create container(s), wait until FINISHED, then media_publish.

    Instagram's API has no native scheduling; publish_at is handled by the caller.
    """
    platform = "instagram"
    poll_every = 5
    poll_max = 60

    def _container(self, ig: str, token: str, params: dict) -> str:
        r = self.call("POST", f"{graph()}/{ig}/media", data={**params, "access_token": token})
        return self.body(r)["id"]

    def _wait(self, cid: str, token: str) -> None:
        for _ in range(self.poll_max):
            r = self.call("GET", f"{graph()}/{cid}",
                          params={"fields": "status_code,status", "access_token": token},
                          fake={"status_code": "FINISHED"})
            b = self.body(r)
            if b["status_code"] == "FINISHED":
                return
            if b["status_code"] in ("ERROR", "EXPIRED"):
                raise ApiError(f"instagram container {cid}: {b}")
            self.sleep(self.poll_every)
        raise ApiError(f"instagram container {cid} not ready after polling")

    def _publish(self, post: Post, text: str) -> str:
        if post.publish_at:
            raise ApiError("instagram: API publishes immediately; run this at publish time")
        ig, token = self.account["ig_user_id"], self.token()

        def item(m, carousel=False):
            p = {"video_url": m.url, "media_type": "REELS"} if m.kind == "video" else {"image_url": m.url}
            if carousel:
                p["is_carousel_item"] = "true"
                if m.kind == "video":
                    p["media_type"] = "VIDEO"
            return p

        if len(post.media) == 1:
            cid = self._container(ig, token, {**item(post.media[0]), "caption": text})
        else:
            kids = [self._container(ig, token, item(m, carousel=True)) for m in post.media]
            for k in kids:
                self._wait(k, token)
            cid = self._container(ig, token, {"media_type": "CAROUSEL",
                                              "children": ",".join(kids), "caption": text})
        self._wait(cid, token)
        r = self.call("POST", f"{graph()}/{ig}/media_publish",
                      data={"creation_id": cid, "access_token": token}, commit=True)
        return self.body(r)["id"]
