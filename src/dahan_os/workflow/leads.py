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
import html
import json
import os
import re
import sys
import threading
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

FIELD_HINTS = [  # (lead attr, hints) - first match wins; short hints must be whole words
    ("email", ["email", "e_mail"]),
    ("phone", ["phone", "mobile", "cell", "tel", "telephone"]),
    ("first", ["first_name", "firstname", "fname", "first"]),
    ("last", ["last_name", "lastname", "lname", "surname", "last"]),
    ("name", ["name", "full_name", "fullname"]),
    ("budget", ["budget", "price_range", "investment"]),
    ("timeline", ["timeline", "timeframe", "start", "when", "start_date"]),
    ("location", ["address", "city", "zip", "zipcode", "postal", "location", "neighborhood", "property_address"]),
    ("message", ["message", "project", "details", "description", "comments", "comment", "notes",
                 "inquiry", "tell_us", "question", "questions", "scope"]),
]
# keys that look like a hint but are about something else
IGNORE_TOKENS = {"company", "business", "organization", "org", "ip", "agent", "form", "page", "url",
                 "referrer", "subject", "type", "updates", "newsletter", "subscribe", "consent",
                 "opt", "submitted", "id", "site", "utm"}
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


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


def _unwrap(fields: dict) -> dict:
    """Webflow/Zapier wrap submissions: {"payload": {"name": "Contact Form", "data": {...}}}."""
    for wrapper in ("payload", "submission", "body"):
        if isinstance(fields.get(wrapper), dict):
            fields = fields[wrapper]
    for inner in ("data", "fields", "answers"):
        if isinstance(fields.get(inner), dict):
            return fields[inner]
    return fields


def field_attr(key: str) -> str | None:
    nk = _norm_key(key)
    toks = nk.split("_")
    if IGNORE_TOKENS & set(toks) and not ({"email", "phone"} & set(toks) and not {"updates", "newsletter", "subscribe", "opt", "consent"} & set(toks)):
        return None
    for attr, hints in FIELD_HINTS:
        if any(h in toks or ("_" in h and h in nk) or (len(h) >= 6 and h in nk) for h in hints):
            return attr
    return None


def from_fields(fields: dict, source: str = "web") -> Lead:
    flat = _flatten(_unwrap(fields))
    got: dict[str, list[str]] = {}
    for k, v in flat.items():
        attr = field_attr(k)
        if attr and v.strip():
            got.setdefault(attr, []).append(v.strip())
    emails = [e for e in got.get("email", []) if EMAIL_RE.match(e)]
    first = (got.get("first") or got.get("name") or [""])[0]
    last = (got.get("last") or [""])[0]
    if first and last and last.lower() not in first.lower():
        name = f"{first} {last}"
    else:
        name = first or last
    lead = Lead(name=name, email=emails[0] if emails else "", phone=(got.get("phone") or [""])[0],
                message="\n".join(got.get("message", [])), location=", ".join(dict.fromkeys(got.get("location", []))),
                timeline=" ".join(got.get("timeline", [])), source=source)
    if got.get("budget"):
        lead.budget = parse_budget(" ".join(got["budget"]))
    return lead


LABEL_LINE = re.compile(r"^\s*([A-Za-z][A-Za-z /()?'-]{0,40}?)\s*:\s*(.*?)\s*$")
FOOTER = re.compile(r"^\s*(\(?sent (via|from)|--\s*$|this (e-?mail|message) was|unsubscribe|powered by)", re.I)
FORM_SENDERS = re.compile(r"no-?reply|do-?not-?reply|notifications?@|form|mailer|wordpress|squarespace|wix|webflow|jotform|typeform|hubspot|zapier", re.I)


def _html_to_text(html_body: str) -> str:
    t = re.sub(r"(?is)<(style|script|head)\b.*?</\1>", " ", html_body)
    t = re.sub(r"(?i)<br\s*/?>|</p>|</tr>|</div>|</li>|</h\d>", "\n", t)
    t = re.sub(r"(?i)</t[dh]>", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t).replace("\xa0", " ")
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in t.splitlines())


