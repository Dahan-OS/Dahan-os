"""dahan-os: social publishing, queue, auth, inbox and lead intake.

Every command that writes to a platform is a dry run unless --live is given.
Secrets are read from the environment and from .secrets.env (gitignored).
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

import httpx

from . import auth
from .social import Media, Post, Publisher
from .social.publisher import load_accounts
from .social.queue import Queue


def load_post(path: str) -> Post:
    d = tomllib.loads(Path(path).read_text())
    when = d.get("publish_at")
    if isinstance(when, str):
        when = datetime.fromisoformat(when)
    if when is not None and not isinstance(when, datetime):
        raise SystemExit(f"{path}: publish_at needs a date and time, e.g. 2027-01-05T09:00:00-08:00")
    if when is not None and when.tzinfo is None:
        raise SystemExit(f"{path}: publish_at needs a UTC offset, e.g. 2027-01-05T09:00:00-08:00")
    return Post(text=d["text"].strip(), targets=list(dict.fromkeys(d["targets"])),
                media=[Media(**m) for m in d.get("media", [])], link=d.get("link"),
                title=d.get("title"), publish_at=when, overrides=d.get("overrides", {}),
                campaign=d.get("campaign"), utm=d.get("utm", True), repeat=d.get("repeat"))


def need(env: str, prompt: str | None = None) -> str:
    v = os.environ.get(env)
    if v:
        return v
    if prompt and sys.stdin.isatty():
        return getpass.getpass(f"{prompt}: ")
    raise SystemExit(f"set ${env}")


def print_results(results, live: bool, show_plan: bool = True) -> int:
    mode = "LIVE" if live else "DRY RUN"
    if not results:
        print(f"[{mode}] nothing to do")
    for r in results:
        print(f"[{mode}] {r.target}: {'ok ' + str(r.id) if r.ok else 'FAILED ' + str(r.error)}")
        if show_plan:
            for line in r.plan:
                print(f"    {line}")
    return 0 if all(r.ok for r in results) else 1


# ---------- commands ----------

def cmd_post(a) -> int:
    pub = Publisher(load_accounts(a.accounts), dry_run=not a.live)
    try:
        return print_results(pub.publish(load_post(a.post)), a.live)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2


def parse_now(v: str | None) -> datetime:
    if not v:
        return datetime.now(timezone.utc)
    d = datetime.fromisoformat(v)
    if d.tzinfo is None:
        raise SystemExit("--now needs a UTC offset, e.g. 2027-01-05T09:00:00-08:00")
    return d


def cmd_queue(a) -> int:
    from .social.queue import QueueBusy
    now = parse_now(a.now)
    q = Queue(a.dir, load_post, max_late_hours=a.max_late)
    if a.action == "list":
        for it in q.items(now):
            due = it.due.isoformat() if it.due else "now"
            print(f"{it.status:8} {due:25} {it.file:34} {it.target:20} {it.detail}")
        return 0
    if a.action == "resolve":
        if not (a.file and a.target):
            raise SystemExit("queue resolve needs --file and --target, plus --posted ID or --retry")
        print(q.resolve(a.file, a.target, posted_id=a.posted, retry=a.retry))
        return 0
    pub = Publisher(load_accounts(a.accounts), dry_run=not a.live)
    try:
        results = q.run(pub, now, include_stale=a.include_stale)
    except QueueBusy as e:
        print(e)
        return 0
    code = print_results(results, a.live, show_plan=not a.live)
    unsure = [r.target for r in results if r.unsure]
    if unsure:
        print(f"\nCHECK {', '.join(unsure)}: the platform may have published despite the error. "
              "Look at the account, then: dahan-os queue resolve --file F --target T --posted ID | --retry")
    return code


def cmd_auth(a) -> int:
    c = httpx.Client(timeout=30)
    if a.provider == "meta":
        app_id = a.app_id or need("META_APP_ID", "Meta app id")
        secret = need("META_APP_SECRET", "Meta app secret")
        short = need("META_USER_TOKEN", "User token from Graph API Explorer")
        long_user = auth.meta_long_lived(c, app_id, secret, short)
        pages = auth.meta_pages(c, long_user)
        snippet, toks = auth.accounts_snippet(pages)
        auth.save_secrets({"META_APP_ID": app_id, **toks})
        print(f"{len(pages)} Page(s); tokens saved to {auth.SECRETS_FILE} (chmod 600).")
        print("Add to accounts.toml:\n")
        print(snippet)
        return 0
    if a.provider == "meta-check":
        app_id, secret = need("META_APP_ID", "Meta app id"), need("META_APP_SECRET", "Meta app secret")
        names = [k for k in os.environ if k.startswith("META_TOKEN_")]
        for k in sorted(names):
            info = auth.meta_debug(c, os.environ[k], app_id, secret)
            print(f"{k}: valid={info['valid']} type={info['type']} expires={info['expires']}")
            print(f"    scopes: {', '.join(info['scopes'])}")
        if not names:
            print("no META_TOKEN_* found")
        return 0
    if a.provider == "google":
        cid = need("GOOGLE_CLIENT_ID", "Google OAuth client id")
        sec = need("GOOGLE_CLIENT_SECRET", "Google OAuth client secret")
        scopes = [auth.GOOGLE_SCOPES[s] for s in a.scopes.split(",")]
        rt = auth.google_login(c, cid, sec, scopes, port=a.port, open_browser=not a.no_browser)
        env = f"GOOGLE_REFRESH_{auth.slug(a.name).upper()}"
        auth.save_secrets({"GOOGLE_CLIENT_ID": cid, "GOOGLE_CLIENT_SECRET": sec, env: rt})
        print(f"Refresh token saved to {auth.SECRETS_FILE} as {env}.")
        print(f'In accounts.toml use: refresh_token_env = "{env}"')
        return 0
    return 2


def cmd_inbox(a) -> int:
    from .social.inbox import collect, render
    items = collect(load_accounts(a.accounts), httpx.Client(timeout=30), a.targets or None,
                    days=a.days)
    if a.unanswered:
        items = [i for i in items if not i.answered]
    print(json.dumps([i.__dict__ for i in items], indent=2, default=str) if a.json else render(items))
    return 0


def cmd_stats(a) -> int:
    from .social.inbox import post_stats, render_stats
    rows = post_stats(load_accounts(a.accounts), httpx.Client(timeout=30), a.targets or None,
                      limit=a.limit)
    print(json.dumps(rows, indent=2) if a.json else render_stats(rows))
    return 0


def cmd_plan(a) -> int:
    from .social.plan import write
    files = write(a.brief, a.dir, overwrite=a.overwrite)
    for f in files:
        load_post(str(f))  # fail loudly if anything generated is malformed
        print(f"wrote {f}")
    print(f"{len(files)} post file(s). Check with: dahan-os queue list --dir {a.dir}")
    return 0


def cmd_reply(a) -> int:
    from .social.reply import Replier
    accounts = load_accounts(a.accounts)
    if a.account not in accounts:
        raise SystemExit(f"{a.account}: not in {a.accounts}")
    r = Replier(a.account, accounts[a.account], httpx.Client(timeout=30), dry_run=not a.live)
    try:
        rid = r.reply(a.ref, a.text)
    except Exception as e:
        print(f"FAILED: {e}", file=sys.stderr)
        return 1
    print(f"[{'LIVE' if a.live else 'DRY RUN'}] {a.account}: ok {rid}")
    for line in r.plan:
        print(f"    {line}")
    return 0


def cmd_lead(a) -> int:
    from .workflow.leads import run_lead_cli
    return run_lead_cli(a)


def cmd_serve(a) -> int:
    from .workflow.server import serve
    serve(a.host, a.port, live=a.live, config=a.config)
    return 0


def main(argv: list[str] | None = None) -> int:
    auth.load_secrets()
    ap = argparse.ArgumentParser(prog="dahan-os")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("post", help="publish one post to several accounts")
    p.add_argument("post")
    p.add_argument("--accounts", default="accounts.toml")
    p.add_argument("--live", action="store_true", help="actually send (default: dry run)")
    p.set_defaults(fn=cmd_post)

    q = sub.add_parser("queue", help="publish due posts from a folder (safe on cron)")
    q.add_argument("action", choices=["list", "run", "resolve"])
    q.add_argument("--dir", default="content/queue")
    q.add_argument("--accounts", default="accounts.toml")
    q.add_argument("--live", action="store_true")
    q.add_argument("--now", help="pretend it's this time (ISO 8601 with offset)")
    q.add_argument("--max-late", type=float, default=24, help="skip posts more than this many hours overdue")
    q.add_argument("--include-stale", action="store_true")
    q.add_argument("--file")
    q.add_argument("--target")
    q.add_argument("--posted", help="resolve: the platform id it was published under")
    q.add_argument("--retry", action="store_true", help="resolve: it did not go out; try again")
    q.set_defaults(fn=cmd_queue)

    au = sub.add_parser("auth", help="get and check tokens")
    au.add_argument("provider", choices=["meta", "meta-check", "google"])
    au.add_argument("--app-id")
    au.add_argument("--scopes", default="youtube,gbp", help=f"comma list of {','.join(auth.GOOGLE_SCOPES)}")
    au.add_argument("--name", default="primefive", help="label for the Google refresh token")
    au.add_argument("--port", type=int, default=8765)
    au.add_argument("--no-browser", action="store_true")
    au.set_defaults(fn=cmd_auth)

    ib = sub.add_parser("inbox", help="recent comments and reviews across accounts (read-only)")
    ib.add_argument("--accounts", default="accounts.toml")
    ib.add_argument("--targets", nargs="*")
    ib.add_argument("--days", type=int, default=14)
    ib.add_argument("--unanswered", action="store_true")
    ib.add_argument("--json", action="store_true")
    ib.set_defaults(fn=cmd_inbox)

    st = sub.add_parser("stats", help="recent post performance (read-only)")
    st.add_argument("--accounts", default="accounts.toml")
    st.add_argument("--targets", nargs="*")
    st.add_argument("--limit", type=int, default=10)
    st.add_argument("--json", action="store_true")
    st.set_defaults(fn=cmd_stats)

    pl = sub.add_parser("plan", help="turn a project brief into dated queue files")
    pl.add_argument("brief")
    pl.add_argument("--dir", default="content/queue")
    pl.add_argument("--overwrite", action="store_true")
    pl.set_defaults(fn=cmd_plan)

    rp = sub.add_parser("reply", help="answer one comment or review (ref from inbox --json)")
    rp.add_argument("account")
    rp.add_argument("ref")
    rp.add_argument("text")
    rp.add_argument("--accounts", default="accounts.toml")
    rp.add_argument("--live", action="store_true")
    rp.set_defaults(fn=cmd_reply)

    ld = sub.add_parser("lead", help="normalize a lead and file it (dry run by default)")
    ld.add_argument("source", help="JSON file, .eml file, or - for stdin")
    ld.add_argument("--format", choices=["auto", "json", "email"], default="auto")
    ld.add_argument("--config", default="workflow.toml")
    ld.add_argument("--live", action="store_true")
    ld.set_defaults(fn=cmd_lead)

    sv = sub.add_parser("serve", help="webhook receiver for form leads")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8080)
    sv.add_argument("--config", default="workflow.toml")
    sv.add_argument("--live", action="store_true")
    sv.set_defaults(fn=cmd_serve)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
