"""Read-only: recent comments/reviews across accounts, and recent post stats.

Uses stable object fields (counts, comments, replies) rather than the Insights
metrics Meta keeps renaming. Nothing here writes to any platform.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx

from .base import Adapter, ApiError
from .meta import graph

GBP = "https://mybusiness.googleapis.com/v4"


@dataclass
class Item:
    account: str
    platform: str
    kind: str  # comment | review
    author: str
    text: str
    at: str
    answered: bool
    link: str = ""
    rating: int | None = None
    ref: str = ""  # platform id, needed to reply later


def _get(client: httpx.Client, url: str, params: dict, headers: dict | None = None) -> dict:
    r = client.get(url, params=params, headers=headers)
    if r.status_code >= 400:
        raise ApiError(f"GET {url} -> {r.status_code}: {r.text[:300]}")
    return r.json()


def _token(name: str, acct: dict, client: httpx.Client) -> str:
    a = Adapter(name, acct, client, dry_run=False)
    return a.token()


def _since(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00").replace("+0000", "+00:00"))


def fb_comments(name, acct, client, days) -> list[Item]:
    tok = _token(name, acct, client)
    b = _get(client, f"{graph()}/{acct['page_id']}/posts", {
        "fields": "id,permalink_url,created_time,comments.limit(50){id,from,message,created_time,comments.limit(25){from}}",
        "since": str(int(_since(days).timestamp())), "limit": "25", "access_token": tok})
    out = []
    for p in b.get("data", []):
        for c in p.get("comments", {}).get("data", []):
            frm = c.get("from") or {}
            if frm.get("id") == acct["page_id"]:
                continue  # our own comment
            ours = any((r.get("from") or {}).get("id") == acct["page_id"]
                       for r in c.get("comments", {}).get("data", []))
            out.append(Item(name, "facebook", "comment", frm.get("name", "?"), c.get("message", ""),
                            c["created_time"], answered=ours, link=p.get("permalink_url", ""), ref=c["id"]))
    return out


def ig_comments(name, acct, client, days) -> list[Item]:
    tok = _token(name, acct, client)
    b = _get(client, f"{graph()}/{acct['ig_user_id']}/media", {
        "fields": "id,permalink,timestamp,comments.limit(50){id,username,text,timestamp,replies{username}}",
        "limit": "25", "access_token": tok})
    since, out = _since(days), []
    me = acct.get("username") or _ig_username(acct, tok, client)
    for m in b.get("data", []):
        for c in m.get("comments", {}).get("data", []):
            if _ts(c["timestamp"]) < since or c.get("username") == me:
                continue
            replies = c.get("replies", {}).get("data", [])
            answered = any(r.get("username") == me for r in replies)
            out.append(Item(name, "instagram", "comment", c.get("username", "?"), c.get("text", ""),
                            c["timestamp"], answered=answered, link=m.get("permalink", ""), ref=c["id"]))
    return out


def _ig_username(acct: dict, tok: str, client: httpx.Client) -> str:
    b = _get(client, f"{graph()}/{acct['ig_user_id']}", {"fields": "username", "access_token": tok})
    acct["username"] = b.get("username", "")
    return acct["username"]


STARS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}


def gbp_reviews(name, acct, client, days) -> list[Item]:
    tok = _token(name, acct, client)
    b = _get(client, f"{GBP}/accounts/{acct['account_id']}/locations/{acct['location_id']}/reviews",
             {"pageSize": "50", "orderBy": "updateTime desc"}, {"Authorization": f"Bearer {tok}"})
    since, out = _since(days), []
    for r in b.get("reviews", []):
        if _ts(r["createTime"]) < since:
            continue
        out.append(Item(name, "gbp", "review", r.get("reviewer", {}).get("displayName", "?"),
                        r.get("comment", ""), r["createTime"], answered="reviewReply" in r,
                        rating=STARS.get(r.get("starRating", "")), ref=r.get("name", "")))
    return out


READERS = {"facebook": fb_comments, "instagram": ig_comments, "gbp": gbp_reviews}


def collect(accounts: dict, client: httpx.Client, targets: list[str] | None = None,
            days: int = 14) -> list[Item]:
    items: list[Item] = []
    for name, acct in accounts.items():
        if targets and name not in targets:
            continue
        fn = READERS.get(acct["platform"])
        if not fn:
            continue
        try:
            items += fn(name, acct, client, days)
        except Exception as e:  # one broken account shouldn't hide the rest
            items.append(Item(name, acct["platform"], "error", "-", str(e)[:300],
                              datetime.now(timezone.utc).isoformat(), answered=True))
    return sorted(items, key=lambda i: i.at, reverse=True)


def render(items: list[Item]) -> str:
    if not items:
        return "Nothing in this window."
    lines = []
    for i in items:
        flag = "  " if i.answered else "! "
        stars = f" {'★' * i.rating}" if i.rating else ""
        text = " ".join(i.text.split())[:160]
        lines.append(f"{flag}{i.at[:16]}  {i.account:22} {i.kind:7} {i.author}{stars}: {text}")
        if i.link:
            lines.append(f"    {i.link}")
    n = sum(not i.answered for i in items)
    lines.append(f"\n{n} unanswered (marked !) of {len(items)}")
    return "\n".join(lines)


# ---------- stats ----------

def post_stats(accounts: dict, client: httpx.Client, targets: list[str] | None = None,
               limit: int = 10) -> list[dict]:
    rows = []
    for name, acct in accounts.items():
        if targets and name not in targets:
            continue
        try:
            if acct["platform"] == "facebook":
                tok = _token(name, acct, client)
                b = _get(client, f"{graph()}/{acct['page_id']}/posts", {
                    "fields": "id,message,created_time,permalink_url,shares,"
                              "reactions.summary(total_count).limit(0),comments.summary(total_count).limit(0)",
                    "limit": str(limit), "access_token": tok})
                for p in b.get("data", []):
                    rows.append({"account": name, "at": p["created_time"], "text": (p.get("message") or "")[:80],
                                 "likes": p.get("reactions", {}).get("summary", {}).get("total_count", 0),
                                 "comments": p.get("comments", {}).get("summary", {}).get("total_count", 0),
                                 "shares": p.get("shares", {}).get("count", 0),
                                 "link": p.get("permalink_url", "")})
            elif acct["platform"] == "instagram":
                tok = _token(name, acct, client)
                b = _get(client, f"{graph()}/{acct['ig_user_id']}/media", {
                    "fields": "id,caption,timestamp,permalink,media_type,like_count,comments_count",
                    "limit": str(limit), "access_token": tok})
                for m in b.get("data", []):
                    rows.append({"account": name, "at": m["timestamp"], "text": (m.get("caption") or "")[:80],
                                 "type": m.get("media_type"), "likes": m.get("like_count", 0),
                                 "comments": m.get("comments_count", 0), "link": m.get("permalink", "")})
        except Exception as e:
            rows.append({"account": name, "error": str(e)[:300]})
    return rows


def render_stats(rows: list[dict]) -> str:
    out = [f"{'account':22} {'date':10} {'likes':>6} {'cmts':>5} {'shares':>6}  text"]
    for r in rows:
        if "error" in r:
            out.append(f"{r['account']:22} ERROR {r['error']}")
            continue
        out.append(f"{r['account']:22} {r['at'][:10]} {r['likes']:>6} {r['comments']:>5} "
                   f"{r.get('shares', '-'):>6}  {' '.join(r['text'].split())}")
    return "\n".join(out)
