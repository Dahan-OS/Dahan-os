"""Lead intake: parse -> normalize -> classify/score -> file (Notion) -> draft follow-up (Gmail).

Sources: a JSON object (website form via Zapier/Squarespace webhook, any key names) or a
form-notification email (.eml). Every lead is appended to a local JSONL log. Nothing is
ever sent to the lead: the follow-up is saved as a Gmail draft for a person to review.
"""
from __future__ import annotations

import base64
import email
import email.policy
import hashlib
import json
import os
import re
import sys
import tomllib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

import httpx

# ---------- model ----------


@dataclass
class Lead:
    name: str = ""
    email: str = ""
    phone: str = ""
    message: str = ""
    location: str = ""
    source: str = "web"
    budget: int | None = None  # dollars, upper figure if a range was given
    timeline: str = ""
    project_type: str = "unknown"
    score: int = 0
    spam: bool = False
    reasons: list[str] = field(default_factory=list)
    received_at: str = ""
    key: str = ""  # dedupe key

    @property
    def first_name(self) -> str:
        return self.name.split()[0].title() if self.name.strip() else "there"


# ---------- parsing ----------

FIELD_HINTS = [  # (lead attr, substrings of a normalized form key) - first match wins
    ("email", ["email", "e_mail"]),
    ("phone", ["phone", "mobile", "cell", "tel"]),
    ("first", ["first_name", "firstname", "fname"]),
    ("last", ["last_name", "lastname", "lname", "surname"]),
    ("name", ["name", "full_name"]),
    ("budget", ["budget", "price_range", "investment"]),
    ("timeline", ["timeline", "timeframe", "start", "when"]),
    ("location", ["address", "city", "zip", "location", "property", "neighborhood"]),
    ("message", ["message", "project", "details", "description", "comments", "notes", "inquiry", "tell_us"]),
]


