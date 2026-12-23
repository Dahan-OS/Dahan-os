"""Turn a HAR export of your own browser session into an endpoint map.

    python tools/har_map.py session.har [--host graph.facebook.com] [--json]

Groups requests by method + path template (numeric IDs, UUIDs and long tokens become
{id}), and lists query keys, body keys, and status codes. Header values, cookies,
query/body values are dropped, so the output is safe to commit. Keep the .har itself
out of git (it holds your session cookies).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from urllib.parse import parse_qsl, urlsplit

ID_PATTERNS = [
    re.compile(r"^\d{3,}(_\d+)?$"),                                  # 1234, 123_456
    re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I),
    re.compile(r"^[0-9a-f]{16,}$", re.I),                            # hex ids
    re.compile(r"^[A-Za-z0-9_-]{20,}$"),                             # opaque tokens
]
SKIP_EXT = (".js", ".css", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".woff", ".woff2", ".ico", ".mp4", ".webp")


def template(path: str) -> str:
    return "/".join("{id}" if any(p.match(s) for p in ID_PATTERNS) else s for s in path.split("/"))


def body_keys(post: dict | None) -> set[str]:
    if not post:
        return set()
    if post.get("params"):
        return {p["name"] for p in post["params"]}
    text = post.get("text") or ""
    mime = post.get("mimeType", "")
    if "json" in mime:
        try:
            d = json.loads(text)
        except ValueError:
            return {"<unparsed json>"}
        if isinstance(d, dict):
            return set(d)
        return {"<json list>"}
    if "x-www-form-urlencoded" in mime:
        return {k for k, _ in parse_qsl(text, keep_blank_values=True)}
    return {f"<{mime or 'raw'}>"} if text else set()


def build(har: dict, host_filter: str | None = None) -> list[dict]:
    eps: dict[tuple, dict] = defaultdict(lambda: {"count": 0, "query": set(), "body": set(),
                                                   "status": set(), "auth": set()})
    for e in har["log"]["entries"]:
        req = e["request"]
        u = urlsplit(req["url"])
        if host_filter and host_filter not in u.netloc:
            continue
        if u.path.lower().endswith(SKIP_EXT):
            continue
        ep = eps[(req["method"], u.netloc, template(u.path))]
        ep["count"] += 1
        ep["query"] |= {k for k, _ in parse_qsl(u.query, keep_blank_values=True)}
        ep["body"] |= body_keys(req.get("postData"))
        ep["status"].add(e["response"]["status"])
        names = {h["name"].lower() for h in req.get("headers", [])}
        if "authorization" in names:
            ep["auth"].add("Authorization header")
        if "cookie" in names:
            ep["auth"].add("cookie")
        if "access_token" in ep["query"] or "access_token" in ep["body"]:
            ep["auth"].add("access_token param")
    return [{"method": m, "host": h, "path": p, **{k: sorted(v) if isinstance(v, set) else v
                                                    for k, v in d.items()}}
            for (m, h, p), d in sorted(eps.items(), key=lambda kv: (kv[0][1], kv[0][2], kv[0][0]))]


def markdown(eps: list[dict]) -> str:
    out = ["| Method | Host | Path | Hits | Query keys | Body keys | Status | Auth |",
           "|---|---|---|---|---|---|---|---|"]
    for e in eps:
        out.append(f"| {e['method']} | {e['host']} | `{e['path']}` | {e['count']} | "
                   f"{', '.join(e['query'])} | {', '.join(e['body'])} | "
                   f"{', '.join(map(str, e['status']))} | {', '.join(e['auth'])} |")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("har")
    ap.add_argument("--host")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    with open(a.har, encoding="utf-8") as f:
        eps = build(json.load(f), a.host)
    print(json.dumps(eps, indent=2) if a.json else markdown(eps))
    return 0


if __name__ == "__main__":
    sys.exit(main())