def parse_labeled(body: str) -> tuple[dict, list[str]]:
    """'Label: value' blocks; lines that follow a label belong to it until the next label."""
    fields: dict[str, str] = {}
    rest: list[str] = []
    current = None
    for line in body.splitlines():
        if FOOTER.match(line):
            break
        m = LABEL_LINE.match(line)
        if m and field_attr(m.group(1)) and len(fields) < 40:
            current = m.group(1)
            fields[current] = m.group(2)
            continue
        if not line.strip():
            if current and fields[current]:
                fields[current] += "\n"
            continue
        if current:
            fields[current] = (fields[current] + "\n" + line.strip()).strip() if fields[current] else line.strip()
        else:
            rest.append(line.strip())
    return {k: re.sub(r"\n{2,}", "\n", v).strip() for k, v in fields.items()}, rest


def from_email(raw: bytes, own_domains: tuple[str, ...] = ()) -> Lead:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    body_part = msg.get_body(preferencelist=("plain", "html"))
    body = body_part.get_content() if body_part else ""
    if body_part and body_part.get_content_type() == "text/html":
        body = _html_to_text(body)
    fields, rest = parse_labeled(body)
    lead = from_fields(fields, source="email")
    if not lead.message:
        lead.message = "\n".join(rest)[:4000]
    # Who is the lead? Reply-To if set; From only if it's a person, not the website,
    # a form service, or our own mailbox (a forwarded notification).
    def usable(addr: str) -> bool:
        dom = addr.rsplit("@", 1)[-1].lower()
        return bool(EMAIL_RE.match(addr)) and not FORM_SENDERS.search(addr) and dom not in own_domains
    for header in ("Reply-To", "From"):
        nm, addr = email.utils.parseaddr(msg.get(header, ""))
        if addr and usable(addr):
            if not lead.email:
                lead.email = addr
            if not lead.name and nm and not FORM_SENDERS.search(nm):
                lead.name = nm
            break
    if msg.get("Date"):
        try:
            lead.received_at = email.utils.parsedate_to_datetime(msg["Date"]).isoformat()
        except (TypeError, ValueError):
            pass
    return lead


# ---------- normalize / classify / score ----------

def norm_phone(p: str) -> str:
    """E.164 for US numbers; extensions kept as ;ext=; anything else kept as typed digits."""
    m = re.match(r"^(.*?)(?:\s*(?:ext\.?|extension|x|#)\s*(\d{1,6}))?\s*$", p.strip(), re.I)
    main, ext = (m.group(1), m.group(2)) if m else (p, None)
    d = re.sub(r"\D", "", main)
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    if len(d) == 10:
        return f"+1{d}" + (f";ext={ext}" if ext else "")
    if p.strip().startswith("+") and 8 <= len(d) <= 15:
        return f"+{d}"
    return d if len(d) >= 7 else ""


AMOUNT = re.compile(r"(\$)?\s*(\d+(?:[.,]\d+)*)\s*(k|mm|m|million|thousand)?\b", re.I)
NOT_MONEY_AFTER = re.compile(r"^\s*(x\b|by\b|sq|square|ft|feet|foot|sf\b|meter|metre|m2|acre|bed|bath|stor|unit|year|yr|month|week|day|min|hour|%)", re.I)