def _norm_key(k: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", k.lower()).strip("_")


def _flatten(d: dict, prefix: str = "") -> dict[str, str]:
    out = {}
    for k, v in d.items():
        k2 = f"{prefix}_{k}" if prefix else str(k)
        if isinstance(v, dict):
            out.update(_flatten(v, k2))
        elif isinstance(v, list):
            out[k2] = ", ".join(str(x) for x in v)
        elif v is not None:
            out[k2] = str(v)
    return out


def from_fields(fields: dict, source: str = "web") -> Lead:
    flat = _flatten(fields)
    got: dict[str, list[str]] = {}
    for k, v in flat.items():
        nk = _norm_key(k)
        toks = nk.split("_")
        for attr, hints in FIELD_HINTS:
            # short hints must be whole words ("tel" is not "tell_us"); long ones may be substrings
            if any(h in toks or (len(h) >= 5 and h in nk) for h in hints):
                if v.strip():
                    got.setdefault(attr, []).append(v.strip())
                break
    name = " ".join(got.get("first", []) + got.get("last", [])) or " ".join(dict.fromkeys(got.get("name", [])))
    lead = Lead(name=name, email=(got.get("email") or [""])[0], phone=(got.get("phone") or [""])[0],
                message="\n".join(got.get("message", [])), location=", ".join(got.get("location", [])),
                timeline=" ".join(got.get("timeline", [])), source=source)
    if got.get("budget"):
        lead.budget = parse_budget(" ".join(got["budget"]))
    return lead


LABEL_LINE = re.compile(r"^\s*([A-Za-z][A-Za-z /()?'-]{1,40})\s*[:\-]\s+(.+?)\s*$")


def from_email(raw: bytes) -> Lead:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    body_part = msg.get_body(preferencelist=("plain", "html"))
    body = body_part.get_content() if body_part else ""
    if body_part and body_part.get_content_type() == "text/html":
        body = re.sub(r"<br\s*/?>|</p>|</tr>|</div>", "\n", body, flags=re.I)
        body = re.sub(r"<[^>]+>", " ", body)
    fields, rest = {}, []
    for line in body.splitlines():
        m = LABEL_LINE.match(line)
        if m and len(fields) < 30:
            fields[m.group(1)] = m.group(2)
        elif line.strip():
            rest.append(line.strip())
    lead = from_fields(fields, source="email")
    if not lead.message:
        lead.message = "\n".join(rest)[:4000]
    # a form notification's From is the website; prefer Reply-To, then a body email
    reply_to = email.utils.parseaddr(msg.get("Reply-To", ""))
    sender = email.utils.parseaddr(msg.get("From", ""))
    if not lead.email:
        lead.email = reply_to[1] or sender[1]
    if not lead.name:
        lead.name = reply_to[0] or sender[0]
    if msg.get("Date"):
        try:
            lead.received_at = email.utils.parsedate_to_datetime(msg["Date"]).isoformat()
        except (TypeError, ValueError):
            pass
    return lead


# ---------- normalize / classify / score ----------

def norm_phone(p: str) -> str:
    d = re.sub(r"\D", "", p)
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return f"+1{d}" if len(d) == 10 else (f"+{d}" if len(d) > 10 else "")


def parse_budget(text: str, strict: bool = False) -> int | None:
    """Dollar amount in text; the larger end of a range. strict: needs $ or k/m (free text)."""
    vals = []
    for dollar, num, unit in re.findall(r"(\$)?\s*(\d+(?:[.,]\d+)*)\s*(k|m|mm|million|thousand)?\b", text.lower()):
        if strict and not (dollar or unit):
            continue
        n = float(num.replace(",", "")) if num.count(",") or "." not in num else float(num)
        if unit in ("k", "thousand"):
            n *= 1_000
        elif unit in ("m", "mm", "million"):
            n *= 1_000_000
        if n >= 1_000:
            vals.append(int(n))
    return max(vals) if vals else None


TYPES = [  # most specific first
    ("adu", r"\badu\b|accessory dwelling|granny|backyard (unit|home|cottage)|garage conversion|jadu"),
    ("new_build", r"new (home|house|build|construction)|custom (home|build)|ground[- ]up|build (a|our|my) (home|house)|spec home|tear ?down"),
    ("addition", r"\baddition\b|second stor(y|ey)|add(ing)? a (room|floor|stor)"),
    ("commercial", r"commercial|tenant improvement|\bti\b|retail|office build|restaurant|warehouse"),
    ("remodel", r"remodel|renovat|kitchen|bathroom|\bbath\b|flooring|interior|whole[- ]house|gut"),
    ("design_permits", r"permit|plans|architect|drawings|plan check|entitlement"),
    ("repair", r"repair|roof|leak|foundation|water damage|termite|stucco|paint"),
]
SOON = r"asap|as soon as|immediately|right away|this month|next month|within (a|1|one|2|two|3|three) (week|month)|urgent"
SPAM = r"\bseo\b|backlink|crypto|bitcoin|guest post|web design services|increase your (traffic|ranking)|loan offer|casino|viagra"
SERVICE_AREA = r"los angeles|\bla\b|beverly hills|west hollywood|weho|santa monica|culver|brentwood|bel air|hancock park|fairfax|silver lake|los feliz|encino|sherman oaks|studio city|valley|pasadena|burbank|glendale|malibu|venice|marina del rey|90\d{3}|91\d{3}"


def classify(lead: Lead) -> Lead:
    lead.email = lead.email.strip().lower()
    lead.phone = norm_phone(lead.phone) if lead.phone else ""
    lead.name = " ".join(lead.name.split()).title() if lead.name.isupper() or lead.name.islower() else " ".join(lead.name.split())
    text = f"{lead.message} {lead.timeline} {lead.location}".lower()
    for t, pat in TYPES:
        if re.search(pat, text):
            lead.project_type = t
            break
    if lead.budget is None:
        lead.budget = parse_budget(lead.message, strict=True)
    lead.received_at = lead.received_at or datetime.now(timezone.utc).isoformat()
    lead.key = lead.email or lead.phone or hashlib.sha1(lead.message.encode()).hexdigest()[:12]

    r, s = [], 0
    links = len(re.findall(r"https?://", lead.message))
    if re.search(SPAM, text) or links > 2 or not (lead.email or lead.phone):
        lead.spam = True
        r.append("spam signals" if (lead.email or lead.phone) else "no way to contact")
    if lead.phone:
        s += 20; r.append("phone given")
    if lead.email:
        s += 10
    if lead.budget and lead.budget >= 500_000:
        s += 30; r.append(f"budget ${lead.budget:,}")
    elif lead.budget and lead.budget >= 100_000:
        s += 20; r.append(f"budget ${lead.budget:,}")
    if lead.project_type in ("new_build", "adu", "addition", "commercial"):
        s += 20; r.append(lead.project_type.replace("_", " "))
    elif lead.project_type in ("remodel", "design_permits"):
        s += 10
    if re.search(SOON, text):
        s += 15; r.append("wants to start soon")
    if re.search(SERVICE_AREA, text):
        s += 10; r.append("in service area")
    if len(lead.message) > 120:
        s += 5
    lead.score = 0 if lead.spam else min(s, 100)
    lead.reasons = r
    return lead


# ---------- follow-up draft ----------

TYPE_LINE = {
    "adu": "an ADU",
    "new_build": "a new custom home",
    "addition": "an addition",
    "commercial": "your commercial project",
    "remodel": "your remodel",
    "design_permits": "plans and permits",
    "repair": "the repair work",
    "unknown": "your project",
}


def draft_followup(lead: Lead, cfg: dict) -> tuple[str, str]:
    biz = cfg.get("business", {})
    company = biz.get("name", "Prime Five Homes")
    what = TYPE_LINE.get(lead.project_type, "your project")
    subject = f"Re: {what[0].upper() + what[1:]} with {company}"
    where = f" in {lead.location}" if lead.location else ""
    asks = []
    if not re.search(r"\d+\s+\w+\s+(st|street|ave|avenue|blvd|dr|drive|rd|road|pl|place|way|ln|lane|ct)\b",
                     f"{lead.location} {lead.message}", re.I):
        asks.append("the property address" + ("" if lead.location else " (or neighborhood)"))
    asks.append("rough size and scope you have in mind")
    if not (lead.timeline or re.search(SOON + r"|spring|summer|fall|winter|20\d\d|month|week", lead.message, re.I)):
        asks.append("when you'd ideally like to start")
    if lead.budget is None:
        asks.append("a budget range, if you have one")
    body = (
        f"Hi {lead.first_name},\n\n"
        f"Thanks for reaching out about {what}{where}. "
        f"A few details will help us give you a useful answer:\n\n"
        + "".join(f"- {q}\n" for q in asks) + "\n"
        f"{biz.get('call_line', 'If it is easier, reply with a couple of times that work for a quick call this week.')}\n\n"
        f"{biz.get('signature', company)}\n"
    )
    return subject, body


# ---------- sinks ----------

NOTION = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
DEFAULT_PROPS = {"title": "Name", "email": "Email", "phone": "Phone", "type": "Project type",
                 "budget": "Budget", "score": "Score", "source": "Source", "status": "Status",
                 "message": "Message", "received": "Received", "location": "Location"}


def notion_properties(lead: Lead, props: dict) -> dict:
    p = {**DEFAULT_PROPS, **props}
    out = {
        p["title"]: {"title": [{"text": {"content": lead.name or lead.email or "Unknown"}}]},
        p["type"]: {"select": {"name": lead.project_type.replace("_", " ")}},
        p["score"]: {"number": lead.score},
        p["source"]: {"select": {"name": lead.source}},
        p["status"]: {"select": {"name": "Spam" if lead.spam else "New"}},
        p["message"]: {"rich_text": [{"text": {"content": lead.message[:1900]}}]},
        p["received"]: {"date": {"start": lead.received_at}},
    }
    if lead.email:
        out[p["email"]] = {"email": lead.email}
    if lead.phone:
        out[p["phone"]] = {"phone_number": lead.phone}
    if lead.budget:
        out[p["budget"]] = {"number": lead.budget}
    if lead.location:
        out[p["location"]] = {"rich_text": [{"text": {"content": lead.location[:500]}}]}
    return out


@dataclass
class Step:
    name: str
    ok: bool
    detail: str


class Intake:
    def __init__(self, cfg: dict, client: httpx.Client | None = None, live: bool = False):
        self.cfg = cfg
        self.client = client or httpx.Client(timeout=30)
        self.live = live

    def process(self, lead: Lead) -> tuple[Lead, list[Step]]:
        lead = classify(lead)
        steps = [self._log(lead)]
        if "notion" in self.cfg:
            steps.append(self._notion(lead))
        if "gmail" in self.cfg and not lead.spam and lead.email:
            steps.append(self._gmail(lead))
        return lead, steps

    def _log(self, lead: Lead) -> Step:
        path = Path(self.cfg.get("log", "content/leads.jsonl"))
        if not self.live:
            return Step("log", True, f"would append to {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(asdict(lead)) + "\n")
        return Step("log", True, str(path))

    def _notion(self, lead: Lead) -> Step:
        n = self.cfg["notion"]
        db = n["database_id"]
        if not self.live:
            return Step("notion", True, f"would query {db} for {lead.key!r}, then create a page if new")
        tok = os.environ.get(n.get("token_env", "NOTION_TOKEN"))
        if not tok:
            return Step("notion", False, f"set ${n.get('token_env', 'NOTION_TOKEN')}")
        h = {"Authorization": f"Bearer {tok}", "Notion-Version": NOTION_VERSION}
        props = {**DEFAULT_PROPS, **n.get("properties", {})}
        try:
            if lead.email or lead.phone:
                flt = ({"property": props["email"], "email": {"equals": lead.email}} if lead.email
                       else {"property": props["phone"], "phone_number": {"equals": lead.phone}})
                r = self.client.post(f"{NOTION}/databases/{db}/query", headers=h, json={"filter": flt, "page_size": 1})
                r.raise_for_status()
                if r.json().get("results"):
                    return Step("notion", True, f"already in Notion: {r.json()['results'][0].get('url', '')}")
            r = self.client.post(f"{NOTION}/pages", headers=h, json={
                "parent": {"database_id": db}, "properties": notion_properties(lead, n.get("properties", {}))})
            r.raise_for_status()
            return Step("notion", True, r.json().get("url", "created"))
        except httpx.HTTPError as e:
            body = getattr(getattr(e, "response", None), "text", "")[:300]
            return Step("notion", False, f"{e} {body}")

    def _gmail(self, lead: Lead) -> Step:
        g = self.cfg["gmail"]
        subject, body = draft_followup(lead, self.cfg)
        if not self.live:
            return Step("gmail", True, f"would save draft to {lead.email}: {subject!r}")
        from ..auth import google_refresh
        cid, sec = os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")
        rt = os.environ.get(g.get("refresh_token_env", "GOOGLE_REFRESH_GMAIL"))
        if not (cid and sec and rt):
            return Step("gmail", False, "set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and the Gmail refresh token")
        msg = EmailMessage()
        msg["To"] = lead.email
        if g.get("from"):
            msg["From"] = g["from"]
        msg["Subject"] = subject
        msg.set_content(body)
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        try:
            tok, _ = google_refresh(self.client, cid, sec, rt)
            r = self.client.post("https://gmail.googleapis.com/gmail/v1/users/me/drafts",
                                 headers={"Authorization": f"Bearer {tok}"}, json={"message": {"raw": raw}})
            r.raise_for_status()
            return Step("gmail", True, f"draft {r.json().get('id')} (not sent)")
        except Exception as e:
            return Step("gmail", False, str(e)[:300])


# ---------- CLI glue ----------

def load_config(path: str) -> dict:
    p = Path(path)
    return tomllib.loads(p.read_text()) if p.exists() else {}


def parse_source(data: bytes, fmt: str = "auto") -> Lead:
    if fmt == "json" or (fmt == "auto" and data.lstrip()[:1] in (b"{", b"[")):
        d = json.loads(data)
        return from_fields(d[0] if isinstance(d, list) else d)
    return from_email(data)


def summary(lead: Lead, steps: list[Step]) -> str:
    lines = [f"{'SPAM ' if lead.spam else ''}score {lead.score}: {lead.name or '?'} <{lead.email or '-'}> {lead.phone or ''}",
             f"  type={lead.project_type} budget={lead.budget or '-'} location={lead.location or '-'}",
             f"  why: {', '.join(lead.reasons) or '-'}"]
    lines += [f"  [{'ok' if s.ok else 'FAILED'}] {s.name}: {s.detail}" for s in steps]
    return "\n".join(lines)


def run_lead_cli(a) -> int:
    data = sys.stdin.buffer.read() if a.source == "-" else Path(a.source).read_bytes()
    lead = parse_source(data, a.format)
    cfg = load_config(a.config)
    lead, steps = Intake(cfg, live=a.live).process(lead)
    print(("[LIVE] " if a.live else "[DRY RUN] ") + summary(lead, steps))
    if not a.live and not lead.spam and lead.email:
        subject, body = draft_followup(lead, cfg)
        print(f"\n--- follow-up draft ---\nSubject: {subject}\n\n{body}")
    return 0 if all(s.ok for s in steps) else 1
