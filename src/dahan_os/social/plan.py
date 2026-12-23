"""Turn one project brief into dated post files for the queue.

Brief (TOML):
    project  = "849 Curson"
    campaign = "849curson"                       # utm_campaign
    link     = "https://www.primefivehomes.com/849curson"
    targets  = ["primefive_fb", "primefive_ig", "primefive_gbp"]
    start    = "2027-01-04"                      # first day
    times    = ["09:30", "18:00"]                # daily slots, local time
    tz       = "America/Los_Angeles"
    days     = ["mon", "tue", "wed", "thu", "fri"]   # optional, default every day
    hashtags = ["primefivehomes", "losangeles"]  # Instagram only
    [[posts]]
    text  = "Framing is up."
    media = ["https://www.dropbox.com/s/…/framing.jpg"]
"""
from __future__ import annotations

import re
import tomllib
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
VIDEO_EXT = (".mp4", ".mov", ".m4v")


def _q(s: str) -> str:
    return '"""' + s.replace('"""', '\\"""') + '"""' if "\n" in s or '"' in s else f'"{s}"'


def slots(start: date, times: list[str], tz: ZoneInfo, days: list[str]):
    d = start
    while True:
        if DAYS[d.weekday()] in days:
            for t in times:
                hh, mm = map(int, t.split(":"))
                yield datetime.combine(d, time(hh, mm), tz)
        d += timedelta(days=1)


def kind_of(url: str) -> str:
    return "video" if url.lower().split("?")[0].endswith(VIDEO_EXT) else "image"


def build(brief: dict) -> list[tuple[str, str]]:
    tz = ZoneInfo(brief.get("tz", "America/Los_Angeles"))
    start = brief["start"] if isinstance(brief["start"], date) else date.fromisoformat(brief["start"])
    gen = slots(start, brief.get("times", ["09:30"]), tz, brief.get("days", DAYS))
    tags = " ".join(f"#{h.lstrip('#')}" for h in brief.get("hashtags", []))
    slug = re.sub(r"[^a-z0-9]+", "-", brief.get("project", "post").lower()).strip("-")
    out = []
    for i, p in enumerate(brief["posts"], 1):
        when = next(gen)
        media = p.get("media", [])
        targets = [t for t in p.get("targets", brief["targets"])
                   if not (t.endswith("_ig") and not media)]  # IG needs media
        lines = [f"# {brief.get('project', '')} {i}/{len(brief['posts'])}",
                 f"targets = {targets!r}".replace("'", '"'),
                 f"text = {_q(p['text'].strip())}",
                 f'publish_at = "{when.isoformat()}"']
        if brief.get("link") or p.get("link"):
            lines.append(f'link = "{p.get("link", brief.get("link"))}"')
        if brief.get("campaign"):
            lines.append(f'campaign = "{brief["campaign"]}"')
        if p.get("title"):
            lines.append(f"title = {_q(p['title'])}")
        ig = [t for t in targets if t.endswith("_ig")]
        for m in media:
            lines += ["", "[[media]]", f'kind = "{kind_of(m)}"', f'url = "{m}"']
        if ig and tags:
            lines += ["", "[overrides]"] + [f"{t} = {_q(p['text'].strip() + chr(10) + chr(10) + tags)}" for t in ig]
        out.append((f"{when:%Y%m%d-%H%M}-{slug}-{i:02d}.toml", "\n".join(lines) + "\n"))
    return out


def write(brief_path: str, out_dir: str, overwrite: bool = False) -> list[Path]:
    brief = tomllib.loads(Path(brief_path).read_text())
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, body in build(brief):
        f = folder / name
        if f.exists() and not overwrite:
            continue
        f.write_text(body)
        written.append(f)
    return written