def _num(s: str) -> float | None:
    s = s.strip()
    if s.count(",") and s.count("."):          # 1,250.50
        s = s.replace(",", "")
    elif s.count(",") == 1 and len(s.split(",")[1]) != 3:  # 1,5 (decimal comma)
        s = s.replace(",", ".")
    elif s.count(".") > 1 or (s.count(".") == 1 and len(s.split(".")[1]) == 3 and s.count(",") == 0 and len(s) > 5):
        s = s.replace(".", "")                 # 1.000.000
    else:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def parse_budget(text: str, strict: bool = False) -> int | None:
    """Dollar amount in text; the larger end of a range.
    strict (free text): needs a $ or a k/million word, and not a measurement ("3m x 4m", "2k sq ft")."""
    vals = []
    for m in AMOUNT.finditer(text):
        dollar, num, unit = m.group(1), m.group(2), (m.group(3) or "").lower()
        if NOT_MONEY_AFTER.match(text[m.end():m.end() + 12]):
            continue
        if strict and not (dollar or unit in ("k", "million", "thousand", "mm")):
            continue
        n = _num(num)
        if n is None:
            continue
        if unit in ("k", "thousand"):
            n *= 1_000
        elif unit in ("m", "mm", "million"):
            n *= 1_000_000
        if 1_000 <= n < 1e10:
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
    if lead.email and not EMAIL_RE.match(lead.email):
        lead.email = ""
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


def _select(v: str) -> dict:
    return {"name": (v.replace(",", " ").strip() or "unknown")[:100]}


def notion_properties(lead: Lead, props: dict) -> dict:
    p = {**DEFAULT_PROPS, **props}
    out = {
        p["title"]: {"title": [{"text": {"content": lead.name or lead.email or "Unknown"}}]},
        p["type"]: {"select": _select(lead.project_type.replace("_", " "))},
        p["score"]: {"number": lead.score},
        p["source"]: {"select": _select(lead.source)},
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

    _lock = threading.Lock()  # the webhook is threaded: serialize dedupe-then-create

    def process(self, lead: Lead) -> tuple[Lead, list[Step]]:
        with self._lock:
            lead = classify(lead)
            steps = [self._log(lead)]
            repeat = False
            if "notion" in self.cfg:
                st = self._notion(lead)
                repeat = st.ok and st.detail.startswith("already in Notion")
                steps.append(st)
            if "gmail" in self.cfg and not lead.spam and lead.email and not repeat:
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
        try:
            msg = EmailMessage()
            msg["To"] = lead.email
            if g.get("from"):
                msg["From"] = g["from"]
            msg["Subject"] = subject
            msg.set_content(body)
            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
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


def own_domains(cfg: dict) -> tuple[str, ...]:
    return tuple(d.lower() for d in cfg.get("business", {}).get("domains", []))


def parse_source(data: bytes, fmt: str = "auto", cfg: dict | None = None) -> Lead:
    if fmt == "json" or (fmt == "auto" and data.lstrip()[:1] in (b"{", b"[")):
        d = json.loads(data)
        return from_fields(d[0] if isinstance(d, list) else d)
    return from_email(data, own_domains(cfg or {}))


def summary(lead: Lead, steps: list[Step]) -> str:
    lines = [f"{'SPAM ' if lead.spam else ''}score {lead.score}: {lead.name or '?'} <{lead.email or '-'}> {lead.phone or ''}",
             f"  type={lead.project_type} budget={lead.budget or '-'} location={lead.location or '-'}",
             f"  why: {', '.join(lead.reasons) or '-'}"]
    lines += [f"  [{'ok' if s.ok else 'FAILED'}] {s.name}: {s.detail}" for s in steps]
    return "\n".join(lines)


def run_lead_cli(a) -> int:
    data = sys.stdin.buffer.read() if a.source == "-" else Path(a.source).read_bytes()
    cfg = load_config(a.config)
    lead = parse_source(data, a.format, cfg)
    lead, steps = Intake(cfg, live=a.live).process(lead)
    print(("[LIVE] " if a.live else "[DRY RUN] ") + summary(lead, steps))
    if not a.live and not lead.spam and lead.email:
        subject, body = draft_followup(lead, cfg)
        print(f"\n--- follow-up draft ---\nSubject: {subject}\n\n{body}")
    return 0 if all(s.ok for s in steps) else 1
