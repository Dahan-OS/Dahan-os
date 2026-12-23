"""dahan-os post <post.toml> [--accounts accounts.toml] [--live]

Dry run by default: prints every request it would make, sends nothing.
"""
from __future__ import annotations

import argparse
import sys
import tomllib
from datetime import datetime
from pathlib import Path

from .social import Media, Post, Publisher
from .social.publisher import load_accounts


def load_post(path: str) -> Post:
    d = tomllib.loads(Path(path).read_text())
    when = d.get("publish_at")
    if isinstance(when, str):
        when = datetime.fromisoformat(when)
    if when is not None and when.tzinfo is None:
        sys.exit("publish_at needs a UTC offset, e.g. 2027-01-05T09:00:00-08:00")
    return Post(text=d["text"].strip(), targets=d["targets"],
                media=[Media(**m) for m in d.get("media", [])], link=d.get("link"),
                title=d.get("title"), publish_at=when, overrides=d.get("overrides", {}))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dahan-os")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("post", help="publish one post to several accounts")
    p.add_argument("post")
    p.add_argument("--accounts", default="accounts.toml")
    p.add_argument("--live", action="store_true", help="actually send (default: dry run)")
    args = ap.parse_args(argv)

    post = load_post(args.post)
    pub = Publisher(load_accounts(args.accounts), dry_run=not args.live)
    try:
        results = pub.publish(post)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    mode = "LIVE" if args.live else "DRY RUN"
    for r in results:
        print(f"[{mode}] {r.target}: {'ok ' + str(r.id) if r.ok else 'FAILED ' + str(r.error)}")
        for line in r.plan:
            print(f"    {line}")
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
